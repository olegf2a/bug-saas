# Design

## Context

The repository already has the layering this homework asks for, just under its existing names:
`api/` (HTTP, composition root) -> `services/` (business logic; depends only on `ports.py`) ->
`ports.py` (Protocols) <- `adapters/` + `db/` (infrastructure implementing the ports). This mapping
is itself part of the ADR's Decision section (task 1.1); nothing in `src/app/` is renamed or moved.
`services/ingest.py` and `services/retrieval.py` already import only `app.models.*` and `app.ports`;
`adapters/pg_repository.py` imports `app.db.models` and `app.ports`. There is no AI/LLM dependency
yet, and no automated check stops a future change from importing FastAPI or SQLAlchemy into
`services/`. `Settings.database_url` is a plain `str`, so pydantic's default error formatting and
any naive `logger.info("%s", settings)` can leak the credential. `.pre-commit-config.yaml` already
runs `ruff-check`, `ruff-format`, `mypy --strict`, a local `block-env-files` hook, and two
`stages: [pre-push]` local hooks (`pytest`, `crap`); `make check` runs every hook via
`pre-commit run --all-files --hook-stage pre-push`.

## Goals / Non-Goals

**Goals:**
- Write down, once, why the layering exists and where the future AI module plugs in, so a later
  agent does not re-propose a different shape.
- Make "`services` must not import infrastructure" a command that fails loudly and names the
  offending import chain, not a convention someone has to remember.
- Close one real, demonstrable secret-leak path (`DATABASE_URL`) with a test that would fail on the
  old code and passes on the new code.
- Leave a typed seam for the triage classifier that cannot accidentally gain tool or network access
  through its own signature.

**Non-Goals:**
- Building, calling or mocking a real LLM; everything about `TriageClassifierPort` stays unused by
  production code in this change.
- A general-purpose secrets-redaction framework; this change fixes the one credential that exists.
- Moving code between folders; the "layers" are a renaming exercise in the ADR text only.

## Layer mapping (ADR content, restated here for the fitness function)

```
api/        HTTP, composition root            (depends on services, ports, adapters+db for wiring)
services/   business logic (domain+application) (depends ONLY on ports.py)
ports.py    Protocols                          (depends on nothing in app.* except models/)
adapters/   infrastructure: implements ports    (depends on ports.py, db/)
db/         infrastructure: SQLAlchemy/Alembic  (depends on ports.py for StorageUnavailable)
models/     Pydantic DTOs, shared by api/services/ports (no behavior, no I/O)
```

The import-linter contracts (Decision 3) encode exactly the two arrows that must never appear:
`services -> {adapters, db, api}` and `ports -> {services, adapters, db, api}`.

## Decisions

**1. ADR scope and shape.** `docs/adr/0001-architecture-and-ai-boundary.md`, 30-60 lines, sections
`Status: Accepted`, `Context`, `Decision`, `Consequences`, `Rejected Alternatives` (1-2). The
`Decision` section states the layer mapping above as settled, and separately decides to add
`TriageClassifierPort` now, before a concrete LLM SDK exists, so the first real adapter has a
contract to implement rather than inventing one while also wiring up a vendor SDK. Alternative
rejected: write a full target-architecture document (as `add-core-module/design.md` does for its
future slices) instead of a short ADR — rejected because the assignment asks for a decision record,
not a design spec, and a 30-60 line ADR is easier for a future agent to re-read before touching the
boundary than a multi-page design doc.

**2. `TriageClassifierPort` shape.** New DTOs in `src/app/models/triage.py` (mirrors the existing
`models/bug_report.py` pattern: DTOs live in `models/`, not in `ports.py`):
- `TicketMetadata`: trusted, structured fields already known to the system before any LLM call
  (`source: Source`, `kind: Kind`, `occurred_at`) — never derived from the untrusted text itself.
- `TriageCategory` (`StrEnum`): a closed set of outcomes (e.g. `bug`, `feature_request`,
  `duplicate`, `needs_info`, `unknown`).
- `TriageResult` (`BaseModel`): `category: TriageCategory`, `confidence: float` (0..1),
  `priority: Literal["low", "medium", "high", "critical"]`. No free-text field.
