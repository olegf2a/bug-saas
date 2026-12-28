"""A standalone, in-process rolling per-tenant budget tracker -- `openspec/changes/
production-guardrails/tasks.md` task 4.2, `llm-cost-control` spec's "A rolling budget
bounds spend across a user, session, or CI run" requirement.

This is step 2 of 3 for `budgeted_cached.py`'s plan (task 4.1's per-call cap gate was
step 1; task 4.3's Redis-backed deterministic-call cache is step 3): this module adds
the small standalone primitive that `budgeted_cached.py`'s four wrapper classes consume,
the same shape `circuit_breaker.py`'s `CircuitBreaker` already established for
`resilient.py`.

Design (`design.md` Decision 8):

- Unlike `CircuitBreaker` -- which, per its own module docstring, is one instance *per
  wrapped adapter* because each provider/port has its own independent failure history --
  a `RollingBudgetTracker` is the opposite: exactly ONE instance is shared across ALL FOUR
  `BudgetedCached*` wrapper classes. A tenant's rolling budget is meant to pool spend
  across every LLM-shaped call that tenant makes (triage, grounded-answer, agent, judge),
  not track four separate per-port budgets for the same tenant. The composition root
  (task 6.1, not built yet) is expected to construct exactly one `RollingBudgetTracker`
  and pass that same instance into every `BudgetedCached*` constructor, mirroring how
  `resilient.py`'s `ResilientTriageClassifier` etc. take a `breaker: CircuitBreaker`
  constructor parameter with no default -- there is no sensible standalone default for
  either primitive, so the composition root always supplies the shared instance(s).
- "In-process" (the task's own wording) means tracked spend lives only in a plain
  in-memory `dict` keyed by the opaque `tenant_id` from Decision 8 -- no Redis, no
  persistence across a process restart. That is an accepted limitation for what this is:
  a cost-control *convenience*, not a security boundary. Decision 8 already says so
  explicitly for `tenant_id` itself (a caller can evade its own rolling limit simply by
  varying the tenant id it sends), and the same caveat applies transitively to anything
  keyed by that id, including this tracker's in-memory totals.
- `check_and_reserve` takes the SAME worst-case estimated cost that `budgeted_cached.py`'s
  `_check_per_call_caps` already computes for the per-call cap check, so the caller never
  has to estimate cost twice for one call. That estimate is recorded unconditionally once
  a call is attempted through this gate -- regardless of whether the wrapped port then
  succeeds, fails, or (for `AgentLLMPort.step`) returns real post-call usage data. Using a
  different, more accurate accounting method for just that one port would leave a
  tenant's pooled rolling total inconsistent depending on which port it happened to call;
  recording the same worst-case estimate everywhere keeps accounting simple and uniform
  across all four ports. Over-counting (reserving worst case instead of actual spend) is
  also the conservative, safe-by-default direction for a budget cap to err in.
- The check (is there room?) and the record (reserve that room) happen as one atomic
  step under a lock -- that is exactly why the method is named `check_and_reserve` rather
  than exposing separate `check`/`record` methods: two separate calls would let two
  concurrent requests for the same tenant both pass the check before either records its
  spend, overshooting the configured limit. A single locked method closes that race.
"""

from __future__ import annotations

import threading

from app.ports import BudgetExceededError


class RollingBudgetTracker:
    """Tracks cumulative estimated spend per opaque `tenant_id` against one configured
    rolling budget, shared across every `BudgetedCached*` wrapper and every concurrent
    request. See module docstring for the design decisions behind this shape.
    """

    def __init__(self, rolling_budget_usd: float) -> None:
        self._rolling_budget_usd = rolling_budget_usd
        self._spend_by_tenant: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_and_reserve(self, tenant_id: str, estimated_cost_usd: float) -> None:
        """Raise `BudgetExceededError` (recording nothing) if `tenant_id`'s already-
        recorded cumulative spend plus `estimated_cost_usd` would exceed the configured
        rolling budget; otherwise add `estimated_cost_usd` into that tenant's cumulative
        total before returning. Guarded by a lock so the check-then-record pair is atomic
        across concurrent callers sharing this instance.
        """
        with self._lock:
            already_spent = self._spend_by_tenant.get(tenant_id, 0.0)
            projected_spend = already_spent + estimated_cost_usd
            if projected_spend > self._rolling_budget_usd:
                raise BudgetExceededError(
                    f"tenant already-recorded spend ${already_spent:.4f} plus this "
                    f"call's estimated cost ${estimated_cost_usd:.4f} would reach "
                    f"${projected_spend:.4f}, exceeding rolling_budget_usd cap "
                    f"${self._rolling_budget_usd:.4f}"
                )
            self._spend_by_tenant[tenant_id] = projected_spend
