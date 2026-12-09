# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`scripts/check_imports.py`](../scripts/check_imports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main() -> int` | L17 | 2 |

### Types & Interfaces
- `type_alias SRC` (L11)

## [`scripts/crap.py`](../scripts/crap.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `flatten` | `flatten(blocks: list[Any]) -> Iterator[Any]` | L22 | 1 |
| `run_coverage` | `run_coverage(tmp: str) -> dict[str, Any]` | L32 | 1 |
| `main` | `main() -> int` | L67 | 2 |

### Types & Interfaces
- `type_alias MAX_CRAP` (L18)
- `type_alias SRC` (L19)

## [`src/app/adapters/pg_repository.py`](../src/app/adapters/pg_repository.py)

### Classes
- **`class PgReportRepository`** (L41)
  *ReportRepository on PostgreSQL.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_guarded` | `_guarded(call: Callable[[], T]) -> T` | L14 | 3 |
| `_to_read` | `_to_read(row: BugReportRow) -> BugReportRead` | L25 | 2 |
| `PgReportRepository.__init__` | `__init__(self, session: Session) -> None` | L49 | 1 |
| `PgReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L52 | 12 |
| `PgReportRepository._add` | `_add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L55 | 1 |
| `PgReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L84 | 32 |
| `PgReportRepository.commit` | `commit(self) -> None` | L88 | 7 |

## [`src/app/api/body_limit.py`](../src/app/api/body_limit.py)

### Classes
- **`class BodySizeLimitMiddleware`** (L8)
  *Pure ASGI middleware answering 413 for request bodies over `max_bytes`.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `BodySizeLimitMiddleware.__init__` | `__init__(self, app: ASGIApp, max_bytes: int) -> None` | L15 | 1 |
| `BodySizeLimitMiddleware.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L19 | 0 |
| `BodySizeLimitMiddleware._reject` | `_reject(self, send: Send) -> None` | L57 | 1 |

### Types & Interfaces
- `type_alias MAX_BODY_BYTES` (L3)
- `type_alias _BODY` (L5)

## [`src/app/api/bug_reports.py`](../src/app/api/bug_reports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_repository` | `get_repository() -> Iterator[ReportRepository]` | L21 | 1 |
| `storage_unavailable_handler` | `storage_unavailable_handler(request: Request, exc: Exception) -> JSONResponse` | L33 | 0 |
| `create_bug_report` | `create_bug_report(body: BugReportCreate, response: Response, repo: Repo) -> BugReportAccepted` | L51 | 0 |
| `read_bug_report` | `read_bug_report(report_id: UUID, repo: Repo) -> BugReportRead` | L72 | 0 |

## [`src/app/api/errors.py`](../src/app/api/errors.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `validation_error_handler` | `validation_error_handler(request: Request, exc: Exception) -> JSONResponse` | L10 | 0 |

### Types & Interfaces
- `type_alias _KEPT` (L7)

## [`src/app/api/health.py`](../src/app/api/health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `health` | `health() -> HealthResponse` | L9 | 0 |

## [`src/app/core/config.py`](../src/app/core/config.py)

### Classes
- **`class Settings`** (L7)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_settings` | `get_settings() -> Settings` | L14 | 5 |

## [`src/app/db/base.py`](../src/app/db/base.py)

### Classes
- **`class Base`** (L4)

## [`src/app/db/migrations/env.py`](../src/app/db/migrations/env.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run_migrations_offline` | `run_migrations_offline() -> None` | L11 | 1 |
| `run_migrations_online` | `run_migrations_online() -> None` | L22 | 1 |

## [`src/app/db/migrations/versions/0001_create_bug_reports.py`](../src/app/db/migrations/versions/0001_create_bug_reports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `upgrade` | `upgrade() -> None` | L19 | 1 |
| `downgrade` | `downgrade() -> None` | L46 | 0 |

## [`src/app/db/models.py`](../src/app/db/models.py)

### Classes
- **`class BugReportRow`** (L10)
  *Table row of a bug report. Kind, source and status are plain strings (no native enums).*

