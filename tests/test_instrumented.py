"""Tests for `app.adapters.observability.instrumented` (task 2.2): a successful call
through each of the 4 wrapper classes closes its span with a non-error status and a real
token/cost count; a failed call still closes its span with an error status and the original
exception still propagates; redaction runs on any content attached to a span; and
`trace_content_enabled=False` omits content attributes while keeping metadata ones --
matching `openspec/changes/production-guardrails/specs/llm-observability/spec.md`'s
requirements and the task's own listed verification requirements.
"""

import logging
from datetime import UTC, datetime

import pytest
from opentelemetry.sdk.trace import (
    ReadableSpan,
    SynchronousMultiSpanProcessor,
    TracerProvider,
)

from app.adapters.observability.instrumented import (
    InstrumentedAgentLLM,
    InstrumentedGroundedAnswerer,
    InstrumentedJudge,
    InstrumentedRetriever,
    InstrumentedToolExecutor,
    InstrumentedTriageClassifier,
)
from app.adapters.observability.tracing import (
    TracerProviderBundle,
    build_tracer_provider,
)
from app.core.config import Settings
from app.models.agent import (
    AgentMessage,
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolResult,
    ToolSpec,
)
from app.models.bug_report import Kind, Source
from app.models.judge import JudgeVerdict
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk, SearchQuery
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)
from app.ports import (
    LLMContractError,
    LLMTransportError,
    StorageUnavailable,
    ToolExecutionTransportError,
)
from tests.fakes import (
    FakeGroundedAnswerer,
    FakeRetriever,
    FakeToolExecutor,
    FakeTriageClassifier,
)

# Fake email fixture -- email-shaped, not API-key-shaped, so it never trips
# detect-secrets/detect-private-key (see tests/test_redaction.py's own note on this).
FAKE_EMAIL = "person@example.com"


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
        "llm_api_key": "sk-ant-test-key",  # pragma: allowlist secret
        "llm_model": "claude-haiku-4-5",
        "llm_timeout_seconds": 30,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _bundle(**settings_overrides: object) -> tuple[TracerProviderBundle, Settings]:
    settings = _settings(**settings_overrides)
    return build_tracer_provider(settings), settings


def _finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]:
    exporter = bundle.in_memory_exporter
    assert exporter is not None
    return exporter.get_finished_spans()


def _attrs(span: ReadableSpan) -> dict[str, object]:
    attributes = span.attributes
    assert attributes is not None
    return dict(attributes)


def _str_attr(span: ReadableSpan, key: str) -> str:
    value = _attrs(span)[key]
    assert isinstance(value, str)
    return value


def _num_attr(span: ReadableSpan, key: str) -> float:
    value = _attrs(span)[key]
    assert isinstance(value, int | float)
    return value


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _valid_triage_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="Login fails for all users",
        suggested_actions=["Check auth service logs"],
        confidence=0.9,
        reasoning="Stack trace points at the auth middleware.",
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


class _RaisingSpanProcessor(SynchronousMultiSpanProcessor):
    """Fake telemetry backend for task 2.4: overrides `on_end` (the hook a real
    `SimpleSpanProcessor`/`BatchSpanProcessor` calls to export a span, see
    `_traced_call`'s docstring) to always raise, simulating a slow/unreachable/erroring
    telemetry backend, instead of delegating to the registered sub-processors.

    Subclasses `SynchronousMultiSpanProcessor` (the exact type
    `TracerProvider(active_span_processor=...)` expects) rather than a plain
    `SpanProcessor`/`SpanExporter`, because a plain `SpanExporter` raising from `.export(...)`
    inside the installed `opentelemetry-sdk` version's own `SimpleSpanProcessor` is already
    caught and logged by that processor (and, one layer up, by the default
    `SynchronousMultiSpanProcessor.on_end` too) before it ever reaches `span.end()`'s caller
    -- verified empirically, that does not reproduce the failure this task guards against.
    Overriding `on_end` here instead (bypassing both of those catches) reproduces the real
    failure mode: without this task's fix, `span.end()` -- called implicitly by
    `start_as_current_span`'s own `with` block -- lets this exception escape and override the
    wrapped call's real result/exception; confirmed by running this exact processor against
    the pre-fix `_traced_call` during development.
    """

    def __init__(self) -> None:
        super().__init__()  # type: ignore[no-untyped-call]  # opentelemetry-sdk stub gap

    def on_end(self, span: ReadableSpan) -> None:
        raise RuntimeError("telemetry backend unreachable")


