from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Fixed column width regardless of embedding provider (design.md Decision 1); a different
# width requires a new migration and a full reindex, not a settings change.
_EMBEDDING_DIM = 768


class BugReportRow(Base):
    """Table row of a bug report. Kind, source and status are plain strings (no native enums)."""

    __tablename__ = "bug_reports"
    __table_args__ = (
        UniqueConstraint(
            "source", "external_id", name="uq_bug_reports_source_external_id"
        ),
        Index("ix_bug_reports_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(50))
    source: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str | None] = mapped_column(String(50))
    stack_trace: Mapped[str | None] = mapped_column(Text)
    external_id: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(50))


class KnowledgeDocumentRow(Base):
    """Table row of an indexed document (one per incident or runbook).

    Written by `PgKnowledgeIndexRepository` (`adapters/retrieval/pg_knowledge_index.py`) and
    read by `PgHybridRetriever` (`adapters/retrieval/pg_hybrid_retriever.py`), the same way
    `BugReportRow` is written and read by the bug-report adapters for `bug_reports`.
    """

    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(255), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(50))
    doc_hash: Mapped[str] = mapped_column(String(64))
    embedding_model: Mapped[str] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class KnowledgeChunkRow(Base):
    """Table row of one chunk of an indexed document, carrying both its lexical (`tsv`) and
    vector (`embedding`) representations.

    Written by `PgKnowledgeIndexRepository` and read by `PgHybridRetriever` (same adapters as
    `KnowledgeDocumentRow` above), which fuses their lexical and vector rankings via
    `adapters/retrieval/rrf.py`.
    """

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "chunk_index",
            name="uq_knowledge_chunks_document_id_chunk_index",
        ),
        Index("ix_knowledge_chunks_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(255), ForeignKey("knowledge_documents.id")
    )
    chunk_index: Mapped[int] = mapped_column()
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    chunk_metadata: Mapped[dict[str, str]] = mapped_column("metadata", JSONB)
    tsv: Mapped[str] = mapped_column(TSVECTOR)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(_EMBEDDING_DIM), nullable=True
    )
