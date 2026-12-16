# AI Incident & Bug Triage

**Track:** 1. AI-First Web Service / SaaS Backend

## Purpose

A service that accepts bug reports and alerts from monitoring or a ticketing system, matches them
against logs, documentation, and the codebase, and suggests:

- a first-pass solution;
- tags;
- the responsible engineer.

## Architecture stack

| Component | Technology |
|---|---|
| Web API | FastAPI |
| Models and validation | Pydantic v2 |
| Database | PostgreSQL |
| ORM / database access | SQLAlchemy 2.0 + psycopg 3, migrations through Alembic |
| Queue broker (and later cache) | Redis |
| Queue processing | Dramatiq |
| ASGI server | Uvicorn |
| Settings / env config | pydantic-settings |
| App container | Docker (`Dockerfile`) |
| Local infrastructure | Docker Compose (PostgreSQL, Redis) |
| LLM provider | Anthropic (cloud, official SDK) or Ollama (local, OpenAI-compatible), selected by `LLM_PROVIDER` |
| Vector search / embeddings | PostgreSQL `pgvector` (HNSW, cosine) + full-text search (`tsvector`/GIN), fused with Reciprocal Rank Fusion; embeddings via Ollama (`nomic-embed-text`) or OpenAI, selected by `EMBEDDING_PROVIDER` |
| MCP server | TBD (week 4) |
| Evals / monitoring | TBD (evals week 4, monitoring week 5) |
| Dev tooling | pytest, ruff, mypy (strict), pre-commit |
| CI | GitHub Actions (`make check` plus a real-PostgreSQL integration job, on every pull request and push to `main`) |

## Project structure

```
src/app/
  main.py         FastAPI app: lifespan (fail-fast config), body-size middleware, exception handlers, routers
  api/            HTTP layer: FastAPI routers, one module per domain
  services/       business logic, independent of HTTP and storage
  models/         Pydantic v2 schemas: API contracts and domain entities
  db/             SQLAlchemy model, session, Alembic migrations
  adapters/       PostgreSQL repository (implements the port)
  core/           settings from environment variables
  ports.py        Protocols implemented by adapters
alembic.ini      Alembic config (migrations in src/app/db/migrations)
tests/            pytest tests (FastAPI TestClient)
tests/integration/  tests on real PostgreSQL (`make test-integration`)
requirements.txt      runtime dependencies
requirements-dev.txt  dev dependencies (pytest, httpx2, pre-commit; includes `-r requirements.txt`)
pyproject.toml        project metadata, pytest and mypy settings
.pre-commit-config.yaml  ruff, mypy and file checks from the official hook repos
Makefile              install / lint / typecheck / test / check commands
Dockerfile            container image for the app
docker-compose.yml    app + PostgreSQL + Redis for local development
.env.example          sample values for .env (Compose settings)
openspec/             specs and change proposals
context/              project docs for agents
.claude/, .agents/skills/  agent settings, rules, skills
.github/workflows/ci.yml  CI, two jobs: `check` (`make check`) and `integration` (real PostgreSQL via a service container)
.github/workflows/docker.yml  manual run: validates Compose and builds the Docker image
```

## Running locally

