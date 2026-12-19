import hashlib
import logging
from dataclasses import dataclass

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.repositories.doc_chunks_repository_interface import DocChunksRepositoryInterface
from app.services.chunking import split_markdown

logger = logging.getLogger(__name__)

# How many pieces go to the embedding model in one request
EMBEDDING_BATCH_SIZE = 16


@dataclass(frozen=True)
class IndexingReport:
    """What one run of the indexer did."""

    embedded: int
    unchanged: int


class DocsIndexingService:
    """Keeps the stored pieces of the project documents in line with the documents.
    A piece whose text did not change keeps its embedding, so a repeated run costs nothing."""

    def __init__(self, embedding_client: EmbeddingClientInterface, repository: DocChunksRepositoryInterface) -> None:
        """Take the embedding client and the storage from outside (dependency injection)."""
        self._embedding_client = embedding_client
        self._repository = repository

    def index(self, documents: dict[str, str]) -> IndexingReport:
        """documents: {source name: text}. Raises the errors of the embedding client."""
        embedded = 0
        unchanged = 0
        for source, text in documents.items():
            chunks = split_markdown(text)
            stored_hashes = self._repository.get_hashes(source)
            hashes = [hashlib.sha256(chunk.encode()).hexdigest() for chunk in chunks]
            changed = [position for position, hash_ in enumerate(hashes) if stored_hashes.get(position) != hash_]

            for start in range(0, len(changed), EMBEDDING_BATCH_SIZE):
                positions = changed[start : start + EMBEDDING_BATCH_SIZE]
                embeddings = self._embedding_client.embed_documents([chunks[position] for position in positions])
                for position, embedding in zip(positions, embeddings, strict=True):
                    self._repository.save_chunk(source, position, chunks[position], hashes[position], embedding)

            self._repository.delete_chunks_from(source, len(chunks))
            embedded += len(changed)
            unchanged += len(chunks) - len(changed)
            logger.info("%s: %d pieces, %d new or changed", source, len(chunks), len(changed))

        self._repository.delete_sources_except(list(documents))
        return IndexingReport(embedded=embedded, unchanged=unchanged)
