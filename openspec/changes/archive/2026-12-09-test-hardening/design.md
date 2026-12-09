# Design

## Approach

Test-first throughout: every behavior change starts with a failing test (red), then the smallest fix
(green). No production code changes unless a test demands one.

## Decisions

1. **Litmus test by scratch copy.** A script (kept in the scratchpad, not committed) copies the repo,
   replaces one function body at a time with `return None`, runs `pytest -x -q`, records the result,
   and restores. Alternative: `mutmut` from the start; heavier, and planned for the later step.
   The real working tree is never mutated.
2. **Seams.** Tests go through the HTTP API, the services, and the `ReportRepository` port.
   `PgReportRepository` behavior is verified against real PostgreSQL in `integration` tests; unit
   tests with a stub `Session` may stay only if they check results, not SQL text or statement order.
   Alternative: keep SQL-string asserts; rejected because they break on any harmless rewrite and
   pass on wrong behavior.
3. **Property tests with Hypothesis** use the in-memory fake repository (no network or database),
   so they stay unit tests. Alternative: properties against PostgreSQL; slower, and kept for
   integration only if needed.
4. **Property selection.** Roundtrip (DTO/JSON and ingest to get), ingest idempotence and
   boundary behavior. The sanitizer-idempotence property is skipped: there is no sanitizer, and
   adding one only to test it would be speculative. Boundary policy is reject-with-422, never
   truncate, so the property is "accepted unchanged or a structured error". Huge strings are
   built from a drawn length, not generated per character. Alternative: truncate at the limit;
   rejected because it silently loses data.
5. **NUL handling: reject in the model validation** (`BugReportCreate`), giving `422` through the
   existing handler. Alternatives: strip NUL (silently changes user data); catch the database
   error and return a generic response (defensive masking: hides the cause at the wrong layer).
   The counterexample is found by Hypothesis (200 examples), not assumed; it is pinned as an
   explicit regression test and as an `@example`, then fixed at the cause. A fix that hides the
   symptom (empty `try/except`, `if not x: return None`, catching storage errors into a generic
   response, silent stripping) is rejected in review.
6. **Mutation check** has two levels: manual mutants (one at a time, run with `make test`) and, optionally, `mutmut`, both outside pre-commit (slow); results and survivors are recorded
   in the change folder.

## Risks

- The litmus script may flag tests that fail only with an unclear error (`TypeError` on unpacking
  `None`); fixing them means stronger asserts, not more mocks.
- Hypothesis can be slow or flaky: use `max_examples` limits and no deadlines on I/O-free tests.
