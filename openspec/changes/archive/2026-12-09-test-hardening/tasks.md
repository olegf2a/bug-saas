## 1. Audit of HW#2 tests (Step 1)

- [x] 1.1 Grep the tests for imports of private names (`_`-prefixed from `app.*`) and for SQL-string asserts; list findings in `audit.md`. Verify: `audit.md` has a "Seams" section.
- [x] 1.2 Write the scratch litmus script (scratchpad, not committed) that, per target function, replaces the body with `return None` in a repo copy and runs `pytest -x -q`. Targets: `ingest`, `get_report`, `create_bug_report`, `read_bug_report`, `PgReportRepository.add/get/commit`, `_to_read`, `_guarded`, `health`, `BodySizeLimitMiddleware`, `validation_error_handler`, `storage_unavailable_handler`, `get_repository`. Verify: the real tree is unchanged (`git status` clean).
- [x] 1.3 Add extra mutants beyond `return None`: swapped `title`/`description` in `_to_read`, inverted `if created`, dropped `session.close()`. Verify: results recorded.
- [x] 1.4 Write the results table in `audit.md` (function, mutation, suite result, clear/vague/survived, fix). Verify: every target has a row.
- [x] 1.5 For each survived or vaguely failing mutant, add or tighten a test first (red against the mutant, green against the real code), through the public seam. Replace SQL-string asserts in `tests/test_pg_repository.py` with result checks or integration tests. Verify: rerun the litmus script; no survivors.

## 2. Property-based tests

- [x] 2.1 Add `hypothesis` to `requirements-dev.txt` and the pytest hook's `additional_dependencies`; append `.hypothesis/` to the git ignore file (append only, with the Edit tool); add a Hypothesis settings profile in `tests/conftest.py` (bounded `max_examples`, no deadline, fixed seed in CI). Verify: `make test` collects and `git status` shows no `.hypothesis/`.
- [x] 2.2 Strategies in `tests/strategies.py`: valid `BugReportCreate` with arbitrary Unicode and special characters (quotes, `<script>`, emoji, combining marks, newlines), any aware datetime, optional fields; NUL excluded here. Verify: strategy output always validates.
- [x] 2.3 **Roundtrip:** for any valid report, `BugReportCreate.model_validate_json(r.model_dump_json()) == r`; and ingest then get on the in-memory fake returns a `BugReportRead` whose input fields equal the input. Verify: `make test`.
- [x] 2.4 **Idempotence of ingest:** for any report with an `external_id`, ingesting it N times creates one row, returns one id, and calls `commit` once; reports without `external_id` create N rows. Verify: `make test`.
- [x] 2.5 **Bounds:** for any length 0..10^6 (string built from a drawn length and one drawn character) on `title`, `description`, `stack_trace`, `severity`, `external_id`: the model either accepts it unchanged (length within the limit) or raises a validation error; never truncates. Through the API with sizes up to about 300 KB (including multibyte characters): `202`/`200`, a structured `422` with only `loc`/`msg`/`type` and no echoed input, or `413`; never a 5xx. Verify: `make test`.
- [x] 2.6 Note in `audit.md`: a sanitizer-idempotence property (`f(f(x))==f(x)`) is not applicable (no sanitizer exists; policy is reject, not normalize). Verify: note present.
- [x] 2.7 Integration property test (`integration` marker, few examples): arbitrary valid text (NUL allowed) posted to real PostgreSQL then read back must be equal. Expected red: Hypothesis finds the NUL-in-title `500` and shrinks it; save the counterexample for the report. Verify: fails before group 3, passes after.

## 3. Counterexample, pinning and root-cause fix

