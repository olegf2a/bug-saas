"""Custom MCP server exposing this project's Hybrid RAG (and, in later tasks, its one
gated mutation) as standard MCP tools/resource, usable by any MCP host -- not just this
project's own `AgentRunner`.

`search_incidents`/`get_runbook_steps` (this task) call `RetrieverPort.retrieve` directly,
never `services.knowledge.ask`: nesting a second LLM call inside a tool the agent's own
outer LLM call invokes would be redundant cost and confusing layering (`design.md` Decision
7) -- the agent loop itself reasons over the chunks a tool returns.

`app.adapters.mcp` must not depend on `app.api` (the HTTP layer) or `app.services`, the same
layering every other `app.adapters.*` package already respects: `_retriever` below
duplicates `api/knowledge.py`'s `get_retriever` composition rather than importing it.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from app.adapters.retrieval.embeddings import OllamaEmbeddingAdapter, OpenAIEmbeddingAdapter
from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.knowledge import SearchFilter, SearchQuery
from app.ports import EmbeddingPort, RetrieverPort

server = MCPServer(name="bug-saas-agent-tools")

# Matches this project's existing per-tool pagination cap style (e.g.
# `LookupRecentReportsArgs.limit`'s `le=10` in `adapters/llm/tools.py`).
_MAX_RESULT_ITEMS = 10
# Per-snippet, not whole-result (unlike `adapters/llm/tools.py`'s whole-result
# `MAX_TOOL_RESULT_CHARS`): each chunk's own content is capped independently.
_MAX_SNIPPET_CHARS = 400
_TRUNCATION_MARKER = "... [truncated]"


@contextlib.contextmanager
def _retriever() -> Iterator[RetrieverPort]:
    """Build a `RetrieverPort` (and its own session) per call, same composition
    `api/knowledge.py`'s `get_retriever` uses -- duplicated, not imported, to keep
    `app.adapters.mcp` free of a dependency on the HTTP layer.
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


def _truncate_snippet(content: str) -> str:
    if len(content) <= _MAX_SNIPPET_CHARS:
        return content
    return content[:_MAX_SNIPPET_CHARS] + _TRUNCATION_MARKER


def _validate_limit(limit: int) -> None:
    if not 1 <= limit <= _MAX_RESULT_ITEMS:
        raise ToolError(f"limit must be between 1 and {_MAX_RESULT_ITEMS}, got {limit}")


def _search(query: str, limit: int, source_type: Literal["incident", "runbook"]) -> dict[str, object]:
    _validate_limit(limit)
    with _retriever() as retriever:
        chunks = retriever.retrieve(
            SearchQuery(text=query, top_k=limit, filters=SearchFilter(source_type=source_type))
        )
    return {
        "results": [
            {
                "chunk_id": chunk.chunk_id,
                "snippet": _truncate_snippet(chunk.content),
                "score": chunk.score,
            }
            for chunk in chunks
        ]
    }


@server.tool(
    name="search_incidents",
    description=(
        "Search past incident reports similar to a description or error. Returns up "
        "to `limit` ranked results, each with a chunk_id, a short content snippet, "
        "and a relevance score."
    ),
    annotations=ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True
    ),
)
def search_incidents(query: str, limit: int = 5) -> dict[str, object]:
    return _search(query, limit, "incident")


@server.tool(
    name="get_runbook_steps",
    description=(
        "Search this project's runbooks for the steps to diagnose or resolve a known "
        "issue. Returns up to `limit` ranked results, each with a chunk_id, a short "
        "content snippet, and a relevance score."
    ),
    annotations=ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True
    ),
)
def get_runbook_steps(topic: str, limit: int = 3) -> dict[str, object]:
    return _search(topic, limit, "runbook")
