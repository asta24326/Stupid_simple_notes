import logging

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.errors import SearchError
from app.domain.found_text import FoundText
from app.domain.note_text import NoteText
from app.repositories.db.vectors import to_vector_literal
from app.repositories.note_embeddings_repository_interface import NoteEmbeddingsRepositoryInterface

logger = logging.getLogger(__name__)


class DbNoteEmbeddingsRepository(NoteEmbeddingsRepositoryInterface):
    """Embeddings of notes in PostgreSQL (the column notes.embedding, pgvector).
    It borrows a connection from the pool for every call, so one instance serves all requests."""

    def __init__(self, pool: ConnectionPool) -> None:
        """Take the pool from outside (dependency injection)."""
        self._pool = pool

    def list_pending(self, limit: int) -> list[NoteText]:
        with self._pool.connection() as connection:
            rows = connection.execute(
                "SELECT id, text FROM notes WHERE deleted_at IS NULL AND embedding IS NULL ORDER BY id LIMIT %s",
                (limit,),
            )
            return [NoteText(id=note_id, text=text) for note_id, text in rows.fetchall()]

    def save_embedding(self, note_id: int, text: str, embedding: list[float]) -> bool:
        with self._pool.connection() as connection:
            # "AND text = %s": the note may be edited while the model works; then the old embedding must not be saved
            cursor = connection.execute(
                "UPDATE notes SET embedding = %s::vector WHERE id = %s AND text = %s AND deleted_at IS NULL",
                (to_vector_literal(embedding), note_id, text),
            )
            return cursor.rowcount == 1

    def search(self, embedding: list[float], limit: int) -> list[FoundText]:
        try:
            with self._pool.connection() as connection:
                vector = to_vector_literal(embedding)
                rows = connection.execute(
                    """
                    SELECT id, text, embedding <=> %s::vector AS distance
                    FROM notes
                    WHERE deleted_at IS NULL AND embedding IS NOT NULL
                    ORDER BY distance
                    LIMIT %s
                    """,
                    (vector, limit),
                )
                return [
                    FoundText(source=f"note #{note_id}", content=text, distance=distance)
                    for note_id, text, distance in rows.fetchall()
                ]
        except psycopg.Error as error:
            logger.warning("Search in the notes failed: %s", error)
            raise SearchError("The search in the notes failed") from error
