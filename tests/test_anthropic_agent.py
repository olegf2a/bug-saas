from typing import Any
from unittest.mock import MagicMock

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from app.adapters.llm.anthropic_agent import AnthropicAgentLLM
from app.models.agent import AgentMessage, ToolSpec
from app.ports import LLMTransportError

FAKE_API_KEY = "sk-ant-totally-fake-test-key-marker"  # pragma: allowlist secret


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _usage(input_tokens: int = 10, output_tokens: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.input_tokens = input_tokens
    usage.output_tokens = output_tokens
    return usage


def _text_block(text: str) -> MagicMock:
    block = MagicMock()
    block.type = "text"
    block.text = text
    return block


def _tool_use_block(
    name: str, input_: dict[str, Any], block_id: str = "tu_1"
) -> MagicMock:
    block = MagicMock()
    block.type = "tool_use"
    block.name = name
    block.input = input_
    block.id = block_id
    return block


def _response(*, stop_reason: str, content: list[Any]) -> MagicMock:
    response = MagicMock()
    response.stop_reason = stop_reason
    response.content = content
    response.model = "claude-haiku-4-5"
    response.usage = _usage()
    return response


def _make_llm() -> AnthropicAgentLLM:
    return AnthropicAgentLLM(
        api_key=SecretStr(FAKE_API_KEY),
        model="claude-haiku-4-5",
        timeout_seconds=5.0,
        max_output_tokens=256,
    )


def _patch_client(llm: AnthropicAgentLLM, create_side_effect: Any) -> MagicMock:
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = create_side_effect
    llm._client = mock_client
    return mock_client


def _tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="search_incidents",
            description="Search similar incidents.",
            parameters={"type": "object", "properties": {"query": {"type": "string"}}},
            is_destructive=False,
        )
    ]


def test_step_returns_tool_calls_on_tool_use() -> None:
    llm = _make_llm()
    _patch_client(
        llm,
        [
            _response(
                stop_reason="tool_use",
                content=[_tool_use_block("search_incidents", {"query": "500 error"})],
            )
        ],
    )

    step = llm.step([AgentMessage(role="user", content="investigate")], _tools())

    assert step.final_answer is None
    assert len(step.tool_calls) == 1
    assert step.tool_calls[0].tool_name == "search_incidents"
    assert step.tool_calls[0].tool_arguments == {"query": "500 error"}
    assert step.usage.prompt_tokens == 10
    assert step.usage.completion_tokens == 5


def test_step_returns_final_answer_on_end_turn() -> None:
    llm = _make_llm()
    _patch_client(
        llm, [_response(stop_reason="end_turn", content=[_text_block("done")])]
    )

    step = llm.step([AgentMessage(role="user", content="investigate")], _tools())

    assert step.final_answer == "done"
    assert step.tool_calls == []


def test_step_omits_tools_kwarg_when_no_tools_given() -> None:
    llm = _make_llm()
    mock_client = _patch_client(
        llm, [_response(stop_reason="end_turn", content=[_text_block("done")])]
    )

    llm.step([AgentMessage(role="user", content="summarize")], [])

    assert "tools" not in mock_client.messages.create.call_args.kwargs


def test_step_converts_tool_result_message_to_native_shape() -> None:
    llm = _make_llm()
    mock_client = _patch_client(
        llm, [_response(stop_reason="end_turn", content=[_text_block("done")])]
    )

    llm.step(
        [
            AgentMessage(role="user", content="investigate"),
            AgentMessage(
                role="tool",
                content="result text",
                tool_call_id="tu_1",
                tool_name="search_incidents",
            ),
        ],
        [],
    )

    sent_messages = mock_client.messages.create.call_args.kwargs["messages"]
    tool_result_message = sent_messages[-1]
    assert tool_result_message["role"] == "user"
    assert tool_result_message["content"][0]["type"] == "tool_result"
    assert tool_result_message["content"][0]["tool_use_id"] == "tu_1"


def test_non_retryable_transport_error_raises() -> None:
    llm = _make_llm()
    auth_error = anthropic.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(llm, [auth_error])

    with pytest.raises(LLMTransportError):
        llm.step([AgentMessage(role="user", content="investigate")], _tools())

    assert mock_client.messages.create.call_count == 1
