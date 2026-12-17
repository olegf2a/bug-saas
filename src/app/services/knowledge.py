from app.models.knowledge import GroundedAnswer, SearchFilter, SearchQuery
from app.ports import GroundedAnswererPort, RetrieverPort


def ask(
    question: str,
    filters: SearchFilter,
    top_k: int,
    retriever: RetrieverPort,
    answerer: GroundedAnswererPort,
) -> GroundedAnswer:
    """Answer `question` from this system's own knowledge base.

    Thin orchestration, `run_triage`'s sibling: build a `SearchQuery`, retrieve chunks,
    hand them to the answerer. Does NOT special-case an empty retrieval result or verify
    citations itself -- both already live inside `GroundedAnswererPort` implementations
    (real and fake, per `design.md` Decisions 6 and 9): an empty `chunks` list short-
    circuits to `empty_evidence_answer()` without a model call, and every citation is
    checked against the retrieved chunk ids before a `GroundedAnswer` is ever returned.
    """
    query = SearchQuery(text=question, top_k=top_k, filters=filters)
    chunks = retriever.retrieve(query)
    return answerer.answer(question, chunks)
