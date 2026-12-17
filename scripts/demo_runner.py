"""The service behind the "Start demo" button.

A visitor presses the button, and for a short time a few imitated users work on the site, so the dashboard
shows activity (and a few errors on purpose). The service can do one thing only: start the script
simulate_users.py with fixed, small numbers. It has no access to Docker and takes nothing from the visitor.

    GET  /api/demo/status   {"state": "idle" | "running" | "cooldown" | "limit", "seconds_left": ..., ...}
    POST /api/demo/start    202 started, 409 a demo is running, 429 wait (a pause or the limit of the day)

The rules (one run at a time, a pause after a run, a limit of runs per day) live in DemoGate. It does not
know about processes or HTTP, and the time comes from outside, so tests do not have to wait.

Settings come from the environment (see Config); Nginx limits the number of requests per visitor in front of it.
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SECONDS_IN_A_DAY = 24 * 60 * 60


@dataclass(frozen=True)
class Config:
    """Numbers of the demo. The defaults are small on purpose: they set the largest load a visitor can start."""

    duration_seconds: int = 120
    cooldown_seconds: int = 300
    daily_limit: int = 24
    users: int = 3
    failures: int = 4
    dashboard_url: str = ""
    target_url: str = "http://nginx"
    app_url: str = "http://app:8000"
    script_path: str = "/scripts/simulate_users.py"
    port: int = 8080

    @staticmethod
    def from_environment() -> "Config":
        defaults = Config()
        return Config(
            duration_seconds=int(os.environ.get("DEMO_DURATION_SECONDS", defaults.duration_seconds)),
            cooldown_seconds=int(os.environ.get("DEMO_COOLDOWN_SECONDS", defaults.cooldown_seconds)),
            daily_limit=int(os.environ.get("DEMO_DAILY_LIMIT", defaults.daily_limit)),
            users=int(os.environ.get("DEMO_USERS", defaults.users)),
            failures=int(os.environ.get("DEMO_FAILURES", defaults.failures)),
            dashboard_url=os.environ.get("DEMO_DASHBOARD_URL", defaults.dashboard_url),
            target_url=os.environ.get("DEMO_TARGET_URL", defaults.target_url),
            app_url=os.environ.get("DEMO_APP_URL", defaults.app_url),
        )


class DemoGate:
    """May a demo start now? One run at a time, a pause after a run, a limit of runs per day (UTC)."""

    def __init__(
        self,
        duration_seconds: int,
        cooldown_seconds: int,
        daily_limit: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._duration = duration_seconds
        self._cooldown = cooldown_seconds
        self._daily_limit = daily_limit
        self._clock = clock
        self._started_at: float | None = None
        self._day = self._today()
        self._runs_today = 0
        self._lock = threading.Lock()

    def _today(self) -> str:
        return datetime.fromtimestamp(self._clock(), UTC).strftime("%Y-%m-%d")

    def _new_day_resets_the_counter(self) -> None:
        if self._today() != self._day:
            self._day = self._today()
            self._runs_today = 0

    def _describe(self) -> dict:
        """The state at this moment; the caller holds the lock."""
        self._new_day_resets_the_counter()
        now = self._clock()
        state, seconds_left = "idle", 0
        if self._started_at is not None:
            running_until = self._started_at + self._duration
            cooldown_until = running_until + self._cooldown
            if now < running_until:
                state, seconds_left = "running", int(running_until - now) + 1
            elif now < cooldown_until:
                state, seconds_left = "cooldown", int(cooldown_until - now) + 1
        if state == "idle" and self._runs_today >= self._daily_limit:
            state = "limit"
            seconds_left = SECONDS_IN_A_DAY - int(now % SECONDS_IN_A_DAY)
        return {
            "state": state,
            "seconds_left": seconds_left,
            "runs_today": self._runs_today,
            "daily_limit": self._daily_limit,
            "duration_seconds": self._duration,
        }

    def status(self) -> dict:
        with self._lock:
            return self._describe()

    def try_start(self) -> tuple[bool, str]:
        """Take the place for a run: (True, "started"), or (False, the reason: "running", "cooldown", "limit")."""
        with self._lock:
            state = self._describe()["state"]
            if state != "idle":
                return False, state
            self._started_at = self._clock()
            self._runs_today += 1
            return True, "started"


def build_command(config: Config) -> list[str]:
    """The command that starts the imitated users: fixed numbers, nothing comes from the visitor."""
    return [
        sys.executable,
        "-u",
        config.script_path,
        "--url",
        config.target_url,
        "--users",
        str(config.users),
        "--minutes",
        str(config.duration_seconds / 60),
        "--failures",
        str(config.failures),
        "--fail-url",
        config.app_url,
    ]


# The scripts that are running now: the service passes the stop signal on to them (see main)
RUNNING: list[subprocess.Popen] = []


def start_process(config: Config) -> None:
    """Start the script in the background; a guard thread kills it if it does not stop in time."""
    process = subprocess.Popen(build_command(config), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    RUNNING.append(process)

    def guard() -> None:
        try:
            process.wait(timeout=config.duration_seconds + 60)
        except subprocess.TimeoutExpired:
            process.kill()

    threading.Thread(target=guard, daemon=True).start()


def stop_running_scripts(signal_number: int, frame: object) -> None:
    """The container is stopping: ask the running script to stop (it deletes the notes of its users), wait a little."""
    for process in RUNNING:
        if process.poll() is None:
            process.terminate()
    for process in RUNNING:
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
    sys.exit(0)


def make_handler(gate: DemoGate, start: Callable[[], None], dashboard_url: str = "") -> type[BaseHTTPRequestHandler]:
    """The HTTP handler, tied to a gate and to a function that starts a run (a fake one in the tests).
    dashboard_url is where the dashboard of the metrics is: the page puts it into the link "Dashboard"
    (it differs between a laptop and the server, so it is a setting)."""

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            if self.path == "/api/demo/status":
                self._send(200, {**gate.status(), "dashboard_url": dashboard_url})
            else:
                self._send(404, {"detail": "Not found"})

        def do_POST(self) -> None:
            if self.path != "/api/demo/start":
                self._send(404, {"detail": "Not found"})
                return
            started, reason = gate.try_start()
            if started:
                start()
                self._send(202, {**gate.status(), "dashboard_url": dashboard_url})
            elif reason == "running":
                self._send(409, {"detail": "A demo is already running"})
            elif reason == "cooldown":
                self._send(429, {"detail": "Please wait a little: the next demo can start soon"})
            else:
                self._send(429, {"detail": "The limit of demos for today is reached, please try tomorrow"})

        def log_message(self, format: str, *args) -> None:  # noqa: A002 (the name is fixed by the base class)
            print(f"{self.address_string()} {format % args}", flush=True)

    return Handler


def main() -> None:
    config = Config.from_environment()
    signal.signal(signal.SIGTERM, stop_running_scripts)
    gate = DemoGate(config.duration_seconds, config.cooldown_seconds, config.daily_limit)
    handler = make_handler(gate, lambda: start_process(config), config.dashboard_url)
    print(
        f"demo runner on port {config.port}: {config.users} users for {config.duration_seconds} s, "
        f"a pause of {config.cooldown_seconds} s, at most {config.daily_limit} runs per day",
        flush=True,
    )
    ThreadingHTTPServer(("0.0.0.0", config.port), handler).serve_forever()


if __name__ == "__main__":
    main()
