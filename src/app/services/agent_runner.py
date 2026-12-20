import json
from uuid import UUID, uuid4

from app.models.agent import AgentMessage, AgentState, AgentStepRecord, StopReason
from app.ports import AgentLLMPort, ToolExecutorPort

# How many times an identical (tool_name, arguments) pair may be attempted before the
# run stops instead of attempting it again -- the spec's own scenario executes and
# records two attempts, then stops before a third.
_MAX_IDENTICAL_CALL_ATTEMPTS = 2


def _normalize_args(arguments: dict[str, object]) -> str:
    """A stable, order-independent key for comparing two calls' arguments."""
    return json.dumps(arguments, sort_keys=True)

# 6-8 ReAct rounds is the homework brief's own guidance for a default step limit.
DEFAULT_MAX_STEPS = 8
# No spec-mandated number; a generous but real ceiling so a run that keeps finding
# reasons to call tools still stops well before an open-ended cost.
DEFAULT_MAX_TOTAL_TOKENS = 20000


def run(
    report_id: UUID,
    llm: AgentLLMPort,
    tools: ToolExecutorPort,
    max_steps: int = DEFAULT_MAX_STEPS,
    max_total_tokens: int = DEFAULT_MAX_TOTAL_TOKENS,
) -> AgentState:
    """Run a bounded ReAct loop investigating `report_id`: call the model, execute any
    tools it requests, feed each result back, and repeat until a final answer arrives,
    the step limit is reached, or the token budget is exhausted.

    Tasks 2.2/2.3 add the step limit, token budget, and doom-loop detection around
    task 2.1's happy-path loop. The HITL gate is a separate, later task (2.4) that
    extends this same per-iteration loop with its own `StopReason`.
    """
    state = AgentState(run_id=uuid4(), report_id=report_id)
    # Prompt content is deliberately minimal here: what context to give the model
    # about the report, runbooks, etc. is not this task's concern.
    messages: list[AgentMessage] = [
        AgentMessage(
            role="user",
            content=f"Investigate bug report {report_id} and propose a next action.",
        )
    ]
    tool_specs = tools.list_tools()
    total_tokens = 0

    for _ in range(max_steps):
        if total_tokens >= max_total_tokens:
            _finish_under_exhausted_budget(state, llm, messages)
            return state

        step = llm.step(messages, tool_specs)
        total_tokens += step.usage.prompt_tokens + step.usage.completion_tokens

        if step.final_answer is not None:
            state.answer = step.final_answer
            state.stop_reason = StopReason.COMPLETED
            return state

        for call in step.tool_calls:
            if _repeated_too_many_times(state, call.tool_name, call.tool_arguments):
                state.stop_reason = StopReason.LOOP_DETECTED
                return state

            result = tools.execute(call.tool_name, call.tool_arguments)
            state.steps.append(
                AgentStepRecord(
                    tool_name=call.tool_name,
                    tool_arguments=call.tool_arguments,
                    tool_result_summary=result.content,
                    rejected=result.is_error,
                )
            )
            messages.append(
                AgentMessage(
                    role="tool",
                    content=result.content,
                    tool_call_id=call.call_id,
                    tool_name=call.tool_name,
                )
            )

    state.stop_reason = StopReason.MAX_STEPS_REACHED
    return state


def _repeated_too_many_times(
    state: AgentState, tool_name: str, arguments: dict[str, object]
) -> bool:
    """True once `tool_name`/`arguments` already occurred this many times in the run's
    own history -- about to be attempted again, which is the doom loop.
    """
    key = (tool_name, _normalize_args(arguments))
    occurrences = sum(
        1
        for recorded in state.steps
        if recorded.tool_name is not None
        and (recorded.tool_name, _normalize_args(recorded.tool_arguments or {})) == key
    )
    return occurrences >= _MAX_IDENTICAL_CALL_ATTEMPTS


def _finish_under_exhausted_budget(
    state: AgentState, llm: AgentLLMPort, messages: list[AgentMessage]
) -> None:
    """One final call with no tools, forcing a best-effort answer from whatever is
    already in `messages`, rather than discarding the facts gathered so far.
    """
    final_step = llm.step(messages, [])
    state.answer = (
        final_step.final_answer
        if final_step.final_answer is not None
        else _fallback_summary(state)
    )
    state.stop_reason = StopReason.BUDGET_EXCEEDED


def _fallback_summary(state: AgentState) -> str:
    """Rare edge case: the forced no-tools summarization call itself requested more
    tool calls instead of answering. Build a summary from the step history directly
    rather than returning no answer at all.
    """
    facts = [
        f"{step.tool_name}: {step.tool_result_summary}"
        for step in state.steps
        if step.tool_result_summary
    ]
    if not facts:
        return "Token budget exhausted before any usable facts were gathered."
    return "Token budget exhausted; facts gathered so far -- " + "; ".join(facts)
