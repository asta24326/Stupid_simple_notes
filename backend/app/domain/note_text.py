from dataclasses import dataclass


@dataclass(frozen=True)
class NoteText:
    """The id and the text of a note: all that the embedding of a note needs."""

    id: int
    text: str
