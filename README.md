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
| LLM provider | TBD (week 3)  |
| Vector search / embeddings | TBD (week 3)  |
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
