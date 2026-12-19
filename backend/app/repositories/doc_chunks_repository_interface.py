from abc import ABC, abstractmethod

from app.domain.found_text import FoundText


class DocChunksRepositoryInterface(ABC):
    """Contract of the storage of document pieces and their embeddings.

    The indexer writes with save_chunk and the delete methods; the assistant reads with search.
    """

    @abstractmethod
    def get_hashes(self, source: str) -> dict[int, str]:
        """Hash of the text of every stored piece of the document: {position: hash}."""

    @abstractmethod
    def save_chunk(self, source: str, position: int, content: str, content_hash: str, embedding: list[float]) -> None:
        """Insert the piece, or replace the piece that has the same source and position."""

    @abstractmethod
    def delete_chunks_from(self, source: str, first_position: int) -> None:
        """Delete the pieces of the document from this position on (the document became shorter)."""

    @abstractmethod
    def delete_sources_except(self, sources: list[str]) -> None:
        """Delete the pieces of every document that is not in the list (the file was removed)."""

    @abstractmethod
    def search(self, embedding: list[float], limit: int) -> list[FoundText]:
        """The pieces with the closest meaning to the embedding, the closest first.
        Raises SearchError when the database cannot answer."""
