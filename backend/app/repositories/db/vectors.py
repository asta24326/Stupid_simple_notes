def to_vector_literal(vector: list[float]) -> str:
    """Write an embedding the way pgvector reads it: '[0.1,0.2,0.3]' (used with a cast ::vector in SQL)."""
    return "[" + ",".join(str(number) for number in vector) + "]"
