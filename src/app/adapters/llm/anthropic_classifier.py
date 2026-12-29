"""Anthropic-backed implementation of `TriageClassifierPort`.

Implements `openspec/changes/llm-api-integration/design.md`:

- Decision 1: native structured outputs (`output_config.format`, a JSON Schema built from
  `TriageResult`), not a forced tool call. Every call (tool-use rounds included) carries
  both `tools` and `output_config.format` together — the model either calls a tool
  (`stop_reason == "tool_use"`) or answers the schema directly, so a ticket needing no
  tools resolves in one call. The call uses `client.messages.create` (not the
  `client.messages.parse` sugar) so `response.stop_reason` can be inspected *before* any
  JSON parsing is attempted — `messages.parse()`'s automatic schema validation raises
  synchronously while building its return value, which would hide `stop_reason` exactly in
  the refusal/truncation cases Decision 3 needs to distinguish from a genuinely invalid JSON
  body. See the end-of-task report for the full rationale.
- Decision 3: a validation-retry loop (up to 3 attempts total) normalizing refusal,
  truncation, and invalid/invariant-violating JSON into one `StopSignal`
  (`app.adapters.llm.retry`).
- Decision 4: a transport-retry loop (up to 2 retries, exponential backoff) around each
  individual API call, independent of the validation-retry loop.
- Decisions 6/7: tool calls are dispatched through the shared `ToolDispatcher`; at most
  `MAX_TOOL_ROUNDS` rounds of tool use before the model must answer with what it has.
- Decision 8: `classify_stream` is the one real implementation; `classify` is a thin wrapper.

Never logs `ticket_text` or anything derived from the API key.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any, TypeVar, cast

import anthropic

# `transform_schema` is a private, underscore-prefixed module of the `anthropic` SDK
# (not part of its public API) that is also what `client.messages.parse()` calls
# internally to sanitize a Pydantic model's raw `model_json_schema()` before sending it
# as `output_config.format.schema`. We deliberately don't use `.messages.parse()` itself
# (see Decision 1 above: it would hide `response.stop_reason` behind its own JSON
# parsing, before refusal/truncation can be distinguished from invalid JSON). But passing
# the raw schema straight through — as this adapter used to — breaks real calls: Anthropic's
# structured-output feature rejects JSON-Schema keywords like `maxItems` outright (see the
# live-API failure this fixed: "For 'array' type, property 'maxItems' is not supported").
# Reusing the SDK's own transform is the only way to know exactly which keywords Anthropic's
# structured outputs actually accept; hand-rolling an equivalent filter would silently drift
# from reality the next time Anthropic's accepted keyword set changes, which is exactly how
# this bug was introduced. Tradeoff: this is private SDK internals, so an `anthropic` upgrade
# could move, rename, or remove it without a deprecation notice — `requirements.txt` pins no
# exact version for `anthropic` today (a separate, pre-existing fact, not changed here), so a
# routine `pip install -U anthropic` could break this import; if so, re-locate the equivalent
# helper in the new version (or vendor the transform logic) rather than reverting to raw
# `model_json_schema()`.
from anthropic.lib._parse._transform import transform_schema
from pydantic import SecretStr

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

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "lookup_recent_reports",
        "description": "Look up the most recent bug reports for a given source, newest first.",
        "input_schema": LookupRecentReportsArgs.model_json_schema(),
    },
    {
        "name": "get_source_owner",
        "description": "Look up the owning team/contact for a given report source.",
        "input_schema": GetSourceOwnerArgs.model_json_schema(),
    },
]

# Note: `transform_schema` only loosens the *wire* schema the model sees (e.g. it demotes
# `maxItems: 5` into a description hint instead of a hard constraint) -- it does not weaken
# this app's actual validation. `validate_triage_result` (called on every response, below)
# still runs the response through `TriageResult.model_validate_json`, whose own Pydantic
# constraints (e.g. `suggested_actions`' real `max_length=5`) are enforced in full regardless
# of what the model saw as a hint. Do not "fix" this by loosening TriageResult to match.
_OUTPUT_CONFIG: dict[str, Any] = {
    "format": {
        "type": "json_schema",
        "schema": transform_schema(TriageResult.model_json_schema()),
    }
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


class AnthropicTriageClassifier:
    """`TriageClassifierPort` backed by the Anthropic Messages API."""

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int,
        recent_reports: RecentReportsPort,
        owners: dict[Source, str],
    ) -> None:
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._dispatcher = ToolDispatcher(recent_reports, owners)
        self._client = anthropic.Anthropic(
            api_key=api_key.get_secret_value(), timeout=timeout_seconds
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
                "output_config": _OUTPUT_CONFIG,
            }
            if allow_tools:
                call_kwargs["tools"] = _TOOLS

            response = self._call_with_transport_retry(
                partial(self._create, call_kwargs)
            )

            if allow_tools and response.stop_reason == "tool_use":
                tool_round += 1
                yield from self._dispatch_tool_round(messages, response)
                continue

            validation_attempt += 1
            signal, result, feedback = self._normalize_response(response)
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

    def _create(self, kwargs: dict[str, Any]) -> anthropic.types.Message:
        return cast("anthropic.types.Message", self._client.messages.create(**kwargs))

    def _dispatch_tool_round(
        self, messages: list[dict[str, Any]], response: Any
    ) -> Iterator[TriageEvent]:
        messages.append({"role": "assistant", "content": response.content})
        tool_results: list[dict[str, Any]] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            raw_args = dict(block.input)
            yield TriageEvent(
                kind=TriageEventKind.TOOL_START,
                tool_name=block.name,
                tool_args=coerce_tool_args(raw_args),
            )
            result = self._dispatcher.invoke(block.name, raw_args)
            yield TriageEvent(
                kind=TriageEventKind.TOOL_RESULT,
                tool_name=block.name,
                tool_result_summary=summarize(result),
            )
            tool_results.append(
                {"type": "tool_result", "tool_use_id": block.id, "content": result}
            )
        messages.append({"role": "user", "content": tool_results})

    def _normalize_response(
        self, response: Any
    ) -> tuple[StopSignal, TriageResult | None, str]:
        if response.stop_reason == "refusal":
            return StopSignal.REFUSED, None, FEEDBACK_REFUSED
        if response.stop_reason == "max_tokens":
            return StopSignal.TRUNCATED, None, FEEDBACK_TRUNCATED

        text = next(
            (block.text for block in response.content if block.type == "text"), ""
        )
        return validate_triage_result(text)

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
            "anthropic call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.input_tokens,
            usage.output_tokens,
        )
