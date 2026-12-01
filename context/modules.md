# Modules

## Project structure

```
src/app/main.py          creates the FastAPI app and includes routers
src/app/api/             HTTP layer: FastAPI routers, one module per domain (e.g. health.py)
src/app/services/        business logic, independent of HTTP and storage
src/app/models/          Pydantic v2 schemas: API contracts and domain entities
tests/                   pytest tests (FastAPI TestClient), one file per module
requirements.txt         runtime dependencies
requirements-dev.txt     dev dependencies (pytest, httpx2, pre-commit)
pyproject.toml           project metadata, pytest and mypy config
.pre-commit-config.yaml  all linters/checkers (ruff, mypy, pre-commit-hooks, pytest on push)
Makefile                 entry point for install / lint / typecheck / test / check
Dockerfile               container image for the app (uvicorn on port 8000)
docker-compose.yml       app + PostgreSQL + Redis for local development (project name bug-triage)
.env.example             sample values for .env: Compose credentials and host ports
.github/workflows/ci.yml GitHub Actions: runs `make check` on every pull request and push to main
.github/workflows/docker.yml manual GitHub Actions run: validates Compose and builds the image
.claude/                 Claude Code settings, guardrail hooks, rules (rules/project.md) and skills
.agents/skills/          OpenSpec skills (linked from .claude/skills/)
openspec/                OpenSpec config, specs and change proposals
```

## Modules

| Module | Responsibility |
|---|---|
| `app.main` | Creates `app` and includes routers |
| `app.api.health` | `router` with `GET /health`, handled by `health()`, returns `HealthResponse` |
| `app.models.health` | `HealthResponse` schema: `status: Literal["ok"]` |
| `app.services` | Business logic package (empty) |
| `tests/test_health.py` | Test for `GET /health` |
