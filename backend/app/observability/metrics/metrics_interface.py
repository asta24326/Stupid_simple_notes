from abc import ABC, abstractmethod


class MetricsInterface(ABC):
    """Contract of a metrics client.

    It never raises and never waits: if the metrics system is unavailable, the calls
    do nothing, so a request is never slowed down or broken by a metric.
    """

    @abstractmethod
    def increment(self, name: str, count: int = 1) -> None:
        """Count events under this name (a counter), for example 'notes.created'.
        count=0 only registers the name, so a graph shows a line of zeros instead of "No data"."""

    @abstractmethod
    def timing(self, name: str, milliseconds: float) -> None:
        """Record how long something took in milliseconds (a timer)."""

    @abstractmethod
    def gauge(self, name: str, value: float) -> None:
        """Set a value that can go up and down (a gauge), for example a number of busy connections."""
