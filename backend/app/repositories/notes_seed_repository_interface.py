from abc import ABC, abstractmethod
from datetime import datetime


class NotesSeedRepositoryInterface(ABC):
    """What the seeder needs from the notes table: to know that it is empty, and to put ready notes into it.
    It is a separate contract from the repository of the API: the seeder sets the creation time itself,
    which the API never allows."""

    @abstractmethod
    def has_notes(self) -> bool:
        """True if the table holds any row, also a deleted one: then the database is not "new"."""

    @abstractmethod
    def insert_notes(self, notes: list[tuple[str, datetime]]) -> int:
        """Insert (text, created_at) pairs in the given order, in one transaction; return how many were inserted."""
