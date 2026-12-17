from app.repositories.cache.invalidation_list import InvalidationList
from app.repositories.cached_notes_repository import CachedNotesRepository
from tests.fakes import FakeMetrics, FakeNotesRepository, FakeRedisCache


def test_list_notes_counts_a_miss_then_a_hit():
    metrics = FakeMetrics()
    cached_repository = CachedNotesRepository(FakeNotesRepository(), FakeRedisCache(), 60, InvalidationList(), metrics)

    cached_repository.list_notes(10, 0)
    cached_repository.list_notes(10, 0)

    assert metrics.increments == ["cache.miss", "cache.hit"]


def test_list_notes_counts_a_damaged_entry_as_a_miss():
    cache = FakeRedisCache()
    cache.set("notes:v1:page:gen=0:10:0", "not json", 60)
    metrics = FakeMetrics()
    cached_repository = CachedNotesRepository(FakeNotesRepository(), cache, 60, InvalidationList(), metrics)

    cached_repository.list_notes(10, 0)

    assert metrics.increments == ["cache.miss"]


def test_get_note_counts_a_miss_then_a_hit():
    repository = FakeNotesRepository()
    note = repository.create_note("cached")
    metrics = FakeMetrics()
    cached_repository = CachedNotesRepository(repository, FakeRedisCache(), 60, InvalidationList(), metrics)

    cached_repository.get_note(note.id)
    cached_repository.get_note(note.id)

    assert metrics.increments == ["cache.miss", "cache.hit"]


def test_get_note_counts_a_damaged_entry_as_a_miss():
    repository = FakeNotesRepository()
    note = repository.create_note("cached")
    cache = FakeRedisCache()
    cache.set(f"notes:v1:note:{note.id}", "not json", 60)
    metrics = FakeMetrics()
    cached_repository = CachedNotesRepository(repository, cache, 60, InvalidationList(), metrics)

    cached_repository.get_note(note.id)

    assert metrics.increments == ["cache.miss"]
