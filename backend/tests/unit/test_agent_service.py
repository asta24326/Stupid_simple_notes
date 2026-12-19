import logging

import pytest

from app.domain.errors import LlmTimeoutError, LlmUnavailableError, SearchError
from app.domain.found_text import FoundText
from app.domain.notes_overview import NotesOverview
from app.services.agent_service import AgentService
from app.services.models import Answer, AskQuery
from tests.fakes import (
    FakeDocChunksRepository,
    FakeEmbeddingClient,
    FakeLlmClient,
    FakeMetrics,
    FakeNoteEmbeddingsRepository,
    FakeNotesOverviewRepository,
)


def make_service(
    llm_client: FakeLlmClient,
    metrics: FakeMetrics,
    embedding_client: FakeEmbeddingClient | None = None,
    doc_chunks: FakeDocChunksRepository | None = None,
    note_embeddings: FakeNoteEmbeddingsRepository | None = None,
    notes_overview: FakeNotesOverviewRepository | None = None,
) -> AgentService:
    """Build a service on fakes; without special fakes the search finds nothing."""
    return AgentService(
        llm_client,
        metrics,
        embedding_client or FakeEmbeddingClient(),
        doc_chunks or FakeDocChunksRepository(),
        note_embeddings or FakeNoteEmbeddingsRepository(),
        notes_overview or FakeNotesOverviewRepository(),
    )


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


def test_ask_gives_the_found_pieces_of_documents_to_the_model_as_context():
    """The question is embedded, the closest pieces are searched, and the model gets them with their source"""
    llm_client = FakeLlmClient()
    found = [FoundText(source="README.md", content="## Features\nNotes and an assistant")]
    doc_chunks = FakeDocChunksRepository(found=found)
    service = make_service(llm_client, FakeMetrics(), doc_chunks=doc_chunks)

    service.ask(AskQuery("What can the app do?"))

    assert llm_client.contexts == [["[README.md]\n## Features\nNotes and an assistant"]]
    assert doc_chunks.searches == [([float(len("What can the app do?"))], 4)]


def test_ask_gives_the_close_notes_to_the_model_with_their_ids():
    """A note is marked "note #id", so the model can name it"""
    llm_client = FakeLlmClient()
    notes = FakeNoteEmbeddingsRepository(found=[FoundText(source="note #7", content="Lisbon trip", distance=0.4)])
    service = make_service(llm_client, FakeMetrics(), note_embeddings=notes)

    service.ask(AskQuery("find notes about travelling"))

    assert llm_client.contexts == [["[note #7]\nLisbon trip"]]
    assert notes.searches[0][1] == 4


def test_ask_drops_the_pieces_that_are_too_far_in_meaning():
    """A far piece is noise: without the limit, a question about the project would bring a recipe"""
    llm_client = FakeLlmClient()
    far = FoundText(source="note #1", content="A recipe", distance=0.95)
    close = FoundText(source="README.md", content="About the app", distance=0.3)
    service = make_service(
        llm_client,
        FakeMetrics(),
        doc_chunks=FakeDocChunksRepository(found=[close, FoundText("docs/x.md", "Far doc", 0.99)]),
        note_embeddings=FakeNoteEmbeddingsRepository(found=[far]),
    )

    service.ask(AskQuery("What is this app?"))

    assert llm_client.contexts == [["[README.md]\nAbout the app"]]


def test_ask_cuts_a_long_note_in_the_context():
    """One long note must not fill the whole context"""
    llm_client = FakeLlmClient()
    long_note = FoundText(source="note #2", content="x" * 5000, distance=0.2)
    service = make_service(llm_client, FakeMetrics(), note_embeddings=FakeNoteEmbeddingsRepository(found=[long_note]))

    service.ask(AskQuery("anything"))

    assert len(llm_client.contexts[0][0]) == len("[note #2]\n") + 1500


@pytest.mark.parametrize(
    "broken",
    ["embedding", "documents", "notes"],
)
def test_ask_answers_when_a_part_of_the_search_fails(broken):
    """A failed search is counted, but the question is still answered: the search is a help, not a requirement"""
    llm_client = FakeLlmClient(answer="still an answer")
    metrics = FakeMetrics()
    good = FoundText(source="README.md", content="About the app", distance=0.2)
    embedding_client = FakeEmbeddingClient(error=LlmUnavailableError("down") if broken == "embedding" else None)
    doc_chunks = FakeDocChunksRepository(found=[good], error=SearchError("db down") if broken == "documents" else None)
    notes = FakeNoteEmbeddingsRepository(error=SearchError("db down") if broken == "notes" else None)
    service = make_service(llm_client, metrics, embedding_client, doc_chunks, notes)

    answer = service.ask(AskQuery("Hi"))

    assert answer == Answer(text="still an answer")
    assert "agent.search_errors" in metrics.increments
    assert "agent.questions" in metrics.increments
    # what could still be found is used: only the broken part is missing
    expected = [[]] if broken in ("embedding", "documents") else [["[README.md]\nAbout the app"]]
    assert llm_client.contexts == expected


def test_ask_gives_the_overview_of_the_notes_even_when_the_search_finds_nothing():
    """ "What notes do I have?" is close in meaning to no note: the overview is what lets the model answer it"""
    llm_client = FakeLlmClient()
    overview = FakeNotesOverviewRepository(NotesOverview(total=25, latest=[(25, "Ideas"), (24, "Shopping list")]))
    service = make_service(llm_client, FakeMetrics(), notes_overview=overview)

    service.ask(AskQuery("what do you know about my notes?"))

    assert llm_client.contexts == [
        ["[notes overview]\n25 notes in total. The latest ones (id: title):\n#25: Ideas\n#24: Shopping list"]
    ]


def test_ask_still_answers_when_the_overview_fails():
    """A failed overview is counted like any failed search; the search itself still runs"""
    llm_client = FakeLlmClient()
    metrics = FakeMetrics()
    found = FoundText(source="note #3", content="Lisbon trip", distance=0.4)
    service = make_service(
        llm_client,
        metrics,
        note_embeddings=FakeNoteEmbeddingsRepository(found=[found]),
        notes_overview=FakeNotesOverviewRepository(error=SearchError("db down")),
    )

    service.ask(AskQuery("travel"))

    assert llm_client.contexts == [["[note #3]\nLisbon trip"]]
    assert "agent.search_errors" in metrics.increments
