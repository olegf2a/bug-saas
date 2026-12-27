"""Unit tests for `CircuitBreaker` (task 3.2).

Exercises the breaker directly, with a small controllable fake clock, against exactly the four
scenarios named by both `tasks.md`'s task 3.2 and `llm-resilience/spec.md`'s "A circuit breaker
protects a failing provider from further load" requirement: N consecutive failures open it; a
call while OPEN is denied with no attempt against the primary; a successful probe after cooldown
closes it; a failed probe after cooldown reopens it. No `ResilientLLMAdapter` composition here --
that is task 3.3's responsibility; this only proves the breaker itself.
"""

from __future__ import annotations

from app.adapters.llm.circuit_breaker import CircuitBreaker, CircuitState

FAILURE_THRESHOLD = 3
COOLDOWN_SECONDS = 30.0


class _FakeClock:
    """A controllable monotonic clock: advances only when the test tells it to."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _make_breaker(clock: _FakeClock) -> CircuitBreaker:
    return CircuitBreaker(
        failure_threshold=FAILURE_THRESHOLD,
        cooldown_seconds=COOLDOWN_SECONDS,
        clock=clock,
    )


def test_n_consecutive_failures_open_the_breaker() -> None:
    """After exactly `failure_threshold` consecutive `record_failure()` calls, the breaker is
    OPEN and immediately denies the next request -- no cooldown has elapsed.
    """
    clock = _FakeClock()
    breaker = _make_breaker(clock)

    for _ in range(FAILURE_THRESHOLD):
        assert breaker.state == CircuitState.CLOSED
        breaker.record_failure()

    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False


def test_allow_request_denies_while_open_before_cooldown_elapses() -> None:
    """While OPEN and before the cooldown has elapsed, `allow_request()` directly returns
    False -- proving the breaker itself denies the call (routing to a fallback is task 3.3's
    concern, not this one's).
    """
    clock = _FakeClock()
    breaker = _make_breaker(clock)
    for _ in range(FAILURE_THRESHOLD):
        breaker.record_failure()

    clock.advance(COOLDOWN_SECONDS - 1)

    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False


def test_successful_probe_after_cooldown_closes_the_breaker() -> None:
    """Once the cooldown has fully elapsed, exactly one `allow_request()` call transitions the
    breaker to HALF_OPEN and returns True (the probe); a `record_success()` for that probe
    closes the breaker, and the next `allow_request()` succeeds again with no further wait.
    """
    clock = _FakeClock()
    breaker = _make_breaker(clock)
    for _ in range(FAILURE_THRESHOLD):
        breaker.record_failure()

    clock.advance(COOLDOWN_SECONDS)

    assert breaker.allow_request() is True
    state_after_probe_allowed = breaker.state
    assert state_after_probe_allowed == CircuitState.HALF_OPEN
    # A second caller arriving while the probe is in flight must not get a concurrent probe.
    assert breaker.allow_request() is False

    breaker.record_success()

    # A freshly read local (rather than re-querying `breaker.state` against the same literal
    # asserted above) keeps mypy's narrowing from treating this as comparing against the same
    # already-narrowed value after `record_success()` mutated it.
    state_after_success = breaker.state
    assert state_after_success == CircuitState.CLOSED
    assert breaker.allow_request() is True


def test_failed_probe_after_cooldown_reopens_the_breaker() -> None:
    """Same setup as the successful-probe case, but the probe itself fails: the breaker goes
    back to OPEN and denies requests until another full cooldown elapses.
    """
    clock = _FakeClock()
    breaker = _make_breaker(clock)
    for _ in range(FAILURE_THRESHOLD):
        breaker.record_failure()
    clock.advance(COOLDOWN_SECONDS)
    assert breaker.allow_request() is True
    state_after_probe_allowed = breaker.state
    assert state_after_probe_allowed == CircuitState.HALF_OPEN

    breaker.record_failure()

    # A freshly read local keeps mypy's narrowing from treating this as comparing against the
    # same already-narrowed value asserted above, before `record_failure()` mutated it.
    state_after_failed_probe = breaker.state
    assert state_after_failed_probe == CircuitState.OPEN
    assert breaker.allow_request() is False

    # Denied again just before the restarted cooldown elapses...
    clock.advance(COOLDOWN_SECONDS - 1)
    assert breaker.allow_request() is False

    # ...and allowed again as a fresh probe once the restarted cooldown fully elapses.
    clock.advance(1)
    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.HALF_OPEN
