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
import logging
import uuid
from collections.abc import Iterator
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.pg_repository import PgReportRepository
from app.adapters.retrieval.embeddings import (
    OllamaEmbeddingAdapter,
    OpenAIEmbeddingAdapter,
)
from app.adapters.retrieval.pg_hybrid_retriever import PgHybridRetriever
from app.core.config import get_settings
from app.db.models import BugReportRow, KnowledgeChunkRow, KnowledgeDocumentRow
from app.db.session import get_session_factory
from app.models.bug_report import Status
from app.models.knowledge import SearchFilter, SearchQuery
from app.ports import EmbeddingPort, ReportRepository, RetrieverPort

logger = logging.getLogger(__name__)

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


@contextlib.contextmanager
def _report_repository() -> Iterator[ReportRepository]:
    """Build a `ReportRepository` (and its own session) per call, same shape as
    `_retriever()` above -- a separate composition point so a test can monkeypatch it
    independently of the retriever one.
    """
    session = get_session_factory()()
    try:
        yield PgReportRepository(session)
    finally:
        session.close()


def _truncate_snippet(content: str) -> str:
    if len(content) <= _MAX_SNIPPET_CHARS:
        return content
    return content[:_MAX_SNIPPET_CHARS] + _TRUNCATION_MARKER


def _validate_limit(limit: int) -> None:
    if not 1 <= limit <= _MAX_RESULT_ITEMS:
        raise ToolError(f"limit must be between 1 and {_MAX_RESULT_ITEMS}, got {limit}")


def _search(
    query: str, limit: int, source_type: Literal["incident", "runbook"]
) -> dict[str, object]:
    _validate_limit(limit)
    with _retriever() as retriever:
        chunks = retriever.retrieve(
            SearchQuery(
                text=query, top_k=limit, filters=SearchFilter(source_type=source_type)
            )
        )
    # Diagnostics only: never the query text itself (untrusted free text) or any
    # chunk content, matching this project's "never log report content" rule. This
    # goes to the server's own log output, never into the protocol response below --
    # the two are separate channels by construction (a log record vs. a returned
    # dict), not merely by convention.
    logger.info(
        "mcp tool search source_type=%s result_count=%d", source_type, len(chunks)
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


# The only status value this tool ever sets: nothing in this project ever needs to
# un-triage a report back to "queued", and accepting only this one tightens the
# mutation to exactly what an approved agent-triage proposal represents.
_ALLOWED_NEW_STATUS = "triaged"


def _parse_report_id(report_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(report_id)
    except ValueError as exc:
        raise ToolError(f"report_id must be a UUID string, got {report_id!r}") from exc


@server.tool(
    name="propose_ticket_update",
    description=(
        "Mark a stored report as triaged, once an investigation has gathered enough "
        "evidence to act on it. The only accepted new_status is 'triaged'. Changes "
        "only the one named report."
    ),
    annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=True, idempotent_hint=True
    ),
)
def propose_ticket_update(report_id: str, new_status: str) -> dict[str, object]:
    parsed_id = _parse_report_id(report_id)
    if new_status != _ALLOWED_NEW_STATUS:
        raise ToolError(
            f"new_status must be {_ALLOWED_NEW_STATUS!r}, got {new_status!r}"
        )

    with _report_repository() as repo:
        updated = repo.update_status(parsed_id, Status.TRIAGED)
        if updated is None:
            raise ToolError(
                f"report {report_id} not found; use search_incidents to find a valid id"
            )
        repo.commit()

    return {"report_id": report_id, "status": updated.status.value}


@contextlib.contextmanager
def _aggregate_session() -> Iterator[Session]:
    """Build a raw SQLAlchemy session for aggregate counting only -- this is reporting,
    not a domain operation behind an existing port, so going straight at `app.db.models`
    (the same tables every other `app.adapters.*` module already reads/writes) is the
    right layer rather than inventing a new port for it. Separate composition point from
    `_retriever()`/`_report_repository()` so a test can monkeypatch it independently.
    """
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@server.resource(
    "service://health-summary",
    description=(
        "Aggregate counts only: stored reports by status, and indexed knowledge-chunk "
        "counts. Never includes any individual report's title, description, or stack "
        "trace."
    ),
)
def health_summary() -> dict[str, object]:
    reports_by_status: dict[str, int] = {status.value: 0 for status in Status}
    with _aggregate_session() as session:
        status_counts = session.execute(
            select(BugReportRow.status, func.count()).group_by(BugReportRow.status)
        ).all()
        for status_value, count in status_counts:
            reports_by_status[status_value] = count

        indexed_documents = session.execute(
            select(func.count()).select_from(KnowledgeDocumentRow)
        ).scalar_one()
        indexed_chunks = session.execute(
            select(func.count()).select_from(KnowledgeChunkRow)
        ).scalar_one()

    return {
        "reports_by_status": reports_by_status,
        "indexed_documents": indexed_documents,
        "indexed_chunks": indexed_chunks,
    }


# The runnable ASGI app, mirroring `app.main:app`'s own shape exactly so this server
# starts the same way the main app does -- `uvicorn app.adapters.mcp.server:mcp_app
# --app-dir src --host 0.0.0.0 --port 8001` locally, and the same command (a different
# container, `docker-compose.yml`'s `mcp` service) in Compose.
mcp_app = server.streamable_http_app(streamable_http_path="/mcp")
