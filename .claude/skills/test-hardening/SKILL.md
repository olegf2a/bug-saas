---
name: test-hardening
description: "Use when the user asks to harden tests, add property-based tests, run the 'returned nothing' litmus test or a mutant gate, find edge cases with Hypothesis, or check that tests would catch regressions. Manual workflow: audit seams, litmus test, Hypothesis properties, pin and fix counterexamples at the root cause, mutant gate, CRAP, evidence."
metadata:
   version: 1.0.0
---

# Test hardening

Prove that the suite would notice a broken implementation, then close the gaps test-first.
Manual workflow: never wired into hooks, Makefile or CI. Worked example in this repo:
`openspec/changes/test-hardening/` (audit.md, report.md, mutation.md). Templates for those files:
[report-templates.md](references/report-templates.md).

## 1. Audit the seams

- Tests use public seams only: HTTP API, services, repository port. Grep tests for imports of
  `_`-prefixed names from `app.*`; there must be none.
- Flag asserts on SQL text, statement counts or call order that only mirror the implementation.
  Keep order asserts only when the order is the contract (for example "stored before 202").
  Replace flagged asserts with result checks or an integration test on real PostgreSQL.
- Record seams and findings in `audit.md` (Seams section).

## 2. "Returned nothing" litmus test

Replace one function body at a time with `return None` in a scratch copy, run the suite, restore.

```bash
python3 .claude/skills/test-hardening/scripts/litmus.py --repo . \
  --config .claude/skills/test-hardening/scripts/targets.example.json \
  --python .venv/bin/python --env DATABASE_URL=... \
  --test-cmd ".venv/bin/python -m pytest -x -q -m 'integration or not integration' -p no:cacheprovider --tb=line"
```

Copy `targets.example.json` and adapt it (`return_none` targets and `text` mutants). Interpret each result:

- **killed, clear**: an assertion about behavior failed. Good.
- **killed by framework exception** (`TypeError` unpacking `None`, `ResponseValidationError`, no
  response): the suite fails, but no assert states the expected behavior. Add a direct assert of the
  returned value/type at the seam; for endpoint and middleware targets accept it if behavior tests exist.
- **survived**: the test gap is real. Fix test-first through the public seam: write the test, show it
  fails against the mutant and passes on the real code, then re-run the litmus script.

Use `--test-cmd` with the integration marker when adapters are targets: the unit suite alone leaves
some mutants to the integration suite. The script exits 1 if any mutant survives.

## 3. Hypothesis properties

Pick invariants that are meaningful; skip the rest and say why in `audit.md` (for example no
sanitizer exists, so `f(f(x)) == f(x)` for a sanitizer is not applicable).

- **Roundtrip**: `Model.model_validate_json(m.model_dump_json()) == m`; ingest then get returns the input fields.
- **Idempotence** `f(f(x)) == f(x)`: POST then GET; repeated ingest with the same `external_id` makes one row, one id, one commit.
- **Boundary invariants**: for every length 0..10^6 a field is accepted unchanged or rejected with a structured 422; never truncated, never a 5xx.

Project conventions:
- Profiles live in `tests/conftest.py` (200 examples, no deadline, fixed seed in CI); strategies in `tests/strategies.py`.
- Build huge strings from a drawn length and one drawn character, not per-character generation.
- Write NUL and other control or bidi characters as escapes (`"\x00"`, `"‮"`), never raw (ruff PLE2502).
- Unit properties run on the in-memory fake (no network, no database). Integration properties
  (marker `integration`, few examples, real PostgreSQL) check what the fake cannot, for example what
  the database can store. Shared database across examples: make unique keys unique per example.
- Run with 200 examples and with other seeds (`--hypothesis-seed N`); record statistics.

## 4. Pin and fix a counterexample

1. Save Hypothesis' shrunk "Falsifying example" verbatim (report.md).
2. Pin it: a named deterministic regression test (no randomness) plus the same value as `@example(...)` on the property.
3. Red first: run on the unfixed code and show it fails for the right reason (`assert 202 == 422`, `DID NOT RAISE`), not an import error or typo.
4. Fix the ROOT CAUSE at the boundary (here: model validation, so a normal 422), for every field that can carry the value, not only the one that shrunk.
5. Re-run properties with other seeds; a new counterexample restarts the loop.

Forbidden defensive masking: empty or broad `try/except`; an `if not x: return None` guard; catching
storage errors (`DataError`, `IntegrityError`) into a generic response; silently stripping or replacing input.

Diff checklist (`git diff -- src`): no added `try`/`except` (grep added lines); no `return None` guard;
adapter, handlers and storage untouched; no stripping/replacing, with a property that valid input is
returned unchanged; the error is a normal 422 and does not echo the input. Record the diff in report.md.

## 5. Mutant gate

Apply mutants one at a time to a scratch copy: `>` to `>=`, constants and limits (200 to 201 and
199), removed lines, inverted conditions, swapped fields, removed calls (commit, close, filters,
`on_conflict`). Add them as `text` entries in the targets JSON. Run the project test command
(`make test`; add the integration suite for adapter mutants). Every mutant must fail the suite.
For each survivor add the missing assertion first, confirm it kills the mutant, then re-run.
Optional: mutmut in a separate scratch virtualenv, never a repo dependency
([mutmut.md](references/mutmut.md)); record the score before and after and judge each survivor
equivalent or not (equivalent: no observable difference, for example `False` to `None` used only in truthiness checks).

## 6. CRAP

Run `make crap` (hook environment with radon and coverage). CRAP = CC^2 * (1 - coverage)^3 + CC,
unit-test coverage, threshold 10 (rule in `.claude/rules/project.md`). Record the top functions.

## 7. Evidence and delivery

- `audit.md`: seams, litmus table (mutant, result, first failure, action), fixes, re-run, property selection.
- `report.md`: counterexample verbatim, pin, fix diff, no-masking checks, green runs with seeds, CRAP table.
- `mutation.md`: mutant table before/after, totals, new tests, mutmut score.
- PR description sections: invariant each property checks; counterexample the generator found; root-cause fix without masking; terminal log of the passing run (`make test`, `make test-integration`, `make check`, test counts).
- Commits are small and focused and end with the attribution line required by project rules and the
  session. Refresh `context/` as the project rules require.

## 8. Subagents

Delegate writing and running tests, but verify yourself: re-run the suites, re-run a survivor's
mutant against the new test alone, read the `src` diff, run `make check`. A subagent's "make check
passed" is not evidence. Lint can fail only at commit time on new files; check them explicitly.

## 9. Safety

- Never mutate the real tree; the script works on a scratch copy outside the repo.
- Never commit a red test silently (a pinned red test is committed together with its fix, or say so).
- Ask the user before pushing.
