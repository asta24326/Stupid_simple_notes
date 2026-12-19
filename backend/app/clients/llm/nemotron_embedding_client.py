from openai import APITimeoutError, OpenAI, OpenAIError

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.config.constants import EMBEDDING_DIMENSIONS, NVIDIA_BASE_URL
from app.domain.errors import LlmTimeoutError, LlmUnavailableError


class NemotronEmbeddingClient(EmbeddingClientInterface):
    """Asks the embedding model of the NVIDIA API. Every failure of the library becomes one of our own errors."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        """Open a client for the provider; nothing is sent until the first call."""
        # max_retries=0: the same reason as in NemotronClient, a failed call is not repeated by the library
        self._client = OpenAI(
            base_url=NVIDIA_BASE_URL,
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )
        self._model = model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeddings of stored texts, one call for the whole list."""
        return self._embed(texts, "passage")

    def embed_query(self, text: str) -> list[float]:
        """Embedding of one question."""
        return self._embed([text], "query")[0]

    def _embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        """One request; input_type tells the model whether the text is stored ("passage") or asked ("query")."""
        try:
            response = self._client.embeddings.create(
                model=self._model,
                input=texts,
                # the model makes 2048 numbers; the first 1024 keep the meaning and fit the database column
                dimensions=EMBEDDING_DIMENSIONS,
                encoding_format="float",
                extra_body={"input_type": input_type},
            )
        except APITimeoutError as error:
            raise LlmTimeoutError("The embedding model did not answer in time") from error
        except OpenAIError as error:
            raise LlmUnavailableError("The embedding model cannot answer") from error

        embeddings = [item.embedding for item in response.data]
        if len(embeddings) != len(texts):
            raise LlmUnavailableError("The embedding model returned a wrong number of embeddings")
        return embeddings
