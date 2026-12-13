#!/usr/bin/env python3
"""Tests for Aeshna juncea Eq. (7) physical pitch-flip kinematics."""
import math
import copy
import json
from pathlib import Path
import tempfile
import unittest

from wing_pitch import WingPitchFlipProfile

REGISTRY = Path(__file__).with_name("species-profiles.json")


class WingPitchFlipTests(unittest.TestCase):
    def profile(self, *, wing="forewing", advance_ratio=0.0, phase=180.0):
        return WingPitchFlipProfile.from_cfd_point(
            REGISTRY,
            advance_ratio=advance_ratio,
            hindwing_phase_difference_deg=phase,
            wing=wing,
        )

    def test_j0_hover_cfd_point_uses_complementary_physical_pitch_angles(self):
        profile = self.profile()
        self.assertEqual(profile.alpha_downstroke_deg, 52.0)
        self.assertEqual(profile.alpha_upstroke_deg, 8.0)
        self.assertEqual(profile.frequency_hz, 36.0)
        self.assertEqual(profile.downstroke_pitch_deg, 52.0)
        self.assertEqual(profile.upstroke_pitch_deg, 172.0)
        self.assertEqual(profile.physical_pitch_excursion_deg, 120.0)
        self.assertAlmostEqual(profile.rotation_duration_seconds, 3.36 * 0.0081 / 2.5)
        self.assertAlmostEqual(profile.flip_axis_fraction_from_leading_edge, 0.24)
        self.assertIn("10.1242/jeb.01852", profile.provenance_url)

    def test_pitch_frequency_requires_matching_norberg_measurement_provenance(self):
        payload = json.loads(REGISTRY.read_text(encoding="utf-8"))
        species = next(x for x in payload["species"] if x["species_id"] == "aeshna_juncea")
        dataset = next(
            x for x in species["datasets"]
            if x["dataset_id"] == "wang_sun_2005_forward_flight_cfd_cases"
        )
        broken = copy.deepcopy(dataset)
        broken["pitch_flip_kinematics"]["frequency_provenance"]["source_dataset_id"] = "unrelated-study"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            altered = copy.deepcopy(payload)
            target_species = next(x for x in altered["species"] if x["species_id"] == "aeshna_juncea")
            target_dataset = next(
                x for x in target_species["datasets"]
                if x["dataset_id"] == dataset["dataset_id"]
            )
            target_dataset["pitch_flip_kinematics"] = broken["pitch_flip_kinematics"]
            path.write_text(json.dumps(altered), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Norberg kinematics dataset"):
                WingPitchFlipProfile.from_cfd_point(
                    path, advance_ratio=0, hindwing_phase_difference_deg=180, wing="forewing"
                )

    def test_paper_reference_angle_pair_reproduces_approximately_twenty_thousand_degrees_per_second(self):
        # Wang & Sun discuss approximate hovering angles alpha_d≈50°,
        # alpha_u≈20°, U=2.5 m/s, c=0.0081 m, and Delta tau_r=3.36.
        # Physical chord-pitch excursion is 180 - alpha_d - alpha_u = 110°.
        profile = WingPitchFlipProfile(
            species_id="aeshna_juncea",
            dataset_id="paper-calibration-example",
            wing="forewing",
            frequency_hz=36.0,
            alpha_downstroke_deg=50.0,
            alpha_upstroke_deg=20.0,
            reference_speed_u_mps=2.5,
            reference_chord_c_m=0.0081,
            rotation_duration_delta_tau=3.36,
            flip_axis_fraction_from_leading_edge=0.24,
            translation_phase_offset_deg=0.0,
            advance_ratio=0.0,
            hindwing_phase_difference_deg=180.0,
            provenance_doi="10.1242/jeb.01852",
            provenance_url="https://doi.org/10.1242/jeb.01852",
        )
        self.assertAlmostEqual(profile.physical_pitch_excursion_deg, 110.0)
        self.assertAlmostEqual(profile.peak_pitch_rate_deg_s, 20208.994, delta=2.0)
        self.assertAlmostEqual(profile.peak_pitch_rate_deg_s / 20000.0, 1.01045, places=4)

    def test_eq7_pulse_has_zero_rate_at_ends_and_peak_at_midpoint(self):
        profile = self.profile()
        duration = profile.rotation_duration_seconds
        start = profile.sample(profile.cycle_period_seconds - duration / 2.0)
        middle = profile.sample(0.0)
        end = profile.sample(duration / 2.0)
        self.assertAlmostEqual(start.physical_pitch_deg, profile.upstroke_pitch_deg)
        self.assertAlmostEqual(start.pitch_rate_deg_s, 0.0, places=8)
        self.assertAlmostEqual(middle.physical_pitch_deg, 0.5 * (
            profile.upstroke_pitch_deg + profile.downstroke_pitch_deg
        ), places=8)
        self.assertAlmostEqual(middle.pitch_rate_deg_s, -profile.peak_pitch_rate_deg_s, places=6)
        self.assertAlmostEqual(end.physical_pitch_deg, profile.downstroke_pitch_deg)
        self.assertAlmostEqual(end.pitch_rate_deg_s, 0.0, places=8)
        self.assertTrue(start.flip_active and middle.flip_active and end.flip_active)

    def test_stroke_direction_changes_at_flip_midpoint(self):
        profile = self.profile()
        period = profile.cycle_period_seconds
        duration = profile.rotation_duration_seconds

        # Upstroke -> downstroke flip centered at t=0.
        before = profile.sample(period - duration * 0.25)
        after = profile.sample(duration * 0.25)
        self.assertEqual(before.stroke_direction, "upstroke")
        self.assertEqual(after.stroke_direction, "downstroke")

        # Downstroke -> upstroke flip centered at half a cycle.
        before = profile.sample(period / 2.0 - duration * 0.25)
        after = profile.sample(period / 2.0 + duration * 0.25)
        self.assertEqual(before.stroke_direction, "downstroke")
        self.assertEqual(after.stroke_direction, "upstroke")

    def test_pitch_is_constant_in_midstroke_and_attack_angle_matches_published_values(self):
        profile = self.profile()
        down = profile.sample(profile.cycle_period_seconds * 0.25)
        up = profile.sample(profile.cycle_period_seconds * 0.75)
        self.assertFalse(down.flip_active)
        self.assertFalse(up.flip_active)
        self.assertEqual(down.stroke_direction, "downstroke")
        self.assertEqual(up.stroke_direction, "upstroke")
        self.assertEqual(down.physical_pitch_deg, 52.0)
        self.assertEqual(up.physical_pitch_deg, 172.0)
        self.assertEqual(down.acute_plane_angle_deg, 52.0)
        self.assertEqual(up.acute_plane_angle_deg, 8.0)
        self.assertEqual(down.signed_angle_of_attack_deg, 52.0)
        self.assertEqual(up.signed_angle_of_attack_deg, 8.0)
        self.assertEqual(down.pitch_rate_deg_s, 0.0)
        self.assertEqual(up.pitch_rate_deg_s, 0.0)

    def test_down_to_up_flip_has_opposite_rate_sign(self):
        profile = self.profile()
        t_mid = profile.cycle_period_seconds / 2.0
        state = profile.sample(t_mid)
        self.assertEqual(state.flip_direction, "down_to_up")
        self.assertAlmostEqual(state.pitch_rate_deg_s, profile.peak_pitch_rate_deg_s, places=6)
        self.assertAlmostEqual(
            state.physical_pitch_deg,
            0.5 * (profile.downstroke_pitch_deg + profile.upstroke_pitch_deg),
            places=8,
        )

    def test_hindwing_lead_shifts_flip_schedule_by_published_phase(self):
        fore = self.profile(wing="forewing")
        hind = self.profile(wing="hindwing")
        self.assertEqual(fore.translation_phase_offset_deg, 0.0)
        self.assertEqual(hind.translation_phase_offset_deg, 180.0)
        self.assertEqual(fore.sample(0.0).flip_direction, "up_to_down")
        self.assertEqual(hind.sample(0.0).flip_direction, "down_to_up")
        self.assertAlmostEqual(fore.sample(0.0).pitch_rate_deg_s,
                               -hind.sample(0.0).pitch_rate_deg_s, places=8)

    def test_signed_attack_angle_uses_the_active_stroke_branch_during_flip(self):
        profile = self.profile()
        # At the up-to-down reversal midpoint, the physical chord pitch is
        # between its up/down endpoints. The branch changes at the reversal.
        reversal = profile.sample(0.0)
        self.assertEqual(reversal.stroke_direction, "downstroke")
        self.assertAlmostEqual(reversal.physical_pitch_deg, 112.0)
        self.assertAlmostEqual(reversal.acute_plane_angle_deg, 68.0)
        self.assertAlmostEqual(reversal.signed_angle_of_attack_deg, 112.0)

        # The opposite reversal is down-to-up, so its signed branch is 180-psi.
        opposite = profile.sample(profile.cycle_period_seconds / 2.0)
        self.assertEqual(opposite.stroke_direction, "upstroke")
        self.assertAlmostEqual(opposite.physical_pitch_deg, 112.0)
        self.assertAlmostEqual(opposite.acute_plane_angle_deg, 68.0)
        self.assertAlmostEqual(opposite.signed_angle_of_attack_deg, 68.0)

    def test_acute_plane_angle_remains_acute_during_physical_pitch_flip(self):
        profile = self.profile()
        for index in range(101):
            state = profile.sample(profile.rotation_duration_seconds * index / 100.0)
            self.assertGreaterEqual(state.acute_plane_angle_deg, 0.0)
            self.assertLessEqual(state.acute_plane_angle_deg, 90.0)

    def test_out_of_paper_grid_and_invalid_profiles_are_rejected(self):
        with self.assertRaises(ValueError):
            self.profile(advance_ratio=0.8)
        with self.assertRaises(ValueError):
            WingPitchFlipProfile(
                species_id="aeshna_juncea", dataset_id="bad", wing="other",
                frequency_hz=36, alpha_downstroke_deg=52, alpha_upstroke_deg=8,
                reference_speed_u_mps=2.5, reference_chord_c_m=0.0081,
                rotation_duration_delta_tau=3.36,
                flip_axis_fraction_from_leading_edge=0.24,
                translation_phase_offset_deg=0, advance_ratio=0,
                hindwing_phase_difference_deg=180,
                provenance_doi="", provenance_url="",
            )
        with self.assertRaises(ValueError):
            WingPitchFlipProfile(
                species_id="aeshna_juncea", dataset_id="bad", wing="forewing",
                frequency_hz=36, alpha_downstroke_deg=52, alpha_upstroke_deg=8,
                reference_speed_u_mps=2.5, reference_chord_c_m=0.0081,
                rotation_duration_delta_tau=8.0,
                flip_axis_fraction_from_leading_edge=0.24,
                translation_phase_offset_deg=0, advance_ratio=0,
                hindwing_phase_difference_deg=180,
                provenance_doi="", provenance_url="",
            )

    def test_negative_time_and_large_time_are_periodic(self):
        profile = self.profile()
        t = 0.003
        positive = profile.sample(t)
        negative_cycles = profile.sample(t - 4 * profile.cycle_period_seconds)
        positive_cycles = profile.sample(t + 5 * profile.cycle_period_seconds)
        self.assertAlmostEqual(positive.physical_pitch_deg, negative_cycles.physical_pitch_deg)
        self.assertAlmostEqual(positive.physical_pitch_deg, positive_cycles.physical_pitch_deg)
        self.assertAlmostEqual(positive.pitch_rate_deg_s, negative_cycles.pitch_rate_deg_s)
        self.assertAlmostEqual(positive.pitch_rate_deg_s, positive_cycles.pitch_rate_deg_s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
