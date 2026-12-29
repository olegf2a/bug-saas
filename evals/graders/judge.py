"""Level 3 check: an independent LLM-judge pass against a case's own rubric.

Per `openspec/changes/evals-ci/design.md`'s Decision 10 ("Level 3 (judge) only runs
for cases that pass Levels 1-2 and declare a rubric") and
`openspec/changes/evals-ci/specs/eval-suite/spec.md`'s "An independent rubric
judgment is obtained only after a case already passes": the judge is consulted only
when a case has already cleared `code_based.py` (Level 1) and `domain.py` (Level 2),
and only when the case declares a rubric to judge against.

`evals/runner.py` (a later task) aggregates this alongside Level 1/2 results into an
`evals.schema.EvalResult`.
"""

from app.models.judge import JudgeVerdict
from app.ports import JudgePort
from evals.graders import CheckResult
from evals.schema import EvalExpectation


def maybe_judge(
    judge_port: JudgePort,
    expected: EvalExpectation,
    input_text: str,
    output_text: str,
    levels_1_and_2_passed: bool,
) -> CheckResult | None:
    """Consult `judge_port` against `expected.rubric`, or skip it entirely.

    Returns `None` -- no judgment attempted -- when `levels_1_and_2_passed` is
    `False` (a case that already failed deterministic/domain checks doesn't need a
    semantic opinion to be correctly marked failed) or when `expected.rubric` is
    `None`/empty (not every case declares a rubric; skipping is normal, not an
    error, so this is silent rather than logged as a failure).

    Otherwise calls `judge_port.judge()` and converts the resulting `JudgeVerdict`
    into a `CheckResult`: `passed` is `True` iff `verdict.verdict == "PASS"`, and
    `reason` always carries `verdict.reasoning` -- on a PASS as well as a FAIL --
    so a human reviewing `EvalResult.failure_reasons` later can see why the judge
    decided what it decided, unlike some Level 1/2 checks above that only populate
    `reason` on failure.
    """
    if not levels_1_and_2_passed or not expected.rubric:
        return None

    verdict: JudgeVerdict = judge_port.judge(
        rubric=expected.rubric,
        input_text=input_text,
        output_text=output_text,
        reference_facts=expected.reference_facts,
    )
    return CheckResult(passed=verdict.verdict == "PASS", reason=verdict.reasoning)
