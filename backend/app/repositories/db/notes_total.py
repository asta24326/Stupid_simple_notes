import logging
import threading

import psycopg
from psycopg_pool import ConnectionPool

from app.observability.metrics.metrics_interface import MetricsInterface
from app.repositories.db.notes_count import count_notes

logger = logging.getLogger(__name__)


def report_notes_total(pool: ConnectionPool, metrics: MetricsInterface) -> None:
    """Send the current number of notes as a gauge. A database failure is only logged."""
    try:
        # borrow a connection; the with block gives it back by itself
        with pool.connection() as connection:
            metrics.gauge("notes.total", count_notes(connection))
    # PoolTimeout (no free connection) is also a subclass of psycopg.Error
    except psycopg.Error as error:
        logger.warning("Cannot count notes: %s", error)


def report_notes_total_forever(
    pool: ConnectionPool,
    metrics: MetricsInterface,
    interval_seconds: float,
    stop: threading.Event,
) -> None:
    """Report at once, then once per interval, until stop is set."""
    while True:
        report_notes_total(pool, metrics)
        # wait returns True as soon as stop is set, False when the time is over
        if stop.wait(interval_seconds):
            return
