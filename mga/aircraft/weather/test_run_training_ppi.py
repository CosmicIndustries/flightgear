#!/usr/bin/env python3
"""Smoke tests for the end-to-end synthetic FlightGear weather PPI command."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from flightgear_adapter import FlightGearState
from flightgear_udp import FlightGearUdpSnapshot
from run_training_ppi import main


class FakeUdpClient:
    def __init__(self, port, timeout_seconds):
        self.port = port
        self.timeout_seconds = timeout_seconds

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return None

    def read_snapshot(self, timeout_seconds, require_advancing_sim_time=True):
        return FlightGearUdpSnapshot(
            state=FlightGearState(0.0, 0.0, 1000.0, 90.0, 120.05),
            received_at_utc="2026-12-13T00:00:01Z",
            receive_wait_seconds=0.12,
            source_address="127.0.0.1",
            datagram_bytes=40,
            sim_time_advanced=require_advancing_sim_time,
        )


class TrainingPpiCliTests(unittest.TestCase):
    def test_cli_writes_a_labelled_synthetic_svg_from_one_snapshot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scenario_path = root / "scenario.json"
            output_path = root / "ppi.svg"
            payload = {
                "schema_version": 1,
                "source": "synthetic",
                "scenario_id": "ci-cli-pipeline",
                "created_at_utc": "2026-12-13T00:00:00Z",
                "cells": [{
                    "latitude_deg": 0.0,
                    "longitude_deg": 0.045,
                    "radius_m": 500.0,
                    "base_altitude_m": 500.0,
                    "top_altitude_m": 2500.0,
                    "reflectivity_dbz": 42.0,
                    "cell_id": "ci-east-cell",
                }],
            }
            scenario_path.write_text(json.dumps(payload), encoding="utf-8")

            with patch("run_training_ppi.FlightGearUdpClient", FakeUdpClient):
                result = main([
                    str(scenario_path),
                    "--output", str(output_path),
                    "--range-km", "10",
                    "--udp-port", "5511",
                    "--azimuth-step-deg", "5",
                ])

            self.assertEqual(result, 0)
            svg = output_path.read_text(encoding="utf-8")
            self.assertIn("SYNTHETIC TRAINING ONLY", svg)
            self.assertIn("ci-cli-pipeline", svg)
            self.assertIn("ci-east-cell", svg)
            self.assertIn("Aircraft snapshot: 2026-12-13T00:00:01Z", svg)
            self.assertIn("Simulator clock: ADVANCING · elapsed 120.05s", svg)

    def test_cli_rejects_invalid_sweep_resolution(self):
        with self.assertRaises(SystemExit):
            main(["scenario.json", "--azimuth-step-deg", "7"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
