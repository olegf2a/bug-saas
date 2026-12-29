from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.models.bug_report import BugReportCreate, Kind, Source, Status
from app.models.judge import JudgeVerdict
from app.models.knowledge import (
    ChunkRecord,
    Citation,
    GroundedAnswer,
    RetrievedChunk,
    SearchFilter,
    SearchQuery,
)
from app.ports import (
    EmbeddingPort,
    GroundedAnswererPort,
    JudgePort,
    KnowledgeIndexPort,
    LLMContractError,
    ReportRepository,
    RetrieverPort,
)
from tests.fakes import (
    FakeEmbeddingAdapter,
    FakeGroundedAnswerer,
    FakeJudgeLLM,
    FakeRetriever,
    InMemoryKnowledgeIndexRepository,
    InMemoryReportRepository,
)


def make(**overrides: Any) -> BugReportCreate:
    data: dict[str, Any] = {
        "kind": Kind.BUG,
        "source": Source.JIRA,
        "title": "t",
        "description": "d",
        "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    data.update(overrides)
    return BugReportCreate(**data)


def test_add_new_report_is_queued_and_gettable() -> None:
    repo: ReportRepository = InMemoryReportRepository()
    stored, created = repo.add(make())
    assert created
    assert stored.status is Status.QUEUED
    assert repo.get(stored.id) == stored


def test_same_source_and_external_id_is_idempotent() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(external_id="BUG-7", title="other"))
    assert not created
    assert second.id == first.id
    assert second.title == "t"
    assert second == first


def test_same_external_id_other_source_creates_new() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(source=Source.SENTRY, external_id="BUG-7"))
    assert created
    assert second.id != first.id


def test_no_external_id_is_not_deduplicated() -> None:
    repo = InMemoryReportRepository()
    first, c1 = repo.add(make())
    second, c2 = repo.add(make())
    assert c1 and c2
    assert first.id != second.id


def test_get_missing_returns_none() -> None:
    assert InMemoryReportRepository().get(uuid4()) is None


def _chunk() -> ChunkRecord:
    return ChunkRecord(chunk_index=0, content="c", content_hash="h", metadata={})


def test_knowledge_index_repository_satisfies_the_port() -> None:
    port: KnowledgeIndexPort = InMemoryKnowledgeIndexRepository()

    assert port.get_document_hash("doc-1") is None
    port.replace_document_chunks(
        "doc-1", "incident", "hash-1", [_chunk()], "fake-model"
    )
    assert port.get_document_hash("doc-1") == "hash-1"
    port.delete_documents_not_in("incident", set())
    assert port.get_document_hash("doc-1") is None


def test_knowledge_index_repository_delete_only_affects_matching_source_type() -> None:
    fake = InMemoryKnowledgeIndexRepository()
    fake.replace_document_chunks(
        "incident-1", "incident", "h1", [_chunk()], "fake-model"
    )
    fake.replace_document_chunks("runbook-1", "runbook", "h2", [_chunk()], "fake-model")

    fake.delete_documents_not_in("incident", set())

    # The runbook document is untouched: delete_documents_not_in only ever drops documents
    # of the source_type it was called with.
    assert fake.get_document_hash("incident-1") is None
    assert fake.get_document_hash("runbook-1") == "h2"
    assert fake.chunks_for("runbook-1") != []


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_embedding_adapter_is_deterministic() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    text = "database connection pool exhausted, requests timing out"

    first = adapter.embed_query(text)
    second = adapter.embed_query(text)

    assert first == second
    assert len(first) == 768


def test_embedding_adapter_embed_documents_matches_embed_query_per_text() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    texts = ["database connection pool exhausted", "redis cache invalidation on deploy"]

    batch = adapter.embed_documents(texts)

    assert batch == [adapter.embed_query(text) for text in texts]


def test_embedding_adapter_near_duplicate_text_is_closer_than_unrelated_text() -> None:
    adapter: EmbeddingPort = FakeEmbeddingAdapter()
    original = "Database connection pool exhausted, requests timing out"
    near_duplicate = (
        "The database connection pool is exhausted and requests are timing out"
    )
    unrelated = "Redis cache invalidation on deploy caused stale reads"

    v_original = adapter.embed_query(original)
    v_near_duplicate = adapter.embed_query(near_duplicate)
    v_unrelated = adapter.embed_query(unrelated)

    near_duplicate_similarity = _cosine_similarity(v_original, v_near_duplicate)
    unrelated_similarity = _cosine_similarity(v_original, v_unrelated)

    # Concrete, measured values (not just a relative assertion) so a future change to the
    # hashing scheme that breaks this property fails loudly here.
    assert near_duplicate_similarity > 0.7
    assert unrelated_similarity < 0.1
    assert near_duplicate_similarity > unrelated_similarity + 0.5


def _retrieved(chunk_id: str, source_type: str, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        source_type=source_type,
        content=f"content for {chunk_id}",
        score=score,
        metadata={},
    )


