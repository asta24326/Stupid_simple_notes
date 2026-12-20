from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PositiveInt, StringConstraints

from app.config.constants import MAX_BATCH_SIZE, MAX_QUESTION_LENGTH


class NoteRequest(BaseModel):
    """Body of create and update requests: the text of a note."""

    text: str


class NoteOut(BaseModel):
    """One note as the API shows it to clients."""

    id: int
    text: str
    created_at: datetime


class NoteIn(BaseModel):
    """Body of create and update requests: the text of a note"""

    text: str


class BatchDeleteRequest(BaseModel):
    """Body of POST /api/notes/batch-delete: ids of the notes to delete in one transaction."""

    ids: list[PositiveInt] = Field(min_length=1, max_length=MAX_BATCH_SIZE)


class FailRequest(BaseModel):
    """Body of POST /api/demo/fail: which error to raise on purpose."""

    kind: Literal["unexpected", "database_busy", "database_unreachable", "model_timeout", "model_unavailable"]


class AskRequest(BaseModel):
    """Body of POST /api/agent/ask: the question for the assistant."""

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH)]


class AnswerOut(BaseModel):
    """The answer of the assistant. proposed_note is set when the assistant offers to save a note:
    the browser shows it with a button and creates the note (POST /api/notes) only if the user presses it."""

    answer: str
    proposed_note: str | None = None
