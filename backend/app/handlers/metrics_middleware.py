import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.metrics.metrics_interface import MetricsInterface

# the method comes from the client, so only these names may become part of a metric name
KNOWN_METHODS = {"GET", "POST", "PUT", "DELETE"}


def build_route_name(request: Request) -> str:
    """Turn the route template into a metric name part: /api/notes/{note_id} -> api.notes.note_id"""
    # FastAPI puts the matched route into request.scope; there is none for an unknown path
    route = request.scope.get("route")
    if route is None:
        return "unknown"
    # drop the outer "/", turn the inner "/" into "." and remove the braces
    return route.path.strip("/").replace("/", ".").replace("{", "").replace("}", "")
    # Example:
    # /api/notes/{note_id}
    # -> api/notes/{note_id}
    # -> api.notes.{note_id}
    # -> api.notes.note_id


def make_metrics_middleware(metrics: MetricsInterface):
    """Build a middleware that counts every request and measures its duration."""

    async def metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        started_at = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - started_at) * 1000

        method = request.method if request.method in KNOWN_METHODS else "OTHER"
        name = f"http.{method}.{build_route_name(request)}"
        # + endpoint name f"http.{method} + {api name}.{build_route_name(request)}"

        # 204 // 100 = 2 -> "2xx", 404 -> "4xx", 503 -> "5xx"
        metrics.increment(f"{name}.status.{response.status_code // 100}xx")
        metrics.timing(f"{name}.duration", duration_ms)
        return response

    return metrics_middleware
