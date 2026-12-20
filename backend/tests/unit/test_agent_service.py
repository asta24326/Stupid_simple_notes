import json
from datetime import datetime

import pytest

from app.config.constants import MAX_AGENT_STEPS
from app.domain.chat import ChatReply, ToolCall
from app.domain.errors import LlmTimeoutError, LlmUnavailableError, SearchError
from app.domain.found_text import FoundText
from app.domain.note import Note
from app.domain.note_match import NoteMatch
from app.services import agent_service as agent_service_module
from app.services.agent_service import LIMIT_REACHED_TEXT, TIME_LIMIT_TEXT, AgentService
from app.services.agent_tools import AgentTools
from app.services.models import Answer, AskQuery
from tests.fakes import (
    FakeDocChunksRepository,
    FakeEmbeddingClient,
    FakeLlmClient,
    FakeMetrics,
    FakeNoteEmbeddingsRepository,
    FakeNotesReaderRepository,
)


def call(call_id: str, name: str, arguments: dict | str) -> ToolCall:
    """A tool call as the model would make it."""
    return ToolCall(id=call_id, name=name, arguments=arguments if isinstance(arguments, str) else json.dumps(arguments))


def asks_for(*calls: ToolCall) -> ChatReply:
    """A reply of the model that asks for tools."""
    return ChatReply(tool_calls=list(calls))


def make_service(
    llm_client: FakeLlmClient,
    metrics: FakeMetrics | None = None,
    embedding_client: FakeEmbeddingClient | None = None,
    doc_chunks: FakeDocChunksRepository | None = None,
    matches: list[NoteMatch] | None = None,
    notes: list[Note] | None = None,
) -> AgentService:
    """Build a service on fakes; without special fakes nothing is found."""
    embedding_client = embedding_client or FakeEmbeddingClient()
    tools = AgentTools(embedding_client, FakeNoteEmbeddingsRepository(found=matches), FakeNotesReaderRepository(notes))
    return AgentService(
        llm_client, metrics or FakeMetrics(), embedding_client, doc_chunks or FakeDocChunksRepository(), tools
    )


def tool_results(llm_client: FakeLlmClient) -> list[dict]:
    """The results of the tools in the last conversation, as the model saw them."""
    return [json.loads(m.content) for m in llm_client.calls[-1] if m.role == "tool"]


def test_ask_returns_the_text_when_the_model_needs_no_tool():
    """One step: the model answers at once, the question reaches it unchanged"""
    llm_client = FakeLlmClient(answer="Docker is a container platform")

    answer = make_service(llm_client).ask(AskQuery("What is Docker?"))

    assert answer == Answer(text="Docker is a container platform")
    assert llm_client.questions == ["What is Docker?"]


def test_ask_runs_the_tool_the_model_asks_for_and_sends_the_result_back():
    """Step 1: the model asks for a search; step 2: it gets the result and writes the answer"""
    llm_client = FakeLlmClient(
        replies=[asks_for(call("c1", "search_notes", {"query": "travel"})), ChatReply(text="Found note #7")]
    )
    service = make_service(llm_client, matches=[NoteMatch(7, "Lisbon trip", 0.4)])

    answer = service.ask(AskQuery("find notes about travelling"))

    assert answer.text == "Found note #7"
    assert len(llm_client.calls) == 2
    assert tool_results(llm_client) == [{"found": 1, "notes": [{"id": 7, "text": "Lisbon trip"}]}]
    # the model sees its own call before the result, as the provider requires
    assert [m.role for m in llm_client.calls[1]] == ["system", "user", "assistant", "tool"]
    assert llm_client.calls[1][3].tool_call_id == "c1"


def test_ask_runs_several_tools_in_a_row_and_several_calls_of_one_step():
    """The loop goes on while the model asks; two calls of one step are both run and both answered"""
    llm_client = FakeLlmClient(
        replies=[
            asks_for(call("a", "list_notes", {}), call("b", "get_note", {"note_id": 1})),
            asks_for(call("c", "get_note", {"note_id": 2})),
            ChatReply(text="Done"),
        ]
    )
    notes = [Note(2, "Second", datetime(2026, 12, 1)), Note(1, "First", datetime(2026, 12, 1))]

    answer = make_service(llm_client, notes=notes).ask(AskQuery("tell me everything"))

    assert answer.text == "Done"
    assert len(llm_client.calls) == 3
    assert [m.tool_call_id for m in llm_client.calls[2] if m.role == "tool"] == ["a", "b", "c"]


