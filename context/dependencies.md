# Dependencies

## Internal imports

- `app.main` -> `app.api.health`
- `app.api.health` -> `app.models.health`
- `tests/test_health.py` -> `app.main`

## Third-party

- Runtime (`requirements.txt`): `fastapi`, `pydantic>=2`, `uvicorn`.
- Dev (`requirements-dev.txt`): `httpx2`, `pytest`, `pre-commit`.

The rule for adding runtime dependencies is in `.claude/rules/project.md`.
