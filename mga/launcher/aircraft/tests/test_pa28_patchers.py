#!/usr/bin/env python3
"""Isolated tests for PA28 aircraft patch transaction and backup behavior."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
REALISM = REPO / "launcher/aircraft/pa28-realism.py"
GAUGES = REPO / "launcher/aircraft/pa28-gauges.py"
SOUND = """<PropertyList>
<greater-than>
  <property>/fdm/jsbsim/aero/alpha-deg</property>
  <value>6.3</value>
</greater-than>
<!-- Touchdown --><!-- Needs a sound file -->
</PropertyList>
"""
FUEL = """<PropertyList>
<capacity unit="LBS">168</capacity>
<capacity unit="LBS">168</capacity>
</PropertyList>
"""
EGT = "<input>/fdm/jsbsim/fcs/egt-switch</input>"
OIL = "<input>/fdm/jsbsim/fcs/oil-temp-switch</input>"


class Pa28PatchTests(unittest.TestCase):
    def make_aircraft(self, root, sound=SOUND, fuel=FUEL):
        (root / "Sounds").mkdir(parents=True, exist_ok=True)
        (root / "Sounds/sound.xml").write_text(sound)
        (root / "PA28-161-160.xml").write_text(fuel)
        (root / "Systems").mkdir(exist_ok=True)
        (root / "Systems/libraries.xml").write_text(EGT + "\n" + OIL + "\n")

    def run_script(self, script, root):
        return subprocess.run([sys.executable, str(script), str(root)], capture_output=True, text=True)

    def test_realism_validates_both_files_before_backing_up_or_writing(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "PA28"
            self.make_aircraft(root, fuel="<PropertyList><capacity unit='LBS'>168</capacity></PropertyList>")
            before = (root / "Sounds/sound.xml").read_bytes()
            proc = self.run_script(REALISM, root)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("nothing changed", proc.stderr)
            self.assertEqual((root / "Sounds/sound.xml").read_bytes(), before)
            self.assertEqual(list(root.glob("mga-backup-*")), [])

    def test_realism_success_backs_up_both_originals_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "PA28"
            self.make_aircraft(root)
            original_sound = (root / "Sounds/sound.xml").read_bytes()
            original_fuel = (root / "PA28-161-160.xml").read_bytes()
            proc = self.run_script(REALISM, root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("MGA realism", (root / "Sounds/sound.xml").read_text())
            fuel_text = (root / "PA28-161-160.xml").read_text()
            self.assertIn("MGA realism: POH 25 gal", fuel_text)
            self.assertEqual(fuel_text.count("<unusable-volume unit=\"GAL\">1</unusable-volume>"), 2)
            backups = list(root.glob("mga-backup-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / "Sounds/sound.xml").read_bytes(), original_sound)
            self.assertEqual((backups[0] / "PA28-161-160.xml").read_bytes(), original_fuel)

            again = self.run_script(REALISM, root)
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("already applied", again.stderr)
            self.assertEqual(len(list(root.glob("mga-backup-*"))), 1)

    def test_gauges_validate_both_anchors_before_backup_and_write(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "PA28"
            self.make_aircraft(root)
            path = root / "Systems/libraries.xml"
            path.write_text(EGT + "\n")
            before = path.read_bytes()
            proc = self.run_script(GAUGES, root)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(root.glob("mga-backup-*")), [])

    def test_gauges_success_is_atomic_backed_up_and_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "PA28"
            self.make_aircraft(root)
            path = root / "Systems/libraries.xml"
            original = path.read_bytes()
            proc = self.run_script(GAUGES, root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            patched = path.read_text()
            self.assertIn("/engines/engine[0]/egt-degf", patched)
            self.assertIn("/engines/engine[0]/oil-temperature-degf", patched)
            self.assertEqual(patched.count("MGA realism: real engine"), 2)
            backups = list(root.glob("mga-backup-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / "Systems/libraries.xml").read_bytes(), original)

            again = self.run_script(GAUGES, root)
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("already applied", again.stderr)
            self.assertEqual(len(list(root.glob("mga-backup-*"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
