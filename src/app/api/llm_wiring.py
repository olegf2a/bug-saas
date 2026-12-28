"""Shared composition-root singletons for the production-guardrails decorator chain
(`design.md` Decision 1), consumed by `api/triage.py`'s `get_classifier`,
`api/knowledge.py`'s `get_answerer`, and `api/agents.py`'s `get_agent_llm` (task 6.1).

These are process-lifetime singletons, not per-request constructions, because their
whole purpose is to track state ACROSS requests:

- `get_circuit_breaker(key)`: one `CircuitBreaker` PER wrapped primary adapter (mirroring
  `circuit_breaker.py`'s own documented design -- a breaker tracks ONE provider's
  consecutive-failure history, so triage/knowledge/agent each need their OWN breaker,
  never shared across ports). `key` (e.g. `"triage"`/`"knowledge"`/`"agent"`) is what
  makes `@lru_cache` return a DIFFERENT memoized instance per port while still being a
  singleton *within* that port across requests.
- `get_rolling_budget_tracker()`: the OPPOSITE -- exactly ONE instance, shared across ALL
  THREE wired ports, because Decision 8's rolling budget pools a tenant's spend across
  every LLM-shaped call it makes, not per port.

`@lru_cache` mirrors `core/config.py`'s own `get_settings()` singleton convention:
constructed once per process on first call, reused for every subsequent request. A
per-request rebuild would reset the breaker's/tracker's state every single request,
making them completely useless.

The Redis-backed cache (task 4.3) is deliberately NOT wired here at all -- see
`api/triage.py`'s own wiring-site comment for why (caching stays off, see that task's
own reasoning).

Also shared here: `select_primary_and_fallback`, the one pure, branch-only piece of the
primary/fallback-provider selection each of the three composition roots needs (Anthropic
primary -> Ollama fallback when `llm_provider` is `"anthropic"`, and the inverse
otherwise). Each of `api/triage.py`/`api/knowledge.py`/`api/agents.py` builds both
providers' raw adapters (they differ in constructor arguments per port, so that part
cannot be shared) and bundles whatever it needs to carry through the chain -- the raw
adapter plus its model name and, where relevant, its static system prompt -- into one
opaque "choice" object per provider, then calls this function to decide which is primary
and which is fallback. Factoring just the decision into its own pure function (no I/O,
no branching left in the `Depends(...)` factory itself) keeps each factory's own
cyclomatic complexity low -- `make crap`'s CRAP gate squares CC, so collapsing what would
otherwise be a duplicated `if settings.llm_provider == "anthropic": ... else: ...` in
three different, hard-to-unit-test factories into one easily-unit-tested function matters
more than it looks like it would.
"""

from __future__ import annotations

from functools import lru_cache
from typing import TypeVar

from fastapi import Request

from app.adapters.llm.circuit_breaker import CircuitBreaker
from app.adapters.llm.rolling_budget_tracker import RollingBudgetTracker
from app.core.config import Settings, get_settings

_T = TypeVar("_T")


@lru_cache
def get_circuit_breaker(key: str) -> CircuitBreaker:
    """One memoized `CircuitBreaker` per `key` (one per wrapped port, e.g.
    `"triage"`/`"knowledge"`/`"agent"`), constructed once per process on first use.
    """
    settings = get_settings()
    return CircuitBreaker(
        failure_threshold=settings.circuit_breaker_failure_threshold,
        cooldown_seconds=settings.circuit_breaker_cooldown_seconds,
    )


@lru_cache
def get_rolling_budget_tracker() -> RollingBudgetTracker:
    """The ONE `RollingBudgetTracker` shared across every LLM-shaped port (triage,
    knowledge-query, agent-triage), per `design.md` Decision 8: a tenant's rolling
    budget pools spend across all of them, not one independent budget per port.
    """
    return RollingBudgetTracker(rolling_budget_usd=get_settings().rolling_budget_usd)


def resolve_tenant_id(request: Request) -> str | None:
    """`design.md` Decision 8: an opaque tenant/session id read from an optional
    `X-Tenant-Id` or `X-Session-Id` request header, checked in that order; `None` if
    neither is present, which lets every wrapper's own `tenant_id: str | None = None`
    default generate a fresh per-instance id instead (still functions, just without
    cross-request budget pooling for an uncooperative caller -- Decision 8's own
    documented, accepted limitation: this is a cost-control convenience, not a security
    boundary).
    """
    return request.headers.get("x-tenant-id") or request.headers.get("x-session-id")


def select_primary_and_fallback(
    settings: Settings, anthropic_choice: _T, ollama_choice: _T
) -> tuple[_T, _T]:
    """Return `(primary, fallback)` by `settings.llm_provider`: Anthropic primary ->
    Ollama fallback when `llm_provider` is `"anthropic"`, and the inverse otherwise --
    the same selection `get_classifier`/`get_answerer`/`get_agent_llm` already use for
    the raw (unwrapped) adapter, now reused for the whole decorator chain. `anthropic_
    choice`/`ollama_choice` are opaque to this function -- each call site decides what
    it needs to carry through (e.g. a `(raw_adapter, model, system_prompt)` tuple).
    """
    if settings.llm_provider == "anthropic":
        return anthropic_choice, ollama_choice
    return ollama_choice, anthropic_choice
