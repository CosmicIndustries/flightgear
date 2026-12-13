"""Loopback-only receiver for FlightGear Generic Protocol UDP output."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import ipaddress
import math
import socket
import time
from typing import Optional, Tuple

from flightgear_adapter import FlightGearState


@dataclass(frozen=True)
class FlightGearUdpSnapshot:
    """One atomic Generic Protocol datagram containing all four state values."""

    state: FlightGearState
    received_at_utc: str
    receive_wait_seconds: float
    source_address: str
    datagram_bytes: int
    sim_time_advanced: bool = True


class FlightGearUdpClient:
    """Receive the Generic Protocol's outbound position/orientation UDP record.

    FlightGear sends the selected values in one datagram at its configured
    Generic Protocol rate. The receiver binds only to an IPv4 loopback address
    and ignores non-loopback senders; it never opens a server on a LAN interface.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 5511,
        timeout_seconds: float = 5.0,
        max_datagram_bytes: int = 1024,
    ) -> None:
        if not isinstance(host, str) or not host.strip():
            raise ValueError("host must be a non-empty IPv4 loopback address")
        try:
            parsed_host = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError("host must be a literal IPv4 loopback address") from exc
        if parsed_host.version != 4 or not parsed_host.is_loopback:
            raise ValueError("UDP receiver may bind only to IPv4 loopback")
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError("port must be an integer between 1 and 65535")
        try:
            timeout = float(timeout_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("timeout_seconds must be finite and positive") from exc
        if not math.isfinite(timeout) or timeout <= 0.0:
            raise ValueError("timeout_seconds must be finite and positive")
        if (
            not isinstance(max_datagram_bytes, int)
            or isinstance(max_datagram_bytes, bool)
            or not 64 <= max_datagram_bytes <= 65507
        ):
            raise ValueError("max_datagram_bytes must be between 64 and 65507")

        self.host = str(parsed_host)
        self.port = port
        self.timeout_seconds = timeout
        self.max_datagram_bytes = max_datagram_bytes
        self._socket: Optional[socket.socket] = None

    def connect(self) -> "FlightGearUdpClient":
        if self._socket is not None:
            return self
        connection = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            connection.bind((self.host, self.port))
            connection.settimeout(self.timeout_seconds)
        except Exception:
            connection.close()
            raise
        self._socket = connection
        return self

    def close(self) -> None:
        connection, self._socket = self._socket, None
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass

    def __enter__(self) -> "FlightGearUdpClient":
        return self.connect()

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def _require_socket(self) -> socket.socket:
        if self._socket is None:
            raise RuntimeError("connect() must be called before receiving FlightGear data")
        return self._socket

    @staticmethod
    def _parse_record(line: str) -> Optional[FlightGearState]:
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 5:
            return None
        try:
            latitude, longitude, altitude_ft, heading, sim_time = (
                float(item) for item in fields
            )
        except ValueError:
            return None
        if not all(math.isfinite(value) for value in (
            latitude, longitude, altitude_ft, heading, sim_time
        )):
            return None
        try:
            return FlightGearState.from_properties({
                "/position/latitude-deg": latitude,
                "/position/longitude-deg": longitude,
                "/position/altitude-ft": altitude_ft,
                "/orientation/heading-deg": heading,
                "/sim/time/elapsed-sec": sim_time,
            })
        except (KeyError, ValueError):
            return None

    def _receive_valid_state(self, deadline: float, started: float):
        connection = self._require_socket()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                raise TimeoutError("no valid FlightGear Generic UDP sample received before timeout")
            connection.settimeout(remaining)
            try:
                packet, sender = connection.recvfrom(self.max_datagram_bytes + 1)
            except socket.timeout as exc:
                raise TimeoutError("no valid FlightGear Generic UDP sample received before timeout") from exc

            if len(packet) > self.max_datagram_bytes:
                continue
            try:
                sender_ip = ipaddress.ip_address(sender[0])
            except (ValueError, TypeError, IndexError):
                continue
            if sender_ip.version != 4 or not sender_ip.is_loopback:
                continue
            try:
                text = packet.decode("ascii", errors="strict")
            except UnicodeDecodeError:
                continue

            for line in reversed(text.splitlines()):
                if not line.strip():
                    continue
                state = self._parse_record(line)
                if state is not None and state.sim_time_elapsed_s is not None:
                    return packet, sender, state

    def read_snapshot(
        self,
        timeout_seconds: Optional[float] = None,
        *,
        require_advancing_sim_time: bool = True,
        max_sample_gap_seconds: float = 1.0,
    ) -> FlightGearUdpSnapshot:
        """Receive a valid state and, by default, prove that simulation time advances.

        A datagram's receive time alone is not proof of a live sim: a paused
        FlightGear process can keep transmitting a frozen property record.
        Normal live mode therefore requires two consecutive records with
        increasing /sim/time/elapsed-sec. Explicit paused-snapshot mode is
        available for static familiarization, but the result is marked as such.
        """
        connection = self._require_socket()
        if timeout_seconds is None:
            timeout = self.timeout_seconds
        else:
            try:
                timeout = float(timeout_seconds)
            except (TypeError, ValueError) as exc:
                raise ValueError("timeout_seconds must be finite and positive") from exc
            if not math.isfinite(timeout) or timeout <= 0.0:
                raise ValueError("timeout_seconds must be finite and positive")
        if not isinstance(require_advancing_sim_time, bool):
            raise ValueError("require_advancing_sim_time must be a boolean")
        try:
            max_gap = float(max_sample_gap_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("max_sample_gap_seconds must be finite and positive") from exc
        if not math.isfinite(max_gap) or max_gap <= 0.0:
            raise ValueError("max_sample_gap_seconds must be finite and positive")

        started = time.monotonic()
        deadline = started + timeout
        first_packet, first_sender, first_state = self._receive_valid_state(deadline, started)
        if not require_advancing_sim_time:
            received_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            return FlightGearUdpSnapshot(
                state=first_state,
                received_at_utc=received_at,
                receive_wait_seconds=time.monotonic() - started,
                source_address=str(first_sender[0]),
                datagram_bytes=len(first_packet),
                sim_time_advanced=False,
            )

        previous_sim_time = first_state.sim_time_elapsed_s
        while True:
            packet, sender, state = self._receive_valid_state(deadline, started)
            current_sim_time = state.sim_time_elapsed_s
            delta = current_sim_time - previous_sim_time
            # Accept only a plausible forward step. Duplicate timestamps indicate
            # pause/freeze; large jumps are treated as missed/stale data and reset
            # the baseline before requiring another normal advancing sample.
            if 0.0 < delta <= max_gap:
                received_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                return FlightGearUdpSnapshot(
                    state=state,
                    received_at_utc=received_at,
                    receive_wait_seconds=time.monotonic() - started,
                    source_address=str(sender[0]),
                    datagram_bytes=len(packet),
                    sim_time_advanced=True,
                )
            previous_sim_time = current_sim_time

