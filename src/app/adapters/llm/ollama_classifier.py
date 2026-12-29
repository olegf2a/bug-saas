"""Ollama-backed implementation of `TriageClassifierPort`, via the OpenAI-compatible API.

Implements `openspec/changes/llm-api-integration/tasks.md` task group 4 (Ollama adapter,
local half) and `design.md` Decisions 1, 3, 4, 5, 6, 7, 8 — the same mechanism as
`anthropic_classifier.py`, just against the `openai` SDK's chat-completions shape:

- Decision 1: native structured outputs via `response_format={"type": "json_schema",
  "json_schema": {"name": "triage_result", "schema": ..., "strict": True}}` on
  `chat.completions.create`. Every call (tool-use rounds included) carries both `tools` and
  `response_format` together — the model either calls a tool
  (`finish_reason == "tool_calls"`) or answers the schema directly, so a ticket needing no
  tools resolves in one call.
- Decision 3: a validation-retry loop (up to 3 attempts total, `MAX_VALIDATION_ATTEMPTS` from
  `app.adapters.llm.retry`) normalizing refusal (`finish_reason == "content_filter"`),
  truncation (`finish_reason == "length"`), and invalid/invariant-violating JSON into one
  `StopSignal`.
- Decision 4: a transport-retry loop (up to 2 retries, exponential backoff) around each
  individual API call, independent of the validation-retry loop — the shared
  `call_with_transport_retry` from `app.adapters.llm.retry`.
- Decisions 6/7: tool calls are dispatched through the shared `ToolDispatcher`; at most
  `MAX_TOOL_ROUNDS` rounds of tool use before the model must answer with what it has.
- Decision 8: `classify_stream` is the one real implementation; `classify` is a thin wrapper.

All generic retry/signal mechanics (the `StopSignal` enum, the bound constants, tool-arg
coercion, result summarizing, JSON/invariant validation, and the transport-retry loop itself)
are reused unchanged from `app.adapters.llm.retry` — nothing here redefines them.

Never logs `ticket_text` or anything derived from the (dummy, unchecked) API key.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any, TypeVar, cast

import openai

from app.adapters.llm.retry import (
    FEEDBACK_REFUSED,
    FEEDBACK_TRUNCATED,
    MAX_TOOL_ROUNDS,
    MAX_VALIDATION_ATTEMPTS,
    TOOL_ROUND_LIMIT_INSTRUCTION,
    StopSignal,
    call_with_transport_retry,
    coerce_tool_args,
    summarize,
    validate_triage_result,
)
from app.adapters.llm.tools import (
    GetSourceOwnerArgs,
    LookupRecentReportsArgs,
    ToolDispatcher,
)
from app.models.bug_report import Source
from app.models.triage import TicketMetadata, TriageEvent, TriageEventKind, TriageResult
from app.ports import LLMContractError, RecentReportsPort

logger = logging.getLogger(__name__)

# Ollama's OpenAI-compatible endpoint does not check the API key; the `openai.OpenAI` client
# requires a non-empty string anyway, so a fixed placeholder stands in for a real credential.
_DUMMY_API_KEY = "ollama"  # pragma: allowlist secret

_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_recent_reports",
            "description": "Look up the most recent bug reports for a given source, newest first.",
            "parameters": LookupRecentReportsArgs.model_json_schema(),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_source_owner",
            "description": "Look up the owning team/contact for a given report source.",
            "parameters": GetSourceOwnerArgs.model_json_schema(),
        },
    },
]

_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "triage_result",
        "schema": TriageResult.model_json_schema(),
        "strict": True,
    },
}

_T = TypeVar("_T")

# Static instruction only -- no per-request dynamic value (metadata, ticket text) may be
# interpolated into this constant. Keeping it fixed lets two different tickets' initial
# messages share a byte-identical prefix, which is what makes this text eligible for
# provider-side prompt caching (the dynamic metadata/ticket text is appended after it in
# `_build_initial_messages` below).
STATIC_INSTRUCTION = (
    "Classify this support ticket. You may call the lookup_recent_reports or "
    "get_source_owner tools if they would help you classify this ticket. When you are "
    "done, answer with the structured triage result."
)


def _build_initial_messages(
    ticket_text: str, metadata: TicketMetadata
) -> list[dict[str, Any]]:
    dynamic_content = (
        "\n\nKnown metadata: "
        f"source={metadata.source.value}, kind={metadata.kind.value}, "
        f"occurred_at={metadata.occurred_at.isoformat()}."
        f"\n\nTicket text:\n{ticket_text}"
    )
    return [
        {
            "role": "user",
            "content": STATIC_INSTRUCTION + dynamic_content,
        }
    ]


class OllamaTriageClassifier:
    """`TriageClassifierPort` backed by Ollama's OpenAI-compatible chat-completions API."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
        recent_reports: RecentReportsPort,
        owners: dict[Source, str],
    ) -> None:
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._dispatcher = ToolDispatcher(recent_reports, owners)
        self._client = openai.OpenAI(
            base_url=base_url, api_key=_DUMMY_API_KEY, timeout=timeout_seconds
        )

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        for event in self.classify_stream(ticket_text, metadata):
            if event.kind is TriageEventKind.DONE:
                if (
                    event.result is None
                ):  # pragma: no cover - defensive, DONE always sets it
                    raise LLMContractError("DONE event carried no result")
                return event.result
        raise LLMContractError(
            "classification stream ended without a terminal DONE event"
        )

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        messages = _build_initial_messages(ticket_text, metadata)

        tool_round = 0
        validation_attempt = 0
        instruction_added = False
        while True:
            allow_tools = tool_round < MAX_TOOL_ROUNDS
            if not allow_tools and not instruction_added:
                messages.append(
                    {"role": "user", "content": TOOL_ROUND_LIMIT_INSTRUCTION}
                )
                instruction_added = True

            call_kwargs: dict[str, Any] = {
                "model": self._model,
                "max_tokens": self._max_output_tokens,
                "messages": messages,
                "response_format": _RESPONSE_FORMAT,
            }
            if allow_tools:
                call_kwargs["tools"] = _TOOLS

            response = self._call_with_transport_retry(
                partial(self._create, call_kwargs)
            )
            choice = response.choices[0]

            if allow_tools and choice.finish_reason == "tool_calls":
                tool_round += 1
                yield from self._dispatch_tool_round(messages, choice.message)
                continue

            validation_attempt += 1
            signal, result, feedback = self._normalize_response(choice)
            if signal is StopSignal.COMPLETE:
                if result is None:  # pragma: no cover - defensive
                    raise LLMContractError("COMPLETE signal carried no result")
                yield TriageEvent(kind=TriageEventKind.DONE, result=result)
                return
            if validation_attempt == MAX_VALIDATION_ATTEMPTS:
                raise LLMContractError(
                    f"LLM response failed validation after {MAX_VALIDATION_ATTEMPTS} attempts "
                    f"(last signal: {signal.value})"
                )
            messages.append({"role": "user", "content": feedback})

    def _create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion:
        return cast(
            "openai.types.chat.ChatCompletion",
            self._client.chat.completions.create(**kwargs),
        )

    def _dispatch_tool_round(
        self, messages: list[dict[str, Any]], message: Any
    ) -> Iterator[TriageEvent]:
        tool_calls = message.tool_calls or []
        messages.append(
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": tool_call.id,
                        "type": "function",
                        "function": {
                            "name": tool_call.function.name,
                            "arguments": tool_call.function.arguments,
                        },
                    }
                    for tool_call in tool_calls
                ],
            }
        )
        for tool_call in tool_calls:
            raw_args: dict[str, object] = json.loads(tool_call.function.arguments)
            yield TriageEvent(
                kind=TriageEventKind.TOOL_START,
                tool_name=tool_call.function.name,
                tool_args=coerce_tool_args(raw_args),
            )
            result = self._dispatcher.invoke(tool_call.function.name, raw_args)
            yield TriageEvent(
                kind=TriageEventKind.TOOL_RESULT,
                tool_name=tool_call.function.name,
                tool_result_summary=summarize(result),
            )
            messages.append(
                {"role": "tool", "tool_call_id": tool_call.id, "content": result}
            )

    def _normalize_response(
        self, choice: Any
    ) -> tuple[StopSignal, TriageResult | None, str]:
        if choice.finish_reason == "content_filter":
            return StopSignal.REFUSED, None, FEEDBACK_REFUSED
        if choice.finish_reason == "length":
            return StopSignal.TRUNCATED, None, FEEDBACK_TRUNCATED

        text = choice.message.content or ""
        return validate_triage_result(text)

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
            "ollama call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.prompt_tokens,
            usage.completion_tokens,
        )
