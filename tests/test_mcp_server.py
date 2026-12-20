import contextlib
import logging
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from functools import partial
from typing import Any
from uuid import uuid4

import anyio
import pytest
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

from app.adapters.mcp import server as mcp_server
from app.adapters.mcp.server import (
    _MAX_RESULT_ITEMS,
    _MAX_SNIPPET_CHARS,
    _TRUNCATION_MARKER,
    get_runbook_steps,
    health_summary,
    propose_ticket_update,
    search_incidents,
)
from app.models.bug_report import BugReportCreate, Kind, Source
from app.models.knowledge import RetrievedChunk
from app.ports import ReportRepository, RetrieverPort
from tests.fakes import FakeRetriever, InMemoryReportRepository


def _chunk(
    chunk_id: str, source_type: str, content: str = "content", score: float = 1.0
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        source_type=source_type,
        content=content,
        score=score,
        metadata={},
    )


def _patch_retriever(monkeypatch: pytest.MonkeyPatch, fake: FakeRetriever) -> None:
    @contextlib.contextmanager
    def _fake_retriever() -> Iterator[RetrieverPort]:
        yield fake

    monkeypatch.setattr(mcp_server, "_retriever", _fake_retriever)


def _patch_report_repository(
    monkeypatch: pytest.MonkeyPatch, fake: ReportRepository
) -> None:
    @contextlib.contextmanager
    def _fake_repo() -> Iterator[ReportRepository]:
        yield fake

    monkeypatch.setattr(mcp_server, "_report_repository", _fake_repo)


def _create_report() -> BugReportCreate:
    return BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="Boom",
        description="it broke",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_list_tools_includes_both_read_only_tools() -> None:
    tools = anyio.run(mcp_server.server.list_tools)
    names = {tool.name: tool for tool in tools}
    assert "search_incidents" in names
    assert "get_runbook_steps" in names
    search_annotations = names["search_incidents"].annotations
    runbook_annotations = names["get_runbook_steps"].annotations
    assert search_annotations is not None and search_annotations.read_only_hint is True
    assert (
        runbook_annotations is not None and runbook_annotations.read_only_hint is True
    )


