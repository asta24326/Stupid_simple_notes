from types import SimpleNamespace

import httpx2
import pytest
from openai import APITimeoutError, OpenAIError

from app.clients.llm.nemotron_client import NemotronClient
from app.clients.llm.prompts import SYSTEM_PROMPT
from app.config.constants import MAX_ANSWER_TOKENS
from app.domain.errors import LlmTimeoutError, LlmUnavailableError


class FakeCompletions:
    """Stands in for client.chat.completions: remembers the call, answers or raises as told."""

    def __init__(self, content: str | None = "fake answer", error: Exception | None = None) -> None:
        self._content = content
        self._error = error
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        message = SimpleNamespace(content=self._content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_client(completions: FakeCompletions) -> NemotronClient:
    """Build a real client, then put a fake in place of the library client: no network in tests."""
    client = NemotronClient(api_key="test-key", model="test-model", timeout_seconds=5.0)
    client._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return client


def test_ask_llm_returns_the_text_of_the_first_choice():
    """A normal answer of the provider comes back as a plain string."""
    client = make_client(FakeCompletions(content="Docker is a container platform"))

    assert client.ask_llm("What is Docker?") == "Docker is a container platform"


def test_ask_llm_sends_the_question_to_the_configured_model_without_thinking():
    """The model name comes from settings, the question is one user message, thinking is off."""
    completions = FakeCompletions()
    client = make_client(completions)

    client.ask_llm("What is Docker?")

    (call,) = completions.calls
    assert call["model"] == "test-model"
    assert call["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "CONTEXT: nothing was found for this question.\n\nQUESTION: What is Docker?"},
    ]
    assert call["max_tokens"] == MAX_ANSWER_TOKENS
    assert call["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}


def test_ask_llm_turns_a_timeout_of_the_library_into_our_timeout_error():
    """The library error is hidden from the layers above; the original stays as the cause."""
    library_error = APITimeoutError(request=httpx2.Request("POST", "https://example.test"))
    client = make_client(FakeCompletions(error=library_error))

    with pytest.raises(LlmTimeoutError) as raised:
        client.ask_llm("Hi")

    assert raised.value.__cause__ is library_error


def test_ask_llm_turns_any_other_library_error_into_unavailable_error():
    """Wrong key, limit used up, provider down: for the caller it is all "cannot answer"."""
    library_error = OpenAIError("boom")
    client = make_client(FakeCompletions(error=library_error))

    with pytest.raises(LlmUnavailableError) as raised:
        client.ask_llm("Hi")

    assert raised.value.__cause__ is library_error


@pytest.mark.parametrize("content", [None, ""])
def test_ask_llm_rejects_an_answer_without_text(content):
    """A reply with no text is a failure, not an empty answer for the user."""
    client = make_client(FakeCompletions(content=content))

    with pytest.raises(LlmUnavailableError):
        client.ask_llm("Hi")


def test_ask_llm_puts_the_found_context_before_the_question():
    """The pieces go into the user message between marks, so the model can tell data from the question"""
    completions = FakeCompletions()
    client = make_client(completions)

    client.ask_llm("What is Docker?", ["[README.md]\nDocker runs the stack"])

    user_message = completions.calls[0]["messages"][1]["content"]
    assert user_message == "CONTEXT:\n---\n[README.md]\nDocker runs the stack\n---\n\nQUESTION: What is Docker?"
