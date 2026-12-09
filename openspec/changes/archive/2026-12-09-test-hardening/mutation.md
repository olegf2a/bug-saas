# Mutation check (task group 4)

Method: every mutant is applied to a scratch copy of the repo (never the real tree), the unit suite
(`pytest -x`) runs first, then the integration suite against real PostgreSQL if the unit suite is green.
A mutant counts as killed when either fails. A run that hangs also counts as killed.

## 4.1 / 4.2 Manual mutant gate

| Mutant | File | Before new tests | After new tests |
|---|---|---|---|
| body_limit: declared > -> >= | `src/app/api/body_limit.py` | KILLED by unit: test_bug_reports_api.py::test_body_exactly_at_limit_accepted | KILLED by unit: test_body_limit.py::test_declared_length_at_limit_reaches_app |
| body_limit: received > -> >= | `src/app/api/body_limit.py` | KILLED by unit: test_bug_reports_api.py::test_body_exactly_at_limit_accepted | KILLED by unit: test_body_limit.py::test_streamed_bytes_exactly_at_limit_pass |
| body_limit: MAX 256K -> 255K | `src/app/api/body_limit.py` | KILLED by unit: test_bug_reports_api.py::test_body_exactly_at_limit_accepted | KILLED by unit: test_body_limit.py::test_default_limit_is_256_kib |
| body_limit: remove content-length block | `src/app/api/body_limit.py` | SURVIVED | KILLED by unit: test_body_limit.py::test_declared_length_over_limit_rejected_before_app_runs |
| body_limit: type != -> == | `src/app/api/body_limit.py` | KILLED by unit: test_bug_reports_api.py::test_oversized_body_with_content_length | KILLED by unit: test_body_limit.py::test_declared_length_over_limit_rejected_before_app_runs |
| model: title max 200 -> 201 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides0] | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides0] |
| model: title max 200 -> 199 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_valid_full | KILLED by unit: test_bug_report_models.py::test_valid_full |
| model: title min 1 -> 0 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides1] | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides1] |
| model: external_id max 255 -> 256 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_external_id_limits | KILLED by unit: test_bug_report_models.py::test_external_id_limits |
| model: external_id min 1 -> 0 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_external_id_limits | KILLED by unit: test_bug_report_models.py::test_external_id_limits |
| model: description max 20000 -> 20001 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides2] | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides2] |
| model: description max 20000 -> 19999 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_valid_full | KILLED by unit: test_bug_report_models.py::test_valid_full |
| model: severity max 50 -> 51 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_severity_limit | KILLED by unit: test_bug_report_models.py::test_severity_limit |
| model: stack_trace max 50000 -> 50001 | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides3] | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides3] |
| model: extra forbid -> ignore | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides10] | KILLED by unit: test_bug_report_models.py::test_invalid_payloads_rejected[overrides10] |
| model: NUL check \x00 -> \x01 | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-title] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-title] |
| model: NUL drop `is not None` operand | `src/app/models/bug_report.py` | KILLED by unit: test_bug_report_models.py::test_external_id_limits | KILLED by unit: test_bug_report_models.py::test_external_id_limits |
| model: NUL validator without title | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-title] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-title] |
| model: NUL validator without description | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-description] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-description] |
| model: NUL validator without severity | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-severity] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-severity] |
| model: NUL validator without stack_trace | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-stack_trace] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-stack_trace] |
| model: NUL validator without external_id | `src/app/models/bug_report.py` | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-external_id] | KILLED by unit: test_nul_regression.py::test_api_rejects_nul_with_422_and_stores_nothing[\x00-external_id] |
| ingest: if created -> if not created | `src/app/services/ingest.py` | KILLED by unit: test_bug_reports_api.py::test_commit_runs_before_response_starts | KILLED by unit: test_bug_reports_api.py::test_commit_runs_before_response_starts |
| ingest: remove repo.commit() | `src/app/services/ingest.py` | KILLED by unit: test_bug_reports_api.py::test_commit_runs_before_response_starts | KILLED by unit: test_bug_reports_api.py::test_commit_runs_before_response_starts |
| retrieval: return None | `src/app/services/retrieval.py` | KILLED by unit: test_bug_reports_api.py::test_get_storage_failure_returns_503 | KILLED by unit: test_bug_reports_api.py::test_get_storage_failure_returns_503 |
| api: remove response.status_code = 200 | `src/app/api/bug_reports.py` | KILLED by unit: test_bug_reports_api.py::test_duplicate_has_no_commit_before_response | KILLED by unit: test_bug_reports_api.py::test_duplicate_has_no_commit_before_response |
| api: 404 branch report is None -> is not None | `src/app/api/bug_reports.py` | KILLED by unit: test_bug_reports_api.py::test_get_existing | KILLED by unit: test_bug_reports_api.py::test_get_existing |
| api: status_code=202 -> 201 | `src/app/api/bug_reports.py` | KILLED by unit: test_bug_reports_api.py::test_valid_report_accepted | KILLED by unit: test_bug_reports_api.py::test_valid_report_accepted |
| api: remove logger.info | `src/app/api/bug_reports.py` | KILLED by unit: test_bug_reports_api.py::test_ingest_logs_no_report_text | KILLED by unit: test_bug_reports_api.py::test_ingest_logs_no_report_text |
| api: remove session.close() | `src/app/api/bug_reports.py` | KILLED by unit: test_get_repository.py::test_yields_pg_repository_and_closes_session_after_use | KILLED by unit: test_get_repository.py::test_yields_pg_repository_and_closes_session_after_use |
| errors: keep input/ctx/url | `src/app/api/errors.py` | KILLED by unit: test_errors_and_lifespan.py::test_422_does_not_echo_input | KILLED by unit: test_errors_and_lifespan.py::test_422_does_not_echo_input |
| pg: swap title/description in _to_read | `src/app/adapters/pg_repository.py` | KILLED by unit: test_pg_repository.py::test_add_new_row | KILLED by unit: test_pg_repository.py::test_add_new_row |
| pg: drop source filter in duplicate lookup | `src/app/adapters/pg_repository.py` | KILLED by integration: integration/test_postgres.py::test_same_external_id_different_source_makes_two_rows | KILLED by integration: integration/test_postgres.py::test_same_external_id_different_source_makes_two_rows |
| pg: created True -> False (insert) | `src/app/adapters/pg_repository.py` | KILLED by unit: test_pg_repository.py::test_add_new_row | KILLED by unit: test_pg_repository.py::test_add_new_row |
| pg: created False -> True (existing) | `src/app/adapters/pg_repository.py` | KILLED by unit: test_pg_repository.py::test_add_duplicate_returns_existing | KILLED by unit: test_pg_repository.py::test_add_duplicate_returns_existing |
| pg: remove on_conflict_do_nothing | `src/app/adapters/pg_repository.py` | KILLED by integration: integration/test_postgres.py::test_repeated_external_id_returns_original_with_one_row | KILLED by integration: integration/test_postgres.py::test_repeated_external_id_returns_original_with_one_row |
| pg: Status.QUEUED.value -> other | `src/app/adapters/pg_repository.py` | KILLED by integration: integration/test_postgres.py::test_post_then_get_round_trip | KILLED by integration: integration/test_postgres.py::test_post_then_get_round_trip |
| pg: _guarded drop InterfaceError | `src/app/adapters/pg_repository.py` | KILLED by unit: test_pg_storage_errors.py::test_interface_error_translated | KILLED by unit: test_pg_storage_errors.py::test_interface_error_translated |

