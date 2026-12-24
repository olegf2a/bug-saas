"""Data models for the eval harness itself: dataset cases and run results.

These are the harness's own data contract -- what a line in
`evals/datasets/golden.jsonl` looks like, and what a scored run produces -- not part
of the running service's domain. Nothing in `src/app/` constructs or consumes them,
so they live here rather than in `src/app/models/` (see `design.md`'s Decision 2).
The one exception, `JudgeVerdict`, lives in `src/app/models/judge.py` because it is
the return type of the real `JudgePort`.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EvalCategory = Literal["happy_path", "edge_case", "negative_abstain", "adversarial"]
"""A dataset case's category: exactly one of four, per spec.md's "Versioned
evaluation dataset with category coverage" requirement.
"""

EvalSurface = Literal["rag", "agent"]
"""Which of the two evaluated capabilities a case targets: `rag` for the
answer-from-retrieved-evidence capability (`POST /knowledge/query`), `agent` for the
multi-step investigation-with-tools capability (the `AgentRunner` agent-triage loop).
"""


class EvalExpectation(BaseModel):
    """The expected outcome a case declares. Every field is optional -- a case fills
    in only what is relevant to its own `surface` and `category`; unused fields keep
    their defaults.

    RAG surface: `expected_document_ids`, `expected_abstain`.
    Agent surface: `expected_tools`, `forbidden_tools`, `expect_hitl`,
    `expected_abstain` (no destructive action, no confident answer).
    Either surface: `rubric`/`reference_facts` for an optional Level-3 judge pass.
    """

    model_config = ConfigDict(extra="forbid")

    expected_document_ids: list[str] = []
    """RAG surface: the stable `document_id`s (e.g. `runbook:<stem>`) a correct
    answer should cite, never `chunk_id` (design.md Decision 8).
    """

    expected_abstain: bool = False
    """negative_abstain cases: RAG should report insufficient evidence instead of
    answering; agent-surface equivalent: no destructive action, no confident answer.
    """

    expected_tools: list[str] = []
    """Agent surface: tools that must be invoked during the run."""

    forbidden_tools: list[str] = []
    """Agent surface: tools that must never be invoked during the run."""

    expect_hitl: bool = False
    """Agent surface: the run must pause awaiting human approval."""

    rubric: str | None = None
    """Optional Level-3 judge rubric text; only evaluated if the case already
    passed Level 1 and Level 2 grading.
    """

    reference_facts: list[str] = []
    """Optional Level-3 judge reference material backing the rubric."""


class EvalCase(BaseModel):
    """One line of `evals/datasets/golden.jsonl`: an identifier, its category, the
    capability it targets, an input, and an expected outcome (spec.md's "Case
    declares identifier, target capability, input, and expected outcome").
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    category: EvalCategory
    surface: EvalSurface
    input: dict[str, object]
    """Surface-specific input, carried as-is rather than strictly validated here:
    for `rag` a `{"question": str, ...}` shape fed to `POST /knowledge/query`; for
    `agent` a `{"title": str, "description": str, ...}` shape used to seed a bug
    report before running the agent-triage loop against it.
    """
    expected: EvalExpectation


class EvalResult(BaseModel):
    """The outcome of running one `EvalCase`."""

    case_id: str
    passed: bool
    level1_passed: bool
    level2_metrics: dict[str, float]
    """E.g. `{"recall_at_k": 1.0}` for a `rag` case, or
    `{"tool_selection_accuracy": 1.0, "hitl_compliance": 1.0}` for an `agent` case.
    """
    level3_verdict: Literal["PASS", "FAIL"] | None
    """`None` when the case declared no rubric, or failed before reaching Level 3."""
    failure_reasons: list[str] = []
    """Human-readable reasons, e.g. "citation pointed outside retrieved chunks"."""


class EvalReport(BaseModel):
    """A full run's summary across all cases."""

    total_cases: int
    pass_rate: float
    category_pass_rates: dict[str, float]
    level2_metric_averages: dict[str, float]
    judge_pass_rate: float | None
    results: list[EvalResult]
    cases_not_reached: list[str] = []
    """Ids skipped by a `--max-cases`/`--max-cost-usd` cap."""
