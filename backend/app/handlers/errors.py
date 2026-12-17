import logging

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.errors import (
    DatabaseBusyError,
    DatabaseUnreachableError,
    EmptyTextError,
    LlmTimeoutError,
    LlmUnavailableError,
    NoteNotFoundError,
    TextTooLongError,
)

logger: logging.Logger = logging.getLogger(__name__)


def build_error_response(status_code: int, message: str) -> JSONResponse:
    """Build an error body in FastAPI standard: {"detail": "..."}."""
    return JSONResponse(status_code=status_code, content={"detail": message})


def handle_bad_text(request: Request, error: Exception) -> JSONResponse:
    """The text of a note is not acceptable: 400."""
    logger.warning("Rejected note text: %s", error)
    return build_error_response(400, str(error))


def handle_not_found(request: Request, error: Exception) -> JSONResponse:
    """The requested note does not exist: 404."""
    logger.warning("Note not found: %s", error)
    return build_error_response(404, str(error))


def handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    """FastAPI rejected the request data (wrong type, limit/offset out of range): 422."""
    # The signature must accept Exception (what add_exception_handler expects);
    # isinstance narrows the type, so error.errors() is allowed
    if isinstance(error, RequestValidationError):
        # Log only where (loc) and what (type) is wrong; never "input", it holds the user's data
        problems = [(item["loc"], item["type"]) for item in error.errors()]
        logger.warning("Invalid request data: %s", problems)
    return build_error_response(422, "Invalid request data")


def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Anything we did not plan for: log it once with the traceback, answer 500 without details for the client."""
    logger.error("Unhandled error", exc_info=error)
    sentry_sdk.capture_exception(error)
    return build_error_response(500, "Internal server error")


def handle_database_busy(request: Request, error: Exception) -> JSONResponse:
    """No free database connection in time: 503, the client may retry later."""
    logger.warning("Database is busy: %s (cause: %s)", error, error.__cause__)
    with sentry_sdk.new_scope() as scope:
        scope.level = "warning"
        sentry_sdk.capture_exception(error)
    return build_error_response(503, "Service is busy, try again later")


def handle_database_unreachable(request: Request, error: Exception) -> JSONResponse:
    """The pool cannot open new connections, the database does not answer: 503, the client may retry later."""
    logger.error("Database is unreachable: %s (cause: %s)", error, error.__cause__)
    sentry_sdk.capture_exception(error)
    return build_error_response(503, "Service is temporarily unavailable, try again later")


def handle_llm_unavailable(request: Request, error: Exception) -> JSONResponse:
    """The model cannot answer (provider down, wrong key, limit used up): 503, the client may retry later."""
    # Never log the question or the answer: only our message and the type of the library error
    logger.error("The model is unavailable: %s (cause: %r)", error, error.__cause__)
    sentry_sdk.capture_exception(error)
    return build_error_response(503, "The assistant is temporarily unavailable, try again later")


def handle_llm_timeout(request: Request, error: Exception) -> JSONResponse:
    """The model did not answer in time: 504, the client may retry later."""
    logger.warning("The model did not answer in time: %s (cause: %r)", error, error.__cause__)
    with sentry_sdk.new_scope() as scope:
        scope.level = "warning"
        sentry_sdk.capture_exception(error)
    return build_error_response(504, "The assistant did not answer in time, try again later")


def register_error_handlers(app: FastAPI) -> None:
    """Tell the application which exception becomes which response."""
    app.add_exception_handler(EmptyTextError, handle_bad_text)
    app.add_exception_handler(TextTooLongError, handle_bad_text)
    app.add_exception_handler(NoteNotFoundError, handle_not_found)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(DatabaseBusyError, handle_database_busy)
    app.add_exception_handler(DatabaseUnreachableError, handle_database_unreachable)
    app.add_exception_handler(LlmUnavailableError, handle_llm_unavailable)
    app.add_exception_handler(LlmTimeoutError, handle_llm_timeout)
    app.add_exception_handler(Exception, handle_unexpected_error)
