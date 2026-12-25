"""`TestClient` coverage of `POST /bug-reports/{report_id}/agent-triage` and
`POST /bug-reports/{report_id}/agent-triage/{run_id}/approve`, one test per scenario
in `openspec/changes/agents-and-mcp/specs/agent-triage/spec.md` not already covered by
`tests/test_agent_runner.py` (the service layer) or the real end-to-end integration
test (`tests/integration/test_agent_runner_mcp_integration.py`). Uses
`FakeAgentLLM`/`InMemoryReportRepository` via `app.dependency_overrides`, matching
`tests/test_triage_api.py`'s override pattern. No network, no real LLM, no real MCP
server.
"""

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.agents import _RUNS, get_agent_limits, get_agent_llm, get_tool_executor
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
from app.ports import ToolExecutionTransportError
from tests.fakes import FakeAgentLLM, InMemoryReportRepository

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


class _UnreachableToolExecutor:
    """`ToolExecutorPort` double simulating the real MCP server being unreachable --
    what `McpToolExecutorAdapter` raises once its `ExceptionGroup`-unwrapping fix is
    in place. Proves `ToolExecutionTransportError` maps to 502 through the full HTTP
    layer, not just that the exception type exists.
    """

    def list_tools(self) -> list[ToolSpec]:
        raise ToolExecutionTransportError("MCP transport failure: ConnectError")

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        raise ToolExecutionTransportError("MCP transport failure: ConnectError")


class _RepoBackedToolExecutor:
    """Local `ToolExecutorPort` double: `propose_ticket_update` really mutates the
    SAME `InMemoryReportRepository` instance backing `get_repository`'s override in
    this test -- the HTTP-layer analog of the real system, where the route's own
    repository and the real MCP server's `_report_repository()` both ultimately read
    and write the same Postgres table. This is what lets this test prove, through the
    HTTP layer, that the report's status changes only after the approve call -- not
    just that the loop reached `COMPLETED`.
    """

    def __init__(self, repo: InMemoryReportRepository, tools: list[ToolSpec]) -> None:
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


class _SlowRepoBackedToolExecutor(_RepoBackedToolExecutor):
    """Same as `_RepoBackedToolExecutor`, but `execute()` sleeps briefly first.

    Widens the window between `approve_agent_triage` reading `_RUNS[run_id]` and
    writing the resolved state back, so two concurrent approve calls racing for the
    same run_id can be deterministically exercised in a test, rather than relying on
    two threads happening to be scheduled within a near-instant window.
    """

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        time.sleep(0.05)
        return super().execute(tool_name, arguments)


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
def _default_agent_limits() -> Iterator[None]:
    """`get_agent_limits` reads `get_settings()`, which needs `DATABASE_URL` -- not set
    for unit tests. Override it with the same defaults `agent_runner.run` itself uses,
    the same way every test here already overrides `get_agent_llm`/`get_tool_executor`.
    """
    app.dependency_overrides[get_agent_limits] = lambda: (8, 20000)
    yield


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


def test_start_agent_triage_502_when_mcp_server_unreachable(
    repo: InMemoryReportRepository,
) -> None:
    report_id = _seed(repo)
    app.dependency_overrides[get_agent_llm] = lambda: FakeAgentLLM(outcomes=[])
    app.dependency_overrides[get_tool_executor] = lambda: _UnreachableToolExecutor()

    response = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")

    assert response.status_code == 502
    assert "detail" in response.json()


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


