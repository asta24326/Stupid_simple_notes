from openai import APITimeoutError, OpenAI, OpenAIError

from app.clients.llm.llm_client_interface import LlmClientInterface
from app.config.constants import MAX_ANSWER_TOKENS, NVIDIA_BASE_URL
from app.domain.chat import ChatMessage, ChatReply, ToolCall, ToolSpec
from app.domain.errors import LlmTimeoutError, LlmUnavailableError


def message_to_api(message: ChatMessage) -> dict:
    """Our message in the format of the provider (OpenAI-compatible API)."""
    result: dict = {"role": message.role, "content": message.content}
    if message.tool_calls:
        result["tool_calls"] = [
            {"id": call.id, "type": "function", "function": {"name": call.name, "arguments": call.arguments}}
            for call in message.tool_calls
        ]
    if message.tool_call_id is not None:
        result["tool_call_id"] = message.tool_call_id
    return result


def tool_to_api(tool: ToolSpec) -> dict:
    """Our tool in the format of the provider."""
    return {
        "type": "function",
        "function": {"name": tool.name, "description": tool.description, "parameters": tool.parameters},
    }


class NemotronClient(LlmClientInterface):
    """Asks the NVIDIA API (OpenAI-compatible). Every failure of the library becomes one of our own errors."""

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        """Open a client for the provider; nothing is sent until the first question."""

        # max_retries=0: the library must not repeat a failed request on its own
        # otherwise one question could wait several timeouts in a row and hold a thread
        self._client = OpenAI(
            base_url=NVIDIA_BASE_URL,
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=0,
        )
        self._model = model

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> ChatReply:
        """One step of the conversation; raise LlmTimeoutError or LlmUnavailableError."""
        arguments: dict = {
            "model": self._model,
            "messages": [message_to_api(message) for message in messages],
            "max_tokens": MAX_ANSWER_TOKENS,
            # no "thinking": the answer comes about 3 times faster and costs fewer tokens
            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
        if tools:
            arguments["tools"] = [tool_to_api(tool) for tool in tools]
            arguments["tool_choice"] = "auto"

        try:
            completion = self._client.chat.completions.create(**arguments)
        except APITimeoutError as error:
            raise LlmTimeoutError("The model did not answer in time") from error
        except OpenAIError as error:
            raise LlmUnavailableError("The model cannot answer") from error

        message = completion.choices[0].message
        tool_calls = [
            ToolCall(id=call.id, name=call.function.name, arguments=call.function.arguments)
            for call in (message.tool_calls or [])
        ]
        if not tool_calls and not message.content:
            raise LlmUnavailableError("The model returned neither a text nor a tool call")
        return ChatReply(text=message.content or None, tool_calls=tool_calls)
