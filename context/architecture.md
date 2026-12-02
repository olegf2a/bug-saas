# Architecture

## Layers

- `api/`: HTTP layer (FastAPI routers).
- `services/`: business logic, independent of HTTP and storage (empty so far).
- `models/`: Pydantic v2 schemas.
- `db/`: SQLAlchemy ORM table, lazy engine/session factory, Alembic migrations (`alembic.ini` at the root; run `alembic upgrade head` with `DATABASE_URL` set).
- `adapters/`: port implementations (`PgReportRepository`); with `db/` the only code that sees ORM classes. Direction: `services` -> `ports` <- `adapters` -> `db`. The repository takes a `Session` and does not commit; the caller owns the transaction.

## Current data flow

`GET /health` -> `app.api.health.health` -> `HealthResponse(status="ok")`.

## Planned (not implemented)

- Request handlers validate, insert into PostgreSQL (`status=queued`), enqueue the report `id`, and return `202`.
- PostgreSQL is the only store of reports (SQLAlchemy 2.0 + psycopg 3, Alembic).
- Redis is the Dramatiq broker only; it never holds report data.
- Dramatiq workers group reports deterministically (fingerprint, canonical/duplicate) and do slow and AI work; a sweeper re-enqueues stale `queued` reports.
- Planned layers still missing: `workers`; wiring of `adapters` into services and routes.
- Full design and contracts: `openspec/changes/add-core-module/` (specs land in `openspec/specs/` on archive).
- LLM provider, vector search, and MCP server are TBD (see the roadmap in `README.md`).

## Runtime and infrastructure

- `Dockerfile`: Python 3.12 image running Uvicorn on port 8000 as a non-root user.
- `docker-compose.yml` (project `bug-triage`): app + PostgreSQL 17 + Redis 7, configured via `.env` (see `.env.example`). The app receives `DATABASE_URL` and `REDIS_URL` but does not use them yet.
- `.github/workflows/ci.yml`: runs `make check` on every pull request and push to `main`.
- `.github/workflows/docker.yml`: manual run that validates Compose and builds the image.
