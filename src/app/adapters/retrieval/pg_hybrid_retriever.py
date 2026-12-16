"""`RetrieverPort` on real PostgreSQL: two-channel hybrid search fused by RRF.

Implements `openspec/changes/hybrid-rag/tasks.md` task 5.1 (the `PgHybridRetriever` half) and
`design.md` Decisions 6-7:
- Decision 6 (pre-filter before `LIMIT`): both the lexical and vector queries apply
  `query.filters.source_type` in their own `WHERE` clause before their own candidate-pool
  `LIMIT`, never after the fact in Python.
- Decision 7 (FTS-injection guardrail): the lexical channel calls `plainto_tsquery`, never
  `to_tsquery` on raw user input — `plainto_tsquery` tokenizes and ANDs the user's words and
  cannot raise a syntax error on `-`, `:`, `"` or bare `AND`/`OR` the way `to_tsquery` would on
  unescaped input.

Design note on where the query embedding happens: `RetrieverPort.retrieve(query: SearchQuery)`
takes only text, by design (`design.md` Decision 5/6's point is that callers hand over a
`SearchQuery`, not a pre-embedded vector — keeping `EmbeddingPort` entirely out of the port's
signature). `PgHybridRetriever`'s own constructor therefore takes an `EmbeddingPort` alongside
the `Session`, and `retrieve()` calls `embedder.embed_query(query.text)` itself before running
the vector channel. This keeps the vector-channel's embedding step an adapter-internal
implementation detail, composed via dependency injection (the same `EmbeddingPort` adapters
built in task group 4) rather than forcing every caller of `RetrieverPort` to pre-embed text
itself or introducing a new import cycle — `app.adapters.retrieval` importing `app.ports` is
already an allowed direction (only `app.services`/`app.ports` carry import-linter restrictions,
and neither of those is this module).
"""

from __future__ import annotations

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.adapters.pg_repository import _guarded
from app.adapters.retrieval import rrf
from app.db.models import KnowledgeChunkRow, KnowledgeDocumentRow
from app.models.knowledge import RetrievedChunk, SearchQuery
from app.ports import EmbeddingPort

# How many candidates each channel pulls before fusion: comfortably larger than the largest
# `top_k` (`SearchQuery.top_k` is capped at 20) so RRF has enough candidates from each channel
# to actually change the fused order, rather than just re-ranking an already-tiny top_k-sized
# set from each side.
_MIN_CANDIDATE_POOL = 25
_CANDIDATE_POOL_MULTIPLIER = 5


class PgHybridRetriever:
    """`RetrieverPort` on PostgreSQL: `tsvector`/`plainto_tsquery` lexical channel,
    `pgvector` cosine-distance vector channel, fused via `app.adapters.retrieval.rrf.fuse`.

    Connectivity errors (OperationalError, InterfaceError, InternalError) become
    StorageUnavailable, via the same `_guarded` helper `PgReportRepository` uses.
    """

    def __init__(self, session: Session, embedder: EmbeddingPort) -> None:
        self._session = session
        self._embedder = embedder

    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        return _guarded(lambda: self._retrieve(query))

    def _retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        candidate_pool = max(
            query.top_k * _CANDIDATE_POOL_MULTIPLIER, _MIN_CANDIDATE_POOL
        )
        source_type = query.filters.source_type

        query_vector = self._embedder.embed_query(query.text)

        bm25_ids = self._lexical_candidates(query.text, source_type, candidate_pool)
        vector_ids = self._vector_candidates(query_vector, source_type, candidate_pool)

        fused_ids = rrf.fuse(bm25_ids, vector_ids)[: query.top_k]
        if not fused_ids:
            return []

        return self._fetch_chunks(fused_ids)

    def _lexical_candidates(
        self, query_text: str, source_type: str | None, candidate_pool: int
    ) -> list[str]:
        tsquery = func.plainto_tsquery("english", query_text)
        conditions = self._source_type_conditions(source_type)
        conditions.append(KnowledgeChunkRow.tsv.op("@@")(tsquery))
        stmt = (
            select(KnowledgeChunkRow.id)
            .join(
                KnowledgeDocumentRow,
                KnowledgeChunkRow.document_id == KnowledgeDocumentRow.id,
            )
            .where(*conditions)
            .order_by(func.ts_rank_cd(KnowledgeChunkRow.tsv, tsquery).desc())
            .limit(candidate_pool)
        )
        return [str(chunk_id) for chunk_id in self._session.scalars(stmt).all()]

    def _vector_candidates(
        self, query_vector: list[float], source_type: str | None, candidate_pool: int
    ) -> list[str]:
        # pgvector cosine distance: lower is closer, so rank ascending.
        distance = KnowledgeChunkRow.embedding.cosine_distance(query_vector)
        conditions = self._source_type_conditions(source_type)
        conditions.append(KnowledgeChunkRow.embedding.is_not(None))
        stmt = (
            select(KnowledgeChunkRow.id)
            .join(
                KnowledgeDocumentRow,
                KnowledgeChunkRow.document_id == KnowledgeDocumentRow.id,
            )
            .where(*conditions)
            .order_by(distance.asc())
            .limit(candidate_pool)
        )
        return [str(chunk_id) for chunk_id in self._session.scalars(stmt).all()]

    @staticmethod
    def _source_type_conditions(source_type: str | None) -> list[ColumnElement[bool]]:
        """The `source_type` pre-filter, applied identically by both channels before their
        own `LIMIT` (design.md Decision 6) — an empty list when no filter was requested, so
        callers append their own channel-specific condition(s) on top.
        """
        if source_type is None:
            return []
        return [KnowledgeDocumentRow.source_type == source_type]

    def _fetch_chunks(self, fused_ids: list[str]) -> list[RetrievedChunk]:
        stmt = (
            select(KnowledgeChunkRow, KnowledgeDocumentRow.source_type)
            .join(
                KnowledgeDocumentRow,
                KnowledgeChunkRow.document_id == KnowledgeDocumentRow.id,
            )
            .where(KnowledgeChunkRow.id.in_(fused_ids))
        )
        rows = {
            str(chunk.id): (chunk, source_type)
            for chunk, source_type in self._session.execute(stmt).all()
        }

        # `IN (...)` does not preserve order; re-order in Python to match `fused_ids`, whose
        # position already encodes the fused rank RRF computed.
        results: list[RetrievedChunk] = []
        for rank, chunk_id in enumerate(fused_ids):
            found = rows.get(chunk_id)
            if found is None:  # pragma: no cover - defensive, row deleted mid-query
                continue
            chunk, source_type = found
            results.append(
                RetrievedChunk(
                    chunk_id=str(chunk.id),
                    document_id=chunk.document_id,
                    source_type=source_type,
                    content=chunk.content,
                    # Monotonically consistent with the fused order (rank 0 scores highest);
                    # not a re-derived RRF score, since nothing consumes its exact value yet
                    # (design.md Decision 5's own score is rank-based, not an absolute metric).
                    score=1.0 / (1 + rank),
                    metadata=chunk.chunk_metadata,
                )
            )
        return results
