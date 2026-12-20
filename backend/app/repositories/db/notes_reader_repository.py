import logging

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.errors import SearchError
from app.domain.note import Note
from app.repositories.db.notes_count import count_notes
from app.repositories.notes_reader_repository_interface import NotesReaderRepositoryInterface

logger = logging.getLogger(__name__)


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
