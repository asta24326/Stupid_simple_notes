import importlib.util
import sys
from collections import Counter
from pathlib import Path

from app.config.constants import MAX_TEXT_LENGTH

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))  # simulate_users.py imports demo_notes by its plain name


def load_script(name: str):
    """Load a script of the folder scripts/ as a module (it is not a package)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo_notes = load_script("demo_notes")
demo_notes_more = load_script("demo_notes_more")
simulate_users = load_script("simulate_users")
ALL_NOTES = demo_notes.NOTES + demo_notes_more.NOTES_MORE


def test_there_are_enough_notes_for_two_pages_of_the_list():
    """The list shows 50 notes per page: the set must be big enough to need "Load more" twice"""
    assert len(ALL_NOTES) >= 100


def test_every_note_has_a_title_an_empty_line_and_a_text_within_the_limit():
    """The first line is the title (the browser shows it), then an empty line, then the text"""
    for note in ALL_NOTES:
        title, separator, body = note.partition("\n\n")
        assert title.strip() and "\n" not in title, note[:40]
        assert separator and body.strip(), note[:40]
        assert len(note) <= MAX_TEXT_LENGTH


def test_no_title_is_repeated():
    """Two notes with one title would look like a mistake in the list"""
    titles = Counter(note.split("\n", 1)[0].strip().lower() for note in ALL_NOTES)

    assert [title for title, count in titles.items() if count > 1] == []


def test_no_note_holds_an_address_or_a_link():
    """Demo data must hold nothing personal"""
    for note in ALL_NOTES:
        assert "@" not in note and "http" not in note and "www." not in note, note[:40]


def test_seed_creates_the_asked_number_of_different_notes_and_always_the_trip(monkeypatch):
    """A seed of 140 notes: no note twice, and the note about the trip is among them"""
    created: list[str] = []

    def fake_send(base_url, statuses, method, path, payload=None):
        created.append(payload["text"])
        return 201, {"id": len(created)}

    monkeypatch.setattr(simulate_users, "send_request", fake_send)

    simulate_users.seed_notes("http://test", 140)

    assert len(created) == 140
    assert len(set(created)) == 140
    assert demo_notes.NOTES[0] in created


def test_seed_never_asks_for_more_notes_than_there_are(monkeypatch):
    """A number above the size of the set gives the whole set, not an error"""
    created: list[str] = []

    def fake_send(base_url, statuses, method, path, payload=None):
        created.append(payload["text"])
        return 201, {"id": len(created)}

    monkeypatch.setattr(simulate_users, "send_request", fake_send)

    simulate_users.seed_notes("http://test", 100000)

    assert len(created) == len(ALL_NOTES)
