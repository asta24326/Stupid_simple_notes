from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.handlers.errors import register_error_handlers
from app.handlers.metrics_middleware import make_metrics_middleware
from app.handlers.middleware import request_id_middleware
from tests.fakes import FakeMetrics


def build_client(metrics: FakeMetrics) -> TestClient:
    """A small application with the middlewares registered in the same order as in main.py."""
    app = FastAPI()
    register_error_handlers(app)
    app.middleware("http")(request_id_middleware)
    app.middleware("http")(make_metrics_middleware(metrics))

    @app.get("/api/items/{item_id}")
    def get_item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    @app.get("/api/broken")
    def broken() -> None:
        raise RuntimeError("unexpected bug")

    return TestClient(app)


def test_metrics_middleware_names_the_metric_after_the_route_template():
    """Different ids must give one name, or every note would create its own metric."""
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.get("/api/items/1")
    client.get("/api/items/2")

    assert metrics.increments == ["http.GET.api.items.item_id.status.2xx"] * 2


def test_metrics_middleware_records_the_duration():
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.get("/api/items/1")

    assert metrics.timings["http.GET.api.items.item_id.duration"] >= 0


def test_metrics_middleware_counts_a_client_error_as_4xx():
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.get("/api/items/abc")

    assert metrics.increments == ["http.GET.api.items.item_id.status.4xx"]


def test_metrics_middleware_counts_an_unexpected_error_as_5xx():
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.get("/api/broken")

    assert metrics.increments == ["http.GET.api.broken.status.5xx"]


def test_metrics_middleware_uses_one_name_for_unknown_paths():
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.get("/wp-admin")
    client.get("/.env")

    assert metrics.increments == ["http.GET.unknown.status.4xx"] * 2


def test_metrics_middleware_does_not_put_an_unknown_method_into_the_name():
    """The client chooses the method, so it must not be able to create new metrics."""
    metrics = FakeMetrics()
    client = build_client(metrics)

    client.request("RANDOM", "/api/items/1")

    assert metrics.increments == ["http.OTHER.api.items.item_id.status.4xx"]
