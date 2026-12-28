from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    database_url: SecretStr
    llm_provider: Literal["anthropic", "ollama"] = "anthropic"
    llm_max_output_tokens: int = 1024
    # No default would force every operator to configure LLM credentials just to start
    # the app, even if they never call the triage endpoint. "not-configured" fails loudly
    # at the first real LLM call (an auth error), not at startup.
    llm_api_key: SecretStr = SecretStr("not-configured")
    llm_model: str = "claude-haiku-4-5"
    llm_timeout_seconds: float = 30.0
    # Ollama's OpenAI-compatible endpoint; no credential is needed to reach a local instance.
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5:7b"

    # Embedding provider (hybrid-rag): independent of llm_provider above — embeddings and
    # chat generation are separate provider choices (design.md Decision 1/8).
    embedding_provider: Literal["ollama", "openai"] = "ollama"
    # Fixed regardless of provider so a single pgvector column width works for both.
    embedding_dim: int = 768
    ollama_embed_model: str = "nomic-embed-text"
    # Same "fails loudly at first real call, not at startup" rationale as llm_api_key above.
    openai_api_key: SecretStr = SecretStr("not-configured")
    openai_embed_model: str = "text-embedding-3-small"
    knowledge_runbooks_dir: str = "docs/runbooks"

    # Agent-triage (homework 7): the custom MCP server's Streamable HTTP endpoint.
    # Not a secret -- no credential is sent to reach it (see docs/security/threat-model.md).
    mcp_base_url: str = "http://localhost:8001/mcp"
    # Agent-triage safeguards (services/agent_runner.py): bounds on a single run, tunable
    # without a code change. Defaults match agent_runner.py's own DEFAULT_MAX_* constants.
    agent_max_steps: int = 8
    agent_max_total_tokens: int = 20000

    # Eval judge (evals-ci): independently overridable so the judge can run on a different
    # model than the system under test, avoiding self-enhancement bias (design.md Decision 4).
    # "" means "not set in the environment"; the validator below then defaults it to
    # llm_provider/llm_model, since a pydantic-settings field default can't reference another
    # field's resolved value directly.
    eval_judge_provider: str = ""
    eval_judge_model: str = ""

    @model_validator(mode="after")
    def _default_eval_judge_to_llm(self) -> "Settings":
        if not self.eval_judge_provider:
            self.eval_judge_provider = self.llm_provider
        if not self.eval_judge_model:
            self.eval_judge_model = self.llm_model
        return self

    # Production guardrails (design.md Decision 9): budget caps, circuit-breaker tuning,
    # cache TTL, tracing, and the Redis cache connection. Conservative defaults so a later
    # task's guardrail/tracing/cache logic is safe out of the box with no env configuration.

    # Hard per-call limits (checked before a call is made): exceeding any of these raises
    # BudgetExceededError instead of spending money on an oversized or runaway request.
    max_request_cost_usd: float = 0.50
    max_input_tokens: int = 50_000
    # Bounds what the budget gate allows before a provider request is even built; distinct
    # from llm_max_output_tokens above, which bounds the provider's own completion parameter.
    max_output_tokens: int = 4_096
    # Rolling cumulative spend allowed per tenant/session/CI-run scope (design.md Decision 8:
    # an opaque caller-supplied or generated id, not an auth identity).
    rolling_budget_usd: float = 5.00

    # Circuit breaker (per provider): consecutive failures before it opens, and how long it
    # stays OPEN before allowing one HALF_OPEN probe.
    circuit_breaker_failure_threshold: int = 5
    circuit_breaker_cooldown_seconds: float = 30.0

    # Redis-backed exact-match response cache: TTL for a cached entry.
    cache_ttl_seconds: int = 3600
    # A manual version string, part of the cache key (task 4.3): bump it by hand whenever
    # any adapter's prompt-building/instruction text changes materially, so old cache
    # entries built from the old prompt are never served against the new one.
    prompt_version: str = "v1"

    # Direct-prompt-injection input guard (task 5.2): a cheap CHARACTER-length pre-check
    # rejecting oversized input before even attempting hijack-phrase pattern matching.
    # Distinct from max_input_tokens above: that one is a cost/budget cap on ESTIMATED
    # TOKENS, checked by BudgetedCachedAdapter; this one is checked innermost, by
    # GuardrailedAdapter, before redaction or any pattern matching is attempted.
    injection_guard_max_chars: int = 20_000

    # Output guard (task 5.3): minimum contiguous, case-insensitive excerpt length (in
    # characters) treated as "substantial" evidence of a leaked system prompt in a
    # model's final answer -- not necessarily the whole prompt, just long enough that a
    # verbatim match can't be coincidence.
    output_guard_min_leak_chars: int = 40

    # Tracing (design.md Decision 3/9): whether raw prompt/response content is attached to
    # spans/logs at all. Content is still redacted either way by a separate scrubber; this
    # toggle only chooses metadata-only vs metadata+content.
    trace_content_enabled: bool = True
    # "" means no live OTLP endpoint configured, which selects an in-memory/no-op span
    # processor instead of real network export (design.md Decision 3) -- so tests and
    # `make check` never need a live collector.
    otel_exporter_endpoint: str = ""

    # Cache's Redis connection string (design.md Decision 7: additive to, not a replacement
    # for, REDIS_URL's existing Dramatiq-broker role -- one instance, two namespaced uses).
    redis_url: str = "redis://localhost:6379/0"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
