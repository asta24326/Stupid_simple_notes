import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

from app.domain.errors import (
    DatabaseBusyError,
    DatabaseUnreachableError,
    EmptyTextError,
    NoteNotFoundError,
)
from app.handlers.errors import register_error_handlers
from app.handlers.notes_handler import get_notes_service, router
from app.middleware.request_id import request_id_middleware
from app.observability.sentry_setup import init_sentry

# Built from two parts: a traceback shows the source lines around the error,
# and the whole text written in one piece in this file could show up in an event by chance
PRIVATE_TEXT = "private " + "words"


class CollectingTransport(Transport):
    """Takes the place of the network: keeps every event in a list instead of sending it."""

    def __init__(self, events: list[dict]) -> None:
        super().__init__()
        self._events = events

    def capture_envelope(self, envelope) -> None:
        """The SDK hands over an envelope (a packet); the error event is inside it."""
        event = envelope.get_event()
        if event is not None:
            self._events.append(event)


@pytest.fixture
def sent_events(monkeypatch):
    """Start the SDK like the app does, but catch every event in a list instead of sending it."""
    events = []
    real_init = sentry_sdk.init
    transport = CollectingTransport(events)
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: real_init(transport=transport, **options))
    init_sentry("http://key@localhost:9/1", "test", "")
    yield events
    real_init()  # no DSN: the SDK is off again, so other tests are not affected


def build_client(dependency) -> TestClient:
    """A small app with the real error handlers and the request id middleware, and a broken dependency."""
    app = FastAPI()
    register_error_handlers(app)
    app.middleware("http")(request_id_middleware)
    app.dependency_overrides[get_notes_service] = dependency
    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


def raise_unexpected_error() -> None:
    raise RuntimeError("something nobody planned for")


def raise_database_busy() -> None:
    raise DatabaseBusyError("No free database connection")


def raise_database_unreachable() -> None:
    raise DatabaseUnreachableError("Cannot open database connections")


def raise_note_not_found() -> None:
    raise NoteNotFoundError("Note 5 not found")


def raise_empty_text() -> None:
    raise EmptyTextError("Note text must not be empty")


def give_nothing() -> None:
    """A service that is never used: the request fails before the handler runs."""
    return None


def exception_types(event: dict) -> list[str]:
    return [item["type"] for item in event["exception"]["values"]]


def test_an_unexpected_error_is_reported_once_as_an_error(sent_events):
    client = build_client(raise_unexpected_error)

    response = client.get("/api/notes")
    sentry_sdk.flush()

    assert response.status_code == 500
    assert len(sent_events) == 1
    assert sent_events[0]["level"] == "error"
    assert exception_types(sent_events[0])[-1] == "RuntimeError"


def test_a_busy_database_is_reported_once_as_a_warning(sent_events):
    client = build_client(raise_database_busy)

    response = client.get("/api/notes")
    sentry_sdk.flush()

    assert response.status_code == 503
    assert len(sent_events) == 1
    assert sent_events[0]["level"] == "warning"
    assert exception_types(sent_events[0])[-1] == "DatabaseBusyError"


def test_an_unreachable_database_is_reported_once_as_an_error(sent_events):
    client = build_client(raise_database_unreachable)

    response = client.get("/api/notes")
    sentry_sdk.flush()

    assert response.status_code == 503
    assert len(sent_events) == 1
    assert sent_events[0]["level"] == "error"
    assert exception_types(sent_events[0])[-1] == "DatabaseUnreachableError"


def test_busy_and_unreachable_make_two_different_problems(sent_events):
    """The tracker groups by the type of the exception: two types, two cards."""
    build_client(raise_database_busy).get("/api/notes")
    build_client(raise_database_unreachable).get("/api/notes")
    sentry_sdk.flush()

    types = {exception_types(event)[-1] for event in sent_events}
    assert types == {"DatabaseBusyError", "DatabaseUnreachableError"}


@pytest.mark.parametrize(
    ("dependency", "method", "url", "json_body", "expected_status"),
    [
        (raise_note_not_found, "GET", "/api/notes/5", None, 404),
        (raise_empty_text, "POST", "/api/notes", {"text": "x"}, 400),
        (give_nothing, "GET", "/api/notes?limit=abc", None, 422),
    ],
)
def test_client_mistakes_are_not_reported(sent_events, dependency, method, url, json_body, expected_status):
    """404, 400 and 422 are the client's mistakes, not a failure of the service: no card."""
    client = build_client(dependency)

    response = client.request(method, url, json=json_body)
    sentry_sdk.flush()

    assert response.status_code == expected_status
    assert sent_events == []


def test_the_event_carries_the_request_id_as_a_tag(sent_events):
    """The tag links a card in the tracker with the lines of the log."""
    client = build_client(raise_unexpected_error)

    client.get("/api/notes", headers={"X-Request-Id": "demo-1"})
    sentry_sdk.flush()

    assert sent_events[0]["tags"]["request_id"] == "demo-1"


def test_the_note_text_never_reaches_the_event(sent_events):
    """The failing request carries the text of a note: nothing of it may be in the report."""
    client = build_client(raise_unexpected_error)

    client.post("/api/notes", json={"text": PRIVATE_TEXT}, headers={"Authorization": "Bearer secret-token"})
    sentry_sdk.flush()

    assert len(sent_events) == 1
    assert PRIVATE_TEXT not in str(sent_events[0])
    assert "secret-token" not in str(sent_events[0])
