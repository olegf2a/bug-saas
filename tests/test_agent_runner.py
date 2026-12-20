from uuid import uuid4

from app.models.agent import AgentStep, StopReason, ToolCallRequest, ToolResult, ToolSpec, TokenUsage
from app.services import agent_runner
from tests.fakes import FakeAgentLLM, FakeToolExecutor

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


def test_completed_after_one_tool_call_then_final_answer() -> None:
    report_id = uuid4()
    tool_spec = ToolSpec(
        name="search_incidents",
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )
    llm = FakeAgentLLM(
        outcomes=[
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="call-1",
                        tool_name="search_incidents",
                        tool_arguments={"query": "500 error"},
                    )
                ],
                usage=_USAGE,
            ),
            AgentStep(final_answer="Likely a checkout regression.", usage=_USAGE),
        ]
    )
    tools = FakeToolExecutor(
        tools=[tool_spec],
        results={
            "search_incidents": ToolResult(
                content="incident-42: checkout 500s", is_error=False
            )
        },
    )

    state = agent_runner.run(report_id, llm, tools)

    assert state.report_id == report_id
    assert state.stop_reason is StopReason.COMPLETED
    assert state.answer == "Likely a checkout regression."
    assert len(state.steps) == 1
    step = state.steps[0]
    assert step.tool_name == "search_incidents"
    assert step.tool_arguments == {"query": "500 error"}
    assert step.tool_result_summary == "incident-42: checkout 500s"
    assert step.rejected is False
    assert len(llm.calls) == 2
    assert tools.calls == [("search_incidents", {"query": "500 error"})]
