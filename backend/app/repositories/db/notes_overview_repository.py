import logging

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.errors import SearchError
from app.domain.notes_overview import NotesOverview
from app.repositories.db.notes_count import count_notes
from app.repositories.notes_overview_repository_interface import NotesOverviewRepositoryInterface

logger = logging.getLogger(__name__)

# A title is the first line of a note, cut to this length
TITLE_LENGTH = 80


class DbNotesOverviewRepository(NotesOverviewRepositoryInterface):
    """The overview of the notes from PostgreSQL. It borrows a connection from the pool for every call."""

    def __init__(self, pool: ConnectionPool) -> None:
        """Take the pool from outside (dependency injection)."""
        self._pool = pool

    def get_overview(self, limit: int) -> NotesOverview:
        try:
            with self._pool.connection() as connection:
                total = count_notes(connection)
                rows = connection.execute(
                    """
                    SELECT id, left(split_part(text, E'\\n', 1), %s)
                    FROM notes
                    WHERE deleted_at IS NULL
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (TITLE_LENGTH, limit),
                )
                return NotesOverview(total=total, latest=[(note_id, title) for note_id, title in rows.fetchall()])
        except psycopg.Error as error:
            logger.warning("Overview of the notes failed: %s", error)
            raise SearchError("The overview of the notes failed") from error
