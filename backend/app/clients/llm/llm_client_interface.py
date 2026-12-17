from abc import ABC, abstractmethod


class LlmClientInterface(ABC):
    """Contract of a language model client.

    Unlike the cache and the metrics, it raises: without an answer the request cannot be done,
    so the caller must know and tell the client. It raises only own errors
    (LlmUnavailableError, LlmTimeoutError), never the errors of a provider library.
    """

    @abstractmethod
    def ask_llm(self, question: str) -> str:
        """Send the question to the model and return the text of its answer."""
