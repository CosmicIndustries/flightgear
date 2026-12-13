#!/usr/bin/env python3
"""Tests for geodetic FlightGear-to-synthetic-radar input adaptation."""
import unittest

from flightgear_adapter import (
    FlightGearState,
    GeographicStormCell,
    SyntheticWeatherScenario,
    geographic_to_local_enu,
    localize_scenario,
    prepare_scan_inputs,
)
from radar import scan_azimuth


def make_scenario(cell):
    return SyntheticWeatherScenario(
        scenario_id="unit-test",
        created_at_utc="2026-12-13T00:00:00Z",
        cells=(cell,),
    )


class FlightGearAdapterTests(unittest.TestCase):
    def test_property_snapshot_converts_feet_to_meters_and_keeps_heading(self):
        state = FlightGearState.from_properties({
            "/position/latitude-deg": 0.0,
            "/position/longitude-deg": 0.0,
            "/position/altitude-ft": 3280.839895,
            "/orientation/heading-deg": 91.0,
        })
        self.assertAlmostEqual(state.altitude_m, 1000.0, places=4)
        self.assertEqual(state.heading_deg_true, 91.0)

    def test_property_snapshot_requires_all_four_same_snapshot_values(self):
        with self.assertRaises(KeyError):
            FlightGearState.from_properties({
                "/position/latitude-deg": 0.0,
                "/position/longitude-deg": 0.0,
                "/position/altitude-ft": 1000.0,
            })

    def test_geodetic_transform_has_expected_east_north_signs(self):
        east, north = geographic_to_local_enu(0.0, 0.0, 0.0, 0.01)
        self.assertGreater(east, 1100.0)
        self.assertLess(east, 1120.0)
        self.assertAlmostEqual(north, 0.0, delta=0.01)

        east, north = geographic_to_local_enu(0.0, 0.0, 0.01, 0.0)
        self.assertAlmostEqual(east, 0.0, delta=0.01)
        self.assertGreater(north, 1100.0)
        self.assertLess(north, 1120.0)

    def test_antimeridian_wrap_uses_short_eastward_path(self):
        east, north = geographic_to_local_enu(0.0, 179.99, 0.0, -179.99)
        self.assertGreater(east, 2000.0)
        self.assertLess(east, 2300.0)
        self.assertAlmostEqual(north, 0.0, delta=0.1)

    def test_localized_cells_preserve_vertical_and_weather_truth_fields(self):
        aircraft = FlightGearState(0.0, 0.0, 1000.0, 90.0)
        cell = GeographicStormCell(
            latitude_deg=0.0, longitude_deg=0.045, radius_m=500.0,
            base_altitude_m=500.0, top_altitude_m=2500.0,
            reflectivity_dbz=42.0, hydrometeor="hail", cell_id="east-cell",
        )
        localized = localize_scenario(make_scenario(cell), aircraft)
        self.assertEqual(len(localized), 1)
        self.assertGreater(localized[0].east_m, 4900.0)
        self.assertLess(localized[0].east_m, 5100.0)
        self.assertAlmostEqual(localized[0].north_m, 0.0, delta=0.1)
        self.assertEqual(localized[0].hydrometeor, "hail")
        self.assertEqual(localized[0].cell_id, "east-cell")

    def test_prepared_scan_uses_aircraft_state_not_stale_values(self):
        aircraft = FlightGearState(0.0, 0.0, 1000.0, 90.0)
        cell = GeographicStormCell(
            latitude_deg=0.0, longitude_deg=0.045, radius_m=500.0,
            base_altitude_m=500.0, top_altitude_m=2500.0,
            reflectivity_dbz=42.0, cell_id="east-cell",
        )
        cells, config = prepare_scan_inputs(
            make_scenario(cell), aircraft, max_range_m=10000.0, gate_size_m=500.0,
        )
        self.assertEqual(config.own_altitude_m, 1000.0)
        self.assertEqual(config.heading_deg_true, 90.0)
        self.assertTrue(scan_azimuth(cells, config))

    def test_only_explicitly_synthetic_scenarios_are_accepted(self):
        payload = {
            "schema_version": 1, "source": "flightgear-rain-norm",
            "scenario_id": "bad", "created_at_utc": "2026-12-13T00:00:00Z",
            "cells": [],
        }
        with self.assertRaises(ValueError):
            SyntheticWeatherScenario.from_mapping(payload)

    def test_scenario_schema_rejects_unknown_or_ambiguous_fields(self):
        payload = {
            "schema_version": 1, "source": "synthetic",
            "scenario_id": "test", "created_at_utc": "2026-12-13T00:00:00Z",
            "cells": [], "rain_norm": 0.7,
        }
        with self.assertRaises(ValueError):
            SyntheticWeatherScenario.from_mapping(payload)

    def test_scenario_timestamp_must_be_timezone_aware_utc(self):
        with self.assertRaises(ValueError):
            SyntheticWeatherScenario(
                scenario_id="naive", created_at_utc="2026-12-13T00:00:00",
                cells=(),
            )
        with self.assertRaises(ValueError):
            SyntheticWeatherScenario(
                scenario_id="non-utc",
                created_at_utc="2026-12-13T01:00:00+01:00", cells=(),
            )

    def test_invalid_geographic_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            FlightGearState(91.0, 0.0, 1000.0, 0.0)
        with self.assertRaises(ValueError):
            GeographicStormCell(
                latitude_deg=0.0, longitude_deg=181.0, radius_m=500.0,
                base_altitude_m=100.0, top_altitude_m=1000.0, reflectivity_dbz=30.0,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
