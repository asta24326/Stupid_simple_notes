import pytest

from app.errors import EmptyTextError, NoteNotFoundError
from app.services.notes_service import NotesService
from tests.fakes import FakeMetrics, FakeNotesRepository, FakeUnitOfWork


def test_create_note_counts_a_created_note():
    metrics = FakeMetrics()
    service = NotesService(FakeNotesRepository(), FakeUnitOfWork(), metrics)

    service.create_note("new")

    assert metrics.increments == ["notes.created"]


def test_create_note_counts_nothing_for_invalid_text():
    metrics = FakeMetrics()
    service = NotesService(FakeNotesRepository(), FakeUnitOfWork(), metrics)

    with pytest.raises(EmptyTextError):
        service.create_note("")

    assert metrics.increments == []


def test_create_note_counts_nothing_when_the_commit_fails():
    """The counter comes after the commit: a note that was not saved must not be counted."""
    metrics = FakeMetrics()
    unit_of_work = FakeUnitOfWork(commit_error=RuntimeError("commit failed"))
    service = NotesService(FakeNotesRepository(), unit_of_work, metrics)

    with pytest.raises(RuntimeError):
        service.create_note("lost")

    assert metrics.increments == []


def test_update_note_counts_an_updated_note():
    repository = FakeNotesRepository()
    note = repository.create_note("old")
    metrics = FakeMetrics()
    service = NotesService(repository, FakeUnitOfWork(), metrics)

    service.update_note(note.id, "new")

    assert metrics.increments == ["notes.updated"]


def test_update_note_counts_nothing_for_a_missing_note():
    metrics = FakeMetrics()
    service = NotesService(FakeNotesRepository(), FakeUnitOfWork(), metrics)

    with pytest.raises(NoteNotFoundError):
        service.update_note(99, "new")

    assert metrics.increments == []


def test_delete_note_counts_a_deleted_note():
    repository = FakeNotesRepository()
    note = repository.create_note("to delete")
    metrics = FakeMetrics()
    service = NotesService(repository, FakeUnitOfWork(), metrics)

    service.delete_note(note.id)

    assert metrics.increments == ["notes.deleted"]


def test_delete_note_counts_nothing_for_a_missing_note():
    metrics = FakeMetrics()
    service = NotesService(FakeNotesRepository(), FakeUnitOfWork(), metrics)

    with pytest.raises(NoteNotFoundError):
        service.delete_note(99)

    assert metrics.increments == []


def test_delete_notes_counts_every_deleted_note_once():
    """A repeated id is still one deleted note."""
    repository = FakeNotesRepository()
    first_note = repository.create_note("first")
    second_note = repository.create_note("second")
    metrics = FakeMetrics()
    service = NotesService(repository, FakeUnitOfWork(), metrics)

    service.delete_notes([first_note.id, second_note.id, first_note.id])

    assert metrics.increments == ["notes.deleted", "notes.deleted"]


def test_delete_notes_counts_nothing_when_an_id_is_missing():
    repository = FakeNotesRepository()
    note = repository.create_note("exists")
    metrics = FakeMetrics()
    service = NotesService(repository, FakeUnitOfWork(), metrics)

    with pytest.raises(NoteNotFoundError):
        service.delete_notes([note.id, 99])

    assert metrics.increments == []