`src/app/ports.py` adds only the Protocol, alongside `ReportRepository`:
  `TriageClassifierPort.classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult`.
`ticket_text` (untrusted) and `metadata` (trusted) are separate positional arguments on purpose —
this is the syntactic expression of "quarantined LLM": the signature itself prevents a future
adapter from silently folding trusted and untrusted content into one prompt-building string before
the port even sees it is two different kinds of input. Alternative rejected: one combined DTO
(`TriageRequest` holding both the text and the metadata) — rejected because it hides the
trust-boundary distinction behind a single object a careless adapter could serialize whole into a
prompt; two arguments force the caller to notice it is handling two different trust levels.

**3. Import-linter contracts.** `pyproject.toml`:

    [tool.importlinter]
    root_package = "app"

    [[tool.importlinter.contracts]]
    name = "services depend only on ports"
    type = "forbidden"
    source_modules = ["app.services"]
    forbidden_modules = ["app.adapters", "app.db", "app.api", "fastapi", "sqlalchemy", "psycopg", "alembic"]

    [[tool.importlinter.contracts]]
    name = "ports has no inward dependency on the rest of the app"
    type = "forbidden"
    source_modules = ["app.ports"]
    forbidden_modules = ["app.services", "app.adapters", "app.db", "app.api"]

Two `forbidden` contracts rather than one `layers` contract: a `layers` contract expresses a total
order (every higher layer may import every lower one); here `adapters` and `db` are infrastructure
siblings, not strictly "below" `api`, and `api` is allowed to import `adapters`/`db` only for
dependency-injection wiring (`get_repository` in `api/bug_reports.py`), which a strict `layers`
contract would also have to special-case. Two explicit `forbidden` contracts say exactly the two
things that must never happen, with no implicit ordering to get wrong. Alternative rejected: a
single `layers` contract covering the whole package — rejected for the reason above; revisit if a
third layer (e.g. `workers/`) is added later and the ordering becomes simple enough to express as
one contract.

