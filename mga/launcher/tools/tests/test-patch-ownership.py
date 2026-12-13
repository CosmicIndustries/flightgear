#!/usr/bin/env python3
"""Root-bound, hash-checked undo tests for the photo-season and G1000 font patchers."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[3]
SEASON = REPO / "launcher/tools/fgfs-mga-photo-season-fix"
FONT = REPO / "launcher/tools/fgfs-mga-g1000-bold-font"

ANCHORS = """void main() {
if (orthophotoAvailable) {
  texel.rgb = sat_texel.rgb;
}
float autumn_factor = season * 2.0 * (1.0 - local_autumn_factor) ;
}
"""
OLD = 'return "LiberationFonts/LiberationSansNarrow-Regular.ttf";'


def sha(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


class PatchOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home))

    def tearDown(self):
        self.tmp.cleanup()

    def backups(self, prefix):
        root = self.home / ".fgfs/backups"
        return sorted(p for p in root.glob(prefix + "*") if p.is_dir())

    def test_photo_season_wrong_root_and_modified_shader_are_refused_transactionally(self):
        root = pathlib.Path(self.tmp.name) / "fgdata-a"
        shaders = root / "Shaders"
        shaders.mkdir(parents=True)
        originals = {}
        for name in ("terrain-ALS-detailed.frag", "terrain-ALS-ultra.frag", "airfield-ALS.frag"):
            originals[name] = ANCHORS.replace("void main() {", "// " + name + "\nvoid main() {")
            (shaders / name).write_text(originals[name])
        subprocess.run([sys.executable, str(SEASON), str(root)], env=self.env, check=True)
        backup_dirs = self.backups("photoscenery-season-fix-")
        self.assertEqual(len(backup_dirs), 1)
        manifest = json.loads((backup_dirs[0] / "manifest.json").read_text())
        self.assertEqual(manifest["root"], str(root.resolve()))
        for name in originals:
            self.assertEqual(manifest["files"][name]["original_sha256"], sha(originals[name]))
        patched = {name: (shaders / name).read_text() for name in originals}
        self.assertTrue(all("photo_texel" in value for value in patched.values()))

        wrong_root = pathlib.Path(self.tmp.name) / "wrong-root"
        (wrong_root / "Shaders").mkdir(parents=True)
        wrong = subprocess.run([sys.executable, str(SEASON), "--undo", str(wrong_root)], env=self.env, capture_output=True)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertEqual({n: (shaders / n).read_text() for n in originals}, patched)

        (shaders / "airfield-ALS.frag").write_text("user edit after install\n")
        before = {name: (shaders / name).read_bytes() for name in originals}
        modified = subprocess.run([sys.executable, str(SEASON), "--undo", str(root)], env=self.env, capture_output=True)
        self.assertNotEqual(modified.returncode, 0)
        self.assertIn(b"refusing to overwrite", modified.stderr)
        self.assertEqual({name: (shaders / name).read_bytes() for name in originals}, before)

        (shaders / "airfield-ALS.frag").write_text(patched["airfield-ALS.frag"])
        subprocess.run([sys.executable, str(SEASON), "--undo", str(root)], env=self.env, check=True)
        self.assertEqual({name: (shaders / name).read_text() for name in originals}, originals)

    def test_g1000_font_wrong_root_and_modified_mapper_are_refused_transactionally(self):
        root = pathlib.Path(self.tmp.name) / "fgdata-b"
        nasal = root / "Aircraft/Instruments-3d/FG1000/Nasal"
        font = root / "Fonts/LiberationFonts/LiberationSansNarrow-Bold.ttf"
        nasal.mkdir(parents=True)
        font.parent.mkdir(parents=True)
        font.write_bytes(b"bold font placeholder")
        originals = {"PFD.nas": OLD + "\n", "MFD.nas": OLD + "\n"}
        for name, content in originals.items():
            (nasal / name).write_text(content)

        subprocess.run([sys.executable, str(FONT), str(root)], env=self.env, check=True)
        backup_dirs = self.backups("g1000-bold-font-")
        self.assertEqual(len(backup_dirs), 1)
        manifest = json.loads((backup_dirs[0] / "manifest.json").read_text())
        self.assertEqual(manifest["root"], str(root.resolve()))
        patched = {name: (nasal / name).read_text() for name in originals}
        self.assertTrue(all("LiberationSansNarrow-Bold.ttf" in value for value in patched.values()))

        wrong_root = pathlib.Path(self.tmp.name) / "wrong-font-root"
        (wrong_root / "Aircraft/Instruments-3d/FG1000/Nasal").mkdir(parents=True)
        wrong = subprocess.run([sys.executable, str(FONT), "--undo", str(wrong_root)], env=self.env, capture_output=True)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertEqual({n: (nasal / n).read_text() for n in originals}, patched)

        (nasal / "MFD.nas").write_text("user edit after install\n")
        before = {name: (nasal / name).read_bytes() for name in originals}
        modified = subprocess.run([sys.executable, str(FONT), "--undo", str(root)], env=self.env, capture_output=True)
        self.assertNotEqual(modified.returncode, 0)
        self.assertIn(b"refusing to overwrite", modified.stderr)
        self.assertEqual({name: (nasal / name).read_bytes() for name in originals}, before)

        (nasal / "MFD.nas").write_text(patched["MFD.nas"])
        subprocess.run([sys.executable, str(FONT), "--undo", str(root)], env=self.env, check=True)
        self.assertEqual({name: (nasal / name).read_text() for name in originals}, originals)


if __name__ == "__main__":
    unittest.main(verbosity=2)
