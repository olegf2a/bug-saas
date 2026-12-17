"""CLI entry point: (re)index every bug report and runbook into the hybrid-RAG knowledge base.

Implements `openspec/changes/hybrid-rag/tasks.md` task 6.3 (the `scripts/index_knowledge.py`
half; the five runbook files live under `docs/runbooks/`). Composition-root script, same
category as `app/api/*.py`'s dependency wiring or `alembic/env.py`: it is fine for this module
to import SQLAlchemy and query `BugReportRow` directly (import-linter's "services only depend on
ports" contract applies to `app.services`/`app.ports`, not to this script).

Wiring note (`services/indexing.py`'s already-committed `Chunker` shape is
`Callable[[str, str, str], list[ChunkRecord]]` — `(document_id, source_type, raw_content)`):
`chunk_incident` needs a whole `BugReportRead`, and `chunk_runbook` needs `title` separate from
the markdown body, neither of which fits through a single `raw_content: str`. This script
resolves that by building `incidents_by_id`/`runbooks_by_id` lookup dicts while enumerating each
source, then a `chunker` closure (passed once to `index_all`) looks up the right object by
`document_id` and dispatches on `source_type`. `raw_content` itself is only used for
`index_all`'s internal hash-diffing, and is built to exactly match what each chunker actually
chunks: for incidents, the same `title + "\n" + description + ("\n" + stack_trace if present)`
concatenation `chunk_incident`/`services/triage.py:_ticket_text` use; for runbooks, the full raw
markdown file content (title line plus body).

Run as `python scripts/index_knowledge.py` (or `$(VENV)/bin/python scripts/index_knowledge.py`
per the Makefile's `PYTHON` convention) with `DATABASE_URL` and the embedding-provider settings
exported in the shell, same as every other manual invocation in this repo (see README.md's
"Triage (LLM classification)" section for the pattern).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

# Composition-root path shim, matching scripts/check_imports.py's convention.
SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from app.adapters.pg_repository import _to_read
from app.adapters.retrieval.chunking import chunk_incident, chunk_runbook
from app.adapters.retrieval.embeddings import (
    OllamaEmbeddingAdapter,
    OpenAIEmbeddingAdapter,
)
from app.adapters.retrieval.pg_knowledge_index import PgKnowledgeIndexRepository
from app.core.config import Settings, get_settings
from app.db.models import BugReportRow
from app.db.session import get_session_factory
from app.models.bug_report import BugReportRead
from app.models.knowledge import ChunkRecord
from app.ports import EmbeddingPort
from app.services.indexing import Chunker, IndexSource, index_all


def _incident_raw_content(report: BugReportRead) -> str:
    """Exactly the text `chunk_incident`/`services/triage.py:_ticket_text` chunk, so a hash
    change here always (and only) tracks a change in what actually gets chunked."""
    text = f"{report.title}\n{report.description}"
    if report.stack_trace:
        text += f"\n{report.stack_trace}"
    return text


def _load_incidents(
    session: Session,
) -> tuple[dict[str, BugReportRead], IndexSource]:
    """Enumerate every stored bug report via a direct query (no port exists for "list every
    report" — `ReportRepository.get` is point lookup only, `RecentReportsPort.list_recent` is
    capped and per-source; a script-level direct query is the right scope here, not a new port
    method)."""
    incidents_by_id: dict[str, BugReportRead] = {}
    documents: list[tuple[str, str]] = []
    for row in session.scalars(select(BugReportRow)):
        report = _to_read(row)
        document_id = str(report.id)
        incidents_by_id[document_id] = report
        documents.append((document_id, _incident_raw_content(report)))
    return incidents_by_id, IndexSource(source_type="incident", documents=documents)


def _load_runbooks(
    runbooks_dir: Path,
) -> tuple[dict[str, tuple[str, str]], IndexSource]:
    """Read every `*.md` file under `runbooks_dir`: first `# ` line is the title, the rest is
    the markdown body. `runbooks_by_id` maps a stable id (`runbook:<filename stem>`) to
    `(title, markdown_body)` for the chunker closure below."""
    runbooks_by_id: dict[str, tuple[str, str]] = {}
    documents: list[tuple[str, str]] = []
    for path in sorted(runbooks_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = lines[0].removeprefix("# ").strip() if lines else path.stem
        body = "\n".join(lines[1:]) if len(lines) > 1 else ""
        document_id = f"runbook:{path.stem}"
        runbooks_by_id[document_id] = (title, body)
        # Hash input = the full raw file content: title and body both count, and this is
        # exactly what changes when either the title line or the body changes.
        documents.append((document_id, raw))
    return runbooks_by_id, IndexSource(source_type="runbook", documents=documents)


def _build_chunker(
    incidents_by_id: dict[str, BugReportRead],
    runbooks_by_id: dict[str, tuple[str, str]],
) -> Chunker:
    def chunker(
        document_id: str, source_type: str, raw_content: str
    ) -> list[ChunkRecord]:
        if source_type == "incident":
            return chunk_incident(incidents_by_id[document_id])
        if source_type == "runbook":
            title, markdown = runbooks_by_id[document_id]
            return chunk_runbook(title, markdown)
        raise ValueError(f"unknown source_type: {source_type!r}")

    return chunker


def _build_embedder(settings: Settings) -> tuple[EmbeddingPort, str]:
    """Mirror `api/knowledge.py:get_retriever`'s provider if/else."""
    if settings.embedding_provider == "ollama":
        embedder: EmbeddingPort = OllamaEmbeddingAdapter(
            base_url=settings.ollama_base_url,
            model=settings.ollama_embed_model,
            dim=settings.embedding_dim,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        embedding_model = f"ollama:{settings.ollama_embed_model}"
    else:
        embedder = OpenAIEmbeddingAdapter(
            api_key=settings.openai_api_key,
            model=settings.openai_embed_model,
            dim=settings.embedding_dim,
            timeout_seconds=settings.llm_timeout_seconds,
        )
        embedding_model = f"openai:{settings.openai_embed_model}"
    return embedder, embedding_model


def main() -> int:
    settings = get_settings()
    session = get_session_factory()()
    try:
        incidents_by_id, incident_source = _load_incidents(session)
        runbooks_by_id, runbook_source = _load_runbooks(
            Path(settings.knowledge_runbooks_dir)
        )
        chunker = _build_chunker(incidents_by_id, runbooks_by_id)
        embedder, embedding_model = _build_embedder(settings)

        start = time.monotonic()
        index_all(
            [incident_source, runbook_source],
            chunker,
            embedder.embed_documents,
            PgKnowledgeIndexRepository(session),
            embedding_model,
        )
        session.commit()
        elapsed = time.monotonic() - start

        print(
            f"Indexed {len(incidents_by_id)} incident(s) and {len(runbooks_by_id)} runbook(s) "
            f"using embedding_model={embedding_model!r} in {elapsed:.1f}s."
        )
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