def test_search_incidents_passes_limit_through_as_top_k(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeRetriever([_chunk(f"c{i}", "incident") for i in range(8)])
    _patch_retriever(monkeypatch, fake)

    result = search_incidents(query="checkout 500", limit=5)

    assert len(result["results"]) == 5  # type: ignore[arg-type]
    assert fake.queries[-1].top_k == 5
    assert fake.queries[-1].filters.source_type == "incident"


def test_get_runbook_steps_filters_to_runbooks(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeRetriever([_chunk("c1", "runbook")])
    _patch_retriever(monkeypatch, fake)

    result = get_runbook_steps(topic="postgres pool exhaustion", limit=3)

    assert fake.queries[-1].filters.source_type == "runbook"
    assert result["results"][0]["chunk_id"] == "c1"  # type: ignore[index]


def test_long_snippet_is_truncated_with_marker(monkeypatch: pytest.MonkeyPatch) -> None:
    long_content = "x" * (_MAX_SNIPPET_CHARS + 50)
    fake = FakeRetriever([_chunk("c1", "incident", content=long_content)])
    _patch_retriever(monkeypatch, fake)

    result = search_incidents(query="x", limit=1)

    snippet = result["results"][0]["snippet"]  # type: ignore[index]
    assert snippet.endswith(_TRUNCATION_MARKER)
    assert len(snippet) == _MAX_SNIPPET_CHARS + len(_TRUNCATION_MARKER)


def test_repeated_read_only_calls_never_mutate(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeRetriever([_chunk("c1", "incident")])
    _patch_retriever(monkeypatch, fake)

    search_incidents(query="x", limit=1)
    search_incidents(query="x", limit=1)

    # FakeRetriever has no write-side method at all; its own fixture list never changes
    # across calls -- the only thing `retrieve()` does is append to `queries` and read.
    assert len(fake.queries) == 2
    assert fake._chunks == [_chunk("c1", "incident")]


@pytest.mark.parametrize("limit", [0, _MAX_RESULT_ITEMS + 1])
def test_out_of_range_limit_rejected_without_calling_retriever(
    monkeypatch: pytest.MonkeyPatch, limit: int
) -> None:
    calls: list[str] = []

    @contextlib.contextmanager
    def _tracking_retriever() -> Iterator[RetrieverPort]:
        calls.append("entered")
        yield FakeRetriever([])

    monkeypatch.setattr(mcp_server, "_retriever", _tracking_retriever)

    with pytest.raises(ToolError, match=str(_MAX_RESULT_ITEMS)):
        search_incidents(query="x", limit=limit)

    assert calls == []


def test_list_tools_includes_the_destructive_tool() -> None:
    tools = anyio.run(mcp_server.server.list_tools)
    names = {tool.name: tool for tool in tools}
    assert "propose_ticket_update" in names
    annotations = names["propose_ticket_update"].annotations
    assert annotations is not None
    assert annotations.destructive_hint is True
    assert annotations.read_only_hint is False


def test_propose_ticket_update_changes_only_the_named_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = InMemoryReportRepository()
    target, _ = repo.add(_create_report())
    other, _ = repo.add(_create_report())
    _patch_report_repository(monkeypatch, repo)

    result = propose_ticket_update(report_id=str(target.id), new_status="triaged")

    assert result == {"report_id": str(target.id), "status": "triaged"}
    assert repo.get(target.id).status.value == "triaged"  # type: ignore[union-attr]
    assert repo.get(other.id).status.value == "queued"  # type: ignore[union-attr]
    assert "commit" in repo.calls


def test_propose_ticket_update_unknown_id_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = InMemoryReportRepository()
    _patch_report_repository(monkeypatch, repo)
    unknown_id = uuid4()

    with pytest.raises(ToolError, match="not found"):
        propose_ticket_update(report_id=str(unknown_id), new_status="triaged")

    assert "commit" not in repo.calls


def test_propose_ticket_update_malformed_id_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    @contextlib.contextmanager
    def _tracking_repo() -> Iterator[ReportRepository]:
        calls.append("entered")
        yield InMemoryReportRepository()

    monkeypatch.setattr(mcp_server, "_report_repository", _tracking_repo)

    with pytest.raises(ToolError, match="UUID"):
        propose_ticket_update(report_id="not-a-uuid", new_status="triaged")

    assert calls == []


def test_propose_ticket_update_invalid_status_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = InMemoryReportRepository()
    target, _ = repo.add(_create_report())
    calls: list[str] = []

    @contextlib.contextmanager
    def _tracking_repo() -> Iterator[ReportRepository]:
        calls.append("entered")
        yield repo

    monkeypatch.setattr(mcp_server, "_report_repository", _tracking_repo)

    with pytest.raises(ToolError, match="triaged"):
        propose_ticket_update(report_id=str(target.id), new_status="queued")

    assert calls == []
    assert repo.get(target.id).status.value == "queued"  # type: ignore[union-attr]


class _FakeResult:
    def __init__(self, rows: Sequence[Any] = (), scalar: int | None = None) -> None:
        self._rows = list(rows)
        self._scalar = scalar

    def all(self) -> list[Any]:
        return self._rows

    def scalar_one(self) -> int:
        assert self._scalar is not None
        return self._scalar


class FakeAggregateSession:
    """Stub `Session`: `execute()` pops queued results in call order, mirroring
    `test_pg_repository.py`'s `FakeSession` pattern.
    """

    def __init__(self, results: Sequence[_FakeResult]) -> None:
        self._results = list(results)

    def execute(self, stmt: Any) -> _FakeResult:
        return self._results.pop(0)

    def close(self) -> None:
        pass


def _patch_aggregate_session(
    monkeypatch: pytest.MonkeyPatch, fake: FakeAggregateSession
) -> None:
    @contextlib.contextmanager
    def _fake_session() -> Iterator[FakeAggregateSession]:
        yield fake

    monkeypatch.setattr(mcp_server, "_aggregate_session", _fake_session)


def test_list_resources_includes_health_summary() -> None:
    resources = anyio.run(mcp_server.server.list_resources)
    uris = {str(resource.uri) for resource in resources}
    assert "service://health-summary" in uris


def test_health_summary_returns_aggregate_counts_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeAggregateSession(
        [
            _FakeResult(rows=[("queued", 2), ("triaged", 1)]),
            _FakeResult(scalar=5),
            _FakeResult(scalar=42),
        ]
    )
    _patch_aggregate_session(monkeypatch, fake)

    result = health_summary()

    assert result == {
        "reports_by_status": {"queued": 2, "triaged": 1},
        "indexed_documents": 5,
        "indexed_chunks": 42,
    }
    # The query only ever selects (status, count) -- it cannot leak a report's own
    # text even in principle. Assert it anyway: no fixture title/description text
    # appears anywhere in the returned structure.
    rendered = str(result)
    assert "Boom" not in rendered
    assert "it broke" not in rendered


def test_tools_list_schema_names_each_tools_parameters() -> None:
    """Full `tools/list` shape, not just names: each tool's own input schema actually
    names its parameters, so a caller can inspect how to call it before ever calling it
    (the `mcp-tool-server` spec's "Tool list is inspectable before any call" scenario,
    in full -- earlier tasks' tests only checked names/annotations).
    """
    tools = anyio.run(mcp_server.server.list_tools)
    by_name = {tool.name: tool for tool in tools}
    assert by_name.keys() >= {
        "search_incidents",
        "get_runbook_steps",
        "propose_ticket_update",
    }
    for name, expected_params in {
        "search_incidents": {"query", "limit"},
        "get_runbook_steps": {"topic", "limit"},
        "propose_ticket_update": {"report_id", "new_status"},
    }.items():
        tool = by_name[name]
        assert tool.description  # non-empty
        schema_properties = set((tool.input_schema or {}).get("properties", {}))
        assert schema_properties == expected_params


def test_underlying_storage_failure_never_leaks_into_the_tool_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real storage/transport failure (connection string, credential, traceback) must
    never reach a caller. `MCPServer.call_tool()` itself raises `UnexpectedToolError`
    for any crash that isn't a deliberate `ToolError` (verified by reading its
    docstring in task 4.1); the actual wire protocol handler (`_handle_call_tool`)
    then returns `CallToolResult(content=[TextContent(text=str(exc))], is_error=True)`
    -- so whatever `str(exc)` is on the raised `UnexpectedToolError` is exactly what a
    real caller over the protocol would see. This test proves that text contains no
    part of the underlying failure, using one composition point (`_retriever`) as a
    representative example -- all three (`_retriever`/`_report_repository`/
    `_aggregate_session`) fail through the exact same tool-crash path, so one proof
    covers the mechanism rather than the specific composition point.
    """
    # Not a real credential shape (avoids tripping the secret scanner / ruff S105 on a
    # string that merely looks like one): a distinctive marker standing in for
    # whatever sensitive text a real underlying failure might carry (a connection
    # string, a credential, a stack trace fragment) -- the mechanism this proves
    # (nothing from the cause reaches the caller) doesn't depend on the marker's shape.
    marker = "DO-NOT-LEAK-THIS-MARKER-9f3a2b1c"

    @contextlib.contextmanager
    def _bad_retriever() -> Iterator[RetrieverPort]:
        raise RuntimeError(f"underlying failure: {marker}")
        yield  # pragma: no cover - unreachable, contextmanager shape only

    monkeypatch.setattr(mcp_server, "_retriever", _bad_retriever)

    with pytest.raises(UnexpectedToolError) as exc_info:
        anyio.run(
            partial(
                mcp_server.server.call_tool,
                "search_incidents",
                {"query": "x", "limit": 1},
            )
        )

    # The marker really was in the underlying failure (the test isn't vacuous)...
    assert exc_info.value.__cause__ is not None
    assert marker in str(exc_info.value.__cause__)
    # ...but never makes it into what the SDK itself turns into the protocol response.
    assert marker not in str(exc_info.value)


def test_search_logs_diagnostics_without_leaking_into_the_response(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Diagnostic/log output and the protocol response are two separate channels: a
    log record vs. a returned dict, never interleaved. (The classic stdio-transport
    "never print() to stdout" rule doesn't literally apply to this server's Streamable
    HTTP transport -- a log line can't corrupt an HTTP response body the way it could
    corrupt a stdio JSON-RPC stream -- but the underlying guarantee this test proves,
    that the two channels never mix, is the transport-agnostic form of that same rule.)
    """
    fake = FakeRetriever([_chunk("c1", "incident", content="some content")])
    _patch_retriever(monkeypatch, fake)

    with caplog.at_level(logging.INFO, logger="app.adapters.mcp.server"):
        result = search_incidents(query="a secret-looking query", limit=1)

    assert any("result_count=1" in record.getMessage() for record in caplog.records)
    # The returned structure is exactly the tool's documented shape -- no stray
    # "log"/"diagnostic" key, and no log record's own text leaked into it.
    assert set(result.keys()) == {"results"}
    rendered = str(result)
    for record in caplog.records:
        assert record.getMessage() not in rendered


def test_health_summary_zero_fills_every_known_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeAggregateSession(
        [
            _FakeResult(rows=[("queued", 3)]),  # no "triaged" row at all
            _FakeResult(scalar=0),
            _FakeResult(scalar=0),
        ]
    )
    _patch_aggregate_session(monkeypatch, fake)

    result = health_summary()

    assert result["reports_by_status"] == {"queued": 3, "triaged": 0}
