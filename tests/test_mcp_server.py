import contextlib
from collections.abc import Iterator

import anyio
import pytest

from app.adapters.mcp import server as mcp_server
from app.adapters.mcp.server import (
    _MAX_RESULT_ITEMS,
    _MAX_SNIPPET_CHARS,
    _TRUNCATION_MARKER,
    get_runbook_steps,
    search_incidents,
)
from app.models.knowledge import RetrievedChunk
from app.ports import RetrieverPort
from mcp.server.mcpserver.exceptions import ToolError
from tests.fakes import FakeRetriever


def _chunk(chunk_id: str, source_type: str, content: str = "content", score: float = 1.0) -> RetrievedChunk:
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


def test_list_tools_includes_both_read_only_tools() -> None:
    tools = anyio.run(mcp_server.server.list_tools)
    names = {tool.name: tool for tool in tools}
    assert "search_incidents" in names
    assert "get_runbook_steps" in names
    search_annotations = names["search_incidents"].annotations
    runbook_annotations = names["get_runbook_steps"].annotations
    assert search_annotations is not None and search_annotations.read_only_hint is True
    assert runbook_annotations is not None and runbook_annotations.read_only_hint is True


def test_search_incidents_passes_limit_through_as_top_k(monkeypatch: pytest.MonkeyPatch) -> None:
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
