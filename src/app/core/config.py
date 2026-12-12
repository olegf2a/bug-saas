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


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
