import logging
import time

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.clients.llm.llm_client_interface import LlmClientInterface
from app.config.constants import (
    DOC_CHUNKS_PER_QUESTION,
    MAX_DOC_DISTANCE,
    MAX_NOTE_CHARACTERS_IN_CONTEXT,
    MAX_NOTE_DISTANCE,
    NOTES_OVERVIEW_SIZE,
    NOTES_PER_QUESTION,
)
from app.domain.errors import LlmError, SearchError
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.doc_chunks_repository_interface import DocChunksRepositoryInterface
from app.repositories.note_embeddings_repository_interface import NoteEmbeddingsRepositoryInterface
from app.repositories.notes_overview_repository_interface import NotesOverviewRepositoryInterface
from app.services.models import Answer, AskQuery

logger: logging.Logger = logging.getLogger(__name__)


class AgentService:
    """Answers a question with the help of a language model. Knows nothing about HTTP."""

    def __init__(
        self,
        llm_client: LlmClientInterface,
        metrics: MetricsInterface,
        embedding_client: EmbeddingClientInterface,
        doc_chunks: DocChunksRepositoryInterface,
        note_embeddings: NoteEmbeddingsRepositoryInterface,
        notes_overview: NotesOverviewRepositoryInterface,
    ) -> None:
        """Take the model client, the metrics and the search tools from outside (dependency injection)."""
        self._llm_client = llm_client
        self._metrics = metrics
        self._embedding_client = embedding_client
        self._doc_chunks = doc_chunks
        self._note_embeddings = note_embeddings
        self._notes_overview = notes_overview

    def _overview_of_notes(self) -> list[str]:
        """The overview of all notes as one piece of context: the search cannot answer "what notes do I have?"
        (such a question is close in meaning to no note), so the model gets the count and the latest titles."""
        try:
            overview = self._notes_overview.get_overview(NOTES_OVERVIEW_SIZE)
        except SearchError as error:
            self._count_search_failure(error)
            return []
        if overview.total == 0:
            return []
        titles = "\n".join(f"#{note_id}: {title}" for note_id, title in overview.latest)
        return [f"[notes overview]\n{overview.total} notes in total. The latest ones (id: title):\n{titles}"]

    def _find_context(self, question: str) -> list[str]:
        """Pieces of the project documents and notes that are close in meaning to the question.
        The search is a help, not a requirement: if a part of it fails, the model answers with what was found
        (like the cache that falls back to the database), and the failure is counted."""
        context = self._overview_of_notes()
        try:
            embedding = self._embedding_client.embed_query(question)
        except LlmError as error:
            self._count_search_failure(error)
            return context

        try:
            documents = self._doc_chunks.search(embedding, DOC_CHUNKS_PER_QUESTION)
            context += [
                f"[{found.source}]\n{found.content}" for found in documents if found.distance <= MAX_DOC_DISTANCE
            ]
        except SearchError as error:
            self._count_search_failure(error)
        try:
            notes = self._note_embeddings.search(embedding, NOTES_PER_QUESTION)
            context += [
                f"[{found.source}]\n{found.content[:MAX_NOTE_CHARACTERS_IN_CONTEXT]}"
                for found in notes
                if found.distance <= MAX_NOTE_DISTANCE
            ]
        except SearchError as error:
            self._count_search_failure(error)
        return context

    def _count_search_failure(self, error: Exception) -> None:
        """A failed search is counted and logged (the type only, the question is never written down)."""
        self._metrics.increment("agent.search_errors")
        logger.warning("Search for the context failed, answering without it: %s", type(error).__name__)

    def ask(self, query: AskQuery) -> Answer:
        """Send the question to the model and return its answer; the errors of the model go up unchanged."""
        started_at = time.monotonic()
        context = self._find_context(query.question)

        try:
            answer_text = self._llm_client.ask_llm(query.question, context)
        except LlmError:
            self._metrics.increment("agent.errors")
            raise

        duration_ms = (time.monotonic() - started_at) * 1000

        self._metrics.increment("agent.questions")
        self._metrics.timing("agent.duration", duration_ms)
        logger.info("Question answered in %.1f ms", duration_ms)

        return Answer(text=answer_text)
