from app.models.bug_report import BugReportCreate, BugReportRead
from app.ports import ReportRepository


def ingest(
    repo: ReportRepository, report: BugReportCreate
) -> tuple[BugReportRead, bool]:
    """Store a report and return it with whether it is new.

    A new report is committed before returning, so a 202 is never sent for an unsaved report.
    A duplicate (source, external_id) writes nothing and returns the existing report.
    """
    stored, created = repo.add(report)
    if created:
        repo.commit()
    return stored, created
