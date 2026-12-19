import logging

import psycopg
from psycopg_pool import ConnectionPool

from app.domain.errors import SearchError
from app.domain.found_text import FoundText
from app.repositories.db.vectors import to_vector_literal
from app.repositories.doc_chunks_repository_interface import DocChunksRepositoryInterface

logger = logging.getLogger(__name__)


class DbDocChunksRepository(DocChunksRepositoryInterface):
    """Pieces of the project documents in PostgreSQL (the table doc_chunks, pgvector).
    It borrows a connection from the pool for every call, so one instance serves all requests."""

    def __init__(self, pool: ConnectionPool) -> None:
        """Take the pool from outside (dependency injection)."""
        self._pool = pool

    def get_hashes(self, source: str) -> dict[int, str]:
        with self._pool.connection() as connection:
            rows = connection.execute("SELECT position, content_hash FROM doc_chunks WHERE source = %s", (source,))
            return {position: content_hash for position, content_hash in rows.fetchall()}

    def save_chunk(self, source: str, position: int, content: str, content_hash: str, embedding: list[float]) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                """
                INSERT INTO doc_chunks (source, position, content, content_hash, embedding)
                VALUES (%s, %s, %s, %s, %s::vector)
                ON CONFLICT (source, position) DO UPDATE
                SET content = EXCLUDED.content, content_hash = EXCLUDED.content_hash, embedding = EXCLUDED.embedding
                """,
                (source, position, content, content_hash, to_vector_literal(embedding)),
            )

    def delete_chunks_from(self, source: str, first_position: int) -> None:
        with self._pool.connection() as connection:
            connection.execute("DELETE FROM doc_chunks WHERE source = %s AND position >= %s", (source, first_position))

    def delete_sources_except(self, sources: list[str]) -> None:
        with self._pool.connection() as connection:
            connection.execute("DELETE FROM doc_chunks WHERE NOT (source = ANY(%s))", (sources,))

    def search(self, embedding: list[float], limit: int) -> list[FoundText]:
        try:
            with self._pool.connection() as connection:
                # <=> is the cosine distance of pgvector: the smaller, the closer in meaning
                rows = connection.execute(
                    """
                    SELECT source, content, embedding <=> %s::vector AS distance
                    FROM doc_chunks
                    ORDER BY distance
                    LIMIT %s
                    """,
                    (to_vector_literal(embedding), limit),
                )
                return [
                    FoundText(source=source, content=content, distance=distance)
                    for source, content, distance in rows.fetchall()
                ]
        # PoolTimeout (no free connection) is also a subclass of psycopg.Error
        except psycopg.Error as error:
            logger.warning("Search in the documents failed: %s", error)
            raise SearchError("The search in the documents failed") from error
