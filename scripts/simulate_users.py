"""Imitate a few users of the notes API, so the Grafana dashboard has something to show.

Every user runs in its own thread and repeats: wait a little, do one random action.
A user deletes only the notes it created itself, and removes what is left when the script stops.

The notes look like the notes of a real person (a title and a paragraph or a list, see demo_notes.py).

Usage:
    python3 scripts/simulate_users.py                      # 7 users until Ctrl+C
    python3 scripts/simulate_users.py --users 10 --minutes 5
    python3 scripts/simulate_users.py --url http://localhost:8000
    python3 scripts/simulate_users.py --seed 12            # create 12 notes and keep them (demo data)
    python3 scripts/simulate_users.py --seed 140           # a big set: the list needs "Load more" (50 per page)
    python3 scripts/simulate_users.py --minutes 2 --failures 4 --fail-url http://app:8000
                                                           # also make the app fail on purpose 4 times (the demo)
"""

import argparse
import json
import random
import signal
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

from demo_notes import NOTES, UPDATES
from demo_notes_more import NOTES_MORE

# (action name, weight): a bigger weight means the action is chosen more often.
# The weights add up to 100, so they are percents: 70% reads (list, get, and "missing", a read of a note
# that does not exist, which makes the 404 on the error panel) and 30% writes (create, update, delete).
ACTIONS = [
    ("list", 45),
    ("get", 20),
    ("missing", 5),
    ("create", 10),
    ("update", 10),
    ("delete", 10),
]
READ_ACTIONS = {"list", "get", "missing"}

# The errors the app can raise on purpose (POST /api/demo/fail, only when the demo is switched on)
FAILURE_KINDS = ["unexpected", "database_busy", "database_unreachable", "model_timeout", "model_unavailable"]

MAX_OWN_NOTES = 15
REQUEST_TIMEOUT_SECONDS = 5


class Npc(threading.Thread):
    """One imitated user.
    The action methods are named _do_...: a plain _delete would replace an internal method of Thread."""

    def __init__(self, number: int, base_url: str, stop: threading.Event, statuses: Counter) -> None:
        super().__init__(daemon=True)
        self._number = number
        self._base_url = base_url
        self._stop_flag = stop
        self._statuses = statuses
        self._own_ids: list[int] = []
        self._own_texts: dict[int, str] = {}  # the text a note was created with, for the updates

    def run(self) -> None:
        """Do one random action, sleep, repeat until the stop flag is raised."""
        while not self._stop_flag.is_set():
            self._act()
            self._stop_flag.wait(random.uniform(0.5, 3.0))
        self._clean_up()

    def _act(self) -> None:
        """Choose and run one action. The substitutes below keep the share of reads and writes:
        a read is replaced only by another read, a write only by another write."""
        names = [name for name, _ in ACTIONS]
        weights = [weight for _, weight in ACTIONS]
        action = random.choices(names, weights)[0]
        if action == "get" and not self._own_ids:
            action = "list"  # nothing of its own to read yet: read the list
        if action in ("update", "delete") and not self._own_ids:
            action = "create"  # nothing of its own to change yet: write a new note
        if action == "create" and len(self._own_ids) >= MAX_OWN_NOTES:
            action = "delete"  # enough own notes: make room instead of creating one more
        getattr(self, f"_do_{action}")()

    def _do_list(self) -> None:
        self._call("GET", "/api/notes")

    def _do_create(self) -> None:
        text = random.choice(NOTES)
        status, body = self._call("POST", "/api/notes", {"text": text})
        if status == 201:
            self._own_ids.append(body["id"])
            self._own_texts[body["id"]] = text

    def _do_get(self) -> None:
        self._call("GET", f"/api/notes/{random.choice(self._own_ids)}")

    def _do_update(self) -> None:
        """Add a line about the progress to a note; the original text stays, so the note does not grow."""
        note_id = random.choice(self._own_ids)
        text = self._own_texts[note_id] + "\n\n" + random.choice(UPDATES)
        self._call("PUT", f"/api/notes/{note_id}", {"text": text})

    def _do_delete(self) -> None:
        note_id = random.choice(self._own_ids)
        self._own_ids.remove(note_id)
        self._own_texts.pop(note_id, None)
        self._call("DELETE", f"/api/notes/{note_id}")

    def _do_missing(self) -> None:
        """Ask for a note that does not exist: a 404 for the error panel."""
        self._call("GET", "/api/notes/999999999")

    def _clean_up(self) -> None:
        """Delete the notes that are still alive, so the script leaves no trace."""
        for note_id in self._own_ids:
            self._call("DELETE", f"/api/notes/{note_id}")
        self._own_ids.clear()
        self._own_texts.clear()

    def _call(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | None]:
        """Send one request; return the status and the JSON body (None if there is none)."""
        return send_request(self._base_url, self._statuses, method, path, payload)


