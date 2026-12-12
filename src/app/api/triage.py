from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.adapters.llm.anthropic_classifier import AnthropicTriageClassifier
from app.adapters.llm.ollama_classifier import OllamaTriageClassifier
from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.adapters.pg_recent_reports import PgRecentReportsRepository
from app.api.bug_reports import Repo
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.triage import TriageEvent, TriageEventKind, TriageResult
from app.ports import LLMContractError, LLMTransportError, TriageClassifierPort
from app.services.triage import run_triage, run_triage_stream

router = APIRouter(tags=["triage"])


def get_classifier() -> Iterator[TriageClassifierPort]:
    """One classifier (and one `PgRecentReportsRepository`) per request.

    Uses its own session rather than sharing the one from `get_repository`: the
    recent-reports lookups a classification run makes are read-only and have no
    transactional relationship to the triage request's own repository session, so
    sharing a `Session` across two independent FastAPI dependencies would only
    couple their lifecycles for no benefit; a second per-request session matches
    the existing `get_repository` precedent instead.
    """
    settings = get_settings()
    session = get_session_factory()()
    try:
        recent_reports = PgRecentReportsRepository(session)
        if settings.llm_provider == "anthropic":
            yield AnthropicTriageClassifier(
                api_key=settings.llm_api_key,
                model=settings.llm_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_output_tokens=settings.llm_max_output_tokens,
                recent_reports=recent_reports,
                owners=SOURCE_OWNERS,
            )
        else:
            yield OllamaTriageClassifier(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                timeout_seconds=settings.llm_timeout_seconds,
                max_output_tokens=settings.llm_max_output_tokens,
                recent_reports=recent_reports,
                owners=SOURCE_OWNERS,
            )
    finally:
        session.close()


Classifier = Annotated[TriageClassifierPort, Depends(get_classifier)]


async def llm_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map LLMContractError/LLMTransportError to 502 without any report content or key."""
    return JSONResponse(
        status_code=502, content={"detail": "Triage classification failed"}
    )


def _sse_frame(event: TriageEvent) -> str:
    return f"event: {event.kind.value}\ndata: {event.model_dump_json(exclude_none=True)}\n\n"


def _sse_events(stream: Iterator[TriageEvent]) -> Iterator[str]:
    """Relay `stream` as SSE frames; a mid-stream port failure yields one final
    `error` frame instead of propagating, since headers are already sent by then.
    """
    try:
        for event in stream:
            yield _sse_frame(event)
    except (LLMContractError, LLMTransportError):
        yield _sse_frame(TriageEvent(kind=TriageEventKind.ERROR))


@router.post(
    "/bug-reports/{report_id}/triage",
    responses={
        404: {"description": "Bug report not found"},
        502: {"description": "Triage classification failed"},
        503: {"description": "Storage unavailable"},
    },
)
def triage_report(report_id: UUID, repo: Repo, classifier: Classifier) -> TriageResult:
    """Classify a stored report and return the structured triage result."""
    result = run_triage(repo, classifier, report_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Bug report not found")
    return result


@router.get(
    "/bug-reports/{report_id}/triage/stream",
    responses={
        404: {"description": "Bug report not found"},
        503: {"description": "Storage unavailable"},
    },
)
def triage_report_stream(
    report_id: UUID, repo: Repo, classifier: Classifier
) -> StreamingResponse:
    """Stream triage progress events as `text/event-stream`; 404 before any streaming starts."""
    stream = run_triage_stream(repo, classifier, report_id)
    if stream is None:
        raise HTTPException(status_code=404, detail="Bug report not found")
    return StreamingResponse(_sse_events(stream), media_type="text/event-stream")
