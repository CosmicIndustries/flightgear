#!/usr/bin/env python3
"""Validate source provenance and units in the ambient wildlife species registry."""
import json
from pathlib import Path
import unittest

REGISTRY = Path(__file__).with_name("species-profiles.json")


class SpeciesProfileRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(REGISTRY.read_text(encoding="utf-8"))

    def test_registry_schema_and_species_ids(self):
        self.assertEqual(self.payload["schema_version"], 1)
        species = self.payload["species"]
        identifiers = [item["species_id"] for item in species]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.assertEqual(set(identifiers), {"passer_domesticus", "aeshna_juncea"})

    def test_all_datasets_have_traceable_provenance(self):
        allowed = {
            "published_measurement",
            "secondary_reproduction_of_published_measurement",
            "published_kinematics_reproduced_in_computational_study",
            "published_computational_model_cases",
            "published_model_output",
        }
        for species in self.payload["species"]:
            for dataset in species["datasets"]:
                provenance = dataset["provenance"]
                self.assertIn(provenance["type"], allowed)
                self.assertTrue(provenance.get("url"))
                self.assertTrue(
                    provenance.get("doi")
                    or provenance.get("original_source")
                    or provenance.get("bibliographic_reference")
                )

    def test_flight_envelopes_remain_unset_until_properly_sourced(self):
        for species in self.payload["species"]:
            self.assertIsNone(species["flight_envelope_limits"])
            self.assertTrue(species["flight_envelope_status"].startswith("not_established"))
            self.assertGreater(len(species["not_yet_sourced"]), 0)

    def test_sparrow_morphology_and_takeoff_data_keep_distinct_provenance(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "passer_domesticus"
        )
        datasets = {item["dataset_id"]: item for item in species["datasets"]}
        modern = datasets["crawford_2026_untagged_takeoff"]
        self.assertEqual(modern["body_mass_sample_size"], 84)
        self.assertEqual(modern["wingbeat_frequency_sample_size"], 82)
        self.assertAlmostEqual(modern["body_mass_mean_kg"], 0.0246)
        self.assertEqual(modern["wingbeat_frequency_mean_hz"], 22.4)
        self.assertEqual(modern["wingbeat_frequency_95_ci_hz"], [21.9, 22.9])
        legacy = datasets["savile_1957_table_reproduced_by_nasa"]
        self.assertAlmostEqual(legacy["mass_kg"], 0.0276)
        self.assertAlmostEqual(legacy["wing_area_m2"], 0.01)
        self.assertEqual(
            legacy["provenance"]["type"],
            "secondary_reproduction_of_published_measurement",
        )

    def test_sparrow_takeoff_velocity_is_not_treated_as_cruise_or_max_speed(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "passer_domesticus"
        )
        dataset = next(
            item for item in species["datasets"]
            if item["dataset_id"] == "crawford_2026_untagged_takeoff_velocity"
        )
        self.assertAlmostEqual(dataset["glue_group_mean_velocity_mps"], 2.64)
        self.assertAlmostEqual(dataset["harness_group_mean_velocity_mps"], 2.65)
        self.assertEqual(dataset["glue_group_n"], 39)
        self.assertEqual(dataset["harness_group_n"], 43)
        self.assertTrue(any("not steady cruise" in item for item in dataset["limitations"]))
        self.assertIsNone(species["flight_envelope_limits"])

    def test_dragonfly_hover_kinematics_not_mislabeled_as_forward_flight(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        kinematics = species["datasets"][0]
        self.assertIn("hovering", kinematics["condition"].lower())
        self.assertEqual(kinematics["wingbeat_frequency_hz"], 36.0)
        self.assertEqual(kinematics["hindwing_lead_phase_deg"], 180.0)
        self.assertEqual(kinematics["stroke_plane_angle_deg"], 60.0)
        self.assertEqual(kinematics["stroke_amplitude_phi_deg"], 69.0)
        self.assertEqual(kinematics["mean_flapping_angle_forewing_deg"], 5.5)
        self.assertEqual(kinematics["mean_flapping_angle_hindwing_deg"], 17.5)
        self.assertNotIn("stroke_angle_range_deg", kinematics)
        self.assertTrue(any("forward-flight" in item for item in species["not_yet_sourced"]))

    def test_forward_flight_cfd_cases_are_not_species_speed_limits(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        model = next(
            item for item in species["datasets"]
            if item["dataset_id"] == "wang_sun_2005_forward_flight_cfd_cases"
        )
        self.assertEqual(model["modeled_forward_flow_speed_range_mps"], [0.0, 3.1])
        self.assertEqual(
            model["modeled_forward_flow_speeds_mps"],
            [0.0, 0.62, 1.23, 1.85, 2.47, 3.08],
        )
        self.assertEqual(
            model["body_drag_coefficient_table_source"]["source_species"],
            "Sympetrum sanguineum",
        )
        self.assertEqual(len(model["balance_solution_samples"]), 24)
        for sample in model["balance_solution_samples"]:
            self.assertIn(sample["hindwing_phase_difference_deg"], [180, 90, 60, 0])
            self.assertIn(sample["advance_ratio"], [0, 0.15, 0.30, 0.45, 0.60, 0.75])
            self.assertGreater(sample["mean_vertical_force_coefficient"], 1.0)
            for component in (
                "mean_vertical_force_coefficient_forewing",
                "mean_vertical_force_coefficient_hindwing",
                "mean_thrust_coefficient_forewing",
                "mean_thrust_coefficient_hindwing",
            ):
                self.assertIn(component, sample)
            self.assertAlmostEqual(
                sample["mean_vertical_force_coefficient_forewing"]
                + sample["mean_vertical_force_coefficient_hindwing"],
                sample["mean_vertical_force_coefficient"],
                delta=0.011,
            )
            self.assertAlmostEqual(
                sample["mean_thrust_coefficient_forewing"]
                + sample["mean_thrust_coefficient_hindwing"],
                sample["mean_thrust_coefficient"],
                delta=0.0011,
            )
        self.assertEqual(model["assumed_stroke_plane_angle_beta_deg"], 52.0)
        self.assertEqual(model["assumed_stroke_amplitude_phi_deg"], 69.0)
        self.assertIn("Sympetrum sanguineum", model["body_drag_coefficient_source"])
        self.assertTrue(any("not a measured speed envelope" in item for item in model["limitations"]))
        self.assertIsNone(species["flight_envelope_limits"])

    def test_aeshna_juncea_has_sex_separated_measured_morphology(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        dataset = next(
            item for item in species["datasets"]
            if item["dataset_id"] == "grabow_ruppell_1995_morphology_by_sex"
        )
        self.assertEqual(dataset["sample_sizes"], {"male": 10, "female": 8})
        male = dataset["measurements"]["male"]
        female = dataset["measurements"]["female"]
        self.assertEqual(male["body_mass_mean_mg"], 753)
        self.assertEqual(female["body_mass_mean_mg"], 836)
        self.assertAlmostEqual(male["mass_wing_loading_mean_mg_per_cm2"], 37.9)
        self.assertAlmostEqual(female["mass_wing_loading_mean_mg_per_cm2"], 38.7)
        self.assertAlmostEqual(male["derived_weight_wing_loading_mean_N_per_m2"], 3.716, places=3)
        self.assertAlmostEqual(female["derived_weight_wing_loading_mean_N_per_m2"], 3.795, places=3)
        self.assertEqual(dataset["provenance"]["type"], "published_measurement")
        self.assertTrue(any("not flight-performance" in item for item in dataset["limitations"]))

    def test_aeshna_juncea_forward_speed_gap_is_explicit(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        self.assertIsNone(species["flight_envelope_limits"])
        self.assertEqual(
            species["flight_envelope_status"],
            "not_established_empirical_forward_performance_missing",
        )
        self.assertTrue(
            any("direct measured Aeshna juncea cruise speed" in item
                for item in species["not_yet_sourced"])
        )

    def test_specific_power_is_explicitly_a_model_output(self):
        species = next(
            item for item in self.payload["species"]
            if item["species_id"] == "aeshna_juncea"
        )
        power = next(
            item for item in species["datasets"]
            if item["dataset_id"] == "sun_lan_2004_hovering_model_parameters_and_output"
        )
        self.assertEqual(power["mass_specific_power_w_per_kg"], 37.0)
        self.assertEqual(power["model_stroke_amplitude_phi_deg"], 69.0)
        self.assertEqual(power["model_stroke_plane_angle_deg"], 52.0)
        self.assertEqual(power["provenance"]["type"], "published_model_output")


if __name__ == "__main__":
    unittest.main(verbosity=2)
