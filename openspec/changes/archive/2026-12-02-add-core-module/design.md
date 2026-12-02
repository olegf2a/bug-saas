# Design

> Scope note: this document describes the full target architecture. Slice 1 (this change) implements
> ingest, store and read only. The queue, worker, sweeper and grouping decisions below are delivered
> by the follow-up changes `add-report-processing` and `add-error-grouping`.

## Context

The repository has a FastAPI skeleton (`api/health`, `models/health`, empty `services/`), a
Compose file with PostgreSQL 17 and Redis 7 (not yet used) and quality gates (`make check`).
Motivation and scope are in `proposal.md`; behavior is in `specs/`. Project constraints: Python
3.12, `mypy --strict`, Pydantic v2 bodies, thin handlers, idempotent Dramatiq tasks, unit tests with
no real network/PostgreSQL/Redis, schema changes only through Alembic.

## Goals / Non-Goals

**Goals:**
- A layered service whose business logic is testable without HTTP, PostgreSQL or Redis.
- A durable, idempotent ingest path and a deterministic, concurrency-safe grouping step.
- A clean seam where Week 3 AI triage attaches without changing ingest or storage.

**Non-Goals:**
- Any LLM, embedding or vector code; rate limiting or auth; listing or search endpoints.
- Splitting into several deployables beyond `app`, `worker` and `sweeper` processes.

## System view

```
 Monitoring / Ticketing --HTTP--> [app: FastAPI] --insert--> [PostgreSQL]  record of truth
                                        |                         ^
                                        +--enqueue(report_id)--+  |
                                                  v              |
                                            [Redis] broker only  |
                                                  v              |
                                         [worker: Dramatiq] -----+  group, then mark processed
                                         [sweeper] re-enqueues stale `queued` reports
 Client --GET /bug-reports/{id}--> [app] --select--> [PostgreSQL]
```

## Layers and folder structure

```
src/app/
  main.py          create app, include routers, no logic
  api/             HTTP only: routers, request parsing, error mapping (one router per domain)
    bug_reports.py   POST /bug-reports, GET /bug-reports/{id}
    health.py
  models/          Pydantic v2 DTOs: BugReportCreate, BugReportRead, enums (Kind, Source, Status)
  services/        business logic; depends on ports, never on FastAPI, SQLAlchemy or Dramatiq
    ingest.py        validate rules beyond schema, idempotency, create, enqueue
    retrieval.py     read a report
    grouping.py      fingerprint + canonical/duplicate assignment
    processing.py    pipeline: group, then mark processed; failure handling
    fingerprint.py   pure normalization + hash (no I/O)
  ports.py         Protocols: ReportRepository, ReportQueue, Clock
  adapters/        implementations of ports
    pg_repository.py   SQLAlchemy 2.0 + psycopg 3
    dramatiq_queue.py  enqueue(report_id)
  workers/         Dramatiq actors and the sweeper entry point; thin wrappers over services
  db/              engine/session factory, ORM tables, Alembic env and versions
  core/            pydantic-settings configuration (env only), logging setup
tests/             mirrors src/app; fakes for ports in tests/fakes.py
```

Dependency direction: `api`, `workers` -> `services` -> `ports` <- `adapters` -> `db`.
`models` (DTOs) is shared by `api` and `services`; ORM classes live only in `db` and are never
returned from services or serialized by the API.

## Decisions

**1. PostgreSQL first, Redis only as the queue.**
A report is inserted (`status=queued`) before the `202`, then its `id` is enqueued. Chosen over the
earlier plan "Redis holds new reports": that plan gave two places for one report, forced a two-store
read to avoid `404` after `202`, made a `202` depend on Redis persistence, and had a core-module
worker that only copied data between stores. At this project's volume PostgreSQL absorbs the writes.
Bursts are handled by grouping, not by buffering. Cost: a commit/enqueue gap, closed by the sweeper (decision 5).
Alternative kept in mind: Redis-first with AOF persistence; rejected for the reasons above.

**2. Ports and adapters.** Services depend on `Protocol`s (`ReportRepository`, `ReportQueue`).
Unit tests use in-memory fakes, so no test needs PostgreSQL, Redis or network. Adapters get thin
integration checks only where unavoidable, outside the unit suite.

