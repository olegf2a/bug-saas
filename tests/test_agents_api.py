"""`TestClient` coverage of `POST /bug-reports/{report_id}/agent-triage` and
`POST /bug-reports/{report_id}/agent-triage/{run_id}/approve`, one test per scenario
in `openspec/changes/agents-and-mcp/specs/agent-triage/spec.md` not already covered by
`tests/test_agent_runner.py` (the service layer) or the real end-to-end integration
test (`tests/integration/test_agent_runner_mcp_integration.py`). Uses
`FakeAgentLLM`/`InMemoryReportRepository` via `app.dependency_overrides`, matching
`tests/test_triage_api.py`'s override pattern. No network, no real LLM, no real MCP
server.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.agents import _RUNS, get_agent_llm, get_tool_executor
from app.api.bug_reports import get_repository
from app.main import app
from app.models.agent import (
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolResult,
    ToolSpec,
)
from app.models.bug_report import BugReportCreate, Kind, Source, Status
from tests.fakes import FakeAgentLLM, InMemoryReportRepository

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


class _RepoBackedToolExecutor:
    """Local `ToolExecutorPort` double: `propose_ticket_update` really mutates the
    SAME `InMemoryReportRepository` instance backing `get_repository`'s override in
    this test -- the HTTP-layer analog of the real system, where the route's own
    repository and the real MCP server's `_report_repository()` both ultimately read
    and write the same Postgres table. This is what lets this test prove, through the
    HTTP layer, that the report's status changes only after the approve call -- not
    just that the loop reached `COMPLETED`.
    """

    def __init__(
        self, repo: InMemoryReportRepository, tools: list[ToolSpec]
    ) -> None:
        self._repo = repo
        self._tools = tools
        self.calls: list[tuple[str, dict[str, object]]] = []

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools)

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        self.calls.append((tool_name, dict(arguments)))
        if tool_name != "propose_ticket_update":
            return ToolResult(content="no match", is_error=False)
        updated = self._repo.update_status(
            UUID(str(arguments["report_id"])), Status.TRIAGED
        )
        if updated is None:
            return ToolResult(content="report not found", is_error=True)
        self._repo.commit()
        return ToolResult(
            content=f"status set to {updated.status.value}", is_error=False
        )


def _destructive_tool_spec() -> ToolSpec:
    return ToolSpec(
        name="propose_ticket_update",
        description="propose a status change for a report",
        parameters={},
        is_destructive=True,
    )


@pytest.fixture
def repo() -> Iterator[InMemoryReportRepository]:
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    yield fake


@pytest.fixture(autouse=True)
def _clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()
    _RUNS.clear()


def _seed(repo: InMemoryReportRepository) -> UUID:
    report, _created = repo.add(
        BugReportCreate(
            kind=Kind.BUG,
            source=Source.SENTRY,
            title="Checkout fails with 500",
            description="Promo code missing from order payload.",
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    return report.id


def test_start_agent_triage_returns_200_for_existing_report(
    repo: InMemoryReportRepository,
) -> None:
    report_id = _seed(repo)
    llm = FakeAgentLLM(outcomes=[AgentStep(final_answer="All clear.", usage=_USAGE)])
    app.dependency_overrides[get_agent_llm] = lambda: llm
    app.dependency_overrides[get_tool_executor] = lambda: _RepoBackedToolExecutor(
        repo, []
    )

    response = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")

    assert response.status_code == 200
    body = response.json()
    assert body["stop_reason"] == "completed"
    assert body["answer"] == "All clear."
    assert body["steps"] == []
    assert UUID(body["run_id"])


def test_start_agent_triage_404_for_missing_report(
    repo: InMemoryReportRepository,
) -> None:
    app.dependency_overrides[get_agent_llm] = lambda: FakeAgentLLM(outcomes=[])
    app.dependency_overrides[get_tool_executor] = lambda: _RepoBackedToolExecutor(
        repo, []
    )

    response = TestClient(app).post(f"/bug-reports/{uuid4()}/agent-triage")

    assert response.status_code == 404


def test_approve_404_for_unknown_run(repo: InMemoryReportRepository) -> None:
    report_id = _seed(repo)
    app.dependency_overrides[get_agent_llm] = lambda: FakeAgentLLM(outcomes=[])
    app.dependency_overrides[get_tool_executor] = lambda: _RepoBackedToolExecutor(
        repo, []
    )

    response = TestClient(app).post(
        f"/bug-reports/{report_id}/agent-triage/{uuid4()}/approve",
        json={"approved": True},
    )

    assert response.status_code == 404


def test_approve_409_for_already_resolved_run(repo: InMemoryReportRepository) -> None:
    report_id = _seed(repo)
    llm = FakeAgentLLM(outcomes=[AgentStep(final_answer="Done.", usage=_USAGE)])
    app.dependency_overrides[get_agent_llm] = lambda: llm
    app.dependency_overrides[get_tool_executor] = lambda: _RepoBackedToolExecutor(
        repo, []
    )

    start = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")
    run_id = start.json()["run_id"]

    response = TestClient(app).post(
        f"/bug-reports/{report_id}/agent-triage/{run_id}/approve",
        json={"approved": True},
    )

    assert response.status_code == 409


def test_full_awaiting_approval_then_approve_path_persists_status_only_after_approval(
    repo: InMemoryReportRepository,
) -> None:
    report_id = _seed(repo)
    llm = FakeAgentLLM(
        outcomes=[
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="1",
                        tool_name="propose_ticket_update",
                        tool_arguments={
                            "report_id": str(report_id),
                            "new_status": "triaged",
                        },
                    )
                ],
                usage=_USAGE,
            ),
            AgentStep(final_answer="Triaged.", usage=_USAGE),
        ]
    )
    tools = _RepoBackedToolExecutor(repo, [_destructive_tool_spec()])
    app.dependency_overrides[get_agent_llm] = lambda: llm
    app.dependency_overrides[get_tool_executor] = lambda: tools

    start = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")
    assert start.status_code == 200
    assert start.json()["stop_reason"] == "awaiting_approval"
    # The pending call has not run: no repository mutation yet.
    assert repo.get(report_id).status.value == "queued"  # type: ignore[union-attr]
    run_id = start.json()["run_id"]

    approve = TestClient(app).post(
        f"/bug-reports/{report_id}/agent-triage/{run_id}/approve",
        json={"approved": True},
    )

    assert approve.status_code == 200
    assert approve.json()["stop_reason"] == "completed"
    assert approve.json()["answer"] == "Triaged."
    # Only now -- after the approve call -- has the report's status actually changed.
    assert repo.get(report_id).status.value == "triaged"  # type: ignore[union-attr]
