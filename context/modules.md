# Modules

## Project structure

```
src/app/main.py          creates the FastAPI app: lifespan (fail-fast config), body-size middleware, exception handlers, routers
src/app/api/             HTTP layer: FastAPI routers, one module per domain (health, bug_reports) plus errors and body_limit
src/app/services/        business logic, independent of HTTP and storage
src/app/models/          Pydantic v2 schemas: API contracts and domain entities
src/app/db/              SQLAlchemy 2.0 declarative base, `bug_reports` ORM table, lazy engine/session factory, Alembic env and migrations
src/app/adapters/        implementations of ports (PostgreSQL repository)
src/app/core/            configuration from environment variables (pydantic-settings); `database_url` is a `SecretStr`
src/app/ports.py         Protocols implemented by adapters (ReportRepository) and the future AI seam (TriageClassifierPort)
src/app/models/triage.py DTOs for AI triage: `TicketMetadata`, `TriageCategory`, `TriageResult` (closed, typed; never free text)
scripts/crap.py          CRAP gate: radon CC + unit-test line coverage per function, fails above 10 (pre-push hook `crap`)
scripts/check_imports.py Architecture boundary gate: runs import-linter contracts from `pyproject.toml` (`make check-imports`, pre-commit hook `import-linter`)
tests/                   pytest tests (FastAPI TestClient + fakes; see the rows below)
alembic.ini              Alembic config at the repo root (`script_location = src/app/db/migrations`; URL comes from `DATABASE_URL`)
requirements.txt         runtime dependencies
requirements-dev.txt     dev dependencies (pytest, httpx2, hypothesis, radon, coverage, pre-commit, import-linter, detect-secrets); also includes `-r requirements.txt`
pyproject.toml           project metadata, pytest and mypy config, `[tool.ruff.lint]` (bandit-equivalent `S` rules, `S101` scoped to `tests/**`), `[tool.importlinter]` contracts
.pre-commit-config.yaml  all linters/checkers (ruff, mypy, pre-commit-hooks, pytest on push, import-linter, detect-secrets)
Makefile                 entry point for install / lint / typecheck / test / test-integration / crap / check / check-imports
Dockerfile               container image for the app (uvicorn on port 8000)
docker-compose.yml       app + PostgreSQL + Redis for local development (project name bug-triage)
.env.example             sample values for .env: Compose credentials, host ports and `DATABASE_URL`; the app does not read `.env` (export `DATABASE_URL` in the shell; Compose uses `.env` only for substitution)
.secrets.baseline        `detect-secrets` baseline (pre-commit hook "Detect secrets")
docs/adr/                Architecture Decision Records, e.g. `0001-architecture-and-ai-boundary.md`
docs/security/           `threat-model.md`
.github/workflows/ci.yml GitHub Actions: job `check` runs `make check`, job `integration` runs the real-PostgreSQL tests (service container); on every pull request and push to main
.github/workflows/docker.yml manual GitHub Actions run: validates Compose and builds the image
.claude/                 Claude Code settings, guardrail hooks, rules (rules/project.md) and skills
.agents/skills/          OpenSpec skills (linked from .claude/skills/)
openspec/                OpenSpec config, specs and change proposals
```

## Modules

| Module | Responsibility |
|---|---|
| `app.api.errors` | `validation_error_handler`: 422 with only `loc`, `msg`, `type` per error (never `input`, `ctx`, `url`) |
| `app.main` | Creates `app` with a `lifespan` that calls `get_settings()` (startup fails with a clear `RuntimeError` if `DATABASE_URL` is unset; no DB connection), adds `BodySizeLimitMiddleware`, registers the `StorageUnavailable` -> 503 handler, includes routers |
| `app.api.bug_reports` | `router`: `POST /bug-reports` (202 new / 200 duplicate, returns `BugReportAccepted`), `GET /bug-reports/{report_id}` (200 / 404, malformed UUID 422); `get_repository` dependency (session per request, always closed); `storage_unavailable_handler` (503, no content) |
| `app.api.body_limit` | `BodySizeLimitMiddleware`: pure ASGI, 413 above 256 KB by Content-Length or by counting streamed bytes, before the body is parsed |
| `app.services.ingest` | `ingest(repo, report)`: `repo.add`, then `repo.commit()` only for a new report; returns `(BugReportRead, created)` |
| `app.services.retrieval` | `get_report(repo, report_id)`: read-only lookup |
| `app.api.health` | `router` with `GET /health`, handled by `health()`, returns `HealthResponse` |
| `app.models.health` | `HealthResponse` schema: `status: Literal["ok"]` |
| `app.core.config` | `Settings` (pydantic-settings, required `database_url` from `DATABASE_URL`) and cached `get_settings()` |
| `app.models.bug_report` | Enums `Kind`, `Source`, `Status`; DTOs `BugReportCreate` (validated ingest body, rejects unknown fields and NUL characters in the five text fields), `BugReportRead` (`occurred_at` and `created_at` are timezone-aware) and `BugReportAccepted` (`id`, `status`) |
| `app.ports` | `ReportRepository` Protocol: `add()` (idempotent on `(source, external_id)`), `get()` and `commit()`; `StorageUnavailable` domain exception; `TriageClassifierPort` Protocol: `classify(ticket_text, metadata) -> TriageResult` (future AI triage seam; not called from production code yet) |
| `app.models.triage` | `TicketMetadata` (trusted structured fields: `source`, `kind`, `occurred_at`), `TriageCategory` enum, `TriageResult` (`category`, `confidence` 0..1, `priority`) |
| `app.db.base` | `Base` (SQLAlchemy `DeclarativeBase`) |
| `app.db.models` | `BugReportRow`: ORM table `bug_reports` (strings for kind/source/status, TIMESTAMPTZ timestamps, unique `(source, external_id)`, index on `created_at`); not imported outside `db/` and `adapters/` (except `tests/test_pg_repository.py`) |
| `app.db.session` | `get_engine()` and `get_session_factory()`: created lazily and cached, so importing needs no `DATABASE_URL` |
| `app.db.migrations` | Alembic `env.py` (offline and online, URL from settings) and `versions/0001_create_bug_reports.py` |
| `app.adapters.pg_repository` | `PgReportRepository(session)`: `ReportRepository` on PostgreSQL; `add()` uses `INSERT ... ON CONFLICT (source, external_id) DO NOTHING RETURNING`, then selects the existing row; `commit()` commits the session; connectivity errors (`OperationalError`, `InterfaceError`, `InternalError`) become `StorageUnavailable`, other DB errors propagate |
| `tests/test_health.py` | Test for `GET /health` |
| `tests/fakes.py` | `InMemoryReportRepository`, fake of `ReportRepository` for unit tests (`calls` records `add`/`commit` order); `FakeTriageClassifier`, fake of `TriageClassifierPort` (`calls` records `(ticket_text, metadata)`, returns a fixed or given `TriageResult`) |
| `tests/test_triage_port.py` | `FakeTriageClassifier` satisfies `TriageClassifierPort` and returns the expected `TriageResult` |
| `tests/test_settings_secrets.py` | Negative test for the settings secret-hygiene guardrail: `database_url` never appears in a validation error, `repr()`, `str()` or log line |
| `tests/test_bug_reports_api.py`, `tests/test_services.py`, `tests/test_pg_storage_errors.py` | Endpoint scenarios (TestClient + fake via `dependency_overrides`), service tests, and error translation in the Pg adapter |
| `tests/test_db_models.py`, `tests/test_pg_repository.py` | ORM metadata checks and repository results (type and fields, no SQL text) against a stub `Session` (no database) |
| `tests/test_get_repository.py` | `get_repository`: yields a `PgReportRepository` on the session and closes it after use, on `close()` and on a thrown error |
| `tests/conftest.py`, `tests/strategies.py`, `tests/test_properties.py` | Hypothesis profiles and strategies (valid `BugReportCreate` with arbitrary Unicode, NUL optional); unit properties on the in-memory fake and the API: JSON and ingest/get roundtrip, ingest idempotence, `f(f(x)) == f(x)` over POST then GET, field bounds 0..10^6 (accepted unchanged or `ValidationError`; API never 5xx, no echoed input) |
| `tests/test_nul_regression.py` | Pinned regression for the NUL gap found by Hypothesis (`description="\x00"`): each text field gives 422, nothing stored, no echoed input |
| `tests/test_body_limit.py` | `BodySizeLimitMiddleware` driven directly over ASGI: declared length at and over the limit, rejection before the app runs, unparsable length, streamed bytes, 413 response shape, default 256 KiB limit, non-HTTP pass-through |
| `tests/integration/test_properties_pg.py` | Roundtrip and `f(f(x)) == f(x)` properties on real PostgreSQL; the NUL-allowed variant expects 422 and nothing stored for a NUL, the roundtrip otherwise |
| `tests/integration/conftest.py`, `tests/integration/test_postgres.py` | `integration`-marked tests on real PostgreSQL in a temporary schema: POST/GET round trip, idempotency, concurrent duplicates, migration objects, NUL-in-title gap (500) |
| `tests/test_errors_and_lifespan.py` | 422 does not echo input; lifespan fails/succeeds depending on `DATABASE_URL` |
| `tests/test_config.py`, `tests/test_bug_report_models.py`, `tests/test_fakes.py` | Tests for settings, DTO limits and the fake repository |
