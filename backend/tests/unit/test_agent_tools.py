import json
from datetime import datetime

import pytest

from app.config.constants import MAX_NOTES_PER_PAGE, MAX_TOOL_RESULT_CHARACTERS
from app.domain.errors import LlmUnavailableError, SearchError
from app.domain.note import Note
from app.domain.note_match import NoteMatch
from app.services.agent_tools import AgentTools
from tests.fakes import FakeEmbeddingClient, FakeNoteEmbeddingsRepository, FakeNotesReaderRepository

CREATED = datetime(2026, 12, 1, 10, 0)


def make_tools(
    matches: list[NoteMatch] | None = None,
    notes: list[Note] | None = None,
    embedding_client: FakeEmbeddingClient | None = None,
    reader_error: SearchError | None = None,
) -> AgentTools:
    return AgentTools(
        embedding_client or FakeEmbeddingClient(),
        FakeNoteEmbeddingsRepository(found=matches),
        FakeNotesReaderRepository(notes, error=reader_error),
    )


def result_of(outcome) -> dict:
    return json.loads(outcome.content)


def test_the_model_is_offered_the_four_tools_and_none_of_them_writes():
    """The names the model sees; there is no tool that creates, changes or deletes a note"""
    assert [spec.name for spec in make_tools().specs()] == ["search_notes", "get_note", "list_notes", "propose_note"]


def test_search_notes_returns_the_close_notes_and_drops_the_far_ones():
    """A note farther than the limit is noise: the model must not see it"""
    tools = make_tools(
        matches=[NoteMatch(7, "Lisbon trip", 0.4), NoteMatch(9, "A recipe", 0.95)],
    )

    outcome = tools.run("search_notes", '{"query": "travelling"}')

    assert result_of(outcome) == {"found": 1, "notes": [{"id": 7, "text": "Lisbon trip"}]}
    assert not outcome.failed


@pytest.mark.parametrize("arguments", ['{"query": ""}', '{"query": 5}', "{}"])
def test_search_notes_with_a_bad_query_is_an_error_for_the_model(arguments):
    """The model reads the error and can try again"""
    outcome = make_tools().run("search_notes", arguments)

    assert outcome.failed
    assert "query" in result_of(outcome)["error"]


def test_get_note_returns_the_text_of_the_note():
    """A note is read by its id"""
    tools = make_tools(notes=[Note(id=5, text="Gym routine", created_at=CREATED)])

    outcome = tools.run("get_note", '{"note_id": 5}')

    assert result_of(outcome) == {"id": 5, "text": "Gym routine", "created_at": "2026-12-01T10:00:00"}


def test_get_note_of_a_missing_note_says_so_instead_of_failing():
    """A missing note is a normal answer, not a failure of the tool"""
    outcome = make_tools().run("get_note", '{"note_id": 99}')

    assert result_of(outcome) == {"error": "there is no note with id 99"}
    assert not outcome.failed


@pytest.mark.parametrize("arguments", ['{"note_id": "5"}', '{"note_id": true}', "{}"])
def test_get_note_wants_an_integer_id(arguments):
    """A string, a boolean or nothing is not an id"""
    assert make_tools().run("get_note", arguments).failed


def test_list_notes_returns_the_total_and_the_titles_of_the_newest_notes():
    """A title is the first line of a note"""
    notes = [Note(3, "Pasta\n\nBoil water", CREATED), Note(2, "Gym routine", CREATED), Note(1, "Budget", CREATED)]

    outcome = make_tools(notes=notes).run("list_notes", '{"limit": 2}')

    assert result_of(outcome) == {"total": 3, "notes": [{"id": 3, "title": "Pasta"}, {"id": 2, "title": "Gym routine"}]}


def test_list_notes_never_returns_more_than_one_page():
    """A model that asks for a thousand notes gets one page"""
    notes = [Note(i, f"Note {i}", CREATED) for i in range(100, 0, -1)]

    outcome = make_tools(notes=notes).run("list_notes", '{"limit": 1000}')

    assert len(result_of(outcome)["notes"]) == MAX_NOTES_PER_PAGE


def test_propose_note_stores_nothing_and_hands_the_text_to_the_loop():
    """The proposal is only a text for the user; the tool has no way to write"""
    outcome = make_tools().run("propose_note", '{"text": "  Buy flowers on Friday  "}')

    assert outcome.proposed_note == "Buy flowers on Friday"
    assert "only if the user presses the button" in result_of(outcome)["status"]


@pytest.mark.parametrize("arguments", ['{"text": ""}', '{"text": 5}', "{}"])
def test_propose_note_needs_a_text(arguments):
    """No text, no proposal"""
    outcome = make_tools().run("propose_note", arguments)

    assert outcome.failed
    assert outcome.proposed_note is None


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("delete_note", '{"note_id": 1}', "unknown tool: delete_note"),
        ("search_notes", "not json", "the arguments are not valid JSON"),
        ("search_notes", "[1, 2]", "the arguments must be a JSON object"),
    ],
)
def test_an_unknown_tool_and_broken_arguments_are_errors_for_the_model(name, arguments, message):
    """Nothing is run, nothing is raised: the model gets the reason as a result"""
    outcome = make_tools().run(name, arguments)

    assert outcome.failed
    assert result_of(outcome) == {"error": message}


def test_a_failing_embedding_model_is_an_error_for_the_model_not_an_exception():
    """The answer can still be written: the model is told that the tool is not available now"""
    tools = make_tools(embedding_client=FakeEmbeddingClient(error=LlmUnavailableError("down")))

    outcome = tools.run("search_notes", '{"query": "travel"}')

    assert outcome.failed
    assert "not available" in result_of(outcome)["error"]


def test_a_failing_database_is_an_error_for_the_model_not_an_exception():
    """The same for the reader of the notes"""
    outcome = make_tools(reader_error=SearchError("db down")).run("get_note", '{"note_id": 1}')

    assert outcome.failed
    assert "not available" in result_of(outcome)["error"]


def test_a_long_result_is_cut_to_the_limit():
    """One tool cannot fill the whole conversation"""
    notes = [Note(1, "x" * 10000, CREATED)]

    outcome = make_tools(notes=notes).run("get_note", '{"note_id": 1}')

    assert len(outcome.content) == MAX_TOOL_RESULT_CHARACTERS
