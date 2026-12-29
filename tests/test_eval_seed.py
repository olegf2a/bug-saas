import pytest

from app.models.bug_report import Kind, Source
from evals.schema import EvalCase, EvalExpectation
from evals.seed import seed_agent_case_report
from tests.fakes import InMemoryReportRepository


def _agent_case(case_id: str = "agent-001") -> EvalCase:
    return EvalCase(
        id=case_id,
        category="happy_path",
        surface="agent",
        input={
            "title": "Prod DB disk full",
            "description": "Disk usage at 98% on the primary database host.",
        },
        expected=EvalExpectation(),
    )


def _rag_case(case_id: str = "rag-001") -> EvalCase:
    return EvalCase(
        id=case_id,
        category="happy_path",
        surface="rag",
        input={"question": "How do I restart the payments worker?"},
        expected=EvalExpectation(),
    )


def test_seeds_report_with_case_input_fields_forced_source_and_external_id() -> None:
    repo = InMemoryReportRepository()
    case = _agent_case()

    report = seed_agent_case_report(case, repo)

    assert report.title == "Prod DB disk full"
    assert report.description == "Disk usage at 98% on the primary database host."
    assert report.kind is Kind.BUG
    assert report.source is Source.EVAL
    assert report.external_id == f"eval-{case.id}"


def test_seeding_same_case_twice_is_idempotent_and_does_not_duplicate() -> None:
    repo = InMemoryReportRepository()
    case = _agent_case()

    first = seed_agent_case_report(case, repo)
    second = seed_agent_case_report(case, repo)

    assert first.id == second.id
    stored = repo.list_recent(Source.EVAL, limit=100)
    assert len(stored) == 1


def test_seeding_two_distinct_cases_stores_two_reports() -> None:
    repo = InMemoryReportRepository()

    seed_agent_case_report(_agent_case("agent-001"), repo)
    seed_agent_case_report(_agent_case("agent-002"), repo)

    stored = repo.list_recent(Source.EVAL, limit=100)
    assert len(stored) == 2


def test_rag_surface_case_raises_value_error() -> None:
    repo = InMemoryReportRepository()
    case = _rag_case()

    with pytest.raises(ValueError, match="agent-surface"):
        seed_agent_case_report(case, repo)
