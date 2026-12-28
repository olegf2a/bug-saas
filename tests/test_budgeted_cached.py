"""Tests for `app.adapters.llm.budgeted_cached` (tasks 4.1-4.3): a per-call budget cap
gate, a rolling per-tenant budget gate, and a Redis-backed exact-match cache for
deterministic calls, for `TriageClassifierPort`/`GroundedAnswererPort`/`AgentLLMPort`/
`JudgePort` -- matching `openspec/changes/production-guardrails/tasks.md` task 4.1's own
listed verification requirement ("unit tests for each cap being exceeded (provider never
called) and for a call within every cap proceeding normally"), task 4.2's own listed
verification requirement ("two calls each under the per-request cap together exceed the
rolling limit, with the second raising `BudgetExceededError` before its own provider
call"), task 4.3's own listed verification requirement ("a repeated deterministic call
is served from cache without invoking the wrapped port; a non-deterministic call never
consults the cache; a cache-unreachable condition degrades to always-miss rather than
raising"), and the `llm-cost-control` spec's "A single call cannot exceed its configured
cost or token caps", "A rolling budget bounds spend across a user, session, or CI run",
"An identical deterministic call is served from cache" and "A non-deterministic call is
never served from the deterministic cache" requirements.

Each of the three independent per-call caps (`max_input_tokens`, `max_output_tokens` via
`llm_max_output_tokens` misconfiguration, `max_request_cost_usd`) is exercised on its own,
with the other two caps configured to pass, against `BudgetedCachedTriageClassifier` and
`BudgetedCachedGroundedAnswerer` (the per-cap-check logic, `_check_per_call_caps`, is
shared and identical for all four wrappers, so `BudgetedCachedAgentLLM`/
`BudgetedCachedJudge` only get a single "within every cap, proceeds normally" smoke test
each rather than duplicating all four cases across all four ports). The rolling-budget
interaction (task 4.2) is likewise exercised once against `BudgetedCachedTriageClassifier`
only, plus a set of focused unit tests directly against `RollingBudgetTracker` itself,
since the rolling-check code path (`self._tracker.check_and_reserve(...)`) is identical
across all four wrappers. The caching behavior (task 4.3) is exercised against
`BudgetedCachedTriageClassifier` and `BudgetedCachedGroundedAnswerer` -- again, the
cache-lookup/store code path is identical across all four wrappers, so this is
sufficient without duplicating it four times over.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
import redis
from opentelemetry.sdk.trace import ReadableSpan

from app.adapters.cache.redis_cache import RedisExactCache
from app.adapters.llm.budgeted_cached import (
    BudgetedCachedAgentLLM,
    BudgetedCachedGroundedAnswerer,
    BudgetedCachedJudge,
    BudgetedCachedTriageClassifier,
)
from app.adapters.llm.rolling_budget_tracker import RollingBudgetTracker
from app.adapters.observability.tracing import (
    TracerProviderBundle,
    build_tracer_provider,
)
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, TokenUsage, ToolSpec
from app.models.bug_report import Kind, Source
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)
from app.ports import BudgetExceededError


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
        "llm_api_key": "sk-ant-test-key",  # pragma: allowlist secret
        "llm_model": "claude-haiku-4-5",
        "llm_timeout_seconds": 30,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _tracker(rolling_budget_usd: float = 1000.0) -> RollingBudgetTracker:
    """A fresh, generously-sized tracker for tests that only care about the per-call
    caps (task 4.1): $1000 is far beyond anything the small test inputs here could ever
    accumulate, so the new rolling-budget check (task 4.2) never interferes with these
    pre-existing tests.
    """
    return RollingBudgetTracker(rolling_budget_usd=rolling_budget_usd)


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _triage_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="scripted result",
        suggested_actions=["Check logs"],
        confidence=0.9,
        reasoning="Scripted for a budget-gate test.",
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


def _grounded_answer() -> GroundedAnswer:
    return GroundedAnswer(
        answer="scripted grounded answer", citations=[], insufficient_evidence=False
    )


def _agent_step() -> AgentStep:
    return AgentStep(
        final_answer="scripted step answer",
        usage=TokenUsage(prompt_tokens=10, completion_tokens=5),
    )


def _judge_verdict() -> JudgeVerdict:
    return JudgeVerdict(reasoning="scripted judge reasoning", verdict="PASS")


class _FakeRedisClient:
    """In-memory stand-in for `redis.Redis` (task 4.3's own listed verification
    requirement: "unit tests against a fake Redis client, no live Redis"), mirroring
    `tests/test_redis_cache.py`'s own fake: a plain dict, plus a switch to make both
    `get` and `set` raise `redis.ConnectionError`, simulating an unreachable Redis.
    """

    def __init__(self, *, raise_on_call: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.raise_on_call = raise_on_call

    def get(self, name: str) -> bytes | None:
        if self.raise_on_call:
            raise redis.ConnectionError("simulated connection failure")
        value = self.store.get(name)
        return value.encode("utf-8") if value is not None else None

    def set(self, name: str, value: str, *, ex: int) -> object:
        if self.raise_on_call:
            raise redis.ConnectionError("simulated connection failure")
        self.store[name] = value
        return True


def _cache(*, raise_on_call: bool = False) -> RedisExactCache:
    return RedisExactCache(
        "redis://unused", client=_FakeRedisClient(raise_on_call=raise_on_call)
    )


def _bundle() -> TracerProviderBundle:
    return build_tracer_provider(_settings())


def _finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]:
    exporter = bundle.in_memory_exporter
    assert exporter is not None
    return exporter.get_finished_spans()


# ---------------------------------------------------------------------------
# Small per-port doubles with a `calls` counter -- mirroring `tests/test_resilient.py`'s
# own "write the smallest fake needed" doubles -- used to prove the wrapped port is never
# invoked when a cap is exceeded.
# ---------------------------------------------------------------------------


class _CountingTriageClassifier:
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


class _CountingGroundedAnswerer:
    def __init__(self, result: GroundedAnswer) -> None:
        self._result = result
        self.calls = 0

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        self.calls += 1
        return self._result


class _CountingAgentLLM:
    def __init__(self, result: AgentStep) -> None:
        self._result = result
        self.calls = 0

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        self.calls += 1
        return self._result


class _CountingJudge:
    def __init__(self, result: JudgeVerdict) -> None:
        self._result = result
        self.calls = 0

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        self.calls += 1
        return self._result


# ---------------------------------------------------------------------------
# BudgetedCachedTriageClassifier
# ---------------------------------------------------------------------------


def test_triage_classify_max_input_tokens_exceeded_provider_never_called() -> None:
    wrapped = _CountingTriageClassifier(_triage_result())
    settings = _settings(max_input_tokens=5)  # other two caps left at safe defaults
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_input_tokens"):
        wrapper.classify("a" * 400, _metadata())

    assert wrapped.calls == 0


def test_triage_classify_max_output_tokens_misconfigured_provider_never_called() -> (
    None
):
    wrapped = _CountingTriageClassifier(_triage_result())
    settings = _settings(max_output_tokens=100, llm_max_output_tokens=1024)
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_output_tokens"):
        wrapper.classify("short ticket text", _metadata())

    assert wrapped.calls == 0


def test_triage_classify_max_request_cost_exceeded_provider_never_called() -> None:
    wrapped = _CountingTriageClassifier(_triage_result())
    settings = _settings(max_request_cost_usd=0.01)
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-opus-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_request_cost_usd"):
        wrapper.classify("short ticket text", _metadata())

    assert wrapped.calls == 0


def test_triage_classify_within_every_cap_proceeds_normally() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    returned = wrapper.classify("short ticket text", _metadata())

    assert returned == result
    assert wrapped.calls == 1


def test_triage_classify_stream_cap_exceeded_raises_before_any_event_yielded() -> None:
    wrapped = _CountingTriageClassifier(_triage_result())
    settings = _settings(max_input_tokens=5)
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_input_tokens"):
        list(wrapper.classify_stream("a" * 400, _metadata()))

    assert wrapped.calls == 0


def test_triage_classify_stream_within_every_cap_proceeds_normally() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    events = list(wrapper.classify_stream("short ticket text", _metadata()))

    assert wrapped.calls == 1
    assert events[-1].kind is TriageEventKind.DONE
    assert events[-1].result == result


# ---------------------------------------------------------------------------
# BudgetedCachedGroundedAnswerer
# ---------------------------------------------------------------------------


def test_answer_max_input_tokens_exceeded_provider_never_called() -> None:
    wrapped = _CountingGroundedAnswerer(_grounded_answer())
    settings = _settings(max_input_tokens=5)
    wrapper = BudgetedCachedGroundedAnswerer(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_input_tokens"):
        wrapper.answer("a" * 400, [_chunk()])

    assert wrapped.calls == 0


def test_answer_max_output_tokens_misconfigured_provider_never_called() -> None:
    wrapped = _CountingGroundedAnswerer(_grounded_answer())
    settings = _settings(max_output_tokens=100, llm_max_output_tokens=1024)
    wrapper = BudgetedCachedGroundedAnswerer(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_output_tokens"):
        wrapper.answer("short question", [_chunk()])

    assert wrapped.calls == 0


def test_answer_max_request_cost_exceeded_provider_never_called() -> None:
    wrapped = _CountingGroundedAnswerer(_grounded_answer())
    settings = _settings(max_request_cost_usd=0.01)
    wrapper = BudgetedCachedGroundedAnswerer(
        wrapped, settings, model="claude-opus-4-5", tracker=_tracker()
    )

    with pytest.raises(BudgetExceededError, match="max_request_cost_usd"):
        wrapper.answer("short question", [_chunk()])

    assert wrapped.calls == 0


def test_answer_within_every_cap_proceeds_normally() -> None:
    result = _grounded_answer()
    wrapped = _CountingGroundedAnswerer(result)
    settings = _settings()
    wrapper = BudgetedCachedGroundedAnswerer(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    returned = wrapper.answer("short question", [_chunk()])

    assert returned == result
    assert wrapped.calls == 1


# ---------------------------------------------------------------------------
# BudgetedCachedAgentLLM / BudgetedCachedJudge -- smoke tests only (the per-cap-exceeded
# logic is shared via `_check_per_call_caps` and already fully covered above).
# ---------------------------------------------------------------------------


def test_agent_step_within_every_cap_proceeds_normally() -> None:
    result = _agent_step()
    wrapped = _CountingAgentLLM(result)
    settings = _settings()
    wrapper = BudgetedCachedAgentLLM(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )
    messages = [AgentMessage(role="user", content="short agent message")]

    returned = wrapper.step(messages, [])

    assert returned == result
    assert wrapped.calls == 1


def test_judge_within_every_cap_proceeds_normally() -> None:
    result = _judge_verdict()
    wrapped = _CountingJudge(result)
    settings = _settings()
    wrapper = BudgetedCachedJudge(
        wrapped, settings, model="claude-haiku-4-5", tracker=_tracker()
    )

    returned = wrapper.judge(
        "rubric text", "input text", "output text", ["reference fact"]
    )

    assert returned == result
    assert wrapped.calls == 1


# ---------------------------------------------------------------------------
# Rolling per-tenant budget (task 4.2) -- the interaction through a wrapper (the task's
# own listed verification requirement), plus focused unit tests directly against
# `RollingBudgetTracker.check_and_reserve`. The rolling-check code path is identical
# across all four wrappers, so the wrapper-level interaction is exercised once, against
# `BudgetedCachedTriageClassifier`.
# ---------------------------------------------------------------------------


def test_triage_classify_two_calls_each_under_per_call_cap_exceed_rolling_budget() -> (
    None
):
    # "short ticket text" costs ~$0.0051 per call with these settings -- well within
    # the default per-request cap (`max_request_cost_usd=0.50`). A rolling budget of
    # $0.008 lets one such call through but not two.
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    shared_tracker = RollingBudgetTracker(rolling_budget_usd=0.008)
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=shared_tracker,
        tenant_id="tenant-rolling-budget-test",
    )

    first = wrapper.classify("short ticket text", _metadata())

    assert first == result
    assert wrapped.calls == 1

    with pytest.raises(BudgetExceededError, match="rolling_budget_usd"):
        wrapper.classify("short ticket text", _metadata())

    assert wrapped.calls == 1


def test_check_and_reserve_within_budget_succeeds_and_records_spend() -> None:
    tracker = RollingBudgetTracker(rolling_budget_usd=10.0)

    tracker.check_and_reserve("tenant-a", 4.0)

    with pytest.raises(BudgetExceededError, match="rolling_budget_usd"):
        tracker.check_and_reserve("tenant-a", 7.0)


def test_check_and_reserve_rejected_call_records_nothing() -> None:
    tracker = RollingBudgetTracker(rolling_budget_usd=10.0)
    tracker.check_and_reserve("tenant-a", 4.0)

    # This call alone would push cumulative spend to 4.0 + 8.0 = 12.0 > 10.0, so it must
    # be rejected and must NOT record anything.
    with pytest.raises(BudgetExceededError, match="rolling_budget_usd"):
        tracker.check_and_reserve("tenant-a", 8.0)

    # If the rejected call above had wrongly recorded its 8.0, cumulative spend would
    # already be 12.0 and this follow-up call (4.0 + 5.9 = 9.9 <= 10.0) would be
    # wrongly rejected too. It succeeding proves nothing was recorded on the rejection.
    tracker.check_and_reserve("tenant-a", 5.9)


def test_check_and_reserve_different_tenants_are_independent() -> None:
    tracker = RollingBudgetTracker(rolling_budget_usd=10.0)

    tracker.check_and_reserve("tenant-a", 9.0)
    # tenant-b's own budget is untouched by tenant-a's spend.
    tracker.check_and_reserve("tenant-b", 9.0)

    with pytest.raises(BudgetExceededError, match="rolling_budget_usd"):
        tracker.check_and_reserve("tenant-a", 2.0)
    with pytest.raises(BudgetExceededError, match="rolling_budget_usd"):
        tracker.check_and_reserve("tenant-b", 2.0)


# ---------------------------------------------------------------------------
# Redis-backed exact-match cache for deterministic calls (task 4.3). Exercised against
# `BudgetedCachedTriageClassifier` and `BudgetedCachedGroundedAnswerer` -- the
# cache-lookup/store code path is identical across all four wrappers.
# ---------------------------------------------------------------------------


def test_repeated_deterministic_classify_is_served_from_cache() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=_cache(),
    )

    first = wrapper.classify("short ticket text", _metadata())
    second = wrapper.classify("short ticket text", _metadata())

    assert wrapped.calls == 1  # the second call was served from cache
    assert second == first == result


def test_repeated_deterministic_answer_is_served_from_cache() -> None:
    result = _grounded_answer()
    wrapped = _CountingGroundedAnswerer(result)
    settings = _settings()
    wrapper = BudgetedCachedGroundedAnswerer(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=_cache(),
    )

    first = wrapper.answer("short question", [_chunk()])
    second = wrapper.answer("short question", [_chunk()])

    assert wrapped.calls == 1
    assert second == first == result


def test_repeated_deterministic_step_is_served_from_cache() -> None:
    result = _agent_step()
    wrapped = _CountingAgentLLM(result)
    settings = _settings()
    wrapper = BudgetedCachedAgentLLM(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=_cache(),
    )
    messages = [AgentMessage(role="user", content="short agent message")]

    first = wrapper.step(messages, [])
    second = wrapper.step(messages, [])

    assert wrapped.calls == 1
    assert second == first == result


def test_repeated_deterministic_judge_is_served_from_cache() -> None:
    result = _judge_verdict()
    wrapped = _CountingJudge(result)
    settings = _settings()
    wrapper = BudgetedCachedJudge(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=_cache(),
    )

    first = wrapper.judge(
        "rubric text", "input text", "output text", ["reference fact"]
    )
    second = wrapper.judge(
        "rubric text", "input text", "output text", ["reference fact"]
    )

    assert wrapped.calls == 1
    assert second == first == result


def test_non_deterministic_call_never_consults_the_cache() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=False,  # the default, spelled out here for clarity
        cache=_cache(),
    )

    wrapper.classify("short ticket text", _metadata())
    wrapper.classify("short ticket text", _metadata())

    assert wrapped.calls == 2  # both calls reached the wrapped port


def test_cache_unreachable_condition_degrades_to_always_miss() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=_cache(raise_on_call=True),
    )

    first = wrapper.classify("short ticket text", _metadata())
    second = wrapper.classify("short ticket text", _metadata())

    # Nothing raised, and every call (never found cached) reached the wrapped port.
    assert first == result
    assert second == result
    assert wrapped.calls == 2


def test_cache_hit_bypasses_the_budget_checks() -> None:
    result = _triage_result()
    wrapped = _CountingTriageClassifier(result)
    settings = _settings()
    # "short ticket text" costs ~$0.0051 per call with these settings -- a rolling
    # budget of $0.008 lets the first real call through but would reject a second one.
    shared_tracker = RollingBudgetTracker(rolling_budget_usd=0.008)
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=shared_tracker,
        tenant_id="tenant-cache-before-budget-test",
        deterministic=True,
        cache=_cache(),
    )

    first = wrapper.classify("short ticket text", _metadata())
    assert first == result
    assert wrapped.calls == 1

    # Without the cache, this second call would raise BudgetExceededError (proven by
    # test_triage_classify_two_calls_each_under_per_call_cap_exceed_rolling_budget
    # above, which uses the same rolling budget). Here it must succeed from cache
    # instead, without ever reaching the budget checks or the wrapped port again.
    second = wrapper.classify("short ticket text", _metadata())
    assert second == result
    assert wrapped.calls == 1


def test_cache_lookup_hit_and_miss_are_distinguishable_in_the_trace() -> None:
    wrapped = _CountingTriageClassifier(_triage_result())
    settings = _settings()
    cache = _cache()
    wrapper = BudgetedCachedTriageClassifier(
        wrapped,
        settings,
        model="claude-haiku-4-5",
        tracker=_tracker(),
        deterministic=True,
        cache=cache,
    )

    miss_bundle = _bundle()
    miss_tracer = miss_bundle.provider.get_tracer(__name__)
    with miss_tracer.start_as_current_span("test-root"):
        wrapper.classify("short ticket text", _metadata())

    miss_spans = _finished_spans(miss_bundle)
    assert len(miss_spans) == 1
    miss_attributes = miss_spans[0].attributes
    assert miss_attributes is not None
    assert miss_attributes["cache_hit"] is False

    hit_bundle = _bundle()
    hit_tracer = hit_bundle.provider.get_tracer(__name__)
    with hit_tracer.start_as_current_span("test-root"):
        wrapper.classify("short ticket text", _metadata())

    hit_spans = _finished_spans(hit_bundle)
    assert len(hit_spans) == 1
    hit_attributes = hit_spans[0].attributes
    assert hit_attributes is not None
    assert hit_attributes["cache_hit"] is True
