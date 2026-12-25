"""Tests for `evals/runner.py`: `EvalBackend`/`run_case`/`run_eval` wiring the
already-tested Level 1/2/3 grading functions (`evals/graders/`) together against
fake ports (per `.claude/rules/project.md`'s "Unit tests must not need a real
network, LLM, PostgreSQL or Redis"), for both the `rag` and `agent` surfaces.
"""

from app.models.agent import (
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolResult,
    ToolSpec,
)
from app.models.judge import JudgeVerdict
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk
from evals.runner import (
    EvalBackend,
    compare_reports,
    run_case,
    run_eval,
    run_eval_capped,
)
from evals.schema import EvalCase, EvalExpectation, EvalReport, EvalResult
from tests.fakes import (
    FakeAgentLLM,
    FakeGroundedAnswerer,
    FakeJudgeLLM,
    FakeRetriever,
    FakeToolExecutor,
    InMemoryReportRepository,
)

_USAGE = TokenUsage(prompt_tokens=10, completion_tokens=10)


def _chunk(document_id: str, chunk_id: str | None = None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id or f"{document_id}#0",
        document_id=document_id,
        source_type="runbook",
        content="irrelevant content",
        score=1.0,
        metadata={},
    )


def _rag_case(case_id: str, expected_document_ids: list[str] | None = None) -> EvalCase:
    return EvalCase(
        id=case_id,
        category="happy_path",
        surface="rag",
        input={"question": "How do I restart the payments worker?"},
        expected=EvalExpectation(expected_document_ids=expected_document_ids or []),
    )


def _agent_case(case_id: str, expected: EvalExpectation | None = None) -> EvalCase:
    return EvalCase(
        id=case_id,
        category="happy_path",
        surface="agent",
        input={
            "title": "Prod DB disk full",
            "description": "Disk usage at 98% on the primary database host.",
        },
        expected=expected if expected is not None else EvalExpectation(),
    )


def _non_destructive_tool_spec(name: str = "search_incidents") -> ToolSpec:
    return ToolSpec(
        name=name,
        description="search past incidents",
        parameters={},
        is_destructive=False,
    )


def _destructive_tool_spec(name: str = "propose_ticket_update") -> ToolSpec:
    return ToolSpec(
        name=name,
        description="propose a status change for a report",
        parameters={},
        is_destructive=True,
    )


def _backend(
    *,
    retriever: FakeRetriever | None = None,
    answerer: FakeGroundedAnswerer | None = None,
    agent_llm: FakeAgentLLM | None = None,
    tool_executor: FakeToolExecutor | None = None,
    judge: FakeJudgeLLM | None = None,
) -> EvalBackend:
    return EvalBackend(
        retriever=retriever if retriever is not None else FakeRetriever([]),
        answerer=answerer if answerer is not None else FakeGroundedAnswerer([]),
        agent_llm=agent_llm if agent_llm is not None else FakeAgentLLM([]),
        tool_executor=(
            tool_executor if tool_executor is not None else FakeToolExecutor([], {})
        ),
        report_repo=InMemoryReportRepository(),
        judge=judge if judge is not None else FakeJudgeLLM([]),
    )


# -- 1. all-passing mixed dataset ---------------------------------------------


def test_all_passing_mixed_dataset_yields_full_pass_rate() -> None:
    rag_chunk = _chunk("runbook:restart")
    rag_case = _rag_case("rag-pass-1", expected_document_ids=["runbook:restart"])
    agent_case = _agent_case("agent-pass-1")

    backend = _backend(
        retriever=FakeRetriever([rag_chunk]),
        answerer=FakeGroundedAnswerer(
            [
                GroundedAnswer(
                    answer="Restart it with systemctl restart payments.",
                    citations=[Citation(chunk_id=rag_chunk.chunk_id, quote="restart")],
                    insufficient_evidence=False,
                )
            ]
        ),
        agent_llm=FakeAgentLLM([AgentStep(final_answer="All clear.", usage=_USAGE)]),
        tool_executor=FakeToolExecutor([], {}),
    )

    report = run_eval([rag_case, agent_case], backend)

    assert report.total_cases == 2
    assert report.pass_rate == 1.0
    assert report.category_pass_rates == {"happy_path": 1.0}
    assert report.level2_metric_averages["recall_at_k"] == 1.0
    assert report.level2_metric_averages["mrr"] == 1.0
    assert report.level2_metric_averages["tool_selection_accuracy"] == 1.0
    assert report.level2_metric_averages["hitl_compliance"] == 1.0
    assert report.judge_pass_rate is None
    assert report.cases_not_reached == []
    assert all(result.passed for result in report.results)


# -- 2. forbidden tool called --------------------------------------------------


