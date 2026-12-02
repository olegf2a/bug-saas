# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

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
| `get_settings` | `get_settings() -> Settings` | L11 | 1 |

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
| `ReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L8 | 4 |
| `ReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L17 | 6 |

## [`tests/fakes.py`](../tests/fakes.py)

### Classes
- **`class InMemoryReportRepository`** (L7)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `InMemoryReportRepository.__init__` | `__init__(self) -> None` | L8 | 0 |
| `InMemoryReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L12 | 4 |
| `InMemoryReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L29 | 5 |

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
