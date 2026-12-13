import unittest

from visual_profile import (
    DisplayGeometry, OcularProfile, VisualLodThresholds, resolve_lod, resolve_view,
)

DISPLAY = DisplayGeometry(530, 300, 1920, 1080, 650)


class VisualProfileTests(unittest.TestCase):
    def test_display_geometry_resolves_horizontal_and_vertical_fov(self):
        view = resolve_view(OcularProfile("default"), DISPLAY)
        self.assertGreater(view.horizontal_fov_deg, 0)
        self.assertGreater(view.vertical_fov_deg, 0)
        self.assertAlmostEqual(view.stereo_separation_m, 0.063)
        self.assertGreater(view.pixels_per_degree_horizontal, 0)

    def test_acuity_does_not_change_physical_display_fov(self):
        regular = resolve_view(OcularProfile("regular", 1.0), DISPLAY)
        sharp = resolve_view(OcularProfile("sharp", 1.5), DISPLAY)
        self.assertEqual(regular.horizontal_fov_deg, sharp.horizontal_fov_deg)

    def test_eye_point_and_ipd_set_user_pov(self):
        ocular = OcularProfile("calibrated", interpupillary_distance_mm=66,
                               eye_point_offset_m=(0.02, -0.01, 0.04))
        view = resolve_view(ocular, DISPLAY)
        self.assertAlmostEqual(view.stereo_separation_m, 0.066)
        self.assertEqual(view.eye_point_offset_m, (0.02, -0.01, 0.04))

    def test_scotopic_profile_only_uses_explicit_user_calibration(self):
        default = OcularProfile("default", 1.0)
        calibrated = OcularProfile("calibrated", 1.0, scotopic_acuity_decimal=1.2)
        self.assertEqual(default.acuity_for("scotopic"), 1.0)
        self.assertEqual(calibrated.acuity_for("scotopic"), 1.2)

    def test_better_acuity_retains_full_mesh_at_smaller_pixel_size(self):
        normal = OcularProfile("normal", photopic_acuity_decimal=1.0)
        sharp = OcularProfile("sharp", photopic_acuity_decimal=1.5)
        args = dict(range_m=100, angular_diameter_deg=0.30, eccentricity_deg=0,
                    illumination="photopic", display=DISPLAY)
        a = resolve_lod(ocular=normal, **args)
        b = resolve_lod(ocular=sharp, **args)
        self.assertEqual(a.lod, "simplified_mesh")
        self.assertEqual(b.lod, "full_mesh")

    def test_sprite_requires_far_distance_and_tiny_projection(self):
        ocular = OcularProfile("default")
        thresholds = VisualLodThresholds(far_sprite_min_distance_m=500)
        near = resolve_lod(range_m=100, angular_diameter_deg=0.015,
                           eccentricity_deg=0, illumination="photopic",
                           ocular=ocular, display=DISPLAY, thresholds=thresholds)
        far = resolve_lod(range_m=1000, angular_diameter_deg=0.015,
                          eccentricity_deg=0, illumination="photopic",
                          ocular=ocular, display=DISPLAY, thresholds=thresholds)
        self.assertNotEqual(near.lod, "far_sprite")
        self.assertEqual(far.lod, "far_sprite")

    def test_large_object_stays_mesh_even_at_far_range(self):
        result = resolve_lod(range_m=3000, angular_diameter_deg=0.25,
                             eccentricity_deg=0, illumination="photopic",
                             ocular=OcularProfile("default"), display=DISPLAY)
        self.assertNotEqual(result.lod, "far_sprite")

    def test_glare_tuning_only_changes_visual_postprocessing(self):
        low = resolve_view(OcularProfile("low", glare_sensitivity=0.1), DISPLAY)
        high = resolve_view(OcularProfile("high", glare_sensitivity=0.9), DISPLAY)
        self.assertEqual(low.horizontal_fov_deg, high.horizontal_fov_deg)
        self.assertLess(high.glare_reduction_gain, low.glare_reduction_gain)

    def test_bad_values_are_rejected(self):
        with self.assertRaises(ValueError):
            OcularProfile("bad", photopic_acuity_decimal=0)
        with self.assertRaises(ValueError):
            OcularProfile("bad", glare_sensitivity=2)
        with self.assertRaises(ValueError):
            DisplayGeometry(530, 300, 0, 1080, 650)


if __name__ == "__main__":
    unittest.main(verbosity=2)
