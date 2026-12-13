#!/usr/bin/env python3
"""Tests for the read-only FlightGear telnet snapshot client."""
import unittest
from unittest.mock import patch

from flightgear_telnet import FlightGearTelnetClient
from flightgear_adapter import GeographicStormCell, SyntheticWeatherScenario, prepare_scan_inputs
from radar import scan_azimuth


class FakeFlightGearSocket:
    def __init__(self, values):
        self.values = values
        self.buffer = bytearray()
        self.commands = []
        self.closed = False

    def settimeout(self, value):
        self.timeout = value

    def recv(self, size):
        if not self.buffer:
            return b""
        result = bytes(self.buffer[:size])
        del self.buffer[:size]
        return result

    def sendall(self, data):
        command = data.decode("ascii").strip()
        self.commands.append(command)
        _verb, path = command.split(" ", 1)
        if path in self.values:
            self.buffer.extend(
                f"{path} = '{self.values[path]}' (double)\r\n/> ".encode("ascii")
            )
        else:
            self.buffer.extend(f"-ERR \"missing\"\r\n/> ".encode("ascii"))

    def close(self):
        self.closed = True


class FlightGearTelnetTests(unittest.TestCase):
    def setUp(self):
        self.values = {
            "/position/latitude-deg": 31.0,
            "/position/longitude-deg": -81.0,
            "/position/altitude-ft": 3280.839895,
            "/orientation/heading-deg": 270.0,
        }
        self.fake = FakeFlightGearSocket(self.values)

    def test_reads_only_four_state_properties_and_converts_altitude(self):
        with patch("flightgear_telnet.socket.create_connection", return_value=self.fake):
            with FlightGearTelnetClient() as client:
                snapshot = client.read_snapshot()

        self.assertAlmostEqual(snapshot.state.altitude_m, 1000.0, places=4)
        self.assertEqual(snapshot.state.latitude_deg, 31.0)
        self.assertEqual(snapshot.state.longitude_deg, -81.0)
        self.assertEqual(snapshot.state.heading_deg_true, 270.0)
        self.assertEqual(len(self.fake.commands), 4)
        self.assertTrue(all(command.startswith("get ") for command in self.fake.commands))
        self.assertTrue(self.fake.closed)
        self.assertGreaterEqual(snapshot.capture_duration_seconds, 0.0)
        self.assertTrue(snapshot.captured_at_utc.endswith("Z"))

    def test_live_snapshot_to_synthetic_radar_scan_vertical_slice(self):
        self.values["/orientation/heading-deg"] = 90.0
        cell = GeographicStormCell(
            latitude_deg=31.0,
            longitude_deg=-80.955,
            radius_m=500.0,
            base_altitude_m=500.0,
            top_altitude_m=2500.0,
            reflectivity_dbz=42.0,
            hydrometeor="rain",
            cell_id="east-training-cell",
        )
        scenario = SyntheticWeatherScenario(
            scenario_id="ci-eastbound-vertical-slice",
            created_at_utc="2026-12-13T00:00:00Z",
            cells=(cell,),
        )
        with patch("flightgear_telnet.socket.create_connection", return_value=self.fake):
            with FlightGearTelnetClient() as client:
                snapshot = client.read_snapshot()
        cells, config = prepare_scan_inputs(
            scenario,
            snapshot.state,
            azimuth_offset_deg=0.0,
            tilt_deg=0.0,
            max_range_m=10000.0,
            gate_size_m=500.0,
        )
        echoes = [
            gate.echo for gate in scan_azimuth(cells, config)
            if gate.echo is not None
        ]
        self.assertTrue(echoes)
        self.assertTrue(any(echo.source_cell_id == "east-training-cell" for echo in echoes))
        self.assertEqual(len(self.fake.commands), 4)
        self.assertTrue(all(command.startswith("get ") for command in self.fake.commands))

    def test_remote_host_requires_explicit_opt_in(self):
        with self.assertRaises(ValueError):
            FlightGearTelnetClient(host="192.0.2.10")
        with self.assertRaises(ValueError):
            FlightGearTelnetClient(host="localhost")
        self.assertTrue(
            FlightGearTelnetClient(host="192.0.2.10", allow_remote=True).allow_remote
        )

    def test_invalid_host_or_port_is_rejected(self):
        with self.assertRaises(ValueError):
            FlightGearTelnetClient(host="")
        with self.assertRaises(ValueError):
            FlightGearTelnetClient(port=70000)

    def test_only_allowlisted_read_properties_can_be_requested(self):
        with patch("flightgear_telnet.socket.create_connection", return_value=self.fake):
            client = FlightGearTelnetClient().connect()
            try:
                with self.assertRaises(ValueError):
                    client._get_numeric_property("/controls/flight/aileron")
            finally:
                client.close()
        self.assertEqual(self.fake.commands, [])

    def test_flightgear_error_is_reported_without_retrying_or_writing(self):
        self.fake.values = {}
        with patch("flightgear_telnet.socket.create_connection", return_value=self.fake):
            client = FlightGearTelnetClient().connect()
            try:
                with self.assertRaisesRegex(RuntimeError, "rejected property read"):
                    client._get_numeric_property("/position/latitude-deg")
            finally:
                client.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
