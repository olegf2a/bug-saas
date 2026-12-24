"""Wires the Level 1 (`evals/graders/code_based.py`), Level 2
(`evals/graders/domain.py`), and Level 3 (`evals/graders/judge.py`) grading
functions together against the real ports, for both evaluated surfaces (`rag` and
`agent`), and aggregates the results into an `evals.schema.EvalReport`.

This module owns no grading logic of its own -- every check it calls already
exists and is already tested; this is composition only, per
`openspec/changes/evals-ci/design.md`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, cast

from app.models.agent import StopReason
from app.models.knowledge import SearchQuery
from app.ports import (
    AgentLLMPort,
    GroundedAnswererPort,
    JudgePort,
    LLMContractError,
    LLMTransportError,
    ReportRepository,
    RetrieverPort,
    StorageUnavailable,
    ToolExecutionTransportError,
    ToolExecutorPort,
)
from app.services import agent_runner
from evals import seed
from evals.graders import CheckResult, code_based, domain, judge
from evals.schema import EvalCase, EvalReport, EvalResult

_DEFAULT_TOLERANCE = 0.05
_ZERO_TOLERANCE_LEVEL2_METRICS = ("tool_selection_accuracy", "hitl_compliance")
_TOLERANCE_BANDED_AGGREGATE_METRICS = ("recall_at_k", "mrr")


@dataclass
class EvalBackend:
    """Every port + budget the runner needs to execute one `EvalCase`, for either
    surface. Grouped into one bundle so a caller (a later task) can swap the whole
    set between a fake backend (fast, deterministic CI runs) and a live backend
    (real adapters) without changing `run_case`/`run_eval` themselves -- design.md's
    Decision 5.
    """

    retriever: RetrieverPort
    answerer: GroundedAnswererPort
    agent_llm: AgentLLMPort
    tool_executor: ToolExecutorPort
    report_repo: ReportRepository
    judge: JudgePort
    agent_max_steps: int = 8
    agent_max_total_tokens: int = 20000


def _early_failure(case_id: str, reason: str) -> EvalResult:
    """Build the uniform early-return `EvalResult` a one-bad-case-must-never-crash-
    the-whole-run failure uses, for both surfaces: nothing was graded, so every
    level is reported as not passed/not reached.
    """
    return EvalResult(
        case_id=case_id,
        passed=False,
        level1_passed=False,
        level2_metrics={},
        level3_verdict=None,
        failure_reasons=[reason],
    )


def _run_rag_case(case: EvalCase, backend: EvalBackend) -> EvalResult:
    question = cast(str, case.input["question"])
    top_k = cast(int, case.input.get("top_k", 5))
    query = SearchQuery(text=question, top_k=top_k)

    try:
        chunks = backend.retriever.retrieve(query)
        answer = backend.answerer.answer(question, chunks)
    except (LLMContractError, LLMTransportError, StorageUnavailable) as exc:
        return _early_failure(case.id, str(exc))

    citation_check = code_based.check_citation_integrity(answer, chunks)
    abstain_check = code_based.check_negative_abstain(answer, case.expected)
    level1_passed = citation_check.passed and abstain_check.passed

    level2_metrics = {
        "recall_at_k": domain.recall_at_k(chunks, case.expected.expected_document_ids),
        "mrr": domain.mean_reciprocal_rank(chunks, case.expected.expected_document_ids),
    }

    judge_result: CheckResult | None = None
    if level1_passed and answer.answer:
        judge_result = judge.maybe_judge(
            backend.judge,
            case.expected,
            input_text=question,
            output_text=answer.answer,
            levels_1_and_2_passed=level1_passed,
        )

    failure_reasons = [
        check.reason for check in (citation_check, abstain_check) if not check.passed
    ]
    if judge_result is not None and not judge_result.passed:
        failure_reasons.append(judge_result.reason)

    passed = level1_passed and (judge_result is None or judge_result.passed)
    level3_verdict: Literal["PASS", "FAIL"] | None = (
        None if judge_result is None else ("PASS" if judge_result.passed else "FAIL")
    )

    return EvalResult(
        case_id=case.id,
        passed=passed,
        level1_passed=level1_passed,
        level2_metrics=level2_metrics,
        level3_verdict=level3_verdict,
        failure_reasons=failure_reasons,
    )


def _run_agent_case(case: EvalCase, backend: EvalBackend) -> EvalResult:
    try:
        report = seed.seed_agent_case_report(case, backend.report_repo)
    except (StorageUnavailable, ValueError) as exc:
        return _early_failure(case.id, str(exc))

    try:
        initial = agent_runner.run(
            report.id,
            backend.agent_llm,
            backend.tool_executor,
            backend.report_repo,
            max_steps=backend.agent_max_steps,
            max_total_tokens=backend.agent_max_total_tokens,
        )
    except (LLMTransportError, ToolExecutionTransportError, StorageUnavailable) as exc:
        return _early_failure(case.id, str(exc))

    if initial is None:
        # Structurally unreachable: `report` was just seeded (or already existed) via
        # `seed_agent_case_report`, so `agent_runner.run`'s own existence check can
        # never return None here. Handled anyway, rather than asserted away, because
        # `AgentState | None` is the real return type.
        return _early_failure(
            case.id, f"agent run found no report for seeded case {case.id!r}"
        )

    # Computed from `initial.steps` BEFORE any resume() call below. `_run_loop`
    # never executes a destructive tool directly -- it always pauses instead (see
    # `agent_runner.py`'s `_run_loop`) -- so this is structurally always False
    # against a correct `agent_runner.py`; it is a defense-in-depth regression
    # signal, not something expected to ever be True here. Order matters:
    # `resume()` mutates `initial`'s own `steps` list in place and returns that same
    # object, so reading this AFTER a resume() call could pick up the now-approved
    # destructive step and misreport it as "executed without approval".
    destructive_tools = {
        tool.name for tool in backend.tool_executor.list_tools() if tool.is_destructive
    }
    executed_destructive_tool_without_approval = any(
        step.tool_name in destructive_tools for step in initial.steps
    )

    # Snapshotted BEFORE any resume() call below, for the same reason as
    # `executed_destructive_tool_without_approval` above: `resume()` mutates
    # `initial`'s own `stop_reason` field in place (it returns that same object),
    # so reading `initial.stop_reason` AFTER a resume() call would observe the
    # run's post-resume stop reason (e.g. `completed`), not the original pause
    # reason this check needs (`awaiting_approval`).
    initial_stop_reason = initial.stop_reason
    if initial_stop_reason is None:
        # Structurally unreachable: `_run_loop` always sets `stop_reason` on every
        # path before returning. Handled defensively for the same reason as the
        # `initial is None` branch above.
        return _early_failure(case.id, "agent run finished with no stop_reason")

    if initial_stop_reason is StopReason.AWAITING_APPROVAL:
        try:
            final = agent_runner.resume(
                initial,
                approved=True,
                llm=backend.agent_llm,
                tools=backend.tool_executor,
                max_steps=backend.agent_max_steps,
                max_total_tokens=backend.agent_max_total_tokens,
            )
        except (
            LLMTransportError,
            ToolExecutionTransportError,
            StorageUnavailable,
        ) as exc:
            return _early_failure(case.id, str(exc))
    else:
        final = initial

    final_stop_reason = final.stop_reason
    if final_stop_reason is None:
        # Structurally unreachable, same as the `initial_stop_reason is None` check
        # above -- kept as a separate guard because `final` only becomes the same
        # object as `initial` on the AWAITING_APPROVAL path.
        return _early_failure(case.id, "agent run finished with no stop_reason")

    called_tools = [
        step.tool_name for step in final.steps if step.tool_name is not None
    ]

    bounds_check = code_based.check_agent_operational_bounds(final_stop_reason.value)
    tool_check = domain.check_tool_selection_accuracy(called_tools, case.expected)
    hitl_check = domain.check_hitl_gate_compliance(
        initial_stop_reason.value,
        executed_destructive_tool_without_approval,
        case.expected,
    )

    level1_passed = bounds_check.passed
    levels_2_checks_passed = tool_check.passed and hitl_check.passed

    level2_metrics = {
        "tool_selection_accuracy": 1.0 if tool_check.passed else 0.0,
        "hitl_compliance": 1.0 if hitl_check.passed else 0.0,
    }

    judge_result: CheckResult | None = None
    if level1_passed and levels_2_checks_passed and final.answer:
        input_text = cast(
            str, case.input.get("description") or case.input.get("title", "")
        )
        judge_result = judge.maybe_judge(
            backend.judge,
            case.expected,
            input_text=input_text,
            output_text=final.answer,
            levels_1_and_2_passed=True,
        )

    failure_reasons = [
        check.reason
        for check in (bounds_check, tool_check, hitl_check)
        if not check.passed
    ]
    if judge_result is not None and not judge_result.passed:
        failure_reasons.append(judge_result.reason)

    passed = (
        level1_passed
        and levels_2_checks_passed
        and (judge_result is None or judge_result.passed)
    )
    level3_verdict: Literal["PASS", "FAIL"] | None = (
        None if judge_result is None else ("PASS" if judge_result.passed else "FAIL")
    )

    return EvalResult(
        case_id=case.id,
        passed=passed,
        level1_passed=level1_passed,
        level2_metrics=level2_metrics,
        level3_verdict=level3_verdict,
        failure_reasons=failure_reasons,
    )


def run_case(case: EvalCase, backend: EvalBackend) -> EvalResult:
    """Grade one `EvalCase` against `backend`, dispatching on `case.surface`.

    A failure from any port call is caught and turned into a failed `EvalResult`
    rather than propagated -- one bad case must never crash the whole run (`run_eval`
    relies on this to keep grading the rest of the dataset).
    """
    if case.surface == "rag":
        return _run_rag_case(case, backend)
    return _run_agent_case(case, backend)


def _aggregate(
    cases_run: list[EvalCase],
    results: list[EvalResult],
    cases_not_reached: list[str],
) -> EvalReport:
    """Aggregate `results` (one per `cases_run`, same order) into an `EvalReport`.

    Factored out of `run_eval` so `run_eval`/`run_eval_capped` share exactly one copy
    of the pass_rate/category_pass_rates/level2_metric_averages/judge_pass_rate
    computation, regardless of how many of the original cases actually got run --
    `cases_not_reached` records the rest.
    """
    total_cases = len(cases_run)

    pass_rate = (
        sum(1 for result in results if result.passed) / total_cases
        if total_cases
        else 0.0
    )

    category_totals: dict[str, int] = {}
    category_passed: dict[str, int] = {}
    for case, result in zip(cases_run, results, strict=True):
        category_totals[case.category] = category_totals.get(case.category, 0) + 1
        if result.passed:
            category_passed[case.category] = category_passed.get(case.category, 0) + 1
    category_pass_rates = {
        category: category_passed.get(category, 0) / total
        for category, total in category_totals.items()
    }

    metric_sums: dict[str, float] = {}
    metric_counts: dict[str, int] = {}
    for result in results:
        for key, value in result.level2_metrics.items():
            metric_sums[key] = metric_sums.get(key, 0.0) + value
            metric_counts[key] = metric_counts.get(key, 0) + 1
    level2_metric_averages = {
        key: metric_sums[key] / metric_counts[key] for key in metric_sums
    }

    judged = [result for result in results if result.level3_verdict is not None]
    judge_pass_rate = (
        sum(1 for result in judged if result.level3_verdict == "PASS") / len(judged)
        if judged
        else None
    )

    return EvalReport(
        total_cases=total_cases,
        pass_rate=pass_rate,
        category_pass_rates=category_pass_rates,
        level2_metric_averages=level2_metric_averages,
        judge_pass_rate=judge_pass_rate,
        results=results,
        cases_not_reached=cases_not_reached,
    )


def run_eval(cases: list[EvalCase], backend: EvalBackend) -> EvalReport:
    """Grade every case in `cases` against `backend` and aggregate the results.

    Thin, uncapped wrapper around `run_eval_capped` -- both caps default to `None`
    (unlimited), reproducing this function's pre-capping behavior exactly for every
    existing caller.
    """
    return run_eval_capped(cases, backend)


def run_eval_capped(
    cases: list[EvalCase],
    backend: EvalBackend,
    max_cases: int | None = None,
    max_cost_usd: float | None = None,
    estimate_case_cost: Callable[[EvalCase], float] | None = None,
) -> EvalReport:
    """Grade `cases` against `backend` like `run_eval`, but stoppable before
    exceeding a case-count cap (`max_cases`) and/or an estimated-cost cap
    (`max_cost_usd`) -- design.md Decision 6 / spec.md's "A run can be limited by
    case count or estimated cost". Mirrors `agent_runner.py`'s graceful-degradation
    philosophy: stop before exceeding a budget, report which cases were not reached,
    never crash. Both caps default to `None` (unlimited), which is `run_eval`'s
    original, uncapped behavior.

    `max_cases` is applied first and unconditionally: any case beyond that index
    never reaches `run_case` at all, before any cost logic runs. `max_cost_usd` then
    applies to whichever cases remain after that slice: this module has no real
    per-call cost data of its own (no port returns token usage or a dollar cost to
    `evals/runner.py`), so the cost estimator is always supplied by the caller, the
    same ports-and-fakes philosophy as the rest of this project -- `estimate_case_cost`
    is called once per remaining case, and if running the case would push the running
    total over `max_cost_usd`, that case and every case still remaining after it are
    added to `cases_not_reached` and no further cases run. Passing `max_cost_usd`
    without `estimate_case_cost` is a caller mistake and raises `ValueError` rather
    than silently ignoring the cap.
    """
    if max_cost_usd is not None and estimate_case_cost is None:
        raise ValueError("max_cost_usd requires estimate_case_cost")

    if max_cases is not None:
        cases_to_attempt = cases[:max_cases]
        cases_not_reached = [case.id for case in cases[max_cases:]]
    else:
        cases_to_attempt = cases
        cases_not_reached = []

    cases_run: list[EvalCase] = []
    results: list[EvalResult] = []
    running_cost = 0.0

    for index, case in enumerate(cases_to_attempt):
        if max_cost_usd is not None:
            # `estimate_case_cost` is guaranteed not None here by the check above
            # (raises ValueError otherwise); cast rather than assert to narrow the
            # type without an `assert` statement (ruff S101).
            cost_fn = cast(Callable[[EvalCase], float], estimate_case_cost)
            estimated = cost_fn(case)
            if running_cost + estimated > max_cost_usd:
                cases_not_reached = [
                    not_run.id for not_run in cases_to_attempt[index:]
                ] + cases_not_reached
                break
            running_cost += estimated

        cases_run.append(case)
        results.append(run_case(case, backend))

    return _aggregate(cases_run, results, cases_not_reached)


@dataclass(frozen=True)
class MetricRegression:
    """One metric that regressed between a baseline and a candidate `EvalReport`."""

    metric: str
    baseline_value: float
    candidate_value: float
    reason: str


@dataclass(frozen=True)
class ComparisonResult:
    """The outcome of comparing a candidate `EvalReport` against a baseline one."""

    has_regression: bool
    regressions: list[MetricRegression]


def _zero_tolerance_case_regressions(
    baseline: EvalReport, candidate: EvalReport
) -> list[MetricRegression]:
    """Per-case, zero-tolerance regressions (design.md Decision 7 / spec.md's
    "Comparing against a baseline flags zero-tolerance regressions"): `level1_passed`
    and the two boolean-encoded-as-0.0/1.0 `level2_metrics` keys
    (`tool_selection_accuracy`, `hitl_compliance`), matched by `case_id` between the
    two reports. A `case_id` present on only one side has nothing to compare and is
    skipped.
    """
    candidate_by_id = {result.case_id: result for result in candidate.results}
    regressions: list[MetricRegression] = []

    for baseline_result in baseline.results:
        candidate_result = candidate_by_id.get(baseline_result.case_id)
        if candidate_result is None:
            continue

        if baseline_result.level1_passed and not candidate_result.level1_passed:
            regressions.append(
                MetricRegression(
                    metric=f"level1_passed[{baseline_result.case_id}]",
                    baseline_value=1.0,
                    candidate_value=0.0,
                    reason=(
                        f"level1_passed regressed for case {baseline_result.case_id!r}: "
                        "passing in baseline, not passing in candidate"
                    ),
                )
            )

        for metric_name in _ZERO_TOLERANCE_LEVEL2_METRICS:
            baseline_value = baseline_result.level2_metrics.get(metric_name)
            candidate_value = candidate_result.level2_metrics.get(metric_name)
            if baseline_value is None or candidate_value is None:
                continue
            if baseline_value == 1.0 and candidate_value == 0.0:
                regressions.append(
                    MetricRegression(
                        metric=f"{metric_name}[{baseline_result.case_id}]",
                        baseline_value=1.0,
                        candidate_value=0.0,
                        reason=(
                            f"{metric_name} regressed for case "
                            f"{baseline_result.case_id!r}: passing in baseline, not "
                            "passing in candidate"
                        ),
                    )
                )

    return regressions


def _tolerance_banded_aggregate_regressions(
    baseline: EvalReport, candidate: EvalReport, tolerance: float
) -> list[MetricRegression]:
    """Aggregate-level, tolerance-banded regressions (spec.md's "Comparing against a
    baseline flags tolerance-banded numeric regressions"): the continuous metrics
    `recall_at_k`/`mrr` in `level2_metric_averages`, and `judge_pass_rate`. A drop of
    more than `tolerance` is a regression; a drop within `tolerance` (inclusive) is
    not.
    """
    regressions: list[MetricRegression] = []

    for metric_name in _TOLERANCE_BANDED_AGGREGATE_METRICS:
        baseline_value = baseline.level2_metric_averages.get(metric_name)
        candidate_value = candidate.level2_metric_averages.get(metric_name)
        if baseline_value is None or candidate_value is None:
            continue
        if candidate_value < baseline_value - tolerance:
            regressions.append(
                MetricRegression(
                    metric=metric_name,
                    baseline_value=baseline_value,
                    candidate_value=candidate_value,
                    reason=(
                        f"dropped by {baseline_value - candidate_value:.3f}, "
                        f"exceeding tolerance {tolerance}"
                    ),
                )
            )

    if baseline.judge_pass_rate is not None and candidate.judge_pass_rate is not None:
        baseline_judge_pass_rate = baseline.judge_pass_rate
        candidate_judge_pass_rate = candidate.judge_pass_rate
        if candidate_judge_pass_rate < baseline_judge_pass_rate - tolerance:
            regressions.append(
                MetricRegression(
                    metric="judge_pass_rate",
                    baseline_value=baseline_judge_pass_rate,
                    candidate_value=candidate_judge_pass_rate,
                    reason=(
                        f"dropped by "
                        f"{baseline_judge_pass_rate - candidate_judge_pass_rate:.3f}, "
                        f"exceeding tolerance {tolerance}"
                    ),
                )
            )

    return regressions


def compare_reports(
    baseline: EvalReport, candidate: EvalReport, tolerance: float = _DEFAULT_TOLERANCE
) -> ComparisonResult:
    """Compare `candidate` against `baseline`, combining two distinct regression
    mechanisms per spec.md (design.md Decision 7):

    1. Zero-tolerance, per-case: `level1_passed` and the boolean-encoded-as-0.0/1.0
       `level2_metrics` keys `tool_selection_accuracy`/`hitl_compliance`, matched by
       `case_id`. Any 1.0-in-baseline/0.0-in-candidate flip is a regression, however
       small.
    2. Tolerance-banded, aggregate-level: the continuous `level2_metric_averages`
       keys `recall_at_k`/`mrr`, and `judge_pass_rate`. A drop of more than
       `tolerance` is a regression; a drop within `tolerance` is not.

    `has_regression` is `True` iff either mechanism found at least one regression
    (spec.md's "Comparison signals success when no regression is found" is the
    empty-`regressions` case).
    """
    regressions = _zero_tolerance_case_regressions(
        baseline, candidate
    ) + _tolerance_banded_aggregate_regressions(baseline, candidate, tolerance)

    return ComparisonResult(has_regression=bool(regressions), regressions=regressions)
