import importlib.util
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

# The service is a script outside of the application (scripts/demo_runner.py): load it by its path
SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "demo_runner.py"
spec = importlib.util.spec_from_file_location("demo_runner", SCRIPT)
demo_runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo_runner)

DAY = 24 * 60 * 60
# A moment in the middle of a UTC day, so that a few minutes later it is still the same day
NOON = 1_800_000_000 - (1_800_000_000 % DAY) + DAY // 2


class FakeClock:
    """The time of a test: it stands still until the test moves it."""

    def __init__(self, now: float = NOON) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def move(self, seconds: float) -> None:
        self.now += seconds


def make_gate(clock: FakeClock, daily_limit: int = 24) -> "demo_runner.DemoGate":
    return demo_runner.DemoGate(duration_seconds=120, cooldown_seconds=300, daily_limit=daily_limit, clock=clock)


def test_a_new_gate_is_idle():
    """Nothing runs at the start, nothing is counted."""
    status = make_gate(FakeClock()).status()

    assert status["state"] == "idle"
    assert status["runs_today"] == 0


def test_a_start_takes_the_place_and_a_second_start_is_refused():
    """One run at a time: the second visitor is told that a demo is running."""
    clock = FakeClock()
    gate = make_gate(clock)

    assert gate.try_start() == (True, "started")
    clock.move(10)
    assert gate.try_start() == (False, "running")
    assert gate.status()["state"] == "running"
    assert gate.status()["runs_today"] == 1


def test_the_seconds_left_count_down_to_the_end_of_the_run():
    """The browser shows a countdown: the number falls with the time."""
    clock = FakeClock()
    gate = make_gate(clock)
    gate.try_start()

    first = gate.status()["seconds_left"]
    clock.move(30)
    second = gate.status()["seconds_left"]

    assert 119 <= first <= 121
    assert first - second == 30


def test_after_the_run_comes_a_pause_and_then_the_gate_is_open_again():
    """A pause after each run: no restart in a row, and then a new run is allowed."""
    clock = FakeClock()
    gate = make_gate(clock)
    gate.try_start()

    clock.move(121)
    assert gate.status()["state"] == "cooldown"
    assert gate.try_start() == (False, "cooldown")

    clock.move(300)
    assert gate.status()["state"] == "idle"
    assert gate.try_start() == (True, "started")


def test_the_limit_of_the_day_closes_the_gate_until_the_next_day():
    """At most daily_limit runs per UTC day; at midnight the counter starts again."""
    clock = FakeClock()
    gate = make_gate(clock, daily_limit=2)
    for _ in range(2):
        assert gate.try_start()[0] is True
        clock.move(121 + 301)

    assert gate.status()["state"] == "limit"
    assert gate.try_start() == (False, "limit")

    clock.move(DAY)
    assert gate.status()["state"] == "idle"
    assert gate.try_start() == (True, "started")


def test_the_command_has_fixed_numbers_and_nothing_from_a_visitor():
    """The visitor chooses nothing: the arguments of the script come only from the settings."""
    config = demo_runner.Config(duration_seconds=120, users=3, failures=4)

    command = demo_runner.build_command(config)

    assert command[2:] == [
        "/scripts/simulate_users.py",
        "--url",
        "http://nginx",
        "--users",
        "3",
        "--minutes",
        "2.0",
        "--failures",
        "4",
        "--fail-url",
        "http://app:8000",
    ]


@pytest.fixture
def server():
    """A real HTTP server of the service on a free port, with a fake start (no process is started)."""
    clock = FakeClock()
    gate = make_gate(clock)
    started = []
    handler = demo_runner.make_handler(gate, lambda: started.append(1), dashboard_url="/grafana/d/x/notes")
    http_server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=http_server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http_server.server_port}", clock, started
    http_server.shutdown()
    http_server.server_close()


def call(url: str, method: str = "GET") -> tuple[int, dict]:
    request = urllib.request.Request(url, method=method, data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_status_route_answers_with_the_state(server):
    url, _, _ = server

    status, body = call(url + "/api/demo/status")

    assert status == 200
    assert body["state"] == "idle"


def test_the_status_carries_the_address_of_the_dashboard_for_the_link_on_the_page(server):
    """The address differs between a laptop and the server: the service tells it, the page does not guess."""
    url, _, _ = server

    _, status_body = call(url + "/api/demo/status")
    _, start_body = call(url + "/api/demo/start", "POST")

    assert status_body["dashboard_url"] == "/grafana/d/x/notes"
    assert start_body["dashboard_url"] == "/grafana/d/x/notes"


def test_start_answers_202_then_409_and_starts_the_run_only_once(server):
    url, _, started = server

    first_status, first_body = call(url + "/api/demo/start", "POST")
    second_status, second_body = call(url + "/api/demo/start", "POST")

    assert first_status == 202
    assert first_body["state"] == "running"
    assert second_status == 409
    assert second_body == {"detail": "A demo is already running"}
    assert started == [1]


def test_start_after_a_run_answers_429_in_the_pause(server):
    url, clock, started = server
    call(url + "/api/demo/start", "POST")
    clock.move(130)

    status, body = call(url + "/api/demo/start", "POST")

    assert status == 429
    assert "wait" in body["detail"].lower()
    assert started == [1]


@pytest.mark.parametrize(("method", "path"), [("GET", "/nothing"), ("POST", "/api/demo/fail"), ("POST", "/")])
def test_other_routes_answer_404(server, method, path):
    """The service knows two routes only; the route of the failures is not one of them."""
    url, _, _ = server

    status, body = call(url + path, method)

    assert status == 404
    assert body == {"detail": "Not found"}
