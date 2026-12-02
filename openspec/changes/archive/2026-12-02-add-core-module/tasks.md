# Tasks

Work on branch `feature/core-module`. The specs and `design.md` describe the full target. Work is
delivered in slices; this file tracks the active slice first. Tests land with the code they cover;
`make check` must pass at the end of every group.

## Slice 1: first working module (ingest, store, read)

Implements a strict subset of `bug-ingestion` and `bug-report-retrieval`:
`POST /bug-reports` (validate, store in PostgreSQL, `202`, `status=queued`, idempotency, limits,
`503`) and `GET /bug-reports/{id}`.

Deferred to later slices (no code for them in slice 1): enqueueing after the insert (stored
reports simply stay `queued`), `fingerprint`, `duplicate_of`, `occurrences`, the `processed` and
`failed` statuses, `error_code`, the worker and the sweeper. No Redis, Dramatiq or LLM dependency
is added; ORM classes are not imported outside `db/` and `adapters/`.

### 1. Contracts, configuration, ports

- [x] 1.1 Add SQLAlchemy 2.0, psycopg 3, Alembic and pydantic-settings to `requirements.txt` and to `additional_dependencies` of the `mypy` and `pytest` hooks; verify `make check` passes
- [x] 1.2 Add `core/config.py` (`DATABASE_URL`) and the sample value in `.env.example`; verify a unit test that the setting loads and that a missing `DATABASE_URL` fails
- [x] 1.3 Add DTOs and enums in `models/` (`BugReportCreate`, `BugReportRead`, `Kind`, `Source`, `Status`) with the limits from `bug-ingestion`; verify unit tests for each limit (201-char title, 20,001-char description, 50,001-char stack trace, unknown source, client-supplied `id`)
- [x] 1.4 Add `ports.py` (`ReportRepository`) and an in-memory fake in `tests/fakes.py`; verify `make check` (mypy strict) passes

### 2. Database

- [x] 2.1 Add `db/` engine, session factory and the `bug_reports` ORM table (without `fingerprint`, `duplicate_of`, `error_code`); verify the model imports and `make check` passes
- [x] 2.2 Add Alembic setup and the first migration with the `(source, external_id)` unique constraint and a `created_at` index; verify `alembic upgrade head --sql` emits the table, the constraint and the index
- [x] 2.3 Implement `adapters/pg_repository.py` (insert with conflict handling, get by id); verify unit tests with a stubbed session for insert, duplicate and not-found

### 3. Service and endpoints

- [x] 3.1 Implement the ingest service (insert, return the existing id on conflict, no duplicate rows) and the retrieval service; verify unit tests with the fake for `202`, `200` duplicate, no `external_id`, and not found
- [x] 3.2 Add the `POST /bug-reports` and `GET /bug-reports/{id}` routers with `413`/`422`/`404`/`503` mapping and the body-size limit, and register them in `main.py`; verify `TestClient` tests for every scenario in the two specs and that logs contain no report text

### 4. Integration tests, CI, documentation

- [x] 4.1 Add the `integration` pytest marker (deselected by default so `make check` needs no database), a skip when `DATABASE_URL` is unset, and `make test-integration`; verify `make check` still passes with no database
- [x] 4.2 Write integration tests against real PostgreSQL: POST then GET, repeated `(source, external_id)` returns `200`, concurrent duplicate POSTs create one row, migration upgrades an empty database; verify `make test-integration` passes against Compose PostgreSQL
- [x] 4.3 Add an `integration` job to `.github/workflows/ci.yml` with a `postgres:17` service container, `alembic upgrade head`, then `make test-integration`; verify the job passes on the pull request
- [x] 4.4 Allow marked integration tests in `.claude/rules/project.md` and document the local run in `README.md`; verify the text matches the commands
- [x] 4.5 Refresh `context/` per the `codebase-context-generator` post-change procedure; verify `verify_context.py` prints `PASS`
- [x] 4.6 Run `make check`; verify it passes

## Later slices (not started)

- Slice 2: queue, worker, processing, sweeper: change `add-report-processing` (spec `report-processing`; adds Redis and Dramatiq, `processed` and `failed` statuses).
- Slice 3: fingerprint and grouping: change `add-error-grouping` (spec `error-grouping`; adds the columns by migration, `occurrences` in retrieval).
- Next change: rate limiting, authentication, security audit.

## Workflow follow-up

- Archive this change once slice 1 is merged: its specs describe exactly what slice 1 implements. The follow-up changes are archived when their slices are done.
