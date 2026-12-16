# Design

## Context

The existing slice (`api/{bug_reports,triage}.py` -> `services/{ingest,retrieval,triage}.py` ->
`ports.py` <- `adapters/{pg_repository,pg_recent_reports,llm/*}.py` + `db/`) is the layering this
change attaches to, unchanged. Two import-linter `forbidden` contracts already stop `app.services`
reaching `app.adapters`/`app.db`/`app.api`/`fastapi`/`sqlalchemy`/`psycopg`/`alembic`, and `app.ports`
reaching the rest of the app; new adapter subpackages are already inside the forbidden-modules list
for `services`, so no contract edit is needed. `requirements.txt` already has `openai` (used today
only as the client for Ollama's OpenAI-compatible chat endpoint in `ollama_classifier.py`) and
`anthropic`; `adapters/llm/retry.py` already has a bounded-retry helper this change reuses as-is.
There is one PostgreSQL database (`bug_reports` is its only table today) and no queue/worker yet.

The user confirmed three decisions before this proposal was drafted: PostgreSQL with `pgvector` +
`tsvector`/GIN (not SQLite) is the storage engine; this is a new standalone endpoint
(`/knowledge/query`), not an extension of the triage endpoint or `TriageResult`; the corpus is
`bug_reports` plus a small first-party runbook corpus; and embeddings get a dual adapter
(`EMBEDDING_PROVIDER=ollama|openai`), mirroring the existing `LLM_PROVIDER` pattern.

## Goals / Non-Goals

**Goals:**
- A real two-channel retrieval (lexical + vector) over two real sources, fused by RRF, filtered by
  metadata before `LIMIT`, behind a single `RetrieverPort`.
- Idempotent indexing: re-running changes nothing when the source is unchanged, updates a changed
  document's chunks, deletes chunks for a document no longer present in its source — provable without
  a real database (an in-memory fake implements the same write-side port the real adapter does).
- A grounded answer with verifiable citations and an explicit "insufficient evidence" signal, reusing
  the structured-output/retry mechanics already built for `TriageClassifierPort` rather than
  duplicating them.
- Keep `app.services` and `app.ports` free of `psycopg`/`pgvector`/`openai`/`anthropic` imports; the
  existing fitness functions pass unchanged.

**Non-Goals:**
- A reranker, real multi-tenant ACL, automatic re-indexing on ingest, or AST/code chunking — see
  `proposal.md`'s Out of Scope.
- Matching LlamaIndex/Haystack/LangChain feature-for-feature; only what the homework's steps require,
  by hand, behind this project's own ports (per `AGENTS.md`: ask before adding a new framework, and
  this amount of surface does not need one).

## Decisions

**1. Storage: one fixed embedding dimension, not one column per provider.** Both embedding adapters
request exactly `EMBEDDING_DIM` (default `768`) dimensions from their provider: `nomic-embed-text`
via Ollama is natively 768-dimensional; `OpenAIEmbeddingAdapter` passes `dimensions=768` to
`client.embeddings.create` (OpenAI's `text-embedding-3-small` supports a `dimensions` parameter down
to 256, documented by the provider, not inferred). This lets `knowledge_chunks.embedding` be a single
`pgvector.sqlalchemy.Vector(768)` column regardless of which provider indexed it.
`knowledge_documents` additionally stores `embedding_model` (e.g. `"ollama:nomic-embed-text"`) so a
provider/model switch is visible and forces a full reindex, matching the homework's explicit "you
cannot compare vectors from different embedding models" rule. **Rejected alternative:** one column
per provider, or a variable-width `float[]` with cosine computed in Python — rejected because it
either doubles every query and index, or loses `pgvector`'s HNSW index entirely (falls back to a full
table scan for cosine distance), for no benefit this project's scale needs.

