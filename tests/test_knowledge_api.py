"""`TestClient` coverage of `POST /knowledge/query`, one test per scenario in
`openspec/changes/hybrid-rag/specs/knowledge-retrieval/spec.md`'s "Knowledge query endpoint"
and "The system admits it does not know" requirements, plus the 503/502 error-mapping and
log-content checks mirroring `tests/test_triage_api.py`'s pattern.

Uses `FakeRetriever`/`FakeGroundedAnswerer` via `app.dependency_overrides`. No network, no
real database.
"""

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.knowledge import get_answerer, get_retriever
from app.main import app
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk, SearchQuery
from app.ports import LLMContractError, StorageUnavailable
from tests.fakes import FakeGroundedAnswerer, FakeRetriever

# Distinctive fixture string (not a real secret), per the pattern in
# tests/test_triage_api.py, used to assert it never reaches application logs.
SECRET_QUESTION = "Distinctive-Knowledge-Secret-Question-QQ"  # noqa: S105  # pragma: allowlist secret
SECRET_CHUNK_CONTENT = "Distinctive-Knowledge-Secret-Chunk-ZZ"  # noqa: S105  # pragma: allowlist secret


@pytest.fixture(autouse=True)
def _clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def _override(retriever: object, answerer: object) -> None:
    app.dependency_overrides[get_retriever] = lambda: retriever
    app.dependency_overrides[get_answerer] = lambda: answerer


def _chunk(chunk_id: str, source_type: str = "incident") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        source_type=source_type,
        content=SECRET_CHUNK_CONTENT,
        score=1.0,
        metadata={},
    )


def test_question_with_relevant_chunks_returns_200_with_a_citation() -> None:
    chunk = _chunk("chunk-1")
    answer = GroundedAnswer(
        answer="The fix was X.",
        citations=[Citation(chunk_id="chunk-1", quote="the fix was X")],
        insufficient_evidence=False,
    )
    _override(FakeRetriever(chunks=[chunk]), FakeGroundedAnswerer(outcomes=[answer]))

    response = TestClient(app).post(
        "/knowledge/query", json={"question": "how was it fixed?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is False
    assert len(body["citations"]) >= 1


def test_empty_question_returns_422() -> None:
    _override(FakeRetriever(chunks=[]), FakeGroundedAnswerer(outcomes=[]))

    response = TestClient(app).post("/knowledge/query", json={"question": ""})

    assert response.status_code == 422


@pytest.mark.parametrize("top_k", [0, 21])
def test_out_of_range_top_k_returns_422(top_k: int) -> None:
    _override(FakeRetriever(chunks=[]), FakeGroundedAnswerer(outcomes=[]))

    response = TestClient(app).post(
        "/knowledge/query", json={"question": "a question", "top_k": top_k}
    )

    assert response.status_code == 422


def test_no_relevant_chunks_returns_200_with_insufficient_evidence() -> None:
    _override(FakeRetriever(chunks=[]), FakeGroundedAnswerer(outcomes=[]))

    response = TestClient(app).post(
        "/knowledge/query", json={"question": "is there anything about this?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["insufficient_evidence"] is True
    assert body["citations"] == []


class _StorageDownRetriever:
    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        raise StorageUnavailable("knowledge store down")


def test_storage_unavailable_from_retriever_returns_503() -> None:
    _override(_StorageDownRetriever(), FakeGroundedAnswerer(outcomes=[]))

    response = TestClient(app).post(
        "/knowledge/query", json={"question": "a question"}
    )

    assert response.status_code == 503


class _ContractFailingAnswerer:
    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        raise LLMContractError("citation validation exhausted")


def test_llm_contract_error_from_answerer_returns_502() -> None:
    chunk = _chunk("chunk-1")
    _override(FakeRetriever(chunks=[chunk]), _ContractFailingAnswerer())

    response = TestClient(app).post(
        "/knowledge/query", json={"question": "a question"}
    )

    assert response.status_code == 502


def test_knowledge_query_logs_no_question_or_chunk_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    chunk = _chunk("chunk-1")
    answer = GroundedAnswer(
        answer="The fix was X.",
        citations=[Citation(chunk_id="chunk-1", quote="the fix was X")],
        insufficient_evidence=False,
    )
    _override(FakeRetriever(chunks=[chunk]), FakeGroundedAnswerer(outcomes=[answer]))

    with caplog.at_level(logging.DEBUG):
        response = TestClient(app).post(
            "/knowledge/query", json={"question": SECRET_QUESTION}
        )

    assert response.status_code == 200
    for record in caplog.records:
        message = record.getMessage()
        assert SECRET_QUESTION not in message
        assert SECRET_CHUNK_CONTENT not in message
