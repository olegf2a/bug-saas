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