## [`src/app/db/session.py`](../src/app/db/session.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_engine` | `get_engine() -> Engine` | L10 | 4 |
| `get_session_factory` | `get_session_factory() -> sessionmaker[Session]` | L18 | 1 |

## [`src/app/main.py`](../src/app/main.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `lifespan` | `lifespan(app: FastAPI) -> AsyncIterator[None]` | L15 | 1 |

## [`src/app/models/bug_report.py`](../src/app/models/bug_report.py)

### Classes
- **`class Kind`** (L7)
- **`class Source`** (L12)
- **`class Status`** (L18)
- **`class BugReportCreate`** (L22)
- **`class BugReportRead`** (L45)
- **`class BugReportAccepted`** (L51)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `BugReportCreate._reject_nul` | `_reject_nul(cls, value: str \| None) -> str \| None` | L38 | 0 |

## [`src/app/models/health.py`](../src/app/models/health.py)

### Classes
- **`class HealthResponse`** (L6)

## [`src/app/models/triage.py`](../src/app/models/triage.py)

### Classes
- **`class TicketMetadata`** (L9)
  *Trusted, already-known structured fields about a ticket.*
- **`class TriageCategory`** (L20)
- **`class TriageResult`** (L28)

## [`src/app/ports.py`](../src/app/ports.py)

### Classes
- **`class StorageUnavailable`** (L8)
  *The report store is unreachable or failed; the message never carries report content.*
- **`class ReportRepository`** (L12)
- **`class TriageClassifierPort`** (L31)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L13 | 12 |
| `ReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L22 | 33 |
| `ReportRepository.commit` | `commit(self) -> None` | L26 | 7 |
| `TriageClassifierPort.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L32 | 1 |

## [`src/app/services/ingest.py`](../src/app/services/ingest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ingest` | `ingest(repo: ReportRepository, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L5 | 11 |

## [`src/app/services/retrieval.py`](../src/app/services/retrieval.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_report` | `get_report(repo: ReportRepository, report_id: UUID) -> BugReportRead \| None` | L7 | 3 |

## [`tests/conftest.py`](../tests/conftest.py)

### Types & Interfaces
- `type_alias _COMMON` (L13)

## [`tests/fakes.py`](../tests/fakes.py)

### Classes
- **`class InMemoryReportRepository`** (L8)
- **`class FakeTriageClassifier`** (L39)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `InMemoryReportRepository.__init__` | `__init__(self) -> None` | L9 | 1 |
| `InMemoryReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L14 | 12 |
| `InMemoryReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L32 | 32 |
| `InMemoryReportRepository.commit` | `commit(self) -> None` | L35 | 7 |
| `FakeTriageClassifier.__init__` | `__init__(self, result: TriageResult \| None) -> None` | L40 | 1 |
| `FakeTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L46 | 1 |

## [`tests/integration/conftest.py`](../tests/integration/conftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_clear_caches` | `_clear_caches() -> None` | L20 | 1 |
| `pg_schema` | `pg_schema() -> Iterator[str]` | L27 | 0 |
| `engine` | `engine(pg_schema: str) -> Engine` | L59 | 0 |
| `client` | `client(pg_schema: str) -> Iterator[TestClient]` | L64 | 0 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L17)

