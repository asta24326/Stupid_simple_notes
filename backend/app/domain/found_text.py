from dataclasses import dataclass


@dataclass(frozen=True)
class FoundText:
    """A piece of text that the search found for a question: where it comes from, the text,
    and how far it is from the question in meaning (the cosine distance: 0 is the same, 2 is the opposite)."""

    source: str
    content: str
    distance: float = 0.0
