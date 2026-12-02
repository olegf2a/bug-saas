# Proposal

## Why

The service has only a `/health` endpoint. Every later feature (AI triage, RAG, MCP tools, evals)
needs durable, validated bug reports and alerts to work on. Monitoring systems also send bursts of
identical errors; without grouping, each one would later cost a separate LLM triage call. The core
module delivers the AI-free foundation now, so Weeks 3-5 build on a stable, tested contract.

## What Changes

This change is **slice 1** of the core module. The queue/worker and error-grouping parts were
split into the follow-up changes `add-report-processing` and `add-error-grouping`.

- Add `POST /bug-reports`: validates a bug report or alert, stores it durably in PostgreSQL with
  `status=queued`, and answers immediately. Nothing is enqueued yet.
- Add `GET /bug-reports/{id}`: returns a stored report with its status.
- Add idempotent ingest keyed by `(source, external_id)` and strict input limits.
- Introduce the layered structure (api, services, ports and adapters, models, db, core) and the
  first database migration.
- Redefine storage roles: PostgreSQL is the only store of reports; Redis is the queue broker only
  (arrives with `add-report-processing`). The earlier plan, "Redis holds new, unprocessed reports",
  is dropped. See `design.md`.

## Capabilities

### New Capabilities
- `bug-ingestion`: accepting, validating, deduplicating and durably storing bug reports and alerts.
- `bug-report-retrieval`: reading a stored report and its status.

Specified in follow-up changes (not part of this one): `report-processing` (`add-report-processing`:
queue, worker, retries, failed state, recovery of unqueued reports) and `error-grouping`
(`add-error-grouping`: fingerprint and canonical/duplicate assignment).

### Modified Capabilities
<!-- None: openspec/specs/ is empty. -->

## Out of Scope

- AI triage, RAG, embeddings, near-duplicate detection (Week 3).
- Agent tools and MCP server (Week 4); evals (Weeks 4-5).
- Rate limiting, authentication and the wider security audit (separate Week 2 change).
- Observability, caching, token budgets, model fallbacks, prompt-injection defence (Week 5).
- Listing, searching or updating reports; storing raw logs.

## Impact

- New code under `src/app/` (`api`, `services`, `adapters`, `workers`, `models`, `db`, `core`),
  Alembic migrations, tests for every endpoint and task.
- New runtime dependencies (SQLAlchemy, psycopg, Alembic, Dramatiq, redis client, pydantic-settings)
  go into `requirements.txt` and the `mypy`/`pytest` hook dependencies.
- New `worker` (and sweeper) service in `docker-compose.yml` with healthchecks; new variables in
  `.env.example`.
- Documentation to align with the new storage roles: `README.md`, `.claude/rules/project.md`,
  `context/`, `openspec/config.yaml`.
