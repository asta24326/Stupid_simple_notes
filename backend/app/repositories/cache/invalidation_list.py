from app.repositories.cache.cache_interface import CacheInterface


class InvalidationList:
    """Cache changes planned during one business operation, to run only after a successful commit/transaction."""

    def __init__(self) -> None:
        self._keys_to_delete: set[str] = set()
        self._counters_to_increment: set[str] = set()

    def delete_key(self, key: str) -> None:
        """Plan to remove this key from the cache."""
        self._keys_to_delete.add(key)

    def increment_counter(self, key: str) -> None:
        """Plan to add 1 to this counter (it invalidates a whole group of keys)."""
        self._counters_to_increment.add(key)

    def apply(self, cache: CacheInterface) -> None:
        """Run all planned changes on the cache, then forget them."""
        if self._keys_to_delete:
            cache.delete(*self._keys_to_delete)
        for key in self._counters_to_increment:
            cache.increment(key)
        self.clear()

    def clear(self) -> None:
        """Forget all planned changes (used after rollback)."""
        self._keys_to_delete.clear()
        self._counters_to_increment.clear()
