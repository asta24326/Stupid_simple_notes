import logging

from app.repositories.cache.invalidation_list import InvalidationList
from app.repositories.cached_notes_repository import CachedNotesRepository, _generate_note_key, _page_key
from tests.fakes import FakeMetrics, FakeNotesRepository, FakeRedisCache


def test_get_note_second_read_comes_from_the_cache():
    """The first read goes to the database, the second one is answered by the cache."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    first_read = cached_repository.get_note(stored_note.id)
    second_read = cached_repository.get_note(stored_note.id)

    assert first_read == stored_note
    assert second_read == stored_note
    assert repository.get_note_call == 1


def test_get_note_does_not_cache_a_missing_note():
    """A note that does not exist is not remembered: every read asks the database again."""
    repository = FakeNotesRepository()
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    first_read = cached_repository.get_note(99)
    second_read = cached_repository.get_note(99)

    assert first_read is None
    assert second_read is None
    assert repository.get_note_call == 2


def test_list_notes_second_read_comes_from_the_cache():
    """The first read of a page goes to the database, the second one is answered by the cache."""
    repository = FakeNotesRepository()
    repository.create_note("first")
    repository.create_note("second")
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    first_read = cached_repository.list_notes(limit=10, offset=0)
    second_read = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in first_read] == ["second", "first"]
    assert second_read == first_read
    assert repository.list_notes_call == 1


def test_list_notes_caches_an_empty_list():
    """An empty page is a normal answer, so it is remembered like any other page."""
    repository = FakeNotesRepository()
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    first_read = cached_repository.list_notes(limit=10, offset=0)
    second_read = cached_repository.list_notes(limit=10, offset=0)

    assert first_read == []
    assert second_read == []
    assert repository.list_notes_call == 1


def test_list_notes_caches_pages_with_different_limit_and_offset_separately():
    """Two different pages of the same data must not be mixed up by the cache."""
    repository = FakeNotesRepository()
    for number in range(5):
        repository.create_note(f"note {number}")
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    first_page = cached_repository.list_notes(limit=2, offset=0)
    second_page = cached_repository.list_notes(limit=2, offset=2)

    assert [note.text for note in first_page] == ["note 4", "note 3"]
    assert [note.text for note in second_page] == ["note 2", "note 1"]
    assert repository.list_notes_call == 2


def test_create_note_does_not_touch_the_cache_before_the_commit():
    """Creating only plans the invalidation: until it is applied, the old cached page is still served."""
    repository = FakeNotesRepository()
    repository.create_note("old")
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    cached_repository.create_note("new")
    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["old"]
    assert repository.list_notes_call == 1


def test_create_note_makes_the_next_list_read_see_the_new_note_after_the_commit():
    """After the planned invalidation is applied, the page is read from the database again."""
    repository = FakeNotesRepository()
    repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    cached_repository.create_note("new")
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["new", "old"]
    assert repository.list_notes_call == 2


def test_update_note_makes_the_next_get_note_return_the_new_text_after_the_commit():
    """After the planned invalidation is applied, the old entry of the note is gone and the database is asked."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.get_note(stored_note.id)

    cached_repository.update_note(stored_note.id, "new")
    invalidation_list.apply(cache)
    note = cached_repository.get_note(stored_note.id)

    assert note.text == "new"
    assert repository.get_note_call == 2


def test_update_note_makes_the_next_list_read_see_the_new_text_after_the_commit():
    """The cached page with the old text is not used any more after the commit."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    cached_repository.update_note(stored_note.id, "new")
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["new"]
    assert repository.list_notes_call == 2


def test_update_note_of_a_missing_note_plans_nothing():
    """Nothing was changed in the database, so nothing has to be cleaned in the cache."""
    repository = FakeNotesRepository()
    repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    result = cached_repository.update_note(99, "new")
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert result is None
    assert [note.text for note in page] == ["old"]
    assert repository.list_notes_call == 1


def test_delete_note_makes_the_next_get_note_go_to_the_database_after_the_commit():
    """After the planned invalidation is applied, the entry of the deleted note is gone."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.get_note(stored_note.id)

    cached_repository.delete_note(stored_note.id)
    invalidation_list.apply(cache)
    note = cached_repository.get_note(stored_note.id)

    assert note is None
    assert repository.get_note_call == 2


