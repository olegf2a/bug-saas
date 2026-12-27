"""Generic LLM-port instrumentation: one root span per call through
`TriageClassifierPort`/`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort`, carrying cost,
token, latency and status detail -- `openspec/changes/production-guardrails/tasks.md` task
2.2, `llm-observability` spec's "A request produces a root span with cost and status" and
"Trace and log content is redacted and can be limited to metadata only" requirements.

Design (`design.md` Decisions 1/2/8):

- One generic implementation (`_traced_call`, a context manager) plus a thin per-port
  wrapper class per Port Protocol (`InstrumentedTriageClassifier`/
  `InstrumentedGroundedAnswerer`/`InstrumentedAgentLLM`/`InstrumentedJudge`) -- Decision 2's
  "one generic implementation... adapted per port by a thin per-port wrapper", not four
  hand-duplicated copies of the tracing logic itself.
- `_traced_call` just opens `tracer.start_as_current_span(name)` and lets OpenTelemetry's
  own context propagation decide whether the span is a root span (nothing already active)
  or a child (something already active) -- this module never tracks that itself.
  `TriageClassifierPort`/`JudgePort` calls land as a request's root span today since
  nothing wraps them yet; `GroundedAnswererPort`/`AgentLLMPort` calls will nest under an
  outer span once a later task (2.3/6.1) builds one around the knowledge-query/agent-run
  call paths -- not built here.
- `tenant_id`/`session_id`/`model`/`app_version` are constructor parameters on each
  wrapper, not method arguments: none of the four Port Protocols' method signatures carry
  them (design.md Decision 8 -- `tenant_id` is an opaque, caller-supplied or generated
  string, not an identity). `tenant_id`/`session_id` default to a fresh `uuid4()` per
  wrapper *instance* when not given, so every span from that instance still carries some
  id; a real per-request id is task 6.1's job (the composition root will construct a fresh
  wrapper per request with a real id, exactly how `api/agents.py`'s `get_agent_llm()`
  already constructs a fresh adapter per request today). `model` is required: the
  composition root already knows which model string the wrapped adapter was built with
  (e.g. `settings.llm_model`) and passes the same string here. `app_version` defaults to
  `"unknown"` -- this codebase has no app-version concept yet.
- Content redaction (`adapters/security/redaction.redact`) always runs on any input/output
  text before it is even considered for a span attribute; `Settings.trace_content_enabled`
  then decides whether the (already-redacted) text is attached at all. `False` means
  metadata-only (tokens/cost/latency/status/model/ids) -- never raw *or* redacted content.

Token/cost estimation (an explicit, already-made design choice -- see the task brief):
`TriageClassifierPort.classify`/`classify_stream`, `GroundedAnswererPort.answer`, and
`JudgePort.judge` expose no usage data in their return types, so their token counts are
*estimated* from text length (`_estimate_tokens`, the common ~4-chars-per-token rule of
thumb) and their cost is *estimated* from a small per-model $/1K-token rate table
(`_estimate_cost_usd`) -- an approximation, not exact billing data, exactly mirroring how
`evals/runner.py`'s `estimate_live_case_cost` already treats cost as an estimate elsewhere
in this codebase. `AgentLLMPort.step` is the one exception: it returns real
`AgentStep.usage.prompt_tokens`/`.completion_tokens`, used directly, with no estimation --
only its *cost* still comes from the same rate table, since no port returns real USD cost.

This module does not touch any of the six existing provider adapter classes
(`anthropic_classifier.py`, `ollama_classifier.py`, `anthropic_grounded_answerer.py`,
`ollama_grounded_answerer.py`, `anthropic_judge.py`, `ollama_judge.py`) and is not wired
into any composition root yet -- that is task 6.1.

Task 2.3 extends this module with two more thin wrappers following the exact same
`_traced_call`/constructor pattern -- `InstrumentedRetriever` (`RetrieverPort`, a
`"retrieval"`-kind span recording `top_k`/`hits`) and `InstrumentedToolExecutor`
(`ToolExecutorPort`, a `"tool-call"`-kind span recording `tool_name`/`outcome_status`) --
plus three new optional, currently-always-default attributes on the existing generation
spans (`cached_tokens`/`finish_reason`/`fallback_used`, see `_record_success`). Neither new
wrapper is wired into a composition root either, and no root span is opened around an
endpoint yet -- both are task 6.4, per the `llm-observability` spec's "Child spans record
retrieval, generation, and tool-call detail" requirement.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from opentelemetry.trace import Span, Status, StatusCode, Tracer

from app.adapters.security.redaction import redact
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, ToolResult, ToolSpec
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk, SearchQuery
from app.models.triage import TicketMetadata, TriageEvent, TriageEventKind, TriageResult
from app.ports import (
    AgentLLMPort,
    GroundedAnswererPort,
    JudgePort,
    LLMContractError,
    LLMTransportError,
    RetrieverPort,
    StorageUnavailable,
    ToolExecutionTransportError,
    ToolExecutorPort,
    TriageClassifierPort,
)

# ~4 chars per token is a common rough rule of thumb for English-ish text; not a real
# tokenizer count. Used only for the three ports whose return type carries no usage data.
_CHARS_PER_TOKEN = 4

# $/1K-token (input_rate, output_rate) placeholders for cost *estimation* only -- NOT real
# billing data. Deliberately small, conservative figures; extend this table rather than
# invent a precise pricing model for this task.
_MODEL_RATES_USD_PER_1K_TOKENS: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5": (0.001, 0.005),
    "claude-sonnet-4-5": (0.003, 0.015),
    "claude-opus-4-5": (0.015, 0.075),
}
# Safe default for a cloud-looking model name not in the table above.
_DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS = (0.002, 0.010)
# Ollama-style local models cost nothing to call.
_LOCAL_RATE_USD_PER_1K_TOKENS = (0.0, 0.0)

logger = logging.getLogger(__name__)


def _estimate_tokens(text: str) -> int:
    """Estimate a token count from `text`'s length using the ~4-chars-per-token rule of
    thumb (never zero, so an empty string still counts as at least one token) -- an
    approximation, not an exact tokenizer count. Only used for ports whose return type
    carries no real usage data (see module docstring).
    """
    return max(1, len(text) // _CHARS_PER_TOKEN)


def _is_local_model(model: str) -> bool:
    """True for a model name that looks Ollama-style/locally-hosted: either it uses
    Ollama's own `repo:tag` form (`qwen2.5:7b`, a colon is sufficient evidence on its own),
    or it simply isn't recognizable as a cloud-vendor name (`claude-*`/`gpt-*`/`o1-*`/
    `o3-*`/`gemini-*`) -- which also covers a bare local model name with no tag, e.g.
    `nomic-embed-text`.
    """
    if ":" in model:
        return True
    return not model.startswith(("claude-", "gpt-", "o1-", "o3-", "gemini-"))


def _estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate a call's cost in USD from `prompt_tokens`/`completion_tokens` and `model`'s
    $/1K-token rate: a known model uses `_MODEL_RATES_USD_PER_1K_TOKENS`'s entry, an
    unrecognized local-looking model (`_is_local_model`) costs `$0.0`, and an unrecognized
    cloud-looking model falls back to `_DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS`.

    This is an approximation for observability/budget purposes, not exact billing data --
    mirrors how `evals/runner.py`'s `estimate_live_case_cost` already treats cost as an
    estimate elsewhere in this codebase.
    """
    if model in _MODEL_RATES_USD_PER_1K_TOKENS:
        input_rate, output_rate = _MODEL_RATES_USD_PER_1K_TOKENS[model]
    elif _is_local_model(model):
        input_rate, output_rate = _LOCAL_RATE_USD_PER_1K_TOKENS
    else:
        input_rate, output_rate = _DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS
    return (prompt_tokens / 1000) * input_rate + (
        completion_tokens / 1000
    ) * output_rate


