# Proposal

## Why

`TriageClassifierPort` (HW4-5) lets the LLM classify a *single* stored report, but it has no memory
of any other report: it cannot say "this looks like incident #412 from last month, here is the
runbook that fixed it" — it only knows what the current `ticket_text` and its two narrow tools
(`lookup_recent_reports`, `get_source_owner`) hand it. Week 3 asks for a real knowledge-retrieval
layer behind a clean port: hybrid search (lexical + vector) over the data already in this system
(`bug_reports`) plus a second, richer source (runbooks), fused with Reciprocal Rank Fusion, filtered
by metadata *before* the result set is built, and consumed by an LLM that must answer only from what
it was actually given — with verifiable citations and an explicit "I don't know" — while
`make check` stays green with no real API key, no real Ollama instance, and no real PostgreSQL.

## What Changes

- Add two new domain ports to `src/app/ports.py`: `RetrieverPort` (`retrieve(query: SearchQuery) ->
  list[RetrievedChunk]`) and `EmbeddingPort` (`embed_query`/`embed_documents`), plus a write-side
  `KnowledgeIndexPort` for idempotent indexing (`get_document_hash`, `replace_document_chunks`,
  `delete_documents_not_in`) and a `GroundedAnswererPort` (`answer(question, chunks) ->
  GroundedAnswer`) alongside the existing `TriageClassifierPort`. New domain models in
  `src/app/models/knowledge.py`: `SearchQuery`, `SearchFilter`, `RetrievedChunk`, `Citation`,
  `GroundedAnswer`, and the chunking-side `ChunkRecord`/`DocumentSource`.
- Add a structural/recursive chunker (`src/app/adapters/retrieval/chunking.py`): markdown-header
  splitting with a breadcrumb contextual header for runbooks, recursive character splitting with
  ~10-15% overlap for bug-report text, both content-hashed (SHA-256) per chunk and per document for
  idempotent re-indexing.
- Add a pure Reciprocal Rank Fusion function (`src/app/adapters/retrieval/rrf.py`, `k=60`) with no
  DB or SDK dependency, unit-tested on its own.
- Add `PgHybridRetriever` and `PgKnowledgeIndexRepository` (`src/app/adapters/retrieval/`) on top of
  two new tables (`knowledge_documents`, `knowledge_chunks`) added via an Alembic migration that also
  enables the `pgvector` extension: Postgres full-text search (`tsvector`/GIN, `plainto_tsquery` +
  `ts_rank_cd`) for the lexical channel, `pgvector` (HNSW, cosine) for the vector channel, metadata
  pre-filtering (`source_type`) inside both channels' `WHERE` clause before `LIMIT`, RRF fusion of
  the two ranked lists.
- Add two embedding adapters behind `EmbeddingPort` (`src/app/adapters/retrieval/embeddings.py`):
  `OllamaEmbeddingAdapter` and `OpenAIEmbeddingAdapter`, both via the official `openai` SDK already in
  `requirements.txt` (same client, different `base_url`/key/model), both requesting a fixed
  `EMBEDDING_DIM` (default 768) so one `pgvector` column width works regardless of provider. Selected
  by a new `EMBEDDING_PROVIDER` setting, independent of the existing `LLM_PROVIDER`.
- Add two grounded-answer adapters behind `GroundedAnswererPort`
  (`AnthropicGroundedAnswerer`/`OllamaGroundedAnswerer` in `src/app/adapters/llm/`), selected by the
  existing `LLM_PROVIDER` setting and reusing the structured-output mechanics and bounded-retry helper
  (`adapters/llm/retry.py`) already built for `TriageClassifierPort`. The answer schema carries
  `citations: list[Citation]` and `insufficient_evidence: bool`; a citation naming a `chunk_id` that
  was not actually retrieved is treated as a contract violation and feeds the same validation-retry
  loop as an invalid `TriageResult` does today.
- Add a small indexing pipeline (`src/app/services/indexing.py`, `scripts/index_knowledge.py`) that
  chunks and idempotently (re)indexes two sources: every stored `bug_reports` row, and a new static
  runbook corpus (`docs/runbooks/*.md`, five real runbooks matching this project's own domain — see
  `design.md`). Re-running it is a no-op when nothing changed, updates a changed document's chunks,
  and removes chunks for a document no longer present in its source.
- Add `src/app/services/knowledge.py` (`ask(question, filters) -> GroundedAnswer`: retrieve, wrap
  chunks as untrusted `<retrieved_chunk>` data in the prompt, call the answerer, verify citations) and
  `POST /knowledge/query` (`src/app/api/knowledge.py`, registered in `main.py`).
- Add a `knowledge-retrieval` capability spec describing the endpoint, the hybrid-search and
  pre-filtering contract, chunking/idempotency, and the grounding/citation guarantees as observable
  behavior.