## [`tests/integration/test_postgres.py`](../tests/integration/test_postgres.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_body` | `_body() -> dict[str, Any]` | L15 | 27 |
| `_count` | `_count(engine: Engine) -> int` | L27 | 4 |
| `_count_all` | `_count_all(engine: Engine) -> int` | L39 | 1 |
| `test_post_then_get_round_trip` | `test_post_then_get_round_trip(client: TestClient) -> None` | L44 | 0 |
| `test_repeated_external_id_returns_original_with_one_row` | `test_repeated_external_id_returns_original_with_one_row(client: TestClient, engine: Engine) -> None` | L64 | 0 |
| `test_same_external_id_different_source_makes_two_rows` | `test_same_external_id_different_source_makes_two_rows(client: TestClient, engine: Engine) -> None` | L76 | 0 |
| `test_no_external_id_twice_makes_two_rows` | `test_no_external_id_twice_makes_two_rows(client: TestClient, engine: Engine) -> None` | L102 | 0 |
| `test_concurrent_duplicate_posts_create_one_row` | `test_concurrent_duplicate_posts_create_one_row(pg_schema: str, engine: Engine) -> None` | L113 | 0 |
| `test_get_unknown_id_is_404` | `test_get_unknown_id_is_404(client: TestClient) -> None` | L149 | 0 |
| `test_migration_creates_table_constraint_and_index` | `test_migration_creates_table_constraint_and_index(engine: Engine) -> None` | L153 | 0 |
| `test_nul_character_in_title_is_rejected_with_422_and_not_stored` | `test_nul_character_in_title_is_rejected_with_422_and_not_stored(pg_schema: str, engine: Engine) -> None` | L162 | 0 |

## [`tests/integration/test_properties_pg.py`](../tests/integration/test_properties_pg.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_f` | `_f(client: TestClient, report: BugReportCreate) -> BugReportCreate` | L19 | 2 |
| `_check` | `_check(drawn: BugReportCreate) -> None` | L35 | 2 |
| `_row_count` | `_row_count() -> int` | L50 | 1 |
| `_check_payload` | `_check_payload(drawn: dict[str, Any]) -> None` | L55 | 1 |
| `test_stored_report_reads_back_equal_and_is_stable` | `test_stored_report_reads_back_equal_and_is_stable(pg_schema: str, payload: dict[str, Any]) -> None` | L90 | 0 |
| `test_stored_report_without_nul_reads_back_equal_and_is_stable` | `test_stored_report_without_nul_reads_back_equal_and_is_stable(pg_schema: str, report: BugReportCreate) -> None` | L101 | 0 |

## [`tests/strategies.py`](../tests/strategies.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `text` | `text() -> st.SearchStrategy[str]` | L38 | 6 |
| `aware_datetimes` | `aware_datetimes() -> st.SearchStrategy[datetime]` | L64 | 2 |
| `report_payload` | `report_payload() -> st.SearchStrategy[dict[str, Any]]` | L76 | 2 |
| `has_nul` | `has_nul(payload: dict[str, Any]) -> bool` | L97 | 2 |
| `bug_report_create` | `bug_report_create() -> st.SearchStrategy[BugReportCreate]` | L102 | 7 |
| `input_fields` | `input_fields(report: BugReportCreate) -> dict[str, Any]` | L130 | 2 |

### Types & Interfaces
- `type_alias SPECIAL_TEXT` (L12)
- `type_alias _MAX_TITLE` (L27)
- `type_alias _MAX_DESCRIPTION` (L28)
- `type_alias _MAX_SEVERITY` (L29)
- `type_alias _MAX_STACK` (L30)
- `type_alias _MAX_EXTERNAL_ID` (L31)
- `type_alias _SOFT_DESCRIPTION` (L34)
- `type_alias _SOFT_STACK` (L35)

## [`tests/test_body_limit.py`](../tests/test_body_limit.py)

### Classes
- **`class InnerApp`** (L11)
  *ASGI app that answers 200 without ever reading the request body.*
- **`class ReadingApp`** (L98)
  *ASGI app that reads the whole body, then answers 200 (like a real endpoint).*