@contextmanager
def _traced_call(
    tracer: Tracer,
    span_name: str,
    settings: Settings,
    *,
    model: str,
    tenant_id: str,
    session_id: str,
    app_version: str,
    input_text: str,
) -> Iterator[Span]:
    """Open one span named `span_name` on `tracer`, attach request-identity metadata
    (`tenant_id`/`session_id`/`model`/`app_version`) plus the redacted `input_text` (only
    when `settings.trace_content_enabled` -- `redact()` always runs first regardless, so an
    unredacted value is never even considered for attachment), and yield the span for the
    caller's `with` body to attach its own success-path attributes to (output text, token
    counts, cost).

    Closes the span exactly once, whichever way the `with` body ends:
    - returns normally: `total_latency_ms` and `status="ok"` are recorded, plus OTel's own
      `StatusCode.OK`.
    - raises `LLMTransportError`/`LLMContractError`/`StorageUnavailable`/
      `ToolExecutionTransportError`: `total_latency_ms` and `status="error"` are recorded,
      OTel's own `Span.set_status(StatusCode.ERROR, ...)` is set and the real exception is
      recorded via `span.record_exception(...)`, then the same exception is re-raised
      unchanged so the caller still sees it -- never swallowed. `StorageUnavailable`
      (`RetrieverPort.retrieve`) and `ToolExecutionTransportError` (`ToolExecutorPort.execute`)
      are the two non-LLM failure types this same helper also needs to cover for task 2.3's
      `InstrumentedRetriever`/`InstrumentedToolExecutor` -- added to this one shared except
      clause rather than forking a second copy of the helper, since the closing behavior must
      be identical either way.

    `tracer.start_as_current_span` is used exactly as OpenTelemetry intends: its own context
    propagation decides whether this span is a root span or a child of whatever span is
    already active, which this helper never tracks itself (see module docstring).
    `record_exception`/`set_status_on_exception` are disabled on the span itself so this
    function is the single place deciding how an exception is recorded, instead of double-
    recording it via OTel's own default automatic behavior.

    Task 2.4 (`llm-observability` spec's "Telemetry export never fails or delays the
    response" requirement): `end_on_exit=False` stops `start_as_current_span`'s own `with`
    block from auto-calling `span.end()` on exit -- this function ends the span itself,
    explicitly, right after setting the above attributes/status on both the success and the
    error path, wrapped in its own `try/except Exception` that logs and swallows. Ending a
    span is what triggers the active `SpanProcessor` to export it (e.g.
    `SimpleSpanProcessor.on_end()` calling the configured exporter's `.export(...)`); a slow,
    unreachable, or erroring exporter must never raise out of this function and override or
    mask the wrapped call's real result (or real exception) -- it may only ever be logged.
    Context propagation (the span still being "current" for the duration of the `with` body,
    which every wrapper class's nesting already relies on) is unaffected by
    `end_on_exit=False`; only the automatic end-on-exit behavior is turned off.
    """
    start = time.monotonic()
    with tracer.start_as_current_span(
        span_name,
        record_exception=False,
        set_status_on_exception=False,
        end_on_exit=False,
    ) as span:
        span.set_attribute("tenant_id", tenant_id)
        span.set_attribute("session_id", session_id)
        span.set_attribute("app_version", app_version)
        span.set_attribute("model", model)
        if settings.trace_content_enabled:
            span.set_attribute("input_text", redact(input_text))
        try:
            yield span
        except (
            LLMTransportError,
            LLMContractError,
            StorageUnavailable,
            ToolExecutionTransportError,
        ) as exc:
            span.set_attribute("total_latency_ms", (time.monotonic() - start) * 1000)
            span.set_attribute("status", "error")
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            try:
                span.end()
            except Exception:
                logger.warning(
                    "telemetry export failed on %s", span_name, exc_info=True
                )
            raise
        else:
            span.set_attribute("total_latency_ms", (time.monotonic() - start) * 1000)
            span.set_attribute("status", "ok")
            span.set_status(Status(StatusCode.OK))
            try:
                span.end()
            except Exception:
                logger.warning(
                    "telemetry export failed on %s", span_name, exc_info=True
                )


