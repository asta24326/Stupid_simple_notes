from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.config.constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.handlers.mappers import note_to_out
from app.handlers.schemas import BatchDeleteRequest, NoteIn, NoteOut
from app.services.models import (
    CreateNoteCommand,
    DeleteNoteCommand,
    DeleteNotesCommand,
    GetNoteQuery,
    ListNotesQuery,
    UpdateNoteCommand,
)
from app.services.notes_service import NotesService

router = APIRouter(prefix="/api/notes")


def get_notes_service() -> NotesService:
    """Dependency Provider of the service; main.py replaces it with the real one."""
    raise NotImplementedError


NotesServiceDependency = Annotated[NotesService, Depends(get_notes_service)]


@router.get("", response_model=list[NoteOut], status_code=200)
def list_notes(
    service: NotesServiceDependency,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Show one page of notes, newest first."""

    notes = service.list_notes(ListNotesQuery(limit=limit, offset=offset))
    return [note_to_out(note) for note in notes]


@router.get("/{note_id}", response_model=NoteOut, status_code=200)
def get_note(note_id: int, service: NotesServiceDependency):
    """Show one note; 404 if doesn't exist."""
    note = service.get_note(GetNoteQuery(note_id=note_id))
    return note_to_out(note)


@router.post("", response_model=NoteOut, status_code=201)
def create_note(body: NoteIn, service: NotesServiceDependency):
    """Create a note from the request body"""
    note = service.create_note(CreateNoteCommand(text=body.text))
    return note_to_out(note)


@router.put("/{note_id}", response_model=NoteOut, status_code=200)
def update_note(note_id: int, body: NoteIn, service: NotesServiceDependency):
    """Replace the text of a note; 404 if doesn't exist."""
    note = service.update_note(UpdateNoteCommand(note_id=note_id, text=body.text))
    return note_to_out(note)


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: int, service: NotesServiceDependency):
    """Delete a note; 404 if doesn't exist"""
    service.delete_note(DeleteNoteCommand(note_id=note_id))


@router.post("/batch-delete", status_code=204)
def batch_delete_notes(body: BatchDeleteRequest, service: NotesServiceDependency):
    """Delete several notes in one transaction: all or none; 404 if any doesn't exist."""
    service.delete_notes(DeleteNotesCommand(note_ids=body.ids))
