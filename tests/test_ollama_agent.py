import json
from typing import Any
from unittest.mock import MagicMock

import httpx2
import openai
import pytest

from app.adapters.llm.ollama_agent import OllamaAgentLLM
from app.models.agent import AgentMessage, ToolSpec
from app.ports import LLMTransportError

FAKE_BASE_URL = "http://localhost:11434/v1"


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "http://localhost:11434/v1/chat/completions")


def _usage(prompt_tokens: int = 10, completion_tokens: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.prompt_tokens = prompt_tokens
    usage.completion_tokens = completion_tokens
    return usage


def _tool_call(
    name: str, arguments: dict[str, Any], call_id: str = "call_1"
) -> MagicMock:
    tool_call = MagicMock()
    tool_call.id = call_id
    tool_call.function.name = name
    tool_call.function.arguments = json.dumps(arguments)
    return tool_call


def _response(
    *,
    finish_reason: str,
    content: str | None = None,
    tool_calls: list[Any] | None = None,
) -> MagicMock:
    message = MagicMock()
    message.content = content
    message.tool_calls = tool_calls
    choice = MagicMock()
    choice.finish_reason = finish_reason
    choice.message = message
    response = MagicMock()
    response.choices = [choice]
    response.model = "qwen2.5:7b"
    response.usage = _usage()
    return response


def _make_llm() -> OllamaAgentLLM:
    return OllamaAgentLLM(
        base_url=FAKE_BASE_URL,
        model="qwen2.5:7b",
        timeout_seconds=5.0,
        max_output_tokens=256,
    )


def _patch_client(llm: OllamaAgentLLM, create_side_effect: Any) -> MagicMock:
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = create_side_effect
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


def test_step_returns_tool_calls_on_tool_calls_finish() -> None:
    llm = _make_llm()
    _patch_client(
        llm,
        [
            _response(
                finish_reason="tool_calls",
                tool_calls=[_tool_call("search_incidents", {"query": "500 error"})],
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


def test_step_returns_final_answer_on_stop_finish() -> None:
    llm = _make_llm()
    _patch_client(llm, [_response(finish_reason="stop", content="done")])

    step = llm.step([AgentMessage(role="user", content="investigate")], _tools())

    assert step.final_answer == "done"
    assert step.tool_calls == []


def test_step_omits_tools_kwarg_when_no_tools_given() -> None:
    llm = _make_llm()
    mock_client = _patch_client(llm, [_response(finish_reason="stop", content="done")])

    llm.step([AgentMessage(role="user", content="summarize")], [])

    assert "tools" not in mock_client.chat.completions.create.call_args.kwargs


def test_step_converts_tool_result_message_to_native_shape() -> None:
    llm = _make_llm()
    mock_client = _patch_client(llm, [_response(finish_reason="stop", content="done")])

    llm.step(
        [
            AgentMessage(role="user", content="investigate"),
            AgentMessage(
                role="tool",
                content="result text",
                tool_call_id="call_1",
                tool_name="search_incidents",
            ),
        ],
        [],
    )

    sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
    tool_result_message = sent_messages[-1]
    assert tool_result_message["role"] == "tool"
    assert tool_result_message["tool_call_id"] == "call_1"
    assert tool_result_message["content"] == "result text"


def test_missing_usage_raises_transport_error() -> None:
    llm = _make_llm()
    response = _response(finish_reason="stop", content="done")
    response.usage = None
    _patch_client(llm, [response])

    with pytest.raises(LLMTransportError):
        llm.step([AgentMessage(role="user", content="investigate")], _tools())


def test_non_retryable_transport_error_raises() -> None:
    llm = _make_llm()
    auth_error = openai.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(llm, [auth_error])

    with pytest.raises(LLMTransportError):
        llm.step([AgentMessage(role="user", content="investigate")], _tools())

    assert mock_client.chat.completions.create.call_count == 1
