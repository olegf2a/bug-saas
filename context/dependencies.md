# Dependencies

## Internal imports

- `app.main` -> `app.api.health`
- `app.api.health` -> `app.models.health`
- `app.ports` -> `app.models.bug_report`
- `tests/test_health.py` -> `app.main`
- `tests/fakes.py` -> `app.models.bug_report`
- `tests/test_fakes.py` -> `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_bug_report_models.py` -> `app.models.bug_report`
- `tests/test_config.py` -> `app.core.config`

## Third-party

- Runtime (`requirements.txt`): `fastapi`, `pydantic>=2`, `uvicorn`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `alembic`, `pydantic-settings` (`sqlalchemy`, `psycopg` and `alembic` are not yet imported by app code; `pydantic-settings` is).
- Dev (`requirements-dev.txt`): `httpx2`, `pytest`, `pre-commit`.

The rule for adding runtime dependencies is in `.claude/rules/project.md`.
