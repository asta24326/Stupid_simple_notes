from contextlib import contextmanager
from datetime import datetime

from app.clients.llm.embedding_client_interface import EmbeddingClientInterface
from app.clients.llm.llm_client_interface import LlmClientInterface
from app.domain.chat import ChatMessage, ChatReply, ToolSpec
from app.domain.errors import LlmError, SearchError
from app.domain.found_text import FoundText
from app.domain.note import Note
from app.domain.note_match import NoteMatch
from app.domain.note_text import NoteText
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.abstract_unit_of_work import AbstractUnitOfWork
from app.repositories.cache.cache_interface import CacheInterface
from app.repositories.doc_chunks_repository_interface import DocChunksRepositoryInterface
from app.repositories.note_embeddings_repository_interface import NoteEmbeddingsRepositoryInterface
from app.repositories.notes_reader_repository_interface import NotesReaderRepositoryInterface
from app.repositories.notes_repository_interface import NotesRepositoryInterface
from app.repositories.notes_seed_repository_interface import NotesSeedRepositoryInterface


class FakeNotesRepository(NotesRepositoryInterface):
    """In-memory repository for tests: same contract as the real one, but with no database"""

    def __init__(self) -> None:
        """Start with an empty store and ids from 1, like a fresh table"""
        self._notes: list[Note] = []
        self._next_id = 1
        self.get_note_call = 0
        self.list_notes_call = 0

    def list_notes(self, limit: int, offset: int) -> list[Note]:
        """Return all notes, newest first (a copy, so tests cannot corrupt the store). list() - creates a new list"""
        self.list_notes_call += 1
        newest_first = list(reversed(self._notes))
        return newest_first[offset : offset + limit]

    def get_note(self, note_id: int) -> Note:
        """Return one stored note; None if there is no such note"""
        self.get_note_call += 1
        for note in self._notes:
            if note.id == note_id:
                return note
        return None

    def create_note(self, text: str) -> Note:
        """Store a Note and hand out the id and timestamp, as real db would"""
        new_note = Note(id=self._next_id, text=text, created_at=datetime.now())
        self._next_id += 1
        self._notes.append(new_note)
        return new_note

    def update_note(self, note_id: int, text: str) -> Note | None:
        """Change the text of a stored note; None if there is no such note"""
        for note in self._notes:
            if note.id == note_id:
                note.text = text
                return note
        return None

    def delete_note(self, note_id: int) -> bool:
        """Remove stored note; False if note wasn't found"""
        for note in self._notes:
            if note.id == note_id:
                self._notes.remove(note)
                return True

        return False

    def delete_notes(self, note_ids: list[int]) -> list[int]:
        """Remove the stored notes with these ids; return the ids that were really remove."""
        deleted_ids = []
        # Loop over a copy; removing from a list while looping over it skips elements
        for note in self._notes[:]:
            if note.id in note_ids:
                self._notes.remove(note)
                deleted_ids.append(note.id)
        return deleted_ids


class FakeUnitOfWork(AbstractUnitOfWork):
    """Counts commits and rollbacks, so tests can check them without a database."""

    def __init__(self, commit_error: Exception | None = None) -> None:
        """Start with nothing committed and nothing rolled back. commit_error makes commit() fail."""
        self.commits = 0
        self.rollbacks = 0
        self._commit_error = commit_error

    def commit(self) -> None:
        """Remember that the block was committed, or fail the way a broken database would"""
        if self._commit_error is not None:
            raise self._commit_error
        self.commits += 1

    def rollback(self) -> None:
        """Remember that the block was rolled back"""
        self.rollbacks += 1


