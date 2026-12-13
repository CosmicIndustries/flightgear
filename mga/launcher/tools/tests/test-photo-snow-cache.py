#!/usr/bin/env python3
"""Cache freshness and atomic output tests for fgfs-mga-photo-snow."""
import importlib.util
from importlib.machinery import SourceFileLoader
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

REPO = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = REPO / "launcher/tools/fgfs-mga-photo-snow"


def load_module():
    # snow_share() is replaced in these tests, so Pillow is not required.
    pil = types.ModuleType("PIL")
    image = types.ModuleType("PIL.Image")
    pil.Image = image
    old_pil = sys.modules.get("PIL")
    old_image = sys.modules.get("PIL.Image")
    sys.modules["PIL"] = pil
    sys.modules["PIL.Image"] = image
    try:
        loader = SourceFileLoader("photo_snow_test_module", str(SCRIPT))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module
    finally:
        if old_pil is None:
            sys.modules.pop("PIL", None)
        else:
            sys.modules["PIL"] = old_pil
        if old_image is None:
            sys.modules.pop("PIL.Image", None)
        else:
            sys.modules["PIL.Image"] = old_image


class PhotoSnowCacheTests(unittest.TestCase):
    def test_subsecond_source_change_invalidates_cached_snow_value(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            photos = root / "photos"
            photos.mkdir()
            tile = photos / "12345.png"
            tile.write_bytes(b"first image")
            out = root / "mga-photo-snow.xml"
            base_ns = 1_700_000_000_100_000_000
            os.utime(tile, ns=(base_ns, base_ns))
            samples = iter((0.1, 0.9))
            calls = []

            def analyze(path):
                calls.append(path)
                return next(samples)

            with patch.object(module, "snow_share", side_effect=analyze):
                with patch.object(sys, "argv", ["fgfs-mga-photo-snow", "--photos", str(photos), "--out", str(out)]):
                    module.main()
                tree = module.ET.parse(out).getroot()
                self.assertEqual(tree.findtext(".//white"), "0.100")
                first_ns = int(tree.findtext(".//mtime-ns"))

                # Same size, same whole-second timestamp; only the subsecond mtime changes.
                tile.write_bytes(b"newer image")
                os.utime(tile, ns=(base_ns + 100_000_000, base_ns + 100_000_000))
                with patch.object(sys, "argv", ["fgfs-mga-photo-snow", "--photos", str(photos), "--out", str(out)]):
                    module.main()

            tree = module.ET.parse(out).getroot()
            self.assertEqual(tree.findtext(".//white"), "0.900")
            self.assertEqual(len(calls), 2)
            self.assertEqual(int(tree.findtext(".//mtime-ns")), first_ns + 100_000_000)
            self.assertFalse(list(root.glob(".mga-photo-snow-*.xml")))

    def test_symlink_output_is_refused_without_touching_target(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            photos = root / "photos"
            photos.mkdir()
            (photos / "12345.png").write_bytes(b"image")
            target = root / "user.xml"
            target.write_text("user-owned\n")
            out = root / "output.xml"
            out.symlink_to(target)
            with patch.object(module, "snow_share", return_value=0.5):
                with patch.object(sys, "argv", ["fgfs-mga-photo-snow", "--photos", str(photos), "--out", str(out)]):
                    with self.assertRaises(SystemExit):
                        module.main()
            self.assertEqual(target.read_text(), "user-owned\n")
            self.assertTrue(out.is_symlink())

    def test_fifo_output_is_refused_and_preserved(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo is not available")
        module = load_module()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            photos = root / "photos"
            photos.mkdir()
            (photos / "12345.png").write_bytes(b"image")
            out = root / "output.xml"
            os.mkfifo(out)
            with patch.object(module, "snow_share", return_value=0.5):
                with patch.object(sys, "argv", ["fgfs-mga-photo-snow", "--photos", str(photos), "--out", str(out)]):
                    with self.assertRaises(SystemExit):
                        module.main()
            self.assertTrue(out.is_fifo())


if __name__ == "__main__":
    unittest.main(verbosity=2)
