#!/usr/bin/env python3
"""Ensure comparative odonate measurements are not transferred across species."""
import json
from pathlib import Path
import unittest

COMPARATORS = Path(__file__).with_name("comparative-flight-data.json")
SPECIES = Path(__file__).with_name("species-profiles.json")


class ComparativeFlightDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.comparators = json.loads(COMPARATORS.read_text(encoding="utf-8"))
        cls.species = json.loads(SPECIES.read_text(encoding="utf-8"))

    def test_registry_identifies_aeshna_cyanea_not_aeshna_juncea(self):
        self.assertEqual(self.comparators["schema_version"], 1)
        self.assertEqual(len(self.comparators["records"]), 1)
        record = self.comparators["records"][0]
        self.assertEqual(record["species_id"], "aeshna_cyanea")
        self.assertEqual(record["target_species_id"], "aeshna_juncea")
        self.assertIn("distinct species", record["taxonomic_relationship_to_target"])

    def test_free_flight_values_retain_species_and_condition(self):
        record = self.comparators["records"][0]
        measurements = record["measurements"]
        self.assertEqual(measurements["maximum_flight_velocity_lower_bound_mps"], 10.0)
        self.assertEqual(measurements["maximum_flight_velocity_comparison"], "greater_than")
        self.assertEqual(measurements["wingbeat_frequency_range_hz"], [29.0, 46.4])
        self.assertEqual(measurements["stroke_amplitude_deg"], 90.0)
        self.assertEqual(measurements["advance_ratio"], 3.42)
        self.assertIn("rapid, straight", record["flight_condition"].lower())
        self.assertIn("Rüppell and Hilfert (1993)", record["provenance"]["primary_comparison_table"])

    def test_comparator_is_not_inserted_into_aeshna_juncea_species_envelope(self):
        target = next(
            item for item in self.species["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        self.assertIsNone(target["flight_envelope_limits"])
        stored_ids = {item["dataset_id"] for item in target["datasets"]}
        self.assertNotIn(
            "aeshna_cyanea_rapid_straight_flight_ruppell_hilfert_1993",
            stored_ids,
        )

    def test_prohibited_uses_are_explicit(self):
        record = self.comparators["records"][0]
        self.assertIn("Aeshna juncea maximum airspeed", record["prohibited_uses"])
        self.assertTrue(any("not Aeshna juncea" in item for item in record["limitations"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
