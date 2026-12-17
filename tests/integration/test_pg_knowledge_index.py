"""Integration tests for `PgKnowledgeIndexRepository` against a real PostgreSQL+pgvector.

Verifies `openspec/changes/hybrid-rag/tasks.md` task 5.1's write-side contract: the
delete-then-insert transaction shape (`design.md` Decision 3), `get_document_hash`'s
None-when-missing behavior, and `delete_documents_not_in` actually removing both the document
row and its chunks (there is no `ON DELETE CASCADE` on the `knowledge_chunks.document_id` FK —
see `0002_knowledge_chunks.py` — so this also proves the adapter deletes chunks itself rather
than relying on one).

Document ids are uuid-tagged so repeated runs within the same (session-scoped) `pg_schema`
fixture never collide with each other or with a previous test.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import sessionmaker

from app.adapters.retrieval.pg_knowledge_index import PgKnowledgeIndexRepository
from app.db.models import KnowledgeChunkRow, KnowledgeDocumentRow
from app.models.knowledge import ChunkRecord

pytestmark = pytest.mark.integration

_DIM = 768


def _chunk(index: int, content: str) -> ChunkRecord:
    return ChunkRecord(
        chunk_index=index,
        content=content,
        content_hash=f"hash-{index}",
        metadata={"k": "v"},
        embedding=[0.0] * _DIM,
    )


def _doc_id(label: str) -> str:
    return f"itest:{label}:{uuid4().hex}"


def test_get_document_hash_returns_none_when_not_indexed(engine: Engine) -> None:
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        assert repo.get_document_hash(_doc_id("missing")) is None


def test_replace_document_chunks_then_hash_roundtrip(engine: Engine) -> None:
    session_factory = sessionmaker(bind=engine)
    document_id = _doc_id("roundtrip")

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.replace_document_chunks(
            document_id, "incident", "hash-v1", [_chunk(0, "first body")], "fake:model"
        )
        session.commit()

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        assert repo.get_document_hash(document_id) == "hash-v1"
        stored = session.scalars(
            select(KnowledgeChunkRow).where(
                KnowledgeChunkRow.document_id == document_id
            )
        ).all()
        assert len(stored) == 1
        assert stored[0].content == "first body"
        assert stored[0].chunk_metadata == {"k": "v"}

        document_row = session.get(KnowledgeDocumentRow, document_id)
        assert document_row is not None
        assert document_row.source_type == "incident"
        assert document_row.embedding_model == "fake:model"


def test_replace_document_chunks_replaces_rather_than_appends_on_shrink(
    engine: Engine,
) -> None:
    """Re-running `replace_document_chunks` with fewer chunks than before must not leave a
    stale tail chunk behind (design.md Decision 3's whole reason for delete-then-insert).
    """
    session_factory = sessionmaker(bind=engine)
    document_id = _doc_id("shrink")

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.replace_document_chunks(
            document_id,
            "incident",
            "hash-v1",
            [_chunk(0, "part one"), _chunk(1, "part two"), _chunk(2, "part three")],
            "fake:model",
        )
        session.commit()

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.replace_document_chunks(
            document_id,
            "incident",
            "hash-v2",
            [_chunk(0, "only part now")],
            "fake:model",
        )
        session.commit()

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        assert repo.get_document_hash(document_id) == "hash-v2"
        stored = session.scalars(
            select(KnowledgeChunkRow).where(
                KnowledgeChunkRow.document_id == document_id
            )
        ).all()
        assert [row.content for row in stored] == ["only part now"]


def test_delete_documents_not_in_removes_document_and_its_chunks(
    engine: Engine,
) -> None:
    session_factory = sessionmaker(bind=engine)
    to_delete = _doc_id("stale")
    to_keep = _doc_id("kept")

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.replace_document_chunks(
            to_delete,
            "incident",
            "hash-v1",
            [_chunk(0, "will be deleted")],
            "fake:model",
        )
        repo.replace_document_chunks(
            to_keep, "incident", "hash-v1", [_chunk(0, "will remain")], "fake:model"
        )
        session.commit()

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.delete_documents_not_in("incident", {to_keep})
        session.commit()

    with session_factory() as session:
        assert session.get(KnowledgeDocumentRow, to_delete) is None
        assert session.get(KnowledgeDocumentRow, to_keep) is not None
        remaining_chunks = session.scalars(
            select(KnowledgeChunkRow).where(KnowledgeChunkRow.document_id == to_delete)
        ).all()
        assert remaining_chunks == []
        kept_chunks = session.scalars(
            select(KnowledgeChunkRow).where(KnowledgeChunkRow.document_id == to_keep)
        ).all()
        assert len(kept_chunks) == 1


def test_delete_documents_not_in_empty_set_deletes_every_document_of_that_source_type(
    engine: Engine,
) -> None:
    """`document_ids` can legitimately be empty (a source that now enumerates zero
    documents) — this must delete every document of that `source_type`, not silently
    delete nothing nor error on an empty `IN ()`.
    """
    session_factory = sessionmaker(bind=engine)
    # A dedicated, uuid-tagged source_type isolates this test from any other document of
    # the literal "incident"/"runbook" source_types other tests in this suite may create —
    # the real `knowledge_documents.source_type` column is a plain string, not constrained
    # to `SearchFilter`'s Pydantic `Literal`, so this is safe for the write-side port.
    source_type = f"itest-emptyset-{uuid4().hex}"
    document_id = _doc_id("empty-set-target")

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.replace_document_chunks(
            document_id,
            source_type,
            "hash-v1",
            [_chunk(0, "runbook body")],
            "fake:model",
        )
        session.commit()

    with session_factory() as session:
        repo = PgKnowledgeIndexRepository(session)
        repo.delete_documents_not_in(source_type, set())
        session.commit()

    with session_factory() as session:
        assert session.get(KnowledgeDocumentRow, document_id) is None
