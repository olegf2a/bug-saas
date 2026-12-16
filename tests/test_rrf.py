from app.adapters.retrieval.rrf import fuse


def test_chunk_in_both_lists_outranks_chunk_in_only_one_list() -> None:
    # Worked example from design.md Decision 5: "only_a" is rank 1 in bm25_ids alone, but
    # "shared" (rank 2 in bm25_ids, rank 1 in vector_ids) sums both terms and wins.
    bm25_ids = ["only_a", "shared"]
    vector_ids = ["shared", "other"]

    result = fuse(bm25_ids, vector_ids)

    assert result.index("shared") < result.index("only_a")


def test_chunk_in_both_lists_outranks_chunk_in_only_one_even_when_individually_lower_ranked() -> (
    None
):
    # "shared" is rank 3 in bm25_ids and rank 2 in vector_ids (never rank 1 anywhere), yet it
    # still outranks "solo", which is rank 1 but only present in bm25_ids.
    bm25_ids = ["solo", "x", "shared"]
    vector_ids = ["y", "shared"]

    result = fuse(bm25_ids, vector_ids)

    assert result.index("shared") < result.index("solo")


def test_chunk_absent_from_both_lists_never_appears_in_output() -> None:
    result = fuse(["a", "b"], ["c"])

    assert "d" not in result
    assert set(result) == {"a", "b", "c"}


def test_ordering_is_stable_and_deterministic_across_repeated_calls() -> None:
    # "p" (bm25 rank 1) and "q" (vector rank 1) have identical fused scores: a tie, broken
    # deterministically by original relative order (bm25_ids first, then vector_ids).
    bm25_ids = ["p"]
    vector_ids = ["q"]

    first = fuse(bm25_ids, vector_ids)
    second = fuse(bm25_ids, vector_ids)

    assert first == second == ["p", "q"]


def test_fuse_with_default_k_matches_explicit_k_60() -> None:
    assert fuse(["a", "b"], ["b"]) == fuse(["a", "b"], ["b"], k=60)
