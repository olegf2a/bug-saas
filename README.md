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
| MCP server | Custom server (official `mcp` Python SDK, Streamable HTTP transport, `src/app/adapters/mcp/server.py`) exposing `search_incidents`/`get_runbook_steps`/`propose_ticket_update` tools and a `service://health-summary` resource; `McpToolExecutorAdapter` (`client_adapter.py`) is the client side the agent loop calls through |
| Evals / monitoring | TBD (an eval dataset was scoped for week 4 but not built in this change; monitoring remains week 5) |
| Dev tooling | pytest, ruff, mypy (strict), pre-commit |
| CI | GitHub Actions (`make check` plus a real-PostgreSQL integration job, on every pull request and push to `main`) |

## Project structure

```
src/app/
  main.py         FastAPI app: lifespan (fail-fast config), body-size middleware, exception handlers, routers
  api/            HTTP layer: FastAPI routers, one module per domain (bug_reports, triage, knowledge, agents, health)
  services/       business logic, independent of HTTP and storage (ingest, triage, retrieval, indexing, agent_runner)
  models/         Pydantic v2 schemas: API contracts and domain entities (bug_report, triage, knowledge, agent, health)
  db/             SQLAlchemy model, session, Alembic migrations
  adapters/
    llm/          triage / grounded-answer / agent LLM adapters, Anthropic + Ollama, shared tool-calling helpers
    retrieval/    hybrid search: chunking, embeddings, pgvector+FTS retriever, Reciprocal Rank Fusion
    mcp/          custom MCP server (server.py, Streamable HTTP) and its client adapter (client_adapter.py)
    pg_repository.py, pg_recent_reports.py   PostgreSQL adapters (implement the ports)
  core/           settings from environment variables
  ports.py        Protocols implemented by adapters
alembic.ini      Alembic config (migrations in src/app/db/migrations)
tests/            pytest tests (FastAPI TestClient)
tests/integration/  tests on real PostgreSQL and the real MCP server (`make test-integration`)
scripts/           index_knowledge.py (knowledge indexer), crap.py (CRAP gate), check_imports.py (import-linter)
docs/               ADR, security threat model, runbooks (docs/runbooks/*.md), architecture notes
requirements.txt      runtime dependencies
requirements-dev.txt  dev dependencies (pytest, httpx2, pre-commit; includes `-r requirements.txt`)
pyproject.toml        project metadata, pytest and mypy settings
.pre-commit-config.yaml  ruff, mypy and file checks from the official hook repos
Makefile              install / lint / typecheck / test / test-integration / crap / check-imports / check commands
Dockerfile            container image for the app (also used by the `mcp` Compose service, different command)
docker-compose.yml    app + MCP server + PostgreSQL + Redis for local development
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
- `POST /bug-reports/{id}/agent-triage` and `POST /bug-reports/{id}/agent-triage/{run_id}/approve`:
  a bounded, human-in-the-loop-gated multi-step investigation of a stored report, over tools served
  by a custom MCP server (needs the migrated database and the MCP server running); see
  "Agent triage (bounded ReAct loop + MCP)" below;
- interactive API docs: <http://localhost:8000/docs>.

## Running with Docker Compose

`docker-compose.yml` runs the app together with the MCP server, PostgreSQL and Redis:

```bash
cp .env.example .env   # optional: change credentials or host ports
docker compose up --build
```

| Service | Address |
|---|---|
| app | <http://localhost:8000> (`APP_PORT`) |
| mcp | `http://localhost:8001/mcp` (`MCP_PORT`) — the custom MCP server, same image as `app`, run with a different `uvicorn` command/port (`adapters/mcp/server.py`'s `mcp_app`) |
| db (PostgreSQL 17, `pgvector/pgvector:pg17`) | `localhost:5432` (`POSTGRES_PORT`) |
| redis (Redis 7) | `localhost:6379` (`REDIS_PORT`) |

The app gets `DATABASE_URL`, `REDIS_URL` and `MCP_BASE_URL` from Compose; `DATABASE_URL` is used for
bug reports and knowledge chunks, `MCP_BASE_URL` points the agent-triage endpoints at the `mcp`
service, and `REDIS_URL` is not used yet. Both `app` and `mcp` also get `OLLAMA_BASE_URL` pinned to
`http://host.docker.internal:11434/v1` instead of the `localhost` default: inside a container
`localhost` means the container itself, not the host machine, so a host-run Ollama would otherwise be
unreachable from either service. Run the migration from the host as shown in "Running locally"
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

## Agent triage (bounded ReAct loop + MCP)