**3. DTOs are separate from ORM models.** API contracts and table schema change independently;
services map between them in the adapter.

**4. Thin handlers.** The POST handler parses the DTO, calls `ingest`, maps the result to `202`/`200`
and errors to `422`/`413`/`503`. The body-size limit is enforced before parsing.

**5. Commit then enqueue, sweeper as the safety net.** `ingest` commits the row, then enqueues; an
enqueue error is swallowed (logged without content) and the report stays `queued`. The sweeper
selects `queued` reports older than `SWEEP_MIN_AGE_SECONDS` and enqueues them again. This is
at-least-once delivery, which is why processing must be idempotent (decision 7). A transactional
outbox would close the gap fully but adds a table and a relay; not worth it for this slice.

**6. Fingerprint and grouping.**
- `fingerprint = sha256(kind | source | normalize(title) | top-3 frames)`; computed at ingest and
  stored with the row (pure function in `services/fingerprint.py`).
- Normalization replaces digit runs, UUIDs, hex addresses and timestamps with placeholders.
  Examples and edge cases are test fixtures, since this is the tunable part.
- Assignment runs in the worker: take `pg_advisory_xact_lock(hashtext(fingerprint))`, look for an
  existing canonical report with this fingerprint created within the last 24 hours; if found, set
  `duplicate_of`, else the report stays canonical. The advisory lock makes concurrent workers
  serialize per fingerprint, so exactly one canonical report exists. Chosen over a partial unique
  index because the 24-hour window cannot be expressed in an index predicate.
- `occurrences` is derived (count of duplicates + 1), not stored, to avoid a hot row and drift.

**7. Idempotent processing.** The task takes `report_id` only. It loads the row and returns without
changes if the status is already `processed` or `failed`; grouping is deterministic and re-checks
its own prior assignment. Retry uses Dramatiq's bounded retries (`PROCESSING_MAX_RETRIES`); on
exhaustion a failure hook sets `failed` and `error_code` (a short enum, never exception text).

**8. Schema.** One table `bug_reports`: `id` UUID PK, `kind`, `source`, `title`, `description`,
`severity` null, `stack_trace` null, `external_id` null, `occurred_at`, `created_at`, `status`,
`error_code` null, `fingerprint` not null, `duplicate_of` null (FK to `bug_reports.id`).
Unique constraint on `(source, external_id)` (PostgreSQL treats NULLs as distinct, which gives the
required "no external id, no dedupe" behavior). Index on `(fingerprint, created_at)` and on
`(status, created_at)` for the sweeper. Created by the first Alembic migration.

**9. Idempotent ingest under races.** `ingest` inserts and relies on the unique constraint:
on conflict it selects and returns the existing `id` with `200`. No check-then-insert.

**10. Configuration.** `pydantic-settings` reads `DATABASE_URL`, `REDIS_URL`,
`PROCESSING_MAX_RETRIES`, `SWEEP_MIN_AGE_SECONDS`, `SWEEP_INTERVAL_SECONDS`, `GROUP_WINDOW_HOURS`.
Samples go to `.env.example`; nothing is hardcoded.

**11. Allowed `source` values** (`sentry`, `jira`, `manual`) are an enum in `models/`; extending it
is a spec change.

## Risks / Trade-offs

- [Commit succeeds, enqueue fails] -> sweeper re-enqueues; processing is idempotent.
- [Fingerprint merges unrelated errors or misses related ones] -> normalization is a pure function
  with fixture-driven tests; duplicates keep full content, so grouping can be re-run after a fix.
- [Advisory lock contention on one hot fingerprint] -> locks are per-fingerprint and held only for
  one short transaction; acceptable at this scale.
- [Every duplicate still creates a queue message] -> cheap and involves no LLM; the expensive step
  (triage) runs for canonical reports only.
- [Unbounded growth of `bug_reports`] -> out of scope; retention is a later change.
- [Stack-trace formats differ per source] -> the "top 3 frames" extraction is best-effort; when it
  cannot parse a trace it falls back to the title-only fingerprint (covered by a spec scenario).
