"""Generic LLM-port resilience: a circuit breaker plus a configured fallback adapter
composed around a wrapped primary adapter for each of `TriageClassifierPort`/
`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort` --
`openspec/changes/production-guardrails/tasks.md` task 3.3, `llm-resilience` spec's
"A fallback provider is used when the primary is unavailable" requirement.

Design (`design.md` Decision 1, `circuit_breaker.py` task 3.2):

- One wrapper class per Port Protocol (`ResilientTriageClassifier`/
  `ResilientGroundedAnswerer`/`ResilientAgentLLM`/`ResilientJudge`), mirroring
  `adapters/observability/instrumented.py`'s shape (task 2.2): four thin classes sharing
  the same per-call logic, each constructed with `primary`, `fallback` (both the same Port
  Protocol) and `breaker` (one `CircuitBreaker` *instance* per wrapper, per task 3.2's own
  design -- this module never constructs a breaker itself or keeps a registry; the
  composition root, task 6.1, builds one `CircuitBreaker` per primary adapter it wires up).
  `ResilientLLMAdapter`, per the decorator order
  `ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(primary)))`, is the
  OUTERMOST of the three per-call decorators -- so a breaker-open call never reaches the
  tracing/guardrail layers around the primary at all, and the breaker's own
  success/failure bookkeeping happens exactly once per call through this wrapper, not once
  per retried HTTP attempt underneath it (that retry loop already ran and exhausted inside
  the provider adapter, see `retry.py`/task 3.1, by the time `LLMTransportError`/
  `LLMContractError` ever reaches this layer).
- Per-call logic, identical across all four wrappers and `classify_stream`'s generator
  variant:
  1. `breaker.allow_request()` is `False`: skip the primary entirely (zero attempts
     against it) and call the fallback's same method directly, marking `fallback_used`
     (see below) before returning its result.
  2. `breaker.allow_request()` is `True`: call the primary. On success,
     `breaker.record_success()` and return its result unchanged -- no fallback
     involvement, nothing marked. On `LLMTransportError`/`LLMContractError` (imported from
     `app.ports`; the only two exception types any of these four ports' methods are
     documented to raise -- see each Protocol method's own docstring in `ports.py`, caught
     exactly, nothing broader), `breaker.record_failure()`, then call the fallback's same
     method. A successful fallback result is marked and returned.

     Total failure (the fallback also raises one of the same two exception types) is
     handled differently depending on the port (task 3.4): `ResilientTriageClassifier`,
     `ResilientAgentLLM`, `ResilientJudge` and `classify_stream` all re-raise the
     fallback's exception to the caller unchanged -- this module never swallows a total
     failure or invents a degraded result for those three ports/generator.
     `ResilientGroundedAnswerer.answer` is the one exception: per `design.md` Decision 6,
     it catches the fallback's `LLMTransportError`/`LLMContractError` too and returns a
     degraded `GroundedAnswer` (`insufficient_evidence=True`, empty citations, text
     distinct from `empty_evidence_answer()`'s genuine-no-evidence text) instead of
     re-raising, and marks the current span's status `ERROR` via
     `_mark_degraded_response()` so the trace -- not a new HTTP field -- carries the
     distinction between "truly no evidence" and "degraded due to provider failure".
- `fallback_used`: set via `opentelemetry.trace.get_current_span().set_attribute(
  "fallback_used", True)` at the point a fallback result is returned -- the exact
  attribute task 2.3 already reserved on the generation spans
  (`instrumented.py`'s `_record_success`, defaulting to `False`), not a new field added to
  any Port's return type (which would make its capability a Modified Capability, avoided
  throughout this change). "The current span" is whatever span was active before this
  wrapper's own call started; in production that is `TracingMiddleware`'s per-request root
  span (task 2.5) once this wrapper is composed outside `InstrumentedLLMAdapter` per
  Decision 1 -- by the time this code runs, the primary's own span (if any) has already
  closed.

`classify_stream` needs the same two-level logic adapted to an `Iterator[TriageEvent]`
generator: a breaker-denied call delegates the whole generator to the fallback's
`classify_stream` instead of the primary's; a primary generator that raises partway
through is caught, recorded as a breaker failure, and the fallback's `classify_stream` is
iterated from the start -- a partially consumed generator cannot be resumed against a
different backend, so restarting against the fallback (not "resuming" it) is the only
sound option.
"""

from __future__ import annotations

from collections.abc import Iterator

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from app.adapters.llm.circuit_breaker import CircuitBreaker
from app.models.agent import AgentMessage, AgentStep, ToolSpec
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import TicketMetadata, TriageEvent, TriageResult
from app.ports import (
    AgentLLMPort,
    GroundedAnswererPort,
    JudgePort,
    LLMContractError,
    LLMTransportError,
    TriageClassifierPort,
)


def _mark_fallback_used() -> None:
    """Set `fallback_used=True` on whatever span is currently active (task 2.3's
    reserved attribute). A no-op-looking call when no span is active (OpenTelemetry's
    default "non-recording" span silently accepts attribute sets), which is expected in a
    production request outside `TracingMiddleware` and in a unit test that opened no span.
    """
    trace.get_current_span().set_attribute("fallback_used", True)


