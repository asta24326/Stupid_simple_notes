from app.clients.llm.llm_client_interface import LlmClientInterface
from app.domain.chat import ChatMessage, ChatReply, ToolSpec
from app.domain.errors import LlmUnavailableError


class UnconfiguredLlmClient(LlmClientInterface):
    """Stands in for the real client when no API key is set: the app starts, the assistant says it is off."""

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> ChatReply:
        """Always refuse: there is no key to ask the provider with."""
        raise LlmUnavailableError("The assistant is not configured: NVIDIA_API_KEY is empty")
