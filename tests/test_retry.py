"""Unit tests for `call_with_transport_retry`'s jittered backoff (task 3.1).

These tests exercise the shared retry helper directly, with the smallest fake retryable
exception needed, rather than going through a provider adapter -- the retryable/non-retryable
exception split itself is already covered by `tests/test_anthropic_classifier.py` and friends,
and task 3.1 must not change that split.
"""

from __future__ import annotations

import pytest

from app.adapters.llm.retry import (
    MAX_TRANSPORT_ATTEMPTS,
    TRANSPORT_BACKOFF_BASE_SECONDS,
    call_with_transport_retry,
)
from app.ports import LLMTransportError


class _RetryableError(Exception):
    """Smallest fake retryable exception, standing in for a real transient failure."""


class _NeverRaisedStatusError(Exception):
    """Placeholder `status_error_type`; this scenario never raises it."""


def _always_fails() -> None:
    raise _RetryableError("transient failure")


def _run_until_exhausted(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Drive `call_with_transport_retry` through every retryable failure and return the
    delays `time.sleep` was called with, in attempt order.
    """
    delays: list[float] = []
    monkeypatch.setattr(
        "app.adapters.llm.retry.time.sleep", lambda seconds: delays.append(seconds)
    )

    with pytest.raises(LLMTransportError):
        call_with_transport_retry(
            _always_fails,
            non_retryable_exceptions=(),
            retryable_exceptions=(_RetryableError,),
            is_retryable_status_error=lambda _exc: False,
            status_error_type=_NeverRaisedStatusError,
            on_success=lambda _response, _latency_ms: None,
        )
    return delays


def test_backoff_delays_fall_within_full_jitter_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full jitter samples uniformly from [0, base * 2**attempt]; every recorded delay must
    land inside that range for its attempt index, and there must be one delay per retry.
    """
    delays = _run_until_exhausted(monkeypatch)

    assert len(delays) == MAX_TRANSPORT_ATTEMPTS - 1
    for attempt, delay in enumerate(delays):
        upper_bound = TRANSPORT_BACKOFF_BASE_SECONDS * (2**attempt)
        assert 0.0 <= delay <= upper_bound


def test_backoff_delay_varies_across_runs_for_the_same_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Jitter is random, so repeating the same failing scenario many times must not always
    produce the same delay for a given attempt index -- a constant value would mean the
    bare deterministic backoff is still in effect and jitter was not actually applied.

    The first attempt's window is [0, base * 2**0] = [0, 1.0) seconds of continuous
    `random.uniform` output, so 20 independent runs landing on the exact same float value
    is not a realistic flake -- this is a genuine jitter check, not a coincidence check.
    """
    first_attempt_delays = {_run_until_exhausted(monkeypatch)[0] for _ in range(20)}

    assert len(first_attempt_delays) > 1