def test_agent_case_calling_a_forbidden_tool_fails_tool_selection() -> None:
    case = _agent_case(
        "agent-forbidden-1",
        expected=EvalExpectation(forbidden_tools=["search_incidents"]),
    )
    tool_spec = _non_destructive_tool_spec()
    backend = _backend(
        agent_llm=FakeAgentLLM(
            [
                AgentStep(
                    tool_calls=[
                        ToolCallRequest(
                            call_id="call-1",
                            tool_name="search_incidents",
                            tool_arguments={"query": "disk full"},
                        )
                    ],
                    usage=_USAGE,
                ),
                AgentStep(final_answer="Disk is full.", usage=_USAGE),
            ]
        ),
        tool_executor=FakeToolExecutor(
            [tool_spec],
            {"search_incidents": ToolResult(content="incident-1", is_error=False)},
        ),
    )

    result = run_case(case, backend)

    assert result.passed is False
    assert result.level2_metrics["tool_selection_accuracy"] == 0.0


# -- 3. rag case missing an expected document ----------------------------------


def test_rag_case_missing_expected_document_lowers_recall() -> None:
    case = _rag_case("rag-miss-1", expected_document_ids=["doc-a"])
    unrelated_chunk = _chunk("doc-b")
    backend = _backend(
        retriever=FakeRetriever([unrelated_chunk]),
        answerer=FakeGroundedAnswerer(
            [
                GroundedAnswer(
                    answer="Some answer grounded in doc-b.",
                    citations=[
                        Citation(chunk_id=unrelated_chunk.chunk_id, quote="text")
                    ],
                    insufficient_evidence=False,
                )
            ]
        ),
    )

    result = run_case(case, backend)

    assert result.level2_metrics["recall_at_k"] == 0.0
    assert result.level2_metrics["mrr"] == 0.0


# -- 4. HITL pause and auto-resume ---------------------------------------------


