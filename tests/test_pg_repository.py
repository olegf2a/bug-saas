from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from app.adapters.pg_repository import PgReportRepository
from app.db.models import BugReportRow
from app.models.bug_report import BugReportCreate, Kind, Source, Status

_PG = create_engine("postgresql+psycopg://").dialect


class _Result:
    def __init__(self, row: BugReportRow | None) -> None:
        self._row = row

    def one_or_none(self) -> BugReportRow | None:
        return self._row

    def one(self) -> BugReportRow:
        if self._row is None:
            raise NoResultFound
        return self._row


class FakeSession:
    """Stub Session: scalars() pops queued results; statements are recorded."""

    def __init__(
        self, results: list[BugReportRow | None], get_row: BugReportRow | None = None
    ):
        self._results = results
        self._get_row = get_row
        self.statements: list[Any] = []

    def scalars(self, stmt: Any) -> _Result:
        self.statements.append(stmt)
        return _Result(self._results.pop(0))

    def get(self, entity: type[BugReportRow], key: Any) -> BugReportRow | None:
        return self._get_row


def _repo(session: FakeSession) -> PgReportRepository:
    fake: Session = session  # type: ignore[assignment]
    return PgReportRepository(fake)


def _create(external_id: str | None = "ext-1") -> BugReportCreate:
    return BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="Boom",
        description="it broke",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        external_id=external_id,
    )


def _row(external_id: str | None = "ext-1") -> BugReportRow:
    return BugReportRow(
        id=uuid4(),
        kind="bug",
        source="sentry",
        title="Boom",
        description="it broke",
        severity=None,
        stack_trace=None,
        external_id=external_id,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
        status="queued",
    )


def _sql(stmt: Any) -> str:
    return str(stmt.compile(dialect=_PG))


def _literal_sql(stmt: Any) -> str:
    return str(stmt.compile(dialect=_PG, compile_kwargs={"literal_binds": True}))


def test_add_new_row() -> None:
    row = _row()
    session = FakeSession([row])
    read, created = _repo(session).add(_create())
    assert created is True
    assert read.id == row.id
    assert read.status is Status.QUEUED
    assert read.source is Source.SENTRY
    assert len(session.statements) == 1
    sql = _sql(session.statements[0])
    assert "ON CONFLICT (source, external_id) DO NOTHING" in sql
    assert "RETURNING" in sql


def test_add_duplicate_returns_existing() -> None:
    existing = _row()
    session = FakeSession([None, existing])
    read, created = _repo(session).add(_create())
    assert created is False
    assert read.id == existing.id
    assert len(session.statements) == 2
    select_sql = _literal_sql(session.statements[1])
    assert "SELECT" in select_sql
    assert "bug_reports.source = 'sentry'" in select_sql
    assert "bug_reports.external_id = 'ext-1'" in select_sql


def test_add_without_external_id_inserts() -> None:
    row = _row(external_id=None)
    session = FakeSession([row])
    read, created = _repo(session).add(_create(external_id=None))
    assert created is True
    assert read.external_id is None
    assert len(session.statements) == 1


def test_get_found() -> None:
    row = _row()
    read = _repo(FakeSession([], get_row=row)).get(row.id)
    assert read is not None
    assert read.id == row.id
    assert read.title == "Boom"


def test_get_not_found() -> None:
    assert _repo(FakeSession([])).get(uuid4()) is None


def test_same_external_id_different_source_is_a_new_report() -> None:
    other = _row()
    other.source = "jira"
    session = FakeSession([other])
    create = _create().model_copy(update={"source": Source.JIRA})
    read, created = _repo(session).add(create)
    assert created is True
    assert read.source is Source.JIRA
    assert len(session.statements) == 1
    assert "'jira'" in _literal_sql(session.statements[0])


def test_add_without_external_id_twice_inserts_twice() -> None:
    session = FakeSession([_row(external_id=None), _row(external_id=None)])
    repo = _repo(session)
    first, created_first = repo.add(_create(external_id=None))
    second, created_second = repo.add(_create(external_id=None))
    assert created_first is True
    assert created_second is True
    assert first.id != second.id
    assert len(session.statements) == 2
    for stmt in session.statements:
        assert _sql(stmt).startswith("INSERT")


def test_conflict_but_existing_row_missing_fails_loudly() -> None:
    session = FakeSession([None, None])
    with pytest.raises(NoResultFound):
        _repo(session).add(_create())
    assert len(session.statements) == 2
