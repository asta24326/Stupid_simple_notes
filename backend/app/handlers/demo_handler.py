from typing import NoReturn

from fastapi import APIRouter

from app.domain.errors import (
    DatabaseBusyError,
    DatabaseUnreachableError,
    LlmTimeoutError,
    LlmUnavailableError,
)
from app.handlers.schemas import FailRequest

router = APIRouter(prefix="/api/demo")


def build_error(kind: str) -> Exception:
    """The error of the given kind: a real error of ours, the same one the real code raises."""
    errors = {
        "unexpected": RuntimeError("Demo: an unexpected error raised on purpose"),
        "database_busy": DatabaseBusyError("Demo: no free database connection"),
        "database_unreachable": DatabaseUnreachableError("Demo: cannot open database connections"),
        "model_timeout": LlmTimeoutError("Demo: the model did not answer in time"),
        "model_unavailable": LlmUnavailableError("Demo: the model cannot answer"),
    }
    return errors[kind]


@router.post("/fail", response_model=None)
def fail_on_purpose(body: FailRequest) -> NoReturn:
    """Raise one error of ours on purpose. The error goes through the same handlers as a real one:
    the answer (500, 503 or 504), the log line, the metric and the report to the error tracker.
    The route exists only when DEMO_ENDPOINTS_ENABLED is true, and Nginx does not pass it to visitors."""
    raise build_error(body.kind)
