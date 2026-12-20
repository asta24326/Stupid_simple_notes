import logging
import threading

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.note_embeddings_repository_interface import NoteEmbeddingsRepositoryInterface

logger = logging.getLogger(__name__)

# How many notes go to the embedding model in one request
NOTES_PER_ROUND = 16


class NoteEmbeddingService:
    """Gives embeddings to the notes that have none. It runs in the background, not inside the request that saves
    a note, so saving a note never waits for the embedding model and never fails because of it."""

    def __init__(
        self,
        embedding_client: EmbeddingClientInterface,
        repository: NoteEmbeddingsRepositoryInterface,
        metrics: MetricsInterface,
    ) -> None:
        """Take the embedding client, the storage and the metrics from outside (dependency injection)."""
        self._embedding_client = embedding_client
        self._repository = repository
        self._metrics = metrics

    def register_metrics(self) -> None:
        """Register the counters with 0 at the start, so the panel of the background job shows zeros, not "No data"."""
        self._metrics.increment("embeddings.notes", 0)
        self._metrics.increment("embeddings.errors", 0)

    def count_failure(self) -> None:
        """Count one failed round (the loop calls it, because only the service holds the metrics)."""
        self._metrics.increment("embeddings.errors")

    def embed_pending_notes(self) -> int:
        """One round: embed up to NOTES_PER_ROUND waiting notes. Returns how many were saved.
        Raises the errors of the embedding client and of the database."""
        notes = self._repository.list_pending(NOTES_PER_ROUND)
        if not notes:
            return 0
        embeddings = self._embedding_client.embed_documents([note.text for note in notes])
        saved = 0
        for note, embedding in zip(notes, embeddings, strict=True):
            if self._repository.save_embedding(note.id, note.text, embedding):
                saved += 1
        self._metrics.increment("embeddings.notes", saved)
        return saved


def embed_notes_forever(service: NoteEmbeddingService, interval_seconds: float, stop: threading.Event) -> None:
    """Run a round, wait, repeat until stop is set. The loop must never die: any failure is logged and counted,
    and the next round tries again (the notes stay marked as waiting)."""
    while not stop.wait(interval_seconds):
        try:
            service.embed_pending_notes()
        except Exception as error:  # a background loop survives anything
            service.count_failure()
            logger.warning("Embedding of notes failed, will try again: %s", type(error).__name__)
