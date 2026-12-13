import math
import unittest

from world_visibility import (
    KNOT_TO_MPS,
    forward_lookahead_s,
    geometric_horizon_m,
    usable_world_range_m,
)


class WorldVisibilityTests(unittest.TestCase):
    def test_100000_ft_agl_geometric_horizon(self):
        horizon_km = geometric_horizon_m(100_000 * 0.3048) / 1000
        self.assertAlmostEqual(horizon_km, 623.9, delta=0.2)

    def test_elevated_target_adds_its_horizon(self):
        self.assertGreater(
            geometric_horizon_m(30_480, 3000),
            geometric_horizon_m(30_480, 0),
        )

    def test_4_3_effective_radius_is_an_explicit_approximation(self):
        plain = geometric_horizon_m(30_480)
        refracted = geometric_horizon_m(30_480, effective_radius_factor=4 / 3)
        self.assertAlmostEqual(refracted / plain, math.sqrt(4 / 3), delta=0.0005)

    def test_weather_and_loaded_world_limit_geometry(self):
        result = usable_world_range_m(
            geometric_horizon_m_value=623_900,
            atmospheric_visibility_m=45_000,
            streamed_world_range_m=200_000,
        )
        self.assertEqual(result, 45_000)

    def test_1000_kt_view_time_to_horizon(self):
        horizon = geometric_horizon_m(100_000 * 0.3048)
        self.assertAlmostEqual(forward_lookahead_s(horizon, 1000) / 60, 20.2, delta=0.1)
        self.assertAlmostEqual(1000 * KNOT_TO_MPS, 514.444, places=3)

    def test_rejects_negative_and_zero_invalid_inputs(self):
        with self.assertRaises(ValueError):
            geometric_horizon_m(-1)
        with self.assertRaises(ValueError):
            forward_lookahead_s(10, 0)
        with self.assertRaises(ValueError):
            usable_world_range_m(
                geometric_horizon_m_value=1,
                atmospheric_visibility_m=0,
                streamed_world_range_m=1,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
