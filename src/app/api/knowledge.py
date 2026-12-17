from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends

from app.adapters.llm.anthropic_grounded_answerer import AnthropicGroundedAnswerer
from app.adapters.llm.ollama_grounded_answerer import OllamaGroundedAnswerer
from app.adapters.retrieval.embeddings import (
    OllamaEmbeddingAdapter,
    OpenAIEmbeddingAdapter,
)
from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.knowledge import GroundedAnswer, KnowledgeQuery
from app.ports import EmbeddingPort, GroundedAnswererPort, RetrieverPort
from app.services.knowledge import ask

router = APIRouter(tags=["knowledge"])


def get_retriever() -> Iterator[RetrieverPort]:
    """One `PgHybridRetriever` (and its own session) per request, same lifecycle as
    `get_repository`/`get_classifier`: the session is closed once the request is done.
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
        yield PgHybridRetriever(session, embedder)
    finally:
        session.close()


Retriever = Annotated[RetrieverPort, Depends(get_retriever)]


def get_answerer() -> Iterator[GroundedAnswererPort]:
    """One `GroundedAnswererPort` per request; no DB session (the grounded-answer adapters
    don't take one, unlike the retriever)."""
    settings = get_settings()
    if settings.llm_provider == "anthropic":
        yield AnthropicGroundedAnswerer(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
    else:
        yield OllamaGroundedAnswerer(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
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
