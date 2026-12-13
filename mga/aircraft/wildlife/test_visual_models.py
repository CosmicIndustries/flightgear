"""Provenance and import-state tests for the sourced wildlife asset catalogue."""
from __future__ import annotations

import json
from pathlib import Path
import unittest
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
MODEL_ROOT = Path(__file__).resolve().parent / "models"
MANIFEST = json.loads(
    (MODEL_ROOT / "model-manifest.json").read_text(encoding="utf-8")
)


class WildlifeAssetProvenanceTests(unittest.TestCase):
    def test_manifest_declares_only_approved_licence_families(self):
        policy = MANIFEST["licence_policy"]
        allowed = set(policy["allowed"])
        self.assertTrue(allowed)
        for asset in MANIFEST["production_assets"] + MANIFEST["manual_acquisition_assets"]:
            with self.subTest(asset=asset["id"]):
                self.assertIn(asset["source"]["license"], allowed)

    def test_every_sourced_asset_has_explicit_source_credit_and_state(self):
        for asset in MANIFEST["production_assets"] + MANIFEST["manual_acquisition_assets"]:
            with self.subTest(asset=asset["id"]):
                source = asset["source"]
                self.assertTrue(source["author"].strip())
                self.assertTrue(source["page_url"].startswith("https://"))
                self.assertTrue(source["credit"].strip())
                self.assertEqual(
                    asset["runtime"]["status"], "source-identified-not-imported"
                )
                self.assertEqual(
                    asset["runtime"]["flightgear_2024_1"], "not-yet-converted"
                )

    def test_automatic_download_urls_use_allowlisted_https_hosts(self):
        hosts = set(MANIFEST["download_policy"]["allowed_https_hosts"])
        for asset in MANIFEST["production_assets"]:
            with self.subTest(asset=asset["id"]):
                download = asset["source"]["download_url"]
                self.assertIsNotNone(download)
                parsed = urlparse(download)
                self.assertEqual(parsed.scheme, "https")
                self.assertIn(parsed.hostname, hosts)
                self.assertEqual(asset["download"]["mode"], "automatic")

    def test_static_models_are_not_described_as_flying_assets(self):
        assets = MANIFEST["production_assets"] + MANIFEST["manual_acquisition_assets"]
        for asset in assets:
            if not asset["facts"].get("rigged", False):
                with self.subTest(asset=asset["id"]):
                    self.assertEqual(asset["facts"].get("animation_clips", []), [])
                    self.assertIn("perched", asset["role"])

    def test_bat_species_is_not_invented_from_a_generic_source(self):
        bat = next(a for a in MANIFEST["production_assets"] if a["id"] == "small-brown-bat-tevy")
        self.assertEqual(bat["taxon"], "Chiroptera sp. (species not identified by source)")
        self.assertIn("fly", [name.lower() for name in bat["facts"]["animation_clips"]])
        self.assertTrue(any("do not relabel" in item for item in bat["limitations"]))

    def test_starling_source_is_perched_not_a_flying_flock_asset(self):
        starling = next(
            a for a in MANIFEST["manual_acquisition_assets"]
            if a["id"] == "common-starling-innerscene"
        )
        self.assertEqual(starling["taxon"], "Sturnus vulgaris")
        self.assertEqual(starling["role"], "perched-roost-bird")
        self.assertFalse(starling["facts"]["rigged"])
        self.assertEqual(starling["facts"]["animation_clips"], [])
        self.assertTrue(any("not flocking flight" in item for item in starling["limitations"]))

    def test_luna_moth_has_a_distinct_flight_clip_and_four_wing_bones(self):
        moth = next(a for a in MANIFEST["production_assets"] if a["id"] == "luna-moth-vinish")
        self.assertIn("Fly", moth["facts"]["animation_clips"])
        self.assertEqual(len(moth["facts"]["wing_bones"]), 8)
        self.assertEqual(moth["taxon"], "Actias luna (source common name; taxon to confirm on import)")

    def test_legacy_hand_authored_meshes_are_not_production_assets(self):
        production_ids = {a["id"] for a in MANIFEST["production_assets"]}
        legacy_ids = {a["asset_id"] for a in MANIFEST["legacy_unverified_models"]}
        self.assertTrue(legacy_ids.isdisjoint(production_ids))
        self.assertEqual(
            {x["asset_id"] for x in MANIFEST["legacy_unverified_models"]},
            {"house-sparrow", "aeshna-juncea"},
        )

    def test_no_source_binary_or_runtime_validation_is_claimed(self):
        self.assertIn("source GLB files stored in the repository", MANIFEST["not_yet_claimed"])
        self.assertIn("FlightGear 2024.1 conversion or rendering", MANIFEST["not_yet_claimed"])
        source_cache = MODEL_ROOT / "source-assets"
        self.assertFalse(source_cache.exists(), "source binaries are intentionally not committed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
