import pytest
from pydantic import ValidationError

from app.models.knowledge import (
    ChunkRecord,
    Citation,
    GroundedAnswer,
    RetrievedChunk,
    SearchFilter,
    SearchQuery,
)


def test_valid_search_filter_constructs() -> None:
    filt = SearchFilter(source_type="runbook")

    assert filt.source_type == "runbook"


def test_search_filter_defaults_to_no_filter() -> None:
    filt = SearchFilter()

    assert filt.source_type is None


def test_search_filter_invalid_source_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SearchFilter(source_type="nope")  # type: ignore[arg-type]


def test_valid_search_query_constructs() -> None:
    query = SearchQuery(text="postgres connection pool exhausted")

    assert query.text == "postgres connection pool exhausted"
    assert query.top_k == 5
    assert query.filters == SearchFilter()


@pytest.mark.parametrize("top_k", [0, 21])
def test_search_query_top_k_out_of_range_is_rejected(top_k: int) -> None:
    with pytest.raises(ValidationError):
        SearchQuery(text="x", top_k=top_k)


def test_valid_retrieved_chunk_constructs() -> None:
    chunk = RetrievedChunk(
        chunk_id="chunk-1",
        document_id="runbook:pg-pool",
        source_type="runbook",
        content="Restart the pooler.",
        score=0.9,
        metadata={"title": "Postgres Connection Pool"},
    )

    assert chunk.chunk_id == "chunk-1"
    assert chunk.metadata == {"title": "Postgres Connection Pool"}


def test_valid_citation_constructs() -> None:
    citation = Citation(chunk_id="chunk-1", quote="Restart the pooler.")

    assert citation.chunk_id == "chunk-1"


def test_citation_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Citation(chunk_id="chunk-1", quote="x", extra_field="nope")  # type: ignore[call-arg]


@pytest.mark.parametrize("quote", ["", "x" * 401])
def test_citation_quote_length_violation_is_rejected(quote: str) -> None:
    with pytest.raises(ValidationError):
        Citation(chunk_id="chunk-1", quote=quote)


def test_valid_grounded_answer_constructs() -> None:
    answer = GroundedAnswer(
        answer="Restart the connection pooler.",
        citations=[Citation(chunk_id="chunk-1", quote="Restart the pooler.")],
        insufficient_evidence=False,
    )

    assert answer.insufficient_evidence is False
    assert len(answer.citations) == 1


def test_grounded_answer_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        GroundedAnswer(
            answer="x",
            citations=[],
            insufficient_evidence=True,
            extra_field="nope",  # type: ignore[call-arg]
        )


@pytest.mark.parametrize("answer_text", ["", "x" * 2001])
def test_grounded_answer_answer_length_violation_is_rejected(answer_text: str) -> None:
    with pytest.raises(ValidationError):
        GroundedAnswer(answer=answer_text, citations=[], insufficient_evidence=True)


def test_grounded_answer_too_many_citations_is_rejected() -> None:
    citations = [Citation(chunk_id=f"chunk-{i}", quote="q") for i in range(11)]

    with pytest.raises(ValidationError):
        GroundedAnswer(answer="x", citations=citations, insufficient_evidence=False)


def test_valid_chunk_record_constructs() -> None:
    record = ChunkRecord(
        chunk_index=0,
        content="Restart the pooler.",
        content_hash="abc123",
        metadata={"title": "Postgres Connection Pool"},
    )

    assert record.chunk_index == 0
    assert record.embedding is None


def test_chunk_record_accepts_an_embedding() -> None:
    record = ChunkRecord(
        chunk_index=0,
        content="Restart the pooler.",
        content_hash="abc123",
        metadata={},
        embedding=[0.1, 0.2, 0.3],
    )

    assert record.embedding == [0.1, 0.2, 0.3]
