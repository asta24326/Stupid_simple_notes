from datetime import datetime

from psycopg_pool import ConnectionPool

from app.repositories.notes_seed_repository_interface import NotesSeedRepositoryInterface


class DbNotesSeedRepository(NotesSeedRepositoryInterface):
    """The notes table for the seeder (PostgreSQL). It borrows a connection from the pool for every call."""

    def __init__(self, pool: ConnectionPool) -> None:
        """Take the pool from outside (dependency injection)."""
        self._pool = pool

    def has_notes(self) -> bool:
        with self._pool.connection() as connection:
            return connection.execute("SELECT EXISTS (SELECT 1 FROM notes)").fetchone()[0]

    def insert_notes(self, notes: list[tuple[str, datetime]]) -> int:
        # one connection and one transaction: either all notes are inserted or none (the pool commits at the end)
        with self._pool.connection() as connection:
            with connection.cursor() as cursor:
                cursor.executemany("INSERT INTO notes (text, created_at) VALUES (%s, %s)", notes)
        return len(notes)
