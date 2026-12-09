# Report

## Counterexamples (red run)

Integration property `tests/integration/test_properties_pg.py::test_stored_report_reads_back_equal_and_is_stable`
(real PostgreSQL, `max_examples=200`, NUL allowed in every text field). Run on the unfixed code:

Hypothesis' shrunk "Falsifying example" (verbatim; `# or any other generated value` marks parts that
did not matter):

```
Failing test case: test_stored_report_reads_back_equal_and_is_stable(
    pg_schema='it_776ee707c6f24114aec7ba964dc07b21',
    report=BugReportCreate(
        kind=<Kind.BUG: 'bug'>,  # or any other generated value
        source=<Source.SENTRY: 'sentry'>,  # or any other generated value
        title='0',  # or any other generated value
        description='\x00',
        occurred_at=datetime.datetime(2000, 1, 1, 0, 0, tzinfo=datetime.timezone.utc),  # or any other generated value
        severity=None,  # or any other generated value
        stack_trace=None,  # or any other generated value
        external_id=None,  # or any other generated value
    ),
)
```

- Observed: `POST /bug-reports` returned `500` (`Internal Server Error`); the assertion that failed was
  `(500, 'Internal Server Error')` not in `(200, 202)`.
- Explanation: PostgreSQL text columns cannot hold U+0000; the driver raises `DataError`, which is
  neither a validation error (`422`) nor `StorageUnavailable` (`503`), so it surfaces as `500`.
- Shrunk to `description`, not `title`: NUL in `description` is the same gap, so the fix (task 3.3)
  must cover every text field (`title`, `description`, `severity`, `stack_trace`, `external_id`),
  not only `title`. The existing test `test_nul_character_in_title_is_currently_500` covers `title`.
- Nothing other than NUL was found: the control property
  `test_stored_report_without_nul_reads_back_equal_and_is_stable` (same strategy, NUL excluded,
  200 examples) passes against PostgreSQL, including odd UTC offsets, emoji, combining marks, newlines.
