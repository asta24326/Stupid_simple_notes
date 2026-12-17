import logging

from app.config.constants import MAX_TEXT_LENGTH
from app.domain.errors import EmptyTextError, NoteNotFoundError, TextTooLongError
from app.domain.note import Note
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.abstract_unit_of_work import AbstractUnitOfWork
from app.repositories.notes_repository_interface import NotesRepositoryInterface
from app.services.models import (
    CreateNoteCommand,
    DeleteNoteCommand,
    DeleteNotesCommand,
    GetNoteQuery,
    ListNotesQuery,
    UpdateNoteCommand,
)

logger: logging.Logger = logging.getLogger(__name__)


class NotesService:
    """Business rules for Notes
    Validates the Note text, delegates storage to a Repository and reports
    problems with domain errors. Knows nothing about HTTP and SQL"""

    def __init__(
        self,
        repository: NotesRepositoryInterface,
        unit_of_work: AbstractUnitOfWork,
        metrics: MetricsInterface,
    ) -> None:
        """Take the storage and the transaction boundary from outside (dependency injection)"""
        self._repository = repository
        self._unit_of_work = unit_of_work
        self._metrics = metrics

    def list_notes(self, query: ListNotesQuery) -> list[Note]:
        """Show one page of notes, newest first"""
        return self._repository.list_notes(query.limit, query.offset)

    def get_note(self, query: GetNoteQuery) -> Note:
        """Show one note; NoteNotFoundError if it is missing."""
        note = self._repository.get_note(query.note_id)
        if note is None:
            raise NoteNotFoundError(f"Note {query.note_id} not found")
        return note

    def create_note(self, command: CreateNoteCommand) -> Note:
        """Add a note after checking its text; the insert in one transaction"""
        self._validate_text(command.text)
        with self._unit_of_work:
            created_note = self._repository.create_note(command.text)
        logger.info("Note created id=%s", created_note.id)
        self._metrics.increment("notes.created")
        return created_note

    def update_note(self, command: UpdateNoteCommand) -> Note:
        """Change the text of an existing note; NoteNotFoundError if it doesn't exist"""
        self._validate_text(command.text)

        with self._unit_of_work:
            updated_note = self._repository.update_note(command.note_id, command.text)
            if updated_note is None:
                raise NoteNotFoundError(f"Note {command.note_id} not found")
        logger.info("Note updated id=%s", command.note_id)
        self._metrics.increment("notes.updated")
        return updated_note

    def delete_note(self, command: DeleteNoteCommand) -> None:
        """Remove a note; NoteNotFoundError if it is missing"""
        with self._unit_of_work:
            was_deleted = self._repository.delete_note(command.note_id)
            if not was_deleted:
                raise NoteNotFoundError(f"Note {command.note_id} not found")
        logger.info("Note deleted id=%s", command.note_id)
        self._metrics.increment("notes.deleted")

    def delete_notes(self, command: DeleteNotesCommand) -> None:
        """Delete several notes in one transaction: all of them or none; NoteNotFoundError if any is missing."""
        # set() drops repeated ids, sorted() makes the order (and the error message) stable
        unique_ids = sorted(set(command.note_ids))

        with self._unit_of_work:
            deleted_ids = self._repository.delete_notes(unique_ids)
            # set difference: ids we were asked to delete minus ids that were really deleted
            missing_ids = sorted(set(unique_ids) - set(deleted_ids))
            if missing_ids:
                raise NoteNotFoundError(f"Notes not found: {missing_ids}")
        logger.info("Notes deleted ids=%s", unique_ids)
        for _ in unique_ids:
            self._metrics.increment("notes.deleted")

    def _validate_text(self, text: str) -> None:
        """Text rules shared by create and update: not empty, max_chars 10000 chars"""
        if text == "":
            raise EmptyTextError("Note text must not be empty")

        if len(text) > MAX_TEXT_LENGTH:
            raise TextTooLongError(f"Note text must be at most {MAX_TEXT_LENGTH} characters")