def test_concurrent_approvals_execute_the_pending_call_exactly_once(
    repo: InMemoryReportRepository,
) -> None:
    """Two approve calls for the same run_id, fired as close to simultaneously as a
    thread pool allows, must not both execute the pending destructive call.

    `_SlowRepoBackedToolExecutor.execute()` sleeps 50ms before touching the repository,
    widening the window between `approve_agent_triage` reading `_RUNS[run_id]` and
    writing the resolved state back far past normal thread-scheduling jitter. Without
    `_RUNS_LOCK` around that whole read-resume-write sequence, both requests would read
    the still-`AWAITING_APPROVAL` state and both call `agent_runner.resume(approved=True)`
    -- this test would then see two tool executions and two 200 responses instead of one
    200 and one 409. Run locally against a commit before the `_RUNS_LOCK` fix to confirm
    it would indeed fail there (verified during this change's own review).
    """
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
    tools = _SlowRepoBackedToolExecutor(repo, [_destructive_tool_spec()])
    app.dependency_overrides[get_agent_llm] = lambda: llm
    app.dependency_overrides[get_tool_executor] = lambda: tools

    start = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")
    run_id = start.json()["run_id"]

    def _approve() -> int:
        return (
            TestClient(app)
            .post(
                f"/bug-reports/{report_id}/agent-triage/{run_id}/approve",
                json={"approved": True},
            )
            .status_code
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [
            f.result() for f in [pool.submit(_approve), pool.submit(_approve)]
        ]

    statuses = sorted([first, second])
    assert statuses == [200, 409]
    propose_calls = [c for c in tools.calls if c[0] == "propose_ticket_update"]
    assert len(propose_calls) == 1


def _lookup_tool_spec() -> ToolSpec:
    return ToolSpec(
        name="lookup_runbook",
        description="look up a runbook step",
        parameters={},
        is_destructive=False,
    )


def test_approve_resumes_with_configured_limits_not_hardcoded_defaults(
    repo: InMemoryReportRepository,
) -> None:
    """Regression test for the bug where `approve_agent_triage` called
    `agent_runner.resume(...)` with no `max_steps`/`max_total_tokens` at all, silently
    falling back to `agent_runner.py`'s hardcoded `DEFAULT_MAX_STEPS = 8` /
    `DEFAULT_MAX_TOTAL_TOKENS = 20000` instead of the operator-configured
    `AGENT_MAX_STEPS`/`AGENT_MAX_TOTAL_TOKENS` the `get_agent_limits` override below
    simulates -- `start_agent_triage` already passed these through correctly; only the
    approve path was missing them.

    Overrides `get_agent_limits` to (3, 500) -- far below the module defaults of
    (8, 20000) -- then drives a run to `awaiting_approval` and approves it. The fake
    LLM is scripted with exactly 3 more non-final, non-destructive-tool-call steps
    for the post-approval loop (plus the initial step that paused for approval).

    With the fix, `resume()` is given `max_steps=3`, so the loop stops with
    `max_steps_reached` after consuming exactly those 3 scripted steps. Without the
    fix, `resume()` would fall back to `max_steps=8`: the loop would try a 4th
    post-approval step, `FakeAgentLLM` would raise `AssertionError` (its outcomes
    exhausted), and this test would fail with that exception instead of asserting
    `max_steps_reached` -- proving the configured limit, not the hardcoded default,
    is what actually governs the resumed run.
    """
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
            *(
                AgentStep(
                    tool_calls=[
                        ToolCallRequest(
                            call_id=f"lookup-{i}",
                            tool_name="lookup_runbook",
                            tool_arguments={"query": f"step-{i}"},
                        )
                    ],
                    usage=_USAGE,
                )
                for i in range(3)
            ),
        ]
    )
    tools = _RepoBackedToolExecutor(
        repo, [_destructive_tool_spec(), _lookup_tool_spec()]
    )
    app.dependency_overrides[get_agent_llm] = lambda: llm
    app.dependency_overrides[get_tool_executor] = lambda: tools
    app.dependency_overrides[get_agent_limits] = lambda: (3, 500)

    start = TestClient(app).post(f"/bug-reports/{report_id}/agent-triage")
    assert start.status_code == 200
    assert start.json()["stop_reason"] == "awaiting_approval"
    run_id = start.json()["run_id"]

    approve = TestClient(app).post(
        f"/bug-reports/{report_id}/agent-triage/{run_id}/approve",
        json={"approved": True},
    )

    assert approve.status_code == 200
    assert approve.json()["stop_reason"] == "max_steps_reached"
