from abc import ABC, abstractmethod

from app.domain.note_match import NoteMatch
from app.domain.note_text import NoteText


class NoteEmbeddingsRepositoryInterface(ABC):
    """Contract of the storage of note embeddings.

    A note has no embedding (NULL) right after it is created or its text is changed. A background job finds such
    notes with list_pending and saves their embeddings; the assistant reads with search.
    """

    @abstractmethod
    def list_pending(self, limit: int) -> list[NoteText]:
        """Alive notes that still wait for an embedding, the oldest first."""

    @abstractmethod
    def save_embedding(self, note_id: int, text: str, embedding: list[float]) -> bool:
        """Save the embedding of the text, but only if the note still has exactly this text.
        False when the note was changed or deleted in the meantime (the next round embeds the new text)."""

    @abstractmethod
    def search(self, embedding: list[float], limit: int) -> list[NoteMatch]:
        """Alive notes with the closest meaning to the embedding, the closest first.
        Raises SearchError when the database cannot answer."""
