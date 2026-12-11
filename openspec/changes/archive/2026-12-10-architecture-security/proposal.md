# Proposal

## Why

Weeks 3-4 bring a concrete LLM/AI module and new external dependencies into this service. Nobody
has written down where the AI boundary sits, there is no automated check stopping `services/` from
reaching into infrastructure, and the one piece of configuration that carries a credential
(`DATABASE_URL`) can leak its value through a validation error or a log line. Homework 4 asks for
an ADR, a deterministic fitness function that makes the layering rule enforceable, a threat model,
and one real LLM-relevant guardrail with a negative test — all before any AI code lands, so a future
coding agent inherits a boundary instead of having to invent one under pressure.

## What Changes

- Add `docs/adr/0001-architecture-and-ai-boundary.md`: records the existing `api -> services ->
  ports <- adapters/db` structure as the project's hexagonal layering (no renames), and decides to
  add a Protocol-based port for the future AI module before any concrete LLM dependency exists.
- Add a `TriageClassifierPort` Protocol to `src/app/ports.py` (new DTOs in a new
  `src/app/models/triage.py`): untrusted ticket text is a separate argument from trusted metadata,
  and the return value is a strictly-typed Pydantic result, never free text. Add a stub/fake
  implementation to `tests/fakes.py` and a unit test that exercises it. No production code calls
  this port yet (Week 3 wires it in).
- Add an automated architecture-boundary fitness function (`import-linter`), configured in
  `pyproject.toml`, wired into `make check` through pre-commit, with two `forbidden` contracts
  naming the real module names (`app.services`, `app.adapters`, `app.db`, `app.api`, `app.ports`).
  Capture a one-time manual self-check (temporary forbidden import, confirm the failure, revert).
- Add `docs/security/threat-model.md`: the 3-4 most relevant OWASP Top 10 for LLMs (2025) threats
  for this project plus the Lethal Trifecta analysis, trust boundaries, and which trifecta vertex is
  architecturally broken by design. References the existing `BodySizeLimitMiddleware` (413 over
  256 KB, already implemented and tested) as satisfying the input-size-limit guardrail (LLM10).
- Harden settings for the chosen guardrail (LLM02, Sensitive Information Disclosure):
  `Settings.database_url` becomes `pydantic.SecretStr` with `hide_input_in_errors=True`; the three
  call sites that currently read it as a plain string switch to `.get_secret_value()`. Add a
  negative test proving the credential value never appears in a triggered validation error or in a
  logged/repr'd `Settings` object.
- Run a SAST/secrets pass (ruff's bandit-equivalent `S` rules extending the existing `ruff-check`
  hook, plus a dedicated secrets scanner) wired into `make check`; it must be clean.
- Update `AGENTS.md`: state that `make check` now also covers the architecture-boundary and
  SAST/secret checks, link to `docs/adr/` and `docs/security/threat-model.md`, and add explicit
  security bans for the coding agent.
- Capture evidence (self-check failure output, SAST/secrets clean output, final verification log)
  in `report.md`, alongside the standard three files, following the `test-hardening` precedent.

## Capabilities

### New Capabilities
- `configuration-secrecy`: the service's configuration never reveals a secret value in an error or
  in a log, even when configuration loading fails.

### Modified Capabilities
<!-- None: no existing spec'd endpoint behavior changes. -->

## Out of Scope

- Any concrete LLM/embedding call, RAG, MCP tools, evals (Weeks 3-5).
- Wiring `TriageClassifierPort` into a live endpoint or worker; the port is scaffolding only.
- Active prompt-injection defenses beyond separating untrusted ticket text from trusted metadata in
  the port's signature (LLM01 is preparation only, per the assignment's guardrail menu).
- Renaming or restructuring `src/app/`; the existing folder names stay as they are.
- Rate limiting, authentication (a separate, already-deferred change).
- Reimplementing the existing body-size-limit guardrail (`BodySizeLimitMiddleware`); this change
  only documents and references it.
- Opening the pull request or assigning `@larchanka` as reviewer — that needs the user's explicit
  go-ahead later; this change only drafts the PR description content as a task.
- Re-running mutation testing or the CRAP gate (already covered by `test-hardening`); no new
  endpoints, no schema changes.

## Impact

- Code: `src/app/core/config.py`, `src/app/db/session.py`, `src/app/db/migrations/env.py`,
  `src/app/ports.py`, new `src/app/models/triage.py`, `tests/fakes.py`, new tests.
- Docs (new): `docs/adr/0001-architecture-and-ai-boundary.md`, `docs/security/threat-model.md`.
- Docs (amended): `AGENTS.md`, refreshed `context/`.
- Tooling: `pyproject.toml` (`[tool.importlinter]`, `[tool.ruff.lint] select`),
  `.pre-commit-config.yaml` (new `import-linter` local hook, new secrets-scanner hook),
  `requirements-dev.txt`, new `scripts/check_imports.py`, new `Makefile` target `check-imports`.
- Evidence docs in this change folder: `proposal.md`, `design.md`, `tasks.md`, `report.md`.