- [x] 3.1 Run the properties with 200 examples (unit with the fake, integration on real PostgreSQL; both `max_examples=200`). Record the shrunk counterexample(s) exactly as Hypothesis prints them in `report.md`. Expected: NUL in `title`; if the generator finds something else (for example a whitespace-only title or ` `), that is the case to fix, and the spec delta is adjusted to match. Verify: red run saved in `report.md`.
- [x] 3.2 Pin it: one explicit regression unit test per shrunk value (named for the case, no randomness), plus the same value as `@example(...)` on the property. Verify: the regression test fails on the current code for the stated reason (not an import error).
- [x] 3.3 Fix the root cause at the input boundary: reject the value in `BugReportCreate` validation (`422`), for every text field that can carry it. Verify: regression test, unit properties and integration property are green; the old integration "gap (500)" test now expects `422`.
- [x] 3.4 No defensive masking: review the diff and confirm it adds no `try/except` around the failing call, no `if not x: return None`, no catching `DataError`/`IntegrityError` into a generic response, and no silent stripping. Verify: `git diff` check recorded in `report.md`.
- [x] 3.5 Re-run the properties with a different seed (and 200 examples); no new counterexample. If one appears, repeat 3.1 to 3.4 for it. Verify: green run recorded.

## 4. Mutation check

- [x] 4.1 Manual mutant gate. Apply each mutant to the real file one at a time, run `make test` (the command from `AGENTS.md`), require a failure, then undo it (`git diff` empty between mutants). Mutants:
  - `body_limit.py`: `declared > self.max_bytes` to `>=`; `received > self.max_bytes` to `>=`; `MAX_BODY_BYTES` 256 to 255 KB.
  - `models/bug_report.py`: `title` `max_length` 200 to 201; `min_length=1` to `0`; `external_id` `max_length` 255 to 256; `description` 20000 to 20001.
  - `services/ingest.py`: `if created:` to `if not created:`; remove `repo.commit()`.
  - `api/bug_reports.py`: remove `response.status_code = 200` for duplicates; `404` to `200` for a missing report.
  - `adapters/pg_repository.py`: swap `title` and `description` in `_to_read`; drop the `source` filter in the duplicate lookup; remove `session.close()` in `get_repository`.
  Verify: a table in `mutation.md` (mutant, file, killed by which test, or SURVIVED).
- [x] 4.2 For every surviving mutant, add the missing assert or test first, confirm it kills the mutant, then restore the code. Verify: re-run the survivor, now killed.
- [x] 4.3 Optional: run `mutmut run` on `services/`, `models/` and `api/body_limit.py` outside pre-commit (not committed as a dependency). Record the Mutation Score and the remaining survivors in `mutation.md`; kill meaningful ones. Verify: score recorded before and after.

## 5. CRAP gate and wrap-up

- [x] 5.0 CRAP metric (`CC^2 * (1 - coverage)^3 + CC`): add `scripts/crap.py` (radon for cyclomatic complexity, coverage.py JSON for per-function coverage over the unit tests; fails when any function in `src/app` exceeds 10) and a `repo: local` pre-push hook in `.pre-commit-config.yaml` with `radon` and `coverage` only in the hook's `additional_dependencies`. Verify: `make check` runs it and passes; a table of per-function CRAP is recorded in `report.md`; a deliberately complex untested function makes the hook fail (checked on a scratch copy).

- [x] 5.1 Refresh `context/` (signatures, modules, conventions) and run `python3 $S/verify_context.py --root .` (must print `PASS`).
- [x] 5.2 Run `make check` and `make test-integration`. Verify: both pass.

## 6. Delivery (pull request)

- [x] 6.1 Work stays on branch `feature/test-hardening`; commits are small and focused (audit, property tests, regression test plus fix, mutation gate, context refresh), each ending with the required attribution line. Verify: `git log main..HEAD` reads as a story.
- [x] 6.2 Collect the PR evidence in `report.md`: the invariants and the logic of each property, the counterexample(s) Hypothesis found (shrunk form, from the red run), the root cause and the fix (with the no-masking diff check), the mutant table and mutation score. Verify: every PR section below has a source in `report.md`.
- [x] 6.3 Capture the terminal log of the final run (`make test` with the Hypothesis statistics, `make test-integration`, `make check`) and the unit and integration test counts. Verify: the log shows all unit and property-based tests passing.
- [x] 6.4 Ask the user before pushing; then push the branch and open a pull request into `main` with `gh pr create`. The description contains: (1) which invariant each property test checks, in short; (2) which counterexample or edge case the generator found; (3) how the root cause was fixed, without defensive masking; (4) the terminal log of the passing run, plus the `make check` summary and test counts required by `AGENTS.md`; and ends with the required attribution line. Verify: the PR URL opens and all four sections are present.
