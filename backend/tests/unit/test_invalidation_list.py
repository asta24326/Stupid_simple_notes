from app.repositories.cache.invalidation_list import InvalidationList
from tests.fakes import FakeRedisCache


def test_nothing_changes_in_the_cache_before_apply():
    """Planning only writes down what to do: the cache stays untouched until apply."""
    cache = FakeRedisCache()
    cache.set("note", "text", 60)
    invalidation_list = InvalidationList()

    invalidation_list.delete_key("note")
    invalidation_list.increment_counter("counter")

    assert cache.get("note") == "text"
    assert cache.get("counter") is None


def test_apply_deletes_the_planned_keys_and_keeps_the_others():
    """Only the planned keys disappear from the cache."""
    cache = FakeRedisCache()
    for key in ("first", "second", "third"):
        cache.set(key, "text", 60)
    invalidation_list = InvalidationList()
    invalidation_list.delete_key("first")
    invalidation_list.delete_key("second")

    invalidation_list.apply(cache)

    assert cache.get("first") is None
    assert cache.get("second") is None
    assert cache.get("third") == "text"


def test_apply_increments_the_planned_counter():
    """An existing counter grows by one."""
    cache = FakeRedisCache()
    cache.set("counter", "3", 60)
    invalidation_list = InvalidationList()
    invalidation_list.increment_counter("counter")

    invalidation_list.apply(cache)

    assert cache.get("counter") == "4"


def test_a_counter_planned_twice_is_incremented_once():
    """One business operation moves the counter by one, however many times it was planned."""
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    invalidation_list.increment_counter("counter")
    invalidation_list.increment_counter("counter")

    invalidation_list.apply(cache)

    assert cache.get("counter") == "1"


def test_apply_forgets_the_plan():
    """A second apply does nothing: the plan was used up by the first one."""
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    invalidation_list.increment_counter("counter")
    invalidation_list.apply(cache)

    invalidation_list.apply(cache)

    assert cache.get("counter") == "1"


def test_clear_forgets_the_plan():
    """After clear (rollback) apply has nothing to do and the cache stays as it was."""
    cache = FakeRedisCache()
    cache.set("note", "text", 60)
    invalidation_list = InvalidationList()
    invalidation_list.delete_key("note")
    invalidation_list.increment_counter("counter")

    invalidation_list.clear()
    invalidation_list.apply(cache)

    assert cache.get("note") == "text"
    assert cache.get("counter") is None
