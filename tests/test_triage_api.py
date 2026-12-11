"""`TestClient` coverage of `POST /bug-reports/{report_id}/triage` and
`GET /bug-reports/{report_id}/triage/stream`, one test per scenario in
`openspec/changes/llm-api-integration/specs/ticket-triage/spec.md`.

Uses `FakeTriageClassifier`/`InMemoryReportRepository` via `app.dependency_overrides`,
matching `tests/test_bug_reports_api.py`'s override pattern. No network, no real LLM.
"""

import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.llm.retry import MAX_TOOL_ROUNDS
from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.api.bug_reports import get_repository
from app.api.triage import get_classifier
from app.main import app
from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source
from app.models.triage import Severity, TriageCategory, TriageResult
from tests.fakes import FakeTriageClassifier, InMemoryReportRepository, ScriptedTurn

# Distinctive fixture strings (not real secrets), per the pattern in
# tests/test_errors_and_lifespan.py, used to assert they never reach application logs.
SECRET_TITLE = "Distinctive-Triage-Secret-Title-QQ"  # noqa: S105  # pragma: allowlist secret
SECRET_DESC = "Distinctive-Triage-Secret-Description-ZZ"  # noqa: S105  # pragma: allowlist secret
SECRET_STACK = "Distinctive-Triage-Secret-Stack-WW"  # noqa: S105  # pragma: allowlist secret
SECRET_KEY = "sk-ant-distinctive-secret-key-123"  # noqa: S105  # pragma: allowlist secret


def _valid_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="Login fails for all users",
        suggested_actions=["Check auth service logs"],
        confidence=0.9,
        reasoning="Stack trace points at the auth middleware.",
    )


@pytest.fixture
def repo() -> Iterator[InMemoryReportRepository]:
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


def _override_classifier(classifier: FakeTriageClassifier) -> None:
    app.dependency_overrides[get_classifier] = lambda: classifier


@pytest.fixture(autouse=True)
def _clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def _stored_report(
    repo: InMemoryReportRepository,
    title: str = "Boom",
    description: str = "it broke",
    stack_trace: str | None = None,
) -> BugReportRead:
    report_create = BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title=title,
        description=description,
        stack_trace=stack_trace,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    stored, _ = repo.add(report_create)
    repo.commit()
    return stored


def _sse_frames(text: str) -> list[tuple[str, str]]:
    """Parse `event: X\\ndata: Y\\n\\n` frames into (event, data) pairs."""
    frames = []
    for chunk in text.strip().split("\n\n"):
        if not chunk:
            continue
        lines = chunk.splitlines()
        event = next(
            line.removeprefix("event: ") for line in lines if line.startswith("event: ")
        )
        data = next(
            line.removeprefix("data: ") for line in lines if line.startswith("data: ")
        )
        frames.append((event, data))
    return frames


