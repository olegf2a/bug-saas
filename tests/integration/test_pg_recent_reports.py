from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.adapters.pg_recent_reports import PgRecentReportsRepository
from app.db.models import BugReportRow
from app.models.bug_report import Source

pytestmark = pytest.mark.integration


def _row(source: Source, created_at: datetime, title: str) -> BugReportRow:
    return BugReportRow(
        id=uuid4(),
        kind="bug",
        source=source.value,
        title=title,
        description="it broke",
        severity=None,
        stack_trace=None,
        external_id=None,
        occurred_at=created_at,
        created_at=created_at,
        status="queued",
    )


def test_list_recent_returns_newest_first_and_respects_limit(engine: Engine) -> None:
    """Insert 5 MANUAL reports at distinct timestamps plus one JIRA report, then confirm
    `list_recent` returns only MANUAL reports, newest first, limited to the requested count.
    """
    base = datetime(2026, 1, 1, tzinfo=UTC)
    session_factory = sessionmaker(bind=engine)

    rows = [
        _row(Source.MANUAL, base + timedelta(minutes=i), f"report-{i}")
        for i in range(5)
    ]
    other_source_row = _row(Source.JIRA, base + timedelta(minutes=10), "other-source")

    with session_factory() as setup_session:
        setup_session.add_all([*rows, other_source_row])
        setup_session.commit()

    with session_factory() as session:
        result = PgRecentReportsRepository(session).list_recent(Source.MANUAL, limit=2)

    assert [report.title for report in result] == ["report-4", "report-3"]
    assert all(report.source is Source.MANUAL for report in result)
