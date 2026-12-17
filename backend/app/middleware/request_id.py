import logging
import time
from collections.abc import Awaitable, Callable
from contextvars import Token

import sentry_sdk
from fastapi import Request, Response

from app.config.constants import REQUEST_ID_HEADER
from app.handlers.errors import handle_unexpected_error
from app.observability.request_context import request_id_var, resolve_request_id

logger = logging.getLogger(__name__)


async def process_request(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Run the request, turn an unexpected error into a 500 response and log one line about it."""
    started_at: float = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        response = handle_unexpected_error(request, error)
    duration_ms: float = (time.perf_counter() - started_at) * 1000
    logger.info("%s %s -> %s (%.1f ms)", request.method, request.url.path, response.status_code, duration_ms)
    return response


async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Give every request an id, keep it while the request lives, return it in the response header."""
    request_id: str = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
    token: Token[str] = request_id_var.set(request_id)
    sentry_sdk.set_tag("request_id", request_id)
    try:
        response: Response = await process_request(request, call_next)
    finally:
        request_id_var.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
