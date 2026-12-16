from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StringConstraints

# Upper limit of ids in one batch request, so one call cannot hold the database too long
MAX_BATCH_SIZE = 100

# Upper limit of a question: a model costs tokens, and a request holds a thread while it waits
MAX_QUESTIONS_LENGTH = 500


class NoteRequest(BaseModel):
    """Body of create and update requests: the text of a note."""

    text: str


class NoteOut(BaseModel):
    """One note as the API shows it to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    created_at: datetime


class NoteIn(BaseModel):
    """Body of create and update requests: the text of a note"""

    text: str


class BatchDeleteRequest(BaseModel):
    """Body of POST /api/notes/batch-delete: ids of the notes to delete in one transaction."""

    ids: list[PositiveInt] = Field(min_length=1, max_length=MAX_BATCH_SIZE)


class AskRequest(BaseModel):
    """Body of POST /api/agent/ask: the question for the assistant."""

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTIONS_LENGTH)]


class AnswerOut(BaseModel):
    """The answer of the assistant."""

    answer: str
