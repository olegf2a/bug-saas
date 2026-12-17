"""Ollama- and OpenAI-backed implementations of `EmbeddingPort`, via the `openai` SDK.

Implements `openspec/changes/hybrid-rag/tasks.md` task group 4 (Embedding adapters) and
`design.md` Decision 1: both adapters request a fixed `EMBEDDING_DIM` (default 768) so a
single `pgvector` column width works regardless of which provider indexed a chunk.

Mirrors the existing chat adapters' conventions (`app.adapters.llm.ollama_classifier`,
`app.adapters.llm.anthropic_classifier`):
- Same `openai.OpenAI` client pattern: `OllamaEmbeddingAdapter` points at
  `settings.ollama_base_url` with a dummy API key (Ollama's OpenAI-compatible endpoint does
  not check it); `OpenAIEmbeddingAdapter` is a real client against the actual OpenAI API with
  `settings.openai_api_key`.
- Both wrap their SDK call with `app.adapters.llm.retry.call_with_transport_retry` unchanged:
  429/5xx/connection errors are retried with backoff, 400/401/403 fail immediately as
  `LLMTransportError`, no retry.
- Same logging discipline: only `model`, `latency_ms` and the number of texts embedded are
  logged — never the text content itself, never the key.

Dimension handling (Decision 1): `nomic-embed-text` via Ollama is natively `EMBEDDING_DIM`
(768)-dimensional, so `OllamaEmbeddingAdapter` does NOT pass an OpenAI-style `dimensions`
parameter to `embeddings.create` — there is nothing to truncate, and Ollama's OpenAI-compatible
endpoint is not documented to honor `dimensions` for a fixed-width local embedding model the
way OpenAI's own newer embedding models do. `OpenAIEmbeddingAdapter`, by contrast, DOES pass
`dimensions=settings.embedding_dim` explicitly: `text-embedding-3-small` documents that
parameter (Matryoshka-style truncation down to 256), and Decision 1 depends on this actually
producing 768-wide vectors from OpenAI.
"""

from __future__ import annotations

import logging
from typing import Any

import openai
from pydantic import SecretStr

from app.adapters.llm.retry import call_with_transport_retry

logger = logging.getLogger(__name__)

# Ollama's OpenAI-compatible endpoint does not check the API key; the `openai.OpenAI` client
# requires a non-empty string anyway, so a fixed placeholder stands in for a real credential.
_DUMMY_API_KEY = "ollama"  # pragma: allowlist secret


def _ordered_vectors(response: Any) -> list[list[float]]:
    """`embeddings.create`'s `data` is not guaranteed to come back in input order; sort by
    each item's `index` (its position in the request's `input` list) before returning."""
    return [
        item.embedding for item in sorted(response.data, key=lambda item: item.index)
    ]


def _is_retryable_status_error(exc: Exception) -> bool:
    return (
        isinstance(exc, openai.APIStatusError)
        and exc.status_code is not None
        and exc.status_code >= 500
    )


def _log_embedding_call(
    provider: str, num_texts: int, response: Any, latency_ms: float
) -> None:
    logger.info(
        "%s embedding call completed model=%s latency_ms=%.1f num_texts=%s",
        provider,
        response.model,
        latency_ms,
        num_texts,
    )


def _embed_with_retry(
    client: openai.OpenAI,
    *,
    provider: str,
    model: str,
    texts: list[str],
    dim: int | None,
) -> list[list[float]]:
    """Shared transport-retry + logging wrapper for both adapters' `_embed`.

    Unlike `anthropic_classifier.py`/`ollama_classifier.py` (which each keep their own
    `_call_with_transport_retry`/`_is_retryable_status_error` because they go through
    genuinely different SDKs -- `anthropic` vs. `openai` -- with different exception types),
    `OllamaEmbeddingAdapter` and `OpenAIEmbeddingAdapter` both go through the exact same
    `openai.OpenAI` client class and pass `call_with_transport_retry` the exact same
    `non_retryable_exceptions`/`retryable_exceptions`/`status_error_type`. So there is nothing
    provider-specific left to dispatch on here beyond `provider` (the log line's prefix) and
    whether `dim` is passed through as the `dimensions` kwarg (see module docstring's
    "Dimension handling" note) -- both are plain parameters, not a reason for two near-
    identical per-class methods.
    """

    def _create() -> Any:
        if dim is None:
            # No `dimensions` kwarg: see the Ollama caller's comment in `embed_documents`.
            return client.embeddings.create(model=model, input=texts)
        return client.embeddings.create(model=model, input=texts, dimensions=dim)

    def _on_success(response: Any, latency_ms: float) -> None:
        _log_embedding_call(provider, len(texts), response, latency_ms)

    response = call_with_transport_retry(
        _create,
        non_retryable_exceptions=(
            openai.BadRequestError,
            openai.AuthenticationError,
            openai.PermissionDeniedError,
        ),
        retryable_exceptions=(openai.RateLimitError, openai.APIConnectionError),
        is_retryable_status_error=_is_retryable_status_error,
        status_error_type=openai.APIStatusError,
        on_success=_on_success,
    )
    return _ordered_vectors(response)


class OllamaEmbeddingAdapter:
    """`EmbeddingPort` backed by Ollama's OpenAI-compatible embeddings API."""

    def __init__(
        self,
        base_url: str,
        model: str,
        dim: int,
        timeout_seconds: float,
    ) -> None:
        self._model = model
        self._dim = dim
        self._client = openai.OpenAI(
            base_url=base_url, api_key=_DUMMY_API_KEY, timeout=timeout_seconds
        )

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        # `dim=None`: `nomic-embed-text` is natively `self._dim`-wide already (see module
        # docstring) and Ollama's OpenAI-compatible endpoint is not documented to honor the
        # `dimensions` kwarg for a fixed-width local model, so `_embed_with_retry` omits it.
        return _embed_with_retry(
            self._client, provider="ollama", model=self._model, texts=texts, dim=None
        )


class OpenAIEmbeddingAdapter:
    """`EmbeddingPort` backed by the real OpenAI embeddings API (not Ollama's compatible
    endpoint): `openai.OpenAI` pointed at the default `api.openai.com` base URL."""

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        dim: int,
        timeout_seconds: float,
    ) -> None:
        self._model = model
        self._dim = dim
        self._client = openai.OpenAI(
            api_key=api_key.get_secret_value(), timeout=timeout_seconds
        )

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return _embed_with_retry(
            self._client,
            provider="openai",
            model=self._model,
            texts=texts,
            dim=self._dim,
        )
