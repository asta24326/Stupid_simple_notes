from dataclasses import dataclass


@dataclass(frozen=True)
class NoteMatch:
    """A note that the search found for a question, with its distance in meaning (0 is the same, 2 the opposite)."""

    id: int
    text: str
    distance: float
