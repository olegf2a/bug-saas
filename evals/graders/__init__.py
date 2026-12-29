"""Grading functions for the eval harness, split into three levels per
`openspec/changes/evals-ci/design.md`: `code_based.py` (Level 1, pure/deterministic
checks), `domain.py` (Level 2, domain-aware checks), and `judge.py` (Level 3, an
independent LLM-judge pass). `evals/runner.py` (a later task) aggregates all three
levels' results into an `evals.schema.EvalResult`.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CheckResult:
    """One grading check's outcome: whether it passed, and if not, a human-readable
    reason suitable for `EvalResult.failure_reasons`.
    """

    passed: bool
    reason: str = ""
