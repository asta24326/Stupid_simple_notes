import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.errors import DatabaseBusyError
from app.handlers.errors import register_error_handlers
from app.handlers.notes_handler import get_notes_service, router


def raise_database_busy() -> None:
    """Fake dependency: the pool gave no connection in time."""
    raise DatabaseBusyError("No free database connection")


def test_database_busy_error_gives_503_in_the_usual_error_format():
    """No free connection: 503 and a short message, without technical details."""
    app = FastAPI()
    register_error_handlers(app)
    app.dependency_overrides[get_notes_service] = raise_database_busy
    app.include_router(router)
    test_client = TestClient(app)

    response = test_client.get("/api/notes")

    assert response.status_code == 503
    assert response.json() == {"detail": "Service is busy, try again later"}


def test_database_busy_error_is_logged_as_one_warning(caplog):
    """The overload is expected, so it is a WARNING (not an ERROR with a traceback)."""
    app = FastAPI()
    register_error_handlers(app)
    app.dependency_overrides[get_notes_service] = raise_database_busy
    app.include_router(router)
    test_client = TestClient(app)

    with caplog.at_level(logging.INFO):
        test_client.get("/api/notes")

    handler_records = [record for record in caplog.records if record.name == "app.handlers.errors"]
    assert len(handler_records) == 1
    assert handler_records[0].levelno == logging.WARNING
