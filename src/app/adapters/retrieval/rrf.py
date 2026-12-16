"""Reciprocal Rank Fusion: a pure function fusing two already-ranked id lists.

No DB or SDK dependency beyond the stdlib, so `tests/test_rrf.py` exercises it directly — see
`openspec/changes/hybrid-rag/design.md`, Decision 5. `PgHybridRetriever` (a later task) runs the
lexical and vector SQL queries to get `bm25_ids`/`vector_ids`, calls `fuse`, then re-fetches the
fused `top_k` chunks' full rows.
"""

from __future__ import annotations


def fuse(bm25_ids: list[str], vector_ids: list[str], k: int = 60) -> list[str]:
    """Fuse two ranked id lists: `RRF(d) = sum(1 / (k + rank)) over every list containing d`,
    using 1-based ranks. An id missing from one list simply contributes no term for that list;
    an id missing from both lists is excluded from the result entirely. Results are sorted
    descending by fused score.
    """
    scores: dict[str, float] = {}
    for rank, doc_id in enumerate(bm25_ids, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    for rank, doc_id in enumerate(vector_ids, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)

    # Tie-break by original relative order (bm25_ids first, then vector_ids) rather than
    # relying on dict/sort iteration order alone, so a tied score is still deterministic
    # across repeated calls instead of depending on incidental hash/insertion behavior.
    order: dict[str, int] = {}
    for doc_id in (*bm25_ids, *vector_ids):
        order.setdefault(doc_id, len(order))

    return sorted(scores, key=lambda doc_id: (-scores[doc_id], order[doc_id]))