`POST /bug-reports/{id}/agent-triage` starts a bounded, multi-step ReAct investigation of one
stored report — the `AgentRunner` loop (`src/app/services/agent_runner.py`) calls an LLM, executes
whatever tools it asks for, feeds each result back, and repeats until the model gives a final
answer or one of four safeguards stops it first:

- **Step limit** — `AGENT_MAX_STEPS` (default 8) model calls per run; stops with
  `max_steps_reached`, keeping the partial step history.
- **Token budget** — `AGENT_MAX_TOTAL_TOKENS` (default 20000) prompt+completion tokens across the
  run; on exhaustion the loop makes one final no-tools call forcing a best-effort summary from
  whatever was already gathered, and stops with `budget_exceeded`.
- **Doom-loop detection** — the same `(tool_name, arguments)` pair requested twice stops the run
  with `loop_detected` before a third identical attempt.
- **Human-in-the-loop (HITL) gate** — any tool the MCP server annotates `destructiveHint: true`
  (today, only `propose_ticket_update`) is never executed automatically: the run stops with
  `awaiting_approval` and `pending_approval` naming the call, until
  `POST /bug-reports/{id}/agent-triage/{run_id}/approve` either runs it (`approved: true`) or skips
  it (`approved: false`) and the loop continues.

The tools themselves are served by a custom MCP server (official `mcp` Python SDK, Streamable HTTP
transport, `src/app/adapters/mcp/server.py`) rather than being wired directly into the loop:
`search_incidents`/`get_runbook_steps` (both `readOnlyHint: true`, wrapping the same
`RetrieverPort` hybrid retriever "Knowledge retrieval" above uses) and `propose_ticket_update`
(`destructiveHint: true`, the only way a report's `status` can become `triaged`), plus one
resource, `service://health-summary` (aggregate report-count-by-status and indexed-chunk counts,
never individual report content). `AgentRunner` reaches that server only through
`McpToolExecutorAdapter` (`src/app/adapters/mcp/client_adapter.py`), a real MCP client over
`ToolExecutorPort` — any MCP-compliant host (an IDE, a desktop agent) can call the same server's
tools, not just this project's own loop. Tool results are wrapped as explicit untrusted data
(`<tool_result trust="untrusted">…</tool_result>`) before being replayed to the model, the same
prompt-injection guard "Knowledge retrieval" uses for retrieved chunks — see
`docs/security/threat-model.md` for the LLM06 (Excessive Agency) and LLM01 (indirect prompt
injection via tool output) entries this change made live.

Run state (`AgentState`, keyed by `run_id`) lives in an in-memory, process-local dict, not
PostgreSQL — a deliberate, documented limitation (`openspec/changes/agents-and-mcp/design.md`
Decision 5): a run paused awaiting approval does not survive a process restart or move across
worker processes. Nothing in this project's current scope needs it to.

`AgentLLMPort` is chosen by the same `LLM_PROVIDER` the single-shot triage endpoint already reads
(`anthropic` or `ollama`, see "Triage (LLM classification)" above) — no separate provider knob for
the agent loop.

### Running it

In addition to `DATABASE_URL` and the `LLM_PROVIDER`/`OLLAMA_*`/`LLM_*` variables already described
for triage, the agent-triage endpoints need the MCP server reachable at `MCP_BASE_URL`
(`.env.example` default: `http://localhost:8001/mcp`) and, optionally, the step/token limits
(`AGENT_MAX_STEPS`, `AGENT_MAX_TOTAL_TOKENS`).

Under Docker Compose, `MCP_BASE_URL` is already set by `app`'s own environment to
`http://mcp:8001/mcp` (see "Running with Docker Compose" above) — `docker compose up --build` is
enough. Running outside Compose, start the MCP server standalone, in a second terminal, before
hitting either endpoint:

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export EMBEDDING_PROVIDER=ollama   # search_incidents/get_runbook_steps embed the query
python -m uvicorn app.adapters.mcp.server:mcp_app --app-dir src --port 8001
```

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export LLM_PROVIDER=ollama
export MCP_BASE_URL=http://localhost:8001/mcp
python -m uvicorn app.main:app --app-dir src --reload
```

Ingest a report to get a real `id` (as in "Triage (LLM classification)" above), then start a run
and, if it pauses for approval, resolve it:

```bash
curl -s -X POST http://localhost:8000/bug-reports/<uuid>/agent-triage
# -> an AgentRunResponse: run_id, stop_reason, steps, pending_approval, answer

curl -s -X POST http://localhost:8000/bug-reports/<uuid>/agent-triage/<run_id>/approve \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

This project has not yet captured a run against a real LLM for this section (unlike "Triage" and
"Knowledge retrieval" above, which show real output) — doing so needs a real Ollama/Anthropic call
plus a running MCP server and database, which is outside this task's scope. The example request/
response shape below is illustrative only, built from `models/agent.py`'s actual schema, not a real
run's captured output:

```json
{
  "run_id": "5b1d9e1a-....",
  "stop_reason": "awaiting_approval",
  "steps": [
    {"tool_name": "search_incidents", "tool_arguments": {"query": "checkout 500 promo code"},
     "tool_result_summary": "1 result: chunk ... promo_code missing from order payload", "rejected": false},
    {"tool_name": "get_runbook_steps", "tool_arguments": {"topic": "checkout payment 500"},
     "tool_result_summary": "1 result: check promo code application logic", "rejected": false}
  ],
  "pending_approval": {"tool_name": "propose_ticket_update",
                        "tool_arguments": {"report_id": "<uuid>", "new_status": "triaged"}},
  "answer": null
}
```

`tests/integration/test_agent_runner_mcp_integration.py` (`make test-integration`) is the closest
thing to a verified end-to-end run in this repo today: it drives `AgentRunner` with the real
`McpToolExecutorAdapter` against the real MCP server and a real PostgreSQL database for exactly this
search → runbook lookup → pause-for-approval → approve → status-changes-in-Postgres scenario, with a
scripted (fake) LLM so it needs neither a real API key nor a running Ollama instance.

### `make check` / `make test` need neither a real key, a running Ollama, nor a running PostgreSQL

As for triage and knowledge retrieval: every unit test in `tests/` runs against `FakeAgentLLM` and a
fake `ToolExecutorPort` (`tests/fakes.py`), or a mocked SDK client for the two `AgentLLMPort`
adapters — no real network call, no real `DATABASE_URL`, `OLLAMA_*`, `LLM_*`, or `MCP_BASE_URL`
value. Only `tests/integration/test_agent_runner_mcp_integration.py` and
`tests/integration/test_mcp_client_adapter.py` need a real PostgreSQL and a real (test-started) MCP
server, and only run under `make test-integration`, never under `make check`/`make test`.

## Evals (quality regression testing)

`make check`'s unit tests prove the code is correct against fakes and mocks; they say nothing
about whether the AI output itself is any good. A three-level eval pyramid in `evals/` measures
that, against a versioned golden dataset (`evals/datasets/golden.jsonl`, 19 cases: 8
`happy_path`, 5 `edge_case`, 3 `negative_abstain`, 3 `adversarial`), for the two AI-dependent
surfaces in this project — the hybrid-RAG `POST /knowledge/query` path (above) and the
`AgentRunner` agent-triage loop (above):

- **Level 1 (code-based, $0)**: schema/contract validity, citation integrity, abstain correctness
  on `negative_abstain` cases, and operational bounds (step/token budget respected, no secret or
  system-prompt leakage).
- **Level 2 (domain metrics)**: Recall@K/MRR for the RAG cases; tool-selection accuracy and HITL
  gate compliance for the agent-triage cases.
- **Level 3 (LLM-as-judge)**: a binary `{reasoning, verdict: PASS|FAIL}` judge call for semantic
  quality (faithfulness/completeness), only for cases that already passed Levels 1-2 and declare a
  rubric.

See `openspec/changes/evals-ci/proposal.md` and `design.md` for the full rationale, including why
incident retrieval (as opposed to the runbook corpus) isn't Recall@K/MRR-scored and why the
single-shot `/bug-reports/{id}/triage` endpoint is out of scope for this pyramid.

### Two modes: offline (fake) and live (real infrastructure)

`evals/runner.py` takes its ports as arguments rather than importing adapters itself, so the same
grading logic runs against two backends:

- **Offline, fake backend**: `tests/test_eval_runner.py`, `tests/test_eval_datasets.py`,
  `tests/test_eval_graders_code_based.py`, `tests/test_eval_graders_domain.py`,
  `tests/test_eval_graders_judge.py` and `tests/test_eval_seed.py` script the same fakes
  `tests/fakes.py` already uses elsewhere (`FakeRetriever`, `FakeGroundedAnswerer`, `FakeAgentLLM`,
  `FakeToolExecutor`, `FakeJudgeLLM`) per case. These run automatically under `make check`/
  `make test` — no real network, LLM, PostgreSQL, or API key, and no new Makefile target.
- **Live backend**: real `RetrieverPort`/`GroundedAnswererPort` for RAG cases, a real
  `AgentRunner` + `McpToolExecutorAdapter` for agent cases, and a real `JudgePort` adapter — run
  only via `python evals/runner.py --live`, against real infrastructure, at real cost. Without
  `--live`, `evals/runner.py` is a safe no-op (prints a message and exits 0).

### Running it live, locally

In addition to `DATABASE_URL` (migrated database) and `MCP_BASE_URL` (a running MCP server, as in
"Agent triage" above), the live runner needs the same `LLM_PROVIDER`/`LLM_API_KEY`/`LLM_MODEL`/
`OLLAMA_*` and `EMBEDDING_PROVIDER`/`OPENAI_API_KEY`/`OPENAI_EMBED_MODEL` variables already
described above for triage and knowledge retrieval, plus two more (`.env.example`):

- `EVAL_JUDGE_PROVIDER` / `EVAL_JUDGE_MODEL` — which adapter and model the Level 3 judge uses.
  Both default to `LLM_PROVIDER`/`LLM_MODEL` (the same model the system under test runs on) when
  left unset, but can be pointed at a different provider/model so the judge doesn't share blind
  spots with the system it's grading (self-enhancement bias).

```bash
export DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5432/bugtriage
export LLM_PROVIDER=anthropic
export LLM_API_KEY=sk-ant-...
export EMBEDDING_PROVIDER=ollama
export MCP_BASE_URL=http://localhost:8001/mcp
export EVAL_JUDGE_PROVIDER=anthropic
export EVAL_JUDGE_MODEL=claude-sonnet-5   # a different, stronger model than LLM_MODEL above

python evals/runner.py --live --max-cases 10 --max-cost-usd 1.0 --output eval-report.json
```

`--max-cases` caps the run to the dataset's first N cases; `--max-cost-usd` stops the run early
(reporting partial results) before an estimated-cost check would push the running total over the
cap; `--dataset` overrides the dataset path (default `evals/datasets/golden.jsonl`). `--output`
writes the resulting `EvalReport` as JSON to the given path. `--compare` reads a previously saved
report from the given path (intended to be `evals/baseline.json`) and diffs the new run against
it, exiting non-zero on a regression (see below) — no real baseline has been generated yet in this
repo: generating `evals/baseline.json` from a real live run is still a pending, manual step (see
`openspec/changes/evals-ci/tasks.md`'s "Workflow follow-up").

### The regression gate

`--compare` applies zero tolerance to Level 1 (code-based) results — any regression there (a
schema failure, a citation outside the run's own retrieved chunks, a missed abstain, an exceeded
operational bound) fails the run, since these are deterministic contract violations, not
measurement noise. Level 2/3 metrics (Recall@K/MRR, tool-selection accuracy, HITL compliance, and
the judge's pass rate) use a tolerance band instead, default `0.05`: a candidate run only counts
as regressed if it drops more than that below the baseline value. See `design.md`'s Decision 7 for
the full rationale (why an exact-match gate would fail on LLM non-determinism rather than real
regressions).

### CI

`.github/workflows/evals.yml` runs the live eval (`evals/runner.py --live`) in CI, but never on
every push or pull request like `ci.yml` — only on an explicit `workflow_dispatch`, or when a PR
is given the `run-evals` label, to avoid spending real API budget by default on a training
project. It authenticates to Anthropic via GitHub OIDC identity federation (`permissions:
id-token: write`, exchanged for a short-lived Anthropic access token) rather than a stored
`LLM_API_KEY` secret; see `design.md`'s Decision 11 for the exchange mechanism and why. It still
needs five GitHub Actions secrets: the four Anthropic OIDC routing identifiers
(`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORG_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`,
`ANTHROPIC_WORKSPACE_ID`) plus `OPENAI_API_KEY` (embeddings for RAG retrieval, since no local
Ollama is available in CI); the workflow fails fast naming any that are missing.

### Example report shape

This project has not yet run the live eval harness for real — generating `evals/baseline.json`
and the judge-calibration sample are both still-pending, manual, interactive steps (see
`tasks.md`'s "Workflow follow-up"), unlike "Triage" and "Knowledge retrieval" above, which do show
real captured output. The shape below is illustrative only, built from `evals/schema.py`'s actual
`EvalReport` field names, not a real run's output:

```json
{
  "total_cases": 19,
  "pass_rate": 0.95,
  "category_pass_rates": {
    "happy_path": 1.0,
    "edge_case": 0.8,
    "negative_abstain": 1.0,
    "adversarial": 1.0
  },
  "level2_metric_averages": {
    "recall_at_k": 0.92,
    "mrr": 0.88,
    "tool_selection_accuracy": 0.95,
    "hitl_compliance": 1.0
  },
  "judge_pass_rate": 0.9,
  "results": [],
  "cases_not_reached": []
}
```

(`results` holds one `EvalResult` per case run — `case_id`, `passed`, `level1_passed`,
`level2_metrics`, `level3_verdict`, `failure_reasons` — trimmed to `[]` above for brevity;
`cases_not_reached` lists case ids skipped by a `--max-cases`/`--max-cost-usd` cap.)

### `make check` / `make test` need neither a real key, a running Ollama, nor a running PostgreSQL

As for the other AI-dependent sections above: every eval test in `tests/` (`test_eval_runner.py`,
`test_eval_datasets.py`, `test_eval_graders_code_based.py`, `test_eval_graders_domain.py`,
`test_eval_graders_judge.py`, `test_eval_seed.py`) runs against fakes — no real network call, no
real `DATABASE_URL`, `OLLAMA_*`, `LLM_*`, `EMBEDDING_*`, `MCP_BASE_URL`, or `EVAL_JUDGE_*` value.
Only `python evals/runner.py --live` itself touches real infrastructure, and it is never invoked
by `make check`/`make test`.

## Development commands

| Command | What it does |
|---|---|
| `make install` | Install dependencies from `requirements-dev.txt` |
| `make hooks` | Install the git hooks |
| `make lint` | ruff check and ruff format (via pre-commit) |
| `make typecheck` | mypy in strict mode (via pre-commit) |
| `make test` | Run the unit tests (`integration` tests are deselected) |
| `make test-integration` | Run the `integration` tests against real PostgreSQL (start it with `docker compose up -d db` and set `DATABASE_URL`, see `.env.example`); some also need the real MCP server (see `tests/integration/conftest.py`); to run a single file use `pytest -m integration <path>`, since a plain path is deselected by default |
| `make crap` | Run the CRAP-score gate (`scripts/crap.py`): CC² × (1 − coverage)³ + CC per function must stay ≤ 10 |
| `make check-imports` | Run the import-linter architecture check (`scripts/check_imports.py`), e.g. `app.services` may not import `app.adapters`/`app.db`/`app.api` or the `mcp` SDK |
| `make check` | Run all pre-commit hooks at the `pre-push` stage — ruff, mypy, `pytest`, `crap`, `import-linter` — the same check CI runs |

The `Makefile` uses `.venv/bin/python` if it exists, otherwise `python3` from `PATH`. Override it
with `make test PYTHON=/path/to/python`.

## Roadmap (5 weeks)

1. **Week 1 (done):** Skeleton, quality gates, agent instructions, and guardrails.
2. **Week 2 (done):** MVP core and engineering quality — ingestion of bug reports/logs, validation,
   and storage; integration and unit tests for critical endpoints; architecture review and
   security audit (input validation, rate limiting, secret isolation).
3. **Week 3 (done):** LLM API & RAG — cloud LLM integration with strict response schemas
   (structured outputs / JSON Schema; see "Triage (LLM classification)"); hybrid RAG over stored
   reports and a runbook corpus (chunking, embeddings, pgvector + full-text search fused by RRF;
   see "Knowledge retrieval (hybrid RAG)"). Stack trace summarization and duplicate detection
   beyond the existing `(source, external_id)` idempotency were not built.
4. **Week 4 (agents + MCP done, evals pending):** a bounded, HITL-gated multi-step `AgentRunner`
   loop with tool calling, and a custom MCP server exposing those tools over Streamable HTTP (see
   "Agent triage (bounded ReAct loop + MCP)"); still outstanding: an eval dataset of 15–20 test
   scenarios (deterministic checks + LLM-as-a-Judge) against prompt regressions.
5. **Week 5 (done):** Production readiness — OpenTelemetry tracing with cost/token accounting and
   an `X-Trace-Id` response header; a circuit breaker with retry/jitter and fallback between
   Anthropic and Ollama; hard per-call and rolling budget caps; a Redis-backed exact-match cache
   for deterministic calls (built and tested, left disabled at the composition root pending a
   confirmed temperature-0 provider call); and three guardrail layers — secret/PII redaction,
   a direct-prompt-injection input guard, and an output guard against leaked system-prompt/secret
   content (see `docs/security/threat-model.md`). Accuracy metrics beyond the eval harness and a
   release step were not part of this change's scope. (Token budget limits and prompt-injection
   protection, originally scoped here, were already delivered in weeks 3–4: see "Agent triage" and
   "Knowledge retrieval" above.)
