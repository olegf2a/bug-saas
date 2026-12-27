"""Transport-retry, validation-retry and tool-call helpers shared across LLM adapters.

Extracted from `anthropic_classifier.py` (see
`openspec/changes/llm-api-integration/tasks.md`, task 4.2) so the upcoming Ollama adapter
can reuse the same transport-retry, validation-retry, tool-calling and logging behavior as
the Anthropic adapter instead of copy-pasting adapter bodies. Provider-specific logic (how a
response is turned into a refusal/truncation signal before the JSON is even looked at, how a
successful call is logged) stays in each adapter module; only the generic, provider-agnostic
mechanics live here.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from enum import Enum
from typing import Any

from pydantic import ValidationError

from app.models.triage import TriageResult
from app.ports import LLMTransportError

MAX_TOOL_ROUNDS = 4
MAX_TRANSPORT_ATTEMPTS = 3  # 1 try + 2 retries
MAX_VALIDATION_ATTEMPTS = 3
TRANSPORT_BACKOFF_BASE_SECONDS = 1.0
TOOL_ROUND_LIMIT_INSTRUCTION = (
    "You have reached the maximum number of tool calls for this request. "
    "Answer now with the structured result using only the information already gathered."
)
FEEDBACK_TRUNCATED = "response was truncated, be more concise"
FEEDBACK_REFUSED = "response was declined, rephrase without the refused content"


class StopSignal(Enum):
    COMPLETE = "complete"
    TRUNCATED = "truncated"
    REFUSED = "refused"
    INVALID_JSON = "invalid_json"


def coerce_tool_args(raw_args: dict[str, Any]) -> dict[str, str | int]:
    coerced: dict[str, str | int] = {}
    for key, value in raw_args.items():
        coerced[key] = value if isinstance(value, (str, int)) else str(value)
    return coerced


def summarize(text: str, max_chars: int = 200) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "..."


def validate_triage_result(text: str) -> tuple[StopSignal, TriageResult | None, str]:
    """Parse and validate `text` as a `TriageResult`, without any provider-specific checks."""
    try:
        result = TriageResult.model_validate_json(text)
    except ValidationError as exc:
        return StopSignal.INVALID_JSON, None, str(exc)
    return StopSignal.COMPLETE, result, ""


def call_with_transport_retry[T](
    make_call: Callable[[], T],
    *,
    non_retryable_exceptions: tuple[type[Exception], ...],
    retryable_exceptions: tuple[type[Exception], ...],
    is_retryable_status_error: Callable[[Exception], bool],
    status_error_type: type[Exception],
    on_success: Callable[[T, float], None],
) -> T:
    """Run `make_call` with exponential-backoff retries, independent of any provider SDK.

    `non_retryable_exceptions` fail immediately as `LLMTransportError`. `retryable_exceptions`
    are retried unconditionally. `status_error_type` is caught separately and retried only
    when `is_retryable_status_error` says so, otherwise it also fails immediately. On a
    successful call, `on_success(response, latency_ms)` is invoked before returning.
    """
    last_exc: Exception | None = None
    for attempt in range(MAX_TRANSPORT_ATTEMPTS):
        start = time.monotonic()
        try:
            response = make_call()
        except non_retryable_exceptions as exc:
            raise LLMTransportError(
                f"non-retryable transport error: {type(exc).__name__}"
            ) from exc
        except retryable_exceptions as exc:
            last_exc = exc
        except status_error_type as exc:
            if is_retryable_status_error(exc):
                last_exc = exc
            else:
                raise LLMTransportError(
                    f"non-retryable transport error: {type(exc).__name__}"
                ) from exc
        else:
            on_success(response, (time.monotonic() - start) * 1000)
            return response

        if attempt < MAX_TRANSPORT_ATTEMPTS - 1:
            # Full jitter (AWS "Exponential Backoff And Jitter"): sample uniformly from
            # [0, base * 2**attempt] instead of sleeping the bare deterministic value. This
            # spreads retries out the most of the jitter strategies, which is the point of
            # adding jitter in the first place -- it minimizes the chance that many callers
            # retrying at once hit the provider again in lockstep (a thundering herd). This
            # sleep duration is not a security-sensitive value, so the non-cryptographic PRNG
            # flagged by S311/B311 is the correct tool here.
            delay = random.uniform(  # noqa: S311 # nosec B311 - jitter timing, not a security value
                0, TRANSPORT_BACKOFF_BASE_SECONDS * (2**attempt)
            )
            time.sleep(delay)

    raise LLMTransportError("transport retries exhausted") from last_exc
