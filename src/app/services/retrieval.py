from uuid import UUID

from app.models.bug_report import BugReportRead
from app.ports import ReportRepository


def get_report(repo: ReportRepository, report_id: UUID) -> BugReportRead | None:
    """Return the stored report, or None if it does not exist. Read-only."""
    return repo.get(report_id)