def _mark_degraded_response(reason: str) -> None:
    """Mark whatever span is currently active as a degraded, total-failure response
    (task 3.4, `design.md` Decision 6): both the primary and the fallback were tried --
    so `fallback_used=True` is still accurate -- but the overall call did not succeed, so
    the span's status is set to `ERROR` with `reason` rather than left `OK`/`UNSET`. This
    is how the trace, not a new HTTP field, distinguishes "degraded due to provider
    failure" from a genuine `empty_evidence_answer()` no-evidence response, which never
    touches this wrapper and never sets an error status. Same non-recording-span-is-a-
    no-op caveat as `_mark_fallback_used` above.
    """
    span = trace.get_current_span()
    span.set_attribute("fallback_used", True)
    span.set_status(Status(StatusCode.ERROR, reason))


class ResilientTriageClassifier:
    """`TriageClassifierPort` wrapper composing a `CircuitBreaker` and a fallback
    `TriageClassifierPort` around a primary one. See module docstring for the shared
    per-call logic.
    """

    def __init__(
        self,
        primary: TriageClassifierPort,
        fallback: TriageClassifierPort,
        breaker: CircuitBreaker,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._breaker = breaker

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        if not self._breaker.allow_request():
            result = self._fallback.classify(ticket_text, metadata)
            _mark_fallback_used()
            return result
        try:
            result = self._primary.classify(ticket_text, metadata)
        except (LLMTransportError, LLMContractError):
            self._breaker.record_failure()
            result = self._fallback.classify(ticket_text, metadata)
            _mark_fallback_used()
            return result
        self._breaker.record_success()
        return result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        if not self._breaker.allow_request():
            yield from self._fallback.classify_stream(ticket_text, metadata)
            _mark_fallback_used()
            return
        try:
            yield from self._primary.classify_stream(ticket_text, metadata)
        except (LLMTransportError, LLMContractError):
            self._breaker.record_failure()
            # Restart, not resume: the primary's generator already yielded some events
            # to the caller before raising, but a partially consumed generator cannot be
            # resumed against a different backend -- iterate the fallback's
            # classify_stream from the beginning instead.
            yield from self._fallback.classify_stream(ticket_text, metadata)
            _mark_fallback_used()
            return
        self._breaker.record_success()


class ResilientGroundedAnswerer:
    """`GroundedAnswererPort` wrapper composing a `CircuitBreaker` and a fallback
    `GroundedAnswererPort` around a primary one. See module docstring for the shared
    per-call logic. Unlike the other three wrappers, total failure here (both primary
    and fallback raise `LLMTransportError`/`LLMContractError`) does NOT re-raise: task
    3.4 (`design.md` Decision 6) catches the fallback's exception too and returns a
    degraded `GroundedAnswer` (`insufficient_evidence=True`, empty citations, text
    distinct from `empty_evidence_answer()`'s genuine-no-evidence text), marking the
    current span's status `ERROR` via `_mark_degraded_response()` instead of
    `_mark_fallback_used()` on that path.
    """

    def __init__(
        self,
        primary: GroundedAnswererPort,
        fallback: GroundedAnswererPort,
        breaker: CircuitBreaker,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._breaker = breaker

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        if not self._breaker.allow_request():
            result = self._fallback.answer(question, chunks)
            _mark_fallback_used()
            return result
        try:
            result = self._primary.answer(question, chunks)
        except (LLMTransportError, LLMContractError):
            self._breaker.record_failure()
            try:
                result = self._fallback.answer(question, chunks)
            except (LLMTransportError, LLMContractError) as exc:
                _mark_degraded_response(str(exc))
                return GroundedAnswer(
                    answer=(
                        "No answer could be generated: the provider was unavailable."
                    ),
                    citations=[],
                    insufficient_evidence=True,
                )
            _mark_fallback_used()
            return result
        self._breaker.record_success()
        return result


class ResilientAgentLLM:
    """`AgentLLMPort` wrapper composing a `CircuitBreaker` and a fallback `AgentLLMPort`
    around a primary one. See module docstring for the shared per-call logic.
    """

    def __init__(
        self,
        primary: AgentLLMPort,
        fallback: AgentLLMPort,
        breaker: CircuitBreaker,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._breaker = breaker

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        if not self._breaker.allow_request():
            result = self._fallback.step(messages, tools)
            _mark_fallback_used()
            return result
        try:
            result = self._primary.step(messages, tools)
        except (LLMTransportError, LLMContractError):
            self._breaker.record_failure()
            result = self._fallback.step(messages, tools)
            _mark_fallback_used()
            return result
        self._breaker.record_success()
        return result


class ResilientJudge:
    """`JudgePort` wrapper composing a `CircuitBreaker` and a fallback `JudgePort` around
    a primary one. See module docstring for the shared per-call logic.
    """

    def __init__(
        self,
        primary: JudgePort,
        fallback: JudgePort,
        breaker: CircuitBreaker,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._breaker = breaker

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        if not self._breaker.allow_request():
            result = self._fallback.judge(
                rubric, input_text, output_text, reference_facts
            )
            _mark_fallback_used()
            return result
        try:
            result = self._primary.judge(
                rubric, input_text, output_text, reference_facts
            )
        except (LLMTransportError, LLMContractError):
            self._breaker.record_failure()
            result = self._fallback.judge(
                rubric, input_text, output_text, reference_facts
            )
            _mark_fallback_used()
            return result
        self._breaker.record_success()
        return result
