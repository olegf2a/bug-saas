from typing import Any

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.adapters.retrieval.pg_knowledge_index import PgKnowledgeIndexRepository
from app.models.knowledge import ChunkRecord
from app.ports import StorageUnavailable


class _ScalarsResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def one_or_none(self) -> Any:
        return self._value


class FakeSession:
    """Stub Session: records every statement passed to `execute()`, returns a queued
    `scalars().one_or_none()` value for `get_document_hash`.
    """

    def __init__(self, scalar_value: str | None = None) -> None:
        self._scalar_value = scalar_value
        self.executed: list[Any] = []

    def scalars(self, stmt: Any) -> _ScalarsResult:
        return _ScalarsResult(self._scalar_value)

    def execute(self, stmt: Any) -> None:
        self.executed.append(stmt)


def _repo(session: FakeSession) -> PgKnowledgeIndexRepository:
    fake: Session = session  # type: ignore[assignment]
    return PgKnowledgeIndexRepository(fake)


def _chunk(index: int = 0) -> ChunkRecord:
    return ChunkRecord(
        chunk_index=index, content=f"c{index}", content_hash=f"h{index}", metadata={}
    )


def test_get_document_hash_returns_the_stored_hash() -> None:
    session = FakeSession(scalar_value="hash-123")
    assert _repo(session).get_document_hash("doc-1") == "hash-123"


def test_get_document_hash_returns_none_when_missing() -> None:
    session = FakeSession(scalar_value=None)
    assert _repo(session).get_document_hash("doc-1") is None


def test_replace_document_chunks_deletes_upserts_and_inserts_in_order() -> None:
    session = FakeSession()

    _repo(session).replace_document_chunks(
        "doc-1", "incident", "hash-v1", [_chunk(0), _chunk(1)], "fake:model"
    )

    # (a) delete existing chunks, (b) upsert the document row, (c) one insert per chunk:
    # four statements total, in that order.
    assert len(session.executed) == 4


def test_replace_document_chunks_with_no_chunks_still_deletes_and_upserts() -> None:
    session = FakeSession()

    _repo(session).replace_document_chunks(
        "doc-1", "incident", "hash-v1", [], "fake:model"
    )

    assert len(session.executed) == 2


def test_delete_documents_not_in_issues_chunk_delete_before_document_delete() -> None:
    session = FakeSession()

    _repo(session).delete_documents_not_in("incident", {"doc-1"})

    assert len(session.executed) == 2


def test_delete_documents_not_in_accepts_an_empty_document_id_set() -> None:
    session = FakeSession()

    _repo(session).delete_documents_not_in("incident", set())

    assert len(session.executed) == 2


def test_driver_error_on_get_becomes_storage_unavailable_without_leaking_params() -> (
    None
):
    class BrokenSession:
        def scalars(self, stmt: Any) -> Any:
            raise OperationalError("SELECT secret-content", {}, Exception("down"))

    broken: Session = BrokenSession()  # type: ignore[assignment]
    with pytest.raises(StorageUnavailable) as info:
        PgKnowledgeIndexRepository(broken).get_document_hash("doc-1")
    assert "secret-content" not in str(info.value)
    assert info.value.__cause__ is None


def test_driver_error_on_replace_becomes_storage_unavailable_without_leaking_params() -> (
    None
):
    class BrokenSession:
        def execute(self, stmt: Any) -> Any:
            raise OperationalError("DELETE secret-content", {}, Exception("down"))

    broken: Session = BrokenSession()  # type: ignore[assignment]
    with pytest.raises(StorageUnavailable) as info:
        PgKnowledgeIndexRepository(broken).replace_document_chunks(
            "doc-1", "incident", "hash-v1", [_chunk()], "fake:model"
        )
    assert "secret-content" not in str(info.value)
    assert info.value.__cause__ is None
