"""Anthropic-backed implementation of `GroundedAnswererPort`.

Implements `openspec/changes/hybrid-rag/design.md` Decisions 8-9: this adapter is
`AnthropicTriageClassifier`'s sibling for grounded answering, reusing the same
native-structured-output mechanism (see that module's docstring for the full rationale on
`transform_schema` and using `client.messages.create` rather than `.messages.parse()`) and
the same transport-retry/validation-retry loop shape from `app.adapters.llm.retry` -- minus
tool calling entirely. No tools are exposed to this port (Decision 8): there is no tool round,
no `ToolDispatcher`. The only domain-specific addition is `validate_grounded_answer`
(`app.adapters.llm.grounded_answerer`), which folds the citation check into the same
validation-retry loop a schema violation already uses.

Never logs `question` text, chunk content, or anything derived from the API key.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar, cast

import anthropic
from anthropic.lib._parse._transform import transform_schema
from pydantic import SecretStr

from app.adapters.llm.grounded_answerer import (
    build_messages,
    empty_evidence_answer,
    validate_grounded_answer,
)
from app.adapters.llm.retry import (
    FEEDBACK_REFUSED,
    FEEDBACK_TRUNCATED,
    MAX_VALIDATION_ATTEMPTS,
    StopSignal,
    call_with_transport_retry,
)
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.ports import LLMContractError

logger = logging.getLogger(__name__)

# See `anthropic_classifier.py`'s module docstring for why `transform_schema` (a private
# `anthropic` SDK helper) is reused rather than passing `GroundedAnswer.model_json_schema()`
# straight through: Anthropic's structured-output feature rejects raw JSON-Schema keywords
# like `maxItems` (`Citation`'s/`citations`' `max_length` constraints render as exactly that).
_OUTPUT_CONFIG: dict[str, Any] = {
    "format": {
        "type": "json_schema",
        "schema": transform_schema(GroundedAnswer.model_json_schema()),
    }
}

_T = TypeVar("_T")


class AnthropicGroundedAnswerer:
    """`GroundedAnswererPort` backed by the Anthropic Messages API."""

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

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        if not chunks:
            # No evidence survived retrieval/pre-filtering: answering would only invite the
            # model to draw on parametric memory, which grounding must not do. No API call.
            return empty_evidence_answer()

        allowed_chunk_ids = {chunk.chunk_id for chunk in chunks}
        messages = build_messages(question, chunks)

        validation_attempt = 0
        while True:
            call_kwargs: dict[str, Any] = {
                "model": self._model,
                "max_tokens": self._max_output_tokens,
                "messages": messages,
                "output_config": _OUTPUT_CONFIG,
            }
            response = self._call_with_transport_retry(
                partial(self._create, call_kwargs)
            )

            validation_attempt += 1
            signal, result, feedback = self._normalize_response(
                response, allowed_chunk_ids
            )
            if signal is StopSignal.COMPLETE:
                if result is None:  # pragma: no cover - defensive
                    raise LLMContractError("COMPLETE signal carried no result")
                return result
            if validation_attempt == MAX_VALIDATION_ATTEMPTS:
                raise LLMContractError(
                    f"LLM response failed validation after {MAX_VALIDATION_ATTEMPTS} "
                    f"attempts (last signal: {signal.value})"
                )
            messages.append({"role": "user", "content": feedback})

    def _create(self, kwargs: dict[str, Any]) -> anthropic.types.Message:
        return cast("anthropic.types.Message", self._client.messages.create(**kwargs))

    def _normalize_response(
        self, response: Any, allowed_chunk_ids: set[str]
    ) -> tuple[StopSignal, GroundedAnswer | None, str]:
        if response.stop_reason == "refusal":
            return StopSignal.REFUSED, None, FEEDBACK_REFUSED
        if response.stop_reason == "max_tokens":
            return StopSignal.TRUNCATED, None, FEEDBACK_TRUNCATED

        text = next(
            (block.text for block in response.content if block.type == "text"), ""
        )
        return validate_grounded_answer(text, allowed_chunk_ids)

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
            "anthropic grounded-answer call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.input_tokens,
            usage.output_tokens,
        )
