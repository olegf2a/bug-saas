"""Ollama-backed implementation of `GroundedAnswererPort`, via the OpenAI-compatible API.

Same relationship to `ollama_classifier.py` that `anthropic_grounded_answerer.py` has to
`anthropic_classifier.py`: the same `response_format={"type": "json_schema", ...}` structured
-output shape and the same transport-retry/validation-retry loop from
`app.adapters.llm.retry`, minus tool calling entirely (`design.md` Decision 8 -- no tools are
exposed to this port, so there is no tool round and no `ToolDispatcher`). The citation check is
`app.adapters.llm.grounded_answerer.validate_grounded_answer`, folded into the same
validation-retry loop a schema violation already uses (Decision 9).

Never logs `question` text or chunk content (the dummy Ollama API key carries no secret to
begin with, same as `ollama_classifier.py`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial
from typing import Any, TypeVar, cast

import openai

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

# Ollama's OpenAI-compatible endpoint does not check the API key; the `openai.OpenAI` client
# requires a non-empty string anyway, so a fixed placeholder stands in for a real credential.
_DUMMY_API_KEY = "ollama"  # pragma: allowlist secret

_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "grounded_answer",
        "schema": GroundedAnswer.model_json_schema(),
        "strict": True,
    },
}

_T = TypeVar("_T")


class OllamaGroundedAnswerer:
    """`GroundedAnswererPort` backed by Ollama's OpenAI-compatible chat-completions API."""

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
                "response_format": _RESPONSE_FORMAT,
            }
            response = self._call_with_transport_retry(
                partial(self._create, call_kwargs)
            )
            choice = response.choices[0]

            validation_attempt += 1
            signal, result, feedback = self._normalize_response(
                choice, allowed_chunk_ids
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

    def _create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion:
        return cast(
            "openai.types.chat.ChatCompletion",
            self._client.chat.completions.create(**kwargs),
        )

    def _normalize_response(
        self, choice: Any, allowed_chunk_ids: set[str]
    ) -> tuple[StopSignal, GroundedAnswer | None, str]:
        if choice.finish_reason == "content_filter":
            return StopSignal.REFUSED, None, FEEDBACK_REFUSED
        if choice.finish_reason == "length":
            return StopSignal.TRUNCATED, None, FEEDBACK_TRUNCATED

        text = choice.message.content or ""
        return validate_grounded_answer(text, allowed_chunk_ids)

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
            "ollama grounded-answer call completed model=%s latency_ms=%.1f "
            "input_tokens=%s output_tokens=%s",
            response.model,
            latency_ms,
            usage.prompt_tokens,
            usage.completion_tokens,
        )
