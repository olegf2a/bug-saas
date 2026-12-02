# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`src/app/adapters/pg_repository.py`](../src/app/adapters/pg_repository.py)

### Classes
- **`class PgReportRepository`** (L27)
  *ReportRepository on PostgreSQL. The caller owns the transaction: it commits the session.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_to_read` | `_to_read(row: BugReportRow) -> BugReportRead` | L11 | 2 |
| `PgReportRepository.__init__` | `__init__(self, session: Session) -> None` | L33 | 0 |
| `PgReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L36 | 10 |
| `PgReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L65 | 8 |

## [`src/app/api/health.py`](../src/app/api/health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `health` | `health() -> HealthResponse` | L9 | 0 |

## [`src/app/core/config.py`](../src/app/core/config.py)

### Classes
- **`class Settings`** (L6)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_settings` | `get_settings() -> Settings` | L11 | 4 |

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
| `upgrade` | `upgrade() -> None` | L19 | 0 |
| `downgrade` | `downgrade() -> None` | L46 | 0 |

## [`src/app/db/models.py`](../src/app/db/models.py)

### Classes
- **`class BugReportRow`** (L10)
  *Table row of a bug report. Kind, source and status are plain strings (no native enums).*

## [`src/app/db/session.py`](../src/app/db/session.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_engine` | `get_engine() -> Engine` | L10 | 1 |
| `get_session_factory` | `get_session_factory() -> sessionmaker[Session]` | L16 | 0 |

## [`src/app/models/bug_report.py`](../src/app/models/bug_report.py)

### Classes
- **`class Kind`** (L8)
- **`class Source`** (L13)
- **`class Status`** (L19)
- **`class BugReportCreate`** (L23)
- **`class BugReportRead`** (L36)

## [`src/app/models/health.py`](../src/app/models/health.py)

### Classes
- **`class HealthResponse`** (L6)

## [`src/app/ports.py`](../src/app/ports.py)

### Classes
- **`class ReportRepository`** (L7)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L8 | 10 |
| `ReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L17 | 9 |

## [`tests/fakes.py`](../tests/fakes.py)

### Classes
- **`class InMemoryReportRepository`** (L7)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `InMemoryReportRepository.__init__` | `__init__(self) -> None` | L8 | 0 |
| `InMemoryReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L12 | 10 |
| `InMemoryReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L29 | 8 |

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

## [`tests/test_config.py`](../tests/test_config.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_loads_database_url_from_env` | `test_loads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L7 | 0 |
| `test_missing_database_url_raises` | `test_missing_database_url_raises(monkeypatch: pytest.MonkeyPatch) -> None` | L12 | 0 |
| `test_get_settings_is_cached` | `test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None` | L18 | 0 |

## [`tests/test_db_models.py`](../tests/test_db_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_bug_reports_columns` | `test_bug_reports_columns() -> None` | L11 | 0 |
| `test_timestamps_are_timezone_aware_and_created_at_has_server_default` | `test_timestamps_are_timezone_aware_and_created_at_has_server_default() -> None` | L33 | 0 |
| `test_no_native_enum_columns` | `test_no_native_enum_columns() -> None` | L41 | 0 |
| `test_unique_constraint_and_index` | `test_unique_constraint_and_index() -> None` | L47 | 0 |
| `test_importing_db_needs_no_database_url` | `test_importing_db_needs_no_database_url() -> None` | L55 | 0 |

### Types & Interfaces
- `type_alias _PG` (L8)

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

## [`tests/test_health.py`](../tests/test_health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_health` | `test_health() -> None` | L8 | 0 |

## [`tests/test_pg_repository.py`](../tests/test_pg_repository.py)

### Classes
- **`class _Result`** (L18)
- **`class FakeSession`** (L31)
  *Stub Session: scalars() pops queued results; statements are recorded.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo(session: FakeSession) -> PgReportRepository` | L47 | 8 |
| `_create` | `_create(external_id: str \| None) -> BugReportCreate` | L52 | 6 |
| `_row` | `_row(external_id: str \| None) -> BugReportRow` | L63 | 6 |
| `_sql` | `_sql(stmt: Any) -> str` | L79 | 2 |
| `_literal_sql` | `_literal_sql(stmt: Any) -> str` | L83 | 2 |
| `test_add_new_row` | `test_add_new_row() -> None` | L87 | 0 |
| `test_add_duplicate_returns_existing` | `test_add_duplicate_returns_existing() -> None` | L101 | 0 |
| `test_add_without_external_id_inserts` | `test_add_without_external_id_inserts() -> None` | L114 | 0 |
| `test_get_found` | `test_get_found() -> None` | L123 | 0 |
| `test_get_not_found` | `test_get_not_found() -> None` | L131 | 0 |
| `test_same_external_id_different_source_is_a_new_report` | `test_same_external_id_different_source_is_a_new_report() -> None` | L135 | 0 |
| `test_add_without_external_id_twice_inserts_twice` | `test_add_without_external_id_twice_inserts_twice() -> None` | L147 | 0 |
| `test_conflict_but_existing_row_missing_fails_loudly` | `test_conflict_but_existing_row_missing_fails_loudly() -> None` | L160 | 0 |
| `_Result.__init__` | `__init__(self, row: BugReportRow \| None) -> None` | L19 | 0 |
| `_Result.one_or_none` | `one_or_none(self) -> BugReportRow \| None` | L22 | 1 |
| `_Result.one` | `one(self) -> BugReportRow` | L25 | 1 |
| `FakeSession.__init__` | `__init__(self, results: list[BugReportRow \| None], get_row: BugReportRow \| None)` | L34 | 0 |
| `FakeSession.scalars` | `scalars(self, stmt: Any) -> _Result` | L39 | 1 |
| `FakeSession.get` | `get(self, entity: type[BugReportRow], key: Any) -> BugReportRow \| None` | L43 | 9 |

### Types & Interfaces
- `type_alias _PG` (L15)