def _record_success(
    span: Span,
    settings: Settings,
    *,
    model: str,
    output_text: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
    finish_reason: str | None = None,
    fallback_used: bool = False,
) -> None:
    """Attach a successful call's metadata attributes to `span`: token counts and an
    estimated `total_cost_usd` (always), plus the redacted `output_text` only when
    `settings.trace_content_enabled` -- `redact()` always runs first regardless of the
    flag, mirroring `_traced_call`'s `input_text` handling.

    `cached_tokens`/`finish_reason`/`fallback_used` (task 2.3, `llm-observability` spec's
    "Child spans record retrieval, generation, and tool-call detail" requirement) are
    always-present attributes on every generation span, but currently always carry their
    documented default: no port's return type exposes real cached-token counts or a
    finish reason today, so `cached_tokens` defaults to `0` and `finish_reason` is recorded
    as the sentinel `"unknown"` when not given (an OTel span attribute cannot hold `None`).
    `fallback_used` defaults to `False` and stays that way until task 3.3's
    `ResilientLLMAdapter` exists -- it is expected to set `fallback_used=True` directly on
    the already-open current span when a fallback adapter answers instead of the primary,
    rather than needing a new parameter threaded through every call site here.
    """
    span.set_attribute("prompt_tokens", prompt_tokens)
    span.set_attribute("completion_tokens", completion_tokens)
    span.set_attribute("cached_tokens", cached_tokens)
    span.set_attribute(
        "finish_reason", finish_reason if finish_reason is not None else "unknown"
    )
    span.set_attribute("fallback_used", fallback_used)
    span.set_attribute(
        "total_cost_usd", _estimate_cost_usd(model, prompt_tokens, completion_tokens)
    )
    if settings.trace_content_enabled:
        span.set_attribute("output_text", redact(output_text))


