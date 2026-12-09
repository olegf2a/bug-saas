"""Property-based tests (Hypothesis) on the in-memory fake repository: no network, no database."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from hypothesis import example, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.api.bug_reports import get_repository
from app.main import app
from app.models.bug_report import BugReportCreate, BugReportRead
from app.services.ingest import ingest
from app.services.retrieval import get_report
from tests.fakes import InMemoryReportRepository
from tests.strategies import bug_report_create, has_nul, input_fields, report_payload

client = TestClient(app)

# field -> (min_length, max_length) as declared on BugReportCreate
LIMITS: dict[str, tuple[int, int]] = {
    "title": (1, 200),
    "description": (0, 20000),
    "stack_trace": (0, 50000),
    "severity": (0, 50),
    "external_id": (1, 255),
}
# one char per UTF-8 width: ASCII, 2-byte, 3-byte, 4-byte
CHARS = ["a", "é", "日", "\U0001f600"]


@contextmanager
def fake_api() -> Iterator[InMemoryReportRepository]:
    """The real app with the in-memory repository (set per example, always cleared)."""
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    try:
        yield fake
    finally:
        app.dependency_overrides.clear()


def _base() -> dict[str, Any]:
    return {
        "kind": "bug",
        "source": "manual",
        "title": "t",
        "description": "",
        "occurred_at": "2026-01-01T00:00:00Z",
    }


# 2.2 -------------------------------------------------------------------------


@given(bug_report_create())
def test_strategy_output_is_valid(report: BugReportCreate) -> None:
    again = BugReportCreate.model_validate(report.model_dump())
    assert again == report
    assert all("\x00" not in str(v) for v in input_fields(report).values())


# 2.3 -------------------------------------------------------------------------


@given(bug_report_create())
def test_json_roundtrip(report: BugReportCreate) -> None:
    assert BugReportCreate.model_validate_json(report.model_dump_json()) == report


@given(bug_report_create())
def test_ingest_then_get_returns_input_fields(report: BugReportCreate) -> None:
    repo = InMemoryReportRepository()
    stored, created = ingest(repo, report)
    assert created is True
    read = get_report(repo, stored.id)
    assert isinstance(read, BugReportRead)
    assert read.id == stored.id
    expected = input_fields(report)
    assert read.model_dump(include=set(expected)) == expected


# 2.4 -------------------------------------------------------------------------


@given(bug_report_create(external_id=True), st.integers(min_value=2, max_value=6))
def test_repeated_ingest_with_external_id_is_idempotent(
    report: BugReportCreate, n: int
) -> None:
    repo = InMemoryReportRepository()
    results = [ingest(repo, report) for _ in range(n)]
    assert len({stored.id for stored, _ in results}) == 1
    assert [created for _, created in results] == [True] + [False] * (n - 1)
    assert repo.calls.count("commit") == 1


@given(bug_report_create(external_id=False), st.integers(min_value=2, max_value=6))
def test_repeated_ingest_without_external_id_makes_distinct_reports(
    report: BugReportCreate, n: int
) -> None:
    repo = InMemoryReportRepository()
    results = [ingest(repo, report) for _ in range(n)]
    assert len({stored.id for stored, _ in results}) == n
    assert all(created for _, created in results)
    assert repo.calls.count("commit") == n


def _f(report: BugReportCreate) -> BugReportCreate:
    """POST through the API, GET it back, keep only the input fields."""
    posted = client.post(
        "/bug-reports",
        content=report.model_dump_json(),
        headers={"content-type": "application/json"},
    )
    assert posted.status_code in (200, 202), posted.text
    got = client.get(f"/bug-reports/{posted.json()['id']}")
    assert got.status_code == 200, got.text
    data = got.json()
    for server_field in ("id", "status", "created_at"):
        del data[server_field]
    return BugReportCreate.model_validate(data)


@given(bug_report_create())
def test_post_get_is_idempotent_f_of_f_equals_f(report: BugReportCreate) -> None:
    with fake_api():
        once = _f(report)
        twice = _f(once)
    assert once == report
    assert twice == once


# 2.5 -------------------------------------------------------------------------


@st.composite
def _length_case(draw: st.DrawFn, max_length: int) -> tuple[str, int, str]:
    field = draw(st.sampled_from(sorted(LIMITS)))
    low, high = LIMITS[field]
    length = draw(
        st.one_of(
            st.integers(min_value=0, max_value=max_length),
            st.sampled_from([0, 1, low, high, high + 1]).filter(
                lambda n: n <= max_length
            ),
        )
    )
    return field, length, draw(st.sampled_from(CHARS))


@given(_length_case(1_000_000))
@example(("title", 200, "a"))
@example(("title", 201, "a"))
@example(("title", 0, "a"))
@example(("external_id", 0, "a"))
@example(("description", 20001, "\U0001f600"))
@example(("stack_trace", 50001, "a"))
@example(("severity", 51, "a"))
def test_model_accepts_unchanged_or_rejects(case: tuple[str, int, str]) -> None:
    field, length, char = case
    value = char * length
    low, high = LIMITS[field]
    body = _base()
    body[field] = value
    if low <= length <= high:
        report = BugReportCreate.model_validate(body)
        assert getattr(report, field) == value  # never truncated or altered
    else:
        with pytest.raises(ValidationError):
            BugReportCreate.model_validate(body)


# The API run posts bodies of up to ~300 KB through the full stack per example, so the
# "default" profile uses fewer examples than the 200 default to keep `make test` fast;
# the "ci" profile (HYPOTHESIS_PROFILE=ci) runs the full 200 for maximum large-payload coverage.
@settings(max_examples=200 if os.environ.get("HYPOTHESIS_PROFILE") == "ci" else 60)
@given(_length_case(75_000))
@example(("description", 20000, "a"))
@example(("description", 20001, "a"))
@example(("stack_trace", 50000, "\U0001f600"))
def test_api_never_5xx_and_never_echoes_input(case: tuple[str, int, str]) -> None:
    field, length, char = case
    value = char * length
    body = _base()
    body[field] = value
    with fake_api():
        response = client.post("/bug-reports", json=body)
    assert response.status_code in (202, 413, 422), response.status_code
    if response.status_code == 422:
        detail = response.json()["detail"]
        assert detail
        for error in detail:
            assert set(error) <= {"loc", "msg", "type"}
        if length >= 20:
            assert value not in response.text


# 3.2: NUL anywhere is rejected, everything else is accepted unchanged ---------


@given(report_payload(allow_nul=True))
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
def test_nul_anywhere_is_422_otherwise_accepted_unchanged(
    payload: dict[str, Any],
) -> None:
    with fake_api() as repo:
        response = client.post("/bug-reports", json=payload)
    if has_nul(payload):
        assert response.status_code == 422
        assert repo.calls == []
        with pytest.raises(ValidationError):
            BugReportCreate.model_validate(payload)
    else:
        assert response.status_code == 202
        stored = repo.get(UUID(response.json()["id"]))
        assert stored is not None
        for field in ("title", "description", "severity", "stack_trace", "external_id"):
            assert getattr(stored, field) == payload[field]  # unchanged
