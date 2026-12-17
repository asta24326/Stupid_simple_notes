import logging

from redis import Redis
from redis.exceptions import RedisError

from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.cache.cache_interface import CacheInterface

logger = logging.getLogger(__name__)


class RedisCache(CacheInterface):
    """Cache on top of Redis. Never raises: a Redis failure is logged and looks like a miss."""

    def __init__(self, client: Redis, metrics: MetricsInterface) -> None:
        """Take a ready Redis client from outside (dependency injection)."""
        self._client = client
        self._metrics = metrics

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store the value under the key and let Redis delete it after ttl_seconds."""
        try:
            self._client.set(key, value, ex=ttl_seconds)
        except RedisError as error:
            logger.warning("Cache set failed for key %s: %s", key, error)
            self._metrics.increment("cache.fallback")

    def get(self, key: str) -> str | None:
        """Return stored string from cache, or None if the key is missing or Redis failed."""
        try:
            return self._client.get(key)
        except RedisError as error:
            logger.warning("Cache get failed for key %s: %s", key, error)
            self._metrics.increment("cache.fallback")
            return None

    def delete(self, *keys: str) -> None:
        """Remove the keys; keys that do not exist are ignored."""
        if not keys:
            return
        try:
            self._client.delete(*keys)
        except RedisError as error:
            logger.warning("Cache delete failed for keys %s: %s", keys, error)
            self._metrics.increment("cache.fallback")

    def increment(self, key: str) -> int | None:
        """Add 1 to the number under the key and return it; None if Redis failed."""
        try:
            return self._client.incr(key)
        except RedisError as error:
            logger.warning("Cache increment failed for keys %s: %s", key, error)
            self._metrics.increment("cache.fallback")
            return None
