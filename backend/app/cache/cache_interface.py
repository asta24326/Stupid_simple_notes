from abc import ABC, abstractmethod


class CacheInterface(ABC):
    """Contract of a cache.

    It never raises: if the cache is unavailable, 'get' returns None, 'set' and 'delete'
    do nothing and 'increment' returns None, so the caller continues without the cache.
    """

    @abstractmethod
    def get(self, key: str) -> str | None:
        """Returns a requested value of the passed key or None if key not found."""

    @abstractmethod
    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Adds key: value and ttl setting to cache db."""

    @abstractmethod
    def delete(self, *keys: str) -> None:
        """Removes keys and its values from cache db. Returns None, with no need to check if it was successful."""

    @abstractmethod
    def increment(self, key: str) -> int | None:
        """Add 1 to the value of the key (it starts from 0) and return the new value; None if the cache failed."""
