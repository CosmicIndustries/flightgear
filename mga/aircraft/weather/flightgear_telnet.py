"""Read-only, low-rate FlightGear property snapshot client.

This wraps only four position/orientation properties and connects to literal
loopback by default. FlightGear's Telnet listener in the pinned source binds
an unspecified address; restrict inbound access with the host firewall because
the server itself also accepts property writes and commands.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import ipaddress
import math
import re
import socket
import time
from typing import Optional

from flightgear_adapter import FlightGearState

_PROMPT = re.compile(rb"(?:^|\r?\n)(/[^\r\n]*> )$")
_REQUIRED_PROPERTIES = (
    "/position/latitude-deg",
    "/position/longitude-deg",
    "/position/altitude-ft",
    "/orientation/heading-deg",
)


@dataclass(frozen=True)
class FlightGearPropertySnapshot:
    """Flight state plus the duration of the sequential property reads."""

    state: FlightGearState
    captured_at_utc: str
    capture_duration_seconds: float


def _is_loopback_host(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        # Avoid trusting host-name resolution (including a modified hosts file)
        # for a socket service that can write simulator properties.
        return False


class FlightGearTelnetClient:
    """Read-only client for the FlightGear prompt-mode property interface.

    This is intentionally a low-rate telemetry bridge, not a real-time FDM
    transport. Four properties are read sequentially. The measured capture
    duration is returned so callers can reject snapshots that are too stale.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 5501,
        timeout_seconds: float = 2.0,
        max_response_bytes: int = 4096,
        allow_remote: bool = False,
    ) -> None:
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty string")
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError("port must be an integer between 1 and 65535")
        try:
            timeout = float(timeout_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("timeout_seconds must be a finite positive number") from exc
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout_seconds must be a finite positive number")
        if not isinstance(allow_remote, bool):
            raise ValueError("allow_remote must be a boolean")
        if not isinstance(max_response_bytes, int) or max_response_bytes < 64:
            raise ValueError("max_response_bytes must be an integer of at least 64")
        if not allow_remote and not _is_loopback_host(host):
            raise ValueError("remote FlightGear hosts require explicit allow_remote=True")
        self.host = host
        self.port = port
        self.timeout_seconds = timeout
        self.max_response_bytes = max_response_bytes
        self.allow_remote = allow_remote
        self._socket: Optional[socket.socket] = None

    def connect(self) -> "FlightGearTelnetClient":
        if self._socket is not None:
            return self
        connection = socket.create_connection(
            (self.host, self.port), timeout=self.timeout_seconds
        )
        connection.settimeout(self.timeout_seconds)
        # FlightGear's PropsChannel does not emit an initial prompt when a
        # socket is accepted. The first response arrives only after a command.
        self._socket = connection
        return self

    def close(self) -> None:
        connection, self._socket = self._socket, None
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass

    def __enter__(self) -> "FlightGearTelnetClient":
        return self.connect()

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def _require_socket(self) -> socket.socket:
        if self._socket is None:
            raise RuntimeError("connect() must be called before reading FlightGear")
        return self._socket

    def _read_until_prompt(self) -> bytes:
        connection = self._require_socket()
        buffer = bytearray()
        while len(buffer) <= self.max_response_bytes:
            chunk = connection.recv(min(1024, self.max_response_bytes + 1 - len(buffer)))
            if not chunk:
                raise ConnectionError("FlightGear closed the telnet connection")
            buffer.extend(chunk)
            match = _PROMPT.search(bytes(buffer))
            if match:
                return bytes(buffer[:match.start()])
        raise ValueError("FlightGear response exceeded the configured byte limit")

    def _get_numeric_property(self, path: str) -> float:
        if path not in _REQUIRED_PROPERTIES:
            raise ValueError("the client only reads the four approved state properties")
        connection = self._require_socket()
        connection.sendall(("get " + path + "\r\n").encode("ascii"))
        payload = self._read_until_prompt()
        lines = [
            line.strip() for line in payload.decode("utf-8", errors="strict").splitlines()
            if line.strip()
        ]
        if not lines:
            raise RuntimeError(f"FlightGear returned no value for {path}")
        line = lines[-1]
        prefix = path + " = '"
        marker = "' ("
        if not line.startswith(prefix) or marker not in line[len(prefix):]:
            if line.startswith("-ERR"):
                raise RuntimeError(f"FlightGear rejected property read: {line}")
            raise RuntimeError(f"unexpected FlightGear response for {path}: {line}")
        value_text = line[len(prefix):].rsplit(marker, 1)[0]
        try:
            value = float(value_text)
        except ValueError as exc:
            raise RuntimeError(f"FlightGear returned a non-numeric value for {path}") from exc
        if value != value or value in (float("inf"), float("-inf")):
            raise RuntimeError(f"FlightGear returned a non-finite value for {path}")
        return value

    def read_snapshot(
        self, max_capture_duration_seconds: float = 2.0
    ) -> FlightGearPropertySnapshot:
        """Read required properties and report sequential-read skew.

        The FlightGear telnet protocol is low-bandwidth. Values are therefore
        not guaranteed to represent the exact same simulator frame. The
        caller can set a strict duration bound and reject a slow capture.
        """
        try:
            max_duration = float(max_capture_duration_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("max_capture_duration_seconds must be finite and positive") from exc
        if not math.isfinite(max_duration) or max_duration <= 0:
            raise ValueError("max_capture_duration_seconds must be finite and positive")
        started = time.monotonic()
        properties = {
            path: self._get_numeric_property(path) for path in _REQUIRED_PROPERTIES
        }
        duration = time.monotonic() - started
        if duration > max_duration:
            raise TimeoutError(
                "FlightGear property snapshot took "
                f"{duration:.3f}s (limit {max_duration:.3f}s)"
            )
        state = FlightGearState.from_properties(properties)
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return FlightGearPropertySnapshot(state, timestamp, duration)