- **`class PollingApp`** (L149)
  *ASGI app that polls receive() a fixed number of times and keeps the messages.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_drive` | `_drive(scope: Scope, inner: InnerApp, body: bytes, limit: int) -> list[Message]` | L23 | 5 |
| `_http_scope` | `_http_scope(content_length: bytes \| None) -> Scope` | L38 | 4 |
| `_status` | `_status(sent: list[Message]) -> int` | L43 | 7 |
| `test_declared_length_over_limit_rejected_before_app_runs` | `test_declared_length_over_limit_rejected_before_app_runs() -> None` | L51 | 0 |
| `test_declared_length_at_limit_reaches_app` | `test_declared_length_at_limit_reaches_app() -> None` | L58 | 0 |
| `test_unparsable_content_length_falls_back_to_streamed_count` | `test_unparsable_content_length_falls_back_to_streamed_count() -> None` | L65 | 0 |
| `test_non_http_scope_passes_through_untouched` | `test_non_http_scope_passes_through_untouched() -> None` | L72 | 0 |
| `_body_of` | `_body_of(sent: list[Message]) -> bytes` | L79 | 1 |
| `test_rejection_is_a_complete_json_413_response` | `test_rejection_is_a_complete_json_413_response() -> None` | L87 | 0 |
| `_drive_chunks` | `_drive_chunks(chunks: list[bytes], limit: int) -> tuple[list[Message], ReadingApp]` | L114 | 2 |
| `test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect` | `test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect() -> None` | L131 | 0 |
| `test_streamed_bytes_exactly_at_limit_pass` | `test_streamed_bytes_exactly_at_limit_pass() -> None` | L138 | 0 |
| `test_default_limit_is_256_kib` | `test_default_limit_is_256_kib() -> None` | L144 | 0 |
| `test_receive_keeps_reporting_disconnect_after_rejection` | `test_receive_keeps_reporting_disconnect_after_rejection() -> None` | L161 | 0 |
| `test_non_http_scope_and_receive_are_forwarded_unchanged` | `test_non_http_scope_and_receive_are_forwarded_unchanged() -> None` | L180 | 0 |
| `InnerApp.__init__` | `__init__(self) -> None` | L14 | 1 |
| `InnerApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L17 | 0 |
| `ReadingApp.__init__` | `__init__(self) -> None` | L101 | 1 |
| `ReadingApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L104 | 0 |
| `PollingApp.__init__` | `__init__(self, polls: int) -> None` | L152 | 1 |
| `PollingApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L156 | 0 |

## [`tests/test_bug_report_models.py`](../tests/test_bug_report_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `payload` | `payload() -> dict[str, Any]` | L11 | 12 |
| `test_valid_minimal` | `test_valid_minimal() -> None` | L23 | 0 |
| `test_valid_full` | `test_valid_full() -> None` | L32 | 0 |
| `test_max_stack_trace_accepted` | `test_max_stack_trace_accepted() -> None` | L46 | 0 |
| `test_max_description_accepted` | `test_max_description_accepted() -> None` | L52 | 0 |
| `test_min_title_accepted` | `test_min_title_accepted() -> None` | L56 | 0 |
| `test_severity_limit` | `test_severity_limit() -> None` | L60 | 0 |
| `test_external_id_limits` | `test_external_id_limits() -> None` | L66 | 0 |
| `test_every_kind_accepted` | `test_every_kind_accepted(kind: Kind) -> None` | L75 | 0 |
| `test_every_source_accepted` | `test_every_source_accepted(source: Source) -> None` | L80 | 0 |
| `test_non_utc_offset_accepted` | `test_non_utc_offset_accepted() -> None` | L84 | 0 |
| `test_invalid_payloads_rejected` | `test_invalid_payloads_rejected(overrides: dict[str, Any]) -> None` | L107 | 0 |
| `test_read_model_adds_server_fields` | `test_read_model_adds_server_fields() -> None` | L112 | 0 |
| `test_read_created_at_must_be_timezone_aware` | `test_read_created_at_must_be_timezone_aware(created_at: datetime, valid: bool) -> None` | L130 | 0 |

## [`tests/test_bug_reports_api.py`](../tests/test_bug_reports_api.py)

### Classes
- **`class CommitFailingRepository`** (L19)
- **`class GetFailingRepository`** (L25)
- **`class FailingRepository`** (L30)
- **`class _EventRepository`** (L70)
  *Fake that records commit() into a list shared with the ASGI wrapper.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L36 | 0 |
