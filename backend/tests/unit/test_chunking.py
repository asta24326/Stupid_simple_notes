from app.services.chunking import split_markdown


def test_each_heading_starts_a_new_piece():
    """A piece is about one topic: the headings are the borders"""
    text = "# Title\n\nIntro.\n\n## First\n\nAbout first.\n\n## Second\n\nAbout second.\n"

    pieces = split_markdown(text)

    assert pieces == ["# Title\nIntro.", "## First\nAbout first.", "## Second\nAbout second."]


def test_a_long_section_is_cut_and_every_piece_keeps_the_heading():
    """No piece is longer than the limit, and a piece alone still says what it is about"""
    paragraphs = "\n\n".join(f"Paragraph {number} " + "word " * 20 for number in range(10))
    text = "## Long section\n\n" + paragraphs

    pieces = split_markdown(text, max_characters=300)

    assert len(pieces) > 1
    assert all(piece.startswith("## Long section\n") for piece in pieces)
    assert all(len(piece) <= 300 for piece in pieces)


def test_a_huge_block_without_blank_lines_is_cut_by_lines():
    """A big table has no blank lines inside, so it is cut between its rows"""
    table = "\n".join(f"| row {number} | " + "x" * 30 + " |" for number in range(40))

    pieces = split_markdown("## Table\n\n" + table, max_characters=300)

    assert len(pieces) > 1
    assert all(len(piece) <= 300 for piece in pieces)
    assert "".join(pieces).count("| row ") == 40


def test_text_before_the_first_heading_is_kept():
    """A document may start without a heading"""
    assert split_markdown("Just a line.\n\n## Then\n\nA section.") == ["Just a line.", "## Then\nA section."]


def test_an_empty_document_has_no_pieces():
    """Nothing to index"""
    assert split_markdown("") == []
