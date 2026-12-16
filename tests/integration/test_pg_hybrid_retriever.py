"""Integration tests for `PgHybridRetriever` against a real PostgreSQL+pgvector.

Verifies `openspec/changes/hybrid-rag/tasks.md` task 5.1's read-side contract (`design.md`
Decisions 6-7): the lexical channel survives punctuation via `plainto_tsquery` without a SQL
syntax error, pre-filtering by `source_type` happens inside each channel's own SQL before its
`LIMIT` (never after fetch — the literal anti-pattern Decision 6 calls out), and repeated
queries are deterministic.

Chunks are indexed directly through `PgKnowledgeIndexRepository.replace_document_chunks`,
bypassing `services/indexing.py`, with hand-crafted deterministic `Vector(768)`-shaped
embeddings (basis-style vectors on dedicated dimensions) rather than a real embedder — this
suite is about the SQL/fusion wiring, not real semantic quality. The query-time embedding is
supplied by `_StubEmbedder`, a trivial `EmbeddingPort` returning a fixed vector per exact query
text, matching `PgHybridRetriever`'s documented design (it embeds `query.text` itself via an
injected `EmbeddingPort`).

Document/chunk ids are uuid-tagged so repeated runs within the same (session-scoped)
`pg_schema` fixture never collide with each other or with a previous test; assertions check
membership of specific known chunk ids rather than exact result-set equality, so leftover rows
from other tests in the same schema cannot cause a false pass or fail.
"""

from __future__ import annotations

import math
from uuid import uuid4

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.adapters.retrieval.pg_knowledge_index import PgKnowledgeIndexRepository
from app.models.knowledge import ChunkRecord, SearchFilter, SearchQuery

pytestmark = pytest.mark.integration

_DIM = 768


def _basis_vector(
    primary: int, *, secondary: int | None = None, weight: float = 0.0
) -> list[float]:
    """A mostly-zero `Vector(768)`-shaped vector with 1.0 at `primary`, optionally with a
    smaller `weight` at `secondary` — cosine distance between two basis vectors sharing no
    dimension is exactly 1.0 (maximally far); sharing `primary` with some `secondary` overlap
    makes them measurably, deterministically closer.
    """
    vector = [0.0] * _DIM
    vector[primary] = 1.0
    if secondary is not None:
        vector[secondary] = weight
    norm = math.sqrt(sum(component * component for component in vector))
    return [component / norm for component in vector]


class _StubEmbedder:
    """`EmbeddingPort` double: returns a fixed vector per exact query text. Chunks' own
    embeddings are set directly via `ChunkRecord.embedding` when indexing (never through this
    stub) — only `PgHybridRetriever.retrieve`'s own `embed_query(query.text)` call reaches it.
    """

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self._vectors = vectors

    def embed_query(self, text: str) -> list[float]:
        return self._vectors[text]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vectors[text] for text in texts]


def _chunk(content: str, embedding: list[float]) -> ChunkRecord:
    return ChunkRecord(
        chunk_index=0,
        content=content,
        content_hash="irrelevant-for-this-suite",
        metadata={},
        embedding=embedding,
    )


def _index(
    engine: Engine,
    document_id: str,
    source_type: str,
    content: str,
    embedding: list[float],
) -> None:
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        PgKnowledgeIndexRepository(session).replace_document_chunks(
            document_id,
            source_type,
            "hash-v1",
            [_chunk(content, embedding)],
            "fake:model",
        )
        session.commit()


def test_lexical_channel_survives_punctuation_and_finds_its_chunk(
    engine: Engine,
) -> None:
    """The `plainto_tsquery` guardrail proof (design.md Decision 7): a query phrased with
    punctuation Postgres's raw `to_tsquery` would reject (`-`, `:`) must not raise a SQL
    syntax error, and must still retrieve the chunk carrying that exact term.
    """
    marker = f"ERR_POOL_{uuid4().hex[:8]}"
    document_id = f"itest:lexical:{uuid4().hex}"
    _index(
        engine,
        document_id,
        "incident",
        f"Connection pool exhausted: {marker} observed during peak load",
        # A basis vector on a dimension nothing else in this suite uses, so the vector
        # channel contributes nothing for an unrelated query — this chunk must be found via
        # the lexical channel alone.
        _basis_vector(10),
    )

    embedder = _StubEmbedder({f"{marker} - urgent:": _basis_vector(11)})
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        retriever = PgHybridRetriever(session, embedder)
        results = retriever.retrieve(SearchQuery(text=f"{marker} - urgent:", top_k=5))

    assert any(chunk.content.find(marker) != -1 for chunk in results)


def test_prefiltering_excludes_other_source_type_even_when_its_vector_is_closer(
    engine: Engine,
) -> None:
    """The literal anti-pattern test from design.md Decision 6: a `runbook` chunk's
    embedding is deliberately made CLOSER to the query vector than the `incident` chunk's,
    but filtering to `source_type="incident"` must return only the incident chunk, never the
    closer runbook chunk.
    """
    incident_marker = f"incidentmarker{uuid4().hex[:8]}"
    runbook_marker = f"runbookmarker{uuid4().hex[:8]}"
    query_marker = f"querymarker{uuid4().hex[:8]}"
    incident_doc = f"itest:prefilter-incident:{uuid4().hex}"
    runbook_doc = f"itest:prefilter-runbook:{uuid4().hex}"

    query_vector = _basis_vector(20)
    # The incident chunk's embedding is far from the query vector (dimension 21, no overlap).
    incident_embedding = _basis_vector(21)
    # The runbook chunk's embedding is almost identical to the query vector (same primary
    # dimension plus a touch of a neighboring one) — objectively closer by cosine distance.
    runbook_embedding = _basis_vector(20, secondary=22, weight=0.01)

    _index(
        engine,
        incident_doc,
        "incident",
        f"Incident note {incident_marker}: unrelated prose, no lexical overlap with query",
        incident_embedding,
    )
    _index(
        engine,
        runbook_doc,
        "runbook",
        f"Runbook note {runbook_marker}: unrelated prose, no lexical overlap with query",
        runbook_embedding,
    )

    query_text = f"neutral query text {query_marker}"
    embedder = _StubEmbedder({query_text: query_vector})
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        retriever = PgHybridRetriever(session, embedder)
        filtered_results = retriever.retrieve(
            SearchQuery(
                text=query_text, top_k=5, filters=SearchFilter(source_type="incident")
            )
        )

    result_contents = [chunk.content for chunk in filtered_results]
    assert any(incident_marker in content for content in result_contents)
    assert not any(runbook_marker in content for content in result_contents)


def test_repeated_query_is_deterministic(engine: Engine) -> None:
    tag = uuid4().hex[:8]
    marker = f"determinism-{tag}"
    document_id = f"itest:determinism:{uuid4().hex}"
    embedding = _basis_vector(30)
    _index(
        engine,
        document_id,
        "incident",
        f"Deterministic content {marker}",
        embedding,
    )

    query_text = f"deterministic query {tag}"
    embedder = _StubEmbedder({query_text: embedding})
    session_factory = sessionmaker(bind=engine)

    with session_factory() as session:
        first = PgHybridRetriever(session, embedder).retrieve(
            SearchQuery(text=query_text, top_k=5)
        )
    with session_factory() as session:
        second = PgHybridRetriever(session, embedder).retrieve(
            SearchQuery(text=query_text, top_k=5)
        )

    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
