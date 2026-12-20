from uuid import UUID, uuid4

from app.models.agent import AgentMessage, AgentState, AgentStepRecord, StopReason
from app.ports import AgentLLMPort, ToolExecutorPort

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

    This task (2.2) adds the step limit and token budget around task 2.1's happy-path
    loop. Doom-loop detection and the HITL gate are separate, later tasks (2.3/2.4)
    that extend this same per-iteration loop with their own `StopReason`s.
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
