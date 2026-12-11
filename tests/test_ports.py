from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.models.bug_report import BugReportRead, Kind, Source, Status
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)
from app.ports import (
    LLMContractError,
    LLMTransportError,
    RecentReportsPort,
    StorageUnavailable,
    TriageClassifierPort,
)


def _report(source: Source) -> BugReportRead:
    return BugReportRead(
        kind=Kind.BUG,
        source=source,
        title="t",
        description="d",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        id=uuid4(),
        status=Status.QUEUED,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


class _StubRecentReports:
    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        return [_report(source)][:limit]


def test_recent_reports_port_is_structurally_satisfied() -> None:
    port: RecentReportsPort = _StubRecentReports()

    reports = port.list_recent(Source.SENTRY, 1)

    assert len(reports) == 1
    assert reports[0].source is Source.SENTRY


class _StubClassifier:
    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        return TriageResult(
            severity=Severity.LOW,
            category=TriageCategory.UNKNOWN,
            summary="s",
            suggested_actions=["a"],
            confidence=0.1,
            reasoning="r",
        )

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        yield TriageEvent(
            kind=TriageEventKind.DONE, result=self.classify(ticket_text, metadata)
        )


def test_triage_classifier_port_is_structurally_satisfied() -> None:
    port: TriageClassifierPort = _StubClassifier()
    metadata = TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    events = list(port.classify_stream("text", metadata))

    assert events[0].kind == TriageEventKind.DONE
    assert events[0].result is not None


def test_llm_contract_error_and_transport_error_are_exceptions() -> None:
    with pytest.raises(LLMContractError):
        raise LLMContractError("schema validation exhausted")
    with pytest.raises(LLMTransportError):
        raise LLMTransportError("transport exhausted")


def test_storage_unavailable_still_importable() -> None:
    assert issubclass(StorageUnavailable, Exception)
