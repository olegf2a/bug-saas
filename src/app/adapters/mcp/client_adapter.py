"""`ToolExecutorPort` over a real MCP server, reached as a client over Streamable HTTP.

`AgentRunner` (`app.services.agent_runner`) only ever calls through `ToolExecutorPort`
(`app.ports`); this adapter is the one place that port is backed by this project's own
MCP server (`adapters/mcp/server.py`) rather than a fake. `ToolSpec.is_destructive`
(read here from the wire's `destructiveHint` annotation) is what lets `AgentRunner`'s
HITL gate tell a safe-to-run call from one that needs approval -- the gate itself lives
in `AgentRunner`, not here or in the MCP server (see `design.md`'s Risk/Trade-off entry
on this).

Every call opens a fresh connection (connect, call, disconnect) rather than holding a
session open across calls: simpler, and this project's scope has no requirement for a
long-lived session (a destructive call being approved minutes later, across a HITL
pause, already goes through a brand new `execute()` call either way).

`app.ports`'s `ToolExecutorPort` is synchronous, matching every other port in this
project; the MCP client SDK itself is async, so each method wraps its one round trip in
`anyio.run`.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

import anyio
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import StreamableHTTPError, streamable_http_client
from mcp.shared.exceptions import ConnectionClosedError
from mcp.types import CallToolResult, TextContent, Tool

from app.models.agent import ToolResult, ToolSpec
from app.ports import ToolExecutionTransportError

_T = TypeVar("_T")

# Per the MCP spec, a missing `destructiveHint` means "assume the worse": a tool with
# no annotation (or an annotation that omits this hint) is treated as destructive,
# never as implicitly safe. A careless or malicious third-party server that simply
# doesn't set the hint must not thereby dodge the HITL gate it would otherwise trip.
_DEFAULT_DESTRUCTIVE_WHEN_UNANNOTATED = True


def _tool_to_spec(tool: Tool) -> ToolSpec:
    destructive = _DEFAULT_DESTRUCTIVE_WHEN_UNANNOTATED
    if tool.annotations is not None and tool.annotations.destructive_hint is not None:
        destructive = tool.annotations.destructive_hint
    return ToolSpec(
        name=tool.name,
        description=tool.description or "",
        parameters=dict(tool.input_schema),
        is_destructive=destructive,
    )


def _result_text(result: CallToolResult) -> str:
    parts = [block.text for block in result.content if isinstance(block, TextContent)]
    return "\n".join(parts)


_TRANSPORT_EXCEPTIONS: tuple[type[Exception], ...] = (
    httpx2.HTTPError,
    ConnectionClosedError,
    StreamableHTTPError,
    OSError,
    TimeoutError,
)


def _is_transport_failure(exc: BaseException) -> bool:
    """True if `exc` is -- or is an `ExceptionGroup` wrapping only -- a known
    transport failure. `anyio`'s structured concurrency (`streamable_http_client`'s
    internal `TaskGroup`) wraps a real connection failure in an `ExceptionGroup`
    that `isinstance(exc, _TRANSPORT_EXCEPTIONS)` would never match on its own,
    even though the wrapped exception does -- unwrap recursively rather than
    checking the outer exception's type alone. A group containing anything
    unexpected is NOT treated as a transport failure, so it propagates unchanged
    instead of being silently misreported as one.
    """
    if isinstance(exc, ExceptionGroup):
        return all(_is_transport_failure(sub) for sub in exc.exceptions)
    return isinstance(exc, _TRANSPORT_EXCEPTIONS)


def _leaf_exception_name(exc: BaseException) -> str:
    """The innermost exception type's name, unwrapping `ExceptionGroup` -- for a
    useful message rather than just `"ExceptionGroup"` every time.
    """
    if isinstance(exc, ExceptionGroup) and exc.exceptions:
        return _leaf_exception_name(exc.exceptions[0])
    return type(exc).__name__


class McpToolExecutorAdapter:
    """`ToolExecutorPort` backed by a real MCP server over Streamable HTTP."""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    def list_tools(self) -> list[ToolSpec]:
        async def _list() -> list[ToolSpec]:
            async with (
                streamable_http_client(self._base_url) as (
                    read_stream,
                    write_stream,
                ),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                result = await session.list_tools()
                return [_tool_to_spec(tool) for tool in result.tools]

        return self._run(_list)

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        async def _execute() -> ToolResult:
            async with (
                streamable_http_client(self._base_url) as (
                    read_stream,
                    write_stream,
                ),
                ClientSession(read_stream, write_stream) as session,
            ):
                await session.initialize()
                outcome = await session.call_tool(tool_name, arguments)
                if not isinstance(outcome, CallToolResult):
                    raise ToolExecutionTransportError(
                        f"unexpected response calling tool {tool_name!r}: "
                        f"{type(outcome).__name__}"
                    )
                return ToolResult(
                    content=_result_text(outcome), is_error=outcome.is_error
                )

        return self._run(_execute)

    def _run(self, call: Callable[[], Awaitable[_T]]) -> _T:
        try:
            return anyio.run(call)
        except Exception as exc:
            if _is_transport_failure(exc):
                raise ToolExecutionTransportError(
                    f"MCP transport failure: {_leaf_exception_name(exc)}"
                ) from exc
            raise
