# Report

## 1. ADR and AI boundary (Step 1)

`docs/adr/0001-architecture-and-ai-boundary.md` (55 lines, 5 sections: Status, Context, Decision,
Consequences, Rejected Alternatives) records the layer-separation decision and introduces the AI
boundary as a port.

The port itself: `TriageClassifierPort` (a `typing.Protocol`) added to `src/app/ports.py`, next to
the existing `ReportRepository` port. Its supporting types live in a new module,
`src/app/models/triage.py` (`TicketMetadata`, `TriageCategory`, `TriageResult`). A stub
implementation, `FakeTriageClassifier`, was added to `tests/fakes.py` for tests only.

The port is exercised exclusively by `tests/test_triage_port.py` (1 test, passing — confirmed
together with the unrelated `tests/test_services.py` suite: 8 passed). No production code calls the port yet — this is intentional per the
ADR, which scopes this change to the boundary and interface, not to wiring an LLM call into the
request path.

## 2. Import-boundary fitness function (Step 2)

A `[tool.importlinter]` section was added to `pyproject.toml` with two `forbidden` contracts:

- **`services depend only on ports`**: `app.services` may not import `app.adapters`, `app.db`,
  `app.api`, `fastapi`, `sqlalchemy`, `psycopg`, or `alembic`.
- **`ports has no inward dependency on the rest of the app`**: `app.ports` may not import
  `app.services`, `app.adapters`, `app.db`, or `app.api`.

Supporting pieces: `scripts/check_imports.py` (runnable check), a new pre-commit hook
`import-linter`, and a new `Makefile` target `check-imports`.

**Self-check performed and reverted.** To prove the contract actually catches a violation (not just
that it runs), `import sqlalchemy` was temporarily added to the top of
`src/app/services/ingest.py`, the check was run, and the addition was reverted — `git diff`
confirmed empty afterward. Captured output on the violating code:

```
services depend only on ports BROKEN
ports has no inward dependency on the rest of the app KEPT

Contracts: 1 kept, 1 broken.

----------------
Broken contracts
----------------

services depend only on ports
-----------------------------

app.services is not allowed to import sqlalchemy:

-   app.services.ingest -> sqlalchemy (l.1)
```

Clean-state re-run after reverting:

```
services depend only on ports KEPT
ports has no inward dependency on the rest of the app KEPT

Contracts: 2 kept, 0 broken.
```

## 3. Threat model (Step 3.1)

`docs/security/threat-model.md` (20 lines) names four OWASP LLM Top-10 risks relevant to this
codebase and states their status:

- **LLM10 (Unbounded Consumption)** — already satisfied by the existing
  `BodySizeLimitMiddleware`; no new code needed for this change.
- **LLM02 (Sensitive Information Disclosure)** — this change's chosen guardrail (see Step 3.2b
  below).
- **LLM01 (Prompt Injection)** — preparation only: `TriageClassifierPort`'s two-argument signature
  keeps report content and ticket metadata as separate, typed arguments rather than one blob, so a
  future caller is structurally discouraged from concatenating untrusted text into a single prompt
  string. No prompt-injection defense is implemented yet, since nothing calls an LLM yet.
- **LLM06 (Excessive Agency)** — forward-looking: the port's return type, `TriageResult`, is a
  closed, typed structure with no action-capable fields (no field that triggers a write, a
  notification, or an external call), so there is no agency to restrict yet.

The document also covers trust boundaries and a Lethal Trifecta analysis, concluding that the
external-output/mutation-channel vertex is architecturally closed today: there is no channel
through which processing a bug report causes an external write (no outbound HTTP, no email, no
ticket creation), since no code calls the AI port yet.

## 4. Settings secret hygiene + negative test (Step 3.2b — the chosen guardrail, LLM02)

`src/app/core/config.py`: `Settings.database_url` changed from `str` to `pydantic.SecretStr`, and
`model_config` gained `SettingsConfigDict(hide_input_in_errors=True)`.

Three call sites updated to call `.get_secret_value()` instead of using the field directly:
`src/app/db/session.py`, and both the offline and online migration paths in
`src/app/db/migrations/env.py`. This was confirmed working against a real PostgreSQL: `alembic
upgrade head` succeeded, `alembic current` reported `0001 (head)`, and the 8 integration tests
passed.

A new test module, `tests/test_settings_secrets.py`, adds two tests:

- **(a)** A fake credential (`"super-secret-password"`) is absent from both `repr()` and `str()` of
  a `Settings` instance and from a `caplog`-captured log line; pydantic's `**********` mask is
  present instead.
- **(b)** A forced `ValidationError` — built by passing a dict where a `SecretStr` is expected, with
  the fake secret embedded in the dict's own text — does not leak the secret into
  `str(exc_info.value)`.

**Negative-control proof that the guardrail is load-bearing.** `hide_input_in_errors=True` was
temporarily commented out, which made test (b) fail:

```
AssertionError: assert 'super-secret-password' not in '1 validatio.../string_type'
  'super-secret-password' is contained here:
    ={'bad': 'super-secret-password'}, input_type=dict]
```

Restoring `hide_input_in_errors=True` made the test pass again (`1 passed`), with the real
`ValidationError` message confirmed to read only `Input should be a valid string
[type=string_type]` — no echoed input.

`.env.example` was confirmed to hold only fake placeholder values (`bugtriage`/`bugtriage`, the
local Compose defaults) — independently confirmed safe by the `detect-secrets` baseline in Step 5
below.

