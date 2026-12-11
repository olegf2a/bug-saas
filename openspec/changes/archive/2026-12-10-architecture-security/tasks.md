# Tasks

Work stays on branch `feature/architecture-security`. Tests and docs land in the same group as the
code they cover; `make check` must pass at the end of every group.

## 1. ADR and AI port (Step 1)

- [x] 1.1 Write `docs/adr/0001-architecture-and-ai-boundary.md` (30-60 lines; `Status: Accepted`,
  `Context`, `Decision`, `Consequences`, `Rejected Alternatives` with 1-2 entries). The `Decision`
  section states the `api -> services -> ports <- adapters/db` mapping (design.md Layer mapping) as
  settled and records the decision to add `TriageClassifierPort` before any concrete LLM dependency.
  Verify: line count between 30 and 60; all five section headers present (`grep -c '^##' `).
- [x] 1.2 Add `src/app/models/triage.py` (`TicketMetadata`, `TriageCategory`, `TriageResult`) and
  add `TriageClassifierPort` to `src/app/ports.py` alongside `ReportRepository`, with `classify`
  taking `ticket_text: str` and `metadata: TicketMetadata` as separate arguments and returning
  `TriageResult`. Verify: `mypy --strict` passes; `grep -n 'import' src/app/ports.py` shows no
  FastAPI/SQLAlchemy import.
- [x] 1.3 Add a stub/fake implementation (e.g. `FakeTriageClassifier`) to `tests/fakes.py` alongside
  `InMemoryReportRepository`, returning a fixed `TriageResult` and recording calls. Verify:
  `mypy --strict` accepts it as satisfying the `TriageClassifierPort` Protocol.
