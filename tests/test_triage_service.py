from datetime import UTC, datetime
from uuid import uuid4

from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source
from app.models.triage import (
    Severity,
    TriageCategory,
    TriageEventKind,
    TriageResult,
)
from app.services.ingest import ingest
from app.services.triage import run_triage, run_triage_stream
from tests.fakes import FakeTriageClassifier, InMemoryReportRepository

_RESULT = TriageResult(
    severity=Severity.HIGH,
    category=TriageCategory.BUG,
    summary="Something broke",
    suggested_actions=["Investigate"],
    confidence=0.9,
    reasoning="Looks like a real bug based on the stack trace.",
)


def _stored_report(repo: InMemoryReportRepository) -> BugReportRead:
    report_create = BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="Boom",
        description="it broke",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    stored, _ = ingest(repo, report_create)
    return stored


def test_run_triage_found_returns_classifier_result() -> None:
    repo = InMemoryReportRepository()
    stored = _stored_report(repo)
    classifier = FakeTriageClassifier(outcomes=[_RESULT])

    result = run_triage(repo, classifier, stored.id)

    assert result == _RESULT


def test_run_triage_missing_returns_none() -> None:
    repo = InMemoryReportRepository()
    classifier = FakeTriageClassifier(outcomes=[_RESULT])

    result = run_triage(repo, classifier, uuid4())

    assert result is None


def test_run_triage_stream_found_ends_with_done_event() -> None:
    repo = InMemoryReportRepository()
    stored = _stored_report(repo)
    classifier = FakeTriageClassifier(outcomes=[_RESULT])

    stream = run_triage_stream(repo, classifier, stored.id)
    assert stream is not None
    events = list(stream)

    assert events[-1].kind is TriageEventKind.DONE
    assert events[-1].result == _RESULT


def test_run_triage_stream_missing_returns_none() -> None:
    repo = InMemoryReportRepository()
    classifier = FakeTriageClassifier(outcomes=[_RESULT])

    stream = run_triage_stream(repo, classifier, uuid4())

    assert stream is None
