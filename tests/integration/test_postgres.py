import threading
from datetime import datetime
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text

from app.main import app

pytestmark = pytest.mark.integration


def _body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "bug",
        "source": "jira",
        "title": f"title-{uuid4().hex}",
        "description": "it broke",
        "occurred_at": "2026-01-01T12:00:00+02:00",
    }
    body.update(overrides)
    return body


def _count(engine: Engine, **where: str) -> int:
    clause = " and ".join(f"{column} = :{column}" for column in where)
    with engine.connect() as conn:
        # Column names come only from hardcoded kwargs at the call sites below
        # (never from untrusted input); values are bound parameters, not interpolated.
        value = conn.execute(
            text(f"select count(*) from bug_reports where {clause}"),  # noqa: S608
            where,
        ).scalar_one()
    return int(value)


def _count_all(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text("select count(*) from bug_reports")).scalar_one())


def test_post_then_get_round_trip(client: TestClient) -> None:
    body = _body()
    posted = client.post("/bug-reports", json=body)
    assert posted.status_code == 202
    assert posted.json()["status"] == "queued"
    report_id = posted.json()["id"]

    got = client.get(f"/bug-reports/{report_id}")
    assert got.status_code == 200
    data = got.json()
    assert data["id"] == report_id
    assert data["status"] == "queued"
    assert data["title"] == body["title"]
    occurred = datetime.fromisoformat(data["occurred_at"])
    assert occurred.tzinfo is not None
    assert occurred == datetime.fromisoformat(body["occurred_at"])
    created = datetime.fromisoformat(data["created_at"])
    assert created.tzinfo is not None


def test_repeated_external_id_returns_original_with_one_row(
    client: TestClient, engine: Engine
) -> None:
    external_id = f"BUG-{uuid4().hex}"
    first = client.post("/bug-reports", json=_body(external_id=external_id))
    second = client.post("/bug-reports", json=_body(external_id=external_id))
    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert _count(engine, external_id=external_id) == 1


def test_same_external_id_different_source_makes_two_rows(
    client: TestClient, engine: Engine
) -> None:
    external_id = f"BUG-{uuid4().hex}"
    first = client.post(
        "/bug-reports", json=_body(external_id=external_id, source="jira")
    )
    second = client.post(
        "/bug-reports", json=_body(external_id=external_id, source="sentry")
    )
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] != second.json()["id"]
    assert _count(engine, external_id=external_id) == 2
    again = client.post(
        "/bug-reports", json=_body(external_id=external_id, source="sentry")
    )
    assert again.status_code == 200
    assert again.json()["id"] == second.json()["id"]
    again_jira = client.post(
        "/bug-reports", json=_body(external_id=external_id, source="jira")
    )
    assert again_jira.status_code == 200
    assert again_jira.json()["id"] == first.json()["id"]
    assert _count(engine, external_id=external_id) == 2


def test_no_external_id_twice_makes_two_rows(
    client: TestClient, engine: Engine
) -> None:
    body = _body()
    first = client.post("/bug-reports", json=body)
    second = client.post("/bug-reports", json=body)
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] != second.json()["id"]
    assert _count(engine, title=body["title"]) == 2


def test_concurrent_duplicate_posts_create_one_row(
    pg_schema: str, engine: Engine
) -> None:
    workers = 10
    external_id = f"BUG-{uuid4().hex}"
    body = _body(external_id=external_id)
    barrier = threading.Barrier(workers)
    results: list[tuple[int, str]] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def post() -> None:
        try:
            client = TestClient(app)
            barrier.wait(timeout=30)
            response = client.post("/bug-reports", json=body)
            with lock:
                results.append((response.status_code, response.json()["id"]))
        except BaseException as exc:  # noqa: BLE001 - surfaced in the main thread
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=post) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert errors == []
    assert len(results) == workers
    statuses = sorted(status for status, _ in results)
    assert statuses == [200] * (workers - 1) + [202]
    assert len({report_id for _, report_id in results}) == 1
    assert _count(engine, external_id=external_id) == 1


def test_get_unknown_id_is_404(client: TestClient) -> None:
    assert client.get(f"/bug-reports/{uuid4()}").status_code == 404


def test_migration_creates_table_constraint_and_index(engine: Engine) -> None:
    inspector = inspect(engine)
    assert "bug_reports" in inspector.get_table_names()
    uniques = inspector.get_unique_constraints("bug_reports")
    assert any(u["column_names"] == ["source", "external_id"] for u in uniques)
    indexes = inspector.get_indexes("bug_reports")
    assert any(i["column_names"] == ["created_at"] for i in indexes)


def test_nul_character_in_title_is_rejected_with_422_and_not_stored(
    pg_schema: str, engine: Engine
) -> None:
    # PostgreSQL cannot hold NUL, so it is rejected at the input boundary (validation, 422)
    # instead of failing in the driver (500).
    client = TestClient(app, raise_server_exceptions=False)
    before = _count_all(engine)
    response = client.post("/bug-reports", json=_body(title="bad\x00title"))
    assert response.status_code == 422
    assert _count_all(engine) == before
