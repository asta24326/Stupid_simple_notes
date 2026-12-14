class NoteError(Exception):
    """Base class for all domain errors of the notes application."""


class EmptyTextError(NoteError):
    """Raised when the note text is an empty string."""


class TextTooLongError(NoteError):
    """Raised when the note text is longer than the allowed maximum."""


class NoteNotFoundError(NoteError):
    """Raised when a note with the requested id does not exist."""


class DatabaseBusyError(NoteError):
    """Raised when no database connection became free in time."""


class DatabaseUnreachableError(NoteError):
    """Raised when the pool cannot open connections: the database does not answer."""
