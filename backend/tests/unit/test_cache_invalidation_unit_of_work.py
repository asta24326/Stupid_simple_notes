import pytest

from app.repositories.cache.cache_invalidation_unit_of_work import CacheInvalidationUnitOfWork
from app.repositories.cache.invalidation_list import InvalidationList
from tests.fakes import FakeRedisCache, FakeUnitOfWork


class FailingCommitUnitOfWork(FakeUnitOfWork):
    """A unit of work whose commit fails, like a database that refuses to save."""

    def commit(self) -> None:
        """Fail instead of committing."""
        raise RuntimeError("commit failed")


def test_commit_applies_the_planned_changes():
    """After a successful commit the cache is cleaned as planned."""
    cache = FakeRedisCache()
    cache.set("note", "text", 60)
    invalidation_list = InvalidationList()
    invalidation_list.delete_key("note")
    invalidation_list.increment_counter("counter")
    inner_unit_of_work = FakeUnitOfWork()
    test_unit_of_work = CacheInvalidationUnitOfWork(inner_unit_of_work, cache, invalidation_list)

    test_unit_of_work.commit()

    assert inner_unit_of_work.commits == 1
    assert cache.get("note") is None
    assert cache.get("counter") == "1"


def test_rollback_forgets_the_planned_changes():
    """After a rollback the database is rolled back and the cache stays as it was."""
    cache = FakeRedisCache()
    cache.set("note", "text", 60)
    invalidation_list = InvalidationList()
    invalidation_list.delete_key("note")
    invalidation_list.increment_counter("counter")
    inner_unit_of_work = FakeUnitOfWork()
    test_unit_of_work = CacheInvalidationUnitOfWork(inner_unit_of_work, cache, invalidation_list)

    test_unit_of_work.rollback()

    assert inner_unit_of_work.rollbacks == 1
    assert inner_unit_of_work.commits == 0
    # the plan is gone: applying it now changes nothing
    invalidation_list.apply(cache)
    assert cache.get("note") == "text"
    assert cache.get("counter") is None


def test_failed_commit_leaves_the_cache_as_it_was():
    """The database refused to save, so the data did not change and the cache must not be cleaned."""
    cache = FakeRedisCache()
    cache.set("note", "text", 60)
    invalidation_list = InvalidationList()
    invalidation_list.delete_key("note")
    invalidation_list.increment_counter("counter")
    test_unit_of_work = CacheInvalidationUnitOfWork(FailingCommitUnitOfWork(), cache, invalidation_list)

    with pytest.raises(RuntimeError, match="commit failed"):
        test_unit_of_work.commit()

    assert cache.get("note") == "text"
    assert cache.get("counter") is None
