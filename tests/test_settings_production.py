from app.core.config import Settings


def test_production_guardrail_settings_default_safely() -> None:
    """New guardrail/observability/cache settings load with safe defaults.

    No corresponding env var is set here, so each field must fall back to the
    documented conservative default declared in `Settings` (design.md Decision 9).
    """
    settings = Settings(
        database_url="postgresql://user:pass@host/db",  # type: ignore[arg-type]
        llm_api_key="sk-ant-test-key",  # type: ignore[arg-type]
        llm_model="claude-haiku-4-5",
        llm_timeout_seconds=30,
    )

    assert settings.max_request_cost_usd == 0.50
    assert settings.max_input_tokens == 50_000
    assert settings.max_output_tokens == 4_096
    assert settings.rolling_budget_usd == 5.00

    assert settings.circuit_breaker_failure_threshold == 5
    assert settings.circuit_breaker_cooldown_seconds == 30.0

    assert settings.cache_ttl_seconds == 3600

    assert settings.trace_content_enabled is True
    assert settings.otel_exporter_endpoint == ""

    assert settings.redis_url == "redis://localhost:6379/0"
