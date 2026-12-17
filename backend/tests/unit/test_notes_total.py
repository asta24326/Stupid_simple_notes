import logging
import threading

import psycopg

from app.repositories.db.notes_total import report_notes_total, report_notes_total_forever
from tests.fakes import FakeMetrics, FakePoolForCounting


class StoppingMetrics(FakeMetrics):
    """Raises the stop flag after a given number of gauges, so a loop under test ends by itself."""

    def __init__(self, stop: threading.Event, stop_after: int) -> None:
        super().__init__()
        self._stop = stop
        self._stop_after = stop_after
        self.gauge_calls = 0

    def gauge(self, name: str, value: float) -> None:
        super().gauge(name, value)
        self.gauge_calls += 1
        if self.gauge_calls >= self._stop_after:
            self._stop.set()


def test_report_notes_total_sends_the_number_of_notes_as_a_gauge():
    metrics = FakeMetrics()

    report_notes_total(FakePoolForCounting(count=8), metrics)

    assert metrics.gauges == {"notes.total": 8}


def test_report_notes_total_logs_a_warning_and_sends_nothing_when_the_database_fails(caplog):
    metrics = FakeMetrics()
    pool = FakePoolForCounting(error=psycopg.OperationalError("database is down"))

    with caplog.at_level(logging.WARNING):
        report_notes_total(pool, metrics)

    assert metrics.gauges == {}
    assert len(caplog.records) == 1
    assert "database is down" in caplog.records[0].getMessage()


def test_report_notes_total_forever_reports_at_once_and_stops_when_the_flag_is_set():
    """With the flag already raised the loop makes one report and ends without waiting for the interval."""
    stop = threading.Event()
    stop.set()
    metrics = FakeMetrics()

    report_notes_total_forever(FakePoolForCounting(count=3), metrics, 3600, stop)

    assert metrics.gauges == {"notes.total": 3}


def test_report_notes_total_forever_reports_again_after_the_interval():
    stop = threading.Event()
    metrics = StoppingMetrics(stop, stop_after=2)

    report_notes_total_forever(FakePoolForCounting(count=3), metrics, 0, stop)

    assert metrics.gauge_calls == 2