| `client` | `client(repo: InMemoryReportRepository) -> TestClient` | L44 | 0 |
| `_body` | `_body() -> dict[str, Any]` | L48 | 27 |
| `test_valid_report_accepted` | `test_valid_report_accepted(client: TestClient, repo: InMemoryReportRepository) -> None` | L60 | 0 |
| `_recording_client` | `_recording_client(events: list[str], repo: InMemoryReportRepository) -> TestClient` | L82 | 2 |
| `test_commit_runs_before_response_starts` | `test_commit_runs_before_response_starts(repo: InMemoryReportRepository) -> None` | L97 | 0 |
| `test_duplicate_has_no_commit_before_response` | `test_duplicate_has_no_commit_before_response(repo: InMemoryReportRepository) -> None` | L105 | 0 |
| `test_client_supplied_id_rejected` | `test_client_supplied_id_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L119 | 0 |
| `test_oversized_title_rejected` | `test_oversized_title_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L127 | 0 |
| `test_unknown_source_rejected` | `test_unknown_source_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L135 | 0 |
| `test_oversized_body_with_content_length` | `test_oversized_body_with_content_length(client: TestClient, repo: InMemoryReportRepository) -> None` | L142 | 0 |
| `test_oversized_body_without_content_length` | `test_oversized_body_without_content_length(client: TestClient, repo: InMemoryReportRepository) -> None` | L150 | 0 |
| `_sized_body` | `_sized_body(size: int) -> bytes` | L164 | 2 |
| `test_body_exactly_at_limit_accepted` | `test_body_exactly_at_limit_accepted(client: TestClient) -> None` | L172 | 0 |
| `test_body_one_byte_over_limit_rejected` | `test_body_one_byte_over_limit_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L181 | 0 |
| `test_external_id_bounds` | `test_external_id_bounds(client: TestClient, repo: InMemoryReportRepository, external_id: str, status: int) -> None` | L196 | 0 |
| `test_duplicate_returns_200_with_original_id` | `test_duplicate_returns_200_with_original_id(client: TestClient, repo: InMemoryReportRepository) -> None` | L206 | 0 |
| `test_same_external_id_other_source_is_new` | `test_same_external_id_other_source_is_new(client: TestClient) -> None` | L217 | 0 |
| `test_no_external_id_twice_creates_two` | `test_no_external_id_twice_creates_two(client: TestClient) -> None` | L226 | 0 |
| `test_storage_failure_returns_503_without_leak` | `test_storage_failure_returns_503_without_leak() -> None` | L233 | 0 |
| `test_commit_failure_returns_503_not_202` | `test_commit_failure_returns_503_not_202() -> None` | L244 | 0 |
| `test_get_storage_failure_returns_503` | `test_get_storage_failure_returns_503() -> None` | L257 | 0 |
| `test_get_existing` | `test_get_existing(client: TestClient) -> None` | L267 | 0 |
| `test_get_unknown_404` | `test_get_unknown_404(client: TestClient) -> None` | L277 | 0 |
| `test_get_malformed_id_422` | `test_get_malformed_id_422(client: TestClient) -> None` | L281 | 0 |
| `test_get_is_read_only` | `test_get_is_read_only(client: TestClient, repo: InMemoryReportRepository) -> None` | L285 | 0 |
| `test_openapi_lists_endpoints` | `test_openapi_lists_endpoints(client: TestClient) -> None` | L294 | 0 |
| `test_ingest_logs_no_report_text` | `test_ingest_logs_no_report_text(client: TestClient, caplog: pytest.LogCaptureFixture) -> None` | L302 | 0 |
| `CommitFailingRepository.commit` | `commit(self) -> None` | L20 | 6 |
| `GetFailingRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L26 | 33 |
| `FailingRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L31 | 12 |
| `_EventRepository.__init__` | `__init__(self, events: list[str]) -> None` | L73 | 0 |
| `_EventRepository.commit` | `commit(self) -> None` | L77 | 6 |

### Types & Interfaces
- `type_alias TITLE` (L16)

## [`tests/test_config.py`](../tests/test_config.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_loads_database_url_from_env` | `test_loads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L7 | 0 |
| `test_missing_database_url_raises` | `test_missing_database_url_raises(monkeypatch: pytest.MonkeyPatch) -> None` | L15 | 0 |
| `test_get_settings_is_cached` | `test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None` | L21 | 0 |

