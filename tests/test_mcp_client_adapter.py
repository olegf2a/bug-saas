"""Unit tests for `McpToolExecutorAdapter`'s pure wire-shape conversion helpers.

The adapter's `list_tools`/`execute` methods need a real MCP connection (covered by
`tests/integration/test_mcp_client_adapter.py`, against a real server over a real
Streamable HTTP connection); `_tool_to_spec`/`_result_text` are the pure, no-network
pieces of that conversion and are tested directly here so `make check` (no database,
no network) still exercises every branch -- in particular the "missing/partial
annotation defaults to destructive" rule, which is the one with real security weight.
"""

from mcp.types import CallToolResult, ImageContent, TextContent, Tool, ToolAnnotations

from app.adapters.mcp.client_adapter import _result_text, _tool_to_spec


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
