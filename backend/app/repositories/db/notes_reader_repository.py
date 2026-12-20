import logging
import re

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.errors import SearchError
from app.domain.note import Note
from app.repositories.db.notes_count import count_notes
from app.repositories.notes_reader_repository_interface import NotesReaderRepositoryInterface

logger = logging.getLogger(__name__)

# A query longer than this many words is cut: the rest adds nothing to a search and only makes the query slower
MAX_QUERY_WORDS = 8


class DbNotesReaderRepository(NotesReaderRepositoryInterface):
    """Reads notes from PostgreSQL for the assistant: SELECT only. It borrows a connection from the pool per call."""

    def __init__(self, pool: ConnectionPool) -> None:
        """Take the pool from outside (dependency injection)."""
        self._pool = pool

    def get_note(self, note_id: int) -> Note | None:
        rows = self._select(
            "SELECT id, text, created_at FROM notes WHERE id = %s AND deleted_at IS NULL",
            (note_id,),
        )
        return Note(id=rows[0][0], text=rows[0][1], created_at=rows[0][2]) if rows else None

    def list_notes(self, limit: int, offset: int) -> list[Note]:
        rows = self._select(
            "SELECT id, text, created_at FROM notes WHERE deleted_at IS NULL ORDER BY id DESC LIMIT %s OFFSET %s",
            (limit, offset),
        )
        return [Note(id=row[0], text=row[1], created_at=row[2]) for row in rows]

    def search_by_words(self, query: str, limit: int) -> list[Note]:
        words = list(dict.fromkeys(re.findall(r"\w+", query.lower())))[:MAX_QUERY_WORDS]
        if not words:
            return []
        # The words come from \w+, so they hold only letters, digits and "_": no operator of the query language
        # can get in, and the string goes to the database as a parameter anyway. "|" means "or": a note with any
        # of the words is found, a note with more of them ranks higher.
        tsquery = " | ".join(words)
        rows = self._select(
            """
            SELECT id, text, created_at
            FROM notes
            WHERE deleted_at IS NULL AND to_tsvector('english', text) @@ to_tsquery('english', %s)
            ORDER BY ts_rank(to_tsvector('english', text), to_tsquery('english', %s)) DESC, id DESC
            LIMIT %s
            """,
            (tsquery, tsquery, limit),
        )
        return [Note(id=row[0], text=row[1], created_at=row[2]) for row in rows]

    def count_notes(self) -> int:
        try:
            with self._pool.connection() as connection:
                return count_notes(connection)
        except psycopg.Error as error:
            logger.warning("Counting the notes failed: %s", error)
            raise SearchError("Counting the notes failed") from error

    def _select(self, sql: str, parameters: tuple) -> list[tuple]:
        """Run one SELECT on a borrowed connection; a database failure becomes SearchError."""
        try:
            with self._pool.connection() as connection:
                return connection.execute(sql, parameters).fetchall()
        except psycopg.Error as error:
            logger.warning("Reading the notes failed: %s", error)
            raise SearchError("Reading the notes failed") from error