def send_request(
    base_url: str, statuses: Counter, method: str, path: str, payload: dict | None = None
) -> tuple[int, dict | None]:
    """Send one request; count the answer; return the status and the JSON body (None if there is none)."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            status = response.status
            raw = response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, b""
    except OSError:
        # the server is not reachable: count it and go on
        status, raw = 0, b""
    statuses[f"{method} {status}"] += 1
    return status, json.loads(raw) if raw else None


def seed_notes(base_url: str, count: int) -> None:
    """Create realistic notes and leave them (the demo data of a fresh server).
    The note about the trip is always among them, the other ones are chosen at random from all the notes
    (no note twice in one run; more than the number of all notes is not possible)."""
    statuses: Counter = Counter()
    others = NOTES[1:] + NOTES_MORE
    texts = [NOTES[0]] + random.sample(others, min(count - 1, len(others)))
    random.shuffle(texts)
    for text in texts:
        send_request(base_url, statuses, "POST", "/api/notes", {"text": text})
    print(f"{len(texts)} notes created and kept.")
    print_summary(statuses)


class FailureInjector(threading.Thread):
    """Asks the app to fail on purpose a few times during the run, at random moments of its middle part.
    The kinds go round, so every kind of error appears before one is repeated."""

    def __init__(self, base_url: str, count: int, seconds: float, stop: threading.Event, statuses: Counter) -> None:
        super().__init__(daemon=True)
        self._base_url = base_url
        self._count = count
        self._seconds = seconds
        self._stop_flag = stop
        self._statuses = statuses

    def run(self) -> None:
        moments = sorted(random.uniform(0.2, 0.85) * self._seconds for _ in range(self._count))
        kinds = random.sample(FAILURE_KINDS, len(FAILURE_KINDS)) * (self._count // len(FAILURE_KINDS) + 1)
        started_at = time.monotonic()
        for moment, kind in zip(moments, kinds, strict=False):
            if self._stop_flag.wait(max(0.0, moment - (time.monotonic() - started_at))):
                return
            send_request(self._base_url, self._statuses, "POST", "/api/demo/fail", {"kind": kind})


def print_summary(statuses: Counter) -> None:
    """Print how many answers of each kind came back."""
    print("answers:", ", ".join(f"{key} x{count}" for key, count in sorted(statuses.items())))


def main() -> None:
    parser = argparse.ArgumentParser(description="Imitate users of the notes API.")
    parser.add_argument("--url", default="http://localhost", help="base address (default: http://localhost)")
    parser.add_argument("--users", type=int, default=7, help="how many users (default: 7)")
    parser.add_argument("--minutes", type=float, default=0, help="stop after this time (default: until Ctrl+C)")
    parser.add_argument("--seed", type=int, default=0, help="only create this many notes and keep them, then exit")
    parser.add_argument(
        "--failures", type=int, default=0, help="make the app fail on purpose this many times (default: 0)"
    )
    parser.add_argument(
        "--fail-url", default="", help="address of the app for the failures (default: the same as --url)"
    )
    arguments = parser.parse_args()

    if arguments.seed:
        seed_notes(arguments.url, arguments.seed)
        return

    stop = threading.Event()
    # "docker stop" and the service of the demo send SIGTERM: stop like on Ctrl+C, so the users delete their notes
    signal.signal(signal.SIGTERM, lambda signal_number, frame: stop.set())
    statuses: Counter = Counter()
    users = [Npc(number, arguments.url, stop, statuses) for number in range(1, arguments.users + 1)]
    for user in users:
        user.start()
    print(f"{arguments.users} users are working on {arguments.url}. Ctrl+C to stop.")
    if arguments.failures:
        window = arguments.minutes * 60 if arguments.minutes else 120
        FailureInjector(arguments.fail_url or arguments.url, arguments.failures, window, stop, statuses).start()

    started_at = time.monotonic()
    deadline = started_at + arguments.minutes * 60 if arguments.minutes else None
    try:
        while not stop.is_set():
            # sleep up to 10 seconds, but wake up at the deadline: the run must not last longer than asked
            pause = 10 if deadline is None else max(0.1, min(10, deadline - time.monotonic()))
            stop.wait(pause)
            print_summary(statuses)
            if deadline is not None and time.monotonic() >= deadline:
                break
    except KeyboardInterrupt:
        print("\nstopping, deleting the notes of the users...")
    stop.set()
    for user in users:
        user.join()
    print_summary(statuses)


if __name__ == "__main__":
    main()
