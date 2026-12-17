# Postgres connection-pool exhaustion

## Symptoms

- `/bug-reports` and `/bug-reports/{id}` start returning `503 {"detail":"Storage unavailable"}`
  under load, while the process itself stays up and `/health` (if it does not touch the
  database) still returns `200`.
- Application logs show `OperationalError`/`InterfaceError`/`InternalError` raised from
  `PgReportRepository`, caught by `_guarded` in `src/app/adapters/pg_repository.py` and
  re-raised as `StorageUnavailable` — the same mapping `storage_unavailable_handler` in
  `src/app/api/bug_reports.py` turns into the `503`.
- `SELECT count(*) FROM pg_stat_activity;` on the `DATABASE_URL` target is near or at
  Postgres's `max_connections`.

## Likely cause

Every request gets exactly one SQLAlchemy `Session` from `get_session_factory()` (see
`src/app/db/session.py`), opened in the FastAPI dependency (`get_repository`/`get_retriever`)
and closed in a `finally` block once the request finishes. A session (and the connection it
checked out from the pool) is only returned when `session.close()` actually runs. The pool gets
exhausted when:

- a slow or hanging query holds a connection far longer than the request should take (check for
  a missing index, or a lock wait from a concurrent long transaction);
- the app pool size (SQLAlchemy's default, created once in `get_engine()`) is smaller than the
  concurrent request volume the app is actually receiving;
- a code path throws before reaching the `finally: session.close()` — unlikely given the
  `try/finally` shape used throughout `src/app/api/*.py`, but worth ruling out first if this is
  new after a recent change to a dependency function.

This is unrelated to `BodySizeLimitMiddleware`'s 256 KB request-body cap
(`src/app/api/body_limit.py`) — a `413` from that middleware happens before the request ever
reaches a database session, so it cannot cause or mask pool exhaustion. Don't go looking there;
it is a separate guardrail on a separate axis (payload size, not connection count).

## Diagnosis

1. Confirm it is Postgres, not Redis: `StorageUnavailable` is raised only by `PgReportRepository`
   and `PgKnowledgeIndexRepository`/`PgHybridRetriever`, all Postgres-only. Redis failures (once
   the Dramatiq queue exists) surface differently — see the separate "Redis broker unavailable"
   runbook; don't conflate the two `503`-shaped failures.
2. On the database: `SELECT pid, state, query, now() - query_start AS age FROM pg_stat_activity
   ORDER BY age DESC;` — look for connections stuck in `idle in transaction` or a single query
   running far longer than expected.
3. Correlate with request volume at the time: a burst of `POST /bug-reports` or
   `POST /knowledge/query` traffic (the latter opens a session via `get_retriever` too) can
   outpace the pool even with no slow query at all.

## Fix / Mitigation

- Kill the offending backend (`SELECT pg_terminate_backend(pid);`) if a specific query is stuck;
  this frees its connection immediately.
- If it's sustained load rather than one stuck query, increase Postgres's `max_connections` and/or
  the app's pool size, or add connection pooling in front of Postgres (e.g. PgBouncer) rather than
  scaling `max_connections` indefinitely.
- After mitigating, verify recovery with a normal request: `curl -s
  http://localhost:8000/bug-reports/<uuid>` should return `200`/`404` again instead of `503`.
- Longer term: add an explicit statement timeout so one bad query can't hold a connection
  indefinitely, and alert on `pg_stat_activity` connection count approaching `max_connections`
  before it is exhausted.
