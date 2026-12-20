"""Translation at the border: service objects to API schemas. The other direction (schemas to
requests of the service) is done in the handlers themselves, one line per route."""

from app.domain.note import Note
from app.handlers.schemas import AnswerOut, NoteOut
from app.services.models import Answer


def note_to_out(note: Note) -> NoteOut:
    """A note of the service as the API shows it."""
    return NoteOut(id=note.id, text=note.text, created_at=note.created_at)


def answer_to_out(answer: Answer) -> AnswerOut:
    """The answer of the assistant as the API shows it."""
    return AnswerOut(answer=answer.text, proposed_note=answer.proposed_note)
