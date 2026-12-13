#!/usr/bin/env python3
"""Tests for composed four-wing translation and Eq. 7 pitch kinematics."""
import unittest
from pathlib import Path

from dragonfly_kinematics import DragonflyKinematicRig

REGISTRY = Path(__file__).with_name("species-profiles.json")


class DragonflyKinematicRigTests(unittest.TestCase):
    def test_hover_case_composes_four_wings_with_same_180_degree_phase(self):
        rig = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        )
        frame = rig.sample()
        self.assertEqual(frame.species_id, "aeshna_juncea")
        self.assertEqual(frame.advance_ratio, 0.0)
        self.assertEqual(frame.hindwing_phase_difference_deg, 180.0)
        wings = {wing.channel: wing for wing in frame.wings}
        self.assertEqual(set(wings), {"fore-left", "fore-right", "hind-left", "hind-right"})
        self.assertEqual(wings["fore-left"].wing_pair, "forewing")
        self.assertEqual(wings["hind-left"].wing_pair, "hindwing")
        self.assertEqual(wings["fore-left"].translation.phase_deg, 0.0)
        self.assertEqual(wings["hind-left"].translation.phase_deg, 180.0)
        self.assertEqual(wings["fore-left"].pitch.flip_direction, "up_to_down")
        self.assertEqual(wings["hind-left"].pitch.flip_direction, "down_to_up")
        self.assertEqual(
            wings["fore-left"].pitch.physical_pitch_deg,
            wings["fore-right"].pitch.physical_pitch_deg,
        )
        self.assertEqual(
            wings["hind-left"].pitch.physical_pitch_deg,
            wings["hind-right"].pitch.physical_pitch_deg,
        )

    def test_non_hover_cfd_phase_override_is_shared_by_translation_and_pitch(self):
        rig = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.30, hindwing_phase_difference_deg=90.0
        )
        frame = rig.sample()
        wings = {wing.channel: wing for wing in frame.wings}
        self.assertEqual(wings["hind-left"].translation.phase_deg, 90.0)
        self.assertEqual(wings["hind-right"].translation.phase_deg, 90.0)
        self.assertEqual(rig.hindwing_pitch.translation_phase_offset_deg, 90.0)
        self.assertEqual(rig.forewing_pitch.translation_phase_offset_deg, 0.0)
        self.assertAlmostEqual(
            rig.forewing_pitch.alpha_downstroke_deg,
            rig.hindwing_pitch.alpha_downstroke_deg,
        )
        self.assertAlmostEqual(
            rig.forewing_pitch.alpha_upstroke_deg,
            rig.hindwing_pitch.alpha_upstroke_deg,
        )

    def test_translation_and_pitch_advance_together(self):
        rig = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        )
        frame = rig.advance(1.0 / 144.0)
        self.assertAlmostEqual(frame.time_seconds, 1.0 / 144.0)
        wings = {wing.channel: wing for wing in frame.wings}
        self.assertAlmostEqual(wings["fore-left"].translation.phase_deg, 90.0)
        self.assertAlmostEqual(wings["hind-left"].translation.phase_deg, 270.0)
        self.assertFalse(wings["fore-left"].pitch.flip_active)
        self.assertFalse(wings["hind-left"].pitch.flip_active)
        self.assertEqual(wings["fore-left"].pitch.stroke_direction, "downstroke")
        self.assertEqual(wings["hind-left"].pitch.stroke_direction, "upstroke")

    def test_unavailable_cfd_phase_is_not_replaced_with_a_default(self):
        with self.assertRaises(ValueError):
            DragonflyKinematicRig.from_cfd_point(
                REGISTRY, advance_ratio=0.30, hindwing_phase_difference_deg=120.0
            )

    def test_invalid_frequency_mismatch_is_rejected(self):
        translation = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        ).translation_rig
        fore = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        ).forewing_pitch
        hind = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        ).hindwing_pitch
        from dataclasses import replace
        with self.assertRaisesRegex(ValueError, "frequency"):
            DragonflyKinematicRig(
                translation,
                replace(fore, frequency_hz=fore.frequency_hz + 1.0),
                hind,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
