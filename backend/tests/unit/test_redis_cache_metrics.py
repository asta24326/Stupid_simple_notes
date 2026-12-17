from redis.exceptions import RedisError

from app.repositories.cache.redis_cache import RedisCache
from tests.fakes import FakeMetrics


class BrokenRedisClient:
    """A Redis client whose server is gone: every command fails."""

    def set(self, key: str, value: str, ex: int) -> None:
        raise RedisError("connection lost")

    def get(self, key: str) -> str | None:
        raise RedisError("connection lost")

    def delete(self, *keys: str) -> None:
        raise RedisError("connection lost")

    def incr(self, key: str) -> int:
        raise RedisError("connection lost")


class EmptyRedisClient:
    """A working Redis with no keys."""

    def get(self, key: str) -> str | None:
        return None


def test_set_counts_a_fallback_when_redis_fails():
    metrics = FakeMetrics()
    cache = RedisCache(BrokenRedisClient(), metrics)

    cache.set("key", "value", 60)

    assert metrics.increments == ["cache.fallback"]


def test_get_counts_a_fallback_when_redis_fails():
    metrics = FakeMetrics()
    cache = RedisCache(BrokenRedisClient(), metrics)

    cache.get("key")

    assert metrics.increments == ["cache.fallback"]


def test_get_counts_no_fallback_for_a_missing_key():
    """A missing key is a normal miss, not a failure of Redis."""
    metrics = FakeMetrics()
    cache = RedisCache(EmptyRedisClient(), metrics)

    cache.get("key")

    assert metrics.increments == []


def test_delete_counts_a_fallback_when_redis_fails():
    metrics = FakeMetrics()
    cache = RedisCache(BrokenRedisClient(), metrics)

    cache.delete("key")

    assert metrics.increments == ["cache.fallback"]


def test_increment_counts_a_fallback_when_redis_fails():
    metrics = FakeMetrics()
    cache = RedisCache(BrokenRedisClient(), metrics)

    cache.increment("key")

    assert metrics.increments == ["cache.fallback"]
