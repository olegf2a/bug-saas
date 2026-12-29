"""Ollama-backed implementation of `AgentLLMPort`, via the OpenAI-compatible API.

Unlike `ollama_classifier.py`'s `OllamaTriageClassifier`, this adapter has no
structured-output contract: a step either requests tool calls or answers with free text,
decided purely by `choice.finish_reason`. It reuses the same transport-retry machinery
(`app.adapters.llm.retry.call_with_transport_retry`) and logging shape as the existing
adapter, but not its validation-retry/`response_format` machinery, which is specific to
`TriageResult`'s closed schema.

Never logs message content or the (dummy, unchecked) API key.

Task 4.4 (prompt-caching prefix ordering) reviewed this adapter and found no adapter-level
change needed: `tools` is already a structurally separate `call_kwargs["tools"]` field from
`call_kwargs["messages"]`, never interleaved into one string by this adapter, and everything
inside `messages` is caller-supplied conversation history built upstream
(`services/agent_runner.py`), out of scope for an adapter-only change.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar, cast

import openai

from app.adapters.llm.retry import call_with_transport_retry
from app.models.agent import (
    AgentMessage,
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolSpec,
)
from app.ports import LLMTransportError

logger = logging.getLogger(__name__)

# Ollama's OpenAI-compatible endpoint does not check the API key; the `openai.OpenAI` client
# requires a non-empty string anyway, so a fixed placeholder stands in for a real credential.
_DUMMY_API_KEY = "ollama"  # pragma: allowlist secret

_T = TypeVar("_T")


def _message_to_native(message: AgentMessage) -> dict[str, Any]:
    if message.role == "tool":
        return {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": message.content,
        }
    if message.role == "assistant" and message.tool_calls:
        return {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {
                        "name": call.tool_name,
                        "arguments": json.dumps(call.tool_arguments),
                    },
                }
                for call in message.tool_calls
            ],
        }
    return {"role": message.role, "content": message.content}


def _tool_to_native(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


class OllamaAgentLLM:
    """`AgentLLMPort` backed by Ollama's OpenAI-compatible chat-completions API."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
    ) -> None:
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._client = openai.OpenAI(
            base_url=base_url, api_key=_DUMMY_API_KEY, timeout=timeout_seconds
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
        choice = response.choices[0]
        usage_raw = response.usage
        if usage_raw is None:
            raise LLMTransportError("Ollama response carried no usage")
        usage = TokenUsage(
            prompt_tokens=usage_raw.prompt_tokens,
            completion_tokens=usage_raw.completion_tokens,
        )

        if choice.finish_reason == "tool_calls":
            tool_calls = [
                ToolCallRequest(
                    call_id=tool_call.id,
                    tool_name=cast(Any, tool_call).function.name,
                    tool_arguments=json.loads(cast(Any, tool_call).function.arguments),
                )
                for tool_call in choice.message.tool_calls or []
            ]
            return AgentStep(tool_calls=tool_calls, final_answer=None, usage=usage)

        return AgentStep(
            tool_calls=[], final_answer=choice.message.content or "", usage=usage
        )

    def _create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion:
        return cast(
            "openai.types.chat.ChatCompletion",
            self._client.chat.completions.create(**kwargs),
        )

    def _call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T:
        response: _T = call_with_transport_retry(
            make_call,
            non_retryable_exceptions=(
                openai.BadRequestError,
                openai.AuthenticationError,
                openai.PermissionDeniedError,
            ),
            retryable_exceptions=(openai.RateLimitError, openai.APIConnectionError),
            is_retryable_status_error=self._is_retryable_status_error,
            status_error_type=openai.APIStatusError,
            on_success=self._log_call,
        )
        return response

    @staticmethod
    def _is_retryable_status_error(exc: Exception) -> bool:
        return (
            isinstance(exc, openai.APIStatusError)
            and exc.status_code is not None
            and exc.status_code >= 500
        )

    def _log_call(self, response: Any, latency_ms: float) -> None:
        usage = response.usage
        logger.info(
            "ollama agent-step call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.prompt_tokens if usage is not None else None,
            usage.completion_tokens if usage is not None else None,
        )
