"""Unit tests for `McpToolExecutorAdapter`'s pure wire-shape conversion helpers.

The adapter's `list_tools`/`execute` methods need a real MCP connection (covered by
`tests/integration/test_mcp_client_adapter.py`, against a real server over a real
Streamable HTTP connection); `_tool_to_spec`/`_result_text` are the pure, no-network
pieces of that conversion and are tested directly here so `make check` (no database,
no network) still exercises every branch -- in particular the "missing/partial
annotation defaults to destructive" rule, which is the one with real security weight.
"""

import pytest
from mcp.types import CallToolResult, ImageContent, TextContent, Tool, ToolAnnotations

from app.adapters.mcp.client_adapter import (
    McpToolExecutorAdapter,
    _is_transport_failure,
    _result_text,
    _tool_to_spec,
)
from app.ports import ToolExecutionTransportError


def test_unannotated_tool_defaults_to_destructive() -> None:
    tool = Tool(name="mystery", description="d", input_schema={})

    spec = _tool_to_spec(tool)

    assert spec.is_destructive is True


def test_annotation_present_but_destructive_hint_missing_defaults_to_destructive() -> (
    None
):
    tool = Tool(
        name="partial",
        description="d",
        input_schema={},
        annotations=ToolAnnotations(read_only_hint=False),
    )

    spec = _tool_to_spec(tool)

    assert spec.is_destructive is True


def test_explicit_destructive_hint_false_is_trusted() -> None:
    tool = Tool(
        name="safe",
        description="d",
        input_schema={"properties": {"q": {}}},
        annotations=ToolAnnotations(destructive_hint=False),
    )

    spec = _tool_to_spec(tool)

    assert spec.is_destructive is False
    assert spec.parameters == {"properties": {"q": {}}}


def test_explicit_destructive_hint_true_is_trusted() -> None:
    tool = Tool(
        name="dangerous",
        description="d",
        input_schema={},
        annotations=ToolAnnotations(destructive_hint=True),
    )

    spec = _tool_to_spec(tool)

    assert spec.is_destructive is True


def test_is_transport_failure_unwraps_exception_group() -> None:
    # anyio's structured concurrency wraps a real connection failure this way; a
    # bare `isinstance(exc, (OSError, ...))` check would never match the group
    # itself, only an unwrapped leaf -- this is the bug this test pins.
    group = ExceptionGroup("unhandled errors in a TaskGroup", [ConnectionError("x")])

    assert _is_transport_failure(group) is True


def test_is_transport_failure_rejects_group_with_an_unexpected_leaf() -> None:
    group = ExceptionGroup(
        "unhandled errors in a TaskGroup", [ValueError("not transport")]
    )

    assert _is_transport_failure(group) is False


def test_list_tools_against_an_unreachable_server_raises_transport_error() -> None:
    # No real MCP server needed -- port 1 refuses the connection immediately, which
    # is exactly the real-world failure mode (server down/restarting) this adapter
    # must turn into ToolExecutionTransportError, not let an ExceptionGroup escape.
    adapter = McpToolExecutorAdapter(base_url="http://127.0.0.1:1/mcp")

    with pytest.raises(ToolExecutionTransportError):
        adapter.list_tools()


def test_result_text_joins_only_text_blocks() -> None:
    result = CallToolResult(
        content=[
            TextContent(type="text", text="first"),
            ImageContent(type="image", data="ignored", mime_type="image/png"),
            TextContent(type="text", text="second"),
        ],
        is_error=False,
    )

    assert _result_text(result) == "first\nsecond"
