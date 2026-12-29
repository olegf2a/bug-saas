"""Tests for `app.adapters.cache.redis_cache` (task 4.3): a small, generic Redis-backed
string cache -- namespaced key prefix, TTL on write, and graceful degradation to
always-miss on any Redis error -- matching task 4.3's own listed verification
requirement ("unit tests against a fake Redis client, no live Redis").

All tests run against `_FakeRedisClient`, a small hand-written in-memory stand-in
satisfying `_RedisLikeClient`'s structural shape (`get`/`set`), never a real `redis.Redis`
instance.
"""

from __future__ import annotations

import redis

from app.adapters.cache.redis_cache import RedisExactCache

_EXPECTED_KEY_PREFIX = "llmcache:v1:"  # must match `redis_cache.py`'s `_KEY_PREFIX`


class _FakeRedisClient:
    """In-memory stand-in for `redis.Redis`: a plain dict, plus a switch to make both
    `get` and `set` raise `redis.ConnectionError` on demand, simulating an unreachable
    Redis instance.
    """

    def __init__(self, *, raise_on_call: bool = False) -> None:
        self.store: dict[str, str] = {}
        self.raise_on_call = raise_on_call

    def get(self, name: str) -> bytes | None:
        if self.raise_on_call:
            raise redis.ConnectionError("simulated connection failure")
        value = self.store.get(name)
        return value.encode("utf-8") if value is not None else None

    def set(self, name: str, value: str, *, ex: int) -> object:
        if self.raise_on_call:
            raise redis.ConnectionError("simulated connection failure")
        self.store[name] = value
        return True


def test_set_then_get_returns_the_stored_value() -> None:
    fake = _FakeRedisClient()
    cache = RedisExactCache("redis://unused", client=fake)

    cache.set("key-1", "cached value", ttl_seconds=3600)

    assert cache.get("key-1") == "cached value"


def test_get_for_a_key_never_set_returns_none() -> None:
    fake = _FakeRedisClient()
    cache = RedisExactCache("redis://unused", client=fake)

    assert cache.get("never-set") is None


def test_key_is_stored_under_the_namespaced_prefix() -> None:
    fake = _FakeRedisClient()
    cache = RedisExactCache("redis://unused", client=fake)

    cache.set("key-1", "cached value", ttl_seconds=3600)

    assert fake.store == {_EXPECTED_KEY_PREFIX + "key-1": "cached value"}


def test_get_against_an_unreachable_client_degrades_to_none() -> None:
    fake = _FakeRedisClient(raise_on_call=True)
    cache = RedisExactCache("redis://unused", client=fake)

    assert cache.get("key-1") is None


def test_set_against_an_unreachable_client_degrades_to_a_no_op() -> None:
    fake = _FakeRedisClient(raise_on_call=True)
    cache = RedisExactCache("redis://unused", client=fake)

    cache.set("key-1", "cached value", ttl_seconds=3600)  # must not raise

    assert fake.store == {}
