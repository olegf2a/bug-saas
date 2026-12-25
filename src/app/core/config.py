from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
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


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
