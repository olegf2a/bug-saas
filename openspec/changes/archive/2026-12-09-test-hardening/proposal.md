# Proposal

## Why

The core module (HW#2) has passing tests, but nobody has checked whether they would notice a broken
implementation. Some tests assert SQL text and statement order instead of behavior, `get_repository`
has no unit test, and there is a known gap: a NUL character in `title` reaches PostgreSQL and returns
`500`. Homework 3 asks to harden the core with test-first work, property-based tests and proof that
the suite catches hidden regressions, without masking symptoms.

## What Changes

- Audit the HW#2 tests: check that they use public seams only, and run the "returned nothing"
  litmus test (replace one function body at a time with `return None` in a scratch copy of the repo).
  Record results in `audit.md`; fix every gap test-first.
- Add Hypothesis (dev dependency) and property tests for three invariants: roundtrip (DTO/JSON and
  ingest to get, with arbitrary Unicode), ingest idempotence, and field length bounds from 0 to
  10^6 characters (accepted unchanged or a structured `422`, never truncated, never a 5xx).
  A sanitizer-idempotence property is not applicable: the project has no sanitizer.
- Fix the NUL-in-title gap at the input boundary: reject with `422` (not stripped, not caught as a
  `500`). A failing test comes first.
- Run a mutation check on `services/` and `models/`; kill surviving mutants with new tests.
- Out of scope: new endpoints, queue, worker, AI, schema changes, and running mutation tools in
  pre-commit or CI.

## Capabilities

### New Capabilities
<!-- None: this change adds tests and one validation rule. -->

### Modified Capabilities
- `bug-ingestion`: text fields containing a NUL character are rejected with `422`.

## Impact

- Tests: `tests/` (new property tests, rewritten SQL-string asserts), `tests/integration/`.
- Code: `src/app/models/bug_report.py` (NUL validation), nothing else unless the audit finds a bug.
- Dependencies: `hypothesis` in `requirements-dev.txt` and in the pytest hook's
  `additional_dependencies` in `.pre-commit-config.yaml`; `mutmut` is run ad hoc, not committed.
- Docs: `openspec/changes/test-hardening/audit.md`, refreshed `context/`.
