"""`TestClient` coverage of `TracingMiddleware` (task 2.5): every HTTP response carries an
`X-Trace-Id` header formatted as a 32-char lowercase hex OTel trace id, app-wide -- proven on
`GET /health` (needs zero setup) and on `POST /bug-reports/{report_id}/triage` (the endpoint
named by the `llm-observability` spec's "The response carries its own trace id" requirement).

No network, no real LLM, no live OpenTelemetry collector: `DATABASE_URL` and friends stay
unset exactly like every other unit test in this suite (`tests/test_health.py`,
`tests/test_triage_api.py`) -- this is also the regression case for `TracingMiddleware`'s own
fail-safe fallback tracer construction (see `adapters/observability/middleware.py`): if that
fallback didn't work, every test in this file (and every other endpoint test in the suite)
would fail with a `pydantic.ValidationError` from `Settings.database_url` instead.
"""

import re
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.api.bug_reports import get_repository
from app.api.triage import get_classifier
from app.main import app
from app.models.bug_report import BugReportCreate, BugReportRead, Kind, Source
from app.models.triage import Severity, TriageCategory, TriageResult
from tests.fakes import FakeTriageClassifier, InMemoryReportRepository

_TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")


@pytest.fixture
def repo() -> Iterator[InMemoryReportRepository]:
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def _stored_report(repo: InMemoryReportRepository) -> BugReportRead:
    report_create = BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="Boom",
        description="it broke",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    stored, _ = repo.add(report_create)
    repo.commit()
    return stored


def _valid_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="Login fails for all users",
        suggested_actions=["Check auth service logs"],
        confidence=0.9,
        reasoning="Stack trace points at the auth middleware.",
    )


def test_health_response_carries_a_valid_x_trace_id_header() -> None:
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    trace_id = response.headers.get("x-trace-id")
    assert trace_id
    assert _TRACE_ID_RE.match(trace_id)


def test_triage_response_carries_a_valid_x_trace_id_header(
    repo: InMemoryReportRepository,
) -> None:
    stored = _stored_report(repo)
    app.dependency_overrides[get_classifier] = lambda: FakeTriageClassifier(
        outcomes=[_valid_result()]
    )

    response = TestClient(app).post(f"/bug-reports/{stored.id}/triage")

    assert response.status_code == 200
    trace_id = response.headers.get("x-trace-id")
    assert trace_id
    assert _TRACE_ID_RE.match(trace_id)


def test_two_endpoints_get_different_trace_ids() -> None:
    client = TestClient(app)

    first = client.get("/health").headers["x-trace-id"]
    second = client.get("/health").headers["x-trace-id"]

    assert first != second
