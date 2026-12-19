from abc import ABC, abstractmethod


class EmbeddingClientInterface(ABC):
    """Contract of a client that turns texts into embeddings (lists of numbers that stand for the meaning).

    Like the language model client, it raises only own errors (LlmUnavailableError, LlmTimeoutError):
    the caller decides what to do without an embedding (the assistant answers without context).
    """

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeddings of texts that are stored and searched in (notes, pieces of documents), in the same order."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Embedding of a question. The model treats a question and a stored text differently: a separate call."""
