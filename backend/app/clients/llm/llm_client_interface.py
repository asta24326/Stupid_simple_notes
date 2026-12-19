from abc import ABC, abstractmethod


class LlmClientInterface(ABC):
    """Contract of a language model client.

    Unlike the cache and the metrics, it raises: without an answer the request cannot be done,
    so the caller must know and tell the client. It raises only own errors
    (LlmUnavailableError, LlmTimeoutError), never the errors of a provider library.
    """

    @abstractmethod
    def ask_llm(self, question: str, context: list[str] | None = None) -> str:
        """Send the question to the model and return the text of its answer.
        context: pieces of text found for the question (documents, notes); the model may use them."""
