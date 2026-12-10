# Architecture

## Layers

- `api/`: HTTP layer (FastAPI routers). `api.bug_reports.get_repository` is the composition root: it wires `PgReportRepository` on a `db.session` session; `main` only registers middleware, handlers and routers.
- `services/`: business logic (`ingest`, `retrieval`), depends only on the `ReportRepository` port; no FastAPI or SQLAlchemy.
- `models/`: Pydantic v2 schemas.
- `db/`: PostgreSQL is the only store of reports (SQLAlchemy 2.0 + psycopg 3, Alembic): SQLAlchemy ORM table, lazy engine/session factory, Alembic migrations (`alembic.ini` at the root; run `alembic upgrade head` with `DATABASE_URL` set).
- `adapters/`: port implementations (`PgReportRepository`); with `db/` the only code that sees ORM classes (tests excepted). Direction: `services` -> `ports` <- `adapters` -> `db`. The repository takes a `Session`; it never commits by itself, the ingest service calls `repo.commit()` through the port before the response. `PgReportRepository` raises `StorageUnavailable` on driver errors; the API maps it to 503.
- This layering is now enforced, not just documented: `[tool.importlinter]` in `pyproject.toml` defines two `forbidden` contracts (`app.services` must not reach `app.adapters`, `app.db`, `app.api` or the FastAPI/SQLAlchemy/psycopg/Alembic frameworks; `app.ports` must not reach inward into `app.services`, `app.adapters`, `app.db` or `app.api`), run by `scripts/check_imports.py` via `make check-imports` (also part of `make check`) and the pre-commit hook `import-linter`.
- `Settings.database_url` (`app.core.config`) is a `pydantic.SecretStr`, not `str`, with `model_config = SettingsConfigDict(hide_input_in_errors=True)`: the credential never appears in a validation error, `repr()`, `str()` or a log line. Code that needs the raw value calls `.get_secret_value()` at the point of use (`app.db.session.get_engine`, `app.db.migrations.env`'s offline/online runners) — it never flows further than `create_engine`/`context.configure`.

## Current data flow

- `GET /health` -> `app.api.health.health` -> `HealthResponse(status="ok")`.
- `POST /bug-reports`: `BodySizeLimitMiddleware` (413 over 256 KB, before parsing; order: ServerErrorMiddleware > BodySizeLimitMiddleware > ExceptionMiddleware > router) -> body validated as `BugReportCreate` (422 without the submitted input: `errors.validation_error_handler` keeps only loc, msg, type) -> `ingest` (`add`, then `commit` if new) -> 202 (new) or 200 (duplicate) with `{id, status}`; `StorageUnavailable` -> 503. Reports stay `queued`; nothing is enqueued yet.
- Startup: the `lifespan` in `app.main` calls `get_settings()`, so a missing `DATABASE_URL` aborts startup; no database connection is made (the engine is created lazily).
- `GET /bug-reports/{report_id}` -> `get_report` -> 200, 404 if missing, 422 if not a UUID.
- `get_repository` builds a `PgReportRepository` on a session from the lazy factory per request and closes it (rollback of anything uncommitted); tests override it with the fake.

## Planned (not implemented)

- After the insert, enqueue the report `id` (slice 2).
- Redis is the Dramatiq broker only; it never holds report data.
- Dramatiq workers group reports deterministically (fingerprint, canonical/duplicate) and do slow and AI work; a sweeper re-enqueues stale `queued` reports.
- Planned layers still missing: `workers`.
- Contracts of what is implemented: `openspec/specs/` (`bug-ingestion`, `bug-report-retrieval`). Full target design: `openspec/changes/archive/2026-12-02-add-core-module/design.md`. Queue, worker and grouping are specified in the open changes `add-report-processing` and `add-error-grouping`.
- LLM provider, vector search, and MCP server are TBD (see the roadmap in `README.md`). `app.ports.TriageClassifierPort` (`classify(ticket_text, metadata) -> TriageResult`) now exists as the seam for this future AI/LLM triage module (Week 3), alongside `ReportRepository`; nothing in production code calls it yet, only `tests/test_triage_port.py` exercises the stub `tests.fakes.FakeTriageClassifier`. ADR: `docs/adr/0001-architecture-and-ai-boundary.md`; threat model: `docs/security/threat-model.md`.

## Runtime and infrastructure

- `Dockerfile`: Python 3.12 image running Uvicorn on port 8000 as a non-root user.
- `docker-compose.yml` (project `bug-triage`): app + PostgreSQL 17 + Redis 7, configured via `.env` (see `.env.example`). The app receives `DATABASE_URL` and `REDIS_URL`; it uses `DATABASE_URL`, `REDIS_URL` is not used yet.
- `.github/workflows/ci.yml`: job `check` runs `make check`; job `integration` runs `alembic upgrade head` and `make test-integration` against a `postgres:17` service container (every pull request and push to `main`).
- `.github/workflows/docker.yml`: manual run that validates Compose and builds the image.