- Test design note: the database is shared by all examples and `(source, external_id)` is unique, so the
  integration property prefixes `external_id` with a fresh uuid per example. Without it the first draft
  failed on `external_id='0'` (an earlier example's row returned as a duplicate); that was a test bug,
  not a product bug.
- Unit properties (in-memory fake, 200 examples each) found no counterexample in 10 runs
  (default seed, `--hypothesis-seeds 1..8`, and the `ci` profile).

## Pin: regression tests red on the unfixed code (task 3.2)

New `tests/test_nul_regression.py` (deterministic, in-memory fake, no PostgreSQL): for each of
`title`, `description`, `severity`, `stack_trace`, `external_id` and each of the values
`"\x00"` (the shrunk case), `"before\x00after-SECRET-TEXT"`, `"\x00lead"`, `"trail\x00"`:
API gives `422`, `repo.calls == []`, the body has only `loc`/`msg`/`type` and does not contain the
submitted text; the model raises `ValidationError`. Plus `test_shrunk_case_description_nul_only`
and a control (`"a\\u0000b"`, a backslash sequence, is accepted unchanged).
The unit property `test_nul_anywhere_is_422_otherwise_accepted_unchanged` and the `@example` of the
shrunk payload on both properties were added too; the integration test
`test_nul_character_in_title_is_currently_500` became
`test_nul_character_in_title_is_rejected_with_422_and_not_stored` (expects `422`, row count unchanged).

Run on the unfixed `src/` (before 3.3): `42 failed, 112 passed` in `make test`, all in the new
tests, for the right reason:

- API tests (21): `assert 202 == 422` (the fake accepts a NUL and stores it).
- Model tests (20): `Failed: DID NOT RAISE ValidationError`.
- Unit property: `Failing explicit example` for the shrunk payload (`description='\x00'`), same cause.
- Control test (5 parametrized) passed. No import or typo errors.
- Integration (real PostgreSQL), unfixed: `assert 500 == 422` for the renamed test and for the
  explicit `@example` of the property.

Strategy change needed by the fix: after the fix `BugReportCreate` cannot hold a NUL, so a strategy
that builds the model with NUL would fail while generating. `tests/strategies.py` now has
`report_payload(allow_nul=...)` (raw JSON bodies, validated by the system under test) and `has_nul`;
`bug_report_create()` no longer takes `allow_nul`.

## Fix (task 3.3)

Root cause fixed at the input boundary: a `field_validator` on the five text fields of
`BugReportCreate` rejects U+0000 (message `must not contain NUL characters`, no input echoed), so the
existing handler turns it into `422`. Only `src/app/models/bug_report.py` changed.

## No defensive masking (task 3.4)

`git diff -- src` (the complete diff):

```diff
--- a/src/app/models/bug_report.py
+++ b/src/app/models/bug_report.py
-from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
+from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
@@ class BugReportCreate(BaseModel):
     external_id: str | None = Field(default=None, min_length=1, max_length=255)

+    @field_validator(
+        "title", "description", "severity", "stack_trace", "external_id", mode="after"
+    )
+    @classmethod
+    def _reject_nul(cls, value: str | None) -> str | None:
+        # PostgreSQL text cannot hold U+0000; reject it at the boundary (422).
+        if value is not None and "\x00" in value:
+            raise ValueError("must not contain NUL characters")
+        return value
```

Checks:

- No new `try`/`except`: none in the diff (grep for `try|except` on added lines: no match).
- No `return None` guard: the validator returns the value unchanged; the only `None` handling is
  `value is not None` before the check.
- No catching of `DataError`/`IntegrityError` or any storage error: the repository and adapter are
  untouched (`git diff --stat -- src` shows one file).
- No stripping or replacing of NUL: invalid input is rejected, valid input is returned as is (the
  property "otherwise accepted unchanged" checks this).
- `validation_error_handler`, `storage_unavailable_handler` and `api/` are untouched.
- The `ValueError` is raised on a pydantic validation path, so the error is a normal `422`.

## Green run (tasks 3.3 and 3.5)

After the fix, `max_examples=200`, `deadline=None`:

- `make test`: 154 passed, 10 deselected (integration), 15 s.
- `make test-integration` (`DATABASE_URL=postgresql+psycopg://bugtriage:bugtriage@localhost:5433/bugtriage`):
  10 passed, 154 deselected, 20 s.
- Re-run with other seeds (`--hypothesis-seed`), no new counterexample:

| seed | unit properties (`tests/test_properties.py`) | integration properties (`test_properties_pg.py`) |
|------|----------------------------------------------|--------------------------------------------------|
| 11 | 9 passed, 11.0 s | 2 passed, 19.0 s |
| 222 | 9 passed, 11.0 s | 2 passed, 18.2 s |
| 3333 | 9 passed, 11.3 s | 2 passed, 17.9 s |
| 44444 | 9 passed, 11.0 s | 2 passed, 19.7 s |

- Hypothesis statistics (default seed): the NUL integration property and the unit property each ran
  `200 passing, 0 failing, 11 invalid` examples (invalid = filtered draws).
- `make check`: all hooks passed (ruff check, ruff format, mypy, pytest).

## CRAP

`scripts/crap.py` (pre-push hook `crap`): CRAP = CC^2 * (1 - coverage)^3 + CC per function in `src/app`;
CC from radon, line coverage of the unit tests from coverage.py; fails above 10.

Top 15 of 32 functions (sorted by CRAP):

| function | CC | coverage % | CRAP |
|---|---|---|---|
| `api/body_limit.py:BodySizeLimitMiddleware.__call__` | 6 | 100.0 | 6.00 |
| `api/errors.py:validation_error_handler` | 5 | 100.0 | 5.00 |
| `api/body_limit.py:limited_receive` | 4 | 100.0 | 4.00 |
| `models/bug_report.py:BugReportCreate._reject_nul` | 3 | 100.0 | 3.00 |
| `services/ingest.py:ingest` | 2 | 100.0 | 2.00 |
| `main.py:lifespan` | 2 | 100.0 | 2.00 |
| `api/bug_reports.py:read_bug_report` | 2 | 100.0 | 2.00 |
| `api/bug_reports.py:create_bug_report` | 2 | 100.0 | 2.00 |
| `api/body_limit.py:guarded_send` | 2 | 100.0 | 2.00 |
| `adapters/pg_repository.py:_guarded` | 2 | 100.0 | 2.00 |
| `adapters/pg_repository.py:PgReportRepository.get` | 2 | 100.0 | 2.00 |
| `adapters/pg_repository.py:PgReportRepository._add` | 2 | 100.0 | 2.00 |
| `db/session.py:get_session_factory` | 1 | 50.0 | 1.12 |
| `db/session.py:get_engine` | 1 | 50.0 | 1.12 |
| `services/retrieval.py:get_report` | 1 | 100.0 | 1.00 |

Total: 32 functions; maximum CRAP 6.00 (`BodySizeLimitMiddleware.__call__`, CC 6, 100% covered). No
function exceeds 10. Lowest coverage: `db/session.py` `get_engine` and `get_session_factory` (50%,
CRAP 1.12).

Gate proof (scratch copy): an untested function `tangled` with 12 nested ifs (CC 13, 6.7% covered)
gives CRAP 150.40; `python scripts/crap.py` printed `FAIL: core/config.py:tangled CRAP 150.40 > 10`
and exited 1.

Independent re-check (second run, hook environment): real code: 32 functions, max CRAP 6.00, exit 0.
With an untested `tangled()` (11 nested ifs) added to a scratch copy: `FAIL: services/retrieval.py:tangled
CRAP 127.29 > 10`, exit 1. Note: `radon` and `coverage` are installed only in the pre-commit hook
environment, so `scripts/crap.py` runs through `pre_commit run crap --all-files --hook-stage pre-push`
(or `make check`), not from the plain `.venv`.
