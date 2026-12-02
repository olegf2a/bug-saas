import logging
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from app.adapters.pg_repository import PgReportRepository
from app.db.session import get_session_factory
from app.models.bug_report import BugReportAccepted, BugReportCreate, BugReportRead
from app.ports import ReportRepository
from app.services.ingest import ingest
from app.services.retrieval import get_report

logger = logging.getLogger(__name__)

router = APIRouter(tags=["bug-reports"])


def get_repository() -> Iterator[ReportRepository]:
    """One repository per request; closing the session rolls back anything uncommitted."""
    session = get_session_factory()()
    try:
        yield PgReportRepository(session)
    finally:
        session.close()


Repo = Annotated[ReportRepository, Depends(get_repository)]


async def storage_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map StorageUnavailable to 503 without any report content or internal error text."""
    return JSONResponse(status_code=503, content={"detail": "Storage unavailable"})


@router.post(
    "/bug-reports",
    status_code=202,
    responses={
        200: {
            "model": BugReportAccepted,
            "description": "Duplicate (source, external_id)",
        },
        413: {"description": "Request body larger than 256 KB"},
        422: {"description": "Validation error"},
        503: {"description": "Storage unavailable"},
    },
)
def create_bug_report(
    body: BugReportCreate,
    response: Response,
    repo: Repo,
) -> BugReportAccepted:
    """Accept a report (202) or return the existing one for a repeated (source, external_id) (200)."""
    stored, created = ingest(repo, body)
    if not created:
        response.status_code = 200
    logger.info("bug report accepted id=%s created=%s", stored.id, created)
    return BugReportAccepted(id=stored.id, status=stored.status)


@router.get(
    "/bug-reports/{report_id}",
    responses={
        404: {"description": "Bug report not found"},
        422: {"description": "Malformed id"},
        503: {"description": "Storage unavailable"},
    },
)
def read_bug_report(report_id: UUID, repo: Repo) -> BugReportRead:
    """Return a stored report."""
    report = get_report(repo, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Bug report not found")
    return report
