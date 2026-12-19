from abc import ABC, abstractmethod

from app.domain.notes_overview import NotesOverview


class NotesOverviewRepositoryInterface(ABC):
    """Contract of the short picture of all notes."""

    @abstractmethod
    def get_overview(self, limit: int) -> NotesOverview:
        """The number of alive notes and the titles of the latest `limit` of them.
        Raises SearchError when the database cannot answer."""
