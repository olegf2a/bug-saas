"""Integration test for task 6.4: proves `InstrumentedRetriever`/`InstrumentedToolExecutor`
are genuinely wired into `api/knowledge.py`'s `get_retriever` (this file only exercises the
knowledge-query side; `get_tool_executor`'s own wiring is exercised unit-level in
`tests/test_agents_api.py`, which still passes unmodified per task 6.4's own wording) and
that their spans nest under `TracingMiddleware`'s (2.5) request-level root span, inside the
SAME trace the response's `X-Trace-Id` header carries.

Does NOT override `get_retriever` itself (that would bypass task 6.4's own wiring entirely --
the same reasoning `test_production_guardrails_e2e.py` already documents for
`get_classifier`/`get_answerer`). Instead it monkeypatches the RAW classes `get_retriever`
constructs (`PgHybridRetriever`, `OllamaEmbeddingAdapter` -- `Settings.embedding_provider`'s
default) in `app.api.knowledge`'s own namespace to small stubs, mirroring
`test_production_guardrails_e2e.py`'s technique for the raw LLM-provider classes. The
generation side reuses that same file's `AnthropicGroundedAnswerer`/`OllamaGroundedAnswerer`
stubbing technique directly (redefined here rather than imported, since the other module's
helpers are private).

Reading the real finished spans out of the real, globally-registered `TracerProvider`
(instead of overriding any `Depends(...)` factory) needs OpenTelemetry's and Starlette's own
"first call wins, then caches" global state reset -- see `_span_capture` below for the full,
deliberately-documented mechanism and why it is necessary.
"""

from __future__ import annotations

from typing import Any

import opentelemetry.trace as otel_trace
import pytest
from fastapi.testclient import TestClient
from opentelemetry.util._once import Once

from app.adapters.observability import middleware as middleware_module
from app.adapters.observability.tracing import TracerProviderBundle
from app.adapters.observability.tracing import (
    build_tracer_provider as _real_build_tracer_provider,
)
from app.api import knowledge as knowledge_module
from app.core.config import Settings
from app.main import app
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk
from tests.fakes import FakeGroundedAnswerer

pytestmark = pytest.mark.integration


def _grounded_answer() -> GroundedAnswer:
    return GroundedAnswer(
        answer="The checkout 500 was traced to a missing promo_code field.",
        citations=[Citation(chunk_id="chunk-1", quote="missing promo_code field")],
        insufficient_evidence=False,
    )


class _StubGroundedAnswerer:
    """Accepts the real adapter's constructor kwargs (ignored) and delegates to a
    `FakeGroundedAnswerer` so `get_answerer()`'s own real wiring code runs unchanged --
    same technique as `test_production_guardrails_e2e.py`'s own `_StubGroundedAnswerer`.
    """

    def __init__(self, **_kwargs: Any) -> None:
        self._inner = FakeGroundedAnswerer(outcomes=[_grounded_answer()])

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        return self._inner.answer(question, chunks)


_CANNED_CHUNK = RetrievedChunk(
    chunk_id="chunk-1",
    document_id="doc-1",
    source_type="incident",
    content="Checkout 500s traced to a missing promo_code field.",
    score=0.9,
    metadata={},
)


class _StubEmbedder:
    """Accepts the real `OllamaEmbeddingAdapter` constructor kwargs (ignored); never
    actually called since `_StubRetriever.retrieve` below ignores the embedder it was
    built with, matching the real `get_retriever` body's shape (it builds an embedder and
    hands it to the retriever, which decides when/whether to call it).
    """

    def __init__(self, **_kwargs: Any) -> None:
        pass


class _StubRetriever:
    """Accepts the real `PgHybridRetriever` constructor kwargs (ignored) and returns one
    canned chunk -- no real DB query, no real embedding call, exactly mirroring task 6.3's
    "fake only the deepest I/O" principle, applied here to the retrieval side specifically
    (task 6.3 did not need to, since it overrode `get_retriever` wholesale; this task's
    whole point is that `get_retriever`'s own body, including its `InstrumentedRetriever`
    wrapping, must run for real).
    """

    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def retrieve(self, query: Any) -> list[RetrievedChunk]:
        return [_CANNED_CHUNK]


