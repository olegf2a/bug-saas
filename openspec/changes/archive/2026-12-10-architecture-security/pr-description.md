## Summary

Architecture & Security Baseline for the AI Incident & Bug Triage service: an ADR fixing the
layer boundaries and the AI integration point, an automated check that enforces those boundaries,
a short threat model for the upcoming LLM integration, and one implemented guardrail (with a
negative test proving it works) against the highest-priority risk the threat model identified.

## 1. Архитектура и ADR

`docs/adr/0001-architecture-and-ai-boundary.md` records the decision: `app.services` stays free of
any dependency on `app.adapters`, `app.db`, `app.api`, or the frameworks/drivers behind them
(`fastapi`, `sqlalchemy`, `psycopg`, `alembic`), and future AI/LLM calls go through a new port
rather than being called directly from a service.

That port is `TriageClassifierPort` (`src/app/ports.py`, a `typing.Protocol`), alongside the
existing `ReportRepository` port. Its request/response types live in a new module,
`src/app/models/triage.py` (`TicketMetadata`, `TriageCategory`, `TriageResult`). A stub,
`FakeTriageClassifier`, was added to `tests/fakes.py` and is exercised by a new test module,
`tests/test_triage_port.py` (1 test, passing — confirmed together with the unrelated
`tests/test_services.py` suite: 8 passed). No production code calls the port yet — that is
intentional; this change fixes the boundary and interface, not the integration itself.

## 2. Проверка границ

Boundaries are enforced automatically with **import-linter** (`[tool.importlinter]` in
`pyproject.toml`, run via a new pre-commit hook and `make check-imports`), with two contracts:

- `app.services` may not import `app.adapters`, `app.db`, `app.api`, `fastapi`, `sqlalchemy`,
  `psycopg`, or `alembic`.
- `app.ports` may not import `app.services`, `app.adapters`, `app.db`, or `app.api`.

The check was proven to actually catch a violation, not just run successfully: `import sqlalchemy`
was temporarily added to `src/app/services/ingest.py`, producing:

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

The change was reverted (`git diff` confirmed empty), and the clean-state run is:

```
services depend only on ports KEPT
ports has no inward dependency on the rest of the app KEPT

Contracts: 2 kept, 0 broken.
```

## 3. Безопасность

`docs/security/threat-model.md` names the relevant OWASP LLM Top-10 risks for this codebase:

- **LLM10 (Unbounded Consumption)** — already covered by the existing `BodySizeLimitMiddleware`.
- **LLM02 (Sensitive Information Disclosure)** — the guardrail implemented in this change (below).
- **LLM01 (Prompt Injection)** — preparation only: `TriageClassifierPort` keeps report content and
  ticket metadata as separate typed arguments, discouraging a future caller from concatenating
  untrusted text into one prompt string.
- **LLM06 (Excessive Agency)** — forward-looking: `TriageResult` is a closed, typed return with no
  action-capable fields, so there is nothing for an agent to over-act on yet.

**Guardrail implemented — LLM02, settings secret hygiene.** `Settings.database_url`
(`src/app/core/config.py`) changed from `str` to `pydantic.SecretStr`, with
`SettingsConfigDict(hide_input_in_errors=True)`. All three call sites (`src/app/db/session.py` and
both paths of `src/app/db/migrations/env.py`) now call `.get_secret_value()`; confirmed working
against a real PostgreSQL (`alembic upgrade head`, `alembic current` → `0001 (head)`, 8 integration
tests passing).

**Negative test proving the guardrail is load-bearing** (`tests/test_settings_secrets.py`):
temporarily removing `hide_input_in_errors=True` made the forced-`ValidationError` test fail by
leaking the fake secret into the exception text:

```
AssertionError: assert 'super-secret-password' not in '1 validatio.../string_type'
  'super-secret-password' is contained here:
    ={'bad': 'super-secret-password'}, input_type=dict]
```

Restoring the setting made it pass again, with the real error message confirmed to read only
`Input should be a valid string [type=string_type]`.

SAST (`ruff`'s bandit-equivalent `S` rules, repo-wide) **and** `bandit` itself (scoped to `src/app`,
added as a second, literally-named tool for this study project's pedagogical value, deliberately
overlapping with `ruff`'s `S` rules — `bandit -r src/app` runs clean, no findings) and a secrets
scan (`Yelp/detect-secrets`, with a reviewed `.secrets.baseline`) were also added; all `ruff`
findings were resolved (one real fix in `src/app/api/errors.py`, the rest targeted false-positive
suppressions reviewed individually — no blanket ignores).

## 4. Лог верификации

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
bandit (SAST on src/app, in addition to ruff's S rules)..................Passed
mypy......................................................................Passed
block .env files.....................................(no files to check)Skipped
pytest....................................................................Passed
CRAP gate (CC^2 * (1 - cov)^3 + CC <= 10)................................Passed
import-linter (architecture boundaries)..................................Passed
```

Test counts:

- `make test` → 167 passed, 10 deselected (integration, run separately).
- `make test-integration` (real PostgreSQL container) → 10 passed.

Note: the first `make check` run after the `AGENTS.md`/`context/` updates saw `detect-secrets` exit
3 asking to re-stage its baseline (its normal self-correcting behavior when unrelated edits shift
line numbers of already-reviewed matches) — re-running immediately passed clean. See
`openspec/changes/architecture-security/report.md` for full evidence and detail on every step
above.

## Test plan

- [x] `make check` passes end to end (see verification log above).
- [x] `make test` — 167 passed, 10 deselected.
- [x] `make test-integration` against a real PostgreSQL container — 10 passed.
- [x] Import-linter self-check (introduce a violation, confirm it's caught, revert).
- [x] Negative-control test for the secret-hygiene guardrail (remove the fix, confirm the test
      fails for the right reason; restore it, confirm it passes).

---

Targets `main` from `feature/architecture-security`. Please add `@larchanka` as a reviewer.
