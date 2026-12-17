import logging

from redis.exceptions import RedisError

from app.repositories.cache.redis_cache import RedisCache
from tests.fakes import FakeMetrics


class FakeRedisClient:
    """Stands in for redis. Redis: keeps strings in a dict, or fails on evert call if it told to."""

    def __init__(self, data: dict[str, str] | None = None, error: RedisError | None = None) -> None:
        """Initializes object with manual passing of error object."""
        if data is None:
            self.data: dict[str, str] = {}
        else:
            self.data = data
        self.error = error
        # Counter of delete calls for delete method: "the client was not called" is invisible in the data
        self.delete_calls = 0

    def set(self, key: str, value: str, ex: int) -> None:
        """Store the value under the key; ttl is ignored."""
        if self.error is not None:
            raise self.error
        else:
            self.data[key] = value

    def get(self, key: str) -> str | None:
        """Return the stored string, or None if the key is missing (like Redis GET)."""
        if self.error is not None:
            raise self.error
        return self.data.get(key)

    def delete(self, *keys: str) -> None:
        """Remove the keys, ignore the missing ones (like Redis DEL); count the calls."""
        self.delete_calls += 1
        if self.error is not None:
            raise self.error
        for key in keys:
            self.data.pop(key, None)

    def incr(self, key: str) -> int:
        """Add 1 to the number under the key and return it; a missing key counts as 0 (like Redis INCR)."""
        if self.error is not None:
            raise self.error
        new_value = int(self.data.get(key, "0")) + 1
        self.data[key] = str(new_value)
        return new_value


def test_set_returns_none_after_data_set():
    data: dict[str, str] = {}
    fake_redis_client = FakeRedisClient(data)
    redis_cache = RedisCache(fake_redis_client, FakeMetrics())

    assert redis_cache.set("test_key", "test_value", 0) is None
    assert data["test_key"] == "test_value"


def test_set_logs_warning(caplog):
    data: dict[str, str] = {}
    error = RedisError("connection lost")
    fake_redis_client = FakeRedisClient(data, error)
    redis_cache = RedisCache(fake_redis_client, FakeMetrics())

    with caplog.at_level(logging.WARNING):
        redis_cache.set("test_key", "test_value", 0)

    assert len(caplog.records) == 1
    assert "connection lost" in caplog.records[0].getMessage()


def test_get_returns_the_value_stored_in_redis():
    """The value that lies in the client under the key is returned unchanged."""
    cache = RedisCache(FakeRedisClient({"test_key": "test_value"}), FakeMetrics())

    result = cache.get("test_key")

    assert result == "test_value"


def test_get_returns_none_when_the_key_is_missing():
    """A key that is not in the client is a normal miss: None, and nothing is logged."""
    cache = RedisCache(FakeRedisClient(), FakeMetrics())

    result = cache.get("test_key")

    assert result is None


def test_get_returns_none_and_warns_when_redis_fails(caplog):
    """A Redis failure does not escape: the cache answers None and logs one WARNING with the reason."""
    cache = RedisCache(FakeRedisClient(error=RedisError("connection lost")), FakeMetrics())

    with caplog.at_level(logging.WARNING):
        result = cache.get("test_key")

    assert result is None
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "connection lost" in caplog.records[0].getMessage()


def test_delete_removes_the_given_keys_and_keeps_the_others():
    """Only the named keys disappear from the client."""
    data = {"first": "1", "second": "2", "third": "3"}
    cache = RedisCache(FakeRedisClient(data), FakeMetrics())

    cache.delete("first", "second")

    assert data == {"third": "3"}


def test_delete_ignores_a_missing_key():
    """A key that does not exist is not an error: the existing ones are still removed."""
    data = {"first": "1"}
    cache = RedisCache(FakeRedisClient(data), FakeMetrics())

    cache.delete("first", "missing")

    assert data == {}


def test_delete_without_keys_does_not_call_redis():
    """Nothing to delete means no request at all (Redis itself rejects DEL without keys)."""
    client = FakeRedisClient({"first": "1"})
    cache = RedisCache(client, FakeMetrics())

    cache.delete()

    assert client.delete_calls == 0
    assert client.data == {"first": "1"}


def test_delete_does_not_raise_and_warns_when_redis_fails(caplog):
    """A Redis failure does not escape: one WARNING with the reason."""
    cache = RedisCache(FakeRedisClient(error=RedisError("connection lost")), FakeMetrics())

    with caplog.at_level(logging.WARNING):
        cache.delete("test_key")

    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "connection lost" in caplog.records[0].getMessage()


def test_increment_of_a_missing_key_starts_from_one():
    """A counter that does not exist yet is created and the first value is 1."""
    data: dict[str, str] = {}
    cache = RedisCache(FakeRedisClient(data), FakeMetrics())

    result = cache.increment("counter")

    assert result == 1
    assert data == {"counter": "1"}


def test_increment_returns_the_next_number():
    """An existing counter grows by one and the new value is returned."""
    data = {"counter": "5"}
    cache = RedisCache(FakeRedisClient(data), FakeMetrics())

    result = cache.increment("counter")

    assert result == 6
    assert data == {"counter": "6"}


def test_increment_returns_none_and_warns_when_redis_fails(caplog):
    """A Redis failure does not escape: the cache answers None and logs one WARNING with the reason."""
    cache = RedisCache(FakeRedisClient(error=RedisError("connection lost")), FakeMetrics())

    with caplog.at_level(logging.WARNING):
        result = cache.increment("counter")

    assert result is None
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "connection lost" in caplog.records[0].getMessage()
