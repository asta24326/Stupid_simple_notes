from app.repositories.db.notes_count import count_notes
from tests.fakes import FakeCountConnection


def test_count_notes_returns_the_number_from_the_database():
    connection = FakeCountConnection(8)

    assert count_notes(connection) == 8


def test_count_notes_leaves_deleted_notes_out():
    connection = FakeCountConnection(8)

    count_notes(connection)

    assert "deleted_at IS NULL" in connection.queries[0]
