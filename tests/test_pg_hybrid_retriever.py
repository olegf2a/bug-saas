from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.models.knowledge import SearchFilter, SearchQuery
from app.ports import EmbeddingPort, StorageUnavailable


@dataclass
class _FakeChunkRow:
    """Stands in for `KnowledgeChunkRow`: only the attributes `_fetch_chunks` reads."""

    id: str
    document_id: str
    content: str
    chunk_metadata: dict[str, str]


class _ScalarsResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


class _ExecuteResult:
    def __init__(self, rows: list[tuple[Any, Any]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[Any, Any]]:
        return self._rows


class FakeSession:
    """Stub Session: `scalars()` pops the next queued candidate-id list (lexical, then
    vector, in call order); `execute()` always returns the queued fetch rows.
    """

    def __init__(
        self,
        scalars_results: list[list[Any]] | None = None,
        execute_rows: list[tuple[Any, Any]] | None = None,
    ) -> None:
        self._scalars_results = list(scalars_results or [])
        self._execute_rows = execute_rows or []
        self.scalars_calls = 0
        self.execute_calls = 0

    def scalars(self, stmt: Any) -> _ScalarsResult:
        self.scalars_calls += 1
        rows = self._scalars_results.pop(0) if self._scalars_results else []
        return _ScalarsResult(rows)

    def execute(self, stmt: Any) -> _ExecuteResult:
        self.execute_calls += 1
        return _ExecuteResult(self._execute_rows)


class FakeEmbedder:
    def __init__(self, vector: list[float]) -> None:
        self._vector = vector
        self.queries: list[str] = []

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return self._vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise AssertionError("not used by PgHybridRetriever")


def _retriever(session: FakeSession, embedder: EmbeddingPort) -> PgHybridRetriever:
    fake: Session = session  # type: ignore[assignment]
    return PgHybridRetriever(fake, embedder)


def test_retrieve_embeds_query_text_before_running_the_vector_channel() -> None:
    session = FakeSession(scalars_results=[[], []])
    embedder = FakeEmbedder([0.1, 0.2])

    _retriever(session, embedder).retrieve(SearchQuery(text="pool exhausted"))

    assert embedder.queries == ["pool exhausted"]


def test_retrieve_returns_empty_without_fetching_when_both_channels_are_empty() -> None:
    session = FakeSession(scalars_results=[[], []])
    embedder = FakeEmbedder([0.1, 0.2])

    result = _retriever(session, embedder).retrieve(SearchQuery(text="anything"))

    assert result == []
    assert session.execute_calls == 0


def test_retrieve_fuses_both_channels_and_reorders_fetched_rows_to_match() -> None:
    # Lexical ranks id-1 first, id-2 second; vector ranks id-2 first, id-3 second. id-2
    # appears in both lists so RRF must place it ahead of the single-list-only ids.
    session = FakeSession(
        scalars_results=[["id-1", "id-2"], ["id-2", "id-3"]],
        execute_rows=[
            (_FakeChunkRow("id-1", "doc-1", "content one", {"a": "1"}), "incident"),
            (_FakeChunkRow("id-2", "doc-2", "content two", {"a": "2"}), "runbook"),
            (_FakeChunkRow("id-3", "doc-3", "content three", {"a": "3"}), "incident"),
        ],
    )
    embedder = FakeEmbedder([0.1, 0.2])

    result = _retriever(session, embedder).retrieve(
        SearchQuery(text="anything", top_k=3)
    )

    assert [chunk.chunk_id for chunk in result] == ["id-2", "id-1", "id-3"]
    assert result[0].document_id == "doc-2"
    assert result[0].source_type == "runbook"
    assert result[0].content == "content two"
    assert result[0].metadata == {"a": "2"}
    # Monotonically descending by fused rank.
    assert result[0].score > result[1].score > result[2].score


def test_retrieve_truncates_fused_order_to_top_k() -> None:
    session = FakeSession(
        scalars_results=[["id-1", "id-2", "id-3"], []],
        execute_rows=[
            (_FakeChunkRow("id-1", "doc-1", "c1", {}), "incident"),
        ],
    )
    embedder = FakeEmbedder([0.1, 0.2])

    result = _retriever(session, embedder).retrieve(
        SearchQuery(text="anything", top_k=1)
    )

    assert [chunk.chunk_id for chunk in result] == ["id-1"]


def test_retrieve_with_source_type_filter_does_not_change_channel_call_count() -> None:
    """Both channels run exactly once whether or not a filter is set — the filter changes
    each channel's own WHERE clause (not asserted here via compiled SQL, since this stub
    does not inspect statements), not whether/how many queries run."""
    session = FakeSession(scalars_results=[[], []])
    embedder = FakeEmbedder([0.1, 0.2])

    _retriever(session, embedder).retrieve(
        SearchQuery(text="anything", filters=SearchFilter(source_type="incident"))
    )

    assert session.scalars_calls == 2


def test_driver_error_becomes_storage_unavailable_without_leaking_params() -> None:
    class BrokenSession:
        def scalars(self, stmt: Any) -> Any:
            raise OperationalError("SELECT secret-content", {}, Exception("down"))

    broken: Session = BrokenSession()  # type: ignore[assignment]
    embedder = FakeEmbedder([0.1, 0.2])

    with pytest.raises(StorageUnavailable) as info:
        PgHybridRetriever(broken, embedder).retrieve(SearchQuery(text="anything"))

    assert "secret-content" not in str(info.value)
    assert info.value.__cause__ is None
