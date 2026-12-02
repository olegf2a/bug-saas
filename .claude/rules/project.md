# Project rules

Basic rules for the AI Incident & Bug Triage service (see `README.md` and `AGENTS.md`).

## Stack

- Python >= 3.12, FastAPI + Pydantic v2, PostgreSQL (SQLAlchemy 2.0 + psycopg 3, migrations
  through Alembic), Redis as the Dramatiq queue broker (and later a cache; never a store of reports), Dramatiq for queue processing,
  Uvicorn as the ASGI server, Docker / Docker Compose for local infrastructure.
- Do not introduce other frameworks, databases or queues without asking the user.

## Code

- Python >= 3.12. Every function has type hints; code must pass `mypy --strict` and ruff.
- Linters and type checkers (ruff, mypy) run only through pre-commit hooks from their official
  repos. Do not install them into `.venv` or call them directly.
- Request and response bodies are Pydantic v2 models, not raw dicts.
- Group endpoints with FastAPI `APIRouter`s, one router per domain (e.g. bug reports, alerts).
- Keep request handlers thin: validate, store, enqueue. Do slow or AI work in Dramatiq workers.
- Dramatiq tasks must be idempotent and safe to retry.
- Read configuration (database URL, Redis URL, API keys) from environment variables. Never
  hardcode secrets; put sample values in `.env.example`.

## Data

- PostgreSQL is the only store of bug reports: a report is inserted (`status=queued`) before the
  `202` response, and the queue message carries only the report `id`. Redis is the queue broker
  (and later a cache); it never holds report data.
- Access PostgreSQL through SQLAlchemy 2.0 + psycopg 3; change the schema only through Alembic
  migrations.
- Do not send secrets or personal data from bug reports or logs to an LLM.

## Tests

- Every endpoint and task gets a pytest test; use FastAPI `TestClient` for endpoints.
- Unit tests must not need a real network, LLM, PostgreSQL or Redis: mock or fake them. Only tests
  marked `integration` may use a real PostgreSQL; they run via `make test-integration` and CI.
- Fix a bug by first adding a test that reproduces it.

## Workflow

- New runtime dependencies go into `requirements.txt` and into `additional_dependencies` of the
  `mypy` and `pytest` hooks in `.pre-commit-config.yaml`.
- New infrastructure services (database, cache, workers) go into `docker-compose.yml` with a
  healthcheck; their settings come from environment variables with sample values in `.env.example`.
- If code was created, modified or deleted, you MUST refresh the `context/` files in the same
  commit, before reporting a task as done (the `codebase-context-generator` skill, "Post-Change
  Maintenance" in `.claude/skills/codebase-context-generator/SKILL.md`):
  1. Rescan the code and regenerate `context/signatures.md` (it is generated: never edit it by hand):

     ```bash
     S=.claude/skills/codebase-context-generator/scripts
     python3 $S/ast_scanner.py --root .
     python3 $S/dependency_graph.py --manifest .context_cache/ast_manifest.json
     python3 $S/symbol_graph.py --manifest .context_cache/ast_manifest.json \
       --save-graph .context_cache/symbol_graph.json --export-signatures context/signatures.md
     ```

  2. Update by hand what changed:
     - new, renamed or removed module, or a changed route or schema: `modules.md`
     - new import between modules or new package: `dependencies.md`
     - changed layers, data flow or infrastructure: `architecture.md`
     - changed tooling or test approach: `conventions.md`
  3. Verify the result; it must print `PASS`:

     ```bash
     python3 $S/verify_context.py --root .
     ```
- After creating or changing code in `src/app/`, run `make crap` (CRAP = CC^2 * (1 - coverage)^3 + CC per
  function, unit-test line coverage, must stay <= 10). If a function exceeds 10, add tests or reduce its
  complexity before reporting the task as done; do not raise the threshold.
- Run `make check` before reporting a task as done.
- Work on a feature branch; keep commits small and focused.
