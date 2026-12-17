import logging
from typing import Any
from unittest.mock import MagicMock

import httpx2
import openai
import pytest
from pydantic import SecretStr

from app.adapters.retrieval.embeddings import (
    OllamaEmbeddingAdapter,
    OpenAIEmbeddingAdapter,
)
from app.ports import LLMTransportError

EMBEDDING_DIM = 768
FAKE_BASE_URL = "http://localhost:11434/v1"


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "http://localhost:11434/v1/embeddings")


def _vector(seed: float) -> list[float]:
    return [seed] * EMBEDDING_DIM


def _embedding_item(vector: list[float], index: int) -> MagicMock:
    item = MagicMock()
    item.embedding = vector
    item.index = index
    return item


def _embedding_response(
    vectors: list[list[float]], model: str = "nomic-embed-text"
) -> MagicMock:
    response = MagicMock()
    response.data = [
        _embedding_item(vector, index) for index, vector in enumerate(vectors)
    ]
    response.model = model
    return response


def _make_ollama_adapter() -> OllamaEmbeddingAdapter:
    return OllamaEmbeddingAdapter(
        base_url=FAKE_BASE_URL,
        model="nomic-embed-text",
        dim=EMBEDDING_DIM,
        timeout_seconds=5.0,
    )


def _make_openai_adapter() -> OpenAIEmbeddingAdapter:
    return OpenAIEmbeddingAdapter(
        api_key=SecretStr("sk-not-a-real-key"),  # pragma: allowlist secret
        model="text-embedding-3-small",
        dim=EMBEDDING_DIM,
        timeout_seconds=5.0,
    )


def _patch_client(adapter: Any, create_side_effect: Any) -> MagicMock:
    mock_client = MagicMock()
    mock_client.embeddings.create.side_effect = create_side_effect
    adapter._client = mock_client
    return mock_client


# ---------------------------------------------------------------------------
# Successful embed calls, both adapters
# ---------------------------------------------------------------------------


def test_ollama_embed_query_returns_vector_of_embedding_dim() -> None:
    adapter = _make_ollama_adapter()
    mock_client = _patch_client(adapter, [_embedding_response([_vector(0.1)])])

    vector = adapter.embed_query("database connection pool exhausted")

    assert len(vector) == EMBEDDING_DIM
    assert mock_client.embeddings.create.call_count == 1
    # Ollama's embeddings call must not pass `dimensions` (see module docstring:
    # `nomic-embed-text` is natively EMBEDDING_DIM-wide, so there is nothing to request).
    assert "dimensions" not in mock_client.embeddings.create.call_args.kwargs


def test_ollama_embed_documents_batches_in_one_call() -> None:
    adapter = _make_ollama_adapter()
    mock_client = _patch_client(
        adapter, [_embedding_response([_vector(0.1), _vector(0.2)])]
    )

    vectors = adapter.embed_documents(["first chunk", "second chunk"])

    assert len(vectors) == 2
    assert all(len(v) == EMBEDDING_DIM for v in vectors)
    assert mock_client.embeddings.create.call_count == 1
    assert mock_client.embeddings.create.call_args.kwargs["input"] == [
        "first chunk",
        "second chunk",
    ]


def test_openai_embed_query_returns_vector_of_embedding_dim_and_passes_dimensions() -> (
    None
):
    adapter = _make_openai_adapter()
    mock_client = _patch_client(
        adapter, [_embedding_response([_vector(0.3)], model="text-embedding-3-small")]
    )

    vector = adapter.embed_query("redis cache invalidation on deploy")

    assert len(vector) == EMBEDDING_DIM
    assert mock_client.embeddings.create.call_count == 1
    assert mock_client.embeddings.create.call_args.kwargs["dimensions"] == EMBEDDING_DIM


