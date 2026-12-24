"""Idempotent helper that seeds a real fixture report for an agent-surface `EvalCase`.

Per `openspec/changes/evals-ci/design.md`'s Decision 9 ("Agent-surface live cases seed
their own fixture report via `evals/seed.py`"): before the live runner invokes the
agent-triage flow against a case, this builds the case's `input` dict into a
`BugReportCreate` and stores it through the real `ReportRepository.add`, always as
`source=Source.EVAL` with a deterministic `external_id=f"eval-{case.id}"`. Those two
fields are hardcoded here, never taken from `case.input`, so every rerun of the same
case is idempotent (reuses `ReportRepository.add`'s existing `(source, external_id)`
contract) and every eval-seeded report stays identifiable as such.

Composition-root-script convention, the same as `scripts/index_knowledge.py` (design.md
Decision 1): free to import ports/models directly, not bound by `app.services`'s
ports-only import contract, since nothing in `src/app/` imports this module.
"""

from datetime import UTC, datetime

from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source
from app.ports import ReportRepository
from evals.schema import EvalCase


def seed_agent_case_report(case: EvalCase, repo: ReportRepository) -> BugReportRead:
    """Seed (or return the already-seeded) fixture report for one agent-surface `EvalCase`.

    Builds a `BugReportCreate` from `case.input` (`{"title": str, "description": str,
    ...}` per `EvalCase.input`'s docstring). `source` and `external_id` are always forced
    to `Source.EVAL` and `f"eval-{case.id}"` regardless of what `case.input` contains --
    per design.md Decision 9 these two are not reader-overridable, since they are what
    makes the seeded report idempotent and identifiable. `kind` defaults to `Kind.BUG`
    when `case.input` does not supply one (the agent-triage surface has no other natural
    default); `occurred_at` defaults to now when absent. Both fall back only when missing,
    and are otherwise taken as given and left to `BugReportCreate`'s own validation --
    along with any other field `case.input` supplies (e.g. `severity`, `stack_trace`).

    A repeat call with the same `case.id` returns the already-stored report unchanged (no
    duplicate row), per `ReportRepository.add`'s `(source, external_id)` idempotency
    contract. Only a newly created report is committed, mirroring
    `services/ingest.py`'s commit-on-create pattern. Raises `StorageUnavailable` if the
    store fails, the same as `ReportRepository.add`/`commit`.

    Raises `ValueError` if `case.surface` is not `"agent"` -- this helper only makes sense
    for the agent-triage surface; a `rag` case has no bug report to seed (mirrors
    `services/agent_runner.py`'s `resume()` guard-clause convention for caller misuse).
    """
    if case.surface != "agent":
        raise ValueError(
            "seed_agent_case_report requires an agent-surface EvalCase, got "
            f"case.id={case.id!r} surface={case.surface!r}"
        )

    fields: dict[str, object] = dict(case.input)
    fields.setdefault("kind", Kind.BUG.value)
    fields.setdefault("occurred_at", datetime.now(UTC))
    fields["source"] = Source.EVAL.value
    fields["external_id"] = f"eval-{case.id}"

    report = BugReportCreate.model_validate(fields)
    stored, created = repo.add(report)
    if created:
        repo.commit()
    return stored
