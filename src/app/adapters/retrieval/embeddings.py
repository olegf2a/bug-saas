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
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar

import openai
from pydantic import SecretStr

from app.adapters.llm.retry import call_with_transport_retry

logger = logging.getLogger(__name__)

# Ollama's OpenAI-compatible endpoint does not check the API key; the `openai.OpenAI` client
# requires a non-empty string anyway, so a fixed placeholder stands in for a real credential.
_DUMMY_API_KEY = "ollama"  # pragma: allowlist secret

_T = TypeVar("_T")


def _ordered_vectors(response: Any) -> list[list[float]]:
    """`embeddings.create`'s `data` is not guaranteed to come back in input order; sort by
    each item's `index` (its position in the request's `input` list) before returning."""
    return [
        item.embedding for item in sorted(response.data, key=lambda item: item.index)
    ]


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
        response = self._call_with_transport_retry(
            partial(self._create, texts), num_texts=len(texts)
        )
        return _ordered_vectors(response)

    def _create(self, texts: list[str]) -> Any:
        # No `dimensions` kwarg: `nomic-embed-text` is natively `self._dim`-wide already (see
        # module docstring) and Ollama's OpenAI-compatible endpoint is not documented to honor
        # that parameter for a fixed-width local model.
        return self._client.embeddings.create(model=self._model, input=texts)

    def _call_with_transport_retry(
        self, make_call: Callable[[], _T], *, num_texts: int
    ) -> _T:
        response: _T = call_with_transport_retry(
            make_call,
            non_retryable_exceptions=(
                openai.BadRequestError,
                openai.AuthenticationError,
                openai.PermissionDeniedError,
            ),
            retryable_exceptions=(openai.RateLimitError, openai.APIConnectionError),
            is_retryable_status_error=self._is_retryable_status_error,
            status_error_type=openai.APIStatusError,
            on_success=partial(self._log_call, num_texts),
        )
        return response

    @staticmethod
    def _is_retryable_status_error(exc: Exception) -> bool:
        return (
            isinstance(exc, openai.APIStatusError)
            and exc.status_code is not None
            and exc.status_code >= 500
        )

    def _log_call(self, num_texts: int, response: Any, latency_ms: float) -> None:
        logger.info(
            "ollama embedding call completed model=%s latency_ms=%.1f num_texts=%s",
            response.model,
            latency_ms,
            num_texts,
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
        response = self._call_with_transport_retry(
            partial(self._create, texts), num_texts=len(texts)
        )
        return _ordered_vectors(response)

    def _create(self, texts: list[str]) -> Any:
        return self._client.embeddings.create(
            model=self._model, input=texts, dimensions=self._dim
        )

    def _call_with_transport_retry(
        self, make_call: Callable[[], _T], *, num_texts: int
    ) -> _T:
        response: _T = call_with_transport_retry(
            make_call,
            non_retryable_exceptions=(
                openai.BadRequestError,
                openai.AuthenticationError,
                openai.PermissionDeniedError,
            ),
            retryable_exceptions=(openai.RateLimitError, openai.APIConnectionError),
            is_retryable_status_error=self._is_retryable_status_error,
            status_error_type=openai.APIStatusError,
            on_success=partial(self._log_call, num_texts),
        )
        return response

    @staticmethod
    def _is_retryable_status_error(exc: Exception) -> bool:
        return (
            isinstance(exc, openai.APIStatusError)
            and exc.status_code is not None
            and exc.status_code >= 500
        )

    def _log_call(self, num_texts: int, response: Any, latency_ms: float) -> None:
        logger.info(
            "openai embedding call completed model=%s latency_ms=%.1f num_texts=%s",
            response.model,
            latency_ms,
            num_texts,
        )
