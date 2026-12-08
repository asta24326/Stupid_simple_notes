import pytest

from app.cache.cache_invalidation_unit_of_work import CacheInvalidationUnitOfWork
from app.cache.invalidation_list import InvalidationList
from app.errors import NoteNotFoundError
from app.repositories.cached_notes_repository import CachedNotesRepository
from app.services.notes_service import NotesService
from tests.fakes import FakeMetrics, FakeNotesRepository, FakeRedisCache, FakeUnitOfWork


def test_update_note_makes_the_next_get_note_return_the_new_text():
    """A user changes a note and reads it at once: the old cached text must not come back."""
    repository = FakeNotesRepository()
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    unit_of_work = CacheInvalidationUnitOfWork(FakeUnitOfWork(), cache, invalidation_list)
    service = NotesService(cached_repository, unit_of_work, FakeMetrics())
    created_note = service.create_note("old")
    service.get_note(created_note.id)

    service.update_note(created_note.id, "new")
    note = service.get_note(created_note.id)

    assert note.text == "new"
    assert repository.get_note_call == 2


def test_create_note_makes_the_next_list_notes_include_the_new_note():
    """A user creates a note and opens the list at once: the old cached page must not come back."""
    repository = FakeNotesRepository()
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    unit_of_work = CacheInvalidationUnitOfWork(FakeUnitOfWork(), cache, invalidation_list)
    service = NotesService(cached_repository, unit_of_work, FakeMetrics())
    service.create_note("old")
    service.list_notes()

    service.create_note("new")
    notes = service.list_notes()

    assert [note.text for note in notes] == ["new", "old"]
    assert repository.list_notes_call == 2


def test_delete_notes_with_a_missing_id_leaves_the_cache_as_it_was():
    """The batch is rolled back, so neither the note entry nor the cached page may be cleaned."""
    repository = FakeNotesRepository()
    cache = FakeRedisCache()
    invalidation_list = InvalidationList()
    cached_repository = CachedNotesRepository(repository, cache, 60, invalidation_list, FakeMetrics())
    unit_of_work = CacheInvalidationUnitOfWork(FakeUnitOfWork(), cache, invalidation_list)
    service = NotesService(cached_repository, unit_of_work, FakeMetrics())
    first_note = service.create_note("first")
    service.create_note("second")
    service.get_note(first_note.id)
    service.list_notes()

    with pytest.raises(NoteNotFoundError):
        service.delete_notes([first_note.id, 99])
    note = service.get_note(first_note.id)
    notes = service.list_notes()

    assert note == first_note
    assert [note.text for note in notes] == ["second", "first"]
    assert repository.get_note_call == 1
    assert repository.list_notes_call == 1
