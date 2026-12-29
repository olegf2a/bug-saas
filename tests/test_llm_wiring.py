"""Smoke tests for `app.api.llm_wiring` (task 6.1): the shared composition-root
singletons `get_circuit_breaker`/`get_rolling_budget_tracker` and the `resolve_tenant_id`/
`select_primary_and_fallback` pure helpers, consumed by `api/triage.py`'s
`get_classifier`, `api/knowledge.py`'s `get_answerer`, and `api/agents.py`'s
`get_agent_llm`.

Deliberately does NOT go through the real `get_classifier()`/`get_answerer()`/
`get_agent_llm()` -- those open real DB sessions and rely on live settings, which is
task 6.3's integration-test job, not this one. This module only exercises the small,
dependency-free pieces `llm_wiring.py` itself owns.
"""

from __future__ import annotations

import pytest
from starlette.requests import Request

from app.adapters.llm.circuit_breaker import CircuitBreaker
from app.adapters.llm.rolling_budget_tracker import RollingBudgetTracker
from app.api.llm_wiring import (
    get_circuit_breaker,
    get_rolling_budget_tracker,
    resolve_tenant_id,
    select_primary_and_fallback,
)
from app.core.config import Settings, get_settings


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _request(headers: dict[str, str]) -> Request:
    scope = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
    }
    return Request(scope)


@pytest.fixture(autouse=True)
def _clear_singleton_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    """`get_circuit_breaker`/`get_rolling_budget_tracker` are `@lru_cache`d process-
    lifetime singletons by design (see `llm_wiring.py`'s own module docstring) -- clear
    the cache before each test so one test's calls don't leak into another's.
    `core.config.get_settings()` is the same kind of process-wide singleton (`Settings.
    database_url` has no default), so a real `DATABASE_URL` env var and its own cache
    clear are needed too, matching `tests/test_config.py`'s own pattern.
    """
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    get_settings.cache_clear()
    get_circuit_breaker.cache_clear()
    get_rolling_budget_tracker.cache_clear()


def test_get_circuit_breaker_is_a_singleton_per_key() -> None:
    first = get_circuit_breaker("triage")
    second = get_circuit_breaker("triage")

    assert first is second
    assert isinstance(first, CircuitBreaker)


def test_get_circuit_breaker_returns_different_instances_per_key() -> None:
    triage_breaker = get_circuit_breaker("triage")
    knowledge_breaker = get_circuit_breaker("knowledge")

    assert triage_breaker is not knowledge_breaker


def test_get_rolling_budget_tracker_is_a_process_wide_singleton() -> None:
    first = get_rolling_budget_tracker()
    second = get_rolling_budget_tracker()

    assert first is second
    assert isinstance(first, RollingBudgetTracker)


def test_resolve_tenant_id_reads_x_tenant_id_header() -> None:
    request = _request({"X-Tenant-Id": "tenant-1", "X-Session-Id": "session-1"})

    assert resolve_tenant_id(request) == "tenant-1"


def test_resolve_tenant_id_falls_back_to_x_session_id_header() -> None:
    request = _request({"X-Session-Id": "session-1"})

    assert resolve_tenant_id(request) == "session-1"


def test_resolve_tenant_id_returns_none_when_neither_header_is_present() -> None:
    request = _request({})

    assert resolve_tenant_id(request) is None


def test_select_primary_and_fallback_picks_anthropic_primary() -> None:
    settings = _settings(llm_provider="anthropic")

    primary, fallback = select_primary_and_fallback(settings, "anthropic", "ollama")

    assert (primary, fallback) == ("anthropic", "ollama")


def test_select_primary_and_fallback_picks_ollama_primary() -> None:
    settings = _settings(llm_provider="ollama")

    primary, fallback = select_primary_and_fallback(settings, "anthropic", "ollama")

    assert (primary, fallback) == ("ollama", "anthropic")
