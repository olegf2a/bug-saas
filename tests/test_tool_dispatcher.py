"""Tool-calling behavior exercised through `FakeTriageClassifier`'s `tool_turns`
scripting, against the real `ToolDispatcher` (see
`openspec/changes/llm-api-integration/design.md`, Decision 11).

`ToolDispatcher` itself already has its own unit-test suite in `tests/test_tools.py`
(allowlist, argument validation, truncation, `StorageUnavailable` propagation); this
file does not re-test those mechanics directly. It instead proves the fake's
tool-turn-then-outcome sequencing dispatches through that same real dispatcher and
produces the same `TriageEvent` shape the real adapters emit.
"""

from datetime import UTC, datetime

from app.adapters.llm.retry import MAX_TOOL_ROUNDS
from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.models.bug_report import BugReportCreate, Kind, Source
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEventKind,
    TriageResult,
)
from tests.fakes import FakeTriageClassifier, InMemoryReportRepository, ScriptedTurn


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _valid_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="Login fails for all users",
        suggested_actions=["Check auth service logs"],
        confidence=0.9,
        reasoning="Stack trace points at the auth middleware.",
    )


def test_valid_tool_call_produces_events_and_reaches_terminal_done() -> None:
    reports = InMemoryReportRepository()
    reports.add(
        BugReportCreate(
            kind=Kind.BUG,
            source=Source.SENTRY,
            title="login broken",
            description="d",
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    valid = _valid_result()
    classifier = FakeTriageClassifier(
        outcomes=[valid],
        tool_turns=[[("lookup_recent_reports", {"source": "sentry", "limit": 3})]],
        recent_reports=reports,
        owners=SOURCE_OWNERS,
    )

    events = list(classifier.classify_stream("ticket text", _metadata()))

    start_events = [e for e in events if e.kind is TriageEventKind.TOOL_START]
    result_events = [e for e in events if e.kind is TriageEventKind.TOOL_RESULT]
    assert len(start_events) == 1
    assert start_events[0].tool_name == "lookup_recent_reports"
    assert len(result_events) == 1
    assert result_events[0].tool_result_summary is not None
    assert "login broken" in result_events[0].tool_result_summary
    assert events[-1].kind is TriageEventKind.DONE
    assert events[-1].result == valid


def test_unknown_tool_name_yields_structured_error_without_crashing() -> None:
    valid = _valid_result()
    classifier = FakeTriageClassifier(
        outcomes=[valid],
        tool_turns=[[("delete_everything", {})]],
        owners=SOURCE_OWNERS,
    )

    events = list(classifier.classify_stream("ticket text", _metadata()))

    result_events = [e for e in events if e.kind is TriageEventKind.TOOL_RESULT]
    assert len(result_events) == 1
    assert (
        result_events[0].tool_result_summary
        == "error: unknown tool 'delete_everything'"
    )
    assert events[-1].kind is TriageEventKind.DONE
    assert events[-1].result == valid


def test_tool_turns_beyond_max_tool_rounds_stop_dispatching_further_rounds() -> None:
    valid = _valid_result()
    turns: list[ScriptedTurn] = [
        [("get_source_owner", {"source": "sentry"})] for _ in range(MAX_TOOL_ROUNDS + 3)
    ]
    classifier = FakeTriageClassifier(
        outcomes=[valid],
        tool_turns=turns,
        owners=SOURCE_OWNERS,
    )

    events = list(classifier.classify_stream("ticket text", _metadata()))

    start_events = [e for e in events if e.kind is TriageEventKind.TOOL_START]
    assert len(start_events) == MAX_TOOL_ROUNDS
    assert events[-1].kind is TriageEventKind.DONE
    assert events[-1].result == valid
