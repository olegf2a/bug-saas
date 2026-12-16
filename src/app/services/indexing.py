"""Write-side indexing pipeline: content-addressed, idempotent, per-source diffing.

Implements `design.md`'s Decision 3 exactly, and only that: per source, hash each current
document, skip unchanged ones (no chunking, no embedding call), chunk+embed+replace changed
ones, then delete whatever used to be indexed for that source and is no longer enumerated.

This module imports only `app.ports`/`app.models.*` plus stdlib — never `app.adapters`,
`app.db`, SQLAlchemy or psycopg — so it stays testable with `tests/fakes.py`'s
`InMemoryKnowledgeIndexRepository` and no real database (import-linter's "services depend
only on ports" contract enforces this). The real chunkers (`adapters/retrieval/chunking.py`)
and embedders (`adapters/retrieval/embeddings.py`) are wired in by a later task's caller
(`scripts/index_knowledge.py`), not imported here: `index_all` only knows about the small
callable shapes below.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from hashlib import sha256

from app.models.knowledge import ChunkRecord
from app.ports import KnowledgeIndexPort

# (document_id, raw_content) for one document currently present in a source.
DocumentContent = tuple[str, str]

# (document_id, source_type, raw_content) -> the chunks for that document. A single callable
# covers every source; it is free to dispatch on `source_type` internally (e.g. runbook vs.
# incident chunking) without this module knowing anything about that distinction.
Chunker = Callable[[str, str, str], list[ChunkRecord]]

# Bulk-embeds chunk texts, one vector per input text, same order — the same shape as
# `EmbeddingPort.embed_documents`, passed in as a bound method or plain function so this
# module never imports `EmbeddingPort` itself.
Embedder = Callable[[list[str]], list[list[float]]]


@dataclass(frozen=True)
class IndexSource:
    """Everything currently present in one source: its fixed `source_type` and the
    `(document_id, raw_content)` pairs it currently enumerates.

    `source_type` lives on the source, not on each document, so a source that currently
    enumerates zero documents (everything was deleted from it) still carries enough
    information to call `KnowledgeIndexPort.delete_documents_not_in` correctly — see
    `index_all`.
    """

    source_type: str
    documents: Iterable[DocumentContent]


def _document_hash(raw_content: str) -> str:
    return sha256(raw_content.encode("utf-8")).hexdigest()


def index_all(
    sources: Iterable[IndexSource],
    chunker: Chunker,
    embedder: Embedder,
    index_port: KnowledgeIndexPort,
    embedding_model: str,
) -> None:
    """Idempotently (re)index every source, per `design.md` Decision 3.

    For each source, for each of its current `(document_id, raw_content)` pairs: compute
    `sha256(raw_content)` and compare it to `index_port.get_document_hash(document_id)`; an
    unchanged document is skipped entirely (no `chunker`/`embedder` call, no write). A new or
    changed document is chunked, its chunks' texts are embedded in one bulk call, and
    `index_port.replace_document_chunks` is called with the new hash, chunks and
    `embedding_model` (recorded per `design.md` Decision 1 so a provider/model switch is
    visible and forces a full reindex rather than silently comparing incomparable vectors).
    After every document in a source has been processed, `index_port.delete_documents_not_in`
    drops whatever that source's `source_type` used to have indexed that was not just
    enumerated.
    """
    for source in sources:
        seen_ids: set[str] = set()
        for document_id, raw_content in source.documents:
            seen_ids.add(document_id)
            doc_hash = _document_hash(raw_content)
            if index_port.get_document_hash(document_id) == doc_hash:
                continue

            chunks = chunker(document_id, source.source_type, raw_content)
            if chunks:
                embeddings = embedder([chunk.content for chunk in chunks])
                chunks = [
                    chunk.model_copy(update={"embedding": embedding})
                    for chunk, embedding in zip(chunks, embeddings, strict=True)
                ]
            index_port.replace_document_chunks(
                document_id, source.source_type, doc_hash, chunks, embedding_model
            )

        index_port.delete_documents_not_in(source.source_type, seen_ids)
