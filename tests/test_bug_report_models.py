from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source, Status


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "kind": "bug",
        "source": "manual",
        "title": "Crash on login",
        "description": "Stack overflow",
        "occurred_at": "2026-01-01T10:00:00+00:00",
    }
    data.update(overrides)
    return data


def test_valid_minimal() -> None:
    report = BugReportCreate(**payload())
    assert report.kind is Kind.BUG
    assert report.source is Source.MANUAL
    assert report.severity is None
    assert report.stack_trace is None
    assert report.external_id is None


def test_valid_full() -> None:
    report = BugReportCreate(
        **payload(
            severity="high",
            stack_trace="trace",
            external_id="BUG-7",
            title="t" * 200,
            description="d" * 20000,
        )
    )
    assert report.external_id == "BUG-7"
    assert len(report.title) == 200


def test_max_stack_trace_accepted() -> None:
    report = BugReportCreate(**payload(stack_trace="s" * 50000))
    assert report.stack_trace is not None
    assert len(report.stack_trace) == 50000


def test_max_description_accepted() -> None:
    assert len(BugReportCreate(**payload(description="d" * 20000)).description) == 20000


def test_min_title_accepted() -> None:
    assert BugReportCreate(**payload(title="t")).title == "t"


def test_severity_limit() -> None:
    assert BugReportCreate(**payload(severity="s" * 50)).severity == "s" * 50
    with pytest.raises(ValidationError):
        BugReportCreate(**payload(severity="s" * 51))


def test_external_id_limits() -> None:
    assert BugReportCreate(**payload(external_id="e" * 255)).external_id == "e" * 255
    assert BugReportCreate(**payload(external_id=None)).external_id is None
    for bad in ("", "e" * 256):
        with pytest.raises(ValidationError):
            BugReportCreate(**payload(external_id=bad))


@pytest.mark.parametrize("kind", list(Kind))
def test_every_kind_accepted(kind: Kind) -> None:
    assert BugReportCreate(**payload(kind=kind.value)).kind is kind


@pytest.mark.parametrize("source", list(Source))
def test_every_source_accepted(source: Source) -> None:
    assert BugReportCreate(**payload(source=source.value)).source is source


def test_non_utc_offset_accepted() -> None:
    report = BugReportCreate(**payload(occurred_at="2026-01-01T10:00:00+02:00"))
    assert report.occurred_at.utcoffset() is not None
    assert report.occurred_at.utcoffset().total_seconds() == 7200  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "t" * 201},
        {"title": ""},
        {"description": "d" * 20001},
        {"stack_trace": "s" * 50001},
        {"severity": "s" * 51},
        {"source": "github"},
        {"kind": "incident"},
        {"occurred_at": "2026-01-01T10:00:00"},
        {"occurred_at": datetime(2026, 1, 1, 10, 0)},
        {"occurred_at": "not-a-date"},
        {"id": str(uuid4())},
        {"fingerprint": "abc"},
    ],
)
def test_invalid_payloads_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        BugReportCreate(**payload(**overrides))


def test_read_model_adds_server_fields() -> None:
    read = BugReportRead(
        **payload(),
        id=uuid4(),
        status=Status.QUEUED,
        created_at=datetime.now(UTC),
    )
    assert read.status is Status.QUEUED


@pytest.mark.parametrize(
    ("created_at", "valid"),
    [
        (datetime(2026, 1, 2), False),
        (datetime(2026, 1, 2, tzinfo=UTC), True),
        (datetime.fromisoformat("2026-01-02T00:00:00+02:00"), True),
    ],
)
def test_read_created_at_must_be_timezone_aware(
    created_at: datetime, valid: bool
) -> None:
    kwargs: dict[str, Any] = {
        "id": uuid4(),
        "kind": Kind.BUG,
        "source": Source.SENTRY,
        "title": "t",
        "description": "d",
        "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
        "status": Status.QUEUED,
        "created_at": created_at,
    }
    if valid:
        assert BugReportRead(**kwargs).created_at == created_at
    else:
        with pytest.raises(ValidationError):
            BugReportRead(**kwargs)
