#!/usr/bin/env python3
"""Transactional tests for Aquila's shared FGData patcher."""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "src", "patch_fgdata.py")
OURS = (
    "outfit/aquila-flightsuit-m.xml",
    "outfit/aquila-flightsuit-f.xml",
    "outfit/aquila-flightsuit-m.png",
    "outfit/aquila-flightsuit-f.png",
    "outfit/aquila-flightsuit-m.ac",
    "outfit/aquila-flightsuit-f.ac",
    "Themes/Waldo_aquila.xml",
    "Themes/Amelia_aquila.xml",
    "Themes/Waldo_aquila_jet.xml",
    "Themes/Amelia_aquila_jet.xml",
    "equipment/aquila-helmet.ac",
    "equipment/aquila-helmet.png",
    "equipment/aquila-helmet.xml",
)
OLD_WALK = 'var c_airspeed_mps = getprop("velocities/airspeed-kt") * 0.51444444;'


class AquilaFGDataPatchTests(unittest.TestCase):
    def make_fixture(self, root):
        stage = os.path.join(root, "stage")
        stage_models = os.path.join(stage, "Aircraft", "Generic", "Human", "Models")
        fgroot = os.path.join(root, "fgdata")
        backup = os.path.join(root, "backup")
        human = os.path.join(fgroot, "Aircraft", "Generic", "Human", "Models")
        os.makedirs(os.path.join(stage_models, "outfit"), exist_ok=True)
        os.makedirs(os.path.join(stage_models, "Themes"), exist_ok=True)
        os.makedirs(os.path.join(stage_models, "equipment"), exist_ok=True)
        os.makedirs(os.path.join(human, "outfit"), exist_ok=True)
        os.makedirs(os.path.join(human, "Themes"), exist_ok=True)
        os.makedirs(os.path.join(human, "equipment"), exist_ok=True)
        os.makedirs(os.path.join(fgroot, "Aircraft", "Generic", "Human", "Nasal"), exist_ok=True)

        for rel in OURS:
            if rel in ("outfit/aquila-flightsuit-m.ac", "outfit/aquila-flightsuit-f.ac"):
                continue  # These two meshes are regenerated from the stock suit.
            with open(os.path.join(stage_models, rel), "w", encoding="utf-8") as fh:
                fh.write("staged:" + rel)

        with open(os.path.join(human, "outfit", "flightsuit-m.ac"), "w", encoding="latin-1") as fh:
            fh.write('OBJECT poly\ntexture "flightsuit.png"\n')
        with open(os.path.join(human, "outfit", "flightsuit-f.ac"), "w", encoding="latin-1") as fh:
            fh.write('OBJECT poly\ntexture "flightsuit.png"\n')

        inc = os.path.join(human, "walker-inc.xml")
        wlk = os.path.join(human, "walker.xml")
        with open(inc, "w", encoding="utf-8") as fh:
            fh.write(
                '<PropertyList>\n'
                '<outfit4>Aircraft/Generic/Human/Models/outfit/coat-m.xml</outfit4>\n'
                '<!-- Outfits -->\n'
                '  <object-name>headgear3</object-name>\n'
                ' </animation>\n'
                '<!-- Eyewear -->\n'
                '</PropertyList>\n'
            )
        with open(wlk, "w", encoding="utf-8") as fh:
            fh.write(
                '<PropertyList>\n'
                '<outfit3>Aircraft/Generic/Human/Models/outfit/airliner-f.xml</outfit3>\n'
                '</PropertyList>\n'
            )
        walk = os.path.join(fgroot, "Aircraft", "Generic", "Human", "Nasal", "walk.nas")
        with open(walk, "w", encoding="utf-8") as fh:
            fh.write(OLD_WALK + "\n")

        # These simulate files already owned by the user or another add-on.
        prior_theme = os.path.join(human, "Themes", "Waldo_aquila.xml")
        prior_mesh = os.path.join(human, "outfit", "aquila-flightsuit-m.ac")
        with open(prior_theme, "w", encoding="utf-8") as fh:
            fh.write("user theme must survive")
        with open(prior_mesh, "w", encoding="latin-1") as fh:
            fh.write("user mesh must survive")
        return stage, fgroot, backup, human, inc, wlk, walk, prior_theme, prior_mesh

    def run_patch(self, stage, fgroot, backup, undo=False):
        args = [sys.executable, SCRIPT, stage, fgroot, backup]
        if undo:
            args.append("--undo")
        result = subprocess.run(args, check=False, capture_output=True, text=True)
        if result.returncode:
            self.fail("patch_fgdata.py failed (status %d)\\nSTDOUT:\\n%s\\nSTDERR:\\n%s" %
                      (result.returncode, result.stdout, result.stderr))
        return result

    def test_install_and_undo_restore_preexisting_assets(self):
        with tempfile.TemporaryDirectory() as td:
            stage, fgroot, backup, human, inc, wlk, walk, theme, mesh = self.make_fixture(td)
            original_inc = open(inc, encoding="utf-8").read()
            original_wlk = open(wlk, encoding="utf-8").read()
            original_walk = open(walk, encoding="utf-8").read()

            self.run_patch(stage, fgroot, backup)
            patched_inc = open(inc, encoding="utf-8").read()
            self.assertIn("aquila-walker outfit5", patched_inc)
            self.assertIn("aquila-walker headgear4", patched_inc)
            self.assertIn("velocities/groundspeed-kt", open(walk, encoding="utf-8").read())
            self.assertEqual(open(theme, encoding="utf-8").read(), "staged:Themes/Waldo_aquila.xml")
            self.assertIn('aquila-flightsuit-m.png', open(mesh, encoding="latin-1").read())

            # A repeated install must not replace the original recovery copies.
            self.run_patch(stage, fgroot, backup)
            theme_backup = os.path.join(backup, "fgdata", "Aircraft", "Generic", "Human", "Models", "Themes", "Waldo_aquila.xml")
            mesh_backup = os.path.join(backup, "fgdata", "Aircraft", "Generic", "Human", "Models", "outfit", "aquila-flightsuit-m.ac")
            self.assertEqual(open(theme_backup, encoding="utf-8").read(), "user theme must survive")
            self.assertEqual(open(mesh_backup, encoding="latin-1").read(), "user mesh must survive")

            self.run_patch(stage, fgroot, backup, undo=True)
            self.assertEqual(open(inc, encoding="utf-8").read(), original_inc)
            self.assertEqual(open(wlk, encoding="utf-8").read(), original_wlk)
            self.assertEqual(open(walk, encoding="utf-8").read(), original_walk)
            self.assertEqual(open(theme, encoding="utf-8").read(), "user theme must survive")
            self.assertEqual(open(mesh, encoding="latin-1").read(), "user mesh must survive")
            self.assertFalse(os.path.exists(os.path.join(human, "equipment", "aquila-helmet.ac")))
            self.assertFalse(os.path.exists(os.path.join(human, "Themes", "Amelia_aquila.xml")))

    def test_undo_without_any_recovery_copy_is_non_destructive_to_foreign_assets(self):
        with tempfile.TemporaryDirectory() as td:
            stage, fgroot, backup, human, inc, wlk, walk, theme, mesh = self.make_fixture(td)
            # No patch has been applied and no backup exists. Undo must not
            # remove or overwrite files merely because they share our names.
            self.run_patch(stage, fgroot, backup, undo=True)
            self.assertEqual(open(theme, encoding="utf-8").read(), "user theme must survive")
            self.assertEqual(open(mesh, encoding="latin-1").read(), "user mesh must survive")


if __name__ == "__main__":
    unittest.main(verbosity=2)
