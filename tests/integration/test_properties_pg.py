"""Property test against real PostgreSQL: what is stored is what is read back."""

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, example, given, settings
from sqlalchemy import text

from app.db.session import get_engine
from app.main import app
from app.models.bug_report import BugReportCreate
from tests.strategies import bug_report_create, has_nul, report_payload

pytestmark = pytest.mark.integration


def _f(client: TestClient, report: BugReportCreate) -> BugReportCreate:
    """POST to the real app and PostgreSQL, GET it back, keep only the input fields."""
    posted = client.post(
        "/bug-reports",
        content=report.model_dump_json(),
        headers={"content-type": "application/json"},
    )
    assert posted.status_code in (200, 202), (posted.status_code, posted.text)
    got = client.get(f"/bug-reports/{posted.json()['id']}")
    assert got.status_code == 200, (got.status_code, got.text)
    data = got.json()
    for server_field in ("id", "status", "created_at"):
        del data[server_field]
    return BugReportCreate.model_validate(data)


def _check(drawn: BugReportCreate) -> None:
    # The database is shared by all examples, and (source, external_id) is unique: without a
    # per-example prefix a later example would hit an earlier row and get it back (a duplicate).
    report = drawn
    if drawn.external_id is not None:
        report = drawn.model_copy(
            update={"external_id": f"{uuid4().hex}{drawn.external_id}"}
        )
    client = TestClient(app, raise_server_exceptions=False)
    once = _f(client, report)
    assert once == report
    twice = _f(client, once)
    assert twice == once


def _row_count() -> int:
    with get_engine().connect() as conn:
        return int(conn.execute(text("select count(*) from bug_reports")).scalar_one())


def _check_payload(drawn: dict[str, Any]) -> None:
    """NUL in any text field: 422 and nothing stored. Otherwise: read back equal and stable."""
    if not has_nul(drawn):
        _check(BugReportCreate.model_validate(drawn))
        return
    payload = dict(drawn)
    if payload["external_id"] is not None:
        payload["external_id"] = f"{uuid4().hex}{payload['external_id']}"
    before = _row_count()
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/bug-reports", json=payload)
    assert response.status_code == 422, (response.status_code, response.text)
    assert _row_count() == before


# The `pg_schema` fixture is session-scoped and only read, so reusing it across examples is
# safe; that is the only health check suppressed here.
@settings(
    max_examples=200,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
# The counterexample Hypothesis shrank to on the unfixed code (POST answered 500).
@example(
    {
        "kind": "bug",
        "source": "sentry",
        "title": "0",
        "description": "\x00",
        "occurred_at": "2000-01-01T00:00:00+00:00",
        "severity": None,
        "stack_trace": None,
        "external_id": None,
    }
)
@given(report_payload(allow_nul=True))
def test_stored_report_reads_back_equal_and_is_stable(
    pg_schema: str, payload: dict[str, Any]
) -> None:
    _check_payload(payload)


@settings(
    max_examples=200,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(bug_report_create())
def test_stored_report_without_nul_reads_back_equal_and_is_stable(
    pg_schema: str, report: BugReportCreate
) -> None:
    # Control run: the same property without NUL, to show NUL is the only failing input.
    _check(report)
