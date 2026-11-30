from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

# Upper limit of ids in one batch request, so one call cannot hold the database too long
MAX_BATCH_SIZE = 100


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