def _render_tool_calls(step: AgentStep) -> str:
    """A reasonable text rendering of an `AgentStep`'s `tool_calls`, used as the traced
    "output" when a step has no `final_answer` -- just enough to be useful in a trace, not
    a wire format.
    """
    return "; ".join(
        f"{call.tool_name}({call.tool_arguments})" for call in step.tool_calls
    )


class InstrumentedTriageClassifier:
    """`TriageClassifierPort` wrapper tracing `classify`/`classify_stream` as a
    `"triage.classify"` span. Token/cost are estimated from text length (module docstring)
    since `TriageResult` carries no usage data. Traced input is `ticket_text`; traced
    output is the result's `summary` + `reasoning`.
    """

    def __init__(
        self,
        wrapped: TriageClassifierPort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str,
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def _output_text(self, result: TriageResult) -> str:
        return f"{result.summary}\n{result.reasoning}"

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        with _traced_call(
            self._tracer,
            "triage.classify",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=ticket_text,
        ) as span:
            result = self._wrapped.classify(ticket_text, metadata)
            output_text = self._output_text(result)
            _record_success(
                span,
                self._settings,
                model=self._model,
                output_text=output_text,
                prompt_tokens=_estimate_tokens(ticket_text),
                completion_tokens=_estimate_tokens(output_text),
            )
            return result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        with _traced_call(
            self._tracer,
            "triage.classify",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=ticket_text,
        ) as span:
            for event in self._wrapped.classify_stream(ticket_text, metadata):
                yield event
                if event.kind is TriageEventKind.DONE:
                    result = event.result
                    if result is not None:
                        output_text = self._output_text(result)
                        _record_success(
                            span,
                            self._settings,
                            model=self._model,
                            output_text=output_text,
                            prompt_tokens=_estimate_tokens(ticket_text),
                            completion_tokens=_estimate_tokens(output_text),
                        )
                    return


class InstrumentedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper tracing `answer` as a `"knowledge.answer"` span.
    Token/cost are estimated from text length since `GroundedAnswer` carries no usage data.
    Traced input is `question` only -- `chunks` is out of scope for this task. Traced
    output is the result's `answer` text.
    """

    def __init__(
        self,
        wrapped: GroundedAnswererPort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str,
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        with _traced_call(
            self._tracer,
            "knowledge.answer",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=question,
        ) as span:
            result = self._wrapped.answer(question, chunks)
            _record_success(
                span,
                self._settings,
                model=self._model,
                output_text=result.answer,
                prompt_tokens=_estimate_tokens(question),
                completion_tokens=_estimate_tokens(result.answer),
            )
            return result


class InstrumentedAgentLLM:
    """`AgentLLMPort` wrapper tracing `step` as an `"agent.step"` span. Uses the real
    `AgentStep.usage.prompt_tokens`/`.completion_tokens` directly -- no estimation, unlike
    the other three wrappers -- since `AgentLLMPort.step` is the one port that already
    returns real usage. Traced input is a rendering of the last message in `messages` (its
    `content`); traced output is the step's `final_answer` when present, else a rendering
    of its `tool_calls`.
    """

    def __init__(
        self,
        wrapped: AgentLLMPort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str,
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        input_text = messages[-1].content if messages else ""
        with _traced_call(
            self._tracer,
            "agent.step",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=input_text,
        ) as span:
            step = self._wrapped.step(messages, tools)
            output_text = (
                step.final_answer
                if step.final_answer is not None
                else _render_tool_calls(step)
            )
            _record_success(
                span,
                self._settings,
                model=self._model,
                output_text=output_text,
                prompt_tokens=step.usage.prompt_tokens,
                completion_tokens=step.usage.completion_tokens,
            )
            return step


class InstrumentedJudge:
    """`JudgePort` wrapper tracing `judge` as an `"eval.judge"` span. Token/cost are
    estimated from text length since `JudgeVerdict` carries no usage data. Traced input is
    `rubric` + `input_text` combined; traced output is the verdict's `reasoning`.
    """

    def __init__(
        self,
        wrapped: JudgePort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str,
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        combined_input = f"{rubric}\n{input_text}"
        with _traced_call(
            self._tracer,
            "eval.judge",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=combined_input,
        ) as span:
            verdict = self._wrapped.judge(
                rubric, input_text, output_text, reference_facts
            )
            _record_success(
                span,
                self._settings,
                model=self._model,
                output_text=verdict.reasoning,
                prompt_tokens=_estimate_tokens(combined_input),
                completion_tokens=_estimate_tokens(verdict.reasoning),
            )
            return verdict


class InstrumentedRetriever:
    """`RetrieverPort` wrapper tracing `retrieve` as a `"retrieval"` span (task 2.3,
    `llm-observability` spec's "Child spans record retrieval, generation, and tool-call
    detail" requirement): records the requested `top_k` and the actual `hits` count.

    Unlike the four LLM-port wrappers above, there is no model concept for a retrieval
    call (`model` defaults to `"n/a"`, matching `design.md` Decision 8's "model-or-n/a"
    constructor-parameter shape) and no token/cost estimation applies at all -- `_record_success`
    is never called here. Traced input is `query.text` (redacted, only when
    `settings.trace_content_enabled`, via `_traced_call`'s own `input_text` handling); there
    is no natural-language "output" to trace -- the result is a list of chunks, not text --
    so no `output_text` attribute is attached.
    """

    def __init__(
        self,
        wrapped: RetrieverPort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str = "n/a",
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        with _traced_call(
            self._tracer,
            "retrieval",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=query.text,
        ) as span:
            result = self._wrapped.retrieve(query)
            span.set_attribute("top_k", query.top_k)
            span.set_attribute("hits", len(result))
            return result


class InstrumentedToolExecutor:
    """`ToolExecutorPort` wrapper tracing `execute` as a `"tool-call"` span (task 2.3,
    `llm-observability` spec's "Child spans record retrieval, generation, and tool-call
    detail" requirement): records `tool_name` and an `outcome_status` derived from
    `ToolResult.is_error` (`"ok"`/`"error"`) alongside the latency `_traced_call` already
    records on every span. `outcome_status` is a distinct attribute from `_traced_call`'s
    own generic `status` (which reflects whether the call itself raised, not whether the
    tool's own result reported a business-level error) -- reusing the `status` name would
    have the generic post-call `status="ok"` silently overwrite a business-level
    `ToolResult(is_error=True, ...)`'s outcome once the `with` body returns.

    Like `InstrumentedRetriever`, `model` defaults to `"n/a"` (no model concept for a tool
    call) and no token/cost estimation applies. Traced input is a rendering of `tool_name`
    and `arguments` (redacted, only when `settings.trace_content_enabled`) since that is
    the actual input to the call, not just its name (already its own attribute). There is
    no natural-language "output" to trace -- a `ToolResult` is already-formatted text, not
    free text worth redacting as a model-generated response -- so no `output_text`
    attribute is attached. `list_tools()` is plain metadata, not a traced "call" in the
    spec's sense, so it is delegated through unwrapped.
    """

    def __init__(
        self,
        wrapped: ToolExecutorPort,
        tracer: Tracer,
        settings: Settings,
        *,
        model: str = "n/a",
        tenant_id: str | None = None,
        session_id: str | None = None,
        app_version: str = "unknown",
    ) -> None:
        self._wrapped = wrapped
        self._tracer = tracer
        self._settings = settings
        self._model = model
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._session_id = session_id if session_id is not None else str(uuid4())
        self._app_version = app_version

    def list_tools(self) -> list[ToolSpec]:
        return self._wrapped.list_tools()

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        with _traced_call(
            self._tracer,
            "tool-call",
            self._settings,
            model=self._model,
            tenant_id=self._tenant_id,
            session_id=self._session_id,
            app_version=self._app_version,
            input_text=f"{tool_name}({arguments})",
        ) as span:
            result = self._wrapped.execute(tool_name, arguments)
            span.set_attribute("tool_name", tool_name)
            span.set_attribute("outcome_status", "error" if result.is_error else "ok")
            return result
