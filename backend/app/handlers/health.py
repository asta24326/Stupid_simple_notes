from typing import Annotated

from fastapi import APIRouter, Depends

from app.handlers.errors import error_response

router = APIRouter(prefix="/api/health")


def check_database() -> bool:
    """Dependency provider of the database check; main.py replaces it with the real one."""
    raise NotImplementedError


DatabaseCheckDependency = Annotated[bool, Depends(check_database)]
# Type alias: the handler asks for a bool,
# FastAPI gets it be calling check_database


@router.get("")
def health(database_is_up: DatabaseCheckDependency):
    """200 when the database answers, 503 when it does not."""
    if not database_is_up:
        return error_response(503, "Database is unavailable")
    return {"status": "ok"}
