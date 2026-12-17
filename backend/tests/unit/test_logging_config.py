import logging
from collections.abc import Iterator

import pytest

from app.observability.logging_config import RequestIdFilter
from app.observability.request_context import request_id_var


def test_filter_uses_dash_when_no_request_id_set() -> None:
    """Outside of a request the filter puts the default "-" into the record."""

    record = logging.makeLogRecord({})

    request_id_filter = RequestIdFilter()
    keep_record = request_id_filter.filter(record)

    assert keep_record is True
    assert record.request_id == "-"


def test_filter_uses_request_id_from_context() -> None:
    """Inside a request the filter copies the stored id into the record."""
    record = logging.makeLogRecord({})

    token = request_id_var.set("abc123")
    try:
        RequestIdFilter().filter(record)
    finally:
        # Always restore, so the id does not leak into other tests
        request_id_var.reset(token)

    assert record.request_id == "abc123"


@pytest.fixture
def restore_root_logger() -> Iterator[None]:
    """Remember the root logger state, run the test, put the state back"""
    root_logger = logging.getLogger()
    # [:] makes a copy of the list; the original list will be changed by dictConfig
    saved_handlers = root_logger.handlers[:]
    saved_level = root_logger.level

    yield

    # Slice assignment replaces the contents of the same list object
    root_logger.handlers[:] = saved_handlers
    root_logger.setLevel(saved_level)
