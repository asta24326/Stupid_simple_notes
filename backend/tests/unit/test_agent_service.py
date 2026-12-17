import logging

import pytest

from app.domain.errors import LlmTimeoutError, LlmUnavailableError
from app.services.agent_service import AgentService
from app.services.models import Answer, AskQuery
from tests.fakes import FakeLlmClient, FakeMetrics


def make_service(llm_client: FakeLlmClient, metrics: FakeMetrics) -> AgentService:
    """Build a service on a fake model and fake metrics."""
    return AgentService(llm_client, metrics)


def test_ask_returns_the_answer_of_the_model():
    """The question reaches the model unchanged and the answer comes back unchanged."""
    llm_client = FakeLlmClient(answer="Docker is a container platform")
    service = make_service(llm_client, FakeMetrics())

    answer = service.ask(AskQuery("What is Docker?"))

    assert answer == Answer(text="Docker is a container platform")
    assert llm_client.questions == ["What is Docker?"]


def test_ask_reports_metrics_of_a_good_answer():
    """A good answer is counted and timed; an error is not counted."""
    metrics = FakeMetrics()
    service = make_service(FakeLlmClient(), metrics)

    service.ask(AskQuery("Hi"))

    assert metrics.increments == ["agent.questions"]
    assert "agent.duration" in metrics.timings


@pytest.mark.parametrize("error", [LlmUnavailableError("down"), LlmTimeoutError("slow")])
def test_ask_counts_the_error_and_passes_it_up_unchanged(error):
    """An error of the model is counted and raised again: the handler layer decides the status."""
    metrics = FakeMetrics()
    service = make_service(FakeLlmClient(error=error), metrics)

    with pytest.raises(type(error)) as raised:
        service.ask(AskQuery("Hi"))

    assert raised.value is error
    assert metrics.increments == ["agent.errors"]
    assert "agent.duration" not in metrics.timings


def test_ask_does_not_log_the_text_of_the_question_or_the_answer(caplog):
    """The user's text can hold private data, so it never reaches the log."""
    service = make_service(FakeLlmClient(answer="secret answer"), FakeMetrics())

    with caplog.at_level(logging.INFO):
        service.ask(AskQuery("secret question"))

    assert "secret question" not in caplog.text
    assert "secret answer" not in caplog.text
