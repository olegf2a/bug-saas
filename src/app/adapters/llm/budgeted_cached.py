"""Per-call and rolling-per-tenant budget cap gates for `TriageClassifierPort`/
`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort` -- `openspec/changes/production-
guardrails/tasks.md` tasks 4.1-4.2, `llm-cost-control` spec's "A single call cannot
exceed its configured cost or token caps" and "A rolling budget bounds spend across a
user, session, or CI run" requirements.

This is steps 1-2 of 3 for this module (mirroring how `circuit_breaker.py`/task 3.2 was
written knowing `resilient.py`/task 3.3 would consume it): task 4.1 added the per-call
cap check (`_check_per_call_caps`); task 4.2 (this step) adds the rolling per-tenant
budget tracker, consuming the new standalone `RollingBudgetTracker` primitive from
`rolling_budget_tracker.py`. Task 4.3 will still add a Redis-backed exact-match cache for
deterministic calls (`"An identical deterministic call is served from cache"`) -- that is
not built here.

Design (`design.md` Decisions 1/2/8/9):

- One wrapper class per Port Protocol (`BudgetedCachedTriageClassifier`/
  `BudgetedCachedGroundedAnswerer`/`BudgetedCachedAgentLLM`/`BudgetedCachedJudge`),
  mirroring `adapters/observability/instrumented.py` (task 2.2) and `adapters/llm/
  resilient.py` (task 3.3): four thin classes sharing the same per-call logic via one
  private module-level helper (`_check_per_call_caps`), rather than one generic class with
  per-port configuration plumbing.
- `BudgetedCachedLLMAdapter`, per the decorator order
  `BudgetedCachedAdapter(ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(
  primary))))` (Decision 1), is the OUTERMOST of all four per-call decorators -- so a
  budget-exceeded call never reaches the breaker/tracing/guardrail layers, and no span is
  even opened for a call that is rejected before it would ever happen.
- Each wrapper's constructor takes `wrapped` (the next layer in, the same Port Protocol),
  `settings: Settings`, keyword-only `model: str`, keyword-only `tracker:
  RollingBudgetTracker` (required, no default -- mirroring `ResilientTriageClassifier`'s
  own required `breaker: CircuitBreaker` parameter in `resilient.py`: there is no
  sensible standalone default for a primitive the composition root is expected to share
  across every wrapper, so each constructor demands it explicitly), and keyword-only
  `tenant_id: str | None = None` (defaulting to a fresh `uuid4()` per instance when not
  given, stored as `self._tenant_id` -- the same convention
  `InstrumentedTriageClassifier.__init__` already uses). These classes do NOT catch
  exceptions raised by `wrapped`, do NOT touch any circuit breaker or cache (orthogonal
  concerns, tasks 3.3/4.3), and do NOT modify `wrapped`'s result -- they only gate the
  call before it happens and otherwise pass everything through unchanged.
- Per method, the per-call cap check (task 4.1) runs first and the rolling-budget check
  (task 4.2, via `self._tracker.check_and_reserve(self._tenant_id, estimated_cost)`) runs
  second, matching the order the two requirements appear in the `llm-cost-control` spec.
  `_check_per_call_caps` now returns the worst-case estimated cost it already computes
  internally so the rolling check can reuse it without estimating twice.
- Each port method's traced/estimated "input text" uses the exact same per-port convention
  `instrumented.py` already uses for its own tracing, so the budget gate's cost estimate
  stays consistent with what the trace later reports for the same call:
  - `TriageClassifierPort.classify`/`classify_stream`: `ticket_text`
  - `GroundedAnswererPort.answer`: `question` only -- `chunks` is out of scope for this
    task, exactly like `instrumented.py` already notes for its own tracing.
  - `AgentLLMPort.step`: `messages[-1].content if messages else ""`
  - `JudgePort.judge`: `f"{rubric}\\n{input_text}"`
- `classify_stream` is a generator: both checks (per-call cap, then rolling budget) are
  the first statements in the generator body, before `yield from
  self._wrapped.classify_stream(...)` -- this guarantees the wrapped port is never
  invoked if either check fails, exactly like `ResilientTriageClassifier.classify_stream`
  already does its own pre-check (`breaker.allow_request()`) before yielding.
"""

from __future__ import annotations

from collections.abc import Iterator
from uuid import uuid4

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


class BudgetedCachedTriageClassifier:
    """`TriageClassifierPort` wrapper gating `classify`/`classify_stream` on the per-call
    budget caps (task 4.1) and the rolling per-tenant budget (task 4.2). See module
    docstring for the shared per-call logic and the per-port input-text convention
    (`ticket_text`).
    """

    def __init__(
        self,
        wrapped: TriageClassifierPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        estimated_cost = _check_per_call_caps(self._settings, self._model, ticket_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        return self._wrapped.classify(ticket_text, metadata)

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        estimated_cost = _check_per_call_caps(self._settings, self._model, ticket_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        yield from self._wrapped.classify_stream(ticket_text, metadata)


class BudgetedCachedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper gating `answer` on the per-call budget caps (task
    4.1) and the rolling per-tenant budget (task 4.2). See module docstring for the
    shared per-call logic. Traced/estimated input is `question` only -- `chunks` is out
    of scope for this task, exactly like `instrumented.py` already notes for its own
    tracing.
    """

    def __init__(
        self,
        wrapped: GroundedAnswererPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        estimated_cost = _check_per_call_caps(self._settings, self._model, question)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        return self._wrapped.answer(question, chunks)


class BudgetedCachedAgentLLM:
    """`AgentLLMPort` wrapper gating `step` on the per-call budget caps (task 4.1) and
    the rolling per-tenant budget (task 4.2). See module docstring for the shared
    per-call logic. Estimated input is a rendering of the last message in `messages`
    (its `content`), the same convention `instrumented.py` already uses for its own
    tracing.
    """

    def __init__(
        self,
        wrapped: AgentLLMPort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        input_text = messages[-1].content if messages else ""
        estimated_cost = _check_per_call_caps(self._settings, self._model, input_text)
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        return self._wrapped.step(messages, tools)


class BudgetedCachedJudge:
    """`JudgePort` wrapper gating `judge` on the per-call budget caps (task 4.1) and the
    rolling per-tenant budget (task 4.2). See module docstring for the shared per-call
    logic. Estimated input is `rubric` + `input_text` combined, the same convention
    `instrumented.py` already uses for its own tracing.
    """

    def __init__(
        self,
        wrapped: JudgePort,
        settings: Settings,
        *,
        model: str,
        tracker: RollingBudgetTracker,
        tenant_id: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._settings = settings
        self._model = model
        self._tracker = tracker
        self._tenant_id = tenant_id if tenant_id is not None else str(uuid4())

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        combined_input = f"{rubric}\n{input_text}"
        estimated_cost = _check_per_call_caps(
            self._settings, self._model, combined_input
        )
        self._tracker.check_and_reserve(self._tenant_id, estimated_cost)
        return self._wrapped.judge(rubric, input_text, output_text, reference_facts)
