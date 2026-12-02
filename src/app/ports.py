from typing import Protocol
from uuid import UUID

from app.models.bug_report import BugReportCreate, BugReportRead


class StorageUnavailable(Exception):
    """The report store is unreachable or failed; the message never carries report content."""


class ReportRepository(Protocol):
    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        """Store a report; return it and whether it was newly created.

        Idempotent on (source, external_id) when external_id is not None:
        a repeat returns the existing report and False. Without external_id
        every call creates a new report. Raises StorageUnavailable when the store fails.
        """
        ...

    def get(self, report_id: UUID) -> BugReportRead | None:
        """Return the report with this id, or None if missing. Raises StorageUnavailable."""
        ...

    def commit(self) -> None:
        """Make everything added so far durable. Raises StorageUnavailable on failure."""
        ...
