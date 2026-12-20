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


def _tool_call_step(query: str) -> AgentStep:
    return AgentStep(
        tool_calls=[
            ToolCallRequest(
                call_id=f"call-{query}",
                tool_name="search_incidents",
                tool_arguments={"query": query},
            )
        ],
        usage=_USAGE,
    )


def test_max_steps_reached_without_failing() -> None:
    report_id = uuid4()
    tool_spec = ToolSpec(
        name="search_incidents",
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )
    # More tool-call outcomes than max_steps allows -- the fake must never be asked
    # for its 3rd outcome.
    llm = FakeAgentLLM(
        outcomes=[_tool_call_step("a"), _tool_call_step("b"), _tool_call_step("c")]
    )
    tools = FakeToolExecutor(
        tools=[tool_spec],
        results={"search_incidents": ToolResult(content="no match", is_error=False)},
    )

    state = agent_runner.run(report_id, llm, tools, max_steps=2)

    assert state.stop_reason is StopReason.MAX_STEPS_REACHED
    assert state.answer is None
    assert len(state.steps) == 2
    assert len(llm.calls) == 2


def test_budget_exceeded_still_yields_an_answer() -> None:
    report_id = uuid4()
    tool_spec = ToolSpec(
        name="search_incidents",
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )
    big_usage = TokenUsage(prompt_tokens=60, completion_tokens=60)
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
                usage=big_usage,
            ),
            # Forced no-tools summarization call once the budget is exhausted.
            AgentStep(final_answer="Best-effort summary from what we found.", usage=_USAGE),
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

    state = agent_runner.run(report_id, llm, tools, max_steps=8, max_total_tokens=100)

    assert state.stop_reason is StopReason.BUDGET_EXCEEDED
    assert state.answer == "Best-effort summary from what we found."
    assert len(state.steps) == 1
    # The forced summarization call must be made with no tools offered.
    assert llm.calls[-1][1] == []


def test_loop_detected_on_third_identical_call() -> None:
    report_id = uuid4()
    tool_spec = ToolSpec(
        name="search_incidents",
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )
    repeated_call = AgentStep(
        tool_calls=[
            ToolCallRequest(
                call_id="call-x",
                tool_name="search_incidents",
                tool_arguments={"query": "500 error"},
            )
        ],
        usage=_USAGE,
    )
    # Four identical-call outcomes scripted; only the first two should ever be asked
    # for -- the 3rd attempt must be caught before execution.
    llm = FakeAgentLLM(outcomes=[repeated_call, repeated_call, repeated_call, repeated_call])
    tools = FakeToolExecutor(
        tools=[tool_spec],
        results={
            "search_incidents": ToolResult(content="still no match", is_error=True)
        },
    )

    state = agent_runner.run(report_id, llm, tools, max_steps=8)

    assert state.stop_reason is StopReason.LOOP_DETECTED
    assert len(state.steps) == 2
    assert all(step.rejected for step in state.steps)
    # The model is asked a 3rd time (it's the one requesting the repeat that gets
    # caught), but the tool itself is never executed a 3rd time.
    assert len(llm.calls) == 3
    assert tools.calls == [
        ("search_incidents", {"query": "500 error"}),
        ("search_incidents", {"query": "500 error"}),
    ]


def _destructive_tool_spec() -> ToolSpec:
    return ToolSpec(
        name="propose_ticket_update",
        description="propose a status change for a report",
        parameters={},
        is_destructive=True,
    )


def test_awaiting_approval_without_executing_the_destructive_call() -> None:
    report_id = uuid4()
    llm = FakeAgentLLM(
        outcomes=[
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="call-1",
                        tool_name="propose_ticket_update",
                        tool_arguments={"status": "triaged"},
                    )
                ],
                usage=_USAGE,
            )
        ]
    )
    tools = FakeToolExecutor(
        tools=[_destructive_tool_spec()],
        results={
            "propose_ticket_update": ToolResult(content="should never run", is_error=False)
        },
    )

    state = agent_runner.run(report_id, llm, tools)

    assert state.stop_reason is StopReason.AWAITING_APPROVAL
    assert state.pending_approval is not None
    assert state.pending_approval.tool_name == "propose_ticket_update"
    assert state.pending_approval.tool_arguments == {"status": "triaged"}
    assert tools.calls == []
    assert state.steps == []


