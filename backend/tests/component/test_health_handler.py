from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.handlers.errors import register_error_handlers
from app.handlers.health_check_handler import healthcheck_database, router


def database_is_up() -> bool:
    """Fake check: the database answers."""
    return True


def database_is_down() -> bool:
    """Fake check: the database does not answer"""
    return False


def build_client(fake_check) -> TestClient:
    """Build the app the way main.py does, but the database check is replaced by a fake."""
    app = FastAPI()
    register_error_handlers(app)

    app.dependency_overrides[healthcheck_database] = fake_check
    app.include_router(router)

    return TestClient(app)


def test_health_is_ok_when_database_is_up():
    """Database answers: 200 and a short body."""
    test_client = build_client(database_is_up)
    response = test_client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_503_when_database_is_down():
    """Database does not answer: 503 in the usual error format, no details for the client."""
    test_client = build_client(database_is_down)
    response = test_client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}
