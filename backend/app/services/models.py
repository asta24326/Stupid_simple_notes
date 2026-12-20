from dataclasses import dataclass

from app.config.constants import DEFAULT_PAGE_SIZE


@dataclass(frozen=True)
class GetNoteQuery:
    """Request to read one note."""

    note_id: int


@dataclass(frozen=True)
class ListNotesQuery:
    """Request to read one page of notes."""

    limit: int = DEFAULT_PAGE_SIZE
    offset: int = 0


@dataclass(frozen=True)
class CreateNoteCommand:
    """Request to create a note."""

    text: str


@dataclass(frozen=True)
class UpdateNoteCommand:
    """Request to replace the text of a note."""

    note_id: int
    text: str


@dataclass(frozen=True)
class DeleteNoteCommand:
    """Request to delete one note."""

    note_id: int


@dataclass(frozen=True)
class DeleteNotesCommand:
    """Request to delete several notes in one transaction."""

    note_ids: list[int]


@dataclass(frozen=True)
class AskQuery:
    """Request to ask the assistant a question."""

    question: str


@dataclass(frozen=True)
class Answer:
    """The answer of the assistant. proposed_note: a text of a note that the assistant offers to save;
    nothing is stored until the user confirms it."""

    text: str
    proposed_note: str | None = None