def test_ask_stops_at_the_step_limit_and_says_so():
    """A model that never stops asking for tools is stopped by our limit, not by a timeout"""
    llm_client = FakeLlmClient(replies=[asks_for(call("c", "list_notes", {}))])

    answer = make_service(llm_client).ask(AskQuery("loop forever"))

    assert answer.text == LIMIT_REACHED_TEXT
    assert len(llm_client.calls) == MAX_AGENT_STEPS


def test_ask_stops_when_the_time_budget_is_used_up_and_says_it_was_the_time(monkeypatch):
    """A slow model must not hold the request for ever: after a step that used up the budget, no new step starts"""
    monkeypatch.setattr(agent_service_module, "AGENT_TIME_BUDGET_SECONDS", 0.0)
    llm_client = FakeLlmClient(replies=[asks_for(call("c", "list_notes", {})), ChatReply(text="never reached")])

    answer = make_service(llm_client).ask(AskQuery("how many notes?"))

    assert answer.text == TIME_LIMIT_TEXT
    assert len(llm_client.calls) == 1


def test_ask_counts_a_fallback_of_the_search_and_still_gives_the_notes_to_the_model():
    """The embeddings are down: the search by words answers, the model gets the notes, the fallback is counted"""
    llm_client = FakeLlmClient(
        replies=[asks_for(call("c", "search_notes", {"query": "habit"})), ChatReply(text="Found note #23")]
    )
    metrics = FakeMetrics()
    notes = [Note(23, "A tiny habit tracker", datetime(2026, 12, 1))]
    service = make_service(
        llm_client, metrics, embedding_client=FakeEmbeddingClient(error=LlmUnavailableError("DEGRADED")), notes=notes
    )

    answer = service.ask(AskQuery("find a note about habit tracker"))

    assert answer.text == "Found note #23"
    assert tool_results(llm_client)[0]["notes"][0]["id"] == 23
    assert "agent.search_fallbacks" in metrics.increments


def test_ask_tells_the_model_about_an_unknown_tool_and_goes_on():
    """The tool is not run; the error is the result, and the model can still answer"""
    llm_client = FakeLlmClient(replies=[asks_for(call("c", "delete_note", {"note_id": 1})), ChatReply(text="I cannot")])
    metrics = FakeMetrics()

    answer = make_service(llm_client, metrics).ask(AskQuery("delete note 1"))

    assert answer.text == "I cannot"
    assert tool_results(llm_client) == [{"error": "unknown tool: delete_note"}]
    # a name made up by the model does not become a metric name
    assert "agent.tool.unknown" in metrics.increments
    assert "agent.tool.delete_note" not in metrics.increments
    assert "agent.tool_errors" in metrics.increments


def test_ask_answers_every_call_even_when_the_model_asks_for_too_many():
    """The provider wants a result for every call; the calls above the limit get an error instead of being skipped"""
    many = [call(str(i), "list_notes", {}) for i in range(6)]
    llm_client = FakeLlmClient(replies=[asks_for(*many), ChatReply(text="ok")])

    make_service(llm_client).ask(AskQuery("many"))

    results = tool_results(llm_client)
    assert len(results) == 6
    assert results[-1] == {"error": "too many tool calls at once"}


def test_ask_returns_the_proposed_note_and_stores_nothing():
    """propose_note only reaches the answer: the browser shows it with a button"""
    llm_client = FakeLlmClient(
        replies=[
            asks_for(call("c", "propose_note", {"text": "Buy flowers on Friday"})),
            ChatReply(text="I propose this note, it is not saved yet"),
        ]
    )

    answer = make_service(llm_client).ask(AskQuery("save a note: buy flowers on Friday"))

    assert answer == Answer(text="I propose this note, it is not saved yet", proposed_note="Buy flowers on Friday")


def test_ask_reports_the_metrics_of_a_question_with_tools():
    """Questions, steps and every tool call are counted; the time is measured"""
    llm_client = FakeLlmClient(replies=[asks_for(call("c", "list_notes", {})), ChatReply(text="ok")])
    metrics = FakeMetrics()

    make_service(llm_client, metrics).ask(AskQuery("how many notes?"))

    assert metrics.increments == ["agent.tool.list_notes", "agent.questions", "agent.steps"]
    assert "agent.duration" in metrics.timings


