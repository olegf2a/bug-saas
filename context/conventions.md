# Conventions

Mandatory rules are in `.claude/rules/project.md`. This file describes the tooling.

## Tooling

- Local Python 3.12 virtualenv at `.venv/`; JetBrains project files in `.idea/` (gitignored).
- `Makefile`: `install`, `hooks`, `lint`, `typecheck`, `test`, `test-integration`, `crap`, `check`. It uses `.venv/bin/python` if present, otherwise `python3` from PATH (override with `PYTHON=...`).
- ruff (check + format) and mypy (strict) run only via pre-commit hooks from their official repos (`.pre-commit-config.yaml`), not from `.venv`. `ruff check` now also includes bandit-equivalent `S` rules (`[tool.ruff.lint]` `extend-select = ["S"]`); `per-file-ignores` scopes `S101` (assert) to `tests/**` only, so production code uses `typing.cast` or an explicit check instead of `assert` for type narrowing, and a `# noqa: S603` with a one-line reason is used for the few fixed-argument, no-shell `subprocess.run` calls (`scripts/crap.py`).
- `make check-imports` (`scripts/check_imports.py`, calling `importlinter.cli.lint_imports()`) runs the `[tool.importlinter]` contracts from `pyproject.toml` that enforce the layering in `architecture.md`; it is also a pre-commit hook (`import-linter`, local) and part of `make check`.
- `detect-secrets` (pre-commit hook "Detect secrets", `Yelp/detect-secrets`) scans against `.secrets.baseline` and is part of `make check`.
- `.claude/skills/` and `.agents/skills/` are excluded from all pre-commit hooks.
- OpenSpec (spec-driven changes) lives in `openspec/`; its CLI is a standalone binary installed outside the repo (see https://github.com/Fission-AI/OpenSpec). Its skills are in `.agents/skills/`, linked from `.claude/skills/`.
- Alembic: config in `alembic.ini`, env and versions in `src/app/db/migrations/`; the URL comes from `DATABASE_URL`. Preview SQL without a database: `DATABASE_URL=... alembic upgrade head --sql`. Migrations are typed and pass mypy strict.
- Dependencies: `requirements.txt` (runtime), `requirements-dev.txt` (dev). `anthropic` and `openai` (for `AnthropicTriageClassifier`/`OllamaTriageClassifier` in `src/app/adapters/llm/`) are the first runtime dependencies in this repo making real outbound HTTP calls to an external service — previously only PostgreSQL was ever called. Both are also in the `additional_dependencies` of the `mypy` and `pytest` pre-commit hooks (`.pre-commit-config.yaml`), per the rule above.
- LLM adapter tests (`tests/test_anthropic_classifier.py`, `tests/test_ollama_classifier.py`) are unit tests: they mock the `anthropic`/`openai` SDK clients (`unittest.mock.MagicMock`) and make no real network call, so `make test`/`make check` need no API key or running Ollama. `tests/test_triage_api.py` and the rest of the triage test suite exercise the same code paths through `tests.fakes.FakeTriageClassifier` instead. Verifying against a real Anthropic/Ollama endpoint is a separate, manual step, not part of `make check` or CI.

## Tests

**Run tests only with these exact commands (`make test-integration` only with a database available), from the repository root:**

```bash
make test    # run the unit tests (integration tests are deselected)
make test-integration   # integration tests on real PostgreSQL (needs DATABASE_URL)
make check   # all hooks plus tests; required before reporting a task as done
```

- pytest with FastAPI `TestClient`; config in `pyproject.toml`.
- Property-based tests use Hypothesis (`tests/test_properties.py`, `tests/integration/test_properties_pg.py`, strategies in `tests/strategies.py`). `tests/conftest.py` registers the profiles `default` and `ci` (both 200 examples, no deadline; `ci` is derandomized); select with `HYPOTHESIS_PROFILE`. The `.hypothesis/` example database is git-ignored.
- pytest also runs as a pre-push hook.
- The pre-push hook `crap` (`scripts/crap.py`) computes CRAP = CC^2 * (1 - coverage)^3 + CC per function in `src/app` (CC from radon, line coverage of the unit tests only, via coverage.py) and fails if any function exceeds 10 (`--max` overrides). `radon` and `coverage` are in `requirements-dev.txt` (for `make crap`) and in the hook's `additional_dependencies`. Run `make crap` after changing code in `src/app/` (rule in `.claude/rules/project.md`).
- One unit test file: `.venv/bin/python -m pytest tests/test_health.py`; integration files need `-m integration <path>` (a plain path is deselected).
- Tests marked `integration` (`tests/integration/`) use a real PostgreSQL and are deselected by default (`addopts` in `pyproject.toml`), so `make test`, `make check` and the pre-push hook need no database. Run them with `make test-integration` (needs `DATABASE_URL`, e.g. `docker compose up -d db`); without `DATABASE_URL` they are skipped. They migrate a throwaway schema `it_<uuid>` (selected via `options=-csearch_path=...` in the URL), run the real app with the real repository, and drop the schema at teardown; `public` is never touched. CI runs them in the `integration` job (`postgres:17` service container, `alembic upgrade head`, `make test-integration`).
- Unit tests use in-memory fakes of ports from `tests/fakes.py` (`tests/` is a package, import as `tests.fakes`); no real PostgreSQL, Redis or network.
