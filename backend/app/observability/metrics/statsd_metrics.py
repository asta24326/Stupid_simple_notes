import logging
import socket
import threading
import time

from app.observability.metrics.metrics_interface import MetricsInterface

logger = logging.getLogger(__name__)


class StatsdMetrics(MetricsInterface):
    """Sends metrics to StatsD in its text protocol over UDP (fire and forget)."""

    def __init__(
        self,
        host: str,
        port: int,
        log_interval_seconds: float = 60.0,
        refresh_interval_seconds: float = 60.0,
    ) -> None:
        """Open a UDP socket that never waits and keep the StatsD IP address fresh in a background thread."""
        # keep the name and the port apart: the thread needs the name to resolve it again
        self._host = host
        self._port = port
        # None until the name is resolved: sendto with a name would run DNS inside a request
        self._address: tuple[str, int] | None = None
        # AF_INET = IPv4, SOCK_DGRAM = UDP
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # sendto never waits: if the OS buffer is full, it raises an OSError instead
        self._socket.setblocking(False)
        self._log_interval_seconds = log_interval_seconds
        # "minus infinity" = the earliest time, so the first warning always passes
        self._last_warning_at = float("-inf")
        self._refresh_interval_seconds = refresh_interval_seconds

        # first resolve is synchronous: it happens at startup, not in a user request
        self._resolve_ip_address()
        # target = the method the thread runs; daemon=True = the thread does not block the process exit
        threading.Thread(target=self._resolve_ip_address_forever, daemon=True).start()

    def increment(self, name: str, count: int = 1) -> None:
        self._send(f"{name}:{count}|c")

    def timing(self, name: str, milliseconds: float) -> None:
        self._send(f"{name}:{milliseconds}|ms")

    def gauge(self, name: str, value: float) -> None:
        self._send(f"{name}:{value}|g")

    def _send(self, message: str) -> None:
        """Send one line to StatsD. A network error is logged (rarely) and never raised."""
        # the IP is not known yet: drop the metric
        if self._address is None:
            return
        try:
            self._socket.sendto(message.encode(), self._address)
        except OSError as error:
            self._warn_rarely(error)

    def _warn_rarely(self, error: OSError) -> None:
        """Write a warning only if the last one is older than the interval."""
        now = time.monotonic()
        if now - self._last_warning_at >= self._log_interval_seconds:
            self._last_warning_at = now
            logger.warning(
                "Cannot send metrics to StatsD (next warning in %s s): %s", self._log_interval_seconds, error
            )

    def _resolve_ip_address(self) -> None:
        """Turn the host name into an IP address. If the name does not resolve, keep the old address."""
        try:
            # name -> IP string, for example "172.20.0.3"; this call blocks while DNS answers
            ip = socket.gethostbyname(self._host)
        # socket.gaierror (DNS failure) is a subclass of OSError
        except OSError as error:
            self._warn_rarely(error)
            # keep the old address: sending to the old IP is better than sending nowhere
            return
        # one assignment is atomic: sendto sees either the old tuple or the new one
        self._address = (ip, self._port)

    def _resolve_ip_address_forever(self) -> None:
        """Run in the background: wait, resolve again, repeat."""
        while True:
            # only this thread sleeps, requests are not affected
            time.sleep(self._refresh_interval_seconds)
            self._resolve_ip_address()
