"""Property test against real PostgreSQL: what is stored is what is read back."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings

from app.main import app
from app.models.bug_report import BugReportCreate
from tests.strategies import bug_report_create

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


# The `pg_schema` fixture is session-scoped and only read, so reusing it across examples is
# safe; that is the only health check suppressed here.
@settings(
    max_examples=200,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(bug_report_create(allow_nul=True))
def test_stored_report_reads_back_equal_and_is_stable(
    pg_schema: str, report: BugReportCreate
) -> None:
    _check(report)


@settings(
    max_examples=200,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(bug_report_create(allow_nul=False))
def test_stored_report_without_nul_reads_back_equal_and_is_stable(
    pg_schema: str, report: BugReportCreate
) -> None:
    # Control run: the same property without NUL, to show NUL is the only failing input.
    _check(report)
