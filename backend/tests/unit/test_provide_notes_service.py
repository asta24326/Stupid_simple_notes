import pytest
from psycopg_pool import PoolTimeout

from app import main
from app.domain.errors import DatabaseBusyError, DatabaseUnreachableError
from tests.fakes import FakeConnection, FakeConnectionPool


def test_provide_notes_service_gives_the_connection_back_after_the_request(monkeypatch):
    """A normal request: the connection returns to the pool exactly once."""
    events = []
    connection = FakeConnection(events)
    pool = FakeConnectionPool(events, connection=connection)
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    next(generator)  # the handler gets the service
    with pytest.raises(StopIteration):
        next(generator)  # the request is over

    assert pool.returned == [connection]


def test_provide_notes_service_rolls_back_before_giving_the_connection_back(monkeypatch):
    """The rollback must come first: after putconn the connection belongs to another request."""
    events = []
    pool = FakeConnectionPool(events, connection=FakeConnection(events))
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    next(generator)
    with pytest.raises(StopIteration):
        next(generator)

    assert events == ["rollback", "putconn"]


def test_provide_notes_service_gives_the_connection_back_when_the_request_fails(monkeypatch):
    """The handler crashes: the exception goes on, but the connection still returns to the pool."""
    events = []
    connection = FakeConnection(events)
    pool = FakeConnectionPool(events, connection=connection)
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    next(generator)
    with pytest.raises(RuntimeError, match="boom"):
        generator.throw(RuntimeError("boom"))

    assert pool.returned == [connection]


def test_provide_notes_service_raises_database_busy_error_when_the_pool_times_out(monkeypatch):
    """No free connection in time: our own error, with the pool error as its cause."""
    events = []
    timeout = PoolTimeout("couldn't get a connection after 2.00 sec")
    pool = FakeConnectionPool(events, error=timeout)
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    with pytest.raises(DatabaseBusyError) as error_info:
        next(generator)

    assert error_info.value.__cause__ is timeout


def test_provide_notes_service_does_not_return_a_connection_it_never_got(monkeypatch):
    """The pool timed out: there is nothing to give back, putconn must not be called."""
    events = []
    pool = FakeConnectionPool(events, error=PoolTimeout("timeout"))
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    with pytest.raises(DatabaseBusyError):
        next(generator)

    assert events == []


def test_provide_notes_service_raises_database_unreachable_error_when_the_pool_cannot_open_connections(monkeypatch):
    """The pool timed out and holds fewer connections than its maximum: it cannot open more, the database is down."""
    events = []
    timeout = PoolTimeout("couldn't get a connection after 2.00 sec")
    pool = FakeConnectionPool(events, error=timeout, pool_size=2, max_size=10)
    monkeypatch.setattr(main, "pool", pool)

    generator = main.provide_notes_service()
    with pytest.raises(DatabaseUnreachableError) as error_info:
        next(generator)

    assert error_info.value.__cause__ is timeout
    assert events == []
