#!/usr/bin/env python3
"""Standard-library regression tests for next-gen aerodynamic coefficient tables.

Run from this directory:
    python3 -m unittest discover -s . -p 'test_*.py' -v

The coefficient curves are empirical JSBSim inputs, not CFD or flight-test data.
The parameter cases below mirror the current concept-aircraft aero dictionaries
in build.py so table-generation invariants are checked across the fleet.
"""
import math
import os
import sys
import unittest

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import fdmgen


# (aircraft, CLa, alpha_stall_deg, CLmax, CL0)
AIRCRAFT_CASES = (
    ("B-21", 3.8, 17.0, 1.10, 0.0),
    ("RQ-180", 4.6, 15.0, 1.25, 0.05),
    ("F-47", 3.2, 28.0, 1.45, 0.0),
    ("SR-72", 2.4, 30.0, 1.15, 0.0),
    ("YFQ-42A", 3.4, 22.0, 1.25, 0.0),
    ("YFQ-44A", 3.8, 18.0, 1.15, 0.0),
    ("F/A-XX", 3.3, 28.0, 1.50, 0.0),
    ("X-59", 2.7, 20.0, 1.05, 0.0),
    ("X-66A", 3.4, 20.0, 1.10, 0.0),
    ("X-57", 5.4, 14.0, 1.60, 0.25),
    ("Vectis", 5.6, 14.0, 1.45, 0.25),
)


class LiftTableRegressionTests(unittest.TestCase):
    @staticmethod
    def alpha_map(rows):
        return {round(math.degrees(alpha), 6): cl for alpha, cl in rows}

    @staticmethod
    def spec(cla=5.5, stall=12.0, clmax=1.4, cl0=0.0):
        return {
            "CLa": cla,
            "alpha_stall": stall,
            "CLmax": clmax,
            "CL0": cl0,
        }

    def test_each_aircraft_has_exact_stall_knots_and_positive_clmax(self):
        for name, cla, stall, clmax, cl0 in AIRCRAFT_CASES:
            with self.subTest(aircraft=name):
                rows, _ = fdmgen.cl_tables(self.spec(cla, stall, clmax, cl0))
                angles = self.alpha_map(rows)
                self.assertIn(stall, angles)
                self.assertIn(-stall, angles)
                self.assertAlmostEqual(angles[stall], clmax, places=6)

    def test_zero_angle_lift_equals_cl0(self):
        rows, _ = fdmgen.cl_tables(self.spec(cl0=0.12))
        self.assertAlmostEqual(self.alpha_map(rows)[0.0], 0.12, places=6)

    def test_small_angle_slope_matches_configured_cla(self):
        params = self.spec(cla=5.5, stall=12.0, clmax=1.4, cl0=0.1)
        alpha_stall = math.radians(params["alpha_stall"])
        clmin = params["CL0"] - params["CLa"] * alpha_stall
        epsilon = 1e-9
        positive = fdmgen._cl_at_alpha(
            epsilon, params["CLa"], alpha_stall, params["CLmax"], clmin, params["CL0"]
        )
        negative = fdmgen._cl_at_alpha(
            -epsilon, params["CLa"], alpha_stall, params["CLmax"], clmin, params["CL0"]
        )
        slope = (positive - negative) / (2.0 * epsilon)
        self.assertAlmostEqual(slope, params["CLa"], places=5)

    def test_cl0_influences_the_curve_across_the_old_twenty_degree_cutoff(self):
        no_offset = self.spec(cla=3.3, stall=28.0, clmax=1.5, cl0=0.0)
        with_offset = self.spec(cla=3.3, stall=28.0, clmax=1.5, cl0=0.1)
        base = self.alpha_map(fdmgen.cl_tables(no_offset)[0])
        shifted = self.alpha_map(fdmgen.cl_tables(with_offset)[0])
        self.assertGreater(shifted[20.0] - base[20.0], 0.0)
        self.assertGreater(shifted[25.0] - base[25.0], 0.0)

    def test_curve_is_continuous_at_twenty_degrees(self):
        alpha_stall = math.radians(28.0)
        clmin = -3.3 * alpha_stall
        at = math.radians(20.0)
        epsilon = 1e-7
        left = fdmgen._cl_at_alpha(at - epsilon, 3.3, alpha_stall, 1.5, clmin, 0.1)
        right = fdmgen._cl_at_alpha(at + epsilon, 3.3, alpha_stall, 1.5, clmin, 0.1)
        self.assertLess(abs(right - left), 1e-5)

    def test_post_stall_lift_decays_smoothly_to_zero(self):
        rows, _ = fdmgen.cl_tables(self.spec(cla=5.5, stall=12.0, clmax=1.4))
        angles = self.alpha_map(rows)
        self.assertAlmostEqual(angles[90.0], 0.0, places=6)
        self.assertAlmostEqual(angles[-90.0], 0.0, places=6)
        positive = [angles[x] for x in (12.0, 20.0, 30.0, 45.0, 60.0, 90.0)]
        negative = [angles[x] for x in (-12.0, -20.0, -30.0, -45.0, -60.0, -90.0)]
        self.assertTrue(all(a >= b for a, b in zip(positive, positive[1:])))
        self.assertTrue(all(a <= b for a, b in zip(negative, negative[1:])))

    def test_uncambered_consistent_curve_is_antisymmetric(self):
        stall = math.radians(12.0)
        clmax = 5.5 * stall
        params = self.spec(cla=5.5, stall=12.0, clmax=clmax, cl0=0.0)
        rows, _ = fdmgen.cl_tables(params)
        angles = self.alpha_map(rows)
        for degrees in (5.0, 10.0, 12.0, 20.0, 30.0, 45.0, 60.0):
            with self.subTest(angle=degrees):
                self.assertAlmostEqual(angles[-degrees], -angles[degrees], places=6)

    def test_generated_tables_are_finite_sorted_and_mach_bounded(self):
        rows, mach_rows = fdmgen.cl_tables(self.spec(cl0=0.1))
        self.assertEqual([a for a, _ in rows], sorted(a for a, _ in rows))
        self.assertEqual([m for m, _ in mach_rows], sorted(m for m, _ in mach_rows))
        for alpha, cl in rows:
            self.assertTrue(math.isfinite(alpha))
            self.assertTrue(math.isfinite(cl))
        for mach, factor in mach_rows:
            self.assertTrue(math.isfinite(mach))
            self.assertTrue(math.isfinite(factor))
            self.assertGreater(factor, 0.0)
            self.assertLessEqual(factor, 1.5)

    def test_invalid_stall_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            fdmgen.cl_tables(self.spec(stall=90.0))
        with self.assertRaises(ValueError):
            fdmgen.cl_tables(self.spec(cla=0.0))


if __name__ == "__main__":
    unittest.main()