| Totals | Mutants | Killed | Survived | Equivalent |
|---|---|---|---|---|
| Before | 38 | 37 | 1 | 0 |
| After | 38 | 38 | 0 | 0 |

Notes:
- `api: remove logger.info` is not equivalent: `test_ingest_logs_no_report_text` asserts the log line exists, so it was killed.
- `api: remove session.close()` is also killed by an integration run (it exhausts the pool and hangs), but the unit test kills it first.
- Only one survivor before: removing the Content-Length pre-check. Streamed counting still produced a 413, so every HTTP-level test passed; the difference is that the app must never run (or read the body) when the declared length is already too large.

### New tests (4.2)

New file `tests/test_body_limit.py` (drives `BodySizeLimitMiddleware` directly over ASGI):
- `test_declared_length_over_limit_rejected_before_app_runs`: declared limit+1 gives 413 and the inner app is never called (kills the survivor).
- `test_declared_length_at_limit_reaches_app`, `test_unparsable_content_length_falls_back_to_streamed_count`, `test_non_http_scope_passes_through_untouched`: boundary and fallthrough paths.
- `test_rejection_is_a_complete_json_413_response`, `test_default_limit_is_256_kib`: response shape and default limit.
- `test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect`, `test_streamed_bytes_exactly_at_limit_pass`, `test_receive_keeps_reporting_disconnect_after_rejection`, `test_non_http_scope_and_receive_are_forwarded_unchanged`: streaming path (found via mutmut).

## 4.3 mutmut (scratch virtualenv and scratch copy, not a repo dependency)

Scope: `src/app/services`, `src/app/models`, `src/app/api/body_limit.py`; unit tests only (`-m "not integration"`), mutmut 3.10.0, about 2 minutes per run.

| | Mutants | Killed | Survived | Mutation score |
|---|---|---|---|---|
| Before new tests | 83 | 48 | 35 | 57.8% |
| After new tests | 83 | 82 | 1 | 98.8% |

Before: all 35 survivors were in `body_limit.py` (`models/` and `services/` were fully killed). The existing HTTP-level tests never inspect the 413 response headers/body, the default `max_bytes`, the post-rejection disconnect, or the non-HTTP pass-through.

Remaining survivor:
- `BodySizeLimitMiddleware.__call__` mutmut_25 (`rejected = False` to `rejected = None`): equivalent. `rejected` is only used in truthiness checks, and `None` and `False` behave the same.
