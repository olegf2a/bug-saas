import contextlib
import os
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.adapters.mcp import server as mcp_server
from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.knowledge import RetrievedChunk
from app.ports import RetrieverPort
from tests.fakes import FakeRetriever

REPO_ROOT = Path(__file__).resolve().parents[2]


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture(scope="session")
def pg_schema() -> Iterator[str]:
    """Migrate a throwaway schema on the real database and point the app at it.

    Nothing in `public` (or any pre-existing schema) is touched: the schema is named
    `it_<uuid>`, selected through `options=-csearch_path=<schema>` in the URL, and dropped
    at teardown. Skips when DATABASE_URL is unset.
    """
    base = os.environ.get("DATABASE_URL")
    if not base:
        pytest.skip("DATABASE_URL is not set; integration tests need a real PostgreSQL")
    schema = f"it_{uuid4().hex}"
    admin = create_engine(base)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    # `public` stays on the search_path (after the throwaway schema) because
    # `CREATE EXTENSION vector` (migration 0002) installs the `vector` type into `public`
    # (extensions are database-wide, not per-schema); without `public` here, an unqualified
    # `VECTOR(...)` column in a migration run against this throwaway schema fails to resolve
    # the type even though the extension exists.
    scoped = make_url(base).update_query_dict(
        {"options": f"-csearch_path={schema},public"}
    )
    os.environ["DATABASE_URL"] = scoped.render_as_string(hide_password=False)
    _clear_caches()
    try:
        cfg = Config(str(REPO_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(REPO_ROOT / "src/app/db/migrations"))
        command.upgrade(cfg, "head")
        yield schema
    finally:
        get_engine().dispose()
        os.environ["DATABASE_URL"] = base
        _clear_caches()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture
def engine(pg_schema: str) -> Engine:
    return get_engine()


@pytest.fixture
def client(pg_schema: str) -> Iterator[TestClient]:
    """The real app with the real repository dependency (no override)."""
    with TestClient(app) as test_client:
        yield test_client


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def running_mcp_server(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> Iterator[str]:
    """Run `adapters.mcp.server.server` for real over Streamable HTTP, in a background
    thread, for the duration of one test. Yields the server's base URL.

    Depends on `engine` (not just `pg_schema`) so every consumer gets the real,
    migrated test-Postgres schema wired up before the server starts serving requests
    against it (`propose_ticket_update` goes through the real `PgReportRepository`).

    `search_incidents`/`get_runbook_steps` are the one deliberate exception:
    `_retriever()` builds a REAL embedding adapter (Ollama or OpenAI) from
    `Settings.embedding_provider`, and this test environment has no guarantee either
    is reachable. `PgHybridRetriever`'s own SQL/fusion correctness is already proven
    against a real Postgres in `test_pg_hybrid_retriever.py`; tests using this fixture
    are about the client/server wire protocol (and, for task 5.2, `AgentRunner`'s own
    loop), not about re-proving retrieval SQL. So this fixture monkeypatches
    `adapters.mcp.server._retriever` to an in-memory `FakeRetriever` -- legitimate
    here specifically because the server runs in the SAME Python process (a
    background thread), so patching its module-level composition point before
    starting it takes effect for the real requests it then serves.
    """

    @contextlib.contextmanager
    def _fake_retriever() -> Iterator[RetrieverPort]:
        yield FakeRetriever(
            [
                RetrievedChunk(
                    chunk_id="chunk-1",
                    document_id="doc-1",
                    source_type="incident",
                    content="Checkout 500s traced to a missing promo_code field.",
                    score=0.9,
                    metadata={},
                )
            ]
        )

    monkeypatch.setattr(mcp_server, "_retriever", _fake_retriever)

    port = _free_port()
    app_asgi = mcp_server.server.streamable_http_app(streamable_http_path="/mcp")
    config = uvicorn.Config(app_asgi, host="127.0.0.1", port=port, log_level="warning")
    uv_server = uvicorn.Server(config)
    thread = threading.Thread(target=uv_server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while not uv_server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        if not uv_server.started:
            raise RuntimeError("MCP test server did not start in time")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        uv_server.should_exit = True
        thread.join(timeout=5.0)
