#!/usr/bin/env python3
"""Integrity tests for the vendor-neutral Panel Studio cockpit catalog.

Run from the repository root:
    python3 aircraft/fleet-round/panel-studio/test_cockpit_catalog.py
"""
from __future__ import annotations

import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
CATALOG_PATH = Path(__file__).with_name("cockpit-catalog.json")
REQUIRED_COMPONENTS = {
    "primary-flight-display",
    "navigation-display",
    "tactical-situation-display",
    "engine-indication",
    "engine-indication-single",
    "engine-indication-twin",
    "engine-indication-turbine",
    "electric-propulsion-display",
    "standby-display",
    "mechanical-six-pack",
    "multi-function-display",
    "flight-management-display",
    "hud",
    "hmd",
    "xvs-camera-display",
    "operator-video-display",
    "systems-synoptic",
    "audio-panel-transponder",
    "display-system",
    "ag-application-control-panel",
}
REQUIRED_PROFILES = {
    "archer-tx",
    "archer-trainer",
    "arrow-g500-style",
    "seminole-g500-style",
    "nextgen-f47",
    "nextgen-faxx",
    "nextgen-b21",
    "nextgen-sr72",
    "nextgen-x59",
    "nextgen-x66",
    "nextgen-x57",
    "operator-fury",
    "operator-yfq42",
    "operator-rq180",
    "operator-vectis",
    "at502b-ag",
    "at802-ag",
    "citabria-7eca",
    "decathlon-8kcab",
    "nextgen-f22",
}


def load_catalog() -> dict:
    with CATALOG_PATH.open("r", encoding="utf-8") as stream:
        return json.load(stream)


class CockpitCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.components = cls.catalog["component_families"]
        cls.trainers = cls.catalog["trainers"]
        cls.profiles = cls.catalog["aircraft_profiles"]
        cls.component_ids = {item["id"] for item in cls.components}
        cls.trainer_ids = {item["id"] for item in cls.trainers}
        cls.profile_ids = {item["id"] for item in cls.profiles}

    def test_catalog_identity_and_version(self):
        self.assertEqual(self.catalog["catalog_id"], "cosmic-flightgear-cockpit-catalog")
        self.assertRegex(self.catalog["schema_version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(self.catalog["status"], "integration-source-contract")

    def test_ids_are_unique_in_each_registry(self):
        for label, items in (
            ("component", self.components),
            ("trainer", self.trainers),
            ("profile", self.profiles),
        ):
            ids = [item["id"] for item in items]
            with self.subTest(registry=label):
                self.assertEqual(len(ids), len(set(ids)), f"duplicate {label} IDs")

    def test_all_required_display_families_are_catalogued(self):
        self.assertTrue(REQUIRED_COMPONENTS.issubset(self.component_ids),
                        f"missing: {sorted(REQUIRED_COMPONENTS - self.component_ids)}")

    def test_all_known_aircraft_and_operator_profiles_are_catalogued(self):
        self.assertTrue(REQUIRED_PROFILES.issubset(self.profile_ids),
                        f"missing: {sorted(REQUIRED_PROFILES - self.profile_ids)}")

    def test_component_trainer_references_resolve(self):
        for component in self.components:
            for trainer_id in component.get("trainer_ids", []):
                with self.subTest(component=component["id"], trainer=trainer_id):
                    self.assertIn(trainer_id, self.trainer_ids)

    def test_trainer_family_references_resolve(self):
        for trainer in self.trainers:
            with self.subTest(trainer=trainer["id"]):
                self.assertIn(trainer["family"], self.component_ids)

    def test_each_profile_has_valid_components_and_trainers(self):
        for profile in self.profiles:
            with self.subTest(profile=profile["id"]):
                self.assertTrue(profile.get("components"), "profile has no component list")
                self.assertTrue(profile.get("trainers"), "profile has no trainer list")
                self.assertTrue(profile.get("source_paths"), "profile has no source evidence")
                self.assertTrue(set(profile["components"]).issubset(self.component_ids))
                self.assertTrue(set(profile["trainers"]).issubset(self.trainer_ids))

    def test_source_paths_exist_and_stay_inside_repository(self):
        paths = {
            path
            for profile in self.profiles
            for path in profile.get("source_paths", [])
        }
        self.assertTrue(paths, "no source paths declared")
        for relative in sorted(paths):
            candidate = Path(relative)
            with self.subTest(source=relative):
                self.assertFalse(candidate.is_absolute())
                self.assertNotIn("..", candidate.parts)
                self.assertTrue((ROOT / candidate).is_file(), "source asset is missing")

    def test_profiles_distinguish_crew_and_uncrewed_stations(self):
        categories = {profile["category"] for profile in self.profiles}
        self.assertIn("nextgen-crewed", categories)
        self.assertIn("uncrewed-operator", categories)
        for profile in self.profiles:
            if profile["category"] == "uncrewed-operator":
                self.assertIn("operator-video-display", profile["components"])

    def test_data_provenance_rules_are_explicit(self):
        rules = self.catalog["binding_rules"]
        self.assertIn("source_id", rules["required_fields"])
        self.assertIn("quality_class", rules["required_fields"])
        self.assertIn("stale_timeout_ms", rules["required_fields"])
        self.assertIn("unavailable", rules["quality_classes"])
        self.assertIn("synthetic-training", rules["quality_classes"])
        self.assertIn("Never coerce nil", rules["failure_policy"])

    def test_validation_states_do_not_treat_static_assets_as_runtime_proof(self):
        states = self.catalog["evidence_states"]
        for state in ("catalogued", "renders", "property-bound", "trainer-tested",
                      "flightgear-runtime-tested", "hardware-validated"):
            self.assertIn(state, states)
        self.assertIs(self.catalog["validation_rules"]["static_assets_are_runtime_validation"], False)
        self.assertIs(self.catalog["validation_rules"]["missing_evidence_is_pass"], False)

    def test_agricultural_and_f22_profiles_are_catalogued(self):
        profiles = {profile["id"]: profile for profile in self.profiles}
        for profile_id in ("at502b-ag", "at802-ag"):
            with self.subTest(profile=profile_id):
                profile = profiles[profile_id]
                self.assertIn("ag-application-control-panel", profile["components"])
                self.assertIn("ag-hopper-loading", profile["trainers"])
                self.assertIn("ag-spray-dump-management", profile["trainers"])
        self.assertIn("hud", profiles["nextgen-f22"]["components"])
        self.assertIn("hud-boresight-registration", profiles["nextgen-f22"]["trainers"])

    def test_proxy_gauge_bindings_are_explicitly_blocked_from_scored_training(self):
        audits = self.catalog["binding_audits"]
        self.assertGreaterEqual(len(audits), 2)
        for audit in audits:
            self.assertEqual(audit["status"], "static-property-path-audit")
            for finding in audit["findings"]:
                with self.subTest(display=finding["display"], property=finding["property_path"]):
                    self.assertEqual(finding["quality_class"], "unvalidated-proxy")
                    self.assertTrue(finding["blocking_for_training"])
                    self.assertNotEqual(finding["expected_quantity"], finding["actual_quantity"])

    def test_proxy_gauge_audit_matches_actual_cockpit_xml(self):
        for audit in self.catalog["binding_audits"]:
            self.assertTrue(audit.get("source_paths"))
            for relative in audit["source_paths"]:
                with self.subTest(source=relative):
                    root = ET.parse(ROOT / relative).getroot()
                    bindings = {}
                    for animation in root.findall("animation"):
                        object_name = animation.findtext("object-name")
                        property_path = animation.findtext("property")
                        if object_name and property_path:
                            bindings.setdefault(object_name, set()).add(property_path)
                    for finding in audit["findings"]:
                        with self.subTest(source=relative, gauge=finding["display"]):
                            self.assertIn(finding["property_path"],
                                          bindings.get(finding["object_name"], set()),
                                          "catalogued proxy finding no longer matches source XML")

    def test_all_declared_trainer_modules_have_profiles_and_component_families(self):
        for profile in self.profiles:
            self.assertTrue(set(profile["trainers"]).issubset(self.trainer_ids))
        for component in self.components:
            self.assertTrue(set(component.get("trainer_ids", [])).issubset(self.trainer_ids))

    def test_core_trainer_modules_are_represented(self):
        ids = self.trainer_ids
        required = {
            "pfd-instrument-scan",
            "navigation-hsi-route",
            "engine-piston-single",
            "engine-piston-twin",
            "engine-turbine",
            "electric-propulsion-energy",
            "fms-route-edit",
            "hud-boresight-registration",
            "hmd-head-look-registration",
            "xvs-camera-health",
            "operator-link-health",
            "systems-synoptic-diagnosis",
        }
        self.assertTrue(required.issubset(ids), f"missing: {sorted(required - ids)}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
