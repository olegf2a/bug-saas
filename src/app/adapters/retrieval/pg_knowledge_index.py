"""`KnowledgeIndexPort` on real PostgreSQL: the write side of hybrid-RAG indexing.

Implements `openspec/changes/hybrid-rag/tasks.md` task 5.1 (the `PgKnowledgeIndexRepository`
half) and `design.md` Decision 3's "delete-then-insert, not per-chunk upsert" transaction
shape: `replace_document_chunks` deletes every existing `knowledge_chunks` row for a
`document_id`, upserts its `knowledge_documents` row, then inserts the new chunks — all inside
the session's existing transaction (this repository never calls `commit()` itself, mirroring
`PgReportRepository`: the caller controls the commit boundary).

The foreign key from `knowledge_chunks.document_id` to `knowledge_documents.id`
(`0002_knowledge_chunks.py`) has no `ON DELETE CASCADE`, so `delete_documents_not_in` deletes
chunks before documents explicitly rather than relying on a database-level cascade.
"""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.adapters.pg_repository import _guarded
from app.db.models import KnowledgeChunkRow, KnowledgeDocumentRow
from app.models.knowledge import ChunkRecord

__all__ = ["PgKnowledgeIndexRepository"]


class PgKnowledgeIndexRepository:
    """`KnowledgeIndexPort` on PostgreSQL.

    Connectivity errors (OperationalError, InterfaceError, InternalError) become
    StorageUnavailable, via the same `_guarded` helper `PgReportRepository` uses — reused
    rather than duplicated, the same precedent `PgRecentReportsRepository` already follows.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_document_hash(self, document_id: str) -> str | None:
        return _guarded(lambda: self._get_document_hash(document_id))

    def _get_document_hash(self, document_id: str) -> str | None:
        return self._session.scalars(
            select(KnowledgeDocumentRow.doc_hash).where(
                KnowledgeDocumentRow.id == document_id
            )
        ).one_or_none()

    def replace_document_chunks(
        self,
        document_id: str,
        source_type: str,
        doc_hash: str,
        chunks: list[ChunkRecord],
        embedding_model: str,
    ) -> None:
        _guarded(
            lambda: self._replace_document_chunks(
                document_id, source_type, doc_hash, chunks, embedding_model
            )
        )

    def _replace_document_chunks(
        self,
        document_id: str,
        source_type: str,
        doc_hash: str,
        chunks: list[ChunkRecord],
        embedding_model: str,
    ) -> None:
        # (a) Delete every existing chunk for this document first: a document that shrinks
        # must not leave stale tail chunks behind (design.md Decision 3).
        self._session.execute(
            delete(KnowledgeChunkRow).where(
                KnowledgeChunkRow.document_id == document_id
            )
        )

        # (b) Upsert the document row itself.
        stmt = (
            insert(KnowledgeDocumentRow)
            .values(
                id=document_id,
                source_type=source_type,
                doc_hash=doc_hash,
                embedding_model=embedding_model,
            )
            .on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "source_type": source_type,
                    "doc_hash": doc_hash,
                    "embedding_model": embedding_model,
                    "updated_at": func.now(),
                },
            )
        )
        self._session.execute(stmt)

        # (c) Insert the new chunks, computing `tsv` in the INSERT itself (not a separate
        # UPDATE) so lexical search works immediately on the row the caller just wrote. One
        # `insert().values()` call per chunk (mirroring `pg_repository.py`'s own single-row
        # `insert().values()` usage) rather than a bulk executemany-style call: a bulk call's
        # fast path binds only literal parameters, and `func.to_tsvector(...)` here must be a
        # per-row SQL expression referencing that same row's `content`, not a shared literal.
        for chunk in chunks:
            self._session.execute(
                insert(KnowledgeChunkRow).values(
                    id=uuid4(),
                    document_id=document_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    chunk_metadata=chunk.metadata,
                    tsv=func.to_tsvector("english", chunk.content),
                    embedding=chunk.embedding,
                )
            )

    def delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None:
        _guarded(lambda: self._delete_documents_not_in(source_type, document_ids))

    def _delete_documents_not_in(
        self, source_type: str, document_ids: set[str]
    ) -> None:
        # `document_ids` may be empty (meaning "delete everything of this source_type"); a
        # plain `NOT IN ()` is valid SQL (always true) via SQLAlchemy's empty-tuple handling,
        # but is made explicit here for clarity rather than relying on that implicitly.
        stale_ids_select = select(KnowledgeDocumentRow.id).where(
            KnowledgeDocumentRow.source_type == source_type,
            KnowledgeDocumentRow.id.not_in(document_ids),
        )

        # No ON DELETE CASCADE on the chunks->documents FK: delete chunks first, then the
        # documents, inside this same transaction.
        self._session.execute(
            delete(KnowledgeChunkRow).where(
                KnowledgeChunkRow.document_id.in_(stale_ids_select)
            )
        )
        self._session.execute(
            delete(KnowledgeDocumentRow).where(
                KnowledgeDocumentRow.source_type == source_type,
                KnowledgeDocumentRow.id.not_in(document_ids),
            )
        )
