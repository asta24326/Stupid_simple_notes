import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config.constants import MAX_QUESTION_LENGTH
from app.domain.chat import ChatReply, ToolCall
from app.domain.errors import LlmTimeoutError, LlmUnavailableError
from app.handlers.agent_handler import get_agent_service, router
from app.handlers.errors import register_error_handlers
from app.services.agent_service import AgentService
from app.services.agent_tools import AgentTools
from tests.fakes import (
    FakeDocChunksRepository,
    FakeEmbeddingClient,
    FakeLlmClient,
    FakeMetrics,
    FakeNoteEmbeddingsRepository,
    FakeNotesReaderRepository,
)


def make_test_client(llm_client: FakeLlmClient) -> TestClient:
    """Build an app with only the agent route and a fake model behind it."""
    embedding_client = FakeEmbeddingClient()
    tools = AgentTools(embedding_client, FakeNoteEmbeddingsRepository(), FakeNotesReaderRepository())
    app = FastAPI()
    register_error_handlers(app)
    app.dependency_overrides[get_agent_service] = lambda: AgentService(
        llm_client, FakeMetrics(), embedding_client, FakeDocChunksRepository(), tools
    )
    app.include_router(router)
    return TestClient(app)


def test_ask_gives_200_and_the_answer_of_the_model():
    """A good question: 200 and {"answer": ...}; the question reaches the model unchanged."""
    llm_client = FakeLlmClient(answer="Docker is a container platform")
    test_client = make_test_client(llm_client)

    response = test_client.post("/api/agent/ask", json={"question": "What is Docker?"})

    assert response.status_code == 200
    assert response.json() == {"answer": "Docker is a container platform", "proposed_note": None}
    assert llm_client.questions == ["What is Docker?"]


def test_ask_strips_spaces_around_the_question():
    """Spaces around the question are cut before the model sees it."""
    llm_client = FakeLlmClient()
    test_client = make_test_client(llm_client)

    test_client.post("/api/agent/ask", json={"question": "  What is Docker?  "})

    assert llm_client.questions == ["What is Docker?"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"question": ""},
        {"question": "     "},
        {"question": "x" * (MAX_QUESTION_LENGTH + 1)},
        {"question": 123},
        {"text": "wrong field name"},
    ],
)
def test_ask_gives_422_for_a_bad_question_and_does_not_ask_the_model(body):
    """Missing, empty, too long or wrongly named question: 422, and no tokens are spent."""
    llm_client = FakeLlmClient()
    test_client = make_test_client(llm_client)

    response = test_client.post("/api/agent/ask", json=body)

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request data"}
    assert llm_client.questions == []


def test_ask_accepts_a_question_of_max_length():
    """The limit is inclusive: exactly the maximum is still fine."""
    test_client = make_test_client(FakeLlmClient())

    response = test_client.post("/api/agent/ask", json={"question": "x" * MAX_QUESTION_LENGTH})

    assert response.status_code == 200


def test_unavailable_model_gives_503_without_technical_details():
    """The provider is down: 503 and a short message, nothing about keys or limits."""
    test_client = make_test_client(FakeLlmClient(error=LlmUnavailableError("401 wrong key nvapi-secret")))

    response = test_client.post("/api/agent/ask", json={"question": "Hi"})

    assert response.status_code == 503
    assert response.json() == {"detail": "The assistant is temporarily unavailable, try again later"}


def test_slow_model_gives_504():
    """The model did not answer in time: 504 and a short message."""
    test_client = make_test_client(FakeLlmClient(error=LlmTimeoutError("slow")))

    response = test_client.post("/api/agent/ask", json={"question": "Hi"})

    assert response.status_code == 504
    assert response.json() == {"detail": "The assistant did not answer in time, try again later"}


def test_model_errors_are_logged_without_the_text_of_the_question(caplog):
    """An unavailable model is an ERROR, a timeout a WARNING; the question is never in the log."""
    unavailable_client = make_test_client(FakeLlmClient(error=LlmUnavailableError("down")))
    timeout_client = make_test_client(FakeLlmClient(error=LlmTimeoutError("slow")))

    with caplog.at_level(logging.INFO):
        unavailable_client.post("/api/agent/ask", json={"question": "secret question"})
        timeout_client.post("/api/agent/ask", json={"question": "secret question"})

    handler_records = [record for record in caplog.records if record.name == "app.handlers.errors"]
    assert [record.levelno for record in handler_records] == [logging.ERROR, logging.WARNING]
    assert "secret question" not in caplog.text


def test_real_app_without_a_key_answers_503_not_configured():
    """main.py without NVIDIA_API_KEY still starts; the assistant refuses with 503 instead of crashing."""
    from app.main import app

    response = TestClient(app).post("/api/agent/ask", json={"question": "Hi"})

    assert response.status_code == 503


def test_ask_shows_a_proposed_note_in_the_answer():
    """The answer carries the text that the assistant offers to save; the handler stores nothing"""
    llm_client = FakeLlmClient(
        replies=[
            ChatReply(tool_calls=[ToolCall(id="c", name="propose_note", arguments='{"text": "Buy flowers"}')]),
            ChatReply(text="I propose this note"),
        ]
    )

    response = make_test_client(llm_client).post("/api/agent/ask", json={"question": "save a note: buy flowers"})

    assert response.json() == {"answer": "I propose this note", "proposed_note": "Buy flowers"}
