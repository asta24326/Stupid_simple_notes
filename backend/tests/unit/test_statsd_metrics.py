import logging
import socket
from collections.abc import Iterator

import pytest

from app.observability.metrics.statsd_metrics import StatsdMetrics


@pytest.fixture
def server() -> Iterator[socket.socket]:
    """A real UDP socket on a free local port that plays the role of StatsD."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_server:
        udp_server.bind(("127.0.0.1", 0))
        udp_server.settimeout(1)
        yield udp_server


def fail_to_resolve(host: str) -> str:
    raise socket.gaierror("name not known")


def test_increment_sends_a_counter_line(server):
    metrics = StatsdMetrics("127.0.0.1", server.getsockname()[1])

    metrics.increment("notes.created")

    assert server.recv(1024) == b"notes.created:1|c"


def test_timing_sends_a_timer_line(server):
    metrics = StatsdMetrics("127.0.0.1", server.getsockname()[1])

    metrics.timing("http.duration", 12.5)

    assert server.recv(1024) == b"http.duration:12.5|ms"


def test_gauge_sends_a_gauge_line(server):
    metrics = StatsdMetrics("127.0.0.1", server.getsockname()[1])

    metrics.gauge("pool.busy", 3)

    assert server.recv(1024) == b"pool.busy:3|g"


def test_increment_does_not_raise_when_sending_fails(caplog):
    """Port 0 cannot be a destination, so the operating system refuses to send."""
    metrics = StatsdMetrics("127.0.0.1", 0)

    metrics.increment("notes.created")

    assert "Cannot send metrics to StatsD" in caplog.text


def test_increment_logs_one_warning_per_interval(caplog):
    metrics = StatsdMetrics("127.0.0.1", 0, log_interval_seconds=60)

    metrics.increment("notes.created")
    metrics.increment("notes.created")

    assert len(caplog.records) == 1


def test_increment_logs_again_after_the_interval(caplog):
    metrics = StatsdMetrics("127.0.0.1", 0, log_interval_seconds=0)

    metrics.increment("notes.created")
    metrics.increment("notes.created")

    assert len(caplog.records) == 2


def test_increment_drops_the_metric_while_the_name_does_not_resolve(monkeypatch, caplog):
    """No address means no sendto, so DNS never runs inside a request."""
    monkeypatch.setattr(socket, "gethostbyname", fail_to_resolve)

    with caplog.at_level(logging.WARNING):
        metrics = StatsdMetrics("graphite", 8125)
        metrics.increment("notes.created")

    assert metrics._address is None
    assert len(caplog.records) == 1


def test_resolve_ip_address_picks_up_a_new_address(monkeypatch):
    monkeypatch.setattr(socket, "gethostbyname", lambda host: "10.0.0.1")
    metrics = StatsdMetrics("graphite", 8125)
    monkeypatch.setattr(socket, "gethostbyname", lambda host: "10.0.0.2")

    metrics._resolve_ip_address()

    assert metrics._address == ("10.0.0.2", 8125)


def test_resolve_ip_address_keeps_the_old_address_when_dns_fails(monkeypatch):
    monkeypatch.setattr(socket, "gethostbyname", lambda host: "10.0.0.1")
    metrics = StatsdMetrics("graphite", 8125)
    monkeypatch.setattr(socket, "gethostbyname", fail_to_resolve)

    metrics._resolve_ip_address()

    assert metrics._address == ("10.0.0.1", 8125)
