from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.domain.errors import LlmUnavailableError


class UnconfiguredEmbeddingClient(EmbeddingClientInterface):
    """Stands in for the real client when no API key is set: the app starts, the search by meaning is off."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Always refuse: there is no key to ask the provider with."""
        raise LlmUnavailableError("Embeddings are not configured: NVIDIA_API_KEY is empty")

    def embed_query(self, text: str) -> list[float]:
        """Always refuse: there is no key to ask the provider with."""
        raise LlmUnavailableError("Embeddings are not configured: NVIDIA_API_KEY is empty")
