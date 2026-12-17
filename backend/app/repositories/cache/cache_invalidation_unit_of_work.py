from app.repositories.abstract_unit_of_work import AbstractUnitOfWork
from app.repositories.cache.cache_interface import CacheInterface
from app.repositories.cache.invalidation_list import InvalidationList


class CacheInvalidationUnitOfWork(AbstractUnitOfWork):
    """Wraps a real unit of work: after a successful commit it applies the planned cache changes."""

    def __init__(
        self, unit_of_work: AbstractUnitOfWork, cache: CacheInterface, invalidation_list: InvalidationList
    ) -> None:
        """Take the real unit of work, the cache and the shared list of planned changes from outside."""

        self._unit_of_work = unit_of_work
        self._cache = cache
        self._invalidation_list = invalidation_list

    def commit(self) -> None:
        """Commit the database first; only then clean the cache."""
        self._unit_of_work.commit()
        self._invalidation_list.apply(self._cache)

    def rollback(self) -> None:
        """Roll back the database and forget the planned cache changes."""
        self._unit_of_work.rollback()
        self._invalidation_list.clear()
