#!/usr/bin/env python3
"""Offline cache-integrity tests for space-weather.py; no network or Pillow needed."""
import json
import os
import pathlib
import runpy
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

REPO = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = REPO / "launcher/sky/space-weather.py"
GOOD = json.dumps([{"time_tag": "2026-12-13 00:00:00", "kp_index": "4.00"}]).encode()


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, limit=-1):
        return self.data if len(self.data) <= limit else self.data[:limit]


class SpaceWeatherCacheTests(unittest.TestCase):
    def run_script(self, cache, response):
        argv = sys.argv
        sys.argv = ["space-weather.py", str(cache)]
        try:
            with patch("urllib.request.urlopen", return_value=FakeResponse(response)):
                runpy.run_path(str(SCRIPT), run_name="__main__")
        finally:
            sys.argv = argv

    def test_download_is_atomically_cached(self):
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            self.run_script(cache, GOOD)
            self.assertEqual(json.loads((cache / "kp.json").read_text())[0]["kp_index"], "4.00")
            self.assertFalse(list(cache.glob(".kp.json-*")))

    def test_oversize_download_keeps_recent_known_good_cache(self):
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            path = cache / "kp.json"
            path.write_bytes(GOOD)
            old = time.time() - 3600
            os.utime(path, (old, old))
            before = path.read_bytes()
            self.run_script(cache, b"x" * (8 * 1024 * 1024 + 1))
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(list(cache.glob(".kp.json-*")))

    def test_malformed_http_200_keeps_recent_known_good_cache(self):
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            path = cache / "kp.json"
            path.write_bytes(GOOD)
            old = time.time() - 3600
            os.utime(path, (old, old))
            before = path.read_bytes()
            self.run_script(cache, b"<html>upstream error page</html>")
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(list(cache.glob(".kp.json-*")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
