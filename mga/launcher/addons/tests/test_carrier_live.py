#!/usr/bin/env python3
"""Offline integration checks for the live-carrier scenario generator."""
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

REPO = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = REPO / "launcher/addons/mga-carrier-live/carrier-live.py"


class CarrierScenarioTests(unittest.TestCase):
    def test_display_name_is_xml_text_and_scenario_is_valid(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            home = root / "home"
            cache_dir = home / ".cache/fgfs-mga"
            cache_dir.mkdir(parents=True)
            src = root / "nimitz_demo.xml"
            area = root / "carrier-area"
            out = root / "Scenarios/cosmic-carrier-live.xml"
            src.write_text(
                "<PropertyList><entry>"
                "<name>Nimitz</name><latitude>0</latitude><longitude>0</longitude>"
                "<description>Original</description>"
                "</entry></PropertyList>",
                encoding="utf-8",
            )
            area.write_text("Western Atlantic|2026-12-12\n", encoding="utf-8")
            feed = cache_dir / "carrier-feed.txt"
            feed.write_text("Western Atlantic|2026-12-12\n", encoding="utf-8")
            os.utime(feed, (time.time(), time.time()))

            hostile = "USS Nimitz </name><Injected>should-not-appear</Injected>"
            env = dict(os.environ, HOME=str(home))
            run = subprocess.run(
                [sys.executable, str(SCRIPT), str(src), str(out), str(area), "0", hostile],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertIn("Western Atlantic|2026-12-12", run.stdout)
            tree = ET.parse(out)
            entry = tree.find(".//entry")
            self.assertIsNotNone(entry)
            self.assertEqual(entry.findtext("name"), hostile)
            self.assertIsNone(entry.find("Injected"))
            self.assertEqual(entry.findtext("latitude"), "36.8000")
            self.assertEqual(entry.findtext("longitude"), "-74.8000")
            self.assertFalse(list(out.parent.glob(".carrier-live-*")))

    def test_invalid_cache_date_is_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            home = root / "home"
            cache_dir = home / ".cache/fgfs-mga"
            cache_dir.mkdir(parents=True)
            src = root / "nimitz_demo.xml"
            area = root / "carrier-area"
            out = root / "scenario.xml"
            src.write_text(
                "<PropertyList><entry><name>Nimitz</name><latitude>0</latitude>"
                "<longitude>0</longitude><description>Old</description></entry></PropertyList>",
                encoding="utf-8",
            )
            area.write_text("Arabian Sea|not-a-date\n", encoding="utf-8")
            feed = cache_dir / "carrier-feed.txt"
            feed.write_text("Arabian Sea|also-not-a-date\n", encoding="utf-8")
            os.utime(feed, (time.time(), time.time()))
            env = dict(os.environ, HOME=str(home))
            run = subprocess.run(
                [sys.executable, str(SCRIPT), str(src), str(out), str(area), "0", "USS Nimitz"],
                env=env, capture_output=True, text=True, check=True,
            )
            self.assertIn("Western Atlantic|2026-12-07", run.stdout)
            ET.parse(out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