def test_triage_existing_report_returns_200_with_all_six_fields(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    _override_classifier(FakeTriageClassifier(outcomes=[_valid_result()]))

    response = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response.status_code == 200
    body = response.json()
    for field in (
        "severity",
        "category",
        "summary",
        "suggested_actions",
        "confidence",
        "reasoning",
    ):
        assert field in body


def test_triage_missing_report_returns_404(repo: InMemoryReportRepository) -> None:
    _override_classifier(FakeTriageClassifier(outcomes=[_valid_result()]))

    response = TestClient(app).post(f"/bug-reports/{uuid4()}/triage")

    assert response.status_code == 404


def test_triage_exhausted_attempts_returns_502_and_stores_nothing_new(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    calls_before = list(repo.calls)
    _override_classifier(
        FakeTriageClassifier(outcomes=["invalid", "invalid", "invalid", "invalid"])
    )

    response = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response.status_code == 502
    assert repo.calls == calls_before


def test_stream_with_no_tool_calls_ends_with_one_result_event(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    valid = _valid_result()
    _override_classifier(FakeTriageClassifier(outcomes=[valid]))

    response = TestClient(app).get(f"/bug-reports/{stored.id}/triage/stream")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = _sse_frames(response.text)
    assert len(frames) == 1
    assert frames[0][0] == "done"


def test_stream_with_a_tool_call_has_tool_start_then_tool_result_before_done(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    valid = _valid_result()
    turns: list[ScriptedTurn] = [
        [("lookup_recent_reports", {"source": "sentry", "limit": 3})]
    ]
    _override_classifier(
        FakeTriageClassifier(
            outcomes=[valid],
            tool_turns=turns,
            recent_reports=repo,
            owners=SOURCE_OWNERS,
        )
    )

    response = TestClient(app).get(f"/bug-reports/{stored.id}/triage/stream")

    assert response.status_code == 200
    frames = _sse_frames(response.text)
    kinds = [kind for kind, _ in frames]
    assert kinds == ["tool_start", "tool_result", "done"]


def test_stream_that_cannot_complete_ends_with_error_event_not_done(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    _override_classifier(
        FakeTriageClassifier(outcomes=["invalid", "invalid", "invalid", "invalid"])
    )

    response = TestClient(app).get(f"/bug-reports/{stored.id}/triage/stream")

    assert response.status_code == 200
    frames = _sse_frames(response.text)
    assert len(frames) >= 1
    assert frames[-1][0] == "error"
    assert "done" not in [kind for kind, _ in frames]


def test_stream_missing_report_returns_404_before_any_body(
    repo: InMemoryReportRepository,
) -> None:
    _override_classifier(FakeTriageClassifier(outcomes=[_valid_result()]))

    response = TestClient(app).get(f"/bug-reports/{uuid4()}/triage/stream")

    assert response.status_code == 404


def test_unregistered_tool_call_still_completes(repo: InMemoryReportRepository) -> None:
    stored = _stored_report(repo)
    valid = _valid_result()
    turns: list[ScriptedTurn] = [[("delete_everything", {"whatever": "x"})]]
    _override_classifier(
        FakeTriageClassifier(outcomes=[valid], tool_turns=turns, owners=SOURCE_OWNERS)
    )

    response = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response.status_code == 200
    assert response.json()["summary"] == valid.summary


def test_invalid_tool_arguments_still_completes(repo: InMemoryReportRepository) -> None:
    stored = _stored_report(repo)
    valid = _valid_result()
    turns: list[ScriptedTurn] = [
        [("get_source_owner", {"source": "not-a-real-source"})]
    ]
    _override_classifier(
        FakeTriageClassifier(outcomes=[valid], tool_turns=turns, owners=SOURCE_OWNERS)
    )

    response = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response.status_code == 200
    assert response.json()["summary"] == valid.summary


def test_round_limit_exceeded_still_produces_terminal_event(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    valid = _valid_result()
    turns: list[ScriptedTurn] = [
        [("get_source_owner", {"source": "sentry"})] for _ in range(MAX_TOOL_ROUNDS + 3)
    ]
    _override_classifier(
        FakeTriageClassifier(outcomes=[valid], tool_turns=turns, owners=SOURCE_OWNERS)
    )

    response = TestClient(app).get(f"/bug-reports/{stored.id}/triage/stream")

    assert response.status_code == 200
    frames = _sse_frames(response.text)
    start_events = [kind for kind, _ in frames if kind == "tool_start"]
    assert len(start_events) == MAX_TOOL_ROUNDS
    assert frames[-1][0] == "done"


def test_triage_logs_no_report_text_or_credential(
    repo: InMemoryReportRepository, caplog: pytest.LogCaptureFixture
) -> None:
    stored = _stored_report(
        repo,
        title=SECRET_TITLE,
        description=SECRET_DESC,
        stack_trace=SECRET_STACK,
    )
    _override_classifier(FakeTriageClassifier(outcomes=[_valid_result()]))

    with caplog.at_level(logging.DEBUG):
        response_ok = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    _override_classifier(
        FakeTriageClassifier(outcomes=["invalid", "invalid", "invalid", "invalid"])
    )
    with caplog.at_level(logging.DEBUG):
        response_fail = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response_ok.status_code == 200
    assert response_fail.status_code == 502
    for record in caplog.records:
        message = record.getMessage()
        assert SECRET_TITLE not in message
        assert SECRET_DESC not in message
        assert SECRET_STACK not in message
        assert SECRET_KEY not in message