- Infra: switch the `db` service image (`docker-compose.yml`) and the CI integration job's `postgres`
  service image (`.github/workflows/ci.yml`) from `postgres:17-alpine`/`postgres:17` to
  `pgvector/pgvector:pg17` (the official Postgres 17 image with the `pgvector` extension
  pre-installed); add `pgvector` to `requirements.txt` (SQLAlchemy/`Vector` column type) after the
  usual slopsquatting check.

## Capabilities

### New Capabilities
- `knowledge-retrieval`: a free-text question can be answered from this system's own knowledge
  (past incidents and runbooks) via hybrid search, with every claim traceable to a specific indexed
  chunk and an explicit signal when the knowledge base has no good answer.

### Modified Capabilities
<!-- None: `bug-ingestion`, `bug-report-retrieval`, `configuration-secrecy` and `ticket-triage` are
     unchanged. This change reads `bug_reports` (via a new index, not a new query on
     `ReportRepository`) but does not alter its contract, and does not touch the triage endpoint or
     `TriageClassifierPort`. -->

## Out of Scope

- Multi-tenant / per-user ACL. This project has no auth system yet (same gap `llm-api-integration`
  already deferred); the one pre-filtering dimension implemented and tested is `source_type`
  (`incident` | `runbook`), which is enough to prove pre-filtering works correctly and is the only
  access-control-shaped dimension that actually exists in this system today. A real `tenant_id`/
  `allowed_roles` filter is future work once an auth system exists.
- Real-time/automatic re-indexing on every `POST /bug-reports` (no queue/worker exists yet per the
  README roadmap — that is `add-report-processing`'s territory). Indexing is a separate, idempotent,
  manually-triggered script; staleness between a new incident and its next indexing run is accepted.
- A Stage-2 cross-encoder reranker. RRF's fused Top-K is returned directly; the homework marks
  reranking optional, and adding a reranker model/dependency is deferred to keep this change's scope
  to one week.
- AST/code-aware chunking (Track 3 concern) and any scraping/crawling tooling (Crawl4AI, Firecrawl,
  MarkItDown) — the runbook corpus is five first-party Markdown files, not scraped content.
- Data poisoning defenses beyond the existing `trust="untrusted"` wrapping (no user-submitted
  documents go into the index in this change; both sources are either this system's own validated
  `bug_reports` rows or first-party runbooks checked into the repo).
- A reranking/min-score cutoff beyond RRF's natural ordering, and a `/knowledge/index` HTTP endpoint
  (indexing stays a script, consistent with there being no admin surface anywhere else in this app).
- Opening the pull request — drafted as a task, opened only on the user's explicit go-ahead.

## Impact

- Code: `src/app/ports.py` (extended), new `src/app/models/knowledge.py`; new
  `src/app/adapters/retrieval/__init__.py`, `chunking.py`, `rrf.py`, `embeddings.py`,
  `pg_hybrid_retriever.py`, `pg_knowledge_index.py`; new `src/app/adapters/llm/grounded_answerer.py`
  (shared structured-output/citation-validation plumbing) plus the Anthropic/Ollama answerer
  adapters; new `src/app/services/indexing.py`, `src/app/services/knowledge.py`; new
  `src/app/api/knowledge.py` (registered in `main.py`); `src/app/core/config.py` (new settings); new
  `src/app/db/migrations/versions/0002_knowledge_chunks.py`.
- Content: new `docs/runbooks/*.md` (five runbooks).
- Tests: extended `tests/fakes.py` (`InMemoryKnowledgeIndexRepository`, `FakeRetriever`,
  `FakeEmbeddingAdapter`, `FakeGroundedAnswerer`); new `tests/test_rrf.py`, `tests/test_chunking.py`,
  `tests/test_indexing_idempotency.py`, `tests/test_knowledge_service.py` (pre-filtering, citation
  verification, abstention), `tests/test_knowledge_api.py`; new
  `tests/integration/test_pg_hybrid_retriever.py`.
- Docs: new spec `openspec/changes/hybrid-rag/specs/knowledge-retrieval/spec.md`; refreshed
  `context/`; `README.md` gets a short section on running the indexer and querying `/knowledge/query`
  against a real embedding provider.
- Infra: `docker-compose.yml` and `.github/workflows/ci.yml` move to the `pgvector/pgvector:pg17`
  image; `requirements.txt` gains `pgvector`; `.env.example` gains `EMBEDDING_PROVIDER`,
  `EMBEDDING_DIM`, `OLLAMA_EMBED_MODEL`, `OPENAI_API_KEY`, `OPENAI_EMBED_MODEL`,
  `KNOWLEDGE_RUNBOOKS_DIR`.
