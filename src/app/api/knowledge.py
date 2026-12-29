from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from opentelemetry import trace

from app.adapters.llm.anthropic_grounded_answerer import AnthropicGroundedAnswerer
from app.adapters.llm.budgeted_cached import BudgetedCachedGroundedAnswerer
from app.adapters.llm.grounded_answerer import INSTRUCTION as _GROUNDED_INSTRUCTION
from app.adapters.llm.ollama_grounded_answerer import OllamaGroundedAnswerer
from app.adapters.llm.resilient import ResilientGroundedAnswerer
from app.adapters.observability.instrumented import (
    InstrumentedGroundedAnswerer,
    InstrumentedRetriever,
)
from app.adapters.retrieval.embeddings import (
    OllamaEmbeddingAdapter,
    OpenAIEmbeddingAdapter,
)
from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.adapters.security.guardrailed import GuardrailedGroundedAnswerer
from app.api.llm_wiring import (
    get_circuit_breaker,
    get_rolling_budget_tracker,
    resolve_tenant_id,
    select_primary_and_fallback,
)
from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.models.knowledge import GroundedAnswer, KnowledgeQuery
from app.ports import EmbeddingPort, GroundedAnswererPort, RetrieverPort
from app.services.knowledge import ask

router = APIRouter(tags=["knowledge"])


def get_retriever(request: Request) -> Iterator[RetrieverPort]:
    """One `PgHybridRetriever` (and its own session) per request, same lifecycle as
    `get_repository`/`get_classifier`, wrapped in `InstrumentedRetriever` (task 6.4) so
    its `retrieve` call opens a `"retrieval"` span nesting under `TracingMiddleware`'s
    (2.5) request-level root span -- same tracer/tenant_id acquisition as
    `get_answerer` below (`trace.get_tracer(__name__)`, `resolve_tenant_id(request)`),
    no separate root span opened here. The session is closed once the request is done.
    """
    settings = get_settings()
    session = get_session_factory()()
    try:
        embedder: EmbeddingPort
        if settings.embedding_provider == "ollama":
            embedder = OllamaEmbeddingAdapter(
                base_url=settings.ollama_base_url,
                model=settings.ollama_embed_model,
                dim=settings.embedding_dim,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        else:
            embedder = OpenAIEmbeddingAdapter(
                api_key=settings.openai_api_key,
                model=settings.openai_embed_model,
                dim=settings.embedding_dim,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        tracer = trace.get_tracer(__name__)
        tenant_id = resolve_tenant_id(request)
        yield InstrumentedRetriever(
            PgHybridRetriever(session, embedder),
            tracer,
            settings,
            tenant_id=tenant_id,
        )
    finally:
        session.close()


Retriever = Annotated[RetrieverPort, Depends(get_retriever)]


# A (raw adapter, its model name, its static system prompt) bundle -- see
# `api/triage.py`'s identical convention for `select_primary_and_fallback`.
_ProviderChoice = tuple[GroundedAnswererPort, str, str]


def _build_provider_choices(
    settings: Settings,
) -> tuple[_ProviderChoice, _ProviderChoice]:
    """Build the Anthropic and Ollama raw `GroundedAnswererPort` adapters, each bundled
    with its own model name and the one shared `grounded_answerer.INSTRUCTION` system
    prompt (both providers use the same instruction text for this port, unlike the
    triage classifiers' per-provider `STATIC_INSTRUCTION`)."""
    anthropic_adapter = AnthropicGroundedAnswerer(
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_output_tokens=settings.llm_max_output_tokens,
    )
    ollama_adapter = OllamaGroundedAnswerer(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_output_tokens=settings.llm_max_output_tokens,
    )
    anthropic_choice: _ProviderChoice = (
        anthropic_adapter,
        settings.llm_model,
        _GROUNDED_INSTRUCTION,
    )
    ollama_choice: _ProviderChoice = (
        ollama_adapter,
        settings.ollama_model,
        _GROUNDED_INSTRUCTION,
    )
    return anthropic_choice, ollama_choice


def get_answerer(request: Request) -> Iterator[GroundedAnswererPort]:
    """One `GroundedAnswererPort` per request; no DB session (the grounded-answer
    adapters don't take one, unlike the retriever). Composed as the full `design.md`
    Decision 1 decorator chain, same shape as `api/triage.py`'s `get_classifier`:
    `BudgetedCachedGroundedAnswerer(ResilientGroundedAnswerer(InstrumentedGroundedAnswerer(
    GuardrailedGroundedAnswerer(primary))), fallback=...)`.

    Caching (task 4.3) stays deliberately OFF here too -- see `get_classifier`'s own
    comment for why (no setting anywhere pins a provider call to temperature 0, so
    `deterministic=True` would risk serving a stale, not-actually-reproducible answer).
    """
    settings = get_settings()
    anthropic_choice, ollama_choice = _build_provider_choices(settings)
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

    primary = InstrumentedGroundedAnswerer(
        GuardrailedGroundedAnswerer(
            primary_raw, settings, system_prompt=primary_prompt
        ),
        tracer,
        settings,
        model=primary_model,
        tenant_id=tenant_id,
    )
    fallback = InstrumentedGroundedAnswerer(
        GuardrailedGroundedAnswerer(
            fallback_raw, settings, system_prompt=fallback_prompt
        ),
        tracer,
        settings,
        model=fallback_model,
        tenant_id=tenant_id,
    )
    resilient = ResilientGroundedAnswerer(
        primary, fallback, breaker=get_circuit_breaker("knowledge")
    )
    yield BudgetedCachedGroundedAnswerer(
        resilient,
        settings,
        model=primary_model,
        tracker=get_rolling_budget_tracker(),
        tenant_id=tenant_id,
    )


Answerer = Annotated[GroundedAnswererPort, Depends(get_answerer)]


@router.post(
    "/knowledge/query",
    responses={
        422: {"description": "Validation error"},
        502: {"description": "Grounded answer generation failed"},
        503: {"description": "Storage unavailable"},
    },
)
def query_knowledge(
    body: KnowledgeQuery, retriever: Retriever, answerer: Answerer
) -> GroundedAnswer:
    """Answer `body.question` from this system's own knowledge base, with citations
    verified against what was actually retrieved."""
    return ask(
        question=body.question,
        filters=body.filters,
        top_k=body.top_k,
        retriever=retriever,
        answerer=answerer,
    )