## [`tests/test_db_models.py`](../tests/test_db_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_bug_reports_columns` | `test_bug_reports_columns() -> None` | L11 | 0 |
| `test_timestamps_are_timezone_aware_and_created_at_has_server_default` | `test_timestamps_are_timezone_aware_and_created_at_has_server_default() -> None` | L41 | 0 |
| `test_no_native_enum_columns` | `test_no_native_enum_columns() -> None` | L49 | 0 |
| `test_unique_constraint_and_index` | `test_unique_constraint_and_index() -> None` | L55 | 0 |
| `test_importing_db_needs_no_database_url` | `test_importing_db_needs_no_database_url() -> None` | L65 | 0 |

### Types & Interfaces
- `type_alias _PG` (L8)

## [`tests/test_errors_and_lifespan.py`](../tests/test_errors_and_lifespan.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `client` | `client() -> Iterator[TestClient]` | L20 | 0 |
| `_payload` | `_payload() -> dict[str, object]` | L26 | 3 |
| `test_422_does_not_echo_input` | `test_422_does_not_echo_input(client: TestClient) -> None` | L38 | 0 |
| `test_422_keeps_loc_and_type` | `test_422_keeps_loc_and_type(client: TestClient) -> None` | L48 | 0 |
| `test_422_cases_still_422` | `test_422_cases_still_422(client: TestClient) -> None` | L58 | 0 |
| `test_openapi_still_documents_422` | `test_openapi_still_documents_422(client: TestClient) -> None` | L66 | 0 |
| `_run_lifespan` | `_run_lifespan() -> None` | L71 | 2 |
| `clean_settings` | `clean_settings() -> Iterator[None]` | L77 | 0 |
| `test_lifespan_fails_without_database_url` | `test_lifespan_fails_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None` | L84 | 0 |
| `test_lifespan_ok_with_database_url` | `test_lifespan_ok_with_database_url(monkeypatch: pytest.MonkeyPatch) -> None` | L92 | 0 |

### Types & Interfaces
- `type_alias SECRET_TITLE` (L15)
- `type_alias SECRET_DESC` (L16)

## [`tests/test_fakes.py`](../tests/test_fakes.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make` | `make() -> BugReportCreate` | L10 | 4 |
| `test_add_new_report_is_queued_and_gettable` | `test_add_new_report_is_queued_and_gettable() -> None` | L22 | 0 |
| `test_same_source_and_external_id_is_idempotent` | `test_same_source_and_external_id_is_idempotent() -> None` | L30 | 0 |
| `test_same_external_id_other_source_creates_new` | `test_same_external_id_other_source_creates_new() -> None` | L40 | 0 |
| `test_no_external_id_is_not_deduplicated` | `test_no_external_id_is_not_deduplicated() -> None` | L48 | 0 |
| `test_get_missing_returns_none` | `test_get_missing_returns_none() -> None` | L56 | 0 |

## [`tests/test_get_repository.py`](../tests/test_get_repository.py)

### Classes
- **`class _Session`** (L18)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_gen` | `_gen() -> Generator[ReportRepository]` | L14 | 3 |
| `session` | `session(monkeypatch: pytest.MonkeyPatch) -> _Session` | L31 | 0 |
| `test_yields_pg_repository_and_closes_session_after_use` | `test_yields_pg_repository_and_closes_session_after_use(session: _Session) -> None` | L41 | 0 |
| `test_closes_session_when_generator_is_closed` | `test_closes_session_when_generator_is_closed(session: _Session) -> None` | L54 | 0 |
| `test_closes_session_when_error_is_thrown_in` | `test_closes_session_when_error_is_thrown_in(session: _Session) -> None` | L61 | 0 |
| `_Session.__init__` | `__init__(self) -> None` | L19 | 1 |
| `_Session.get` | `get(self, entity: object, key: object) -> None` | L23 | 33 |
| `_Session.close` | `close(self) -> None` | L26 | 2 |

## [`tests/test_health.py`](../tests/test_health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_health` | `test_health() -> None` | L8 | 0 |

