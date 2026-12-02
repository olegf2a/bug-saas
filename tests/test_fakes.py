from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.models.bug_report import BugReportCreate, Kind, Source, Status
from app.ports import ReportRepository
from tests.fakes import InMemoryReportRepository


def make(**overrides: Any) -> BugReportCreate:
    data: dict[str, Any] = {
        "kind": Kind.BUG,
        "source": Source.JIRA,
        "title": "t",
        "description": "d",
        "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    data.update(overrides)
    return BugReportCreate(**data)


def test_add_new_report_is_queued_and_gettable() -> None:
    repo: ReportRepository = InMemoryReportRepository()
    stored, created = repo.add(make())
    assert created
    assert stored.status is Status.QUEUED
    assert repo.get(stored.id) == stored


def test_same_source_and_external_id_is_idempotent() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(external_id="BUG-7", title="other"))
    assert not created
    assert second.id == first.id
    assert second.title == "t"
    assert second == first


def test_same_external_id_other_source_creates_new() -> None:
    repo = InMemoryReportRepository()
    first, _ = repo.add(make(external_id="BUG-7"))
    second, created = repo.add(make(source=Source.SENTRY, external_id="BUG-7"))
    assert created
    assert second.id != first.id


def test_no_external_id_is_not_deduplicated() -> None:
    repo = InMemoryReportRepository()
    first, c1 = repo.add(make())
    second, c2 = repo.add(make())
    assert c1 and c2
    assert first.id != second.id


def test_get_missing_returns_none() -> None:
    assert InMemoryReportRepository().get(uuid4()) is None
