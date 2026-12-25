from collections.abc import Callable
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import InterfaceError, InternalError, OperationalError
from sqlalchemy.orm import Session

from app.db.models import BugReportRow
from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source, Status
from app.ports import StorageUnavailable


def _guarded[T](call: Callable[[], T]) -> T:
    """Run a database call, translating driver errors into StorageUnavailable.

    The original error is not chained: its text may contain SQL parameters (report content).
    """
    try:
        return call()
    except (OperationalError, InterfaceError, InternalError):
        raise StorageUnavailable("report storage failed") from None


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
    """ReportRepository on PostgreSQL.

    The repository never commits on its own: `commit()` does, called by the ingest service.
    Connectivity errors (OperationalError, InterfaceError, InternalError) become
    StorageUnavailable; DataError, IntegrityError and the like propagate unchanged.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        return _guarded(lambda: self._add(report))

    def _add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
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
        row = _guarded(lambda: self._session.get(BugReportRow, report_id))
        return _to_read(row) if row is not None else None

    def update_status(self, report_id: UUID, status: Status) -> BugReportRead | None:
        return _guarded(lambda: self._update_status(report_id, status))

    def _update_status(self, report_id: UUID, status: Status) -> BugReportRead | None:
        stmt = (
            update(BugReportRow)
            .where(BugReportRow.id == report_id)
            .values(status=status.value)
            .returning(BugReportRow)
        )
        updated = self._session.scalars(stmt).one_or_none()
        return _to_read(updated) if updated is not None else None

    def commit(self) -> None:
        _guarded(self._session.commit)
