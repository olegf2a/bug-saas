from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StopReason(StrEnum):
    COMPLETED = "completed"
    MAX_STEPS_REACHED = "max_steps_reached"
    BUDGET_EXCEEDED = "budget_exceeded"
    LOOP_DETECTED = "loop_detected"
    AWAITING_APPROVAL = "awaiting_approval"


class ToolSpec(BaseModel):
    """What a tool looks like to the loop and to the model: its name, its argument
    shape, and whether calling it changes anything outside the conversation.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    parameters: dict[str, object]
    is_destructive: bool


class ToolResult(BaseModel):
    """What a tool call returns: already-formatted, already-truncated text, and
    whether it represents a failure rather than a usable result.
    """

    model_config = ConfigDict(extra="forbid")

    content: str
    is_error: bool


class AgentStepRecord(BaseModel):
    """One step of a run's history. `tool_name`/`tool_arguments` are None for a
    step that produced only a final answer with no tool call.
    """

    model_config = ConfigDict(extra="forbid")

    tool_name: str | None = None
    tool_arguments: dict[str, object] | None = None
    tool_result_summary: str | None = None
    rejected: bool = False


class PendingApproval(BaseModel):
    """A destructive call the run has paused on, awaiting human approval."""

    model_config = ConfigDict(extra="forbid")

    tool_name: str
    tool_arguments: dict[str, object]


class AgentState(BaseModel):
    """A run's mutable state while the loop is executing."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    report_id: UUID
    steps: list[AgentStepRecord] = []
    stop_reason: StopReason | None = None
    pending_approval: PendingApproval | None = None


class AgentRunRequest(BaseModel):
    """Body of `POST /bug-reports/{report_id}/agent-triage`.

    Empty today: the spec defines no caller-supplied input beyond the report id in
    the path. Step/token-budget limits are configuration, not per-request input
    (see design.md); this model exists so the route has a typed body rather than
    accepting an unvalidated one.
    """

    model_config = ConfigDict(extra="forbid")


class AgentRunResponse(BaseModel):
    """What both the start and the approve endpoints return: the run's identity,
    why it stopped, its full step history, the pending approval if it stopped
    awaiting one, and a best-effort answer when one exists.
    """

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    stop_reason: StopReason
    steps: list[AgentStepRecord]
    pending_approval: PendingApproval | None = None
    answer: str | None = None


class ApproveRequest(BaseModel):
    """Body of `POST /bug-reports/{report_id}/agent-triage/{run_id}/approve`."""

    model_config = ConfigDict(extra="forbid")

    approved: bool
