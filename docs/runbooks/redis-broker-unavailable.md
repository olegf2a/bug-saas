# Redis broker unavailable

## Symptoms

- `REDIS_URL` (set in `.env`/Compose) can't be reached: connection refused, timeout, or `NOAUTH`/
  auth errors from the Redis client once the Dramatiq queue is wired up.
- This surfaces as queue/worker-side failures (reports accepted into Postgres but never picked
  up for background processing) — it does **not** show up as `StorageUnavailable`/`503` from
  `/bug-reports` or `/knowledge/query`, because those endpoints never touch Redis at all today.

## Likely cause — and the mistake to avoid

Per `.claude/rules/project.md`'s Data section and this project's own architecture: **Redis is
only the Dramatiq queue broker (and later a cache) — it is never a store of report data.** As of
this codebase, the queue/worker described in the README roadmap has not been built yet, so in
the current slice a Redis outage has no visible effect on `/bug-reports` or `/knowledge/query` at
all; both are backed entirely by PostgreSQL (`bug_reports`, `knowledge_documents`,
`knowledge_chunks`). Once the Dramatiq worker exists, a Redis outage means: reports keep being
accepted and durably stored (ingestion writes to Postgres and returns `202`/`200` before any
queue message is sent), but nothing enqueued after that point gets processed until Redis comes
back — no report data is lost, because Redis never held any.

The mistake to avoid on-call: seeing a `503` from any endpoint and assuming "Redis must be down."
Every `503` in this app today comes from `StorageUnavailable`, which is raised only by the
Postgres-backed adapters (`PgReportRepository`, `PgKnowledgeIndexRepository`, `PgHybridRetriever`)
via the shared `_guarded` helper. A Redis problem and a Postgres problem are different failure
domains with different blast radii; conflating them sends you investigating the wrong database.

## Diagnosis

1. Check Redis reachability directly: `redis-cli -u "$REDIS_URL" ping` should return `PONG`.
2. Check the worker process logs (once Dramatiq is deployed) for connection errors to the broker,
   separately from the API process's logs.
3. Confirm the API itself is unaffected: `curl -s http://localhost:8000/bug-reports -X POST ...`
   should still return `202`/`200` as normal, since ingestion doesn't depend on Redis being up.
4. If you do see a `503` at the same time, treat it as a coincidental, separate Postgres issue —
   check `pg_stat_activity` per the "Postgres connection-pool exhaustion" runbook rather than
   assuming it's Redis-caused.

## Fix / Mitigation

- Restart/recover the Redis instance (`docker compose restart redis` locally, or the managed
  Redis service in production).
- Once Redis is back, the worker should resume consuming queued messages automatically; no
  Postgres data needs repair, since reports were never held in Redis.
- If Redis is down for an extended period, the backlog in Postgres (reports accepted but not yet
  processed) just grows; there is no data-loss risk to communicate, only a processing-latency one.
