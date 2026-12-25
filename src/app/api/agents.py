"""HTTP layer for the bounded, human-in-the-loop-gated agent-triage flow (homework 7).

Composition roots here choose the configured `AgentLLMPort` (`settings.llm_provider`,
the same setting `api/triage.py`'s `get_classifier` already reads) and build the one
production `ToolExecutorPort`, `McpToolExecutorAdapter`, pointed at the custom MCP
server's Streamable HTTP endpoint (`settings.mcp_base_url`).

Run state (`AgentState`, keyed by `run_id`) lives in an in-memory, process-local dict,
not Postgres -- `design.md` Decision 5's deliberate, documented limitation: a run
paused awaiting approval does not survive a restart or move across worker processes.
Nothing in this project's scope needs it to.
"""

import threading
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app.adapters.llm.anthropic_agent import AnthropicAgentLLM
from app.adapters.llm.ollama_agent import OllamaAgentLLM
from app.adapters.mcp.client_adapter import McpToolExecutorAdapter
from app.api.bug_reports import Repo
from app.core.config import get_settings
from app.models.agent import (
    AgentRunRequest,
    AgentRunResponse,
    AgentState,
    ApproveRequest,
    StopReason,
)
from app.ports import AgentLLMPort, ToolExecutorPort
from app.services import agent_runner

router = APIRouter(tags=["agents"])


async def tool_execution_transport_error_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Map ToolExecutionTransportError to 502, the same upstream-call-failed status
    LLMTransportError already uses -- the MCP server is itself an upstream service
    call, structurally the same kind of failure, and this project has no separate
    convention for a different upstream. Never includes the server's base URL or
    the original exception text in the response.
    """
    return JSONResponse(status_code=502, content={"detail": "Agent tool call failed"})


# Process-local, run-id-keyed run store (design.md Decision 5): a paused run is only
# ever resumed on the same worker process that started it within this project's scope.
_RUNS: dict[UUID, AgentState] = {}
# FastAPI runs sync `def` routes in a thread pool, so two concurrent approve calls for
# the same run_id could otherwise both read the still-AWAITING_APPROVAL state before
# either writes the resolved one back, and both execute the pending destructive call.
# One global lock (not per-run) is simplest and cheap enough: approvals are rare,
# human-paced events, not a hot path, so serializing all of them briefly costs nothing
# observable. It must cover the full check-resume-write sequence, not just the dict
# read/write either side of it -- the race is about not calling resume() twice, not
# about the dict itself being inconsistent.
_RUNS_LOCK = threading.Lock()


def get_agent_llm() -> Iterator[AgentLLMPort]:
    """One `AgentLLMPort` per request, chosen by the same `settings.llm_provider`
    `api/triage.py`'s `get_classifier` already reads -- no separate provider knob for
    the agent loop (design.md Decision 9).
    """
    settings = get_settings()
    if settings.llm_provider == "anthropic":
        yield AnthropicAgentLLM(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
    else:
        yield OllamaAgentLLM(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )


AgentLLM = Annotated[AgentLLMPort, Depends(get_agent_llm)]


def get_tool_executor() -> Iterator[ToolExecutorPort]:
    """The one production `ToolExecutorPort`: a real MCP client against the custom
    MCP server's Streamable HTTP endpoint.
    """
    yield McpToolExecutorAdapter(base_url=get_settings().mcp_base_url)


ToolExecutor = Annotated[ToolExecutorPort, Depends(get_tool_executor)]


def get_agent_limits() -> tuple[int, int]:
    """The step-count and token-budget safeguards `services/agent_runner.py` already
    enforces (`max_steps`, `max_total_tokens`), read from settings so an operator can
    tune them via env vars without a code change. A `Depends` like `get_agent_llm` and
    `get_tool_executor` above, so tests can override it the same way.
    """
    settings = get_settings()
    return settings.agent_max_steps, settings.agent_max_total_tokens


AgentLimits = Annotated[tuple[int, int], Depends(get_agent_limits)]


def _to_response(state: AgentState) -> AgentRunResponse:
    if state.stop_reason is None:  # pragma: no cover - defensive, always set by return
        raise RuntimeError("agent run ended with no stop reason")
    return AgentRunResponse(
        run_id=state.run_id,
        stop_reason=state.stop_reason,
        steps=state.steps,
        pending_approval=state.pending_approval,
        answer=state.answer,
    )


@router.post(
    "/bug-reports/{report_id}/agent-triage",
    responses={
        404: {"description": "Bug report not found"},
        502: {"description": "Agent tool call failed"},
    },
)
def start_agent_triage(
    report_id: UUID,
    repo: Repo,
    llm: AgentLLM,
    tools: ToolExecutor,
    limits: AgentLimits,
    body: AgentRunRequest = AgentRunRequest(),  # noqa: B008 - immutable, empty model
) -> AgentRunResponse:
    """Start a bounded investigation of a stored report."""
    max_steps, max_total_tokens = limits
    state = agent_runner.run(
        report_id,
        llm,
        tools,
        repo,
        max_steps=max_steps,
        max_total_tokens=max_total_tokens,
    )
    if state is None:
        raise HTTPException(status_code=404, detail="Bug report not found")
    _RUNS[state.run_id] = state
    return _to_response(state)


@router.post(
    "/bug-reports/{report_id}/agent-triage/{run_id}/approve",
    responses={
        404: {"description": "Run not found"},
        409: {"description": "Run is not awaiting approval"},
        502: {"description": "Agent tool call failed"},
    },
)
def approve_agent_triage(
    report_id: UUID,
    run_id: UUID,
    body: ApproveRequest,
    llm: AgentLLM,
    tools: ToolExecutor,
    limits: AgentLimits,
) -> AgentRunResponse:
    """Resume a run paused awaiting approval: approve its pending call, or decline it."""
    max_steps, max_total_tokens = limits
    with _RUNS_LOCK:
        state = _RUNS.get(run_id)
        if state is None or state.report_id != report_id:
            raise HTTPException(status_code=404, detail="Run not found")
        if state.stop_reason is not StopReason.AWAITING_APPROVAL:
            raise HTTPException(status_code=409, detail="Run is not awaiting approval")
        resumed = agent_runner.resume(
            state,
            approved=body.approved,
            llm=llm,
            tools=tools,
            max_steps=max_steps,
            max_total_tokens=max_total_tokens,
        )
        _RUNS[run_id] = resumed
        return _to_response(resumed)
