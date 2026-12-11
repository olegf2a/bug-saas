from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.adapters.pg_recent_reports import PgRecentReportsRepository
from app.db.models import BugReportRow
from app.models.bug_report import BugReportRead, Source
from app.ports import StorageUnavailable


class _Result:
    def __init__(self, rows: list[BugReportRow]) -> None:
        self._rows = rows

    def all(self) -> list[BugReportRow]:
        return self._rows


class FakeSession:
    """Stub Session: records the statement passed to scalars() and returns queued rows."""

    def __init__(self, rows: list[BugReportRow]) -> None:
        self.rows = rows
        self.stmt: Select[Any] | None = None

    def scalars(self, stmt: Select[Any]) -> _Result:
        self.stmt = stmt
        return _Result(self.rows)


def _repo(session: FakeSession) -> PgRecentReportsRepository:
    fake: Session = session  # type: ignore[assignment]
    return PgRecentReportsRepository(fake)


def _row(source: str = "sentry") -> BugReportRow:
    return BugReportRow(
        id=uuid4(),
        kind="bug",
        source=source,
        title="Boom",
        description="it broke",
        severity=None,
        stack_trace=None,
        external_id=None,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
        status="queued",
    )


def test_list_recent_builds_filtered_limited_query() -> None:
    session = FakeSession([])
    _repo(session).list_recent(Source.SENTRY, 2)
    assert session.stmt is not None
    compiled = str(session.stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "bug_reports.source = 'sentry'" in compiled
    assert "ORDER BY bug_reports.created_at DESC" in compiled
    assert "LIMIT 2" in compiled


def test_list_recent_returns_bug_report_reads_for_each_row() -> None:
    rows = [_row(), _row()]
    session = FakeSession(rows)
    result = _repo(session).list_recent(Source.SENTRY, 2)
    assert len(result) == 2
    assert all(isinstance(item, BugReportRead) for item in result)
    assert [item.id for item in result] == [row.id for row in rows]
    assert result[0].title == "Boom"
    assert result[0].source is Source.SENTRY


def test_driver_error_becomes_storage_unavailable_without_leaking_params() -> None:
    class BrokenSession:
        def scalars(self, stmt: Any) -> Any:
            raise OperationalError("SELECT secret-title", {}, Exception("down"))

    broken: Session = BrokenSession()  # type: ignore[assignment]
    with pytest.raises(StorageUnavailable) as info:
        PgRecentReportsRepository(broken).list_recent(Source.SENTRY, 2)
    assert "secret-title" not in str(info.value)
    assert info.value.__cause__ is None
