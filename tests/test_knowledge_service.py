"""Unit tests for `app.services.knowledge.ask`, using `FakeRetriever`/`FakeGroundedAnswerer`.

No real database, no real network: proves the pre-filtering contract (design.md Decision 6)
and the "no model call on empty retrieval" contract (Decision 9) at the service layer, and a
straightforward success case.
"""

from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk, SearchFilter
from app.services.knowledge import ask
from tests.fakes import FakeGroundedAnswerer, FakeRetriever


def _chunk(chunk_id: str, source_type: str, content: str = "content") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        source_type=source_type,
        content=content,
        score=1.0,
        metadata={},
    )


def test_pre_filtering_never_surfaces_a_wrong_source_chunk() -> None:
    """A fixture where the only relevant chunk is `source_type="runbook"`; filtering to
    `incident` must never let it through -- the fake answerer is never even handed it, so
    the answer comes back as insufficient evidence with no citations.
    """
    runbook_chunk = _chunk("runbook-1", "runbook", content="the only relevant content")
    retriever = FakeRetriever(chunks=[runbook_chunk])
    answerer = FakeGroundedAnswerer(outcomes=[])

    result = ask(
        question="how do I fix this?",
        filters=SearchFilter(source_type="incident"),
        top_k=5,
        retriever=retriever,
        answerer=answerer,
    )

    assert result.insufficient_evidence is True
    assert result.citations == []
    # The answerer was invoked (to produce the empty-evidence answer) but never saw the
    # wrong-source chunk, and never actually called a "model" (no outcomes consumed).
    assert answerer.calls[-1][1] == ()
    assert answerer.attempts == 0


def test_empty_retrieval_sets_insufficient_evidence_without_calling_the_model() -> None:
    retriever = FakeRetriever(chunks=[])
    answerer = FakeGroundedAnswerer(outcomes=[])

    result = ask(
        question="is there any relevant knowledge?",
        filters=SearchFilter(),
        top_k=5,
        retriever=retriever,
        answerer=answerer,
    )

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert answerer.attempts == 0


def test_successful_retrieval_returns_the_answerers_grounded_answer_unchanged() -> None:
    chunk = _chunk("incident-1", "incident", content="the fix was X")
    retriever = FakeRetriever(chunks=[chunk])
    expected = GroundedAnswer(
        answer="The fix was X.",
        citations=[Citation(chunk_id="incident-1", quote="the fix was X")],
        insufficient_evidence=False,
    )
    answerer = FakeGroundedAnswerer(outcomes=[expected])

    result = ask(
        question="how was it fixed?",
        filters=SearchFilter(),
        top_k=5,
        retriever=retriever,
        answerer=answerer,
    )

    assert result == expected
    assert retriever.queries[-1].text == "how was it fixed?"
    assert retriever.queries[-1].top_k == 5
