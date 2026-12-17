import pytest

from app.config.constants import SAFE_REQUEST_ID_PATTERN
from app.observability.request_context import resolve_request_id


@pytest.mark.parametrize("header_value", ["abc-123", "ABC_def", "x" * 64])
def test_safe_header_value_is_kept(header_value: str) -> None:
    assert resolve_request_id(header_value) == header_value


@pytest.mark.parametrize("header_value", [None, "", "id\nfake log line", "hello world", "x" * 65, "абв"])
def test_unsafe_header_value_is_replaced(header_value: str | None) -> None:
    request_id = resolve_request_id(header_value)

    assert request_id != header_value
    assert len(request_id) == 8
    assert SAFE_REQUEST_ID_PATTERN.fullmatch(request_id) is not None