## [`tests/test_nul_regression.py`](../tests/test_nul_regression.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L25 | 0 |
| `_body` | `_body() -> dict[str, Any]` | L32 | 27 |
| `test_api_rejects_nul_with_422_and_stores_nothing` | `test_api_rejects_nul_with_422_and_stores_nothing(field: str, value: str, repo: InMemoryReportRepository) -> None` | L46 | 0 |
| `test_shrunk_case_description_nul_only` | `test_shrunk_case_description_nul_only(repo: InMemoryReportRepository) -> None` | L61 | 0 |
| `test_model_rejects_nul` | `test_model_rejects_nul(field: str, value: str) -> None` | L69 | 0 |
| `test_model_accepts_escaped_nul_lookalike` | `test_model_accepts_escaped_nul_lookalike(field: str) -> None` | L75 | 0 |

### Types & Interfaces
- `type_alias TEXT_FIELDS` (L19)
- `type_alias NUL_VALUES` (L21)

## [`tests/test_pg_repository.py`](../tests/test_pg_repository.py)

### Classes
- **`class _Result`** (L14)
- **`class FakeSession`** (L27)
  *Stub Session: scalars() pops queued results.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo(session: FakeSession) -> PgReportRepository` | L43 | 11 |
| `_create` | `_create(external_id: str \| None) -> BugReportCreate` | L48 | 14 |
| `_row` | `_row(external_id: str \| None) -> BugReportRow` | L59 | 6 |
| `test_add_new_row` | `test_add_new_row() -> None` | L75 | 0 |
| `test_add_duplicate_returns_existing` | `test_add_duplicate_returns_existing() -> None` | L92 | 0 |
| `test_add_without_external_id_inserts` | `test_add_without_external_id_inserts() -> None` | L103 | 0 |
| `test_get_found` | `test_get_found() -> None` | L113 | 0 |
| `test_get_not_found` | `test_get_not_found() -> None` | L127 | 0 |
| `test_same_external_id_different_source_is_a_new_report` | `test_same_external_id_different_source_is_a_new_report() -> None` | L131 | 0 |
| `test_add_without_external_id_twice_inserts_twice` | `test_add_without_external_id_twice_inserts_twice() -> None` | L143 | 0 |
| `test_conflict_but_existing_row_missing_fails_loudly` | `test_conflict_but_existing_row_missing_fails_loudly() -> None` | L153 | 0 |
| `_Result.__init__` | `__init__(self, row: BugReportRow \| None) -> None` | L15 | 1 |
| `_Result.one_or_none` | `one_or_none(self) -> BugReportRow \| None` | L18 | 1 |
| `_Result.one` | `one(self) -> BugReportRow` | L21 | 1 |
| `FakeSession.__init__` | `__init__(self, results: list[BugReportRow \| None], get_row: BugReportRow \| None)` | L30 | 1 |
| `FakeSession.scalars` | `scalars(self, stmt: Any) -> _Result` | L36 | 1 |
| `FakeSession.get` | `get(self, entity: type[BugReportRow], key: Any) -> BugReportRow \| None` | L39 | 33 |

## [`tests/test_pg_storage_errors.py`](../tests/test_pg_storage_errors.py)

### Classes
- **`class BrokenSession`** (L14)
  *Stub Session whose every call fails like an unreachable database.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo() -> PgReportRepository` | L25 | 11 |
| `_create` | `_create() -> BugReportCreate` | L30 | 14 |
| `test_add_translates_driver_error` | `test_add_translates_driver_error() -> None` | L40 | 0 |
| `test_get_translates_driver_error` | `test_get_translates_driver_error() -> None` | L47 | 0 |
| `test_commit_translates_driver_error` | `test_commit_translates_driver_error() -> None` | L52 | 0 |
| `test_commit_delegates_to_session` | `test_commit_delegates_to_session() -> None` | L57 | 0 |
| `test_non_connectivity_errors_propagate` | `test_non_connectivity_errors_propagate(error_type: type[Exception]) -> None` | L71 | 0 |
| `test_interface_error_translated` | `test_interface_error_translated() -> None` | L82 | 0 |
| `BrokenSession._boom` | `_boom(self) -> Any` | L17 | 0 |