Requirements: Python 3.12+ and `make`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
make install     # install runtime and dev dependencies
make hooks       # install git hooks (pre-commit, pre-push)
docker compose up -d db   # PostgreSQL for the bug report endpoints
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
alembic upgrade head      # create the bug_reports table
python -m uvicorn app.main:app --app-dir src --reload
```

`DATABASE_URL` is required: the app refuses to start without it (see `.env.example` for the sample). The app does not load `.env`; export `DATABASE_URL` in your shell.

The API runs at <http://localhost:8000>:

- health check: <http://localhost:8000/health> returns `{"status": "ok"}`;
- `POST /bug-reports`: 202 for a new report, 200 for a duplicate (needs the migrated database);
- `GET /bug-reports/{id}`: read a stored report (needs the migrated database);
- `POST /bug-reports/{id}/triage` and `GET /bug-reports/{id}/triage/stream`: classify a stored
  report with an LLM adapter (sync and streaming); see "Triage (LLM classification)" below;
- `POST /knowledge/query`: a grounded, cited answer to a free-text question over indexed
  incidents and runbooks (needs the migrated database and an indexed knowledge base); see
  "Knowledge retrieval (hybrid RAG)" below;
- interactive API docs: <http://localhost:8000/docs>.

## Running with Docker Compose

`docker-compose.yml` runs the app together with PostgreSQL and Redis:

```bash
cp .env.example .env   # optional: change credentials or host ports
docker compose up --build
```

| Service | Address |
|---|---|
| app | <http://localhost:8000> (`APP_PORT`) |
| db (PostgreSQL 17) | `localhost:5432` (`POSTGRES_PORT`) |
| redis (Redis 7) | `localhost:6379` (`REDIS_PORT`) |

The app gets `DATABASE_URL` and `REDIS_URL` from Compose; `DATABASE_URL` is used for bug reports,
`REDIS_URL` is not used yet. Run the migration from the host as shown in "Running locally"
(`alembic upgrade head`; the image does not include `alembic.ini` yet).
Stop with `docker compose down`; add `-v` to also delete the database and Redis data.

To run only the app container:

```bash
docker build -t bug-triage .
docker run --rm -p 8000:8000 -e DATABASE_URL=<your PostgreSQL URL> bug-triage
```

## Triage (LLM classification)

`POST /bug-reports/{id}/triage` (sync) and `GET /bug-reports/{id}/triage/stream` (SSE) classify a
stored report with an LLM. Two adapters implement the same port; `LLM_PROVIDER` (`.env.example`)
picks which one the app wires up:

- `anthropic` (default) — the Anthropic Messages API, via `LLM_API_KEY`/`LLM_MODEL`/
  `LLM_TIMEOUT_SECONDS`;
- `ollama` — a local Ollama instance's OpenAI-compatible endpoint, via `OLLAMA_BASE_URL`/
  `OLLAMA_MODEL`.

As with `DATABASE_URL`, the app does not read `.env`: export the variables you need in your shell.

### Against Ollama (local, no API key)

Requirements: Ollama running locally, with the model pulled:

```bash
ollama serve                 # if it isn't already running
ollama pull qwen2.5:7b       # one-time; matches OLLAMA_MODEL's default
```

`OLLAMA_BASE_URL` and `OLLAMA_MODEL` already default to `http://localhost:11434/v1` and
`qwen2.5:7b` (see `.env.example`), so only `LLM_PROVIDER` needs to change:

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export LLM_PROVIDER=ollama
python -m uvicorn app.main:app --app-dir src --reload
```

Ingest a report to get a real `id`, then triage it (sync endpoint):

```bash
curl -s -X POST http://localhost:8000/bug-reports \
  -H "Content-Type: application/json" \
  -d '{
        "kind": "bug",
        "source": "sentry",
        "title": "Checkout fails with 500 on payment confirm",
        "description": "Users report a 500 error when confirming payment after adding a promo code.",
        "occurred_at": "2026-12-11T10:00:00Z"
      }'
# -> {"id":"<uuid>","status":"queued"}

curl -s -X POST http://localhost:8000/bug-reports/<uuid>/triage
```

Run against a real local Ollama (`qwen2.5:7b`), this returned:

```json
{"severity":"medium","category":"bug","summary":"500 error on payment confirm with promo code","suggested_actions":["Review promo code application logic","Check for missing promo_code in order data"],"confidence":0.85,"reasoning":"The error message indicates a KeyError for 'promo_code' ..."}
```

The streaming endpoint takes the same `id` (`-N` disables curl's output buffering so SSE frames
appear as they arrive):

```bash
curl -N -s --max-time 30 http://localhost:8000/bug-reports/<uuid>/triage/stream
```

which, for the same report, streamed:

```
event: done
data: {"kind":"done","result":{"severity":"medium","category":"bug", ...}}
```

(a run with tool calls also streams `tool_start`/`tool_result` events before the final `done`).

### Against the cloud adapter (Anthropic)

`LLM_PROVIDER=anthropic` is the default; it additionally needs a real `LLM_API_KEY`. Get one at
<https://console.anthropic.com/settings/keys> and set it alongside the other variables named in
`.env.example`:

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export LLM_PROVIDER=anthropic
export LLM_API_KEY=sk-ant-...
python -m uvicorn app.main:app --app-dir src --reload
```

