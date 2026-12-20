from types import SimpleNamespace

import httpx2
import pytest
from openai import APITimeoutError, OpenAIError

from app.clients.llm.nemotron_client import NemotronClient
from app.config.constants import MAX_ANSWER_TOKENS
from app.domain.chat import ChatMessage, ChatReply, ToolCall, ToolSpec
from app.domain.errors import LlmTimeoutError, LlmUnavailableError


class FakeCompletions:
    """Stands in for client.chat.completions: remembers the call, answers or raises as told."""

    def __init__(
        self, content: str | None = "fake answer", tool_calls: list | None = None, error: Exception | None = None
    ):
        self._content = content
        self._tool_calls = tool_calls
        self._error = error
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        message = SimpleNamespace(content=self._content, tool_calls=self._tool_calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_client(completions: FakeCompletions) -> NemotronClient:
    """Build a real client, then put a fake in place of the library client: no network in tests."""
    client = NemotronClient(api_key="test-key", model="test-model", timeout_seconds=5.0)
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return client


SEARCH_TOOL = ToolSpec(
    name="search_notes",
    description="Search the notes by meaning",
    parameters={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
)


def library_call(call_id: str, name: str, arguments: str):
    """A tool call in the shape the library returns it."""
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))


def test_chat_returns_the_text_of_the_first_choice():
    """A normal answer of the provider comes back as a reply with a text and no tool calls"""
    client = make_client(FakeCompletions(content="Docker is a container platform"))

    reply = client.chat([ChatMessage(role="user", content="What is Docker?")], [])

    assert reply == ChatReply(text="Docker is a container platform", tool_calls=[])


def test_chat_sends_the_messages_to_the_configured_model_without_thinking():
    """The model name comes from settings, the messages keep their order, thinking is off"""
    completions = FakeCompletions()
    client = make_client(completions)

    client.chat([ChatMessage(role="system", content="Be brief"), ChatMessage(role="user", content="Hi")], [])

    (call,) = completions.calls
    assert call["model"] == "test-model"
    assert call["messages"] == [
        {"role": "system", "content": "Be brief"},
        {"role": "user", "content": "Hi"},
    ]
    assert call["max_tokens"] == MAX_ANSWER_TOKENS
    assert call["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert "tools" not in call


def test_chat_sends_the_tools_in_the_format_of_the_provider():
    """A tool becomes a "function" with its name, its description and the JSON Schema of the arguments"""
    completions = FakeCompletions()
    client = make_client(completions)

    client.chat([ChatMessage(role="user", content="find")], [SEARCH_TOOL])

    (call,) = completions.calls
    assert call["tool_choice"] == "auto"
    assert call["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "search_notes",
                "description": "Search the notes by meaning",
                "parameters": SEARCH_TOOL.parameters,
            },
        }
    ]


def test_chat_returns_the_tool_calls_of_the_model():
    """The model asked for a tool: the reply has the calls and no text"""
    completions = FakeCompletions(content=None, tool_calls=[library_call("c1", "search_notes", '{"query": "travel"}')])
    client = make_client(completions)

    reply = client.chat([ChatMessage(role="user", content="find")], [SEARCH_TOOL])

    assert reply == ChatReply(
        text=None, tool_calls=[ToolCall(id="c1", name="search_notes", arguments='{"query": "travel"}')]
    )


def test_chat_sends_a_tool_call_and_its_result_back_in_the_format_of_the_provider():
    """The second step of the loop: the call of the model and the result of our tool go into the conversation"""
    completions = FakeCompletions()
    client = make_client(completions)
    call = ToolCall(id="c1", name="search_notes", arguments='{"query": "travel"}')

    client.chat(
        [
            ChatMessage(role="user", content="find"),
            ChatMessage(role="assistant", tool_calls=[call]),
            ChatMessage(role="tool", content='{"notes": []}', tool_call_id="c1"),
        ],
        [SEARCH_TOOL],
    )

    assert completions.calls[0]["messages"] == [
        {"role": "user", "content": "find"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "search_notes", "arguments": '{"query": "travel"}'},
                }
            ],
        },
        {"role": "tool", "content": '{"notes": []}', "tool_call_id": "c1"},
    ]


def test_chat_turns_a_timeout_of_the_library_into_our_timeout_error():
    """The library error is hidden from the layers above; the original stays as the cause"""
    library_error = APITimeoutError(request=httpx2.Request("POST", "https://example.test"))
    client = make_client(FakeCompletions(error=library_error))

    with pytest.raises(LlmTimeoutError) as raised:
        client.chat([ChatMessage(role="user", content="Hi")], [])

    assert raised.value.__cause__ is library_error


def test_chat_turns_any_other_error_of_the_library_into_unavailable():
    """A wrong key, a limit or a broken provider all mean the same for the caller"""
    client = make_client(FakeCompletions(error=OpenAIError("boom")))

    with pytest.raises(LlmUnavailableError):
        client.chat([ChatMessage(role="user", content="Hi")], [])


@pytest.mark.parametrize("content", [None, ""])
def test_chat_without_a_text_and_without_tool_calls_is_an_error(content):
    """An empty answer is not an answer"""
    client = make_client(FakeCompletions(content=content))

    with pytest.raises(LlmUnavailableError):
        client.chat([ChatMessage(role="user", content="Hi")], [])