def test_approve_executes_the_pending_call_and_continues() -> None:
    report_id = uuid4()
    llm = FakeAgentLLM(
        outcomes=[
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="call-1",
                        tool_name="propose_ticket_update",
                        tool_arguments={"status": "triaged"},
                    )
                ],
                usage=_USAGE,
            ),
            AgentStep(final_answer="Status updated.", usage=_USAGE),
        ]
    )
    tools = FakeToolExecutor(
        tools=[_destructive_tool_spec()],
        results={
            "propose_ticket_update": ToolResult(content="status set to triaged", is_error=False)
        },
    )

    paused = agent_runner.run(report_id, llm, tools)
    assert paused.stop_reason is StopReason.AWAITING_APPROVAL

    resumed = agent_runner.resume(paused, approved=True, llm=llm, tools=tools)

    assert tools.calls == [("propose_ticket_update", {"status": "triaged"})]
    assert len(resumed.steps) == 1
    assert resumed.steps[0].tool_name == "propose_ticket_update"
    assert resumed.steps[0].rejected is False
    assert resumed.stop_reason is StopReason.COMPLETED
    assert resumed.answer == "Status updated."
    assert resumed.pending_approval is None


def test_decline_skips_the_pending_call_and_continues() -> None:
    report_id = uuid4()
    llm = FakeAgentLLM(
        outcomes=[
            AgentStep(
                tool_calls=[
                    ToolCallRequest(
                        call_id="call-1",
                        tool_name="propose_ticket_update",
                        tool_arguments={"status": "triaged"},
                    )
                ],
                usage=_USAGE,
            ),
            AgentStep(final_answer="Left as queued.", usage=_USAGE),
        ]
    )
    tools = FakeToolExecutor(
        tools=[_destructive_tool_spec()],
        results={
            "propose_ticket_update": ToolResult(content="should never run", is_error=False)
        },
    )

    paused = agent_runner.run(report_id, llm, tools)
    resumed = agent_runner.resume(paused, approved=False, llm=llm, tools=tools)

    assert tools.calls == []
    assert len(resumed.steps) == 1
    assert resumed.steps[0].tool_name == "propose_ticket_update"
    assert resumed.steps[0].rejected is True
    assert resumed.stop_reason is StopReason.COMPLETED
    assert resumed.answer == "Left as queued."


def test_resume_on_a_non_paused_run_raises() -> None:
    report_id = uuid4()
    llm = FakeAgentLLM(outcomes=[AgentStep(final_answer="Done.", usage=_USAGE)])
    tools = FakeToolExecutor(tools=[], results={})

    completed = agent_runner.run(report_id, llm, tools)
    assert completed.stop_reason is StopReason.COMPLETED

    try:
        agent_runner.resume(completed, approved=True, llm=llm, tools=tools)
    except ValueError:
        pass
    else:
        raise AssertionError("resume() on a non-paused run should raise ValueError")


def test_different_arguments_do_not_trip_loop_detection() -> None:
    report_id = uuid4()
    tool_spec = ToolSpec(
        name="search_incidents",
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )
    llm = FakeAgentLLM(
        outcomes=[
            _tool_call_step("a"),
            _tool_call_step("b"),
            AgentStep(final_answer="Different queries, no loop.", usage=_USAGE),
        ]
    )
    tools = FakeToolExecutor(
        tools=[tool_spec],
        results={"search_incidents": ToolResult(content="no match", is_error=False)},
    )

    state = agent_runner.run(report_id, llm, tools, max_steps=8)

    assert state.stop_reason is StopReason.COMPLETED
    assert state.answer == "Different queries, no loop."
    assert len(state.steps) == 2