class FakeRedisCache(CacheInterface):
    """In-memory cache for tests: same contract as Redis, but a plain dict with no expiration time."""

    def __init__(self) -> None:
        """Start empty, like a real Redis cache."""
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        """Return the note stored string, or None if key is missing."""
        return self._data.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Adds key and value to memory. The lifetime is ignored: test check logic, not Redis clock."""
        self._data[key] = value

    def delete(self, *keys: str) -> None:
        """Remove the keys; missing keys are ignored, as in Redis."""
        for key in keys:
            self._data.pop(key, None)

    def increment(self, key: str) -> int:
        """Add 1 to the number under the key (a missing key counts as 0) and return it."""
        new_value = int(self._data.get(key, "0")) + 1
        self._data[key] = str(new_value)
        return new_value


class FakeConnection:
    """A database connection that only writes its calls into a shared list."""

    def __init__(self, events: list[str]) -> None:
        self._events = events

    def rollback(self) -> None:
        """Remember that the transaction was rolled back."""
        self._events.append("rollback")


class FakeConnectionPool:
    """A pool that gives one fixed connection, or raises a given error instead.
    It has no parent class: it only needs the four members the code uses."""

    def __init__(
        self,
        events: list[str],
        connection: FakeConnection | None = None,
        error: Exception | None = None,
        pool_size: int = 10,
        max_size: int = 10,
    ) -> None:
        self._events = events
        self._connection = connection
        self._error = error
        self._pool_size = pool_size
        self.max_size = max_size
        self.returned: list[FakeConnection] = []

    def getconn(self) -> FakeConnection:
        """Raise the given error, or give the fixed connection."""
        if self._error is not None:
            raise self._error
        return self._connection

    def putconn(self, connection: FakeConnection) -> None:
        """Remember that the connection came back to the pool."""
        self._events.append("putconn")
        self.returned.append(connection)

    def get_stats(self) -> dict[str, int]:
        """Report how many connections the pool holds, like the real pool does."""
        return {"pool_size": self._pool_size}


class FakeMetrics(MetricsInterface):
    """Remembers every metric instead of sending it, so tests can check what was reported."""

    def __init__(self) -> None:
        """Start with nothing reported."""
        self.increments: list[str] = []
        self.registered: list[str] = []
        self.timings: dict[str, float] = {}
        self.gauges: dict[str, float] = {}

    def increment(self, name: str, count: int = 1) -> None:
        # a zero only registers the name: it is not an event, so it is not in increments
        if count:
            self.increments.append(name)
        else:
            self.registered.append(name)

    def timing(self, name: str, milliseconds: float) -> None:
        self.timings[name] = milliseconds

    def gauge(self, name: str, value: float) -> None:
        self.gauges[name] = value


class FakeCountConnection:
    """A connection that answers every query with one row holding a fixed number."""

    def __init__(self, count: int) -> None:
        self._count = count
        self.queries: list[str] = []

    def execute(self, query: str) -> "FakeCountConnection":
        """Remember the query; the connection itself plays the cursor."""
        self.queries.append(query)
        return self

    def fetchone(self) -> tuple[int]:
        """Return the fixed number as a row of one column."""
        return (self._count,)


class FakePoolForCounting:
    """A pool for the notes counter: it lends a FakeCountConnection, or fails like a busy database.
    It writes open, connection and close into one list, so a test sees the order."""

    def __init__(self, count: int = 0, error: Exception | None = None) -> None:
        self.events: list[str] = []
        self._count = count
        self._error = error

    def open(self) -> None:
        self.events.append("open")

    def close(self) -> None:
        self.events.append("close")

    @contextmanager
    def connection(self):
        """Raise the given error, or lend a connection for the length of the with block."""
        self.events.append("connection")
        if self._error is not None:
            raise self._error
        yield FakeCountConnection(self._count)


class FakeLlmClient(LlmClientInterface):
    """A model for tests: no network. It answers with prepared replies one after another (the last one repeats),
    or with a text, and remembers every conversation it was given."""

    def __init__(
        self,
        answer: str = "fake answer",
        error: LlmError | None = None,
        replies: list[ChatReply] | None = None,
    ) -> None:
        """answer: the text of every reply; replies: a script of replies instead; error: raised by every call."""
        self.calls: list[list[ChatMessage]] = []
        self._replies = replies or [ChatReply(text=answer)]
        self._error = error

    @property
    def questions(self) -> list[str]:
        """The text of the question of every call, without the pieces of context (what the user asked)."""
        return [self._question_of(messages) for messages in self.calls]

    @staticmethod
    def _question_of(messages: list[ChatMessage]) -> str:
        content = next(message.content for message in messages if message.role == "user")
        return content.split("QUESTION: ", 1)[-1]

    def chat(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> ChatReply:
        """Remember the conversation, then raise the prepared error or return the next prepared reply."""
        self.calls.append(list(messages))
        if self._error is not None:
            raise self._error
        return self._replies[min(len(self.calls) - 1, len(self._replies) - 1)]


class FakeEmbeddingClient(EmbeddingClientInterface):
    """An embedding model for tests: no network. The vector of a text is [its length]: easy to check."""

    def __init__(self, error: LlmError | None = None) -> None:
        """Raise the given error on every call if one is passed."""
        self.documents_calls: list[list[str]] = []
        self.queries: list[str] = []
        self._error = error

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Remember the call, then raise the prepared error or return one vector per text."""
        self.documents_calls.append(list(texts))
        if self._error is not None:
            raise self._error
        return [[float(len(text))] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Remember the question, then raise the prepared error or return its vector."""
        self.queries.append(text)
        if self._error is not None:
            raise self._error
        return [float(len(text))]


class FakeDocChunksRepository(DocChunksRepositoryInterface):
    """Pieces of documents in a dictionary instead of a database."""

    def __init__(self, found: list[FoundText] | None = None, error: SearchError | None = None) -> None:
        """found: what every search returns; error: raised by every search if one is passed."""
        self.chunks: dict[tuple[str, int], tuple[str, str]] = {}  # (source, position) -> (content, hash)
        self.searches: list[tuple[list[float], int]] = []
        self._found = found or []
        self._error = error

    def get_hashes(self, source: str) -> dict[int, str]:
        """Hashes of the stored pieces of the document."""
        return {position: hash_ for (stored, position), (_, hash_) in self.chunks.items() if stored == source}

    def save_chunk(self, source: str, position: int, content: str, content_hash: str, embedding: list[float]) -> None:
        """Store (or replace) one piece."""
        self.chunks[(source, position)] = (content, content_hash)

    def delete_chunks_from(self, source: str, first_position: int) -> None:
        """Forget the pieces of the document from this position on."""
        for key in [key for key in self.chunks if key[0] == source and key[1] >= first_position]:
            del self.chunks[key]

    def delete_sources_except(self, sources: list[str]) -> None:
        """Forget the pieces of all other documents."""
        for key in [key for key in self.chunks if key[0] not in sources]:
            del self.chunks[key]

    def search(self, embedding: list[float], limit: int) -> list[FoundText]:
        """Remember the search, then raise the prepared error or return the prepared pieces."""
        self.searches.append((embedding, limit))
        if self._error is not None:
            raise self._error
        return self._found[:limit]


class FakeNoteEmbeddingsRepository(NoteEmbeddingsRepositoryInterface):
    """Notes waiting for embeddings, and the saved ones, in memory."""

    def __init__(
        self,
        pending: list[NoteText] | None = None,
        found: list[NoteMatch] | None = None,
        error: SearchError | None = None,
    ) -> None:
        """pending: notes without an embedding; found: what every search returns; error: raised by every search."""
        self.pending = list(pending or [])
        self.saved: dict[int, list[float]] = {}
        self.searches: list[tuple[list[float], int]] = []
        self.changed_meanwhile: set[int] = set()
        self._found = found or []
        self._error = error

    def list_pending(self, limit: int) -> list[NoteText]:
        """The first waiting notes."""
        return self.pending[:limit]

    def save_embedding(self, note_id: int, text: str, embedding: list[float]) -> bool:
        """Save the embedding and take the note out of the waiting list, unless it was changed meanwhile."""
        if note_id in self.changed_meanwhile:
            return False
        self.saved[note_id] = embedding
        self.pending = [note for note in self.pending if note.id != note_id]
        return True

    def search(self, embedding: list[float], limit: int) -> list[NoteMatch]:
        """Remember the search, then raise the prepared error or return the prepared notes."""
        self.searches.append((embedding, limit))
        if self._error is not None:
            raise self._error
        return self._found[:limit]


class FakeNotesReaderRepository(NotesReaderRepositoryInterface):
    """Read-only view of notes kept in a list."""

    def __init__(self, notes: list[Note] | None = None, error: SearchError | None = None) -> None:
        """notes: the alive notes, the newest first; error: raised by every call if one is passed."""
        self._notes = notes or []
        self._error = error

    def get_note(self, note_id: int) -> Note | None:
        """The note with this id, or None."""
        self._check()
        return next((note for note in self._notes if note.id == note_id), None)

    def list_notes(self, limit: int, offset: int) -> list[Note]:
        """A page of the notes."""
        self._check()
        return self._notes[offset : offset + limit]

    def search_by_words(self, query: str, limit: int) -> list[Note]:
        """Notes that contain a word of the query (a plain substring test, enough for the tests)."""
        self._check()
        words = [word for word in query.lower().split() if word]
        return [note for note in self._notes if any(word in note.text.lower() for word in words)][:limit]

    def count_notes(self) -> int:
        """How many notes there are."""
        self._check()
        return len(self._notes)

    def _check(self) -> None:
        if self._error is not None:
            raise self._error


class FakeNotesSeedRepository(NotesSeedRepositoryInterface):
    """The notes table for the seeder, in a list."""

    def __init__(self, existing: int = 0) -> None:
        """existing: how many rows the table already has."""
        self._existing = existing
        self.inserted: list[tuple[str, datetime]] = []

    def has_notes(self) -> bool:
        """True if there were rows or the seeder inserted some."""
        return self._existing > 0 or bool(self.inserted)

    def insert_notes(self, notes: list[tuple[str, datetime]]) -> int:
        """Remember the notes in the order they came."""
        self.inserted.extend(notes)
        return len(notes)
