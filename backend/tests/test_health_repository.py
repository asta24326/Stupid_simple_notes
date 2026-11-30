import logging
from typing import Self

import psycopg

from app.config import Settings
from app.repositories.db.health import is_database_available


class FakeConnection:
    """Stands in for the object that psycopg.connect returns."""

    def __init__(self, execute_error: Exception | None = None) -> None:
        """Optionally remember an error that execute must raise (scenario 3)."""
        self._execute_error = execute_error

    def __enter__(self) -> Self:
        """Start of the with block: what comes after "as" is this object itself"""
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """End of the 'with' block: nothing to close, and do not hide exceptions."""
        return None

    def execute(self, query: str) -> None:
        """Pretend to run a query: raise the prepared error or just do nothing."""
        if self._execute_error is not None:
            raise self._execute_error


class FakeConnect:
    """Stands in for psycopg.connect: remembers how it was called, then return a connection or raises an error."""

    def __init__(self, connection: FakeConnection | None = None, error: Exception | None = None) -> None:
        """Prepare the answer: a connection to return, or an error to raise."""
        self._connection = connection or FakeConnection()
        self._error = error
        self.calls: list[dict] = []

    def __call__(self, **kwargs) -> FakeConnection:
        """Called like psycopg.connect(host=..., ...): write down the arguments, then answer."""
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._connection

    # syntax:
    # __call__ = special method that makes an object callable like a function: fake_connect(...)
    # **kwargs = collect all named arguments into a dictionary {"host": ..., "port": ...}
    # a or b = a if a is truthy, otherwise b (here: given connection, or a default one)
    # self.calls = list of dictionaries, one per call, for the test to inspect afterwards


def create_test_settings() -> Settings:
    """Settings with recognizable values, so the test does not depend on a real .env file."""
    return Settings(
        postgres_db="test_db",
        postgres_user="test_user",
        postgres_password="test_password",
        postgres_host="test_host",
        postgres_port=5439,
    )


def test_returns_true_when_database_answers(monkeypatch, caplog):
    """Connection and query work: True and nothing is logged."""
    fake_connect = FakeConnect()
    monkeypatch.setattr(psycopg, "connect", fake_connect)
    # syntax hint:
    # monkeypatch = pytest fixture that undoes every change when the test ends
    # setattr(target, "name", value) = on the object "target", replace the attribute "name" with "value"
    # psycopg = the module whose attribute is replaced (the object, not a string)
    # "connect" = the attribute name as a string
    # fake_connect = what th  name points to during this test; after the test the real one is restored
    # effect: the line psycopg.connect(...) inside is_database_available now calls fake_connect(...)

    with caplog.at_level(logging.WARNING):
        result = is_database_available(create_test_settings())

    assert result is True
    assert caplog.records == []


def test_returns_false_and_warns_when_connect_fails(monkeypatch, caplog):
    """The database is unreachable: False and one WARNING with the reason."""
    fake_connect = FakeConnect(error=psycopg.OperationalError("could not connect"))
    monkeypatch.setattr(psycopg, "connect", fake_connect)

    with caplog.at_level(logging.WARNING):
        result = is_database_available(create_test_settings())

    assert result is False
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "could not connect" in caplog.records[0].getMessage()


def test_returns_false_and_warns_when_query_fails(monkeypatch, caplog):
    """Connected, but the query fails: False and one WARNING with the reason."""
    broken_connection = FakeConnection(execute_error=psycopg.OperationalError("query failed"))
    fake_connect = FakeConnect(connection=broken_connection)
    monkeypatch.setattr(psycopg, "connect", fake_connect)

    with caplog.at_level(logging.WARNING):
        result = is_database_available(create_test_settings())

    assert result is False
    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "query failed" in caplog.records[0].getMessage()
