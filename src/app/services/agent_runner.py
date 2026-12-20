from uuid import UUID, uuid4

from app.models.agent import AgentMessage, AgentState, AgentStepRecord, StopReason
from app.ports import AgentLLMPort, ToolExecutorPort


def run(report_id: UUID, llm: AgentLLMPort, tools: ToolExecutorPort) -> AgentState:
    """Run a bounded ReAct loop investigating `report_id`: call the model, execute any
    tools it requests, feed each result back, and repeat until a final answer arrives.

    This is the happy-path loop only (task 2.1). It deliberately has no step limit,
    token budget, doom-loop detection, or HITL gate yet -- those are added around this
    same per-iteration loop by later tasks, each ending it with a different
    `StopReason` instead of looping to a final answer.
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

    while True:
        step = llm.step(messages, tool_specs)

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
