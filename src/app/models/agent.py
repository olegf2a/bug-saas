from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator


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
    answer: str | None = None
    total_tokens: int = 0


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


class AgentMessage(BaseModel):
    """One message in the conversation an `AgentLLMPort` step is given.

    `tool_call_id`/`tool_name` are set only for a `role="tool"` message — the
    result of a previously requested tool call being fed back to the model.
    `tool_calls` is set only for a `role="assistant"` message that is requesting a
    tool call — the turn a real provider (Anthropic, OpenAI-compatible) requires to
    appear immediately before the matching `role="tool"` result when replaying
    history, mirroring what `anthropic_classifier.py`/`ollama_classifier.py` already
    do for the single-shot triage flow.
    """

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant", "tool"]
    content: str
    tool_call_id: str | None = None
    tool_name: str | None = None
    tool_calls: list["ToolCallRequest"] | None = None


class TokenUsage(BaseModel):
    """Token cost of a single `AgentLLMPort.step` call."""

    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int
    completion_tokens: int


class ToolCallRequest(BaseModel):
    """One tool call the model asked for in a step. `call_id` lets the matching
    `AgentStepRecord`/tool result be paired back to this specific request when a
    step asks for more than one call at once.
    """

    model_config = ConfigDict(extra="forbid")

    call_id: str
    tool_name: str
    tool_arguments: dict[str, object]


class AgentStep(BaseModel):
    """What `AgentLLMPort.step` returns: either one or more tool calls to make, or
    a final answer -- never both, never neither.
    """

    model_config = ConfigDict(extra="forbid")

    tool_calls: list[ToolCallRequest] = []
    final_answer: str | None = None
    usage: TokenUsage

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> "AgentStep":
        has_tool_calls = len(self.tool_calls) > 0
        has_final_answer = self.final_answer is not None
        if has_tool_calls == has_final_answer:
            raise ValueError(
                "a step has either tool_calls or a final_answer, never both or neither"
            )
        return self
