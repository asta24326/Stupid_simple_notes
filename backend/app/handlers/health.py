from typing import Annotated

from fastapi import APIRouter, Depends

from app.handlers.errors import build_error_response

router = APIRouter(prefix="/api/health")


def check_database() -> bool:
    """Dependency provider of the database check; main.py replaces it with the real one."""
    raise NotImplementedError


DatabaseCheckDependency = Annotated[bool, Depends(check_database)]
# Type alias: the handler asks for a bool,
# FastAPI gets it be calling check_database


@router.get("", status_code=200, responses={503: {"description": "Database is unavailable"}})
def health(database_is_up: DatabaseCheckDependency):
    """200 when the database answers, 503 when it does not."""
    if not database_is_up:
        return build_error_response(503, "Database is unavailable")
    return {"status": "ok"}
