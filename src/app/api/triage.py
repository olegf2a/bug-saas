from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from opentelemetry import trace

from app.adapters.llm.anthropic_classifier import (
    STATIC_INSTRUCTION as _ANTHROPIC_STATIC_INSTRUCTION,
)
from app.adapters.llm.anthropic_classifier import AnthropicTriageClassifier
from app.adapters.llm.budgeted_cached import BudgetedCachedTriageClassifier
from app.adapters.llm.ollama_classifier import (
    STATIC_INSTRUCTION as _OLLAMA_STATIC_INSTRUCTION,
)
from app.adapters.llm.ollama_classifier import OllamaTriageClassifier
from app.adapters.llm.resilient import ResilientTriageClassifier
from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.adapters.observability.instrumented import InstrumentedTriageClassifier
from app.adapters.pg_recent_reports import PgRecentReportsRepository
from app.adapters.security.guardrailed import GuardrailedTriageClassifier
from app.api.bug_reports import Repo
from app.api.llm_wiring import (
    get_circuit_breaker,
    get_rolling_budget_tracker,
    resolve_tenant_id,
    select_primary_and_fallback,
)
from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.models.triage import TriageEvent, TriageEventKind, TriageResult
from app.ports import LLMContractError, LLMTransportError, TriageClassifierPort
from app.services.triage import run_triage, run_triage_stream

router = APIRouter(tags=["triage"])

# A (raw adapter, its model name, its static system prompt) bundle -- what
# `select_primary_and_fallback` (app/api/llm_wiring.py) reorders into (primary, fallback)
# for `get_classifier` below. Kept as a module-level alias purely for readability at the
# call site.
_ProviderChoice = tuple[TriageClassifierPort, str, str]


def _build_provider_choices(
    settings: Settings, recent_reports: PgRecentReportsRepository
) -> tuple[_ProviderChoice, _ProviderChoice]:
    """Build the Anthropic and Ollama raw `TriageClassifierPort` adapters and bundle each
    with its own model name and static system prompt (task 6.1's `system_prompt` wiring
    for the output guard, `guardrailed.py`'s own module docstring) -- the per-provider
    construction differs enough (constructor kwargs, which `STATIC_INSTRUCTION` constant)
    that it is kept as a separate, pure-ish helper from the primary/fallback *decision*
    itself (`select_primary_and_fallback`), which is provider-agnostic.
    """
    anthropic_adapter = AnthropicTriageClassifier(
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_output_tokens=settings.llm_max_output_tokens,
        recent_reports=recent_reports,
        owners=SOURCE_OWNERS,
    )
    ollama_adapter = OllamaTriageClassifier(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_output_tokens=settings.llm_max_output_tokens,
        recent_reports=recent_reports,
        owners=SOURCE_OWNERS,
    )
    anthropic_choice: _ProviderChoice = (
        anthropic_adapter,
        settings.llm_model,
        _ANTHROPIC_STATIC_INSTRUCTION,
    )
    ollama_choice: _ProviderChoice = (
        ollama_adapter,
        settings.ollama_model,
        _OLLAMA_STATIC_INSTRUCTION,
    )
    return anthropic_choice, ollama_choice


def get_classifier(request: Request) -> Iterator[TriageClassifierPort]:
    """One classifier (and one `PgRecentReportsRepository`) per request, composed as the
    full `design.md` Decision 1 decorator chain:
    `BudgetedCachedTriageClassifier(ResilientTriageClassifier(InstrumentedTriageClassifier(
    GuardrailedTriageClassifier(primary))), fallback=...)`.

    Uses its own session rather than sharing the one from `get_repository`: the
    recent-reports lookups a classification run makes are read-only and have no
    transactional relationship to the triage request's own repository session, so
    sharing a `Session` across two independent FastAPI dependencies would only
    couple their lifecycles for no benefit; a second per-request session matches
    the existing `get_repository` precedent instead.

    Caching (task 4.3) stays deliberately OFF: `BudgetedCachedTriageClassifier`'s
    `deterministic`/`cache` parameters are left at their safe defaults (`False`/`None`).
    Nothing in this codebase currently pins any provider call to temperature 0 (no
    `temperature` setting exists anywhere), so claiming `deterministic=True` would be an
    active correctness bug -- serving a stale cached answer for a call that is not
    actually guaranteed reproducible. This is a deliberate, conservative choice, not a
    missing feature.
    """
    settings = get_settings()
    session = get_session_factory()()
    try:
        recent_reports = PgRecentReportsRepository(session)
        anthropic_choice, ollama_choice = _build_provider_choices(
            settings, recent_reports
        )
        (
            (primary_raw, primary_model, primary_prompt),
            (
                fallback_raw,
                fallback_model,
                fallback_prompt,
            ),
        ) = select_primary_and_fallback(settings, anthropic_choice, ollama_choice)

        tracer = trace.get_tracer(__name__)
        tenant_id = resolve_tenant_id(request)

        primary = InstrumentedTriageClassifier(
            GuardrailedTriageClassifier(
                primary_raw, settings, system_prompt=primary_prompt
            ),
            tracer,
            settings,
            model=primary_model,
            tenant_id=tenant_id,
        )
        fallback = InstrumentedTriageClassifier(
            GuardrailedTriageClassifier(
                fallback_raw, settings, system_prompt=fallback_prompt
            ),
            tracer,
            settings,
            model=fallback_model,
            tenant_id=tenant_id,
        )
        resilient = ResilientTriageClassifier(
            primary, fallback, breaker=get_circuit_breaker("triage")
        )
        yield BudgetedCachedTriageClassifier(
            resilient,
            settings,
            model=primary_model,
            tracker=get_rolling_budget_tracker(),
            tenant_id=tenant_id,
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
