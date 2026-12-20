from abc import ABC, abstractmethod

from app.domain.chat import ChatMessage, ChatReply, ToolSpec


class LlmClientInterface(ABC):
    """Contract of a language model client.

    Unlike the cache and the metrics, it raises: without an answer the request cannot be done,
    so the caller must know and tell the client. It raises only own errors
    (LlmUnavailableError, LlmTimeoutError), never the errors of a provider library.
    """

    @abstractmethod
    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> ChatReply:
        """Send the conversation and the tools the model may ask for; get one step back:
        a text (the model is done) or tool calls (our code runs them and sends the results in the next call)."""
