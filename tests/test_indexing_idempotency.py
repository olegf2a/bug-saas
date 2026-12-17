"""The homework's own three idempotent-indexing acceptance cases (`design.md` Decision 3),
run with `InMemoryKnowledgeIndexRepository`, a trivial chunker, and a trivial embedder — no
real database, no real embedding call.

The embedder here is a minimal, local stand-in (a fixed-length zero vector per text) only
good enough to drive `index_all`'s embedder parameter and prove the diffing logic; it is
deliberately not `tests/fakes.py`'s `FakeEmbeddingAdapter` (which has a near-duplicate-closer
property, used by hybrid-retrieval and grounded-answering tests) to keep this file's trivial
stand-in separate from that more realistic double.
"""

from hashlib import sha256

from app.models.knowledge import ChunkRecord
from app.services.indexing import IndexSource, index_all
from tests.fakes import InMemoryKnowledgeIndexRepository

_EMBEDDING_DIM = 4


def _trivial_chunker(
    document_id: str, source_type: str, raw_content: str
) -> list[ChunkRecord]:
    """One chunk per document: its whole `raw_content`, hashed, tagged with `source_type`."""
    return [
        ChunkRecord(
            chunk_index=0,
            content=raw_content,
            content_hash=sha256(raw_content.encode("utf-8")).hexdigest(),
            metadata={"document_id": document_id, "source_type": source_type},
        )
    ]


def _trivial_embedder(texts: list[str]) -> list[list[float]]:
    return [[0.0] * _EMBEDDING_DIM for _ in texts]


def test_reindexing_unchanged_content_is_a_noop() -> None:
    index_port = InMemoryKnowledgeIndexRepository()
    sources = [
        IndexSource(source_type="incident", documents=[("doc-1", "same content")])
    ]

    index_all(sources, _trivial_chunker, _trivial_embedder, index_port, "test-model")
    first_chunks = index_port.chunks_for("doc-1")

    index_all(sources, _trivial_chunker, _trivial_embedder, index_port, "test-model")
    second_chunks = index_port.chunks_for("doc-1")

    # replace_document_chunks was called exactly once: the second index_all pass skipped
    # chunking/embedding/writing entirely because the hash was unchanged.
    assert len(index_port.replace_calls) == 1
    assert second_chunks == first_chunks
    assert len(second_chunks) == 1


def test_editing_a_document_replaces_its_chunks_with_no_stale_leftovers() -> None:
    index_port = InMemoryKnowledgeIndexRepository()

    index_all(
        [IndexSource(source_type="incident", documents=[("doc-1", "old content")])],
        _trivial_chunker,
        _trivial_embedder,
        index_port,
        "test-model",
    )
    index_all(
        [IndexSource(source_type="incident", documents=[("doc-1", "new content")])],
        _trivial_chunker,
        _trivial_embedder,
        index_port,
        "test-model",
    )

    assert len(index_port.replace_calls) == 2
    chunks = index_port.chunks_for("doc-1")
    assert len(chunks) == 1
    assert chunks[0].content == "new content"
    assert "old content" not in [c.content for c in chunks]


def test_removing_a_document_from_its_source_deletes_its_chunks() -> None:
    index_port = InMemoryKnowledgeIndexRepository()

    index_all(
        [
            IndexSource(
                source_type="incident",
                documents=[("doc-1", "keep me"), ("doc-2", "remove me")],
            )
        ],
        _trivial_chunker,
        _trivial_embedder,
        index_port,
        "test-model",
    )
    assert index_port.chunks_for("doc-2") != []

    index_all(
        [IndexSource(source_type="incident", documents=[("doc-1", "keep me")])],
        _trivial_chunker,
        _trivial_embedder,
        index_port,
        "test-model",
    )

    assert index_port.get_document_hash("doc-2") is None
    assert index_port.chunks_for("doc-2") == []
    assert index_port.get_document_hash("doc-1") is not None


def test_unchanged_document_never_invokes_chunker_or_embedder() -> None:
    index_port = InMemoryKnowledgeIndexRepository()
    calls: list[str] = []

    def counting_chunker(
        document_id: str, source_type: str, raw_content: str
    ) -> list[ChunkRecord]:
        calls.append("chunk")
        return _trivial_chunker(document_id, source_type, raw_content)

    def counting_embedder(texts: list[str]) -> list[list[float]]:
        calls.append("embed")
        return _trivial_embedder(texts)

    sources = [IndexSource(source_type="incident", documents=[("doc-1", "unchanging")])]

    index_all(sources, counting_chunker, counting_embedder, index_port, "test-model")
    assert calls == ["chunk", "embed"]

    calls.clear()
    index_all(sources, counting_chunker, counting_embedder, index_port, "test-model")
    assert calls == []
