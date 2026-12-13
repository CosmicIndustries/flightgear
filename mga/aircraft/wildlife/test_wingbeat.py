#!/usr/bin/env python3
"""Tests for source-backed multi-wing phase generation."""
from pathlib import Path
import math
import unittest

from wingbeat import WingbeatChannelProfile, WingbeatRig

REGISTRY = Path(__file__).with_name("species-profiles.json")
DRAGONFLY_DATASET = "norberg_1975_kinematics_used_by_sun_lan_2004"


class WingbeatRigTests(unittest.TestCase):
    def test_dragonfly_profile_generates_four_wings_with_phase_relationship(self):
        rig = WingbeatRig.from_species_registry(
            REGISTRY,
            species_id="aeshna_juncea",
            dataset_id=DRAGONFLY_DATASET,
        )
        pose = {item.channel: item for item in rig.sample()}
        self.assertEqual(set(pose), {"fore-left", "fore-right", "hind-left", "hind-right"})
        self.assertEqual(pose["fore-left"].phase_deg, pose["fore-right"].phase_deg)
        self.assertEqual(pose["hind-left"].phase_deg, pose["hind-right"].phase_deg)
        self.assertAlmostEqual(
            (pose["hind-left"].phase_deg - pose["fore-left"].phase_deg) % 360,
            180.0,
        )
        self.assertEqual(pose["fore-left"].stroke_plane_angle_deg, 60.0)
        self.assertEqual(rig.channels[0].stroke_half_range_deg, 34.5)
        self.assertEqual(rig.metadata["source_stroke_excursion_phi_deg"], "69.0")
        self.assertEqual(rig.metadata["derived_sinusoidal_half_range_deg"], "34.5")
        self.assertEqual(pose["fore-left"].mean_flapping_angle_deg, 5.5)
        self.assertEqual(pose["hind-left"].mean_flapping_angle_deg, 17.5)
        self.assertAlmostEqual(pose["fore-left"].stroke_angle_deg, -29.0, places=10)
        self.assertAlmostEqual(pose["hind-left"].stroke_angle_deg, 52.0, places=10)
        self.assertEqual(rig.metadata["wing_motion_model"], "symmetric sinusoidal angle approximation; no pitch-flip aerodynamics")
        self.assertAlmostEqual(pose["fore-left"].stroke_rate_deg_s, 0.0, places=10)

    def test_cfd_phase_override_is_explicit_and_preserves_source_phase(self):
        rig = WingbeatRig.from_species_registry(
            REGISTRY,
            species_id="aeshna_juncea",
            dataset_id=DRAGONFLY_DATASET,
            hindwing_lead_phase_override_deg=90.0,
        )
        self.assertEqual(rig.metadata["source_hindwing_lead_phase_deg"], "180.0")
        self.assertEqual(rig.metadata["effective_hindwing_lead_phase_deg"], "90.0")
        self.assertEqual(rig.metadata["hindwing_phase_source"], "caller_selected_CFD_case")
        pose = {item.channel: item for item in rig.sample()}
        self.assertEqual(pose["hind-left"].phase_deg, 90.0)

    def test_equation_6_quarter_period_reproduces_mean_angle_and_angular_speed(self):
        rig = WingbeatRig.from_species_registry(
            REGISTRY,
            species_id="aeshna_juncea",
            dataset_id=DRAGONFLY_DATASET,
        )
        pose = {item.channel: item for item in rig.advance(1.0 / 144.0)}
        self.assertAlmostEqual(pose["fore-left"].stroke_angle_deg, 5.5, places=8)
        self.assertAlmostEqual(pose["hind-left"].stroke_angle_deg, 17.5, places=8)
        # Integrating Wang & Sun Eq. (6) gives phi_dot(max)=pi*Phi*n.
        expected_rate = math.pi * 69.0 * 36.0
        self.assertAlmostEqual(pose["fore-left"].stroke_rate_deg_s, expected_rate, places=7)

    def test_peak_to_peak_stroke_excursion_matches_published_phi(self):
        rig = WingbeatRig.from_species_registry(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DRAGONFLY_DATASET
        )
        start = {item.channel: item for item in rig.sample()}
        half_cycle = {
            item.channel: item for item in rig.advance(1.0 / 72.0)
        }
        fore_excursion = (
            half_cycle["fore-left"].stroke_angle_deg
            - start["fore-left"].stroke_angle_deg
        )
        hind_excursion = (
            half_cycle["hind-left"].stroke_angle_deg
            - start["hind-left"].stroke_angle_deg
        )
        self.assertAlmostEqual(fore_excursion, 69.0, places=8)
        self.assertAlmostEqual(hind_excursion, -69.0, places=8)

    def test_phase_is_deterministic_after_full_cycles(self):
        rig_a = WingbeatRig.from_species_registry(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DRAGONFLY_DATASET
        )
        rig_b = WingbeatRig.from_species_registry(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DRAGONFLY_DATASET
        )
        for _ in range(20):
            rig_a.advance(1.0 / 720.0)
            rig_b.advance(1.0 / 720.0)
        self.assertEqual(rig_a.sample(), rig_b.sample())
        self.assertAlmostEqual(rig_a.elapsed_seconds, 20.0 / 720.0)

    def test_sparrow_takeoff_frequency_does_not_invent_missing_wing_geometry(self):
        with self.assertRaisesRegex(ValueError, "four-wing oscillator"):
            WingbeatRig.from_species_registry(
                REGISTRY,
                species_id="passer_domesticus",
                dataset_id="crawford_2026_untagged_takeoff",
            )

    def test_sparrow_uses_published_takeoff_frequency_and_explicit_visual_geometry(self):
        rig = WingbeatRig.from_single_pair_frequency_dataset(
            REGISTRY,
            species_id="passer_domesticus",
            dataset_id="crawford_2026_untagged_takeoff",
            visual_half_range_deg=35.0,
            visual_stroke_plane_angle_deg=0.0,
        )
        self.assertEqual([item.name for item in rig.channels], ["left", "right"])
        self.assertEqual(rig.channels[0].frequency_hz, 22.4)
        self.assertEqual(rig.channels[0].stroke_half_range_deg, 35.0)
        self.assertEqual(
            rig.metadata["animation_parameter_source"],
            "caller_configured_visual_parameters",
        )
        self.assertIn("takeoff", rig.metadata["condition"].lower())
        self.assertIn("10.1093/ornithology/ukaf046", rig.metadata["provenance_doi"])

    def test_sparrow_visual_profile_requires_explicit_amplitude_and_plane(self):
        with self.assertRaises(ValueError):
            WingbeatRig.from_single_pair_frequency_dataset(
                REGISTRY,
                species_id="passer_domesticus",
                dataset_id="crawford_2026_untagged_takeoff",
                visual_half_range_deg=0.0,
                visual_stroke_plane_angle_deg=0.0,
            )

    def test_invalid_channels_and_step_sizes_are_rejected(self):
        with self.assertRaises(ValueError):
            WingbeatChannelProfile("bad", 0, 20, 0)
        with self.assertRaises(ValueError):
            WingbeatRig(())
        rig = WingbeatRig((WingbeatChannelProfile("wing", 10, 30, 0),))
        with self.assertRaises(ValueError):
            rig.advance(0.1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