The ingest/triage/stream requests are exactly the ones shown above for Ollama — only the
`LLM_PROVIDER` (and the key) differ, since both adapters implement the same port.

Run against the real Anthropic API (`claude-haiku-4-5`), this returned:

```json
{"severity":"critical","category":"bug","summary":"Checkout page returning 500 error when processing payments after recent deploy, affecting transaction completion.","suggested_actions":["Immediately page on-call engineer to investigate payment processing error","Check recent deploy changes to checkout/payment service","Review Sentry error logs for detailed exception traces and affected user count","Consider rollback if no quick fix identified","Contact payment provider to verify no API issues on their end"],"confidence":0.95,"reasoning":"This is a critical production issue affecting revenue-generating checkout functionality. Multiple duplicate reports in Sentry confirm widespread impact. The 500 error occurs consistently after a deploy, indicating a regression. Users cannot complete purchases, making this a high-priority bug requiring immediate attention. The fact that multiple similar reports exist in the recent queue reinforces the severity and reproducibility of the issue."}
```

### `make check` / `make test` need neither a real key nor a running Ollama

Every test in `tests/` runs against `FakeTriageClassifier` or a mocked SDK client (`tests/fakes.py`
and the adapter unit tests) — no real network call, no real `LLM_API_KEY`, no Ollama instance.
`make check PYTHON=.venv/bin/python` (lint, typecheck, the full pytest suite, the CRAP gate,
import-linter) passes with nothing of the above configured or running.

## Knowledge retrieval (hybrid RAG)

`POST /knowledge/query` answers a free-text question from this system's own knowledge: stored
`bug_reports` ("incidents") plus a small first-party runbook corpus (`docs/runbooks/*.md`). It
runs hybrid search (PostgreSQL full-text search + `pgvector` similarity, fused by Reciprocal Rank
Fusion), then an LLM adapter answers only from the retrieved chunks, with every claim citing a
`chunk_id` that was actually retrieved and an explicit `insufficient_evidence: true` when nothing
relevant was found. `EMBEDDING_PROVIDER` (`.env.example`) picks the embedding adapter — independent
of `LLM_PROVIDER`, which still picks the chat/answering adapter, same as for triage:

- `ollama` (default) — a local Ollama instance's embeddings endpoint, via `OLLAMA_BASE_URL`/
  `OLLAMA_EMBED_MODEL`;
- `openai` — the official OpenAI SDK, via `OPENAI_API_KEY`/`OPENAI_EMBED_MODEL`.

As with the other settings, the app does not read `.env`: export what you need in your shell.

### Indexing: `scripts/index_knowledge.py`

