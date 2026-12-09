# Audit of the HW#2 tests

## 1. Seams

Method: read every test file in `tests/`, grep for imports of `_`-prefixed names from `app.*`, and for
asserts on SQL text.

| Seam | Used by | Verdict |
|---|---|---|
| HTTP API (`TestClient`, repository replaced via `dependency_overrides`) | `test_bug_reports_api.py`, `test_errors_and_lifespan.py`, `test_health.py` | Good: behavior through the public interface. |
| Services `ingest`, `get_report` with the `ReportRepository` port and `InMemoryReportRepository` | `test_services.py` | Good. |
| `PgReportRepository` public methods `add`, `get`, `commit` | `test_pg_storage_errors.py` | Good: results and translated errors; stubs only replace the `Session` boundary. |
| `PgReportRepository` against `FakeSession` | `test_pg_repository.py` | **Weak**: asserts SQL substrings (`ON CONFLICT (source, external_id) DO NOTHING`, `bug_reports.external_id = 'ext-1'`), the statement count, and relies on queued results popped in call order. It checks how the query is written, not what is stored. |
| ORM metadata | `test_db_models.py` | Acceptable: checks the declared schema, not private code. |

Findings:

- No test imports a private (`_`-prefixed) name from `app.*`; `_to_read`, `_guarded`, `_add` are only
  exercised through `PgReportRepository.add/get/commit`.
- Interaction asserts (`repo.calls == ["add", "commit"]`, event order `commit` before
  `response.start`) are kept on purpose: the order is the contract "stored before 202".
- `get_repository` (session per request, always closed) is overridden in every API test, so no unit
  test exercises it.

## 2. "Returned nothing" litmus test and extra mutants

Method: a script (kept outside the repo) copies the repo into a scratch directory, replaces one
function body at a time with `return None`, runs `pytest -x -q`, then restores it. Extra mutants
(swapped fields, inverted condition, dropped call) are applied the same way.

22 mutants (17 `return None`, 5 extra). 20 killed, **2 survived**. Classification of a kill:
*clear* = an assertion about behavior fails; *exception* = the suite fails, but through an
exception raised by the framework (`TypeError` on unpacking `None`, `ResponseValidationError`, no
response) and not through an assert that states the expected behavior.

| Mutant | Result | First failure | Action (task 1.5) |
|---|---|---|---|
| `return None`: `ingest` | killed, exception | `TypeError: cannot unpack NoneType` (API layer) | direct service test of the returned `(report, created)` |
| `return None`: `get_report` | killed, clear | `assert 404 == 503` | none |
| `return None`: `create_bug_report` | killed, exception | `ResponseValidationError` | accepted: happy-path asserts exist and run after the framework error; see note |
| `return None`: `read_bug_report` | killed, exception | `ResponseValidationError` | accepted, same |
| `return None`: `get_repository` | **SURVIVED** | none (95 passed) | new unit test for `get_repository` |
| `return None`: `storage_unavailable_handler` | killed, exception | no response | accepted: 503 tests exist |
| `return None`: `Pg.add` / `Pg._add` | killed, exception | `TypeError` unpacking | assert the returned values first |
| `return None`: `Pg.get` | killed, clear | `assert None is not None` | none |
| `return None`: `Pg.commit` | killed, clear | `DID NOT RAISE StorageUnavailable` | none |
| `return None`: `_to_read` | killed, exception | `AttributeError` on `.id` | assert the returned type and fields first |
| `return None`: `_guarded` | killed, exception | `TypeError` unpacking | direct test: returns the call's value, translates connectivity errors |
| `return None`: `health` | killed, exception | `ResponseValidationError` | accepted: `test_health` asserts the body |
| `return None`: `BodySizeLimit.__call__` / `_reject` | killed, exception | no response | accepted: 413 tests exist |
| `return None`: `validation_error_handler` | killed, exception | no response | accepted: 422 tests exist |
| `return None`: `get_settings` | killed, clear | `DID NOT RAISE RuntimeError` | none |
| swap `title`/`description` in `_to_read` | killed, clear | `'it broke' == 'Boom'` | none |
| invert `if created` in `ingest` | killed, clear | event order assert | none |
| drop `repo.commit()` in `ingest` | killed, clear | event order assert | none |
| drop `session.close()` in `get_repository` | **SURVIVED** | none | same new `get_repository` test |
| drop the `source` filter of the duplicate lookup | killed, clear, but only by a SQL-string assert | `assert "bug_reports.source = 'sentry'" in <SQL>` | integration test: same `external_id`, two sources, not a duplicate; then drop the SQL-string asserts |

Note on "accepted": for endpoint and middleware mutants the suite still fails, only the failure
text is the framework's. These are not rewritten, to keep the diff small; the real gaps are the
survivors and the places where a stub-only test would pass on wrong behavior.


## 3. Fixes and re-run (task 1.5)

Changes (tests only, nothing under `src/`):

- `tests/test_get_repository.py` (new): `get_repository` yields a repository on the session and closes
  it after normal use, on `close()` and when an error is thrown in.
- `tests/test_services.py`: `ingest` returns `(BugReportRead, True)` with every input field equal, so a
  `None` return now fails an assertion.
- `tests/test_pg_repository.py`: result type and fields are asserted before unpacking; SQL-text asserts,
  statement counts and the dialect helper were removed.
- `tests/integration/test_postgres.py`: same `external_id` under two sources: two reports, a repeat of
  either source gives `200` with that source's id, row count stays 2. This replaces the SQL-string
  assert for the duplicate lookup.

Re-run of the same 22 mutants (integration tests included, real PostgreSQL): **22 of 22 killed**,
0 survived. Checked independently: the new `ingest` test and the new `get_repository` tests fail when
run alone against their own mutant and pass on the real code. `make test`: 99 passed;
`make test-integration`: 8 passed; `make check`: all hooks pass.

Caveat: the "drop `source` filter" mutant is now killed only by the integration test, so it is caught
by `make test-integration` and CI, not by plain `make test`.

## 4. Property selection

No sanitizer-idempotence property (`f(f(x)) == f(x)` for a sanitizer) is written: the project has no
sanitizer, and adding one only to test it would be speculative. The input policy is reject, not
normalise: a value is stored unchanged or refused with `422`. The `f(f(x)) == f(x)` idea is applied
where it is meaningful, to POST then GET (`f` returns the stored input fields, so feeding them back
changes nothing).
