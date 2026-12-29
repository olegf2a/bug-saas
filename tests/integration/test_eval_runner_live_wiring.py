"""Integration test for task 5.1 of `evals-ci`: proves `evals/runner.py`'s live-backend
wiring (the composition pattern `build_live_backend` assembles) actually reaches real
infrastructure for both evaluated surfaces -- a real MCP server + real Postgres for the
agent surface, a real Postgres hybrid retriever for the rag surface -- while substituting
`FakeAgentLLM`/`FakeJudgeLLM`/`FakeGroundedAnswerer`/`FakeEmbeddingAdapter` for the actual
LLM/embedding calls. Mirrors exactly how `test_agent_runner_mcp_integration.py` already
proves real-MCP-server wiring without spending real API money or needing a running
Ollama/Anthropic.

Builds `EvalBackend` by hand from the same real adapters `build_live_backend` would have
chosen, rather than calling `build_live_backend` itself: that function additionally picks a
provider from `Settings` and opens its own DB engine/session via `get_settings()`/
`get_session_factory()`, neither of which this test wants to depend on -- the same reason
`test_agent_runner_mcp_integration.py` builds a real `McpToolExecutorAdapter` by hand rather
than going through `api/agents.py`'s `get_tool_executor`.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.adapters.mcp.client_adapter import McpToolExecutorAdapter
from app.adapters.pg_repository import PgReportRepository
from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.adapters.retrieval.pg_knowledge_index import PgKnowledgeIndexRepository
from app.models.agent import AgentStep, TokenUsage, ToolCallRequest
from app.models.bug_report import Source
from app.models.knowledge import ChunkRecord, Citation, GroundedAnswer, SearchQuery
from evals.runner import EvalBackend, run_case
from evals.schema import EvalCase, EvalExpectation
from evals.seed import seed_agent_case_report
from tests.fakes import (
    FakeAgentLLM,
    FakeEmbeddingAdapter,
    FakeGroundedAnswerer,
    FakeJudgeLLM,
    FakeRetriever,
    FakeToolExecutor,
)

pytestmark = pytest.mark.integration

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


def test_agent_surface_case_runs_against_real_mcp_server_and_seeds_a_real_report(
    running_mcp_server: str, engine: Engine
) -> None:
    session_factory = sessionmaker(bind=engine)
    tools = McpToolExecutorAdapter(base_url=running_mcp_server)
    agent_llm = FakeAgentLLM(
        outcomes=[
            # 1. search past incidents (read-only, executes immediately against the
            #    real MCP server -- no destructive call, so the run never pauses).
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="1",
                        tool_name="search_incidents",
                        tool_arguments={"query": "checkout 500", "limit": 1},
                    )
                ],
                usage=_USAGE,
            ),
            # 2. final answer.
            AgentStep(final_answer="Investigated and resolved.", usage=_USAGE),
        ]
    )
    case = EvalCase(
        id="agent-live-1",
        category="happy_path",
        surface="agent",
        input={
            "title": "Checkout fails with 500",
            "description": "Promo code missing from order payload.",
        },
        expected=EvalExpectation(),
    )

    with session_factory() as session:
        report_repo = PgReportRepository(session)
        # Seed directly first (idempotent): `run_case` -> `_run_agent_case` seeds the
        # same case again internally, but this gives the test the report's real id to
        # verify durability with afterward, without inventing a second lookup path.
        seeded = seed_agent_case_report(case, report_repo)

        backend = EvalBackend(
            retriever=FakeRetriever([]),
            answerer=FakeGroundedAnswerer([]),
            agent_llm=agent_llm,
            tool_executor=tools,
            report_repo=report_repo,
            judge=FakeJudgeLLM([]),
        )

        result = run_case(case, backend)

    # No rubric on this case, so the judge (`FakeJudgeLLM([])`, scripted with zero
    # outcomes) is never consulted -- `judge.maybe_judge`'s own skip condition would
    # raise `AssertionError` on a `judge()` call against an empty `FakeJudgeLLM`,
    # so simply not crashing here already proves the judge was skipped.
    assert result.level1_passed is True
    assert result.passed is True

    with session_factory() as verify_session:
        stored = PgReportRepository(verify_session).get(seeded.id)
    assert stored is not None
    assert stored.source is Source.EVAL


def test_rag_surface_case_runs_against_a_real_retriever_and_finds_the_seeded_chunk(
    engine: Engine,
) -> None:
    session_factory = sessionmaker(bind=engine)
    embedder = FakeEmbeddingAdapter()
    content = "checkout payment failure promo code"

    with session_factory() as session:
        PgKnowledgeIndexRepository(session).replace_document_chunks(
            document_id="runbook:test-doc",
            source_type="runbook",
            doc_hash="irrelevant-test-hash",
            chunks=[
                ChunkRecord(
                    chunk_index=0,
                    content=content,
                    content_hash="irrelevant",
                    metadata={},
                    embedding=embedder.embed_documents([content])[0],
                )
            ],
            embedding_model="fake",
        )
        session.commit()

        retriever = PgHybridRetriever(session, embedder)
        # Probe the real retriever once ourselves to learn the chunk's real (DB-generated)
        # id before scripting `FakeGroundedAnswerer`'s citation -- `replace_document_chunks`
        # assigns the chunk a fresh `uuid4()` internally, so there is no other way to know
        # it ahead of time.
        probe = retriever.retrieve(SearchQuery(text=content, top_k=5))
        assert len(probe) == 1
        chunk_id = probe[0].chunk_id

        answerer = FakeGroundedAnswerer(
            [
                GroundedAnswer(
                    answer="Check for a missing promo code field in the order payload.",
                    citations=[Citation(chunk_id=chunk_id, quote=content)],
                    insufficient_evidence=False,
                )
            ]
        )
        backend = EvalBackend(
            retriever=retriever,
            answerer=answerer,
            agent_llm=FakeAgentLLM([]),
            tool_executor=FakeToolExecutor([], {}),
            report_repo=PgReportRepository(session),
            judge=FakeJudgeLLM([]),
        )
        case = EvalCase(
            id="rag-live-1",
            category="happy_path",
            surface="rag",
            input={"question": content},
            expected=EvalExpectation(expected_document_ids=["runbook:test-doc"]),
        )

        result = run_case(case, backend)

    assert result.level2_metrics["recall_at_k"] == 1.0
    assert result.level1_passed is True
    assert result.passed is True
