# Dependencies

## Internal imports

- `app.main` -> `app.api.bug_reports`, `app.api.errors`, `app.api.health`, `app.api.triage`, `app.api.body_limit`, `app.core.config`, `app.ports`
- `app.api.bug_reports` -> `app.adapters.pg_repository`, `app.db.session`, `app.models.bug_report`, `app.ports`, `app.services.ingest`, `app.services.retrieval`
- `app.api.triage` -> `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.ollama_classifier`, `app.adapters.llm.source_owners`, `app.adapters.pg_recent_reports`, `app.api.bug_reports` (reuses its `Repo` dependency alias), `app.core.config`, `app.db.session`, `app.models.triage`, `app.ports`, `app.services.triage`
- `app.services.ingest`, `app.services.retrieval` -> `app.models.bug_report`, `app.ports`
- `app.api.health` -> `app.models.health`
- `app.ports` -> `app.models.bug_report`, `app.models.triage`
- `app.models.triage` -> `app.models.bug_report`
- `app.db.models` -> `app.db.base`
- `app.db.session` -> `app.core.config`
- `app.db.migrations.env` -> `app.core.config`, `app.db.base`, `app.db.models`
- `app.adapters.pg_repository` -> `app.db.models`, `app.models.bug_report`, `app.ports`
- `app.adapters.pg_recent_reports` -> `app.adapters.pg_repository` (reuses `_guarded`/`_to_read`), `app.db.models`, `app.models.bug_report`
- `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.ollama_classifier` -> `app.adapters.llm.retry`, `app.adapters.llm.tools`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `app.adapters.llm.retry` -> `app.models.triage`, `app.ports`
- `app.adapters.llm.tools` -> `app.models.bug_report`, `app.ports`
- `app.adapters.llm.source_owners` -> `app.models.bug_report`
- `tests/test_db_models.py` -> `app.db.base`
- `tests/test_pg_repository.py` -> `app.adapters.pg_repository`, `app.db.models`, `app.models.bug_report`
- `tests/test_health.py` -> `app.main`
- `tests/test_bug_reports_api.py` -> `app.api.bug_reports`, `app.main`, `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_errors_and_lifespan.py` -> `app.api.bug_reports`, `app.core.config`, `app.main`, `tests.fakes`
- `tests/integration/conftest.py` -> `app.core.config`, `app.db.session`, `app.main`
- `tests/integration/test_postgres.py` -> `app.main`
- `tests/test_services.py` -> `app.models.bug_report`, `app.services.*`, `tests.fakes`
- `tests/test_pg_storage_errors.py` -> `app.adapters.pg_repository`, `app.models.bug_report`, `app.ports`
- `tests/fakes.py` -> `app.adapters.llm.retry`, `app.adapters.llm.tools`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_triage_structured_output.py` -> `app.adapters.llm.retry`, `app.models.bug_report`, `app.models.triage`, `app.ports`, `tests.fakes`
- `tests/test_tool_dispatcher.py` -> `app.adapters.llm.retry`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `tests.fakes`
- `tests/test_triage_api.py` -> `app.adapters.llm.retry`, `app.adapters.llm.source_owners`, `app.api.bug_reports`, `app.api.triage`, `app.main`, `app.models.bug_report`, `app.models.triage`, `tests.fakes`
- `tests/test_triage_model.py` -> `app.models.triage`
- `tests/test_triage_service.py` -> `app.models.bug_report`, `app.models.triage`, `app.services.ingest`, `app.services.triage`, `tests.fakes`
- `tests/test_ports.py` -> `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_anthropic_classifier.py` -> `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_ollama_classifier.py` -> `app.adapters.llm.ollama_classifier`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_tools.py`, `tests/test_tool_dispatcher.py` -> `app.adapters.llm.source_owners`, `app.adapters.llm.tools`, `app.models.bug_report`, `app.ports` (`test_tool_dispatcher.py` also -> `app.adapters.llm.retry`, `app.models.triage`, `tests.fakes`)
- `tests/test_source_owners.py` -> `app.adapters.llm.source_owners`, `app.models.bug_report`
- `tests/test_pg_recent_reports.py`, `tests/integration/test_pg_recent_reports.py` -> `app.adapters.pg_recent_reports`, `app.db.models`, `app.models.bug_report` (unit test also -> `app.ports`)
- `tests/test_settings_secrets.py` -> `app.core.config`
- `tests/test_fakes.py` -> `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_bug_report_models.py` -> `app.models.bug_report`
- `tests/test_config.py` -> `app.core.config`

## Third-party

- Runtime (`requirements.txt`): `fastapi`, `pydantic>=2`, `uvicorn`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `alembic`, `pydantic-settings`, `anthropic`, `openai` (`psycopg` is used only through the SQLAlchemy URL `postgresql+psycopg://`; `anthropic` and `openai` are the first dependencies making real outbound HTTP calls, to the Anthropic Messages API and to an OpenAI-compatible Ollama server respectively — see `conventions.md`).
- Dev (`requirements-dev.txt`): `httpx2`, `pytest`, `hypothesis`, `radon`, `coverage`, `pre-commit`, `import-linter`, `detect-secrets`.

`scripts/check_imports.py` imports `importlinter.cli` directly to run the `[tool.importlinter]` contracts in `pyproject.toml` (see `architecture.md`); `import-linter` is also an `additional_dependencies` entry on the `mypy` and local `pytest` pre-commit hooks so those environments can import it.

The rule for adding runtime dependencies is in `.claude/rules/project.md`.