@pytest.mark.parametrize("error", [LlmUnavailableError("down"), LlmTimeoutError("slow")])
def test_ask_counts_the_error_and_passes_it_up_unchanged(error):
    """An error of the model is counted and raised again: the handler layer decides the status"""
    metrics = FakeMetrics()
    service = make_service(FakeLlmClient(error=error), metrics)

    with pytest.raises(type(error)) as raised:
        service.ask(AskQuery("Hi"))

    assert raised.value is error
    assert metrics.increments == ["agent.errors"]
    assert "agent.duration" not in metrics.timings


def test_ask_gives_the_close_pieces_of_documents_to_the_model_as_context():
    """The documents are searched before the loop and put into the question with their source"""
    llm_client = FakeLlmClient()
    found = [FoundText(source="README.md", content="## Features\nNotes and an assistant", distance=0.3)]
    doc_chunks = FakeDocChunksRepository(found=found)

    make_service(llm_client, doc_chunks=doc_chunks).ask(AskQuery("What can the app do?"))

    user_message = llm_client.calls[0][1].content
    assert (
        user_message
        == "CONTEXT:\n---\n[README.md]\n## Features\nNotes and an assistant\n---\n\nQUESTION: What can the app do?"
    )
    assert doc_chunks.searches == [([float(len("What can the app do?"))], 4)]


def test_ask_drops_the_pieces_of_documents_that_are_too_far_in_meaning():
    """A far piece is noise: the question goes to the model alone"""
    llm_client = FakeLlmClient()
    doc_chunks = FakeDocChunksRepository(found=[FoundText("docs/x.md", "Far", 0.99)])

    make_service(llm_client, doc_chunks=doc_chunks).ask(AskQuery("What is the capital of France?"))

    assert llm_client.calls[0][1].content == "What is the capital of France?"


@pytest.mark.parametrize(
    ("embedding_client", "doc_chunks"),
    [
        (FakeEmbeddingClient(error=LlmUnavailableError("down")), FakeDocChunksRepository()),
        (FakeEmbeddingClient(), FakeDocChunksRepository(error=SearchError("db down"))),
    ],
)
def test_ask_answers_without_documents_when_their_search_fails(embedding_client, doc_chunks):
    """A failed search is counted, but the question is still answered: the search is a help, not a requirement"""
    llm_client = FakeLlmClient(answer="still an answer")
    metrics = FakeMetrics()

    answer = make_service(llm_client, metrics, embedding_client, doc_chunks).ask(AskQuery("Hi"))

    assert answer == Answer(text="still an answer")
    assert llm_client.calls[0][1].content == "Hi"
    assert "agent.search_errors" in metrics.increments
    assert "agent.questions" in metrics.increments


@pytest.mark.parametrize(
    ("replies", "reason"),
    [
        ([asks_for(call("c", "list_notes", {}))], "steps"),
        ([asks_for(call("c", "list_notes", {})), ChatReply(text="never reached")], "time"),
    ],
)
def test_ask_counts_an_answer_that_was_cut_by_a_limit(monkeypatch, replies, reason):
    """A cut answer is still "answered", so it gets its own counter: it is how a degradation becomes visible"""
    if reason == "time":
        monkeypatch.setattr(agent_service_module, "AGENT_TIME_BUDGET_SECONDS", 0.0)
    metrics = FakeMetrics()

    make_service(FakeLlmClient(replies=replies), metrics).ask(AskQuery("loop"))

    assert "agent.limit_reached" in metrics.increments


def test_ask_does_not_count_a_normal_answer_as_cut():
    """An answer that ended by itself is not a limit"""
    metrics = FakeMetrics()

    make_service(FakeLlmClient(answer="fine"), metrics).ask(AskQuery("Hi"))

    assert "agent.limit_reached" not in metrics.increments


def test_register_metrics_sends_a_zero_for_every_counter_of_the_assistant_including_the_tools():
    """A counter that has not happened yet must exist, so its panel shows zeros"""
    metrics = FakeMetrics()

    make_service(FakeLlmClient(), metrics).register_metrics()

    assert metrics.increments == []
    assert {
        "agent.errors",
        "agent.search_errors",
        "agent.search_fallbacks",
        "agent.tool_errors",
        "agent.limit_reached",
        "agent.tool.unknown",
        "agent.tool.search_notes",
        "agent.tool.propose_note",
    } <= set(metrics.registered)
