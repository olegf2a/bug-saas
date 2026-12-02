# Proposal

## Why

The service has only a `/health` endpoint. Every later feature (AI triage, RAG, MCP tools, evals)
needs durable, validated bug reports and alerts to work on. Monitoring systems also send bursts of
identical errors; without grouping, each one would later cost a separate LLM triage call. The core
module delivers the AI-free foundation now, so Weeks 3-5 build on a stable, tested contract.

## What Changes

- Add `POST /bug-reports`: validates a bug report or alert, stores it durably, queues it for
  processing, and answers immediately.
- Add `GET /bug-reports/{id}`: returns a stored report with its processing status.
- Add a background processing pipeline: the first stage groups reports deterministically; the
  second stage is a placeholder that marks reports `processed` and is where Week 3 AI triage plugs in.
- Add deterministic error grouping (fingerprint): identical errors are stored but only the first
  (canonical) report proceeds to triage.
- Add idempotent ingest keyed by `(source, external_id)`, strict input limits, and a sweeper that
  recovers reports that were stored but never queued.
- Introduce the layered structure (api, services, ports and adapters, workers, models, db, core)
  and the first database migration.
- Redefine storage roles: PostgreSQL is the only store of reports; Redis is the queue broker only.
  The earlier plan, "Redis holds new, unprocessed reports", is dropped. See `design.md`.

## Capabilities

### New Capabilities
- `bug-ingestion`: accepting, validating, deduplicating and durably storing bug reports and alerts.
- `error-grouping`: deterministic fingerprinting and canonical/duplicate assignment of reports.
- `bug-report-retrieval`: reading a stored report and its processing status.
- `report-processing`: asynchronous processing, retries, failure state and recovery of unqueued reports.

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
