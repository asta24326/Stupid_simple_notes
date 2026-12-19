from dataclasses import dataclass


@dataclass(frozen=True)
class NotesOverview:
    """A short picture of all notes: how many there are and the titles (first lines) of the latest ones.
    The assistant gets it with every question, so it can answer "what notes do I have?", which no search can."""

    total: int
    latest: list[tuple[int, str]]  # (id, title), the newest first