def test_delete_note_makes_the_next_list_read_without_the_note_after_the_commit():
    """The cached page that still contains the deleted note is not used any more after the commit."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    cached_repository.delete_note(stored_note.id)
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert page == []
    assert repository.list_notes_call == 2


def test_delete_note_of_a_missing_note_plans_nothing():
    """Nothing was deleted in the database, so nothing has to be cleaned in the cache."""
    repository = FakeNotesRepository()
    repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    was_deleted = cached_repository.delete_note(99)
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert was_deleted is False
    assert [note.text for note in page] == ["old"]
    assert repository.list_notes_call == 1


def test_delete_notes_removes_only_the_entries_of_the_really_deleted_notes_after_the_commit():
    """The entry of a deleted note is gone, the entry of a note that stays is still in the cache."""
    repository = FakeNotesRepository()
    first_note = repository.create_note("first")
    repository.create_note("second")
    third_note = repository.create_note("third")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.get_note(first_note.id)
    cached_repository.get_note(third_note.id)

    cached_repository.delete_notes([first_note.id, 99])
    invalidation_list.apply(cache)
    deleted_note = cached_repository.get_note(first_note.id)
    kept_note = cached_repository.get_note(third_note.id)

    assert deleted_note is None
    assert kept_note == third_note
    # two reads before the commit, plus one for the deleted note; the kept note came from the cache
    assert repository.get_note_call == 3


def test_delete_notes_makes_the_next_list_read_without_the_deleted_notes_after_the_commit():
    """One increment of the page counter is enough to retire every cached page."""
    repository = FakeNotesRepository()
    first_note = repository.create_note("first")
    second_note = repository.create_note("second")
    repository.create_note("third")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    cached_repository.delete_notes([first_note.id, second_note.id])
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["third"]
    assert repository.list_notes_call == 2


def test_delete_notes_of_missing_notes_plans_nothing():
    """No note was deleted, so neither the entries nor the pages are touched."""
    repository = FakeNotesRepository()
    repository.create_note("old")
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    cached_repository.list_notes(limit=10, offset=0)

    deleted_ids = cached_repository.delete_notes([98, 99])
    invalidation_list.apply(cache)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert deleted_ids == []
    assert [note.text for note in page] == ["old"]
    assert repository.list_notes_call == 1


def test_delete_notes_returns_the_ids_of_the_really_deleted_notes():
    """The caller needs the real result to find out which of the requested ids did not exist."""
    repository = FakeNotesRepository()
    first_note = repository.create_note("first")
    second_note = repository.create_note("second")
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), FakeMetrics())

    deleted_ids = cached_repository.delete_notes([first_note.id, second_note.id, 99])

    assert sorted(deleted_ids) == [first_note.id, second_note.id]


def test_get_note_reads_the_database_when_the_cached_entry_is_damaged():
    """A damaged entry is treated as a miss: the caller still gets the real note."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cache = FakeRedisCache()
    cache.set(_generate_note_key(stored_note.id), "this is not json", 60)
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), FakeMetrics())

    note = cached_repository.get_note(stored_note.id)

    assert note == stored_note
    assert repository.get_note_call == 1


def test_get_note_replaces_a_damaged_entry_with_a_good_one():
    """After the damaged entry is read once, the next read is answered by the cache."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cache = FakeRedisCache()
    cache.set(_generate_note_key(stored_note.id), "this is not json", 60)
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), FakeMetrics())

    cached_repository.get_note(stored_note.id)
    note = cached_repository.get_note(stored_note.id)

    assert note == stored_note
    assert repository.get_note_call == 1


def test_get_note_logs_a_warning_when_the_cached_entry_is_damaged(caplog):
    """The damaged entry is not silent: one WARNING tells that the cache holds garbage."""
    repository = FakeNotesRepository()
    stored_note = repository.create_note("text")
    cache = FakeRedisCache()
    cache.set(_generate_note_key(stored_note.id), "this is not json", 60)
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), FakeMetrics())

    with caplog.at_level(logging.WARNING):
        cached_repository.get_note(stored_note.id)

    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "damaged" in caplog.records[0].getMessage()


def test_list_notes_reads_the_database_when_the_cached_page_is_damaged():
    """A damaged page is treated as a miss: the caller still gets the real notes."""
    repository = FakeNotesRepository()
    repository.create_note("text")
    cache = FakeRedisCache()
    cache.set(_page_key("0", 10, 0), "this is not json", 60)
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), FakeMetrics())

    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["text"]
    assert repository.list_notes_call == 1


def test_list_notes_replaces_a_damaged_page_with_a_good_one():
    """After the damaged page is read once, the next read is answered by the cache."""
    repository = FakeNotesRepository()
    repository.create_note("text")
    cache = FakeRedisCache()
    cache.set(_page_key("0", 10, 0), "this is not json", 60)
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), FakeMetrics())

    cached_repository.list_notes(limit=10, offset=0)
    page = cached_repository.list_notes(limit=10, offset=0)

    assert [note.text for note in page] == ["text"]
    assert repository.list_notes_call == 1
