import asyncio
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.bug_reports import get_repository
from app.core.config import get_settings
from app.main import app, lifespan
from tests.fakes import InMemoryReportRepository

# Distinctive fixture values (not real secrets) used only to assert they never
# get echoed back in a validation-error response.
SECRET_TITLE = "Distinctive-Secret-Title-QQ"  # noqa: S105
SECRET_DESC = "Distinctive-Secret-Description-ZZ"  # noqa: S105


@pytest.fixture
def client() -> Iterator[TestClient]:
    app.dependency_overrides[get_repository] = lambda: InMemoryReportRepository()
    yield TestClient(app)
    app.dependency_overrides.clear()


def _payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": "bug",
        "source": "jira",
        "title": SECRET_TITLE,
        "description": SECRET_DESC,
        "occurred_at": "2026-01-01T00:00:00Z",
    }
    body.update(overrides)
    return body


def test_422_does_not_echo_input(client: TestClient) -> None:
    response = client.post("/bug-reports", json=_payload(source="nope", id="abc"))
    assert response.status_code == 422
    assert SECRET_TITLE not in response.text
    assert SECRET_DESC not in response.text
    assert "nope" not in response.text
    for error in response.json()["detail"]:
        assert set(error) <= {"loc", "msg", "type"}


def test_422_keeps_loc_and_type(client: TestClient) -> None:
    response = client.post("/bug-reports", json=_payload(title="x" * 201))
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "title"]
    assert error["type"] == "string_too_long"
    assert error["msg"]
    assert "x" * 201 not in response.text


def test_422_cases_still_422(client: TestClient) -> None:
    assert client.post("/bug-reports", json=_payload(source="nope")).status_code == 422
    assert (
        client.post("/bug-reports", json=_payload(id=str(uuid4()))).status_code == 422
    )
    assert client.get("/bug-reports/not-a-uuid").status_code == 422


def test_openapi_still_documents_422(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "422" in paths["/bug-reports"]["post"]["responses"]


async def _run_lifespan() -> None:
    async with lifespan(app):
        pass


@pytest.fixture
def clean_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.usefixtures("clean_settings")
def test_lifespan_fails_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL") as info:
        asyncio.run(_run_lifespan())
    assert info.value.__cause__ is None


@pytest.mark.usefixtures("clean_settings")
def test_lifespan_ok_with_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:topsecret@localhost/db")
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-test-not-real")
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "30")
    asyncio.run(_run_lifespan())
