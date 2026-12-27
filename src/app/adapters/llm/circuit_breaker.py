"""A standalone, per-instance circuit breaker shared across LLM adapters.

Protects a failing provider from further load: CLOSED (healthy) -> OPEN (after a configurable
number of consecutive failures) -> HALF_OPEN (one probe call, allowed once a configurable
cooldown has elapsed) -> back to CLOSED on a successful probe, or back to OPEN (restarting the
cooldown) on a failed probe. See `openspec/changes/production-guardrails/specs/llm-resilience/
spec.md`'s "A circuit breaker protects a failing provider from further load" requirement.

This class is intentionally a single breaker, not a registry keyed by provider/port name --
`task 3.3`'s `ResilientLLMAdapter` is expected to construct one `CircuitBreaker` instance per
wrapped adapter (mirroring how `retry.py`'s helpers are provider-agnostic functions reused by
every adapter, rather than this module keeping per-provider state internally).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import Enum


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Tracks consecutive failures for one provider/port and gates whether a call may proceed.

    `clock` is injectable (defaulting to `time.monotonic`) so tests can advance a fake clock
    instead of sleeping, mirroring `retry.py`'s own use of `time.monotonic` for latency timing.
    """

    def __init__(
        self,
        *,
        failure_threshold: int,
        cooldown_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._failure_threshold = failure_threshold
        self._cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._state = CircuitState.CLOSED
        self._consecutive_failures = 0
        # Only ever read in the OPEN branch of allow_request(), which is only reachable once
        # record_failure() has set this to a real clock value -- 0.0 is never meaningfully read.
        self._opened_at: float = 0.0

    @property
    def state(self) -> CircuitState:
        return self._state

    def allow_request(self) -> bool:
        """Return whether the caller may attempt the call right now.

        CLOSED always allows it. OPEN denies it until `cooldown_seconds` has elapsed since the
        breaker opened, at which point exactly one call transitions to HALF_OPEN and is allowed
        through as the probe; a second caller arriving while that probe is still in flight (state
        already HALF_OPEN) is denied, so only one probe is ever outstanding at a time.
        """
        if self._state == CircuitState.CLOSED:
            return True
        if self._state == CircuitState.HALF_OPEN:
            return False
        if self._clock() - self._opened_at >= self._cooldown_seconds:
            self._state = CircuitState.HALF_OPEN
            return True
        return False

    def record_success(self) -> None:
        """Report that a call the breaker allowed succeeded.

        Resets the consecutive-failure counter; a successful probe (HALF_OPEN) closes the
        breaker.
        """
        self._consecutive_failures = 0
        if self._state == CircuitState.HALF_OPEN:
            self._state = CircuitState.CLOSED
            self._opened_at = 0.0

    def record_failure(self) -> None:
        """Report that a call the breaker allowed failed.

        While CLOSED, increments the consecutive-failure counter and opens the breaker once it
        reaches `failure_threshold`. A failed probe (HALF_OPEN) reopens the breaker immediately,
        restarting the cooldown clock, without needing further consecutive failures.
        """
        if self._state == CircuitState.HALF_OPEN:
            self._state = CircuitState.OPEN
            self._opened_at = self._clock()
            return
        self._consecutive_failures += 1
        if self._consecutive_failures >= self._failure_threshold:
            self._state = CircuitState.OPEN
            self._opened_at = self._clock()