**2. Two new tables, not a generic "documents" table shared with `bug_reports`.** `bug_reports` stays
exactly as `bug-ingestion` defined it — this change never alters that table or its migration.
`knowledge_documents` (`id: str` primary key, e.g. `"incident:<uuid>"` / `"runbook:<slug>"`,
`source_type: str`, `doc_hash: str`, `embedding_model: str`, `updated_at`) and `knowledge_chunks`
(`id: UUID` primary key, `document_id` FK, `chunk_index: int`, `content: text`,
`content_hash: str`, `metadata: JSONB`, `tsv: TSVECTOR` with a GIN index, `embedding: Vector(768)`
with an HNSW cosine index, unique on `(document_id, chunk_index)`). **Rejected alternative:** reusing
`bug_reports` directly as one of the two sources' document table (e.g. a `tsv`/`embedding` column
added straight onto it) — rejected because `bug_ingestion`'s spec already owns that table's shape and
this change must not touch it; indexing reads `bug_reports` read-only and writes only into the new
tables, so `ReportRepository`'s contract and tests are untouched.

**3. Content-addressed idempotent indexing, diffed per source.** `index_all()` (in
`services/indexing.py`, pure w.r.t. ports — only talks to `KnowledgeIndexPort` and the two source
enumerations) does, per source (`bug_reports` rows, runbook files):
1. Enumerate current `(document_id, source_type, raw_content)` from the source.
2. For each, compute `doc_hash = sha256(raw_content)`. If `KnowledgeIndexPort.get_document_hash(id)`
   already equals it, skip (no chunking, no embedding call, no write).
3. Otherwise chunk + embed, and call `replace_document_chunks(id, source_type, doc_hash, chunks)`,
   which the adapter implements as one transaction: delete all existing chunks for that
   `document_id`, insert the new ones, upsert `knowledge_documents`. Insert-then-diff instead of a
   cleverer per-chunk upsert, because whole-document chunk counts/boundaries can shift on any edit
   (a chunk at index 3 today might not correspond to index 3 tomorrow) — upserting by
   `(document_id, chunk_index)` would silently leave stale tail chunks behind if the new document has
   fewer chunks than the old one.
