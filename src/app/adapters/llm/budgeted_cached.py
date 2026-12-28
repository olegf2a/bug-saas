"""Per-call and rolling-per-tenant budget cap gates, plus a Redis-backed exact-match
cache for deterministic calls, for `TriageClassifierPort`/`GroundedAnswererPort`/
`AgentLLMPort`/`JudgePort` -- `openspec/changes/production-guardrails/tasks.md` tasks
4.1-4.3, the `llm-cost-control` spec's "A single call cannot exceed its configured cost
or token caps", "A rolling budget bounds spend across a user, session, or CI run", "An
identical deterministic call is served from cache" and "A non-deterministic call is never
served from the deterministic cache" requirements.

This is step 3 of 3 for this module (task 4.1 added the per-call cap check,
`_check_per_call_caps`; task 4.2 added the rolling per-tenant budget tracker, consuming
`RollingBudgetTracker` from `rolling_budget_tracker.py`): task 4.3 (this step) adds the
Redis-backed exact-match cache, consuming the standalone `RedisExactCache` primitive
from `adapters/cache/redis_cache.py`. With this task the three-step plan this module's
earlier docstrings forecast is complete.

Design (`design.md` Decisions 1/2/7/8/9, resolving gaps between task 4.3's own wording
and the actual Port method signatures):

- **Caching is a property of the whole wrapped adapter instance, not of any single
  call.** No `TriageClassifierPort.classify`/`GroundedAnswererPort.answer`/
  `AgentLLMPort.step`/`JudgePort.judge` signature carries a "deterministic"/"temperature"
  argument, so there is no way to tell per call whether that call was made at
  temperature 0. Instead, each constructor takes a keyword-only `deterministic: bool =
  False` flag, decided once by whoever composes the wrapper (the composition root, task
  6.1) -- it is the composition root, not this module, that knows e.g. "the production
  triage classifier always calls at temperature 0" even though that fact actually lives
  inside the provider adapter below the Port boundary. The default `False` is the safe
  default: never cache unless explicitly told the underlying calls are deterministic.
- **Caching is optional per instance, unlike the rolling budget tracker.** Each
  constructor also takes a keyword-only `cache: RedisExactCache | None = None`. Unlike
  `tracker: RollingBudgetTracker` (task 4.2, required, no default -- budget enforcement is
  a universal safety mechanism every call needs), caching is an opt-in performance
  optimization the composition root enables only for the ports/models it knows are safe
  to cache. Because both new parameters default to "off" (`deterministic=False`,
  `cache=None`), every new code path this task adds is a no-op for any code built against
  the task 4.1/4.2 constructors -- none of the existing tests in
  `tests/test_budgeted_cached.py` needed to change.
- **Cache lookup happens before the budget checks, not after.** A cache hit costs
  nothing -- no provider call happens -- so it would be wrong to let an already-exhausted
  rolling budget or an over-cap input block a free cache hit. Per method, when
  `deterministic=True` and `cache` is configured: (1) compute the cache key and look it
  up; on a hit, deserialize and return the cached result immediately -- neither
  `_check_per_call_caps` nor `tracker.check_and_reserve` runs, and the wrapped port is
  never called. (2) On a miss (or whenever not deterministic, or no cache configured at
  all), fall through to exactly the pre-task-4.3 flow unchanged -- per-call cap check,
  rolling-budget check, call the wrapped port -- and, only on that path, when
  deterministic+cache, store the fresh result afterward under the same key before
  returning it.
- **The cache key hashes the full relevant argument set as one unit, not two separate
  "prompt" and "context" hashes.** Task 4.3's own wording describes the key as `(normalized
  prompt, model, prompt_version, context_hash, tenant_id)`, but no Port method signature
  cleanly splits a single "prompt" string from "context": `classify` has `ticket_text`
  *and* `metadata`, `answer` has `question` *and* `chunks`, `step` has `messages` *and*
  `tools`, `judge` has `rubric`/`input_text`/`output_text`/`reference_facts`. Nothing
  about cache correctness depends on hashing prompt and context as two separate
  components -- only on the key being a deterministic function of every input that
  affects the output. `_cache_key` below hashes `model` + `prompt_version` + `tenant_id`
  + every remaining call-defining argument (each turned into a stable `repr()`) into one
  SHA-256 digest, rather than two separate hashes. This is simpler, and if anything safer:
  it is harder to accidentally omit an input dimension from the key (which would risk a
  false cache hit across two genuinely different calls) when every call-defining argument
  goes through the same `*parts` list, than when splitting them by hand into exactly two
  named hashes. `tenant_id` is included so a cache entry never leaks across tenants,
  matching the scoping `RollingBudgetTracker` already uses (Decision 8).
- **`classify_stream` is explicitly out of scope for caching in this task.** Caching a
  generator would require buffering and replaying its full event sequence -- real added
  complexity for a method whose whole purpose is incremental delivery -- and task 4.3's
  own listed verification doesn't exercise streaming at all. `classify_stream` keeps
  exactly its task 4.1/4.2 behavior (per-call cap check, rolling-budget check, delegate to
  wrapped) with zero cache-related code added. This is a deliberate scope decision, not an
  oversight.
- **`cache_hits` visibility is a per-lookup span attribute, not a running counter.**
  `_mark_cache_lookup`, mirroring `resilient.py`'s `_mark_fallback_used`/
  `_mark_degraded_response` pattern, sets `cache_hit=True`/`False` on whatever span is
  currently active, once per lookup attempt (every lookup, hit or miss, per the
  `llm-cost-control` spec's "Every lookup against this cache, hit or miss, SHALL be
  counted"). There is no true running counter across multiple lookups inside one span --
  only the last lookup's hit/miss on whatever span happens to be current at that moment.
  That is an accepted scoping simplification, the same kind earlier tasks in this session
  documented rather than silently guessing at something grander: in production this
  attribute lands on `TracingMiddleware`'s per-request root span (task 2.5), where each
  request normally makes at most one cacheable call anyway; a richer "N hits out of M
  lookups across this span" aggregate is not built here.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from uuid import uuid4

from opentelemetry import trace

from app.adapters.cache.redis_cache import RedisExactCache
from app.adapters.llm.cost_estimation import estimate_cost_usd, estimate_tokens
from app.adapters.llm.rolling_budget_tracker import RollingBudgetTracker
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, ToolSpec
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import TicketMetadata, TriageEvent, TriageResult
from app.ports import (
    AgentLLMPort,
    BudgetExceededError,
    GroundedAnswererPort,
    JudgePort,
    TriageClassifierPort,
)


def _check_per_call_caps(settings: Settings, model: str, input_text: str) -> float:
    """Pre-call budget gate (task 4.1, `llm-cost-control` spec's "A single call cannot
    exceed its configured cost or token caps" requirement). Three independent checks, any
    one of which raises `BudgetExceededError` before the wrapped port is ever called;
    returns the estimated worst-case cost it computed so callers (the rolling-budget
    check, task 4.2) don't need to estimate it a second time:

    1. `max_input_tokens`: `input_text`'s estimated token count (the exact per-port input
       convention `instrumented.py` already uses for tracing, kept consistent here) must
       not exceed it.
    2. `max_output_tokens`: no Port method accepts a per-call output-token-limit argument,
       so there is nothing dynamic to check per call -- instead this checks the system's
       actually-configured provider completion ceiling, `settings.llm_max_output_tokens`,
       against this budget policy's cap. A static, call-independent sanity check: if the
       provider is configured to generate more tokens than the budget policy allows, every
       call through this gate fails the same way until the misconfiguration is fixed.
    3. `max_request_cost_usd`: the worst-case cost of this call, assuming the provider
       actually generates up to `settings.llm_max_output_tokens` tokens (the real ceiling
       the provider call is configured with), must not exceed it.

    None of these messages ever carries the caller's actual input text, ticket content, or
    a secret -- only setting names and numbers, matching every other error in `ports.py`.
    """
    estimated_input_tokens = estimate_tokens(input_text)
    if estimated_input_tokens > settings.max_input_tokens:
        raise BudgetExceededError(
            f"estimated input tokens {estimated_input_tokens} exceed max_input_tokens "
            f"cap {settings.max_input_tokens}"
        )
    if settings.llm_max_output_tokens > settings.max_output_tokens:
        raise BudgetExceededError(
            f"configured llm_max_output_tokens {settings.llm_max_output_tokens} exceeds "
            f"max_output_tokens cap {settings.max_output_tokens}"
        )
    estimated_cost = estimate_cost_usd(
        model, estimated_input_tokens, settings.llm_max_output_tokens
    )
    if estimated_cost > settings.max_request_cost_usd:
        raise BudgetExceededError(
            f"estimated worst-case cost ${estimated_cost:.4f} exceeds "
            f"max_request_cost_usd cap ${settings.max_request_cost_usd:.4f}"
        )
    return estimated_cost


def _normalize_text(text: str) -> str:
    """Collapse all whitespace runs in `text` to single spaces and strip leading/
    trailing whitespace, so trivial formatting differences (extra blank lines, doubled
    spaces, ...) in otherwise-identical input still produce the same cache key.
    """
    return " ".join(text.split())


def _cache_key(model: str, prompt_version: str, tenant_id: str, *parts: object) -> str:
    """Hash `model`, `prompt_version`, `tenant_id` and every remaining call-defining
    argument in `parts` (each turned into its stable `repr()`) into one SHA-256 hex
    digest. See the module docstring for why this is one combined hash rather than the
    two separate "prompt hash"/"context hash" the task's own wording describes: every
    input that affects the call's output goes through the same `*parts` list, so nothing
    can be silently left out of the key.
    """
    raw = "|".join([model, prompt_version, tenant_id, *(repr(p) for p in parts)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _mark_cache_lookup(hit: bool) -> None:
    """Set `cache_hit=True`/`False` on whatever span is currently active (the
    `llm-cost-control` spec's "Every lookup against this cache, hit or miss, SHALL be
    counted" requirement, surfaced through the tracing module per task 2.3). Called once
    per lookup attempt, both on a hit and on a miss. Same "a non-recording span silently
    accepts the attribute set" caveat as `resilient.py`'s `_mark_fallback_used`: a no-op-
    looking call outside `TracingMiddleware` or a test that opened no span, exactly as
    expected. There is no running counter across multiple lookups in one span -- see the
    module docstring's scoping note.
    """
    trace.get_current_span().set_attribute("cache_hit", hit)


class BudgetedCachedTriageClassifier:
    """`TriageClassifierPort` wrapper gating `classify`/`classify_stream` on the per-call
    budget caps (task 4.1) and the rolling per-tenant budget (task 4.2), and serving
    `classify` from a Redis-backed exact-match cache (task 4.3) when `deterministic=True`
    and `cache` is configured. See module docstring for the shared per-call logic, the
    cache-before-budget-checks ordering, and the per-port input-text convention
    (`ticket_text`). `classify_stream` is unchanged by task 4.3 (caching a generator is
    out of scope -- see module docstring).
    """

    def __init__(
        self,
        wrapped: TriageClassifierPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
        deterministic: bool = False,
        cache: RedisExactCache | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._deterministic = deterministic
        self._cache = cache

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        cache_key: str | None = None
        if self._deterministic and self._cache is not None:
            cache_key = _cache_key(
                self._model,
                self._settings.prompt_version,
                self._tenant_id,
                _normalize_text(ticket_text),
                metadata,
            )
            cached = self._cache.get(cache_key)
            _mark_cache_lookup(cached is not None)
            if cached is not None:
                return TriageResult.model_validate_json(cached)
        estimated_cost = _check_per_call_caps(self._settings, self._model, ticket_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        result = self._wrapped.classify(ticket_text, metadata)
        if cache_key is not None and self._cache is not None:
            self._cache.set(
                cache_key, result.model_dump_json(), self._settings.cache_ttl_seconds
            )
        return result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        estimated_cost = _check_per_call_caps(self._settings, self._model, ticket_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        yield from self._wrapped.classify_stream(ticket_text, metadata)


class BudgetedCachedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper gating `answer` on the per-call budget caps (task
    4.1) and the rolling per-tenant budget (task 4.2), and serving it from a Redis-backed
    exact-match cache (task 4.3) when `deterministic=True` and `cache` is configured. See
    module docstring for the shared per-call logic and the cache-before-budget-checks
    ordering. Traced/estimated input is `question` only -- `chunks` is out of scope for
    budget estimation (matching `instrumented.py`'s own tracing convention) but is still
    included in the cache key below, since it is a call-defining argument.
    """

    def __init__(
        self,
        wrapped: GroundedAnswererPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
        deterministic: bool = False,
        cache: RedisExactCache | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._deterministic = deterministic
        self._cache = cache

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        cache_key: str | None = None
        if self._deterministic and self._cache is not None:
            cache_key = _cache_key(
                self._model,
                self._settings.prompt_version,
                self._tenant_id,
                _normalize_text(question),
                chunks,
            )
            cached = self._cache.get(cache_key)
            _mark_cache_lookup(cached is not None)
            if cached is not None:
                return GroundedAnswer.model_validate_json(cached)
        estimated_cost = _check_per_call_caps(self._settings, self._model, question)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        result = self._wrapped.answer(question, chunks)
        if cache_key is not None and self._cache is not None:
            self._cache.set(
                cache_key, result.model_dump_json(), self._settings.cache_ttl_seconds
            )
        return result


class BudgetedCachedAgentLLM:
    """`AgentLLMPort` wrapper gating `step` on the per-call budget caps (task 4.1) and
    the rolling per-tenant budget (task 4.2), and serving it from a Redis-backed
    exact-match cache (task 4.3) when `deterministic=True` and `cache` is configured. See
    module docstring for the shared per-call logic and the cache-before-budget-checks
    ordering. Estimated/normalized input is a rendering of the last message in `messages`
    (its `content`), the same convention `instrumented.py` already uses for its own
    tracing; the cache key also includes the full `messages` list and `tools`, since the
    whole conversation history (not just the newest message) affects the model's output.
    """

    def __init__(
        self,
        wrapped: AgentLLMPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
        deterministic: bool = False,
        cache: RedisExactCache | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._deterministic = deterministic
        self._cache = cache

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        input_text = messages[-1].content if messages else ""
        cache_key: str | None = None
        if self._deterministic and self._cache is not None:
            cache_key = _cache_key(
                self._model,
                self._settings.prompt_version,
                self._tenant_id,
                _normalize_text(input_text),
                messages,
                tools,
            )
            cached = self._cache.get(cache_key)
            _mark_cache_lookup(cached is not None)
            if cached is not None:
                return AgentStep.model_validate_json(cached)
        estimated_cost = _check_per_call_caps(self._settings, self._model, input_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        result = self._wrapped.step(messages, tools)
        if cache_key is not None and self._cache is not None:
            self._cache.set(
                cache_key, result.model_dump_json(), self._settings.cache_ttl_seconds
            )
        return result


class BudgetedCachedJudge:
    """`JudgePort` wrapper gating `judge` on the per-call budget caps (task 4.1) and the
    rolling per-tenant budget (task 4.2), and serving it from a Redis-backed exact-match
    cache (task 4.3) when `deterministic=True` and `cache` is configured. See module
    docstring for the shared per-call logic and the cache-before-budget-checks ordering.
    Estimated/normalized input is `rubric` + `input_text` combined, the same convention
    `instrumented.py` already uses for its own tracing; the cache key also includes
    `output_text` and `reference_facts`, since both affect the judge's verdict.
    """

    def __init__(
        self,
        wrapped: JudgePort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
        deterministic: bool = False,
        cache: RedisExactCache | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())
        self._deterministic = deterministic
        self._cache = cache

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        combined_input = f"{rubric}\n{input_text}"
        cache_key: str | None = None
        if self._deterministic and self._cache is not None:
            cache_key = _cache_key(
                self._model,
                self._settings.prompt_version,
                self._tenant_id,
                _normalize_text(combined_input),
                output_text,
                reference_facts,
            )
            cached = self._cache.get(cache_key)
            _mark_cache_lookup(cached is not None)
            if cached is not None:
                return JudgeVerdict.model_validate_json(cached)
        estimated_cost = _check_per_call_caps(
            self._settings, self._model, combined_input
        )
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        result = self._wrapped.judge(rubric, input_text, output_text, reference_facts)
        if cache_key is not None and self._cache is not None:
            self._cache.set(
                cache_key, result.model_dump_json(), self._settings.cache_ttl_seconds
            )
        return result
