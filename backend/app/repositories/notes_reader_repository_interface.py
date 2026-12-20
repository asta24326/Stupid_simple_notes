from abc import ABC, abstractmethod

from app.domain.note import Note


class NotesReaderRepositoryInterface(ABC):
    """Read-only view of the notes for the assistant. It borrows its own connection for every call, because the
    assistant is one object for all requests. It cannot write: a note is created only by the ordinary API."""

    @abstractmethod
    def get_note(self, note_id: int) -> Note | None:
        """One alive note, or None. Raises SearchError when the database cannot answer."""

    @abstractmethod
    def list_notes(self, limit: int, offset: int) -> list[Note]:
        """A page of alive notes, the newest first. Raises SearchError when the database cannot answer."""

    @abstractmethod
    def search_by_words(self, query: str, limit: int) -> list[Note]:
        """Alive notes that contain at least one word of the query (the word forms are matched: "travelling" finds
        "travel"), the best match first. The second line of defence when the search by meaning is not available.
        Raises SearchError when the database cannot answer."""

    @abstractmethod
    def count_notes(self) -> int:
        """The number of alive notes. Raises SearchError when the database cannot answer."""