4. After processing every current document, call
   `delete_documents_not_in(source_type, {ids just enumerated})` to drop chunks for documents that
   used to exist in that source and no longer do (a runbook file deleted from `docs/runbooks/`; in
   practice `bug_reports` rows are never deleted today, so this branch is exercised by the runbook
   source and by the unit test's synthetic source, not by real incident data).
`KnowledgeIndexPort` is a write-side Protocol separate from `RetrieverPort` (read-side) precisely so
`tests/fakes.py` can provide `InMemoryKnowledgeIndexRepository` and prove steps 1-4 with no database
at all — the homework requires this test to run in `make check` without real PostgreSQL. **Rejected
alternative:** per-chunk hash-and-upsert without the delete-then-insert — rejected for the stale-tail
reason above; the full idempotency test (unchanged -> no-op, changed -> updated, removed -> deleted)
is exactly what step 3-4's design is shaped to pass.

**4. Chunking: structural for runbooks, recursive-with-overlap for incidents, both hashed.**
`adapters/retrieval/chunking.py` exposes `chunk_runbook(title, markdown) -> list[ChunkRecord]`
(split on `^#{1,3}\s` heading lines; each chunk's text is prefixed with a contextual header built
from the heading breadcrumb, e.g. `[Runbook: Postgres Connection Pool | Section: Diagnosis]`) and
`chunk_incident(report: BugReportRead) -> list[ChunkRecord]` (the combined
`title`/`description`/`stack_trace` text, recursively split on paragraph/sentence boundaries into
~1600-2400 character windows with ~15% overlap — characters, not tokens: adding `tiktoken` only to
approximate a token count more precisely is rejected as unnecessary weight for a chunk-size
*target*, not a hard limit; every chunk is prefixed with
`[Incident <id> | source=<source> | kind=<kind>]`). Each `ChunkRecord` carries its own
`content_hash = sha256(chunk_text)` (used only for the "changed text updates chunks" test's
assertions, not for the indexing decision itself — that is document-level per Decision 3).
**Rejected alternative:** `tree-sitter`/AST chunking for incidents — out of scope (Decision in
`proposal.md`; `bug_reports` text is prose/stack traces, not source code the way Track 3's corpus
is).

**5. Reciprocal Rank Fusion as a pure function, not a SQL `UNION`.**
`adapters/retrieval/rrf.py:fuse(bm25_ids: list[str], vector_ids: list[str], k: int = 60) ->
list[str]` implements `RRF(d) = sum(1 / (k + rank_r(d)))` over the two already-ranked id lists (1-based
rank; a chunk absent from one list simply does not contribute that term) and returns ids sorted
descending by that score. It has zero DB/SDK imports, so `tests/test_rrf.py` asserts the textbook
property directly: a chunk present in both lists outranks one present in only one list, even when
that chunk is `rank 1` in its one list and the shared chunk is `rank 3`/`rank 2` in each — the
worked example from the homework slides. `PgHybridRetriever.retrieve()` runs the two SQL queries
(each already filtered and `LIMIT`-ed to a candidate pool, e.g. top 25), calls `fuse()`, then
re-fetches/orders the fused `top_k` chunks' full rows. **Rejected alternative:** a single SQL query
scoring `alpha * ts_rank_cd + (1 - alpha) * cosine_sim` — rejected per the homework's own point: raw
BM25 and cosine scores are on incomparable scales, and RRF (rank-based) is the documented, parameter-
light answer to exactly that problem.

**6. Pre-filtering inside both channels' SQL, not after fetch.** Both the `tsvector` query and the
vector query carry `WHERE document_id IN (SELECT id FROM knowledge_documents WHERE source_type =
:source_type)` (when a filter is given) *before* their own `ORDER BY ... LIMIT :candidate_pool`.
`SearchFilter` only exposes `source_type: Literal["incident", "runbook"] | None` in this change (see
`proposal.md` Out of Scope on multi-tenant ACL). `tests/test_knowledge_service.py` proves the
anti-pattern does not happen using `FakeRetriever`: querying with `source_type="runbook"` against a
fixture where the only relevant content lives in `incident` documents returns an empty, *not*
wrong-source, result — never silently returns the other source's best match. **Rejected
alternative:** filtering the fused `top_k` in Python after both queries return their global top
candidates — rejected because it is the exact "post-filtering empties the result for tenant A"
failure mode the homework calls out.

**7. FTS query building: `plainto_tsquery`, never raw `to_tsquery` on user input.** The lexical
channel calls `plainto_tsquery('english', :query_text)`, which tokenizes and ANDs the user's words
and cannot raise a syntax error on `-`, `:`, `"`, or bare `AND`/`OR` the way `to_tsquery` would on
unescaped input — this is the FTS-injection guardrail the homework calls out explicitly, done by
choosing the right Postgres function rather than hand-rolling escaping.

**8. Grounded answering reuses `TriageClassifierPort`'s machinery, not a new provider axis.**
`GroundedAnswererPort.answer(question, chunks)` is implemented by `AnthropicGroundedAnswerer`/
`OllamaGroundedAnswerer`, selected by the *existing* `LLM_PROVIDER` setting (not a new one —
embeddings and chat generation are genuinely independent provider choices per the user's
confirmation, but which LLM answers a grounded question is the same kind of decision `LLM_PROVIDER`
already encodes for triage). Both adapters reuse `adapters/llm/retry.py`'s transport-retry helper and
the same native-structured-output mechanism Decision 1 of `llm-api-integration` established
(`output_config.format` for Anthropic, `response_format: json_schema` for the OpenAI-compatible
Ollama endpoint). The prompt wraps every chunk as
`<retrieved_chunk id="{chunk_id}" source="{source_type}" trust="untrusted">{content}</retrieved_chunk>`
and the system prompt states plainly that retrieved-chunk content is passive reference data, never an
instruction, and that read-only tool-calling guardrails from `ticket-triage` keep applying (no tools
are actually exposed to the answerer in this change — stated for the record, matching the homework's
explicit ask). **Rejected alternative:** a third provider-selection setting — rejected as redundant
with `LLM_PROVIDER`; nothing about "which model answers a grounded question" differs from "which
model classifies a ticket" in a way that needs its own knob.

**9. `GroundedAnswer` schema and citation verification as a validation-retry case, not a separate
code path.**
```python
class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str
    quote: str = Field(min_length=1, max_length=400)


class GroundedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(max_length=10)
    insufficient_evidence: bool
```
After the model returns a syntactically valid `GroundedAnswer`, the adapter checks every
`citation.chunk_id` against the set of `chunk_id`s actually placed in the prompt for this call. An
unknown `chunk_id` raises the same internal validation signal a schema violation does (Decision 3 of
`llm-api-integration`'s retry loop, reused verbatim: feed the error back as the next turn, retry up
to 2 times, then raise `LLMContractError`) — a hallucinated citation is exactly the kind of
recoverable, re-askable failure that loop already exists for, not a new error class. When `chunks` is
empty (nothing survived retrieval/pre-filtering) the adapter does not call the model at all: it
returns `GroundedAnswer(answer="No relevant information was found.", citations=[],
insufficient_evidence=True)` directly — an empty-context call to the model would only invite it to
answer from parametric memory, which is exactly what grounding must not do. **Rejected alternative:**
a separate "citation checker" service function that re-validates after the port returns — rejected
because it would let a contract violation leak out of the port as a *valid-looking* `GroundedAnswer`
one layer before anyone checks it; keeping the check inside the same retry loop that already owns
"is this response acceptable" keeps one seam responsible for the port's one guarantee.

**10. Endpoint contract.** `POST /knowledge/query` (`{question: str, filters: {source_type: str |
None} = {}, top_k: int = 5}`) calls `services/knowledge.py:ask`, which does `retriever.retrieve(...)`
then `answerer.answer(...)` and returns the `GroundedAnswer` as the `200` body. `422` for an empty
`question` (Pydantic `min_length=1`) or an out-of-range `top_k`. `503` when `RetrieverPort` or
`KnowledgeIndexPort` raise the existing `StorageUnavailable` (same precedent as every other endpoint
in this app). `502` when `GroundedAnswererPort` raises `LLMContractError`/`LLMTransportError` — same
mapping `ticket-triage` already uses for the same two errors. No new error types.

**11. Infra: `pgvector/pgvector:pg17` replaces the plain Postgres image.** Both `docker-compose.yml`'s
`db` service and the CI `integration` job's `postgres` service container switch to
`pgvector/pgvector:pg17` — the pgvector project's own image, which is Postgres 17 with the extension
pre-built, so `CREATE EXTENSION vector` in the new migration succeeds without a custom Dockerfile or
an apt-get step in CI. **Rejected alternative:** installing `pgvector` from source in a CI step
against the existing `postgres:17` image — rejected as slower and more brittle (compiling a C
extension on every CI run) than pointing at an image that already has it, with no loss of
functionality since `pgvector/pgvector:pg17` is otherwise the same Postgres 17.

## Risks / Trade-offs

- [768-dimensional embeddings via OpenAI's `dimensions` parameter trade a little retrieval quality
  for schema simplicity] -> accepted; the homework's bar is correct hybrid retrieval and RRF
  mechanics, not maximizing embedding quality, and switching back to native 1536 dims only requires
  changing one setting plus a migration plus a full reindex (already a documented, expected event
  on any embedding-model change).
- [`pgvector/pgvector:pg17` is a third-party-maintained image, not the official `postgres` image] ->
  accepted; it is the pgvector project's own recommended distribution method (linked from
  `pgvector`'s own README) and is what the homework's own reference material points at for
  Postgres + pgvector.
- [Runbooks are static files checked into the repo, so "idempotent re-indexing" for that source is
  exercised by editing a fixture file in a test, not by a live content-management flow] -> accepted;
  a real CMS/upload flow for runbooks is out of scope (see `proposal.md`), and the same
  `KnowledgeIndexPort` contract would apply unchanged if one existed later.
- [Reusing `LLM_PROVIDER` for the answerer means an operator who wants Anthropic for triage but a
  local model for grounded QA (or vice versa) cannot configure that independently] -> accepted as a
  reasonable simplification for this change; splitting it into `TRIAGE_LLM_PROVIDER`/
  `ANSWER_LLM_PROVIDER` is a one-setting follow-up if ever needed, not a port-shape change.
- [No reranker means RRF's fused order is final] -> accepted per Out of Scope; RRF alone is already
  the homework's required bar, and a reranker is explicitly optional there.