def _tracer_with_raising_processor() -> tuple[TracerProvider, Settings]:
    settings = _settings()
    provider = TracerProvider(active_span_processor=_RaisingSpanProcessor())
    return provider, settings


class _RaisingAgentLLM:
    """Smallest `AgentLLMPort` double that always raises -- `tests/fakes.py`'s
    `FakeAgentLLM` has no scripted way to raise `LLMTransportError`/`LLMContractError`
    (only `AssertionError` on exhaustion), so this is the "write the smallest fake
    needed" case for this port's error-path test.
    """

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        raise LLMTransportError("transport failed")


class _SucceedingAgentLLM:
    def __init__(self, step_result: AgentStep) -> None:
        self._step_result = step_result

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        return self._step_result


class _RaisingJudge:
    """Smallest `JudgePort` double that always raises -- same rationale as
    `_RaisingAgentLLM` above, `FakeJudgeLLM` has no scripted raise path either.
    """

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        raise LLMContractError("judge validation exhausted")


class _SucceedingJudge:
    def __init__(self, verdict: JudgeVerdict) -> None:
        self._verdict = verdict

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        return self._verdict


class _RaisingRetriever:
    """Smallest `RetrieverPort` double that always raises -- `tests/fakes.py`'s
    `FakeRetriever` has no scripted way to raise `StorageUnavailable`, same rationale as
    `_RaisingAgentLLM`/`_RaisingJudge` above.
    """

    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        raise StorageUnavailable("store unreachable")


class _RaisingToolExecutor:
    """Smallest `ToolExecutorPort` double that always raises on `execute` -- `tests/fakes.py`'s
    `FakeToolExecutor` has no scripted way to raise `ToolExecutionTransportError` (it only
    ever reports a tool-usage mistake as `ToolResult(is_error=True, ...)`), same rationale as
    `_RaisingAgentLLM`/`_RaisingJudge`/`_RaisingRetriever` above.
    """

    def list_tools(self) -> list[ToolSpec]:
        return []

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        raise ToolExecutionTransportError("plumbing unreachable")


# ---------------------------------------------------------------------------
# Successful calls: span closes with non-error status, real cost/token counts.
# ---------------------------------------------------------------------------


def test_successful_triage_classify_closes_span_with_ok_status_and_cost() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    result = wrapper.classify("the login button is broken", _metadata())

    assert result == _valid_triage_result()
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "triage.classify"
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _num_attr(span, "total_cost_usd") >= 0
    assert _num_attr(span, "prompt_tokens") > 0
    assert _num_attr(span, "completion_tokens") > 0
    assert _num_attr(span, "total_latency_ms") >= 0


def test_successful_triage_classify_stream_closes_one_span_at_done() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    events: list[TriageEvent] = list(
        wrapper.classify_stream("the login button is broken", _metadata())
    )

    assert events[-1].kind is TriageEventKind.DONE
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    assert _str_attr(spans[0], "status") == "ok"


