#!/usr/bin/env python3
"""Tests for the loopback-only FlightGear Generic Protocol UDP receiver."""
import socket
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from flightgear_udp import FlightGearUdpClient


class FakeDatagramSocket:
    def __init__(self, packets=()):
        self.packets = list(packets)
        self.bound = None
        self.timeout = None
        self.closed = False

    def bind(self, address):
        self.bound = address

    def settimeout(self, timeout):
        self.timeout = timeout

    def recvfrom(self, size):
        if not self.packets:
            raise socket.timeout()
        packet, address = self.packets.pop(0)
        return packet[:size], address

    def close(self):
        self.closed = True


class FlightGearUdpTests(unittest.TestCase):
    def test_generic_protocol_xml_exports_exact_ordered_state_fields(self):
        protocol_path = Path(__file__).with_name("cosmic_weather_radar.xml")
        root = ET.parse(protocol_path).getroot()
        output = root.find("./generic/output")
        self.assertIsNotNone(output)
        self.assertEqual(output.findtext("binary_mode"), "false")
        self.assertEqual(output.findtext("line_separator"), "newline")
        self.assertEqual(output.findtext("var_separator"), ",")
        chunks = output.findall("chunk")
        self.assertEqual(
            [chunk.findtext("node") for chunk in chunks],
            [
                "/position/latitude-deg",
                "/position/longitude-deg",
                "/position/altitude-ft",
                "/orientation/heading-deg",
                "/sim/time/elapsed-sec",
            ],
        )
        self.assertEqual([chunk.findtext("type") for chunk in chunks], ["float"] * 5)

    def test_receives_atomic_loopback_record_and_converts_altitude(self):
        fake = FakeDatagramSocket([
            (b"31.0,-81.0,3280.839895,90.0,100.0\n", ("127.0.0.1", 5511)),
            (b"31.0,-81.0,3280.839895,90.0,100.05\n", ("127.0.0.1", 5511))
        ])
        with patch("flightgear_udp.socket.socket", return_value=fake):
            with FlightGearUdpClient() as client:
                snapshot = client.read_snapshot()

        self.assertAlmostEqual(snapshot.state.altitude_m, 1000.0, places=4)
        self.assertEqual(snapshot.state.latitude_deg, 31.0)
        self.assertEqual(snapshot.state.longitude_deg, -81.0)
        self.assertEqual(snapshot.state.heading_deg_true, 90.0)
        self.assertAlmostEqual(snapshot.state.sim_time_elapsed_s, 100.05)
        self.assertTrue(snapshot.sim_time_advanced)
        self.assertEqual(snapshot.source_address, "127.0.0.1")
        self.assertGreaterEqual(snapshot.receive_wait_seconds, 0.0)
        self.assertTrue(snapshot.received_at_utc.endswith("Z"))
        self.assertEqual(fake.bound, ("127.0.0.1", 5511))
        self.assertTrue(fake.closed)

    def test_ignores_non_loopback_and_malformed_datagrams(self):
        fake = FakeDatagramSocket([
            (b"31.0,-81.0,1000,90,10.0\n", ("192.0.2.10", 5511)),
            (b"not,a,valid,record,shape\n", ("127.0.0.1", 5511)),
            (b"91.0,-81.0,1000,90,10.05\n", ("127.0.0.1", 5511)),
            (b"31.0,-81.0,1000,90,10.10\n", ("127.0.0.1", 5511)),
            (b"31.0,-81.0,1000,90,10.15\n", ("127.0.0.1", 5511)),
        ])
        with patch("flightgear_udp.socket.socket", return_value=fake):
            client = FlightGearUdpClient().connect()
            try:
                snapshot = client.read_snapshot()
            finally:
                client.close()
        self.assertEqual(snapshot.state.latitude_deg, 31.0)

    def test_receiver_refuses_non_loopback_or_hostname_bind_targets(self):
        for host in ("0.0.0.0", "192.0.2.1", "localhost", "::1"):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    FlightGearUdpClient(host=host)

    def test_invalid_port_timeout_and_packet_limit_are_rejected(self):
        with self.assertRaises(ValueError):
            FlightGearUdpClient(port=70000)
        with self.assertRaises(ValueError):
            FlightGearUdpClient(timeout_seconds=float("nan"))
        with self.assertRaises(ValueError):
            FlightGearUdpClient(max_datagram_bytes=65508)

    def test_repeated_simulator_timestamp_is_not_accepted_as_live_data(self):
        fake = FakeDatagramSocket([
            (b"31.0,-81.0,1000,90,20.0\n", ("127.0.0.1", 5511)),
            (b"31.0,-81.0,1000,90,20.0\n", ("127.0.0.1", 5511)),
            (b"31.0,-81.0,1000,90,20.0\n", ("127.0.0.1", 5511)),
        ])
        with patch("flightgear_udp.socket.socket", return_value=fake):
            client = FlightGearUdpClient(timeout_seconds=0.01).connect()
            try:
                with self.assertRaises(TimeoutError):
                    client.read_snapshot()
            finally:
                client.close()

    def test_paused_snapshot_requires_explicit_opt_in_and_is_marked(self):
        fake = FakeDatagramSocket([
            (b"31.0,-81.0,1000,90,20.0\n", ("127.0.0.1", 5511))
        ])
        with patch("flightgear_udp.socket.socket", return_value=fake):
            client = FlightGearUdpClient(timeout_seconds=0.01).connect()
            try:
                snapshot = client.read_snapshot(require_advancing_sim_time=False)
            finally:
                client.close()
        self.assertFalse(snapshot.sim_time_advanced)
        self.assertAlmostEqual(snapshot.state.sim_time_elapsed_s, 20.0)

    def test_timeout_is_reported_without_accepting_empty_packet(self):
        fake = FakeDatagramSocket()
        with patch("flightgear_udp.socket.socket", return_value=fake):
            client = FlightGearUdpClient(timeout_seconds=0.01).connect()
            try:
                with self.assertRaises(TimeoutError):
                    client.read_snapshot()
            finally:
                client.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
