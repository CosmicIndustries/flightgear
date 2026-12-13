#!/usr/bin/env python3
"""Unit tests for the standalone synthetic airborne weather-radar solver."""
import unittest

from radar import RadarConfig, StormCell, scan_azimuth, sweep_volume


def config(**overrides):
    values = dict(
        own_altitude_m=1000.0,
        heading_deg_true=0.0,
        azimuth_offset_deg=0.0,
        tilt_deg=0.0,
        max_range_m=10000.0,
        gate_size_m=500.0,
        horizontal_beamwidth_deg=3.0,
        vertical_beamwidth_deg=3.0,
    )
    values.update(overrides)
    return RadarConfig(**values)


def returns(gates):
    return [gate.echo for gate in gates if gate.echo is not None]


class WeatherRadarTests(unittest.TestCase):
    def test_northbound_beam_detects_cell_and_reports_range_gate(self):
        cell = StormCell(0, 5000, 400, 500, 2500, 42, cell_id="north")
        echoes = returns(scan_azimuth([cell], config()))
        self.assertTrue(echoes)
        self.assertTrue(any(e.source_cell_id == "north" for e in echoes))
        self.assertTrue(all(0 <= e.range_start_m < e.range_end_m <= 10000 for e in echoes))

    def test_eastbound_sweep_detects_east_cell(self):
        cell = StormCell(5000, 0, 400, 500, 2500, 35, cell_id="east")
        echoes = returns(scan_azimuth([cell], config(azimuth_offset_deg=90)))
        self.assertTrue(any(e.source_cell_id == "east" for e in echoes))

    def test_wrong_azimuth_does_not_show_off_axis_cell(self):
        cell = StormCell(5000, 0, 100, 500, 2500, 45, cell_id="east")
        self.assertEqual(returns(scan_azimuth([cell], config())), [])

    def test_horizontal_beamwidth_can_reach_nearby_off_axis_cell(self):
        cell = StormCell(200, 5000, 100, 500, 2500, 38, cell_id="edge")
        narrow = returns(scan_azimuth([cell], config(horizontal_beamwidth_deg=1)))
        wide = returns(scan_azimuth([cell], config(horizontal_beamwidth_deg=5)))
        self.assertEqual(narrow, [])
        self.assertTrue(any(e.source_cell_id == "edge" for e in wide))

    def test_tilt_controls_vertical_intersection(self):
        cell = StormCell(0, 7000, 500, 2400, 3600, 40, cell_id="aloft")
        flat = returns(scan_azimuth([cell], config()))
        up_tilt = returns(scan_azimuth([cell], config(tilt_deg=10)))
        self.assertEqual(flat, [])
        self.assertTrue(any(e.source_cell_id == "aloft" for e in up_tilt))

    def test_two_way_attenuation_reduces_downrange_return(self):
        near = StormCell(
            0, 2000, 500, 500, 2500, 35,
            attenuation_db_per_km=8, cell_id="near"
        )
        far = StormCell(
            0, 5000, 500, 500, 2500, 55,
            attenuation_db_per_km=0, cell_id="far"
        )
        echoes = returns(scan_azimuth([near, far], config()))
        far_echoes = [e for e in echoes if e.source_cell_id == "far"]
        self.assertTrue(far_echoes)
        self.assertGreater(far_echoes[0].two_way_attenuation_db, 0)
        self.assertLess(far_echoes[0].received_reflectivity_dbz, 55)

    def test_cloud_only_or_empty_volume_has_no_weather_return(self):
        self.assertEqual(returns(scan_azimuth([], config())), [])

    def test_category_and_hydrometeor_are_preserved(self):
        cell = StormCell(0, 4000, 300, 500, 2500, 32, hydrometeor="hail")
        echo = returns(scan_azimuth([cell], config()))[0]
        self.assertEqual(echo.category, "moderate")
        self.assertEqual(echo.hydrometeor, "hail")

    def test_sweep_preserves_requested_cut_order_and_is_repeatable(self):
        cell = StormCell(0, 5000, 400, 500, 2500, 42, cell_id="north")
        a = sweep_volume([cell], config(), [-30, 0, 30])
        b = sweep_volume([cell], config(), [-30, 0, 30])
        self.assertEqual(a, b)
        self.assertEqual([item[0] for item in a], [-30.0, 0.0, 30.0])
        self.assertTrue(returns(a[1][1]))

    def test_invalid_cell_and_radar_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            StormCell(0, 1000, 0, 0, 100, 30)
        with self.assertRaises(ValueError):
            StormCell(0, 1000, 100, 200, 100, 30)
        with self.assertRaises(ValueError):
            StormCell(0, 1000, 100, 0, 100, 90)
        with self.assertRaises(ValueError):
            config(tilt_deg=40)
        with self.assertRaises(ValueError):
            config(gate_size_m=0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
