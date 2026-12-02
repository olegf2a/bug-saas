import json
import logging
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.bug_reports import get_repository
from app.main import app
from app.models.bug_report import BugReportCreate, BugReportRead
from app.ports import StorageUnavailable
from tests.fakes import InMemoryReportRepository

TITLE = "Distinctive-Title-XYZ"


class CommitFailingRepository(InMemoryReportRepository):
    def commit(self) -> None:
        super().commit()
        raise StorageUnavailable("commit down")


class GetFailingRepository(InMemoryReportRepository):
    def get(self, report_id: UUID) -> BugReportRead | None:
        raise StorageUnavailable("get down")


class FailingRepository(InMemoryReportRepository):
    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        raise StorageUnavailable("db down")


@pytest.fixture
def repo() -> Iterator[InMemoryReportRepository]:
    fake = InMemoryReportRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(repo: InMemoryReportRepository) -> TestClient:
    return TestClient(app)


def _body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "kind": "bug",
        "source": "jira",
        "title": TITLE,
        "description": "it broke",
        "occurred_at": "2026-01-01T00:00:00Z",
    }
    body.update(overrides)
    return body


def test_valid_report_accepted(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    response = client.post("/bug-reports", json=_body())
    assert response.status_code == 202
    data = response.json()
    assert data["status"] == "queued"
    assert repo.get(UUID(data["id"])) is not None


class _EventRepository(InMemoryReportRepository):
    """Fake that records commit() into a list shared with the ASGI wrapper."""

    def __init__(self, events: list[str]) -> None:
        super().__init__()
        self.events = events

    def commit(self) -> None:
        super().commit()
        self.events.append("commit")


def _recording_client(events: list[str], repo: InMemoryReportRepository) -> TestClient:
    """Client whose ASGI wrapper appends "response.start" when the response begins."""

    async def wrapper(scope: Any, receive: Any, send: Any) -> None:
        async def recording_send(message: Any) -> None:
            if message["type"] == "http.response.start":
                events.append("response.start")
            await send(message)

        await app(scope, receive, recording_send)

    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(wrapper)


def test_commit_runs_before_response_starts(repo: InMemoryReportRepository) -> None:
    events: list[str] = []
    client = _recording_client(events, _EventRepository(events))
    response = client.post("/bug-reports", json=_body())
    assert response.status_code == 202
    assert events == ["commit", "response.start"]


def test_duplicate_has_no_commit_before_response(
    repo: InMemoryReportRepository,
) -> None:
    events: list[str] = []
    client = _recording_client(events, _EventRepository(events))
    assert (
        client.post("/bug-reports", json=_body(external_id="BUG-7")).status_code == 202
    )
    events.clear()
    response = client.post("/bug-reports", json=_body(external_id="BUG-7"))
    assert response.status_code == 200
    assert events == ["response.start"]


def test_client_supplied_id_rejected(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    response = client.post("/bug-reports", json=_body(id=str(uuid4())))
    assert response.status_code == 422
    assert repo.calls == []


def test_oversized_title_rejected(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    response = client.post("/bug-reports", json=_body(title="x" * 201))
    assert response.status_code == 422
    assert repo.calls == []


def test_unknown_source_rejected(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    assert client.post("/bug-reports", json=_body(source="nope")).status_code == 422
    assert repo.calls == []


def test_oversized_body_with_content_length(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    response = client.post("/bug-reports", json=_body(description="x" * 300_000))
    assert response.status_code == 413
    assert repo.calls == []


def test_oversized_body_without_content_length(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(40):
            yield b"x" * 8192

    request = client.build_request("POST", "/bug-reports", content=chunks())
    assert "content-length" not in request.headers
    response = client.send(request)
    assert response.status_code == 413
    assert repo.calls == []


def _sized_body(size: int) -> bytes:
    """Valid report JSON of exactly `size` bytes (padded with trailing whitespace)."""
    base = json.dumps(_body(), separators=(",", ":")).encode()
    body = base + b" " * (size - len(base))
    assert len(body) == size
    return body


def test_body_exactly_at_limit_accepted(client: TestClient) -> None:
    response = client.post(
        "/bug-reports",
        content=_sized_body(262144),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 202


def test_body_one_byte_over_limit_rejected(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    response = client.post(
        "/bug-reports",
        content=_sized_body(262145),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert repo.calls == []


@pytest.mark.parametrize(
    ("external_id", "status"), [("", 422), ("e" * 256, 422), ("e" * 255, 202)]
)
def test_external_id_bounds(
    client: TestClient, repo: InMemoryReportRepository, external_id: str, status: int
) -> None:
    assert (
        client.post("/bug-reports", json=_body(external_id=external_id)).status_code
        == status
    )
    assert ("add" in repo.calls) is (status == 202)


def test_duplicate_returns_200_with_original_id(
    client: TestClient, repo: InMemoryReportRepository
) -> None:
    first = client.post("/bug-reports", json=_body(external_id="BUG-7"))
    second = client.post("/bug-reports", json=_body(external_id="BUG-7"))
    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json() == first.json()
    assert repo.calls.count("commit") == 1


def test_same_external_id_other_source_is_new(client: TestClient) -> None:
    first = client.post("/bug-reports", json=_body(external_id="BUG-7"))
    second = client.post(
        "/bug-reports", json=_body(external_id="BUG-7", source="sentry")
    )
    assert second.status_code == 202
    assert second.json()["id"] != first.json()["id"]


def test_no_external_id_twice_creates_two(client: TestClient) -> None:
    first = client.post("/bug-reports", json=_body())
    second = client.post("/bug-reports", json=_body())
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] != second.json()["id"]


def test_storage_failure_returns_503_without_leak() -> None:
    app.dependency_overrides[get_repository] = lambda: FailingRepository()
    try:
        response = TestClient(app).post("/bug-reports", json=_body())
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert TITLE not in response.text
    assert "db down" not in response.text


def test_commit_failure_returns_503_not_202() -> None:
    fake = CommitFailingRepository()
    app.dependency_overrides[get_repository] = lambda: fake
    try:
        response = TestClient(app).post("/bug-reports", json=_body())
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert "id" not in response.json()
    assert TITLE not in response.text
    assert fake.calls == ["add", "commit"]


def test_get_storage_failure_returns_503() -> None:
    app.dependency_overrides[get_repository] = lambda: GetFailingRepository()
    try:
        response = TestClient(app).get(f"/bug-reports/{uuid4()}")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert "get down" not in response.text


def test_get_existing(client: TestClient) -> None:
    posted = client.post("/bug-reports", json=_body()).json()
    response = client.get(f"/bug-reports/{posted['id']}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == posted["id"]
    assert data["status"] == "queued"
    assert data["title"] == TITLE


def test_get_unknown_404(client: TestClient) -> None:
    assert client.get(f"/bug-reports/{uuid4()}").status_code == 404


def test_get_malformed_id_422(client: TestClient) -> None:
    assert client.get("/bug-reports/not-a-uuid").status_code == 422


def test_get_is_read_only(client: TestClient, repo: InMemoryReportRepository) -> None:
    posted = client.post("/bug-reports", json=_body()).json()
    calls = list(repo.calls)
    first = client.get(f"/bug-reports/{posted['id']}").json()
    second = client.get(f"/bug-reports/{posted['id']}").json()
    assert first == second
    assert repo.calls == calls


def test_openapi_lists_endpoints(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    post = paths["/bug-reports"]["post"]["responses"]
    get = paths["/bug-reports/{report_id}"]["get"]["responses"]
    assert {"200", "202", "413", "422", "503"} <= set(post)
    assert {"200", "404", "422", "503"} <= set(get)


def test_ingest_logs_no_report_text(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        client.post("/bug-reports", json=_body(external_id="ext-secret-1"))
    assert any("bug report accepted" in r.getMessage() for r in caplog.records)
    for record in caplog.records:
        assert TITLE not in record.getMessage()
        assert "it broke" not in record.getMessage()
        assert "ext-secret-1" not in record.getMessage()
