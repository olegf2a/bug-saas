from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.adapters.llm.tools import MAX_TOOL_RESULT_CHARS, ToolDispatcher
from app.models.bug_report import BugReportRead, Kind, Source, Status
from app.ports import StorageUnavailable


def _report(source: Source, title: str = "t") -> BugReportRead:
    return BugReportRead(
        kind=Kind.BUG,
        source=source,
        title=title,
        description="d",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        id=uuid4(),
        status=Status.QUEUED,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


class _StubRecentReports:
    def __init__(self, reports: list[BugReportRead] | None = None) -> None:
        self._reports = reports if reports is not None else []
        self.calls: list[tuple[Source, int]] = []

    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        self.calls.append((source, limit))
        return self._reports[:limit]


class _FailingRecentReports:
    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        raise StorageUnavailable("report storage failed")


def test_get_source_owner_valid_call_returns_owner() -> None:
    dispatcher = ToolDispatcher(_StubRecentReports(), SOURCE_OWNERS)

    result = dispatcher.invoke("get_source_owner", {"source": "sentry"})

    assert result == SOURCE_OWNERS[Source.SENTRY]


def test_lookup_recent_reports_valid_call_returns_formatted_reports() -> None:
    stub = _StubRecentReports([_report(Source.JIRA, title="login broken")])
    dispatcher = ToolDispatcher(stub, SOURCE_OWNERS)

    result = dispatcher.invoke("lookup_recent_reports", {"source": "jira", "limit": 3})

    assert "login broken" in result
    assert stub.calls == [(Source.JIRA, 3)]


def test_lookup_recent_reports_uses_default_limit_of_five() -> None:
    stub = _StubRecentReports([])
    dispatcher = ToolDispatcher(stub, SOURCE_OWNERS)

    dispatcher.invoke("lookup_recent_reports", {"source": "jira"})

    assert stub.calls == [(Source.JIRA, 5)]


def test_unknown_tool_name_returns_structured_error_without_raising() -> None:
    dispatcher = ToolDispatcher(_StubRecentReports(), SOURCE_OWNERS)

    result = dispatcher.invoke("delete_everything", {})

    assert result == "error: unknown tool 'delete_everything'"


def test_invalid_source_value_returns_structured_error_without_raising() -> None:
    dispatcher = ToolDispatcher(_StubRecentReports(), SOURCE_OWNERS)

    result = dispatcher.invoke("get_source_owner", {"source": "not-a-real-source"})

    assert result.startswith("error: invalid arguments:")


def test_invalid_limit_value_returns_structured_error_without_raising() -> None:
    dispatcher = ToolDispatcher(_StubRecentReports(), SOURCE_OWNERS)

    result = dispatcher.invoke("lookup_recent_reports", {"source": "jira", "limit": 99})

    assert result.startswith("error: invalid arguments:")


def test_lookup_recent_reports_result_is_truncated_to_max_length() -> None:
    long_reports = [_report(Source.SENTRY, title="x" * 200) for _ in range(20)]
    stub = _StubRecentReports(long_reports)
    dispatcher = ToolDispatcher(stub, SOURCE_OWNERS)

    result = dispatcher.invoke(
        "lookup_recent_reports", {"source": "sentry", "limit": 10}
    )

    assert len(result) == MAX_TOOL_RESULT_CHARS


def test_storage_unavailable_propagates_unchanged() -> None:
    dispatcher = ToolDispatcher(_FailingRecentReports(), SOURCE_OWNERS)

    with pytest.raises(StorageUnavailable):
        dispatcher.invoke("lookup_recent_reports", {"source": "sentry", "limit": 1})