## [`tests/test_properties.py`](../tests/test_properties.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fake_api` | `fake_api() -> Iterator[InMemoryReportRepository]` | L38 | 3 |
| `_base` | `_base() -> dict[str, Any]` | L48 | 2 |
| `test_strategy_output_is_valid` | `test_strategy_output_is_valid(report: BugReportCreate) -> None` | L62 | 0 |
| `test_json_roundtrip` | `test_json_roundtrip(report: BugReportCreate) -> None` | L72 | 0 |
| `test_ingest_then_get_returns_input_fields` | `test_ingest_then_get_returns_input_fields(report: BugReportCreate) -> None` | L77 | 0 |
| `test_repeated_ingest_with_external_id_is_idempotent` | `test_repeated_ingest_with_external_id_is_idempotent(report: BugReportCreate, n: int) -> None` | L92 | 0 |
| `test_repeated_ingest_without_external_id_makes_distinct_reports` | `test_repeated_ingest_without_external_id_makes_distinct_reports(report: BugReportCreate, n: int) -> None` | L103 | 0 |
| `_f` | `_f(report: BugReportCreate) -> BugReportCreate` | L113 | 2 |
| `test_post_get_is_idempotent_f_of_f_equals_f` | `test_post_get_is_idempotent_f_of_f_equals_f(report: BugReportCreate) -> None` | L130 | 0 |
| `_length_case` | `_length_case(draw: st.DrawFn, max_length: int) -> tuple[str, int, str]` | L142 | 2 |
| `test_model_accepts_unchanged_or_rejects` | `test_model_accepts_unchanged_or_rejects(case: tuple[str, int, str]) -> None` | L164 | 0 |
| `test_api_never_5xx_and_never_echoes_input` | `test_api_never_5xx_and_never_echoes_input(case: tuple[str, int, str]) -> None` | L186 | 0 |
| `test_nul_anywhere_is_422_otherwise_accepted_unchanged` | `test_nul_anywhere_is_422_otherwise_accepted_unchanged(payload: dict[str, Any]) -> None` | L219 | 0 |

### Types & Interfaces
- `type_alias CHARS` (L34)

## [`tests/test_services.py`](../tests/test_services.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_create` | `_create(external_id: str \| None, source: Source) -> BugReportCreate` | L13 | 14 |
| `test_ingest_returns_report_and_created_flag` | `test_ingest_returns_report_and_created_flag() -> None` | L26 | 0 |
| `test_ingest_new_commits_after_add` | `test_ingest_new_commits_after_add() -> None` | L44 | 0 |
| `test_ingest_duplicate_returns_existing_without_commit` | `test_ingest_duplicate_returns_existing_without_commit() -> None` | L52 | 0 |
| `test_ingest_same_external_id_other_source_is_new` | `test_ingest_same_external_id_other_source_is_new() -> None` | L61 | 0 |
| `test_ingest_without_external_id_twice_creates_two` | `test_ingest_without_external_id_twice_creates_two() -> None` | L69 | 0 |
| `test_get_report_found_and_missing` | `test_get_report_found_and_missing() -> None` | L77 | 0 |
| `test_commit_failure_propagates_from_ingest` | `test_commit_failure_propagates_from_ingest() -> None` | L84 | 0 |

## [`tests/test_settings_secrets.py`](../tests/test_settings_secrets.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_secret_not_in_repr_str_or_logs` | `test_secret_not_in_repr_str_or_logs(caplog: pytest.LogCaptureFixture) -> None` | L13 | 0 |
| `test_invalid_database_url_does_not_leak_into_error` | `test_invalid_database_url_does_not_leak_into_error(monkeypatch: pytest.MonkeyPatch) -> None` | L30 | 0 |

### Types & Interfaces
- `type_alias SECRET` (L10)

## [`tests/test_triage_port.py`](../tests/test_triage_port.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_fake_classifier_returns_configured_result_and_records_call` | `test_fake_classifier_returns_configured_result_and_records_call() -> None` | L8 | 0 |
