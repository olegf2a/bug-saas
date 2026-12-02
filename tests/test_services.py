from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source, Status
from app.ports import StorageUnavailable
from app.services.ingest import ingest
from app.services.retrieval import get_report
from tests.fakes import InMemoryReportRepository


def _create(
    external_id: str | None = None, source: Source = Source.JIRA
) -> BugReportCreate:
    return BugReportCreate(
        kind=Kind.BUG,
        source=source,
        title="Boom",
        description="it broke",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        external_id=external_id,
    )


def test_ingest_returns_report_and_created_flag() -> None:
    data = _create("BUG-7")
    result = ingest(InMemoryReportRepository(), data)
    assert isinstance(result, tuple)
    stored, created = result
    assert isinstance(stored, BugReportRead)
    assert created is True
    assert stored.kind is data.kind
    assert stored.source is data.source
    assert stored.title == data.title
    assert stored.description == data.description
    assert stored.severity == data.severity
    assert stored.stack_trace == data.stack_trace
    assert stored.external_id == data.external_id
    assert stored.occurred_at == data.occurred_at
    assert stored.status is Status.QUEUED


def test_ingest_new_commits_after_add() -> None:
    repo = InMemoryReportRepository()
    stored, created = ingest(repo, _create("BUG-7"))
    assert created is True
    assert stored.status is Status.QUEUED
    assert repo.calls == ["add", "commit"]


def test_ingest_duplicate_returns_existing_without_commit() -> None:
    repo = InMemoryReportRepository()
    first, _ = ingest(repo, _create("BUG-7"))
    second, created = ingest(repo, _create("BUG-7"))
    assert created is False
    assert second.id == first.id
    assert repo.calls == ["add", "commit", "add"]


def test_ingest_same_external_id_other_source_is_new() -> None:
    repo = InMemoryReportRepository()
    first, _ = ingest(repo, _create("BUG-7"))
    second, created = ingest(repo, _create("BUG-7", Source.SENTRY))
    assert created is True
    assert second.id != first.id


def test_ingest_without_external_id_twice_creates_two() -> None:
    repo = InMemoryReportRepository()
    first, c1 = ingest(repo, _create())
    second, c2 = ingest(repo, _create())
    assert c1 and c2
    assert first.id != second.id


def test_get_report_found_and_missing() -> None:
    repo = InMemoryReportRepository()
    stored, _ = ingest(repo, _create())
    assert get_report(repo, stored.id) == stored
    assert get_report(repo, uuid4()) is None


def test_commit_failure_propagates_from_ingest() -> None:
    class CommitFails(InMemoryReportRepository):
        def commit(self) -> None:
            raise StorageUnavailable("down")

    with pytest.raises(StorageUnavailable):
        ingest(CommitFails(), _create())
