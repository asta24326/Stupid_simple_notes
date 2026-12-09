"""Imitate a few users of the notes API, so the Grafana dashboard has something to show.

Every user runs in its own thread and repeats: wait a little, do one random action.
A user deletes only the notes it created itself, and removes what is left when the script stops.

Usage:
    python3 scripts/simulate_users.py                      # 7 users until Ctrl+C
    python3 scripts/simulate_users.py --users 10 --minutes 5
    python3 scripts/simulate_users.py --url http://localhost:8000
"""

import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

TEXTS = [
    "buy milk",
    "call mom",
    "finish the report",
    "learn about percentiles",
    "water the plants",
    "read a chapter",
    "plan the trip",
    "fix the bug",
]

# (action name, weight): a bigger weight means the action is chosen more often
ACTIONS = [
    ("list", 35),
    ("create", 25),
    ("get", 15),
    ("update", 10),
    ("delete", 10),
    ("missing", 5),
]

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

    def run(self) -> None:
        """Do one random action, sleep, repeat until the stop flag is raised."""
        while not self._stop_flag.is_set():
            self._act()
            self._stop_flag.wait(random.uniform(0.5, 3.0))
        self._clean_up()

    def _act(self) -> None:
        """Choose and run one action; too many own notes force a delete."""
        names = [name for name, _ in ACTIONS]
        weights = [weight for _, weight in ACTIONS]
        action = random.choices(names, weights)[0]
        if len(self._own_ids) >= MAX_OWN_NOTES:
            action = "delete"
        # an action that needs an own note falls back to create when there is none
        if action in ("get", "update", "delete") and not self._own_ids:
            action = "create"
        getattr(self, f"_do_{action}")()

    def _do_list(self) -> None:
        self._call("GET", "/api/notes")

    def _do_create(self) -> None:
        text = f"npc-{self._number}: {random.choice(TEXTS)}"
        status, body = self._call("POST", "/api/notes", {"text": text})
        if status == 201:
            self._own_ids.append(body["id"])

    def _do_get(self) -> None:
        self._call("GET", f"/api/notes/{random.choice(self._own_ids)}")

    def _do_update(self) -> None:
        text = f"npc-{self._number}: {random.choice(TEXTS)} (edited)"
        self._call("PUT", f"/api/notes/{random.choice(self._own_ids)}", {"text": text})

    def _do_delete(self) -> None:
        note_id = random.choice(self._own_ids)
        self._own_ids.remove(note_id)
        self._call("DELETE", f"/api/notes/{note_id}")

    def _do_missing(self) -> None:
        """Ask for a note that does not exist: a 404 for the error panel."""
        self._call("GET", "/api/notes/999999999")

    def _clean_up(self) -> None:
        """Delete the notes that are still alive, so the script leaves no trace."""
        for note_id in self._own_ids:
            self._call("DELETE", f"/api/notes/{note_id}")
        self._own_ids.clear()

    def _call(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | None]:
        """Send one request; return the status and the JSON body (None if there is none)."""
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(
            self._base_url + path,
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
        self._statuses[f"{method} {status}"] += 1
        return status, json.loads(raw) if raw else None


def print_summary(statuses: Counter) -> None:
    """Print how many answers of each kind came back."""
    print("answers:", ", ".join(f"{key} x{count}" for key, count in sorted(statuses.items())))


def main() -> None:
    parser = argparse.ArgumentParser(description="Imitate users of the notes API.")
    parser.add_argument("--url", default="http://localhost", help="base address (default: http://localhost)")
    parser.add_argument("--users", type=int, default=7, help="how many users (default: 7)")
    parser.add_argument("--minutes", type=float, default=0, help="stop after this time (default: until Ctrl+C)")
    arguments = parser.parse_args()

    stop = threading.Event()
    statuses: Counter = Counter()
    users = [Npc(number, arguments.url, stop, statuses) for number in range(1, arguments.users + 1)]
    for user in users:
        user.start()
    print(f"{arguments.users} users are working on {arguments.url}. Ctrl+C to stop.")

    started_at = time.monotonic()
    try:
        while not stop.is_set():
            time.sleep(10)
            print_summary(statuses)
            if arguments.minutes and time.monotonic() - started_at >= arguments.minutes * 60:
                break
    except KeyboardInterrupt:
        print("\nstopping, deleting the notes of the users...")
    stop.set()
    for user in users:
        user.join()
    print_summary(statuses)


if __name__ == "__main__":
    main()