@pytest.fixture(autouse=True)
def _stub_raw_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        knowledge_module, "AnthropicGroundedAnswerer", _StubGroundedAnswerer
    )
    monkeypatch.setattr(
        knowledge_module, "OllamaGroundedAnswerer", _StubGroundedAnswerer
    )
    monkeypatch.setattr(knowledge_module, "PgHybridRetriever", _StubRetriever)
    monkeypatch.setattr(knowledge_module, "OllamaEmbeddingAdapter", _StubEmbedder)


@pytest.fixture
def _span_capture(monkeypatch: pytest.MonkeyPatch) -> list[TracerProviderBundle]:
    """Force both of OpenTelemetry's and Starlette's own "set/build once" global caches to
    reset, so the NEXT request through the real, shared `app` singleton rebuilds
    `TracingMiddleware` from scratch and genuinely re-registers a fresh `TracerProvider` as
    OpenTelemetry's global default -- and capture that fresh `TracerProviderBundle` (the
    project's own public dataclass, not an OTel SDK internal) so the test can read its
    `in_memory_exporter.get_finished_spans()` afterward.

    Necessary because: (1) Starlette only constructs each middleware instance once, lazily,
    on the first request, caching the whole stack on `app.middleware_stack` -- if any earlier
    test in this pytest session already sent a request through the real `app`,
    `TracingMiddleware.__init__` (and its internal `build_tracer_provider` call) has already
    run and won't run again; (2) `TracingMiddleware.__init__` registers its `TracerProvider`
    as OpenTelemetry's GLOBAL default via `opentelemetry.trace.set_tracer_provider(...)`
    (task 6.1's fix for the per-request-factory thread-leak -- see `middleware.py`'s own
    module docstring), and `set_tracer_provider` is designed to succeed only once per
    process; a second call silently no-ops.

    Monkeypatching `build_tracer_provider` AS BOUND IN `middleware_module`'s OWN NAMESPACE
    (not the original in `tracing.py`, since `middleware.py` does
    `from app.adapters.observability.tracing import build_tracer_provider`) lets this capture
    the exact bundle `TracingMiddleware.__init__` builds and globally registers, without
    reaching into any OTel SDK private internals -- the capture itself only ever touches the
    project's own public `TracerProviderBundle`.

    No teardown of the global state is needed/attempted: leaving the freshly-registered
    provider "live" for the rest of the pytest session is fine and matches how
    `TracingMiddleware`'s own registration already behaves for every other test that happens
    to run after this one (`middleware.py`'s own "fallback tracer is safe" philosophy).
    """
    captured_bundles: list[TracerProviderBundle] = []

    def _capturing_build(settings: Settings) -> TracerProviderBundle:
        bundle = _real_build_tracer_provider(settings)
        captured_bundles.append(bundle)
        return bundle

    monkeypatch.setattr(middleware_module, "build_tracer_provider", _capturing_build)

    otel_trace._TRACER_PROVIDER_SET_ONCE = Once()
    otel_trace._TRACER_PROVIDER = None
    app.middleware_stack = None

    return captured_bundles


def test_knowledge_query_trace_has_both_retrieval_and_generation_spans(
    client: TestClient, _span_capture: list[TracerProviderBundle]
) -> None:
    response = client.post(
        "/knowledge/query", json={"question": "why did checkout return a 500?"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == _grounded_answer().answer
    assert body["insufficient_evidence"] is False

    trace_id_header = response.headers["x-trace-id"]
    assert len(_span_capture) == 1

    spans = _span_capture[0].in_memory_exporter.get_finished_spans()  # type: ignore[union-attr]
    matching_trace_spans = [
        s
        for s in spans
        if s.context is not None
        and format(s.context.trace_id, "032x") == trace_id_header
    ]
    span_names = {s.name for s in matching_trace_spans}

    assert "retrieval" in span_names
    assert "knowledge.answer" in span_names
    assert "http.request" in span_names