**4. Running import-linter.** Add `scripts/check_imports.py`: puts `src` on `sys.path` (mirrors how
`pytest` resolves `app.*` via `pythonpath = ["src"]` in `pyproject.toml`, which import-linter's own
process does not pick up automatically) and calls import-linter's CLI programmatically, exiting with
its status code. A new local pre-commit hook `import-linter` (no explicit `stages:`, so it runs
under plain `pre-commit` and under `make check`'s pre-push run alike) calls
`python scripts/check_imports.py`, with `additional_dependencies: [import-linter]`. A `Makefile`
target `check-imports` calls the same script directly, for fast local iteration. This mirrors the
existing `scripts/crap.py` + `crap` local hook + nothing-fancy wrapper pattern already in the repo.
Alternative rejected: an inline `entry: "env PYTHONPATH=src lint-imports"` string in
`.pre-commit-config.yaml` — rejected because pre-commit hook `entry` strings are not guaranteed to
expand shell-style environment prefixes identically across platforms, and the repo already has a
working precedent (`scripts/crap.py`) for a thin Python wrapper instead.

**5. One-time manual self-check (not a permanent test).** Temporarily add `import sqlalchemy` to
the top of `src/app/services/ingest.py`, run `make check`, confirm `lint-imports` fails and names the
`app.services -> sqlalchemy` (or `-> app.db`/`-> app.adapters`, whichever is added) import chain in
its output, then revert the import (`git diff` empty afterwards). The failing output is captured
verbatim in `report.md` as evidence; it is not committed as a pytest test, per the assignment.

**6. Threat model content.** `docs/security/threat-model.md` (15-30 lines) names: LLM10 (Unbounded
Consumption — already satisfied by the existing `BodySizeLimitMiddleware`, 413 over 256 KB, no new
code needed), LLM02 (Sensitive Information Disclosure — the guardrail this change implements), LLM01
(Prompt Injection — prep only, satisfied today by `TriageClassifierPort`'s two-argument signature),
and one more judged relevant given the planned worker/tool-calling future (e.g. LLM06, Excessive
Agency, since a triage worker will eventually act on classifier output). Trust boundaries: untrusted
input is ingested ticket/alert text (`title`, `description`, `stack_trace`); private data lives in
the `bug_reports` table in PostgreSQL (may hold secrets or PII per `openspec/config.yaml`'s
constraints); the only external output channel today is the read-only HTTP response to
`GET /bug-reports/{id}` — there is no channel yet through which processing a bug report causes the
system to write anywhere else (no auto-reply, no ticket-system mutation, no tool calls). The vertex
of the Lethal Trifecta that is architecturally broken (by design, not by accident) is the
external-output/mutation-channel vertex: `TriageClassifierPort.classify` returns a closed, typed
`TriageResult` and nothing in its signature lets an implementation call a tool, write a file, or make
a network request as a side effect of classification — so even once Week 3 wires in a real adapter,
untrusted ticket text reaching the classifier still cannot, through this port, reach an external
mutation channel. This is restated, not contradicted, by future changes that add a mutation channel
deliberately (e.g. auto-commenting on a Jira ticket) — such a change must re-examine this vertex.

**7. Settings secrecy.** `Settings.database_url: SecretStr` (from `pydantic`), plus
`model_config = ConfigDict(hide_input_in_errors=True)`. Three call sites switch from
`get_settings().database_url` to `get_settings().database_url.get_secret_value()`:
`src/app/db/session.py:12` (`create_engine`), `src/app/db/migrations/env.py:13` (offline mode) and
`:23` (online mode). `SecretStr` reprs/strs as a fixed-length mask regardless of content, which is
why it is chosen over an explicit redaction helper. Alternative rejected: a hand-written
`redact(value: str) -> str` helper called at each log/error site — rejected because it depends on
every call site remembering to call it (exactly the class of bug this change exists to close),
whereas `SecretStr` makes the unredacted value structurally harder to obtain (only
`.get_secret_value()` returns it, and that method name does not read like something you'd pass to
`logger.info` by accident).

**8. Negative test design for the settings guardrail.** Two assertions, at least one of which must
force an actual validation failure (per the assignment: "force a settings validation failure
and/or log/repr the Settings object"):
- Repr/log check: build a `Settings` instance directly with a known fake credential value (bypassing
  env vars), then assert the fake value is absent from both `repr(settings)` and `str(settings)`,
  and that a masked placeholder (`SecretStr`'s fixed mask) is present instead; also capture a log
  line that interpolates the `Settings` object (e.g. via `caplog`) and assert the fake value is
  absent from the captured text.
- Forced validation failure: construct `Settings` with a `database_url` value that fails type
  validation (not a `str`/`SecretStr`-coercible value) but whose own string representation embeds a
  recognizable fake-secret substring (so the test can prove that substring specifically does not leak
  into the raised error's text); assert the substring is absent from `str(exc_info.value)`. Exact
  fixture is an implementation detail; the required property is: the chosen fixture would have
  leaked the substring before this change's `hide_input_in_errors=True` and the field-type change, and
  does not leak it after.
Both halves use a literal fake value (e.g. `"super-secret-password"`), never a real credential and
never a value that could be mistaken for a production secret.

**9. SAST.** Extend the existing `ruff-check` hook rather than add a new linter: add `"S"` (the
bandit-equivalent ruleset) to `select` under a new `[tool.ruff.lint]` table in `pyproject.toml`. No
new pre-commit hook, no new dependency. Alternative rejected: add `bandit` as a separate hook —
rejected because it duplicates most of what `S` already checks while adding a second tool to
maintain and a second place findings can be suppressed; `ruff-check` is already in the hook chain
and already has `--fix` wired in for auto-fixable findings.

**Amendment (2026-12-09): `bandit` added after all, scoped to `src/app`.** The duplication
reasoning above was not wrong — `bandit -r src/app` was run and came back clean (`ruff`'s `S`
rules had already found and fixed the one real issue, the `assert` in
`src/app/api/errors.py`), confirming the two tools do cover the same ground on this codebase.
`bandit` is added anyway, as the official `PyCQA/bandit` pre-commit hook (pinned to the
`1.9.4` release tag), for a reason the original decision didn't weigh: this is a study project
whose course material names `bandit` specifically, by its literal tool name, as a SAST tool to
know. Satisfying that requirement equivalently (via `ruff`'s `S` ruleset) is not the same as
satisfying it literally for a learner who needs to recognize and operate the named tool itself,
and running both side by side — one ruleset reimplemented inside a linter, one standalone
reference implementation — has its own pedagogical value in seeing where they agree. To keep the
duplication cost the original decision warned about as small as possible, the new hook is scoped
to production code only (`files: ^src/app/` in `.pre-commit-config.yaml`), matching the Risks
note below that any finding under `src/app` must be fixed, not ignored; it does not re-scan
`tests/`, where `ruff`'s `S` findings are already handled via `# noqa`, avoiding a second
suppression convention over the same fixtures for no added safety benefit. `bandit` is added to
`requirements-dev.txt` and to the `mypy`/`pytest` hooks' `additional_dependencies` lists per the
Workflow rule, same as `import-linter` and `detect-secrets` before it.

**10. Secrets scanner.** Add the `Yelp/detect-secrets` pre-commit hook (an official hook repo, the
same pattern as `ruff-pre-commit` and `mirrors-mypy`) with a generated `.secrets.baseline` committed
at the repo root. `detect-secrets` also goes into `requirements-dev.txt` so a contributor can run
`detect-secrets scan` locally to regenerate the baseline when a genuinely new non-secret high-entropy
string is added (e.g. a new UUID fixture). Per the already-decided Workflow rule, `detect-secrets`
(and `import-linter`) are also added to the `mypy` and `pytest` hooks' `additional_dependencies`
lists, even though neither package is imported by `src/` or `tests/` code today — harmless, and kept
for literal compliance with the stated rule; flagged as a question for the user below. Alternative
rejected: `gitleaks` — rejected because it ships a Go binary rather than a Python package, breaking
the repo's consistent "hooks are Python, deps go in `additional_dependencies`" convention, and a
Yelp/detect-secrets baseline file is easier to review in a pull request than a gitleaks allow-list.

**11. AGENTS.md.** Additive edits only: the "Verification commands" intro notes `make check` now
also covers the architecture-boundary and SAST/secret checks; a new line under "Architecture &
Context Navigation" links `docs/adr/` and `docs/security/threat-model.md`; a new short list of
security bans (no unauthorized package installs without checking existence/age/reputation, no
reading or committing `.env` or hardcoding secrets, no `shell=True`/`eval`/unsafe deserialization,
no suppressing security findings) is added as its own subsection, cross-referencing
`.claude/rules/project.md` rather than duplicating its stack rules.

## Risks / Trade-offs

- [Enabling ruff's `S` rules may surface pre-existing findings] -> e.g. `S101` (`assert` used) is
  common in `tests/`; fix by `per-file-ignores` scoped to `tests/` for rules that are a known,
  accepted pattern there (asserts in tests are the pytest idiom), not by disabling `S` broadly. Any
  finding under `src/app/` must be fixed, not ignored.
- [`detect-secrets` baseline can go stale or hide a real secret inside an "approved" line] -> the
  baseline only suppresses previously-reviewed, specific line hashes; a changed line re-triggers a
  scan; review the baseline diff in any pull request that touches it.
- [Adding `import-linter`/`detect-secrets` to `mypy`/`pytest` hook dependencies is not mechanically
  necessary, since neither is imported by `src/`/`tests/`] -> done anyway per the stated Workflow
  rule; harmless (unused dependency in an isolated hook venv), called out for the user's awareness.
- [`TriageClassifierPort`'s typed result is a guess at Week 3's real needs] -> acceptable: nothing
  depends on it yet, and changing a Protocol's shape before anything implements it is cheap.
- [The threat model names a vertex as "broken" based on today's code, not a hypothetical future
  worker] -> explicit non-goal above: a later change that adds a real external-mutation channel must
  re-examine this claim; it is not meant to survive untouched past Week 3/4.
- [classify is synchronous; a future async-route caller would block the event loop] -> deliberately
  deferred: nothing calls the port yet, so there's no async/threadpool decision to make prematurely;
  Week 3's first real adapter must choose an async port variant or threadpool/worker execution
  before wiring classify into an async route.
