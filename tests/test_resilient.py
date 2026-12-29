"""Tests for `app.adapters.llm.resilient` (tasks 3.3-3.4): a successful primary call
never touches the fallback or records a breaker failure; the breaker opens after its
configured consecutive-failure threshold and the next call skips the primary entirely; a
single primary failure (before the breaker opens) still tries the fallback and marks
`fallback_used=True` on the current span when it succeeds; total failure (primary and
fallback both raise) re-raises the fallback's exception unchanged for three of the four
ports (`ResilientTriageClassifier`, `ResilientAgentLLM`, `ResilientJudge`) and for
`classify_stream`, which restarts against the fallback from the beginning rather than
resuming a partially consumed primary generator -- matching
`openspec/changes/production-guardrails/tasks.md` task 3.3's own listed verification
requirements and the `llm-resilience` spec's "A fallback provider is used when the
primary is unavailable" requirement. `ResilientGroundedAnswerer` is the one exception
(task 3.4, `design.md` Decision 6): its total failure returns a degraded `GroundedAnswer`
instead of re-raising, and the current span's status is set to `ERROR` on that path so
the trace distinguishes it from a genuine no-evidence response.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Literal

import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.trace import StatusCode

from app.adapters.llm.circuit_breaker import CircuitBreaker, CircuitState
from app.adapters.llm.grounded_answerer import empty_evidence_answer
from app.adapters.llm.resilient import (
    ResilientAgentLLM,
    ResilientGroundedAnswerer,
    ResilientJudge,
    ResilientTriageClassifier,
)
from app.adapters.observability.tracing import (
    TracerProviderBundle,
    build_tracer_provider,
)
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, TokenUsage, ToolSpec
from app.models.bug_report import Kind, Source
from app.models.judge import JudgeVerdict
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)
from app.ports import LLMContractError, LLMTransportError


def _settings() -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
        "llm_api_key": "sk-ant-test-key",  # pragma: allowlist secret
        "llm_model": "claude-haiku-4-5",
        "llm_timeout_seconds": 30,
    }
    return Settings(**defaults)  # type: ignore[arg-type]


def _bundle() -> TracerProviderBundle:
    return build_tracer_provider(_settings())


def _finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]:
    exporter = bundle.in_memory_exporter
    assert exporter is not None
    return exporter.get_finished_spans()


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _triage_result(summary: str = "scripted result") -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary=summary,
        suggested_actions=["Check logs"],
        confidence=0.9,
        reasoning="Scripted for a resilience test.",
    )


def _chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="chunk-1",
        document_id="doc-1",
        source_type="runbook",
        content="relevant evidence",
        score=0.9,
        metadata={},
    )


def _breaker(
    failure_threshold: int = 1, cooldown_seconds: float = 60.0
) -> CircuitBreaker:
    return CircuitBreaker(
        failure_threshold=failure_threshold, cooldown_seconds=cooldown_seconds
    )


# ---------------------------------------------------------------------------
# Small per-port doubles. `tests/fakes.py`'s `FakeTriageClassifier`/
# `FakeGroundedAnswerer` have no way to script a plain `LLMTransportError` on demand (only
# `LLMContractError` once their own internal retry loop exhausts) or to count calls
# separately from that retry bookkeeping, so -- mirroring `tests/test_instrumented.py`'s
# own "write the smallest fake needed" doubles -- these are small, purpose-built doubles
# with a `calls` counter.
# ---------------------------------------------------------------------------


class _AlwaysSucceedsTriageClassifier:
    def __init__(self, result: TriageResult) -> None:
        self._result = result
        self.calls = 0

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        self.calls += 1
        return self._result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls += 1
        yield TriageEvent(kind=TriageEventKind.DONE, result=self._result)


class _AlwaysRaisesTriageClassifier:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        self.calls += 1
        raise self._exc

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls += 1
        raise self._exc
        yield  # pragma: no cover - unreachable; keeps this a generator function


class _PartialThenRaisingTriageClassifier:
    """`classify_stream` yields `events` first, then raises `exc` -- used to prove
    `ResilientTriageClassifier.classify_stream` restarts against the fallback rather than
    resuming this partially consumed generator.
    """

    def __init__(self, events: list[TriageEvent], exc: Exception) -> None:
        self._events = events
        self._exc = exc
        self.calls = 0

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        raise AssertionError("classify is not used by this test")

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls += 1
        yield from self._events
        raise self._exc


class _StreamTriageClassifier:
    """`classify_stream` double that always yields a fixed sequence of events."""

    def __init__(self, events: list[TriageEvent]) -> None:
        self._events = events
        self.calls = 0

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        raise AssertionError("classify is not used by this test")

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls += 1
        yield from self._events


class _AlwaysSucceedsGroundedAnswerer:
    def __init__(self, result: GroundedAnswer) -> None:
        self._result = result
        self.calls = 0

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        self.calls += 1
        return self._result


class _AlwaysRaisesGroundedAnswerer:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        self.calls += 1
        raise self._exc


def _agent_step(final_answer: str = "scripted step answer") -> AgentStep:
    return AgentStep(
        final_answer=final_answer,
        usage=TokenUsage(prompt_tokens=10, completion_tokens=5),
    )


class _AlwaysSucceedsAgentLLM:
    def __init__(self, result: AgentStep) -> None:
        self._result = result
        self.calls = 0

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        self.calls += 1
        return self._result


class _AlwaysRaisesAgentLLM:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        self.calls += 1
        raise self._exc


def _judge_verdict(verdict: Literal["PASS", "FAIL"] = "PASS") -> JudgeVerdict:
    return JudgeVerdict(reasoning="scripted judge reasoning", verdict=verdict)


class _AlwaysSucceedsJudge:
    def __init__(self, result: JudgeVerdict) -> None:
        self._result = result
        self.calls = 0

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        self.calls += 1
        return self._result


class _AlwaysRaisesJudge:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.calls = 0

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        self.calls += 1
        raise self._exc


# ---------------------------------------------------------------------------
# 1. A successful primary call never touches the fallback, never records a failure.
# ---------------------------------------------------------------------------


def test_successful_primary_call_never_touches_fallback() -> None:
    primary = _AlwaysSucceedsTriageClassifier(_triage_result())
    fallback = _AlwaysSucceedsTriageClassifier(_triage_result("should never run"))
    breaker = _breaker(failure_threshold=1)
    wrapper = ResilientTriageClassifier(primary, fallback, breaker)

    result = wrapper.classify("the login button is broken", _metadata())

    assert result == _triage_result()
    assert primary.calls == 1
    assert fallback.calls == 0
    assert breaker.state is CircuitState.CLOSED


# ---------------------------------------------------------------------------
# 2. The breaker opens after `failure_threshold` consecutive failures; the next call
#    skips the primary entirely (zero additional primary attempts).
# ---------------------------------------------------------------------------


def test_breaker_opens_after_threshold_then_skips_primary_entirely() -> None:
    primary = _AlwaysRaisesTriageClassifier(LLMTransportError("transport failed"))
    fallback = _AlwaysSucceedsTriageClassifier(_triage_result("fallback answer"))
    breaker = _breaker(failure_threshold=1)
    wrapper = ResilientTriageClassifier(primary, fallback, breaker)

    first = wrapper.classify("the login button is broken", _metadata())

    assert first == _triage_result("fallback answer")
    assert primary.calls == 1
    assert fallback.calls == 1
    assert breaker.state is CircuitState.OPEN

    second = wrapper.classify("a second, unrelated ticket", _metadata())

    assert second == _triage_result("fallback answer")
    assert primary.calls == 1  # unchanged: zero further primary attempts
    assert fallback.calls == 2


# ---------------------------------------------------------------------------
# 3. A single primary failure (below the breaker's threshold) still tries the fallback,
#    and a successful fallback result sets `fallback_used=True` on the current span.
# ---------------------------------------------------------------------------


def test_single_primary_failure_falls_back_and_marks_span() -> None:
    bundle = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    primary = _AlwaysRaisesTriageClassifier(LLMTransportError("transport failed"))
    fallback = _AlwaysSucceedsTriageClassifier(_triage_result("fallback answer"))
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientTriageClassifier(primary, fallback, breaker)

    with tracer.start_as_current_span("test-root"):
        result = wrapper.classify("the login button is broken", _metadata())

    assert result == _triage_result("fallback answer")
    assert primary.calls == 1
    assert fallback.calls == 1
    assert breaker.state is CircuitState.CLOSED  # below threshold, still closed

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    attributes = spans[0].attributes
    assert attributes is not None
    assert attributes["fallback_used"] is True


# ---------------------------------------------------------------------------
# 4. Total failure (primary and fallback both raise) re-raises the fallback's exception
#    to the caller unchanged -- never swallowed, never a degraded result.
# ---------------------------------------------------------------------------


def test_total_failure_reraises_fallback_exception() -> None:
    primary = _AlwaysRaisesTriageClassifier(LLMTransportError("primary down"))
    fallback = _AlwaysRaisesTriageClassifier(LLMContractError("fallback also failed"))
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientTriageClassifier(primary, fallback, breaker)

    with pytest.raises(LLMContractError, match="fallback also failed"):
        wrapper.classify("the login button is broken", _metadata())

    assert primary.calls == 1
    assert fallback.calls == 1


def test_total_failure_returns_degraded_answer_for_grounded_answerer() -> None:
    """Task 3.4, `design.md` Decision 6: unlike the other three ports,
    `ResilientGroundedAnswerer`'s total failure (primary and fallback both raise) does
    NOT propagate an exception -- it returns a degraded `GroundedAnswer` reusing
    `empty_evidence_answer()`'s shape (empty citations, `insufficient_evidence=True`) but
    with text that is textually distinct from the genuine-no-evidence text, since the two
    situations must remain distinguishable (here, via the trace -- see the next test).
    """
    primary = _AlwaysRaisesGroundedAnswerer(LLMTransportError("primary down"))
    fallback = _AlwaysRaisesGroundedAnswerer(LLMContractError("fallback also failed"))
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientGroundedAnswerer(primary, fallback, breaker)

    result = wrapper.answer("how do I fix this?", [_chunk()])

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert result.answer != empty_evidence_answer().answer
    assert primary.calls == 1
    assert fallback.calls == 1


def test_total_failure_trace_status_distinguishes_degraded_from_no_evidence() -> None:
    """Task 3.4, `design.md` Decision 6: the degraded-response case and a genuine
    no-evidence response share the same `GroundedAnswer` shape, so the distinction
    between them lives in the trace's status field, not a new HTTP field. A total-failure
    call through `ResilientGroundedAnswerer` sets the current span's status to `ERROR`;
    the real production no-evidence path (`services.knowledge.ask` calling
    `empty_evidence_answer()` directly, never invoking this wrapper at all) never sets
    any status, leaving OpenTelemetry's default `UNSET`.
    """
    primary = _AlwaysRaisesGroundedAnswerer(LLMTransportError("primary down"))
    fallback = _AlwaysRaisesGroundedAnswerer(LLMContractError("fallback also failed"))
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientGroundedAnswerer(primary, fallback, breaker)

    degraded_bundle = _bundle()
    degraded_tracer = degraded_bundle.provider.get_tracer(__name__)
    with degraded_tracer.start_as_current_span("test-root"):
        wrapper.answer("how do I fix this?", [_chunk()])

    degraded_spans = _finished_spans(degraded_bundle)
    assert len(degraded_spans) == 1
    assert degraded_spans[0].status.status_code == StatusCode.ERROR

    # Genuine no-evidence path: no call to the resilient wrapper at all, matching
    # production where `empty_evidence_answer()` is returned directly.
    no_evidence_bundle = _bundle()
    no_evidence_tracer = no_evidence_bundle.provider.get_tracer(__name__)
    with no_evidence_tracer.start_as_current_span("test-root"):
        empty_evidence_answer()

    no_evidence_spans = _finished_spans(no_evidence_bundle)
    assert len(no_evidence_spans) == 1
    assert no_evidence_spans[0].status.status_code == StatusCode.UNSET


# ---------------------------------------------------------------------------
# 5. `classify_stream` restarts against the fallback from the beginning when the
#    primary's generator raises partway through -- it cannot resume a partially
#    consumed generator against a different backend.
# ---------------------------------------------------------------------------


def test_classify_stream_restarts_against_fallback_on_partial_failure() -> None:
    primary_events = [
        TriageEvent(kind=TriageEventKind.TOOL_START, tool_name="get_recent_reports"),
    ]
    fallback_events = [
        TriageEvent(kind=TriageEventKind.TOOL_START, tool_name="get_recent_reports"),
        TriageEvent(
            kind=TriageEventKind.DONE, result=_triage_result("fallback answer")
        ),
    ]
    primary = _PartialThenRaisingTriageClassifier(
        primary_events, LLMTransportError("transport failed mid-stream")
    )
    fallback = _StreamTriageClassifier(fallback_events)
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientTriageClassifier(primary, fallback, breaker)

    events = list(wrapper.classify_stream("the login button is broken", _metadata()))

    # The primary's one event before it raised, plus the fallback's full stream
    # (restarted from the beginning, not resumed) -- fallback is iterated once, in full.
    assert events == primary_events + fallback_events
    assert primary.calls == 1
    assert fallback.calls == 1
    assert breaker.state is CircuitState.CLOSED  # below the threshold of 5


# ---------------------------------------------------------------------------
# Breaker-denied `classify_stream`: zero primary attempts, whole generator delegated.
# ---------------------------------------------------------------------------


def test_classify_stream_breaker_denied_skips_primary_entirely() -> None:
    fallback_events = [
        TriageEvent(
            kind=TriageEventKind.DONE, result=_triage_result("fallback answer")
        ),
    ]
    primary = _AlwaysRaisesTriageClassifier(LLMTransportError("should never run"))
    fallback = _StreamTriageClassifier(fallback_events)
    breaker = _breaker(failure_threshold=1)
    # Open the breaker first via a plain `classify` failure.
    other_primary = _AlwaysRaisesTriageClassifier(LLMTransportError("transport failed"))
    other_fallback = _AlwaysSucceedsTriageClassifier(_triage_result("warmup"))
    warmup_wrapper = ResilientTriageClassifier(other_primary, other_fallback, breaker)
    warmup_wrapper.classify("warmup ticket", _metadata())
    assert breaker.state is CircuitState.OPEN

    wrapper = ResilientTriageClassifier(primary, fallback, breaker)
    events = list(wrapper.classify_stream("the login button is broken", _metadata()))

    assert events == fallback_events
    assert primary.calls == 0
    assert fallback.calls == 1


# ---------------------------------------------------------------------------
# `ResilientGroundedAnswerer`: success path and breaker-denied path (total-failure is
# already covered above), for full branch coverage of this class too.
# ---------------------------------------------------------------------------


def test_successful_grounded_answer_never_touches_fallback() -> None:
    answer = GroundedAnswer(
        answer="The fix is documented in the runbook.",
        citations=[Citation(chunk_id="chunk-1", quote="relevant evidence")],
        insufficient_evidence=False,
    )
    primary = _AlwaysSucceedsGroundedAnswerer(answer)
    fallback = _AlwaysRaisesGroundedAnswerer(LLMTransportError("should never run"))
    breaker = _breaker(failure_threshold=1)
    wrapper = ResilientGroundedAnswerer(primary, fallback, breaker)

    result = wrapper.answer("how do I fix this?", [_chunk()])

    assert result == answer
    assert primary.calls == 1
    assert fallback.calls == 0
    assert breaker.state is CircuitState.CLOSED


def test_grounded_answer_breaker_denied_skips_primary_entirely() -> None:
    fallback_answer = GroundedAnswer(
        answer="Fallback answer.", citations=[], insufficient_evidence=False
    )
    primary = _AlwaysRaisesGroundedAnswerer(LLMTransportError("should never run"))
    fallback = _AlwaysSucceedsGroundedAnswerer(fallback_answer)
    breaker = _breaker(failure_threshold=1)
    # Open the breaker first.
    other_primary = _AlwaysRaisesGroundedAnswerer(LLMTransportError("transport failed"))
    other_fallback = _AlwaysSucceedsGroundedAnswerer(fallback_answer)
    warmup_wrapper = ResilientGroundedAnswerer(other_primary, other_fallback, breaker)
    warmup_wrapper.answer("warmup question", [_chunk()])
    assert breaker.state is CircuitState.OPEN

    wrapper = ResilientGroundedAnswerer(primary, fallback, breaker)
    result = wrapper.answer("how do I fix this?", [_chunk()])

    assert result == fallback_answer
    assert primary.calls == 0
    assert fallback.calls == 1


# ---------------------------------------------------------------------------
# `ResilientAgentLLM`: success path, breaker-denied path, and single-failure-then-
# fallback-success path (marking `fallback_used`), mirroring the `TriageClassifier`
# coverage above for full branch coverage of this class too.
# ---------------------------------------------------------------------------


def test_successful_agent_step_never_touches_fallback() -> None:
    primary = _AlwaysSucceedsAgentLLM(_agent_step())
    fallback = _AlwaysRaisesAgentLLM(LLMTransportError("should never run"))
    breaker = _breaker(failure_threshold=1)
    wrapper = ResilientAgentLLM(primary, fallback, breaker)

    result = wrapper.step([AgentMessage(role="user", content="hello")], [])

    assert result == _agent_step()
    assert primary.calls == 1
    assert fallback.calls == 0
    assert breaker.state is CircuitState.CLOSED


def test_agent_step_breaker_denied_skips_primary_entirely() -> None:
    fallback_step = _agent_step("fallback step answer")
    primary = _AlwaysRaisesAgentLLM(LLMTransportError("should never run"))
    fallback = _AlwaysSucceedsAgentLLM(fallback_step)
    breaker = _breaker(failure_threshold=1)
    other_primary = _AlwaysRaisesAgentLLM(LLMTransportError("transport failed"))
    other_fallback = _AlwaysSucceedsAgentLLM(fallback_step)
    warmup_wrapper = ResilientAgentLLM(other_primary, other_fallback, breaker)
    warmup_wrapper.step([AgentMessage(role="user", content="warmup")], [])
    assert breaker.state is CircuitState.OPEN

    wrapper = ResilientAgentLLM(primary, fallback, breaker)
    result = wrapper.step([AgentMessage(role="user", content="hello")], [])

    assert result == fallback_step
    assert primary.calls == 0
    assert fallback.calls == 1


def test_single_agent_step_failure_falls_back_and_marks_span() -> None:
    bundle = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fallback_step = _agent_step("fallback step answer")
    primary = _AlwaysRaisesAgentLLM(LLMTransportError("transport failed"))
    fallback = _AlwaysSucceedsAgentLLM(fallback_step)
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientAgentLLM(primary, fallback, breaker)

    with tracer.start_as_current_span("test-root"):
        result = wrapper.step([AgentMessage(role="user", content="hello")], [])

    assert result == fallback_step
    assert primary.calls == 1
    assert fallback.calls == 1
    assert breaker.state is CircuitState.CLOSED

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    attributes = spans[0].attributes
    assert attributes is not None
    assert attributes["fallback_used"] is True


# ---------------------------------------------------------------------------
# `ResilientJudge`: success path, breaker-denied path, and single-failure-then-
# fallback-success path (marking `fallback_used`), for full branch coverage.
# ---------------------------------------------------------------------------


def test_successful_judge_never_touches_fallback() -> None:
    primary = _AlwaysSucceedsJudge(_judge_verdict())
    fallback = _AlwaysRaisesJudge(LLMTransportError("should never run"))
    breaker = _breaker(failure_threshold=1)
    wrapper = ResilientJudge(primary, fallback, breaker)

    result = wrapper.judge("rubric", "input", "output", ["fact"])

    assert result == _judge_verdict()
    assert primary.calls == 1
    assert fallback.calls == 0
    assert breaker.state is CircuitState.CLOSED


def test_judge_breaker_denied_skips_primary_entirely() -> None:
    fallback_verdict = _judge_verdict("FAIL")
    primary = _AlwaysRaisesJudge(LLMTransportError("should never run"))
    fallback = _AlwaysSucceedsJudge(fallback_verdict)
    breaker = _breaker(failure_threshold=1)
    other_primary = _AlwaysRaisesJudge(LLMTransportError("transport failed"))
    other_fallback = _AlwaysSucceedsJudge(fallback_verdict)
    warmup_wrapper = ResilientJudge(other_primary, other_fallback, breaker)
    warmup_wrapper.judge("rubric", "input", "output", ["fact"])
    assert breaker.state is CircuitState.OPEN

    wrapper = ResilientJudge(primary, fallback, breaker)
    result = wrapper.judge("rubric", "input", "output", ["fact"])

    assert result == fallback_verdict
    assert primary.calls == 0
    assert fallback.calls == 1


def test_single_judge_failure_falls_back_and_marks_span() -> None:
    bundle = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fallback_verdict = _judge_verdict("FAIL")
    primary = _AlwaysRaisesJudge(LLMTransportError("transport failed"))
    fallback = _AlwaysSucceedsJudge(fallback_verdict)
    breaker = _breaker(failure_threshold=5)
    wrapper = ResilientJudge(primary, fallback, breaker)

    with tracer.start_as_current_span("test-root"):
        result = wrapper.judge("rubric", "input", "output", ["fact"])

    assert result == fallback_verdict
    assert primary.calls == 1
    assert fallback.calls == 1
    assert breaker.state is CircuitState.CLOSED

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    attributes = spans[0].attributes
    assert attributes is not None
    assert attributes["fallback_used"] is True
