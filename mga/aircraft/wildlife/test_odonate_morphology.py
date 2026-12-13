#!/usr/bin/env python3
"""Tests for sex-specific Aeshna juncea morphology loading and SI conversions."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from odonate_morphology import load_odonate_morphology

REGISTRY = Path(__file__).with_name("species-profiles.json")
DATASET = "grabow_ruppell_1995_morphology_by_sex"


class OdonateMorphologyTests(unittest.TestCase):
    def test_male_sample_converts_to_si_without_losing_reported_loading(self):
        result = load_odonate_morphology(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DATASET, sex="male"
        )
        self.assertEqual(result.sample_size, 10)
        self.assertAlmostEqual(result.body_mass_mean_kg, 0.000753)
        self.assertAlmostEqual(result.total_wing_area_mean_m2, 0.00199)
        self.assertAlmostEqual(result.reported_mass_wing_loading_kg_m2, 0.379)
        self.assertAlmostEqual(result.reported_weight_wing_loading_n_m2, 3.7167, places=4)
        self.assertAlmostEqual(result.right_forewing_length_mean_m, 0.0465)
        self.assertEqual(result.aspect_ratio, 4.30)
        self.assertEqual(result.sex, "male")

    def test_female_sample_remains_separate(self):
        result = load_odonate_morphology(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DATASET, sex="female"
        )
        self.assertEqual(result.sample_size, 8)
        self.assertAlmostEqual(result.body_mass_mean_kg, 0.000836)
        self.assertAlmostEqual(result.total_wing_area_mean_m2, 0.00216)
        self.assertAlmostEqual(result.reported_mass_wing_loading_kg_m2, 0.387)
        self.assertAlmostEqual(result.reported_weight_wing_loading_n_m2, 3.7952, places=4)
        self.assertAlmostEqual(result.right_forewing_length_mean_m, 0.0473)
        self.assertEqual(result.aspect_ratio, 4.14)
        self.assertEqual(result.sex, "female")

    def test_rounded_means_are_reported_separately_from_published_loading(self):
        result = load_odonate_morphology(
            REGISTRY, species_id="aeshna_juncea", dataset_id=DATASET, sex="male"
        )
        self.assertAlmostEqual(
            result.derived_mass_wing_loading_from_rounded_means_kg_m2,
            0.000753 / 0.00199,
        )
        self.assertNotEqual(
            result.derived_mass_wing_loading_from_rounded_means_kg_m2,
            result.reported_mass_wing_loading_kg_m2,
        )

    def test_unknown_or_ambiguous_species_sex_and_dataset_are_rejected(self):
        with self.assertRaises(KeyError):
            load_odonate_morphology(
                REGISTRY, species_id="aeshna_cyanea", dataset_id=DATASET, sex="male"
            )
        with self.assertRaises(ValueError):
            load_odonate_morphology(
                REGISTRY, species_id="aeshna_juncea", dataset_id=DATASET, sex="unknown"
            )
        with self.assertRaises(KeyError):
            load_odonate_morphology(
                REGISTRY, species_id="aeshna_juncea", dataset_id="norberg_1975", sex="male"
            )

    def test_loader_does_not_fall_back_to_another_dataset_for_missing_wing_area(self):
        payload = json.loads(REGISTRY.read_text(encoding="utf-8"))
        species = next(x for x in payload["species"] if x["species_id"] == "aeshna_juncea")
        dataset = copy.deepcopy(next(
            x for x in species["datasets"] if x["dataset_id"] == DATASET
        ))
        del dataset["measurements"]["male"]["total_wing_area_mean_cm2"]
        with self.assertRaisesRegex(ValueError, "missing fields"):
            load_test_registry(payload, species, dataset)

    def test_invalid_positive_measurement_is_rejected(self):
        payload = json.loads(REGISTRY.read_text(encoding="utf-8"))
        species = next(x for x in payload["species"] if x["species_id"] == "aeshna_juncea")
        dataset = next(x for x in species["datasets"] if x["dataset_id"] == DATASET)
        bad = copy.deepcopy(dataset)
        bad["measurements"]["male"]["body_mass_mean_mg"] = float("nan")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "registry.json"
            copy_doc = copy.deepcopy(payload)
            copy_species = next(x for x in copy_doc["species"] if x["species_id"] == "aeshna_juncea")
            copy_dataset = next(x for x in copy_species["datasets"] if x["dataset_id"] == DATASET)
            copy_dataset["measurements"]["male"]["body_mass_mean_mg"] = float("nan")
            path.write_text(json.dumps(copy_doc), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_odonate_morphology(
                    path, species_id="aeshna_juncea", dataset_id=DATASET, sex="male"
                )


def load_test_registry(payload, species, dataset):
    """Exercise the loader on a temporary registry without adding fallback data."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "registry.json"
        copy_doc = copy.deepcopy(payload)
        copy_species = next(x for x in copy_doc["species"] if x["species_id"] == species["species_id"])
        copy_species["datasets"] = [dataset]
        path.write_text(json.dumps(copy_doc), encoding="utf-8")
        return load_odonate_morphology(
            path, species_id=species["species_id"], dataset_id=dataset["dataset_id"], sex="male"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