def test_openai_embed_documents_batches_in_one_call() -> None:
    adapter = _make_openai_adapter()
    mock_client = _patch_client(
        adapter, [_embedding_response([_vector(0.3), _vector(0.4)])]
    )

    vectors = adapter.embed_documents(["first chunk", "second chunk"])

    assert len(vectors) == 2
    assert all(len(v) == EMBEDDING_DIM for v in vectors)
    assert mock_client.embeddings.create.call_count == 1


# ---------------------------------------------------------------------------
# Transport retry: retryable errors eventually succeed
# ---------------------------------------------------------------------------


def test_ollama_transport_retry_succeeds_after_rate_limit_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    adapter = _make_ollama_adapter()
    rate_limit_error = openai.RateLimitError(
        "rate limited", response=httpx2.Response(429, request=_request()), body=None
    )
    mock_client = _patch_client(
        adapter, [rate_limit_error, _embedding_response([_vector(0.1)])]
    )

    vector = adapter.embed_query("database connection pool exhausted")

    assert len(vector) == EMBEDDING_DIM
    assert mock_client.embeddings.create.call_count == 2


def test_openai_transport_retry_succeeds_after_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    adapter = _make_openai_adapter()
    connection_error = openai.APIConnectionError(request=_request())
    mock_client = _patch_client(
        adapter, [connection_error, _embedding_response([_vector(0.3)])]
    )

    vector = adapter.embed_query("redis cache invalidation on deploy")

    assert len(vector) == EMBEDDING_DIM
    assert mock_client.embeddings.create.call_count == 2


def test_ollama_transport_retries_exhausted_raises_llm_transport_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    adapter = _make_ollama_adapter()
    server_error = openai.APIStatusError(
        "server error", response=httpx2.Response(503, request=_request()), body=None
    )
    mock_client = _patch_client(adapter, [server_error, server_error, server_error])

    with pytest.raises(LLMTransportError):
        adapter.embed_query("database connection pool exhausted")

    assert mock_client.embeddings.create.call_count == 3


# ---------------------------------------------------------------------------
# Transport retry: non-retryable errors fail immediately
# ---------------------------------------------------------------------------


def test_ollama_401_fails_immediately_no_retry() -> None:
    adapter = _make_ollama_adapter()
    auth_error = openai.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(adapter, [auth_error])

    with pytest.raises(LLMTransportError):
        adapter.embed_query("database connection pool exhausted")

    assert mock_client.embeddings.create.call_count == 1


def test_openai_403_fails_immediately_no_retry() -> None:
    adapter = _make_openai_adapter()
    permission_error = openai.PermissionDeniedError(
        "forbidden", response=httpx2.Response(403, request=_request()), body=None
    )
    mock_client = _patch_client(adapter, [permission_error])

    with pytest.raises(LLMTransportError):
        adapter.embed_query("redis cache invalidation on deploy")

    assert mock_client.embeddings.create.call_count == 1


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def test_ollama_logging_includes_fields_and_excludes_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    adapter = _make_ollama_adapter()
    _patch_client(adapter, [_embedding_response([_vector(0.1)])])
    embedded_text = "DO_NOT_LOG_THIS_MARKER: database connection pool exhausted"

    with caplog.at_level(logging.INFO, logger="app.adapters.retrieval.embeddings"):
        adapter.embed_query(embedded_text)

    full_text = caplog.text
    assert "nomic-embed-text" in full_text
    assert "latency_ms" in full_text
    assert "num_texts" in full_text
    assert embedded_text not in full_text


def test_openai_logging_excludes_api_key(caplog: pytest.LogCaptureFixture) -> None:
    adapter = _make_openai_adapter()
    _patch_client(adapter, [_embedding_response([_vector(0.3)])])

    with caplog.at_level(logging.INFO, logger="app.adapters.retrieval.embeddings"):
        adapter.embed_query("redis cache invalidation on deploy")

    full_text = caplog.text
    assert "latency_ms" in full_text
    assert "num_texts" in full_text
    assert "sk-not-a-real-key" not in full_text