def test_fake_retriever_excludes_other_source_types_even_when_ranked_first() -> None:
    """The anti-pattern proof (design.md Decision 6): the single best-ranked chunk in the
    fixture is the OTHER source_type from the one requested. Filtering before truncating
    means it must never leak through, and a same-source_type chunk ranked lower in the
    fixture is returned instead.
    """
    best_runbook = _retrieved("runbook-1", "runbook", score=0.99)
    lesser_incident = _retrieved("incident-1", "incident", score=0.40)
    retriever: RetrieverPort = FakeRetriever([best_runbook, lesser_incident])

    result = retriever.retrieve(
        SearchQuery(text="anything", filters=SearchFilter(source_type="incident"))
    )

    assert result == [lesser_incident]


def test_fake_retriever_returns_empty_when_nothing_matches_the_filter() -> None:
    retriever: RetrieverPort = FakeRetriever([_retrieved("runbook-1", "runbook", 0.9)])

    result = retriever.retrieve(
        SearchQuery(text="anything", filters=SearchFilter(source_type="incident"))
    )

    assert result == []


def test_fake_retriever_filters_before_truncating_to_top_k() -> None:
    """Pre-filter-then-truncate, not the reverse: with `top_k=1`, a naive
    truncate-then-filter implementation would keep only the first fixture entry (the
    other source_type) and then filter it away, losing the matching chunk entirely.
    """
    other_source_first = _retrieved("runbook-1", "runbook", 0.9)
    matching_second = _retrieved("incident-1", "incident", 0.5)
    retriever: RetrieverPort = FakeRetriever([other_source_first, matching_second])

    result = retriever.retrieve(
        SearchQuery(
            text="anything", top_k=1, filters=SearchFilter(source_type="incident")
        )
    )

    assert result == [matching_second]


def test_fake_retriever_no_filter_returns_chunks_in_fixture_order() -> None:
    first = _retrieved("runbook-1", "runbook", 0.9)
    second = _retrieved("incident-1", "incident", 0.5)
    retriever: RetrieverPort = FakeRetriever([first, second])

    result = retriever.retrieve(SearchQuery(text="anything"))

    assert result == [first, second]


def _valid_answer(chunk_id: str = "c1") -> GroundedAnswer:
    return GroundedAnswer(
        answer="The pool was exhausted.",
        citations=[Citation(chunk_id=chunk_id, quote="pool exhausted")],
        insufficient_evidence=False,
    )


def test_fake_grounded_answerer_satisfies_the_port() -> None:
    port: GroundedAnswererPort = FakeGroundedAnswerer(outcomes=[_valid_answer()])
    assert port.answer("why did it fail?", [_retrieved("c1", "incident", 0.9)])


def test_fake_grounded_answerer_returns_valid_outcome_on_first_attempt() -> None:
    valid = _valid_answer()
    answerer = FakeGroundedAnswerer(outcomes=[valid])

    result = answerer.answer("why did it fail?", [_retrieved("c1", "incident", 0.9)])

    assert result == valid
    assert answerer.attempts == 1


def test_fake_grounded_answerer_bad_citation_then_valid_retries_and_succeeds() -> None:
    valid = _valid_answer()
    answerer = FakeGroundedAnswerer(outcomes=["bad_citation", valid])

    result = answerer.answer("why did it fail?", [_retrieved("c1", "incident", 0.9)])

    assert result == valid
    assert answerer.attempts == 2


def test_fake_grounded_answerer_exhausting_bad_citations_raises_contract_error() -> (
    None
):
    answerer = FakeGroundedAnswerer(
        outcomes=["bad_citation", "bad_citation", "bad_citation"]
    )

    with pytest.raises(LLMContractError):
        answerer.answer("why did it fail?", [_retrieved("c1", "incident", 0.9)])

    assert answerer.attempts == 3


def test_fake_grounded_answerer_empty_chunks_short_circuits_without_consuming_outcomes() -> (
    None
):
    answerer = FakeGroundedAnswerer(outcomes=[_valid_answer()])

    result = answerer.answer("why did it fail?", [])

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert answerer.attempts == 0


def test_fake_judge_llm_satisfies_the_port() -> None:
    port: JudgePort = FakeJudgeLLM(
        outcomes=[JudgeVerdict(reasoning="meets the rubric", verdict="PASS")]
    )
    assert port.judge("rubric", "input", "output", ["fact"]).verdict == "PASS"


def test_fake_judge_llm_returns_scripted_verdicts_in_order() -> None:
    first = JudgeVerdict(reasoning="meets the rubric", verdict="PASS")
    second = JudgeVerdict(reasoning="misses a fact", verdict="FAIL")
    judge = FakeJudgeLLM(outcomes=[first, second])

    result_1 = judge.judge("rubric", "input", "output", ["fact"])
    result_2 = judge.judge("rubric", "input", "output", ["fact"])

    assert result_1 == first
    assert result_2 == second
    assert judge.calls == [
        ("rubric", "input", "output", ["fact"]),
        ("rubric", "input", "output", ["fact"]),
    ]


def test_fake_judge_llm_raises_on_exhausted_outcomes() -> None:
    judge = FakeJudgeLLM(outcomes=[JudgeVerdict(reasoning="ok", verdict="PASS")])
    judge.judge("rubric", "input", "output", [])

    with pytest.raises(AssertionError):
        judge.judge("rubric", "input", "output", [])
