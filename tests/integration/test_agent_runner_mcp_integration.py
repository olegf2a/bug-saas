"""Integration test for task 5.2 of `agents-and-mcp`: `AgentRunner` driven by a real
`McpToolExecutorAdapter` against the real MCP server (`adapters/mcp/server.py`, run via
the shared `running_mcp_server` fixture in `tests/integration/conftest.py`), for a full
multi-step scenario -- search an incident, check a runbook, then pause for approval
before the one destructive call, resuming only once approved.

The LLM side is a scripted `FakeAgentLLM`, not a real Anthropic/Ollama call: this test's
job is proving `AgentRunner`'s own loop (safeguards, HITL gate, `resume()`) works
correctly when its `ToolExecutorPort` is the real MCP client/server pair, not re-proving
`AnthropicAgentLLM`/`OllamaAgentLLM` (already covered by their own adapter tests) or
requiring a real API key/Ollama instance for `make test-integration` to pass, matching
every other suite in this project ("make check / make test-integration need neither a
real key, a running Ollama, nor a running PostgreSQL" -- except here PostgreSQL really
is needed, since this is specifically proving the real DB write happens only after
approval).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.adapters.mcp.client_adapter import McpToolExecutorAdapter
from app.adapters.pg_repository import PgReportRepository
from app.models.agent import AgentStep, StopReason, TokenUsage, ToolCallRequest
from app.models.bug_report import BugReportCreate, Kind, Source
from app.services import agent_runner
from tests.fakes import FakeAgentLLM

pytestmark = pytest.mark.integration

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


def _seed_report(engine: Engine) -> str:
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        repo = PgReportRepository(session)
        report, _created = repo.add(
            BugReportCreate(
                kind=Kind.BUG,
                source=Source.SENTRY,
                title="Checkout fails with 500",
                description="Promo code missing from order payload.",
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )
        repo.commit()
        return str(report.id)


def _stored_status(engine: Engine, report_id: str) -> str:
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        stored = PgReportRepository(session).get(uuid.UUID(report_id))
    assert stored is not None
    return stored.status.value


def test_multi_step_run_pauses_for_approval_then_persists_only_after_it(
    running_mcp_server: str, engine: Engine
) -> None:
    report_id = _seed_report(engine)
    tools = McpToolExecutorAdapter(base_url=running_mcp_server)
    llm = FakeAgentLLM(
        outcomes=[
            # 1. search past incidents (read-only, executes immediately)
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
            # 2. check the runbook (read-only, executes immediately)
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="2",
                        tool_name="get_runbook_steps",
                        tool_arguments={"topic": "checkout 500", "limit": 1},
                    )
                ],
                usage=_USAGE,
            ),
            # 3. propose the status update -- destructive, must pause here
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="3",
                        tool_name="propose_ticket_update",
                        tool_arguments={
                            "report_id": report_id,
                            "new_status": "triaged",
                        },
                    )
                ],
                usage=_USAGE,
            ),
            # 4. consumed only after resume() -- the run's final answer
            AgentStep(
                final_answer="Investigated and triaged the report.", usage=_USAGE
            ),
        ]
    )

    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        repo = PgReportRepository(session)
        paused = agent_runner.run(uuid.UUID(report_id), llm, tools, repo)

    assert paused is not None
    assert paused.stop_reason is StopReason.AWAITING_APPROVAL
    assert paused.pending_approval is not None
    assert paused.pending_approval.tool_name == "propose_ticket_update"
    # Two read-only steps ran for real against the MCP server; the destructive one did not.
    assert len(paused.steps) == 2
    assert _stored_status(engine, report_id) == "queued"

    completed = agent_runner.resume(paused, approved=True, llm=llm, tools=tools)

    assert completed.stop_reason is StopReason.COMPLETED
    assert completed.answer == "Investigated and triaged the report."
    assert len(completed.steps) == 3
    assert _stored_status(engine, report_id) == "triaged"
