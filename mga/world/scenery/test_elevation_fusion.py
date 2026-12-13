import unittest

from elevation_fusion import (
    SurfaceSample, VerticalReference, normalize_height, estimate_ground_bias,
    derive_canopy_height, require_ground_elevation,
)


NAVD88 = "NAVD88"
FRAME = "NAD83(2011)-epoch-2010.00"
GEOID = "GEOID18"
ORTHO = VerticalReference("orthometric", NAVD88, FRAME)


def sample(
    sample_id, x, y, height, sensor, measurement, *,
    ref=ORTHO, uncertainty=0.2, source="lidar-a", geoid_n=None,
):
    return SurfaceSample(
        sample_id=sample_id, x_m=x, y_m=y, height_m=height,
        sensor=sensor, measurement=measurement, vertical_reference=ref,
        uncertainty_m=uncertainty, acquisition_date="2026-06-01",
        source_id=source, geoid_separation_m=geoid_n,
    )


class ElevationFusionTests(unittest.TestCase):
    def test_gnss_ellipsoid_height_converts_to_orthometric_with_geoid(self):
        gnss_ref = VerticalReference("ellipsoidal", "GRS80-ellipsoid", FRAME, GEOID)
        gnss = sample(
            "gps-1", 100, 100, 121.4, "gnss", "gnss_control",
            ref=gnss_ref, geoid_n=31.4, uncertainty=0.03, source="rtk-survey",
        )
        normalized = normalize_height(
            gnss, target_vertical_datum=NAVD88,
            target_reference_frame=FRAME, required_geoid_model=GEOID,
        )
        self.assertAlmostEqual(normalized.height_m, 90.0)
        self.assertEqual(normalized.target_vertical_datum, NAVD88)

    def test_rejects_wrong_gnss_reference_frame_and_missing_geoid(self):
        ref = VerticalReference("ellipsoidal", "WGS84-ellipsoid", "WGS84", GEOID)
        wrong = sample("gps-wrong", 0, 0, 100, "gnss", "gnss_control", ref=ref, geoid_n=30)
        with self.assertRaisesRegex(ValueError, "reference-frame mismatch"):
            normalize_height(
                wrong, target_vertical_datum=NAVD88,
                target_reference_frame=FRAME, required_geoid_model=GEOID,
            )
        right_ref = VerticalReference("ellipsoidal", "GRS80-ellipsoid", FRAME, GEOID)
        missing = sample("gps-missing", 0, 0, 100, "gnss", "gnss_control", ref=right_ref)
        with self.assertRaisesRegex(ValueError, "geoid separation"):
            normalize_height(
                missing, target_vertical_datum=NAVD88,
                target_reference_frame=FRAME, required_geoid_model=GEOID,
            )

    def test_refuses_implicit_conversion_between_orthometric_datums(self):
        other = sample(
            "dem-other", 0, 0, 20, "lidar", "lidar_ground",
            ref=VerticalReference("orthometric", "EGM2008", FRAME),
        )
        with self.assertRaisesRegex(ValueError, "datum mismatch"):
            normalize_height(
                other, target_vertical_datum=NAVD88, target_reference_frame=FRAME
            )

    def test_lidar_canopy_top_minus_ground_returns_tree_height(self):
        top = sample("top", 50, 50, 143, "lidar", "lidar_canopy_top")
        ground = sample("ground", 50.4, 50.2, 121, "lidar", "lidar_ground")
        result = derive_canopy_height(
            top, ground, target_vertical_datum=NAVD88, target_reference_frame=FRAME
        )
        self.assertAlmostEqual(result.canopy_height_m, 22.0)
        self.assertGreater(result.uncertainty_m, 0.2)

    def test_rejects_noncoincident_canopy_ground_pairs(self):
        top = sample("top", 50, 50, 140, "lidar", "lidar_canopy_top")
        ground = sample("ground", 54, 50, 120, "lidar", "lidar_ground")
        with self.assertRaisesRegex(ValueError, "apart"):
            derive_canopy_height(
                top, ground, target_vertical_datum=NAVD88,
                target_reference_frame=FRAME, max_horizontal_separation_m=2,
            )

    def test_radar_surface_or_backscatter_cannot_be_used_as_bare_earth(self):
        radar_surface = sample("sar-1", 0, 0, 120, "sar", "sar_surface_elevation")
        backscatter = sample("sar-2", 0, 0, -8, "sar", "sar_backscatter")
        for item in (radar_surface, backscatter):
            with self.subTest(measurement=item.measurement):
                with self.assertRaises(ValueError):
                    require_ground_elevation(item)

    def test_gnss_controls_correct_source_bias_only_after_minimum_unique_matches(self):
        controls = [
            sample(f"gps-{i}", i * 10, 0, 100.0 + i * 0.01, "gnss", "gnss_control", source="rtk")
            for i in range(4)
        ]
        source = [
            sample(f"lidar-{i}", i * 10 + 0.2, 0.1, 99.0 + i * 0.01, "lidar", "lidar_ground")
            for i in range(4)
        ]
        normalized_controls = [
            normalize_height(
                item, target_vertical_datum=NAVD88, target_reference_frame=FRAME
            )
            for item in controls
        ]
        normalized_source = [
            normalize_height(
                item, target_vertical_datum=NAVD88, target_reference_frame=FRAME
            )
            for item in source
        ]
        correction = estimate_ground_bias(
            gnss_controls=normalized_controls, source_ground=normalized_source,
            source_sensor="lidar", source_id="lidar-a",
            target_vertical_datum=NAVD88, max_match_distance_m=1,
        )
        self.assertAlmostEqual(correction.bias_to_add_m, 1.0, places=5)
        fixed = correction.apply(normalized_source[0])
        self.assertAlmostEqual(fixed.height_m, 100.0)

    def test_gnss_control_points_cannot_be_reused_for_multiple_matches(self):
        controls = [
            sample(f"gps-{i}", 0.1 * i, 0, 10, "gnss", "gnss_control", source="rtk")
            for i in range(4)
        ]
        source = [
            sample("one-lidar", 0, 0, 9, "lidar", "lidar_ground")
        ]
        normalized_controls = [
            normalize_height(
                item, target_vertical_datum=NAVD88, target_reference_frame=FRAME
            )
            for item in controls
        ]
        normalized_source = [
            normalize_height(
                item, target_vertical_datum=NAVD88, target_reference_frame=FRAME
            )
            for item in source
        ]
        with self.assertRaisesRegex(ValueError, "unique GNSS/source matches"):
            estimate_ground_bias(
                gnss_controls=normalized_controls, source_ground=normalized_source,
                source_sensor="lidar", source_id="lidar-a",
                target_vertical_datum=NAVD88, max_match_distance_m=5,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
