"""Integration test for task 6.1/6.3: proves the full production-guardrails decorator
chain (design.md Decision 1 -- GuardrailedAdapter -> InstrumentedLLMAdapter ->
ResilientLLMAdapter -> BudgetedCachedAdapter) is genuinely constructed and exercised
end-to-end through a real HTTP request against the real app and a real Postgres, for
one triage call and one knowledge-query call.

Does NOT override `get_classifier`/`get_answerer` themselves (that would bypass the
chain entirely -- see those functions' own module for why) -- it monkeypatches the RAW
PROVIDER CLASSES they construct (`AnthropicTriageClassifier`/`OllamaTriageClassifier` in
`app.api.triage`'s own namespace, `AnthropicGroundedAnswerer`/`OllamaGroundedAnswerer` in
`app.api.knowledge`'s own namespace) to small stubs wrapping `tests/fakes.py`'s existing
`FakeTriageClassifier`/`FakeGroundedAnswerer`, mirroring `conftest.py`'s own
`running_mcp_server` fixture (monkeypatch a module-level composition point so the real
wiring code path still runs, only the deepest I/O call is faked) and
`test_eval_runner_live_wiring.py`'s own documented convention: integration tests prove
real wiring without needing a live Ollama/Anthropic reachable (this environment happens
to have one, but the test suite doesn't depend on that).

`get_retriever` IS overridden (to a `FakeRetriever` with one canned chunk) -- retriever
wiring is task 6.4's job, out of scope here; this task is about the LLM-port chain.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import knowledge as knowledge_module
from app.api import triage as triage_module
from app.api.knowledge import get_retriever
from app.main import app
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk
from app.models.triage import Severity, TicketMetadata, TriageCategory, TriageResult
from tests.fakes import FakeGroundedAnswerer, FakeRetriever, FakeTriageClassifier

pytestmark = pytest.mark.integration


def _triage_result() -> TriageResult:
    return TriageResult(
        severity=Severity.LOW,
        category=TriageCategory.BUG,
        summary="A minor cosmetic issue in the dashboard.",
        suggested_actions=["Investigate the CSS rule causing the misalignment."],
        confidence=0.8,
        reasoning="The description matches a known, low-impact rendering glitch.",
    )


def _grounded_answer() -> GroundedAnswer:
    return GroundedAnswer(
        answer="The checkout 500 was traced to a missing promo_code field.",
        citations=[Citation(chunk_id="chunk-1", quote="missing promo_code field")],
        insufficient_evidence=False,
    )


class _StubTriageClassifier:
    """Accepts the real adapter's constructor kwargs (ignored) and delegates to a
    `FakeTriageClassifier` so `get_classifier()`'s own real wiring code runs unchanged.
    """

    def __init__(self, **_kwargs: Any) -> None:
        self._inner = FakeTriageClassifier(outcomes=[_triage_result()])

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        return self._inner.classify(ticket_text, metadata)

    def classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Any:
        yield from self._inner.classify_stream(ticket_text, metadata)


class _StubGroundedAnswerer:
    def __init__(self, **_kwargs: Any) -> None:
        self._inner = FakeGroundedAnswerer(outcomes=[_grounded_answer()])

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        return self._inner.answer(question, chunks)


@pytest.fixture(autouse=True)
def _stub_raw_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        triage_module, "AnthropicTriageClassifier", _StubTriageClassifier
    )
    monkeypatch.setattr(triage_module, "OllamaTriageClassifier", _StubTriageClassifier)
    monkeypatch.setattr(
        knowledge_module, "AnthropicGroundedAnswerer", _StubGroundedAnswerer
    )
    monkeypatch.setattr(
        knowledge_module, "OllamaGroundedAnswerer", _StubGroundedAnswerer
    )


@pytest.fixture(autouse=True)
def _clear_retriever_override() -> Iterator[None]:
    yield
    app.dependency_overrides.pop(get_retriever, None)


def test_triage_call_through_the_full_composed_chain(client: TestClient) -> None:
    posted = client.post(
        "/bug-reports",
        json={
            "kind": "bug",
            "source": "jira",
            "title": "dashboard layout glitch",
            "description": "a minor cosmetic alignment issue on the dashboard",
            "occurred_at": "2026-01-01T12:00:00+02:00",
        },
    )
    assert posted.status_code == 202
    report_id = posted.json()["id"]

    response = client.post(f"/bug-reports/{report_id}/triage")

    assert response.status_code == 200
    assert "x-trace-id" in response.headers
    trace_id = response.headers["x-trace-id"]
    assert len(trace_id) == 32  # 32-hex-char lowercase OTel trace id
    assert all(c in "0123456789abcdef" for c in trace_id)
    body = response.json()
    assert body["summary"] == _triage_result().summary


def test_knowledge_query_call_through_the_full_composed_chain(
    client: TestClient,
) -> None:
    app.dependency_overrides[get_retriever] = lambda: FakeRetriever(
        [
            RetrievedChunk(
                chunk_id="chunk-1",
                document_id="doc-1",
                source_type="incident",
                content="Checkout 500s traced to a missing promo_code field.",
                score=0.9,
                metadata={},
            )
        ]
    )

    response = client.post(
        "/knowledge/query", json={"question": "why did checkout return a 500?"}
    )

    assert response.status_code == 200
    assert "x-trace-id" in response.headers
    trace_id = response.headers["x-trace-id"]
    assert len(trace_id) == 32
    assert all(c in "0123456789abcdef" for c in trace_id)
    body = response.json()
    assert body["answer"] == _grounded_answer().answer
    assert body["insufficient_evidence"] is False