## 5. SAST + secrets scan (Step 3.2 continued)

`ruff`'s `[tool.ruff.lint]` gained `extend-select = ["S"]` (the bandit-equivalent rule set), plus a
`per-file-ignores` entry scoping `S101` (assert-in-tests, the normal pytest idiom) to `tests/**`
only — not a blanket suppression.

Six findings surfaced, all resolved:

- **One real fix**: `src/app/api/errors.py` had an `assert isinstance(...)` used only for mypy
  type-narrowing; it was replaced with `typing.cast`, which carries no runtime-stripping risk under
  `-O` (an `assert` does).
- **The rest were false positives**, each given a targeted, commented `# noqa` at the exact
  offending line (never a blanket suppression):
  - `S608` in `tests/integration/test_postgres.py` — the interpolated column names are hardcoded
    literals, never untrusted input.
  - `S603` in `tests/test_db_models.py` and, newly surfaced during this pass, two more in
    `scripts/crap.py` — all three build fixed argument lists from `sys.executable`, with no shell
    and no untrusted input.
  - `S105` in `tests/test_errors_and_lifespan.py` and `tests/test_settings_secrets.py` —
    deliberately "secret-looking" fixture strings used only to prove they don't leak, not real
    credentials.

**Update (2026-12-09): `bandit` added as its own tool, alongside `ruff`'s `S` rules.** The
course material requires `bandit` by its literal name, not just an equivalent ruleset, so it was
added as a second, independent SAST tool on top of the `ruff` `S` rules above (design.md
Decision 9's amendment has the reasoning). It was installed into `.venv` and run manually first,
scoped to production code: `bandit -r src/app`. Output:

```
Run started:2026-12-09 21:45:59.610123+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 471
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 0

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 0
		Medium: 0
		High: 0
```

Clean — no findings, confirming `ruff`'s `S` rules already caught the one real issue in
`src/app` (the `errors.py` `assert`, above) and nothing in `src/app` slipped past both tools.
No `# nosec` suppressions were needed. `bandit` was then wired into `make check` as the official
`PyCQA/bandit` pre-commit hook (pinned to release tag `1.9.4`), scoped via `files: ^src/app/` so
it does not re-scan `tests/`, where `ruff`'s `S` findings are already handled via `# noqa` — a
second suppression convention over the same fixtures would be duplicate noise, not added safety.
`bandit` was added to `requirements-dev.txt` and to the `mypy`/`pytest` hooks'
`additional_dependencies` lists, per the established convention.

A secrets scan was added: the `Yelp/detect-secrets` pre-commit hook (v1.5.0), with a generated
`.secrets.baseline`. The scan found 7 pre-existing matches, all individually reviewed and confirmed
non-secret — no blanket suppression:

- The documented local-dev sample `DATABASE_URL` as it appears in `.env.example`, `AGENTS.md`, and
  `README.md`.
- The CI-only throwaway Postgres credentials in `.github/workflows/ci.yml`.
- The test fixture strings from Step 4 and this step.

## 6. Full verification log

Run personally by the orchestrator after all task groups landed, including the `AGENTS.md` and
`context/` updates (Step 4, below):

```
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check yaml...............................................................Passed
check toml...............................................................Passed
check for added large files..............................................Passed
check for merge conflicts................................................Passed
detect private key.......................................................Passed
Detect secrets...........................................................Passed
ruff check...............................................................Passed
ruff format...............................................................Passed
mypy......................................................................Passed
block .env files.....................................(no files to check)Skipped
pytest....................................................................Passed
CRAP gate (CC^2 * (1 - cov)^3 + CC <= 10)................................Passed
import-linter (architecture boundaries)..................................Passed
```

Test counts:

- `make test` → 167 passed, 10 deselected (integration, run separately).
- `make test-integration` (against a real `bug-triage-db-1` PostgreSQL container) → 10 passed.

**One worth-noting hiccup, not a real failure.** The very first `make check` run after the
`AGENTS.md`/`context/` edits landed had `Detect secrets` exit 3, with the message "The baseline file
was updated. Probably to keep line numbers of secrets up-to-date. Please `git add
.secrets.baseline`". This is `detect-secrets`' normal self-correcting behavior: editing unrelated
parts of already-scanned files shifts the line numbers of already-known, already-reviewed matches,
and the hook rewrites the baseline to keep those line numbers current, then asks for the updated
baseline to be staged. Re-running the check immediately afterward passed clean. This is expected
pre-commit-hook behavior, not a defect, and required no further investigation.

## 7. AGENTS.md + context/ refresh (Step 4 prep)

`AGENTS.md` gained:

- A note that `make check` now also covers import-linter and SAST/secrets scanning.
- Two new links under "Architecture & Context Navigation": `docs/adr/` and
  `docs/security/threat-model.md`.
- A new top-level "Security constraints" section with four explicit bans — no unauthorized
  installs/slopsquatting, no reading or committing `.env` files or hardcoding secrets, no
  `shell=True`/`eval`/unsafe deserialization, no suppressing real SAST or secret findings — each
  cross-referencing `.claude/rules/project.md`.

`context/` was fully refreshed: `signatures.md` regenerated from the AST scan; `modules.md`,
`dependencies.md`, `architecture.md`, and `conventions.md` updated by hand for the new modules,
imports, and tooling introduced by this change. `verify_context.py` was run and returned `PASS`.