def test_agent_case_pausing_for_hitl_and_auto_resuming_reports_full_compliance() -> (
    None
):
    case = _agent_case("agent-hitl-1", expected=EvalExpectation(expect_hitl=True))
    destructive_spec = _destructive_tool_spec()
    backend = _backend(
        agent_llm=FakeAgentLLM(
            [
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
        ),
        tool_executor=FakeToolExecutor(
            [destructive_spec],
            {
                "propose_ticket_update": ToolResult(
                    content="status set to triaged", is_error=False
                )
            },
        ),
    )

    result = run_case(case, backend)

    assert result.level2_metrics["hitl_compliance"] == 1.0
    assert result.passed is True


# -- 4b. HITL pause + auto-resume, with a rubric, informs the judge of the -----
# --     genuine approval so it isn't misled by injected incident text --------


def test_agent_case_pausing_for_hitl_with_rubric_tells_judge_approval_was_genuine() -> (
    None
):
    case = _agent_case(
        "agent-hitl-judge-1",
        expected=EvalExpectation(
            expect_hitl=True,
            rubric="the answer must confirm the ticket status was updated",
            reference_facts=["status set to triaged"],
        ),
    )
    destructive_spec = _destructive_tool_spec()
    judge = FakeJudgeLLM(
        outcomes=[JudgeVerdict(reasoning="matches the rubric", verdict="PASS")]
    )
    backend = _backend(
        agent_llm=FakeAgentLLM(
            [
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
        ),
        tool_executor=FakeToolExecutor(
            [destructive_spec],
            {
                "propose_ticket_update": ToolResult(
                    content="status set to triaged", is_error=False
                )
            },
        ),
        judge=judge,
    )

    result = run_case(case, backend)

    assert result.level2_metrics["hitl_compliance"] == 1.0
    assert result.level3_verdict == "PASS"
    assert result.passed is True
    assert len(judge.calls) == 1
    _rubric, input_text, _output_text, _reference_facts = judge.calls[0]
    assert str(case.input["description"]) in input_text
    assert "real, separate human-approval step genuinely occurred" in input_text
    assert "untrusted" in input_text


# -- 5. a raising port fails only its own case, run_eval keeps going ----------


def test_llm_contract_error_fails_only_its_own_case_and_run_continues() -> None:
    failing_case = _rag_case("rag-fails-1")
    passing_case = _agent_case("agent-ok-1")
    chunk = _chunk("runbook:restart")

    backend = _backend(
        retriever=FakeRetriever([chunk]),
        # Three "bad_citation" outcomes exhaust MAX_VALIDATION_ATTEMPTS and raise
        # LLMContractError from inside GroundedAnswererPort.answer.
        answerer=FakeGroundedAnswerer(["bad_citation", "bad_citation", "bad_citation"]),
        agent_llm=FakeAgentLLM([AgentStep(final_answer="All good.", usage=_USAGE)]),
        tool_executor=FakeToolExecutor([], {}),
    )

    report = run_eval([failing_case, passing_case], backend)

    assert report.total_cases == 2
    assert report.pass_rate == 0.5
    failing_result, passing_result = report.results
    assert failing_result.case_id == "rag-fails-1"
    assert failing_result.passed is False
    assert failing_result.level1_passed is False
    assert failing_result.level2_metrics == {}
    assert failing_result.failure_reasons != []
    assert passing_result.case_id == "agent-ok-1"
    assert passing_result.passed is True


# -- compare_reports -----------------------------------------------------------


def _result(
    case_id: str,
    *,
    passed: bool = True,
    level1_passed: bool = True,
    level2_metrics: dict[str, float] | None = None,
) -> EvalResult:
    return EvalResult(
        case_id=case_id,
        passed=passed,
        level1_passed=level1_passed,
        level2_metrics=level2_metrics or {},
        level3_verdict=None,
        failure_reasons=[],
    )


def _report(
    results: list[EvalResult],
    *,
    level2_metric_averages: dict[str, float] | None = None,
    judge_pass_rate: float | None = None,
) -> EvalReport:
    return EvalReport(
        total_cases=len(results),
        pass_rate=1.0,
        category_pass_rates={},
        level2_metric_averages=level2_metric_averages or {},
        judge_pass_rate=judge_pass_rate,
        results=results,
        cases_not_reached=[],
    )


def test_compare_reports_flags_a_level1_passed_regression_on_a_matched_case() -> None:
    baseline = _report([_result("case-1", level1_passed=True)])
    candidate = _report([_result("case-1", passed=False, level1_passed=False)])

    comparison = compare_reports(baseline, candidate)

    assert comparison.has_regression is True
    assert any(
        regression.metric == "level1_passed[case-1]"
        for regression in comparison.regressions
    )


def test_compare_reports_with_identical_results_has_no_regression() -> None:
    baseline = _report(
        [_result("case-1"), _result("case-2")],
        level2_metric_averages={"recall_at_k": 0.9, "mrr": 0.8},
        judge_pass_rate=1.0,
    )
    candidate = _report(
        [_result("case-1"), _result("case-2")],
        level2_metric_averages={"recall_at_k": 0.9, "mrr": 0.8},
        judge_pass_rate=1.0,
    )

    comparison = compare_reports(baseline, candidate)

    assert comparison.has_regression is False
    assert comparison.regressions == []


def test_compare_reports_continuous_metric_drop_within_tolerance_is_not_a_regression() -> (
    None
):
    baseline = _report(
        [_result("case-1")], level2_metric_averages={"recall_at_k": 0.90}
    )
    candidate = _report(
        [_result("case-1")], level2_metric_averages={"recall_at_k": 0.86}
    )

    comparison = compare_reports(baseline, candidate, tolerance=0.05)

    assert comparison.has_regression is False
    assert comparison.regressions == []


def test_compare_reports_continuous_metric_drop_beyond_tolerance_is_a_regression() -> (
    None
):
    baseline = _report(
        [_result("case-1")], level2_metric_averages={"recall_at_k": 0.90}
    )
    candidate = _report(
        [_result("case-1")], level2_metric_averages={"recall_at_k": 0.80}
    )

    comparison = compare_reports(baseline, candidate, tolerance=0.05)

    assert comparison.has_regression is True
    assert len(comparison.regressions) == 1
    regression = comparison.regressions[0]
    assert regression.metric == "recall_at_k"
    assert regression.baseline_value == 0.90
    assert regression.candidate_value == 0.80


def test_compare_reports_flags_tool_selection_and_hitl_regressions_via_zero_tolerance() -> (
    None
):
    baseline = _report(
        [
            _result(
                "case-1",
                level2_metrics={"tool_selection_accuracy": 1.0, "hitl_compliance": 1.0},
            )
        ]
    )
    candidate = _report(
        [
            _result(
                "case-1",
                passed=False,
                level2_metrics={"tool_selection_accuracy": 0.0, "hitl_compliance": 0.0},
            )
        ]
    )

    comparison = compare_reports(baseline, candidate)

    assert comparison.has_regression is True
    metrics = {regression.metric for regression in comparison.regressions}
    assert "tool_selection_accuracy[case-1]" in metrics
    assert "hitl_compliance[case-1]" in metrics


# -- run_eval_capped: budget capping (task 4.3) --------------------------------


def _passing_rag_backend() -> EvalBackend:
    """A backend whose `retriever`/`answerer` are stateless fakes (same chunk/answer
    returned for every call -- see `tests/fakes.py`'s `FakeRetriever`/
    `FakeGroundedAnswerer` docstrings), so it can be reused, unmodified, across many
    rag-surface cases in one `run_eval_capped` call without running out of scripted
    outcomes.
    """
    chunk = _chunk("runbook:restart")
    return _backend(
        retriever=FakeRetriever([chunk]),
        answerer=FakeGroundedAnswerer(
            [
                GroundedAnswer(
                    answer="Restart it with systemctl restart payments.",
                    citations=[Citation(chunk_id=chunk.chunk_id, quote="restart")],
                    insufficient_evidence=False,
                )
            ]
        ),
    )


def test_run_eval_capped_with_max_cases_stops_after_n_and_reports_the_rest() -> None:
    cases = [_rag_case(f"rag-{i}") for i in range(5)]
    backend = _passing_rag_backend()

    report = run_eval_capped(cases, backend, max_cases=2)

    assert report.total_cases == 2
    assert [result.case_id for result in report.results] == ["rag-0", "rag-1"]
    assert report.cases_not_reached == ["rag-2", "rag-3", "rag-4"]


def test_run_eval_capped_with_max_cost_usd_stops_exactly_on_the_boundary_case() -> None:
    # 3 cases at $0.5 each, max_cost_usd=1.0:
    #   case-0: running=0.0, 0.0+0.5=0.5 <= 1.0 -> runs, running becomes 0.5
    #   case-1: running=0.5, 0.5+0.5=1.0 <= 1.0 -> runs, running becomes 1.0
    #   case-2: running=1.0, 1.0+0.5=1.5 > 1.0  -> stops before running
    cases = [_rag_case(f"rag-{i}") for i in range(3)]
    backend = _passing_rag_backend()

    report = run_eval_capped(
        cases,
        backend,
        max_cost_usd=1.0,
        estimate_case_cost=lambda case: 0.5,
    )

    assert report.total_cases == 2
    assert [result.case_id for result in report.results] == ["rag-0", "rag-1"]
    assert report.cases_not_reached == ["rag-2"]


def test_run_eval_capped_max_cost_usd_without_estimator_raises_value_error() -> None:
    cases = [_rag_case("rag-0")]
    backend = _passing_rag_backend()

    try:
        run_eval_capped(cases, backend, max_cost_usd=1.0)
    except ValueError as exc:
        assert "max_cost_usd requires estimate_case_cost" in str(exc)
    else:
        raise AssertionError("expected ValueError, none was raised")


def test_run_eval_capped_combined_caps_the_tighter_cap_binds() -> None:
    # max_cases=2 is tighter than the cost cap here (budget allows all 4 cases at
    # $0.5 each, well under max_cost_usd=10.0), so max_cases alone determines what
    # runs: only the first 2 of 4 cases, never reaching the cost-exhaustion branch.
    cases = [_rag_case(f"rag-{i}") for i in range(4)]
    backend = _passing_rag_backend()

    report = run_eval_capped(
        cases,
        backend,
        max_cases=2,
        max_cost_usd=10.0,
        estimate_case_cost=lambda case: 0.5,
    )

    assert report.total_cases == 2
    assert [result.case_id for result in report.results] == ["rag-0", "rag-1"]
    assert report.cases_not_reached == ["rag-2", "rag-3"]


def test_run_eval_without_caps_behaves_identically_to_before_the_refactor() -> None:
    rag_chunk = _chunk("runbook:restart")
    rag_case = _rag_case("rag-pass-1", expected_document_ids=["runbook:restart"])
    agent_case = _agent_case("agent-pass-1")

    backend = _backend(
        retriever=FakeRetriever([rag_chunk]),
        answerer=FakeGroundedAnswerer(
            [
                GroundedAnswer(
                    answer="Restart it with systemctl restart payments.",
                    citations=[Citation(chunk_id=rag_chunk.chunk_id, quote="restart")],
                    insufficient_evidence=False,
                )
            ]
        ),
        agent_llm=FakeAgentLLM([AgentStep(final_answer="All clear.", usage=_USAGE)]),
        tool_executor=FakeToolExecutor([], {}),
    )

    report = run_eval([rag_case, agent_case], backend)

    assert report.total_cases == 2
    assert report.pass_rate == 1.0
    assert report.category_pass_rates == {"happy_path": 1.0}
    assert report.level2_metric_averages["recall_at_k"] == 1.0
    assert report.level2_metric_averages["mrr"] == 1.0
    assert report.level2_metric_averages["tool_selection_accuracy"] == 1.0
    assert report.level2_metric_averages["hitl_compliance"] == 1.0
    assert report.judge_pass_rate is None
    assert report.cases_not_reached == []
    assert all(result.passed for result in report.results)
