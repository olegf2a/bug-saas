"""Integration test for `McpToolExecutorAdapter` (task 5.1 of `agents-and-mcp`):
`ToolExecutorPort` implemented as a real MCP client talking, over a real Streamable
HTTP connection, to this project's own MCP server (`adapters/mcp/server.py`).

The server under test here is run in-process in a background thread (via `uvicorn`,
bound to an ephemeral localhost port) rather than as a separately started process --
simpler for a test's setup/teardown, and the client/server relationship is still real:
a genuine HTTP connection and the real MCP JSON-RPC wire protocol (`ClientSession` /
`streamable_http_client`), not the in-process shortcuts (`server.call_tool()` directly)
`tests/test_mcp_server.py`'s unit tests use.

`propose_ticket_update` goes through the REAL `PgReportRepository` against the same
real, migrated test-Postgres schema `tests/integration/conftest.py`'s `pg_schema`/
`engine` fixtures already set up for every other integration test in this directory --
proving the full stack (client -> wire -> server -> repository -> Postgres) actually
persists the status change.

`search_incidents`/`get_runbook_steps` are the one deliberate exception: the server's
own `_retriever()` composition point builds a REAL embedding adapter (Ollama or OpenAI)
from `Settings.embedding_provider`, and this test environment has no guarantee either
is actually reachable. `PgHybridRetriever`'s own SQL/fusion correctness is already
proven against a real Postgres in `test_pg_hybrid_retriever.py`; this test's job is
proving the CLIENT/SERVER wire protocol round-trip works, not re-proving retrieval SQL.
So this test monkeypatches `adapters.mcp.server._retriever` to a fully in-memory
`FakeRetriever` (same fixture `tests/test_mcp_server.py`'s unit tests use) for the
duration of the in-process server -- legitimate here specifically because the server
runs in the SAME Python process (a background thread), so patching its module-level
composition point before starting it takes effect for real requests it then serves.
"""

from __future__ import annotations

import contextlib
import socket
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
import uvicorn
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.adapters.mcp import server as mcp_server
from app.adapters.mcp.client_adapter import McpToolExecutorAdapter
from app.adapters.pg_repository import PgReportRepository
from app.models.bug_report import BugReportCreate, Kind, Source
from app.models.knowledge import RetrievedChunk
from app.ports import RetrieverPort
from tests.fakes import FakeRetriever

pytestmark = pytest.mark.integration


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def running_mcp_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Run `adapters.mcp.server.server` for real over Streamable HTTP, in a background
    thread, for the duration of one test. Yields the server's base URL.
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
    app = mcp_server.server.streamable_http_app(streamable_http_path="/mcp")
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5.0
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("MCP test server did not start in time")
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def _seed_report(engine: Engine) -> str:
    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        repo = PgReportRepository(session)
        report, _created = repo.add(
            BugReportCreate(
                kind=Kind.BUG,
                source=Source.SENTRY,
                title="Checkout fails with 500",
                description="Promo code missing from order payload.",
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )
        repo.commit()
        return str(report.id)


def test_list_tools_over_the_wire(running_mcp_server: str) -> None:
    adapter = McpToolExecutorAdapter(base_url=running_mcp_server)

    tools = adapter.list_tools()

    by_name = {tool.name: tool for tool in tools}
    assert by_name.keys() >= {
        "search_incidents",
        "get_runbook_steps",
        "propose_ticket_update",
    }
    assert by_name["search_incidents"].is_destructive is False
    assert by_name["propose_ticket_update"].is_destructive is True


def test_search_incidents_over_the_wire(running_mcp_server: str) -> None:
    adapter = McpToolExecutorAdapter(base_url=running_mcp_server)

    result = adapter.execute("search_incidents", {"query": "checkout 500", "limit": 1})

    assert result.is_error is False
    assert "promo_code" in result.content


def test_bad_argument_returns_tool_error_not_a_transport_error(
    running_mcp_server: str,
) -> None:
    adapter = McpToolExecutorAdapter(base_url=running_mcp_server)

    result = adapter.execute("search_incidents", {"query": "x", "limit": 0})

    assert result.is_error is True
    assert "limit" in result.content


def test_propose_ticket_update_persists_through_the_real_repository(
    running_mcp_server: str, engine: Engine
) -> None:
    report_id = _seed_report(engine)
    adapter = McpToolExecutorAdapter(base_url=running_mcp_server)

    result = adapter.execute(
        "propose_ticket_update", {"report_id": report_id, "new_status": "triaged"}
    )

    assert result.is_error is False
    assert "triaged" in result.content

    session_factory = sessionmaker(bind=engine)
    with session_factory() as session:
        stored = PgReportRepository(session).get(uuid.UUID(report_id))
    assert stored is not None
    assert stored.status.value == "triaged"