- [x] 1.4 Add a unit test exercising the stub directly (call `classify` with sample untrusted text
  and metadata; assert the returned `TriageResult`'s fields and that the call was recorded). No
  production code calls the port yet. Verify: `pytest <new test file>` passes.

## 2. Architecture-boundary fitness function (Step 2)

- [x] 2.1 Add `[tool.importlinter]` to `pyproject.toml` with `root_package = "app"` and the two
  `forbidden` contracts from `design.md` Decision 3 (`app.services` forbidden from importing
  `app.adapters`, `app.db`, `app.api`, `fastapi`, `sqlalchemy`, `psycopg`, `alembic`; `app.ports`
  forbidden from importing `app.services`, `app.adapters`, `app.db`, `app.api`). Verify: running
  import-linter locally against the current tree passes (no violations yet).
- [x] 2.2 Add `scripts/check_imports.py` (puts `src` on `sys.path`, calls import-linter's CLI,
  exits with its status). Add `import-linter` to `requirements-dev.txt` and to the `mypy` and
  `pytest` hooks' `additional_dependencies` lists in `.pre-commit-config.yaml`. Add a new local
  `import-linter` pre-commit hook (no explicit `stages:`, `entry: python scripts/check_imports.py`,
  `additional_dependencies: [import-linter]`). Add a `Makefile` target `check-imports` calling the
  same script. Verify: `make check-imports` passes; `make check` runs and passes the new hook.
- [x] 2.3 One-time manual self-check (not committed as a test): temporarily add
  `import sqlalchemy` to the top of `src/app/services/ingest.py`, run `make check`, confirm the
  `import-linter` hook fails and its output names the `app.services -> sqlalchemy` import chain,
  then revert the import. Verify: `git status` and `git diff` are clean afterwards; the failing
  output is saved verbatim for `report.md` (task 7.3).

## 3. Threat model (Step 3.1)

- [x] 3.1 Write `docs/security/threat-model.md` (15-30 lines) per `design.md` Decision 6: the 3-4
  most relevant OWASP Top 10 for LLMs (2025) threats (at least LLM10 and LLM02, plus LLM01 as prep
  and one more judged relevant), the Lethal Trifecta for this project (untrusted input, where
  private data lives, what external output channels exist), trust boundaries, and which trifecta
  vertex is architecturally broken by design. Names the existing `BodySizeLimitMiddleware` (413 over
  256 KB, `tests/test_body_limit.py`) as already satisfying LLM10, and this change's settings
  guardrail as satisfying LLM02. Verify: line count between 15 and 30; both existing and new
  guardrails are named with their satisfying evidence (file/test name).

## 4. Settings secret hygiene + negative test (Step 3.2, guardrail b)

- [x] 4.1 Change `Settings.database_url` in `src/app/core/config.py` from `str` to
  `pydantic.SecretStr`; add `model_config = ConfigDict(hide_input_in_errors=True)`. Verify:
  `mypy --strict` passes.
- [x] 4.2 Update the three call sites to `.get_secret_value()`: `src/app/db/session.py:12`
  (`create_engine`), `src/app/db/migrations/env.py:13` (offline) and `:23` (online). Verify:
  existing unit tests pass; `alembic upgrade head --sql` still emits correctly (or the equivalent
  check already used in `add-core-module` task 2.2); `make test-integration` still passes.
- [x] 4.3 Add a negative/attack-simulation test (e.g. `tests/test_settings_secrets.py`) per
  `design.md` Decision 8: (a) a fake credential's value is absent from both `repr()`/`str()` of a
  `Settings` instance and from a captured log line that interpolates it; a masked placeholder is
  present instead; (b) a forced validation failure (an uncoercible `database_url` value whose own
  text embeds a recognizable fake-secret substring) does not surface that substring in
  `str(exc_info.value)`. Verify: `pytest tests/test_settings_secrets.py` passes; a manual check that
  temporarily removing `hide_input_in_errors=True` makes the forced-failure half fail (reverted
  immediately, not committed), captured for `report.md`.
- [x] 4.4 Confirm `.env.example` holds only fake placeholder values (no code change expected).
  Verify: manual read-through of `.env.example`; note confirmed in `report.md`.

## 5. SAST and secrets scan (Step 3.2 continued)

- [x] 5.1 Add `[tool.ruff.lint]` with `select` including `"S"` (bandit-equivalent rules) to
  `pyproject.toml`, extending the existing `ruff-check` hook. Fix any finding that appears under
  `src/app/`; scope any accepted finding under `tests/` (e.g. `S101` asserts) with a `per-file-ignores`
  entry, not a blanket disable. Verify: `make check` passes with the new rule set enabled.
- [x] 5.2 Add the `Yelp/detect-secrets` pre-commit hook (official repo) with a generated
  `.secrets.baseline` committed at the repo root; add `detect-secrets` to `requirements-dev.txt` and
  to the `mypy`/`pytest` hooks' `additional_dependencies` lists. Verify: `make check` runs the
  `detect-secrets` hook and reports clean against the baseline.
- [x] 5.3 Run the full SAST + secrets pass once; if any finding appears, fix it at the root cause
  (no suppression of a real finding). Verify: clean output captured for `report.md`.

## 6. AGENTS.md updates (Step 4 prep)

- [x] 6.1 Update the "Verification commands" section's intro to state `make check` now also covers
  the architecture-boundary (`import-linter`) and SAST/secret (`ruff` `S` rules + `detect-secrets`)
  checks. Verify: text matches what `make check` actually runs.
- [x] 6.2 Add links to `docs/adr/` and `docs/security/threat-model.md` under "Architecture &
  Context Navigation". Verify: links resolve to the files created in groups 1 and 3.
- [x] 6.3 Add a short new subsection listing the security bans: no unauthorized package installs
  without checking existence/age/reputation (anti-slopsquatting); no reading or committing `.env` or
  hardcoding secrets; no `shell=True`/`eval`/unsafe deserialization (`yaml.load`, `pickle.loads` on
  untrusted data); no suppressing security findings. Cross-reference `.claude/rules/project.md`
  rather than duplicating its stack rules. Verify: no contradiction with `.claude/rules/project.md`.

## 7. Evidence, context refresh, verification

- [x] 7.1 Refresh `context/` (`signatures.md`, and by hand `modules.md`, `dependencies.md`,
  `architecture.md`, `conventions.md` as applicable) per the `codebase-context-generator`
  post-change procedure. Verify: `python3 $S/verify_context.py --root .` prints `PASS`.
- [x] 7.2 Run `make check` (full hook chain, including the new `import-linter`, `ruff` `S`, and
  `detect-secrets` hooks) and `make test-integration`. Verify: both pass.
- [x] 7.3 Write `report.md` in this change folder, following the `test-hardening` evidence-doc
  precedent: the self-check failing output (task 2.3), the SAST/secrets clean output (task 5.3), the
  negative settings test's before/after evidence (task 4.3), the `.env.example` confirmation (task
  4.4), and the final `make check` + `make test` + `make test-integration` log with test counts.
  Verify: every claim in `report.md` has a command/output backing it.
- [x] 7.4 Draft the pull request description content (do not run `gh pr create`): states the
  ADR/AI-port decision, which tool checks the architecture boundary and its output, the main threats
  plus the guardrail and its negative test, and the verification log — ready to use once the user
  gives the go-ahead to open the PR into `main` with `@larchanka` as reviewer. Verify: the draft
  covers all four sections required by the Step 4 submission requirements.
