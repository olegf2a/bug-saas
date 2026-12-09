"""Regression: a NUL (U+0000) in any text field is rejected with 422 and never stored.

Found by the Hypothesis integration property (shrunk to description="\\x00"): PostgreSQL text
cannot hold U+0000, so the unvalidated value used to end in a 500.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.bug_reports import get_repository
from app.main import app
from app.models.bug_report import BugReportCreate
from tests.fakes import InMemoryReportRepository

TEXT_FIELDS = ["title", "description", "severity", "stack_trace", "external_id"]
# the shrunk value, a NUL inside a longer value, NUL at both ends
NUL_VALUES = ["\x00", "before\x00after-SECRET-TEXT", "\x00lead", "trail\x00"]


@pytest.fixture
def repo() -> Iterator[InMemoryReportRepository]:
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


def _body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "bug",
        "source": "manual",
        "title": "t",
        "description": "d",
        "occurred_at": "2026-01-01T00:00:00Z",
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize("field", TEXT_FIELDS)
@pytest.mark.parametrize("value", NUL_VALUES)
def test_api_rejects_nul_with_422_and_stores_nothing(
    field: str, value: str, repo: InMemoryReportRepository
) -> None:
    response = TestClient(app).post("/bug-reports", json=_body(**{field: value}))
    assert response.status_code == 422
    assert repo.calls == []
    detail = response.json()["detail"]
    assert detail
    for error in detail:
        assert set(error) <= {"loc", "msg", "type"}
    assert "SECRET-TEXT" not in response.text
    assert "\x00" not in response.text
    assert "\\u0000" not in response.text


def test_shrunk_case_description_nul_only(repo: InMemoryReportRepository) -> None:
    response = TestClient(app).post("/bug-reports", json=_body(description="\x00"))
    assert response.status_code == 422
    assert repo.calls == []


@pytest.mark.parametrize("field", TEXT_FIELDS)
@pytest.mark.parametrize("value", NUL_VALUES)
def test_model_rejects_nul(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        BugReportCreate.model_validate(_body(**{field: value}))


@pytest.mark.parametrize("field", TEXT_FIELDS)
def test_model_accepts_escaped_nul_lookalike(field: str) -> None:
    # a literal backslash-u0000 is ordinary text, not a NUL character
    report = BugReportCreate.model_validate(_body(**{field: "a\\u0000b"}))
    assert getattr(report, field) == "a\\u0000b"
