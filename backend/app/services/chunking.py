import re

# A piece is small enough that several of them fit into a question to the model, and big enough to keep one idea
MAX_CHUNK_CHARACTERS = 1200

HEADING = re.compile(r"^#{1,3} ", re.MULTILINE)


def split_markdown(text: str, max_characters: int = MAX_CHUNK_CHARACTERS) -> list[str]:
    """Cut a Markdown document into pieces for the search.

    First by headings (# ## ###), so a piece is about one topic. A long section is cut further by blank
    lines, and a block that is still too long (a big table) by lines. Every piece of a long section starts with
    the heading of the section, so the piece alone still says what it is about."""
    chunks: list[str] = []
    for section in _sections(text):
        heading, _, body = section.partition("\n")
        heading = heading.strip() if HEADING.match(heading) else ""
        if not heading:
            body = section
        chunks.extend(_pieces(heading, body, max_characters))
    return chunks


def _sections(text: str) -> list[str]:
    """Split the text at every heading line; the heading stays at the start of its section."""
    starts = [match.start() for match in HEADING.finditer(text)]
    if not starts or starts[0] != 0:
        starts.insert(0, 0)
    ends = starts[1:] + [len(text)]
    return [text[start:end].strip() for start, end in zip(starts, ends, strict=True) if text[start:end].strip()]


def _pieces(heading: str, body: str, max_characters: int) -> list[str]:
    """Pack the blocks of one section into pieces that are not longer than the limit."""
    prefix = f"{heading}\n" if heading else ""
    room = max_characters - len(prefix)
    pieces: list[str] = []
    current = ""
    for block in _blocks(body, room):
        if current and len(current) + len(block) + 2 > room:
            pieces.append(prefix + current)
            current = ""
        current = f"{current}\n\n{block}" if current else block
    if current.strip():
        pieces.append(prefix + current)
    return pieces


def _blocks(body: str, room: int) -> list[str]:
    """Blocks separated by blank lines; a block longer than the room is cut by lines."""
    blocks: list[str] = []
    for block in re.split(r"\n\s*\n", body):
        block = block.strip()
        if not block:
            continue
        if len(block) <= room:
            blocks.append(block)
            continue
        part = ""
        for line in block.split("\n"):
            if part and len(part) + len(line) + 1 > room:
                blocks.append(part)
                part = ""
            part = f"{part}\n{line}" if part else line
        if part:
            blocks.append(part)
    return blocks
