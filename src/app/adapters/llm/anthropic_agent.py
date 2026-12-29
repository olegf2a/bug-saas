"""Anthropic-backed implementation of `AgentLLMPort`.

Unlike `anthropic_classifier.py`'s `AnthropicTriageClassifier`, this adapter has no
structured-output contract: a step either requests tool calls or answers with free text,
decided purely by `response.stop_reason`. It reuses the same transport-retry machinery
(`app.adapters.llm.retry.call_with_transport_retry`) and logging shape as the existing
adapter, but not its validation-retry/`output_config` machinery, which is specific to
`TriageResult`'s closed schema.

Never logs message content or the API key.

Task 4.4 (prompt-caching prefix ordering) reviewed this adapter and found no adapter-level
change needed: `tools` is already a structurally separate `call_kwargs["tools"]` field from
`call_kwargs["messages"]`, never interleaved into one string by this adapter, and everything
inside `messages` is caller-supplied conversation history built upstream
(`services/agent_runner.py`), out of scope for an adapter-only change.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar, cast

import anthropic
from pydantic import SecretStr

from app.adapters.llm.retry import call_with_transport_retry
from app.models.agent import (
    AgentMessage,
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolSpec,
)

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


def _message_to_native(message: AgentMessage) -> dict[str, Any]:
    if message.role == "tool":
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id,
                    "content": message.content,
                }
            ],
        }
    if message.role == "assistant" and message.tool_calls:
        return {
            "role": "assistant",
            "content": [
                {
                    "type": "tool_use",
                    "id": call.call_id,
                    "name": call.tool_name,
                    "input": call.tool_arguments,
                }
                for call in message.tool_calls
            ],
        }
    return {"role": message.role, "content": message.content}


def _tool_to_native(tool: ToolSpec) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.parameters,
    }


class AnthropicAgentLLM:
    """`AgentLLMPort` backed by the Anthropic Messages API."""

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
    ) -> None:
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._client = anthropic.Anthropic(
            api_key=api_key.get_secret_value(), timeout=timeout_seconds
        )

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        call_kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_output_tokens,
            "messages": [_message_to_native(message) for message in messages],
        }
        if tools:
            call_kwargs["tools"] = [_tool_to_native(tool) for tool in tools]

        response = self._call_with_transport_retry(partial(self._create, call_kwargs))
        usage = TokenUsage(
            prompt_tokens=response.usage.input_tokens,
            completion_tokens=response.usage.output_tokens,
        )

        if response.stop_reason == "tool_use":
            tool_calls = [
                ToolCallRequest(
                    call_id=block.id,
                    tool_name=block.name,
                    tool_arguments=dict(block.input),
                )
                for block in response.content
                if block.type == "tool_use"
            ]
            return AgentStep(tool_calls=tool_calls, final_answer=None, usage=usage)

        text = next(
            (block.text for block in response.content if block.type == "text"), ""
        )
        return AgentStep(tool_calls=[], final_answer=text, usage=usage)

    def _create(self, kwargs: dict[str, Any]) -> anthropic.types.Message:
        return cast("anthropic.types.Message", self._client.messages.create(**kwargs))

    def _call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T:
        response: _T = call_with_transport_retry(
            make_call,
            non_retryable_exceptions=(
                anthropic.BadRequestError,
                anthropic.AuthenticationError,
                anthropic.PermissionDeniedError,
            ),
            retryable_exceptions=(
                anthropic.RateLimitError,
                anthropic.APIConnectionError,
            ),
            is_retryable_status_error=self._is_retryable_status_error,
            status_error_type=anthropic.APIStatusError,
            on_success=self._log_call,
        )
        return response

    @staticmethod
    def _is_retryable_status_error(exc: Exception) -> bool:
        return (
            isinstance(exc, anthropic.APIStatusError)
            and exc.status_code is not None
            and exc.status_code >= 500
        )

    def _log_call(self, response: Any, latency_ms: float) -> None:
        usage = response.usage
        logger.info(
            "anthropic agent-step call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.input_tokens,
            usage.output_tokens,
        )
