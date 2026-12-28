"""A small, generic, low-level Redis-backed string cache -- `openspec/changes/
production-guardrails/tasks.md` task 4.3, consumed by `adapters/llm/budgeted_cached.py`
to implement the `llm-cost-control` spec's "An identical deterministic call is served
from cache" requirement.

This module deliberately knows nothing about LLM ports, "deterministic" calls, or how a
cache key is built from a Port method's arguments -- that policy (which calls are
cacheable, what goes into the key, when to look up vs. when to skip the cache entirely)
lives one layer up, in `budgeted_cached.py` (`design.md` Decision 2's "one thin class/
module per concern, sharing logic via a small private helper" pattern applied here too:
this module is the primitive, `budgeted_cached.py` is the policy that consumes it). All
this module does is: get a string value by an opaque string key, set a string value with
a TTL, and degrade to always-miss -- never raise -- on any Redis error.

Design (`design.md` Decisions 7 and 9):

- Namespacing (Decision 7): every key this cache touches is prefixed with
  `llmcache:v1:`, so it can never collide with Dramatiq's own queue keys in the same
  Redis instance (`REDIS_URL`/`redis_url` is shared, one instance, two namespaced uses --
  the user's explicit decision in the task brief, documented in `design.md` rather than
  spinning up a second Redis service). A cache flush scoped to this prefix can never touch
  an in-flight queue message, and vice versa.
- Fail-safe degradation (Decision 9's "accepted limitation" philosophy, the same one
  `llm-observability`'s "Telemetry export never fails or delays the response" requirement
  already established for tracing): a broken or unreachable Redis must never break or
  slow down a request beyond the connection attempt itself. `get`/`set` both catch
  `redis.RedisError` (the base class every `redis-py` exception -- connection refused,
  timeout, auth failure, ... -- inherits from) and degrade to "no cached value"/"storing
  did nothing" rather than propagating. The caller (`budgeted_cached.py`) never needs its
  own try/except around a cache call; an unreachable cache is indistinguishable from an
  always-empty one, which is exactly the safe behavior described in task 4.3's own listed
  verification requirement ("a cache-unreachable condition degrades to always-miss rather
  than raising").
- `client: _RedisLikeClient | None = None` lets a test construct a `RedisExactCache`
  against a small hand-written in-memory fake instead of a real `redis.Redis` instance --
  task 4.3's own listed verification requirement ("unit tests against a fake Redis
  client, no live Redis"). `redis.Redis.from_url(...)` itself is lazy: it does not open a
  connection at construction time either way, so there is no behavioral difference between
  "a real client that happens to be unreachable" and "a real client nobody has talked to
  yet" until the first `get`/`set` call -- which is exactly where the try/except below
  actually matters.
"""

from __future__ import annotations

from typing import Protocol

import redis

_KEY_PREFIX = "llmcache:v1:"


class _RedisLikeClient(Protocol):
    """Structural type for the only two operations this cache needs from a Redis
    client. `redis.Redis` already satisfies this shape; so does a small hand-written
    in-memory fake in tests -- nothing here depends on any other `redis.Redis` method.
    """

    def get(self, name: str) -> bytes | str | None: ...

    def set(self, name: str, value: str, *, ex: int) -> object: ...


class RedisExactCache:
    """Get/set a string value by an opaque string key, namespaced under `_KEY_PREFIX`
    and TTL-bounded on write, degrading to always-miss on any Redis error. See the
    module docstring for the namespacing and fail-safe design decisions behind this
    shape.
    """

    def __init__(
        self, redis_url: str, *, client: _RedisLikeClient | None = None
    ) -> None:
        if client is not None:
            self._client: _RedisLikeClient = client
        else:
            self._client = redis.Redis.from_url(redis_url)

    def get(self, key: str) -> str | None:
        """Return the cached value for `key`, or `None` on a miss or any Redis error."""
        try:
            value = self._client.get(_KEY_PREFIX + key)
        except redis.RedisError:
            return None
        if value is None:
            return None
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store `value` under `key` with a `ttl_seconds` expiry. Any Redis error is
        swallowed: a failed write just means the next `get` for this key will miss, which
        is the same safe outcome as Redis never having been reachable at all.
        """
        try:
            self._client.set(_KEY_PREFIX + key, value, ex=ttl_seconds)
        except redis.RedisError:
            pass
