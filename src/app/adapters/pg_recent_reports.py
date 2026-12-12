from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.pg_repository import _guarded, _to_read
from app.db.models import BugReportRow
from app.models.bug_report import BugReportRead, Source


class PgRecentReportsRepository:
    """RecentReportsPort on PostgreSQL.

    Connectivity errors (OperationalError, InterfaceError, InternalError) become
    StorageUnavailable, via the same `_guarded` helper as `PgReportRepository`.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        return _guarded(lambda: self._list_recent(source, limit))

    def _list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        stmt = (
            select(BugReportRow)
            .where(BugReportRow.source == source.value)
            .order_by(BugReportRow.created_at.desc())
            .limit(limit)
        )
        rows = self._session.scalars(stmt).all()
        return [_to_read(row) for row in rows]
