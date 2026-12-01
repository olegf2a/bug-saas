# Architecture

## Layers

- `api/`: HTTP layer (FastAPI routers).
- `services/`: business logic, independent of HTTP and storage (empty so far).
- `models/`: Pydantic v2 schemas.

## Current data flow

`GET /health` -> `app.api.health.health` -> `HealthResponse(status="ok")`.

## Planned (not implemented)

- Request handlers validate, store, and enqueue.
- Redis holds new, unprocessed bug reports and the queue.
- Dramatiq workers do slow and AI work.
- PostgreSQL is the system of record (SQLAlchemy 2.0 + psycopg 3, Alembic).
- LLM provider, vector search, and MCP server are TBD (see the roadmap in `README.md`).

## Runtime and infrastructure

- `Dockerfile`: Python 3.12 image running Uvicorn on port 8000 as a non-root user.
- `docker-compose.yml` (project `bug-triage`): app + PostgreSQL 17 + Redis 7, configured via `.env` (see `.env.example`). The app receives `DATABASE_URL` and `REDIS_URL` but does not use them yet.
- `.github/workflows/ci.yml`: runs `make check` on every pull request and push to `main`.
- `.github/workflows/docker.yml`: manual run that validates Compose and builds the image.
