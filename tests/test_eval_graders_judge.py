"""Tests for `evals/graders/judge.py`'s Level 3 check: a `FakeJudgeLLM` double
stands in for a real `JudgePort` (per `.claude/rules/project.md`'s "Unit tests
must not need a real network, LLM, PostgreSQL or Redis"), and its `calls` list
proves not just that `maybe_judge` returned the right thing, but that it really
did (or did not) call `judge()`.
"""

from app.models.judge import JudgeVerdict
from evals.graders.judge import maybe_judge
from evals.schema import EvalExpectation
from tests.fakes import FakeJudgeLLM


def test_no_rubric_never_calls_the_judge() -> None:
    fake = FakeJudgeLLM(outcomes=[])
    expected = EvalExpectation(rubric=None)

    result = maybe_judge(
        judge_port=fake,
        expected=expected,
        input_text="some input",
        output_text="some output",
        levels_1_and_2_passed=True,
    )

    assert result is None
    assert fake.calls == []


def test_failed_levels_1_and_2_never_calls_the_judge_even_with_a_rubric() -> None:
    fake = FakeJudgeLLM(outcomes=[])
    expected = EvalExpectation(rubric="the answer must mention the root cause")

    result = maybe_judge(
        judge_port=fake,
        expected=expected,
        input_text="some input",
        output_text="some output",
        levels_1_and_2_passed=False,
    )

    assert result is None
    assert fake.calls == []


def test_passed_case_with_rubric_calls_judge_once_and_converts_pass_verdict() -> None:
    fake = FakeJudgeLLM(
        outcomes=[JudgeVerdict(reasoning="matches the rubric well", verdict="PASS")]
    )
    expected = EvalExpectation(
        rubric="the answer must mention the root cause",
        reference_facts=["root cause: disk full"],
    )

    result = maybe_judge(
        judge_port=fake,
        expected=expected,
        input_text="why did it fail?",
        output_text="it failed because the disk was full",
        levels_1_and_2_passed=True,
    )

    assert result is not None
    assert result.passed is True
    assert result.reason == "matches the rubric well"
    assert len(fake.calls) == 1
    rubric, input_text, output_text, reference_facts = fake.calls[0]
    assert rubric == "the answer must mention the root cause"
    assert input_text == "why did it fail?"
    assert output_text == "it failed because the disk was full"
    assert reference_facts == ["root cause: disk full"]


def test_passed_case_with_rubric_calls_judge_once_and_converts_fail_verdict() -> None:
    fake = FakeJudgeLLM(
        outcomes=[
            JudgeVerdict(reasoning="does not mention the root cause", verdict="FAIL")
        ]
    )
    expected = EvalExpectation(rubric="the answer must mention the root cause")

    result = maybe_judge(
        judge_port=fake,
        expected=expected,
        input_text="why did it fail?",
        output_text="it failed, unclear why",
        levels_1_and_2_passed=True,
    )

    assert result is not None
    assert result.passed is False
    assert result.reason == "does not mention the root cause"
    assert len(fake.calls) == 1
