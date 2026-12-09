from fastapi.testclient import TestClient

from app import main
from tests.fakes import FakeMetrics, FakePoolForCounting


def test_lifespan_stops_the_notes_counter_before_closing_the_pool(monkeypatch):
    """The counter borrows connections from the pool, so it must be finished before the pool is closed."""
    pool = FakePoolForCounting(count=5)
    metrics = FakeMetrics()
    monkeypatch.setattr(main, "pool", pool)
    monkeypatch.setattr(main, "metrics", metrics)

    with TestClient(main.app):
        pass

    assert pool.events == ["open", "connection", "close"]
    assert metrics.gauges == {"notes.total": 5}
