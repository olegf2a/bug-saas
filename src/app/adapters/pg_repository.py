from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import BugReportRow
from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source, Status


def _to_read(row: BugReportRow) -> BugReportRead:
    return BugReportRead(
        id=row.id,
        kind=Kind(row.kind),
        source=Source(row.source),
        title=row.title,
        description=row.description,
        severity=row.severity,
        stack_trace=row.stack_trace,
        external_id=row.external_id,
        occurred_at=row.occurred_at,
        created_at=row.created_at,
        status=Status(row.status),
    )


class PgReportRepository:
    """ReportRepository on PostgreSQL. The caller owns the transaction: it commits the session.

    Database errors propagate unchanged.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        stmt = (
            insert(BugReportRow)
            .values(
                id=uuid4(),
                kind=report.kind.value,
                source=report.source.value,
                title=report.title,
                description=report.description,
                severity=report.severity,
                stack_trace=report.stack_trace,
                external_id=report.external_id,
                occurred_at=report.occurred_at,
                status=Status.QUEUED.value,
            )
            .on_conflict_do_nothing(index_elements=["source", "external_id"])
            .returning(BugReportRow)
        )
        inserted = self._session.scalars(stmt).one_or_none()
        if inserted is not None:
            return _to_read(inserted), True
        existing = self._session.scalars(
            select(BugReportRow).where(
                BugReportRow.source == report.source.value,
                BugReportRow.external_id == report.external_id,
            )
        ).one()
        return _to_read(existing), False

    def get(self, report_id: UUID) -> BugReportRead | None:
        row = self._session.get(BugReportRow, report_id)
        return _to_read(row) if row is not None else None
