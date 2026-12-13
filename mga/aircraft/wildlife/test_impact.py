#!/usr/bin/env python3
"""Tests for continuous sphere collision detection and point-impact mechanics."""
import math
import unittest

from impact import solve_point_impact, swept_sphere_contact


class WildlifeImpactTests(unittest.TestCase):
    def test_swept_spheres_detect_fast_crossing(self):
        contact = swept_sphere_contact(
            position_a_m=(-10, 0, 0),
            position_b_m=(0, 0, 0),
            velocity_a_mps=(20, 0, 0),
            velocity_b_mps=(0, 0, 0),
            radius_a_m=1,
            radius_b_m=1,
            step_seconds=1,
        )
        self.assertIsNotNone(contact)
        self.assertAlmostEqual(contact.time_seconds, 0.4)
        self.assertAlmostEqual(contact.normal_a_to_b[0], 1.0)

    def test_swept_spheres_ignore_objects_that_do_not_reach(self):
        contact = swept_sphere_contact(
            position_a_m=(-10, 5, 0),
            position_b_m=(0, 0, 0),
            velocity_a_mps=(20, 0, 0),
            velocity_b_mps=(0, 0, 0),
            radius_a_m=1,
            radius_b_m=1,
            step_seconds=1,
        )
        self.assertIsNone(contact)

    def test_perfectly_inelastic_equal_mass_impact(self):
        result = solve_point_impact(
            1, 1, (1, 0, 0), (-1, 0, 0), (1, 0, 0),
            restitution=0, friction_coefficient=0, contact_duration_s=0.01
        )
        self.assertTrue(result.approaching)
        self.assertAlmostEqual(result.velocity_a_after_mps[0], 0.0)
        self.assertAlmostEqual(result.velocity_b_after_mps[0], 0.0)
        self.assertAlmostEqual(result.dissipated_energy_j, 1.0)
        self.assertAlmostEqual(result.average_normal_force_n, 100.0)

    def test_momentum_is_conserved_for_wildlife_aircraft_mass_ratio(self):
        result = solve_point_impact(
            mass_a_kg=0.01,
            mass_b_kg=1000,
            velocity_a_mps=(70, 3, 0),
            velocity_b_mps=(0, 0, 0),
            normal_a_to_b=(1, 0, 0),
            restitution=0.05,
            friction_coefficient=0.2,
            contact_duration_s=0.002,
        )
        p_before = (0.01 * 70, 0.01 * 3, 0)
        p_after = tuple(
            0.01 * result.velocity_a_after_mps[i]
            + 1000 * result.velocity_b_after_mps[i]
            for i in range(3)
        )
        for actual, expected in zip(p_after, p_before):
            self.assertAlmostEqual(actual, expected, places=8)
        self.assertGreater(result.normal_impulse_ns, 0)
        self.assertGreater(result.average_contact_force_n, 0)
        self.assertGreaterEqual(result.dissipated_energy_j, 0)

    def test_separating_bodies_receive_no_impulse(self):
        result = solve_point_impact(
            1, 1, (-1, 0, 0), (1, 0, 0), (1, 0, 0)
        )
        self.assertFalse(result.approaching)
        self.assertEqual(result.normal_impulse_ns, 0)
        self.assertEqual(result.velocity_a_after_mps, (-1.0, 0.0, 0.0))
        self.assertEqual(result.velocity_b_after_mps, (1.0, 0.0, 0.0))

    def test_friction_impulse_is_coulomb_limited(self):
        result = solve_point_impact(
            1, 1, (1, 1, 0), (-1, -1, 0), (1, 0, 0),
            restitution=0, friction_coefficient=0.1
        )
        self.assertLessEqual(
            result.tangential_impulse_ns,
            0.1 * result.normal_impulse_ns + 1e-12
        )

    def test_invalid_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            solve_point_impact(0, 1, (0, 0, 0), (0, 0, 0), (1, 0, 0))
        with self.assertRaises(ValueError):
            solve_point_impact(1, 1, (0, 0, 0), (0, 0, 0), (0, 0, 0))
        with self.assertRaises(ValueError):
            solve_point_impact(1, 1, (0, 0, 0), (0, 0, 0), (1, 0, 0), restitution=1.2)
        with self.assertRaises(ValueError):
            swept_sphere_contact((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), -1, 1, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
