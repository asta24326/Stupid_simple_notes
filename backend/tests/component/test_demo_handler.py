import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.handlers.demo_handler import router
from app.handlers.errors import register_error_handlers


def make_test_client() -> TestClient:
    """An app with only the demo route and the real error handlers; the errors must not be re-raised to the test."""
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(router)
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("kind", "status", "detail"),
    [
        ("unexpected", 500, "Internal server error"),
        ("database_busy", 503, "Service is busy, try again later"),
        ("database_unreachable", 503, "Service is temporarily unavailable, try again later"),
        ("model_timeout", 504, "The assistant did not answer in time, try again later"),
        ("model_unavailable", 503, "The assistant is temporarily unavailable, try again later"),
    ],
)
def test_every_kind_gives_the_status_and_the_message_of_the_real_error(kind, status, detail):
    """The demo errors are the real ones: the same status and the same short message, no technical details."""
    response = make_test_client().post("/api/demo/fail", json={"kind": kind})

    assert response.status_code == status
    assert response.json() == {"detail": detail}


@pytest.mark.parametrize("body", [{}, {"kind": "something else"}, {"kind": 5}])
def test_an_unknown_kind_gives_422(body):
    """Only the listed kinds can be asked for; nothing else is raised."""
    response = make_test_client().post("/api/demo/fail", json=body)

    assert response.status_code == 422


def test_the_unexpected_error_is_logged_with_a_traceback(caplog):
    """The same handler as for a real bug: one ERROR with the traceback, so the demo shows what a bug looks like."""
    with caplog.at_level(logging.INFO):
        make_test_client().post("/api/demo/fail", json={"kind": "unexpected"})

    records = [record for record in caplog.records if record.name == "app.handlers.errors"]
    assert [record.levelno for record in records] == [logging.ERROR]
    assert records[0].exc_info is not None


def test_the_route_does_not_exist_in_the_real_app_unless_the_demo_is_switched_on():
    """Without DEMO_ENDPOINTS_ENABLED the route is not registered at all: a visitor cannot make the app fail."""
    from app.main import app

    response = TestClient(app).post("/api/demo/fail", json={"kind": "unexpected"})

    assert response.status_code == 404
