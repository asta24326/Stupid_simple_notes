import json
import logging
from dataclasses import asdict
from datetime import datetime

from app.domain.note import Note
from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.cache.cache_interface import CacheInterface
from app.repositories.cache.invalidation_list import InvalidationList
from app.repositories.notes_repository_interface import NotesRepositoryInterface

logger = logging.getLogger(__name__)

_PAGE_GENERATION_KEY = "notes:v1:page_generation"


# helpers/converters
def _page_key(generation: str, limit: int, offset: int) -> str:
    """Cache key of one page. The generation number invalidates all pages at once."""
    return f"notes:v1:page:gen={generation}:{limit}:{offset}"


def _note_to_dict(note: Note) -> dict:
    """Turn a Note into a plain dict that json can write; created_at becomes an ISO string."""
    data = asdict(note)
    data["created_at"] = note.created_at.isoformat()
    return data


def _note_from_dict(data: dict) -> Note:
    """Build a Note from a dict read from JSON."""
    note = Note(
        id=data["id"],
        text=data["text"],
        created_at=datetime.fromisoformat(data["created_at"]),
    )
    return note


def _note_to_json(note: Note) -> str:
    return json.dumps(_note_to_dict(note))


def _note_from_json(text: str) -> Note:
    return _note_from_dict(json.loads(text))


def _notes_to_json(notes: list[Note]) -> str:
    return json.dumps([_note_to_dict(note) for note in notes])


def _notes_from_json(text: str) -> list[Note]:
    return [_note_from_dict(item) for item in json.loads(text)]


def _generate_note_key(note_id: int) -> str:
    """Generate cache key of one note. 'v1' is the format version: bump it if the stored JSON changes."""
    return f"notes:v1:note:{note_id}"


class CachedNotesRepository(NotesRepositoryInterface):
    """Notes repository that reads through a cache.
    It has the same interface as the database repository, so the service
    does not know the cache exists. It contains no SQL and no Redis calls."""

    def __init__(
        self,
        repository: NotesRepositoryInterface,
        cache: CacheInterface,
        ttl_seconds: int,
        invalidation_list: InvalidationList,
        metrics: MetricsInterface,
    ) -> None:
        """Take the real repository, the cache, the lifetime of an entry
        and the shared list of planned invalidations."""
        self._repository = repository
        self._cache = cache
        self._ttl_seconds = ttl_seconds
        self._invalidation_list = invalidation_list
        self._metrics = metrics

    def list_notes(self, limit: int, offset: int) -> list[Note]:
        """Return a page of notes from the cache; on a miss read it from the real repository and cache it."""

        # get current generation stored in cache
        generation = self._cache.get(_PAGE_GENERATION_KEY)
        if generation is None:
            generation = "0"

        # generating key with current generation and check if it's stored in cache
        page_key = _page_key(generation, limit, offset)  # notes:v1:0:50:0

        # look if it's already in cache
        cached = self._cache.get(page_key)
        if cached is not None:
            try:
                notes = _notes_from_json(cached)
                self._metrics.increment("cache.hit")
                return notes
            except (ValueError, KeyError, TypeError):
                logger.warning("Cache entry %s is damaged, reading from the database", page_key)

        # if not in cache - go to real repository and cache after
        self._metrics.increment("cache.miss")
        notes = self._repository.list_notes(limit, offset)
        self._cache.set(page_key, _notes_to_json(notes), self._ttl_seconds)
        return notes

    def get_note(self, note_id: int) -> Note | None:
        """Return the note from the cache; on a miss read it from the real repository and cache it."""
        key = _generate_note_key(note_id)

        cached = self._cache.get(key)
        if cached is not None:
            try:
                note = _note_from_json(cached)
                self._metrics.increment("cache.hit")
                return note
            except (ValueError, KeyError, TypeError):
                logger.warning("Cache entry %s is damaged, reading from the database", key)

        self._metrics.increment("cache.miss")
        note = self._repository.get_note(note_id)
        if note is not None:
            self._cache.set(key, _note_to_json(note), self._ttl_seconds)
        return note

    def create_note(self, text: str) -> Note:
        """Create the note in the real repository; plan to invalidate the stored cached "pages" after the commit."""
        note = self._repository.create_note(text)
        self._invalidation_list.increment_counter(_PAGE_GENERATION_KEY)
        return note

    def update_note(self, note_id: int, text: str) -> Note | None:
        """Update the note in the real repository; plan to remove its entry
        and invalidate the pages after the commit."""
        note = self._repository.update_note(note_id, text)
        if note is not None:
            self._invalidation_list.delete_key(_generate_note_key(note_id))
            self._invalidation_list.increment_counter(_PAGE_GENERATION_KEY)
        return note

    def delete_note(self, note_id: int) -> bool:
        """Delete the note in the real repository; plan to remove it's
        entry and invalidate the pages after the commit."""
        deleted = self._repository.delete_note(note_id)
        if deleted:
            self._invalidation_list.delete_key(_generate_note_key(note_id))
            self._invalidation_list.increment_counter(_PAGE_GENERATION_KEY)
        return deleted

    def delete_notes(self, note_ids: list[int]) -> list[int]:
        """Delete several notes in the real repository; plan to remove their entries and invalidate the pages."""
        deleted_ids = self._repository.delete_notes(note_ids)
        for note_id in deleted_ids:
            self._invalidation_list.delete_key(_generate_note_key(note_id))
        if deleted_ids:  # not empty list, != []
            self._invalidation_list.increment_counter(_PAGE_GENERATION_KEY)
        return deleted_ids
