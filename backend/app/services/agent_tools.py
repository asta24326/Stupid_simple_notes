import json
from dataclasses import dataclass

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.config.constants import (
    MAX_NOTE_CHARACTERS_IN_RESULT,
    MAX_NOTE_DISTANCE,
    MAX_NOTES_PER_PAGE,
    MAX_QUESTION_LENGTH,
    MAX_TEXT_LENGTH,
    MAX_TOOL_RESULT_CHARACTERS,
    NOTES_PER_SEARCH,
)
from app.domain.chat import ToolSpec
from app.domain.errors import LlmError, SearchError
from app.repositories.note_embeddings_repository_interface import NoteEmbeddingsRepositoryInterface
from app.repositories.notes_reader_repository_interface import NotesReaderRepositoryInterface

TITLE_LENGTH = 80


@dataclass(frozen=True)
class ToolOutcome:
    """What running one tool gives: the text for the model, and what the loop needs to know besides.
    failed: the tool could not do its job (counted in the metrics); proposed_note: a text that the user may save;
    fallback: the tool used its second line of defence (counted in the metrics)."""

    content: str
    failed: bool = False
    proposed_note: str | None = None
    fallback: bool = False


TOOL_SPECS = [
    ToolSpec(
        name="search_notes",
        description=(
            "Search the notes of the user by meaning. Use it when the user asks to find notes or asks what "
            "the notes say about a topic. Returns the closest notes with their ids and texts."
        ),
        parameters={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "the topic to look for, in a few words"}},
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="get_note",
        description="Read one note by its id (the number). Use it when the user names a note by number.",
        parameters={
            "type": "object",
            "properties": {"note_id": {"type": "integer", "description": "the id of the note"}},
            "required": ["note_id"],
        },
    ),
    ToolSpec(
        name="list_notes",
        description=(
            "List the notes, the newest first: the total number and a page of titles with ids. "
            "Use it for questions like how many notes there are or what notes exist."
        ),
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": f"how many notes, at most {MAX_NOTES_PER_PAGE}"},
                "offset": {"type": "integer", "description": "how many of the newest notes to skip"},
            },
        },
    ),
    ToolSpec(
        name="propose_note",
        description=(
            "Offer the user a new note with this text. Nothing is saved: the user sees the text and a button, "
            "and the note exists only if the user presses it. Use it when the user asks to save or write a note."
        ),
        parameters={
            "type": "object",
            "properties": {"text": {"type": "string", "description": "the full text of the note"}},
            "required": ["text"],
        },
    ),
]


class AgentTools:
    """The tools the model may ask for. The model never touches the database: it asks, and this class decides
    what is run. All of them read, and none of them writes (propose_note only remembers a text for the user)."""

    def __init__(
        self,
        embedding_client: EmbeddingClientInterface,
        note_embeddings: NoteEmbeddingsRepositoryInterface,
        notes_reader: NotesReaderRepositoryInterface,
    ) -> None:
        """Take the search tools and the reader from outside (dependency injection)."""
        self._embedding_client = embedding_client
        self._note_embeddings = note_embeddings
        self._notes_reader = notes_reader

    def specs(self) -> list[ToolSpec]:
        """The tools as the model sees them."""
        return TOOL_SPECS

    def run(self, name: str, arguments: str) -> ToolOutcome:
        """Run one tool. It never raises: a problem becomes an error text that the model can read and react to
        (try another argument, tell the user), so one bad call does not break the whole answer."""
        handlers = {
            "search_notes": self._search_notes,
            "get_note": self._get_note,
            "list_notes": self._list_notes,
            "propose_note": self._propose_note,
        }
        handler = handlers.get(name)
        if handler is None:
            return self._error(f"unknown tool: {name}")
        try:
            parsed = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return self._error("the arguments are not valid JSON")
        if not isinstance(parsed, dict):
            return self._error("the arguments must be a JSON object")
        try:
            return handler(parsed)
        except (LlmError, SearchError):
            return self._error("this tool is not available now, try to answer without it")

    def _search_notes(self, arguments: dict) -> ToolOutcome:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUESTION_LENGTH:
            return self._error(f"query must be a text of 1 to {MAX_QUESTION_LENGTH} characters")
        try:
            embedding = self._embedding_client.embed_query(query.strip())
            matches = self._note_embeddings.search(embedding, NOTES_PER_SEARCH)
        except (LlmError, SearchError):
            # the search by meaning is not available (the embedding model or the vector search failed):
            # a search by words in the database still works, and the model is told which one it got
            return self._search_by_words(query.strip())
        notes = [
            {"id": m.id, "text": m.text[:MAX_NOTE_CHARACTERS_IN_RESULT]}
            for m in matches
            if m.distance <= MAX_NOTE_DISTANCE
        ]
        return self._result({"found": len(notes), "notes": notes})

    def _search_by_words(self, query: str) -> ToolOutcome:
        """The fallback of search_notes. If the database fails here too, run() turns it into an error result."""
        found = self._notes_reader.search_by_words(query, NOTES_PER_SEARCH)
        notes = [{"id": n.id, "text": n.text[:MAX_NOTE_CHARACTERS_IN_RESULT]} for n in found]
        result = {
            "found": len(notes),
            "notes": notes,
            "search": (
                "by words: the search by meaning is not available now, so only notes that contain a word of "
                "the query are found; tell the user that other notes about the topic may exist"
            ),
        }
        return ToolOutcome(content=json.dumps(result, ensure_ascii=False)[:MAX_TOOL_RESULT_CHARACTERS], fallback=True)

    def _get_note(self, arguments: dict) -> ToolOutcome:
        note_id = arguments.get("note_id")
        if not isinstance(note_id, int) or isinstance(note_id, bool):
            return self._error("note_id must be an integer")
        note = self._notes_reader.get_note(note_id)
        if note is None:
            return self._result({"error": f"there is no note with id {note_id}"})
        return self._result({"id": note.id, "text": note.text, "created_at": note.created_at.isoformat()})

    def _list_notes(self, arguments: dict) -> ToolOutcome:
        limit, offset = arguments.get("limit", 10), arguments.get("offset", 0)
        if not isinstance(limit, int) or not isinstance(offset, int) or limit < 1 or offset < 0:
            return self._error("limit must be a positive integer and offset a non-negative one")
        notes = self._notes_reader.list_notes(min(limit, MAX_NOTES_PER_PAGE), offset)
        titles = [{"id": n.id, "title": n.text.split("\n", 1)[0][:TITLE_LENGTH]} for n in notes]
        return self._result({"total": self._notes_reader.count_notes(), "notes": titles})

    def _propose_note(self, arguments: dict) -> ToolOutcome:
        text = arguments.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH:
            return self._error(f"text must be a text of 1 to {MAX_TEXT_LENGTH} characters")
        content = json.dumps({"status": "shown to the user; it is saved only if the user presses the button"})
        return ToolOutcome(content=content, proposed_note=text.strip())

    def _result(self, data: dict) -> ToolOutcome:
        """A result for the model: JSON, cut to the limit, so one tool cannot fill the whole conversation."""
        return ToolOutcome(content=json.dumps(data, ensure_ascii=False)[:MAX_TOOL_RESULT_CHARACTERS])

    def _error(self, message: str) -> ToolOutcome:
        return ToolOutcome(content=json.dumps({"error": message}), failed=True)
