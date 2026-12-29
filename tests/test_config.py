import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def _set_required_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-test-key")
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "30")


def test_loads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    assert (
        Settings().database_url.get_secret_value()  # type: ignore[call-arg]
        == "postgresql+psycopg://u:p@localhost/db"
    )


def test_missing_database_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    _set_required_llm_env(monkeypatch)
    with pytest.raises(ValidationError):
        Settings()  # type: ignore[call-arg]


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()


def test_llm_provider_and_max_output_tokens_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MAX_OUTPUT_TOKENS", raising=False)

    settings = Settings()  # type: ignore[call-arg]

    assert settings.llm_provider == "anthropic"
    assert settings.llm_max_output_tokens == 1024


def test_llm_provider_and_max_output_tokens_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "2048")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.llm_provider == "ollama"
    assert settings.llm_max_output_tokens == 2048


def test_llm_api_key_model_timeout_load_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-real-looking-key")
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "45.5")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.llm_api_key.get_secret_value() == "sk-ant-real-looking-key"
    assert settings.llm_model == "claude-haiku-4-5"
    assert settings.llm_timeout_seconds == 45.5


def test_llm_api_key_model_timeout_default_when_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No LLM credentials configured must not block app startup for non-triage use."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)

    settings = Settings()  # type: ignore[call-arg]

    assert settings.llm_api_key.get_secret_value() == "not-configured"
    assert settings.llm_model == "claude-haiku-4-5"
    assert settings.llm_timeout_seconds == 30.0


def test_ollama_base_url_and_model_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    settings = Settings()  # type: ignore[call-arg]

    assert settings.ollama_base_url == "http://localhost:11434/v1"
    assert settings.ollama_model == "qwen2.5:7b"


def test_ollama_base_url_and_model_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://example-ollama:11434/v1")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3.1")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.ollama_base_url == "http://example-ollama:11434/v1"
    assert settings.ollama_model == "llama3.1"


def _clear_embedding_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "EMBEDDING_PROVIDER",
        "EMBEDDING_DIM",
        "OLLAMA_EMBED_MODEL",
        "OPENAI_API_KEY",
        "OPENAI_EMBED_MODEL",
        "KNOWLEDGE_RUNBOOKS_DIR",
    ):
        monkeypatch.delenv(name, raising=False)


def test_embedding_settings_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    _clear_embedding_env(monkeypatch)

    settings = Settings()  # type: ignore[call-arg]

    assert settings.embedding_provider == "ollama"
    assert settings.embedding_dim == 768
    assert settings.ollama_embed_model == "nomic-embed-text"
    assert settings.openai_api_key.get_secret_value() == "not-configured"
    assert settings.openai_embed_model == "text-embedding-3-small"
    assert settings.knowledge_runbooks_dir == "docs/runbooks"


def test_eval_judge_defaults_to_llm_provider_and_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("EVAL_JUDGE_PROVIDER", raising=False)
    monkeypatch.delenv("EVAL_JUDGE_MODEL", raising=False)

    settings = Settings()  # type: ignore[call-arg]

    assert settings.eval_judge_provider == settings.llm_provider == "ollama"
    assert settings.eval_judge_model == settings.llm_model == "claude-haiku-4-5"


def test_eval_judge_overridable_independently_of_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("EVAL_JUDGE_PROVIDER", "anthropic")
    monkeypatch.setenv("EVAL_JUDGE_MODEL", "claude-opus-4-1")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.llm_provider == "ollama"
    assert settings.llm_model == "claude-haiku-4-5"
    assert settings.eval_judge_provider == "anthropic"
    assert settings.eval_judge_model == "claude-opus-4-1"


def test_embedding_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    _set_required_llm_env(monkeypatch)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
    monkeypatch.setenv("EMBEDDING_DIM", "1536")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "mxbai-embed-large")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-real-looking-key")
    monkeypatch.setenv("OPENAI_EMBED_MODEL", "text-embedding-3-large")
    monkeypatch.setenv("KNOWLEDGE_RUNBOOKS_DIR", "docs/custom-runbooks")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.embedding_provider == "openai"
    assert settings.embedding_dim == 1536
    assert settings.ollama_embed_model == "mxbai-embed-large"
    assert settings.openai_api_key.get_secret_value() == "sk-real-looking-key"
    assert settings.openai_embed_model == "text-embedding-3-large"
    assert settings.knowledge_runbooks_dir == "docs/custom-runbooks"