def test_successful_knowledge_answer_closes_span_with_ok_status_and_cost() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    valid_answer = GroundedAnswer(
        answer="The fix is documented in the runbook.",
        citations=[Citation(chunk_id="chunk-1", quote="relevant evidence")],
        insufficient_evidence=False,
    )
    fake = FakeGroundedAnswerer(outcomes=[valid_answer])
    wrapper = InstrumentedGroundedAnswerer(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    result = wrapper.answer("how do I fix this?", [_chunk()])

    assert result == valid_answer
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "knowledge.answer"
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _num_attr(span, "total_cost_usd") >= 0


def test_successful_agent_step_closes_span_with_ok_status_and_real_usage() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    step_result = AgentStep(
        final_answer="Done.",
        usage=TokenUsage(prompt_tokens=42, completion_tokens=7),
    )
    fake = _SucceedingAgentLLM(step_result)
    wrapper = InstrumentedAgentLLM(fake, tracer, settings, model="claude-haiku-4-5")
    messages = [AgentMessage(role="user", content="please triage this")]

    result = wrapper.step(messages, [])

    assert result == step_result
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "agent.step"
    assert span.status.status_code.name == "OK"
    # Real usage, not an estimate.
    assert _num_attr(span, "prompt_tokens") == 42
    assert _num_attr(span, "completion_tokens") == 7
    assert _num_attr(span, "total_cost_usd") >= 0


def test_successful_agent_step_with_tool_calls_renders_output_text() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    step_result = AgentStep(
        tool_calls=[
            ToolCallRequest(
                call_id="c1", tool_name="lookup_recent_reports", tool_arguments={}
            )
        ],
        usage=TokenUsage(prompt_tokens=10, completion_tokens=2),
    )
    fake = _SucceedingAgentLLM(step_result)
    wrapper = InstrumentedAgentLLM(fake, tracer, settings, model="claude-haiku-4-5")

    result = wrapper.step([AgentMessage(role="user", content="go")], [])

    assert result == step_result
    spans = _finished_spans(bundle)
    assert "lookup_recent_reports" in _str_attr(spans[0], "output_text")


def test_successful_judge_closes_span_with_ok_status_and_cost() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    verdict = JudgeVerdict(reasoning="Matches the rubric.", verdict="PASS")
    fake = _SucceedingJudge(verdict)
    wrapper = InstrumentedJudge(fake, tracer, settings, model="claude-haiku-4-5")

    result = wrapper.judge("rubric text", "input text", "output text", [])

    assert result == verdict
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "eval.judge"
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _num_attr(span, "total_cost_usd") >= 0


# ---------------------------------------------------------------------------
# Failed calls: span still closes with error status, exception still propagates.
# ---------------------------------------------------------------------------


def test_failed_triage_classify_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    # Three "invalid" outcomes exhaust MAX_VALIDATION_ATTEMPTS (3), so the fake itself
    # raises LLMContractError -- the real, observable contract a provider adapter gives.
    fake = FakeTriageClassifier(outcomes=["invalid", "invalid", "invalid"])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    with pytest.raises(LLMContractError):
        wrapper.classify("the login button is broken", _metadata())

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.status.status_code.name == "ERROR"
    assert _str_attr(span, "status") == "error"
    assert span.events  # the exception was recorded
    assert any(event.name == "exception" for event in span.events)


def test_failed_knowledge_answer_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeGroundedAnswerer(
        outcomes=["bad_citation", "bad_citation", "bad_citation"]
    )
    wrapper = InstrumentedGroundedAnswerer(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    with pytest.raises(LLMContractError):
        wrapper.answer("how do I fix this?", [_chunk()])

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    assert spans[0].status.status_code.name == "ERROR"


def test_failed_agent_step_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    wrapper = InstrumentedAgentLLM(
        _RaisingAgentLLM(), tracer, settings, model="claude-haiku-4-5"
    )

    with pytest.raises(LLMTransportError):
        wrapper.step([AgentMessage(role="user", content="go")], [])

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.status.status_code.name == "ERROR"
    assert _str_attr(span, "status") == "error"


def test_failed_judge_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    wrapper = InstrumentedJudge(
        _RaisingJudge(), tracer, settings, model="claude-haiku-4-5"
    )

    with pytest.raises(LLMContractError):
        wrapper.judge("rubric", "input", "output", [])

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    assert spans[0].status.status_code.name == "ERROR"


# ---------------------------------------------------------------------------
# Redaction: a secret/PII value in input or output content never reaches a span.
# ---------------------------------------------------------------------------


def test_secret_in_input_is_redacted_before_reaching_span() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    wrapper.classify(f"please contact {FAKE_EMAIL} about this bug", _metadata())

    spans = _finished_spans(bundle)
    input_text = _str_attr(spans[0], "input_text")
    assert "[REDACTED_EMAIL]" in input_text
    assert FAKE_EMAIL not in input_text


def test_secret_in_output_is_redacted_before_reaching_span() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    answer_with_email = GroundedAnswer(
        answer=f"Contact {FAKE_EMAIL} for details.",
        citations=[Citation(chunk_id="chunk-1", quote="relevant evidence")],
        insufficient_evidence=False,
    )
    fake = FakeGroundedAnswerer(outcomes=[answer_with_email])
    wrapper = InstrumentedGroundedAnswerer(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    wrapper.answer("who do I contact?", [_chunk()])

    spans = _finished_spans(bundle)
    output_text = _str_attr(spans[0], "output_text")
    assert "[REDACTED_EMAIL]" in output_text
    assert FAKE_EMAIL not in output_text


# ---------------------------------------------------------------------------
# trace_content_enabled=False: metadata only, no content attributes at all.
# ---------------------------------------------------------------------------


def test_trace_content_disabled_omits_content_but_keeps_metadata() -> None:
    bundle, settings = _bundle(trace_content_enabled=False)
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    wrapper.classify(f"please contact {FAKE_EMAIL} about this bug", _metadata())

    spans = _finished_spans(bundle)
    attributes = _attrs(spans[0])
    assert "input_text" not in attributes
    assert "output_text" not in attributes
    # Metadata is still recorded.
    span = spans[0]
    assert _str_attr(span, "status") == "ok"
    assert _num_attr(span, "total_cost_usd") >= 0
    assert _num_attr(span, "prompt_tokens") > 0
    assert _num_attr(span, "completion_tokens") > 0
    assert _num_attr(span, "total_latency_ms") >= 0
    assert _str_attr(span, "model") == "claude-haiku-4-5"


# ---------------------------------------------------------------------------
# Constructor id defaults: tenant_id/session_id generated when not given.
# ---------------------------------------------------------------------------


def test_tenant_and_session_id_default_to_generated_uuids_when_not_given() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    wrapper.classify("ticket text", _metadata())

    span = _finished_spans(bundle)[0]
    assert _str_attr(span, "tenant_id")
    assert _str_attr(span, "session_id")
    assert _str_attr(span, "app_version") == "unknown"


def test_explicit_tenant_and_session_id_are_used_verbatim() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake,
        tracer,
        settings,
        model="claude-haiku-4-5",
        tenant_id="tenant-42",
        session_id="session-7",
        app_version="1.2.3",
    )

    wrapper.classify("ticket text", _metadata())

    span = _finished_spans(bundle)[0]
    assert _str_attr(span, "tenant_id") == "tenant-42"
    assert _str_attr(span, "session_id") == "session-7"
    assert _str_attr(span, "app_version") == "1.2.3"


# ---------------------------------------------------------------------------
# Task 2.3: InstrumentedRetriever (`RetrieverPort`) and InstrumentedToolExecutor
# (`ToolExecutorPort`), plus the new optional generation-span attributes.
# ---------------------------------------------------------------------------


def test_successful_retrieve_closes_span_with_top_k_and_hits() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeRetriever([_chunk(), _chunk(), _chunk()])
    wrapper = InstrumentedRetriever(fake, tracer, settings)

    result = wrapper.retrieve(SearchQuery(text="how do I fix this?", top_k=2))

    assert len(result) == 2
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "retrieval"
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _num_attr(span, "top_k") == 2
    assert _num_attr(span, "hits") == 2
    assert _num_attr(span, "total_latency_ms") >= 0
    assert "prompt_tokens" not in _attrs(span)
    assert "output_text" not in _attrs(span)


def test_failed_retrieve_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    wrapper = InstrumentedRetriever(_RaisingRetriever(), tracer, settings)

    with pytest.raises(StorageUnavailable):
        wrapper.retrieve(SearchQuery(text="how do I fix this?"))

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.status.status_code.name == "ERROR"
    assert _str_attr(span, "status") == "error"
    assert any(event.name == "exception" for event in span.events)
    # The call never returned, so no top_k/hits were ever recorded.
    assert "top_k" not in _attrs(span)
    assert "hits" not in _attrs(span)


def test_successful_tool_execute_closes_span_with_tool_name_status_and_latency() -> (
    None
):
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeToolExecutor(
        tools=[],
        results={"lookup_recent_reports": ToolResult(content="ok", is_error=False)},
    )
    wrapper = InstrumentedToolExecutor(fake, tracer, settings)

    result = wrapper.execute("lookup_recent_reports", {"limit": 5})

    assert result.is_error is False
    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == "tool-call"
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _str_attr(span, "tool_name") == "lookup_recent_reports"
    assert _str_attr(span, "outcome_status") == "ok"
    assert _num_attr(span, "total_latency_ms") >= 0


def test_tool_execute_reporting_business_error_records_error_outcome_status() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeToolExecutor(
        tools=[],
        results={"lookup_recent_reports": ToolResult(content="boom", is_error=True)},
    )
    wrapper = InstrumentedToolExecutor(fake, tracer, settings)

    result = wrapper.execute("lookup_recent_reports", {})

    assert result.is_error is True
    span = _finished_spans(bundle)[0]
    # The transport call itself did not raise, so the generic span `status` is still "ok" --
    # `outcome_status` is the distinct attribute carrying the business-level failure.
    assert span.status.status_code.name == "OK"
    assert _str_attr(span, "status") == "ok"
    assert _str_attr(span, "outcome_status") == "error"


def test_failed_tool_execute_closes_span_with_error_status_and_reraises() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    wrapper = InstrumentedToolExecutor(_RaisingToolExecutor(), tracer, settings)

    with pytest.raises(ToolExecutionTransportError):
        wrapper.execute("lookup_recent_reports", {})

    spans = _finished_spans(bundle)
    assert len(spans) == 1
    span = spans[0]
    assert span.status.status_code.name == "ERROR"
    assert _str_attr(span, "status") == "error"
    assert any(event.name == "exception" for event in span.events)
    assert "outcome_status" not in _attrs(span)


def test_tool_executor_list_tools_is_not_traced() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    tool_spec = ToolSpec(
        name="lookup_recent_reports",
        description="look up recent reports",
        parameters={},
        is_destructive=False,
    )
    fake = FakeToolExecutor(tools=[tool_spec], results={})
    wrapper = InstrumentedToolExecutor(fake, tracer, settings)

    result = wrapper.list_tools()

    assert result == [tool_spec]
    assert _finished_spans(bundle) == ()


def test_generation_span_defaults_cached_tokens_finish_reason_fallback_used() -> None:
    bundle, settings = _bundle()
    tracer = bundle.provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    wrapper.classify("the login button is broken", _metadata())

    span = _finished_spans(bundle)[0]
    assert _num_attr(span, "cached_tokens") == 0
    assert _str_attr(span, "finish_reason") == "unknown"
    attrs = _attrs(span)
    assert attrs["fallback_used"] is False


# ---------------------------------------------------------------------------
# Task 2.4: a telemetry-export failure never escapes `_traced_call` and never
# overrides the wrapped call's real result or real exception.
# ---------------------------------------------------------------------------


def test_successful_call_still_returns_result_when_exporter_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider, settings = _tracer_with_raising_processor()
    tracer = provider.get_tracer(__name__)
    fake = FakeTriageClassifier(outcomes=[_valid_triage_result()])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    with caplog.at_level(
        logging.WARNING, logger="app.adapters.observability.instrumented"
    ):
        result = wrapper.classify("the login button is broken", _metadata())

    # The wrapped port call's real result still comes back, with no exception raised on
    # account of the exporter -- even though every export attempt raised.
    assert result == _valid_triage_result()
    assert "telemetry export failed" in caplog.text


def test_failed_call_still_reraises_original_exception_when_exporter_raises(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider, settings = _tracer_with_raising_processor()
    tracer = provider.get_tracer(__name__)
    # Three "invalid" outcomes exhaust MAX_VALIDATION_ATTEMPTS (3), so the fake itself
    # raises LLMContractError -- the real, observable contract a provider adapter gives.
    fake = FakeTriageClassifier(outcomes=["invalid", "invalid", "invalid"])
    wrapper = InstrumentedTriageClassifier(
        fake, tracer, settings, model="claude-haiku-4-5"
    )

    # The original LLMContractError from the wrapped call must still be the exception the
    # caller sees -- not some exporter-related exception -- even though export also raised
    # on this call's error path.
    with (
        caplog.at_level(
            logging.WARNING, logger="app.adapters.observability.instrumented"
        ),
        pytest.raises(LLMContractError),
    ):
        wrapper.classify("the login button is broken", _metadata())

    assert "telemetry export failed" in caplog.text
