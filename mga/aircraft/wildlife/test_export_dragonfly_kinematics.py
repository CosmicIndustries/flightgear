#!/usr/bin/env python3
"""Tests for reproducible four-wing dragonfly kinematics JSON export."""
import json
from pathlib import Path
import tempfile
import unittest

from export_dragonfly_kinematics import build_export, main

REGISTRY = Path(__file__).with_name("species-profiles.json")


class DragonflyKinematicsExportTests(unittest.TestCase):
    def build(self, **overrides):
        options = {
            "registry_path": REGISTRY,
            "advance_ratio": 0.0,
            "hindwing_phase_difference_deg": 180.0,
            "frames_per_cycle": 144,
        }
        options.update(overrides)
        return build_export(**options)

    def test_export_contains_four_wings_and_explicit_model_limitations(self):
        payload = self.build()
        self.assertEqual(payload["data_class"], "prescribed_four_wing_kinematics_visualization")
        self.assertTrue(payload["training_only"])
        self.assertTrue(payload["not_flight_dynamics"])
        self.assertTrue(payload["not_measured_flight_envelope"])
        self.assertEqual(len(payload["frames"]), 144)
        first = payload["frames"][0]
        self.assertEqual(len(first["wings"]), 4)
        self.assertEqual(
            {wing["channel"] for wing in first["wings"]},
            {"fore-left", "fore-right", "hind-left", "hind-right"},
        )
        self.assertEqual(first["wings"][0]["translation"]["stroke_plane_angle_deg"], 60.0)
        self.assertTrue(any("No aerodynamic lift" in item for item in payload["limitations"]))

    def test_selected_forward_phase_is_applied_to_translation_and_pitch_provenance(self):
        payload = self.build(
            advance_ratio=0.30,
            hindwing_phase_difference_deg=90.0,
        )
        self.assertEqual(payload["flight_case"]["hindwing_lead_phase_difference_deg"], 90.0)
        by_name = {wing["channel"]: wing for wing in payload["frames"][0]["wings"]}
        self.assertEqual(by_name["hind-left"]["translation"]["phase_deg"], 90.0)
        self.assertAlmostEqual(
            by_name["hind-left"]["pitch"]["translation_phase_deg"],
            by_name["hind-left"]["translation"]["phase_deg"],
        )
        self.assertEqual(
            by_name["hind-left"]["pitch"]["stroke_direction"],
            "downstroke",
        )
        self.assertEqual(payload["provenance"]["pitch_flip"]["dataset_id"],
                         "wang_sun_2005_forward_flight_cfd_cases")

    def test_uniform_sampling_covers_exactly_one_cycle(self):
        payload = self.build(frames_per_cycle=72)
        times = [frame["time_seconds"] for frame in payload["frames"]]
        self.assertEqual(times[0], 0.0)
        self.assertAlmostEqual(times[-1] + payload["flight_case"]["sample_interval_seconds"],
                               payload["flight_case"]["cycle_period_seconds"])
        self.assertEqual(len(set(times)), 72)

    def test_unsupported_phase_and_out_of_range_advance_ratio_are_rejected(self):
        with self.assertRaises(ValueError):
            self.build(hindwing_phase_difference_deg=120.0)
        with self.assertRaises(ValueError):
            self.build(advance_ratio=0.8)

    def test_cli_writes_json_with_atomic_temp_file_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "cycle.json"
            result = main([
                "--advance-ratio", "0.0",
                "--hindwing-phase-deg", "180",
                "--frames-per-cycle", "72",
                "--output", str(output),
            ])
            self.assertEqual(result, 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(len(data["frames"]), 72)
            self.assertFalse(output.with_suffix(".json.tmp").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
