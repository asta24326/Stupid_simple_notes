from contextlib import contextmanager
from datetime import datetime

from app.clients.llm.llm_client_interface import LlmClientInterface
from app.domain.errors import LlmError
from app.domain.note import Note
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.abstract_unit_of_work import AbstractUnitOfWork
from app.repositories.cache.cache_interface import CacheInterface
from app.repositories.notes_repository_interface import NotesRepositoryInterface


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
        self.timings: dict[str, float] = {}
        self.gauges: dict[str, float] = {}

    def increment(self, name: str, count: int = 1) -> None:
        # a zero only registers the name: it is not an event, so it is not remembered
        if count:
            self.increments.append(name)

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
    """A model for tests: no network, a prepared answer, remembers every question."""

    def __init__(self, answer: str = "fake answer", error: LlmError | None = None) -> None:
        """Answer with the given text, or raise the given error if one is passed."""
        self.questions: list[str] = []
        self._answer = answer
        self._error = error

    def ask_llm(self, question: str) -> str:
        """Remember the question, then raise the prepared error or return the prepared answer."""
        self.questions.append(question)
        if self._error is not None:
            raise self._error
        return self._answer