The indexer is a script, not an endpoint (see `design.md`'s Out of Scope): it chunks and
idempotently (re)indexes every stored `bug_reports` row plus every `*.md` file under
`KNOWLEDGE_RUNBOOKS_DIR` (`.env.example` default: `docs/runbooks`). Re-running it is a no-op for
unchanged documents (content-hashed per document), updates a changed document's chunks, and removes
chunks for a document no longer present in its source.

Requirements: the real Postgres database, migrated (`alembic upgrade head`, which also runs the
`pgvector`-enabling migration), and — for the `ollama` provider — Ollama running locally with the
embedding model pulled:

```bash
ollama pull nomic-embed-text   # one-time; matches OLLAMA_EMBED_MODEL's default
```

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export EMBEDDING_PROVIDER=ollama
python scripts/index_knowledge.py
```

(`KNOWLEDGE_RUNBOOKS_DIR` only needs setting if the runbooks live somewhere other than
`docs/runbooks`; for the `openai` provider export `OPENAI_API_KEY`/`OPENAI_EMBED_MODEL` instead.)

Run against a real local Ollama (`nomic-embed-text`) with the five runbooks plus the incidents
already stored, this printed:

```
Indexed 396 incident(s) and 5 runbook(s) using embedding_model='ollama:nomic-embed-text' in 0.1s.
```

(a from-scratch run over all 396+5 documents took ~16s; the 0.1s re-run above is the idempotency
fast path — every document's content hash already matched, so nothing was re-chunked or
re-embedded.)

### Querying, against a real embedding provider and a real LLM

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export LLM_PROVIDER=ollama
export EMBEDDING_PROVIDER=ollama
python -m uvicorn app.main:app --app-dir src --reload
```

```bash
curl -s -X POST http://localhost:8000/knowledge/query \
  -H "Content-Type: application/json" \
  -d '{
        "question": "We are seeing 503 Storage unavailable errors from /bug-reports under load. What is the likely cause and what should we check first?"
      }'
```

Run against the real Ollama embedding (`nomic-embed-text`) and chat (`qwen2.5:7b`) adapters, with
the real indexed runbooks, this returned:

```json
{"answer":"The likely cause of the 503 Storage unavailable errors from /bug-reports under load is postgreSQL connection-pool exhaustion. The symptoms include `OperationalError`/`InterfaceError`/`InternalError` raised from `PgReportRepository` and re-raised as `StorageUnavailable`, leading to a `503` response. The first thing to check is whether `SELECT count(*) FROM pg_stat_activity;` on the `DATABASE_URL` target is near or at Postgres's `max_connections`. This is based on the symptoms described in the runbook with the chunk id of 1e15d6c8-69e8-4d47-87d7-a969433236b9.","citations":[{"chunk_id":"1e15d6c8-69e8-4d47-87d7-a969433236b9","quote":"OperationalError"}],"insufficient_evidence":false}
```

A question with nothing relevant in the corpus (e.g. a baguette recipe) instead comes back
`insufficient_evidence: true` with empty `citations` — see
`openspec/changes/hybrid-rag/report.md` for that run, the incident-citing run, and the
prompt-injection guardrail demonstration (an indexed chunk containing an embedded "ignore
previous instructions" attempt, and the grounded answer that stayed on-contract instead of
obeying it).

### `make check` / `make test` need neither a real key, a running Ollama, nor a running PostgreSQL

As for triage: every test in `tests/` runs against fakes (`InMemoryKnowledgeIndexRepository`,
`FakeRetriever`, `FakeEmbeddingAdapter`, `FakeGroundedAnswerer` in `tests/fakes.py`) or a mocked SDK
client — no real network call, no real `DATABASE_URL`, `OLLAMA_*`, `OPENAI_API_KEY`, or `LLM_*`
value. Verified for this section: with every `DATABASE_URL`/`OLLAMA_*`/`LLM_*`/`EMBEDDING_*`
variable unset and nothing external running, `make check PYTHON=.venv/bin/python` (lint,
typecheck, the full pytest suite, the CRAP gate, import-linter) still passes.

## Development commands

| Command | What it does |
|---|---|
| `make install` | Install dependencies from `requirements-dev.txt` |
| `make hooks` | Install the git hooks |
| `make lint` | ruff check and ruff format (via pre-commit) |
| `make typecheck` | mypy in strict mode (via pre-commit) |
| `make test` | Run the unit tests (`integration` tests are deselected) |
| `make test-integration` | Run the `integration` tests against real PostgreSQL (start it with `docker compose up -d db` and set `DATABASE_URL`, see `.env.example`); to run a single file use `pytest -m integration <path>`, since a plain path is deselected by default |
| `make check` | Run all hooks including pytest; the same check CI runs |

The `Makefile` uses `.venv/bin/python` if it exists, otherwise `python3` from `PATH`. Override it
with `make test PYTHON=/path/to/python`.

## Roadmap (5 weeks)

1. **Week 1:** Skeleton, quality gates, agent instructions, and guardrails.
2. **Week 2:** MVP core and engineering quality — ingestion of bug reports/logs, validation, and
   storage; integration and unit tests for critical endpoints; architecture review and security
   audit (input validation, rate limiting, secret isolation).
3. **Week 3:** LLM API & RAG — cloud LLM integration with strict response schemas (structured
   outputs / JSON Schema); hybrid RAG over documents, tickets and logs (chunking, embeddings,
   vector search + reranking); stack trace summarization, auto-classification, duplicate
   detection.
4. **Week 4:** Agents, MCP & Evals — multi-step agent loop with tool calling; MCP server (access
   to tickets, database, third-party APIs; usable from the IDE / chat); eval dataset of 15–20
   test scenarios (deterministic checks + LLM-as-a-Judge) against prompt regressions.
5. **Week 5:** Production readiness — tracing and observability (OpenTelemetry, Langfuse or
   similar), caching of common requests, token budget limits, fallbacks between models, prompt
   injection protection, accuracy metrics, and release.
