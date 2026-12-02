from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.models.bug_report import BugReportCreate, BugReportRead, Status


class InMemoryReportRepository:
    def __init__(self) -> None:
        self._by_id: dict[UUID, BugReportRead] = {}
        self._by_external: dict[tuple[str, str], UUID] = {}
        self.calls: list[str] = []

    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        self.calls.append("add")
        if report.external_id is not None:
            key = (report.source.value, report.external_id)
            existing_id = self._by_external.get(key)
            if existing_id is not None:
                return self._by_id[existing_id], False
        stored = BugReportRead(
            **report.model_dump(),
            id=uuid4(),
            status=Status.QUEUED,
            created_at=datetime.now(UTC),
        )
        self._by_id[stored.id] = stored
        if report.external_id is not None:
            self._by_external[(report.source.value, report.external_id)] = stored.id
        return stored, True

    def get(self, report_id: UUID) -> BugReportRead | None:
        return self._by_id.get(report_id)

    def commit(self) -> None:
        self.calls.append("commit")
