"""Regression tests for steady-state acceptance logic."""
import math
import unittest

from acceptance import evaluate_steady_window


def stable_samples(mach=1.25, altitude=40000.0, qbar=1200.0, seconds=90):
    return [
        (float(t), mach + 0.0005 * math.sin(t / 5.0),
         altitude + 10.0 * math.sin(t / 7.0),
         qbar + 2.0 * math.sin(t / 4.0))
        for t in range(seconds + 1)
    ]


class SteadyWindowTests(unittest.TestCase):
    def test_stable_window_passes(self):
        result = evaluate_steady_window(stable_samples())
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result["duration_s"], 58.8)
        self.assertAlmostEqual(result["mean_mach"], 1.25, places=3)

    def test_transient_peak_is_not_a_steady_result(self):
        rows = [(float(t), 0.8 + t * 0.01, 40000.0, 1200.0) for t in range(91)]
        self.assertIsNone(evaluate_steady_window(rows))

    def test_altitude_drift_blocks_window(self):
        rows = [(float(t), 1.25, 40000.0 + t * 4.0, 1200.0) for t in range(91)]
        self.assertIsNone(evaluate_steady_window(rows))

    def test_dynamic_pressure_drift_blocks_window(self):
        rows = [(float(t), 1.25, 40000.0, 1200.0 + t * 2.0) for t in range(91)]
        self.assertIsNone(evaluate_steady_window(rows))

    def test_large_sample_gap_blocks_window(self):
        rows = [(float(t), 1.25, 40000.0, 1200.0) for t in range(61)]
        rows[30] = (40.0, 1.25, 40000.0, 1200.0)
        self.assertIsNone(evaluate_steady_window(rows))

    def test_non_finite_sample_blocks_window(self):
        rows = stable_samples()
        rows[55] = (55.0, float("nan"), 40000.0, 1200.0)
        self.assertIsNone(evaluate_steady_window(rows))

    def test_missing_coverage_blocks_window(self):
        self.assertIsNone(evaluate_steady_window(stable_samples(seconds=40)))

    def test_duplicate_time_blocks_window(self):
        rows = stable_samples()
        rows[20] = rows[19]
        self.assertIsNone(evaluate_steady_window(rows))


if __name__ == "__main__":
    unittest.main(verbosity=2)
