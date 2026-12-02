# Tasks

Work on branch `feature/core-module`. Tests land with the code they cover; `make check` must pass
at the end of every group. Unit tests use fakes: no real PostgreSQL, Redis or network.

## 1. Dependencies, configuration, infrastructure

- [ ] 1.1 Add SQLAlchemy 2.0, psycopg 3, Alembic, Dramatiq (Redis extra), redis client and pydantic-settings to `requirements.txt` and to `additional_dependencies` of the `mypy` and `pytest` hooks; verify `make check` still passes
- [ ] 1.2 Add `core/config.py` (pydantic-settings) with the variables from design decision 10 and a test that defaults load and a missing required variable fails; verify `make test`
- [ ] 1.3 Add the variables to `.env.example` and `worker` and `sweeper` services to `docker-compose.yml` with healthchecks; verify `docker compose config` is valid

## 2. Contracts and ports

- [ ] 2.1 Add DTOs and enums in `models/` (`BugReportCreate`, `BugReportRead`, `Kind`, `Source`, `Status`) with the field limits from `bug-ingestion`; verify unit tests for each limit (201-char title, 20,001-char description, unknown source, client-supplied `id`)
- [ ] 2.2 Add `ports.py` (`ReportRepository`, `ReportQueue`) and in-memory fakes in `tests/fakes.py`; verify `mypy --strict` passes via `make check`

## 3. Fingerprint

- [ ] 3.1 Implement pure `services/fingerprint.py` (normalize + hash, top-3 frames, title-only fallback); verify fixture tests for the `error-grouping` scenarios (varying values same, different errors differ, no stack trace)

## 4. Database

- [ ] 4.1 Add `db/` engine, session factory and the `bug_reports` ORM table per design decision 8; verify the model imports and `mypy --strict` passes
- [ ] 4.2 Add Alembic setup and the first migration; verify `alembic upgrade head --sql` emits the table, the `(source, external_id)` unique constraint and both indexes
- [ ] 4.3 Implement `adapters/pg_repository.py` (insert with conflict handling, get, canonical lookup under advisory lock, stale-queued query); verify statement-level tests with a stubbed session and, once, a manual run against Compose PostgreSQL

## 5. Ingest endpoint

- [ ] 5.1 Implement `services/ingest.py` (insert, return existing on conflict, enqueue, swallow enqueue error); verify unit tests with fakes for `202`, `200` duplicate, no-`external_id`, enqueue failure stays `queued`
- [ ] 5.2 Add `adapters/dramatiq_queue.py` (message carries `report_id` only) and a test that the message has no text fields
- [ ] 5.3 Add the `POST /bug-reports` router with `413`/`422`/`503` mapping and body-size limit; verify `TestClient` tests for every scenario in `bug-ingestion` and that logs contain no report text
- [ ] 5.4 Register the router in `main.py`; verify `/docs` lists the endpoint via a `TestClient` OpenAPI test

## 6. Retrieval endpoint

- [ ] 6.1 Implement `services/retrieval.py` and the `GET /bug-reports/{id}` router (`200`, `404`, `422`, `occurrences` for canonical reports); verify `TestClient` tests for every scenario in `bug-report-retrieval`, including read right after POST

## 7. Grouping and processing

- [ ] 7.1 Implement `services/grouping.py` (canonical or duplicate within the 24-hour window); verify tests for burst of 1,000, new window, and the concurrent-arrival rule against a fake that simulates lock ordering
- [ ] 7.2 Implement `services/processing.py` (group, then `processed`; skip already-final reports; failure sets `failed` plus `error_code`); verify idempotency tests: twice-delivered message and retry after partial work
- [ ] 7.3 Add the Dramatiq actor with bounded retries and the failure hook in `workers/`; verify tests with the Dramatiq stub broker for transient failure and retries-exhausted

## 8. Sweeper

- [ ] 8.1 Implement `services/` recovery use case and `workers/sweeper.py` loop entry point; verify tests that a stale `queued` report is re-enqueued, a `processed` one is left alone, and repeated runs are safe

## 9. Documentation and integration

- [ ] 9.1 Update `README.md`, `.claude/rules/project.md` and `openspec/config.yaml` to the PG-first storage roles; verify no remaining text says Redis holds new reports (`grep`)
- [ ] 9.2 Refresh `context/` per the `codebase-context-generator` post-change procedure; verify `verify_context.py` prints `PASS`
- [ ] 9.3 End-to-end check with Compose: POST, read `queued`, worker processes it, read `processed`; POST 20 identical errors and confirm one canonical plus 19 duplicates; verify by the commands run and their output
- [ ] 9.4 Run `make check`; verify it passes

## Workflow follow-up

- Review the change, then archive it so the four capabilities land in `openspec/specs/`.
- Rate limiting, auth and security audit are the next change.
