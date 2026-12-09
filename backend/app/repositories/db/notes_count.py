import psycopg


def count_notes(connection: psycopg.Connection) -> int:
    """Count the notes that are not deleted."""
    # fetchone returns one row as a tuple, for example (8,)
    row = connection.execute("SELECT COUNT(*) FROM notes WHERE deleted_at IS NULL").fetchone()
    return row[0]
