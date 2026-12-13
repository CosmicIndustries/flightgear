#!/usr/bin/env python3
"""Regression tests for real-sound loop cutting and minimum-size WAV preparation."""
import os
import sys
import tempfile
import unittest
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, "aircraft", "real-sounds", "src"))
import make_loops
import gen_sounds


class AudioToolTests(unittest.TestCase):
    def test_short_one_shot_gets_bounded_fades(self):
        samples = np.sin(2 * np.pi * 300 * np.arange(2205) / make_loops.RATE)
        result = make_loops.make_once(samples, 0.0, 0.05)
        self.assertEqual(result.size, 2205)
        self.assertTrue(np.isfinite(result).all())
        self.assertAlmostEqual(float(result[0]), 0.0, places=8)
        self.assertAlmostEqual(float(result[-1]), 0.0, places=8)

    def test_one_shot_rejects_segment_beyond_recording(self):
        with self.assertRaisesRegex(ValueError, "too short"):
            make_loops.make_once(np.ones(100), 0.0, 1.0)

    def test_loop_requires_room_for_crossfade(self):
        with self.assertRaisesRegex(ValueError, "exceed the"):
            make_loops.make_loop(np.ones(make_loops.RATE), 0.0, 0.2)

    def test_loop_returns_requested_length(self):
        n = int(1.0 * make_loops.RATE)
        samples = np.sin(2 * np.pi * 180 * np.arange(n) / make_loops.RATE)
        result = make_loops.make_loop(samples, 0.0, 0.5)
        self.assertEqual(result.size, int(0.5 * make_loops.RATE))
        self.assertTrue(np.isfinite(result).all())

    def test_profile_reports_an_exact_half_second_recording(self):
        import contextlib
        import io
        samples = np.sin(2 * np.pi * 200 * np.arange(int(0.5 * make_loops.RATE)) / make_loops.RATE)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            make_loops.profile(samples)
        self.assertIn("0.0 s", output.getvalue())

    def test_wav_writer_rejects_empty_audio(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "non-empty finite"):
                make_loops.write(os.path.join(td, "empty.wav"), np.array([]))

    def test_lengthener_rejects_empty_source_wav(self):
        with tempfile.TemporaryDirectory() as td:
            acroot = os.path.join(td, "Aircraft")
            src = os.path.join(acroot, "Plane", "Sounds", "real", "empty.wav")
            os.makedirs(os.path.dirname(src))
            with wave.open(src, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
            xml = '<PropertyList><fx><engine><mode>looped</mode><path>Aircraft/Plane/Sounds/real/empty.wav</path></engine></fx></PropertyList>'
            with self.assertRaisesRegex(ValueError, "empty WAV"):
                gen_sounds.lengthen_short(xml, acroot, td, "Plane")

    def test_lengthener_creates_valid_copy_for_short_nonempty_wav(self):
        with tempfile.TemporaryDirectory() as td:
            acroot = os.path.join(td, "Aircraft")
            src = os.path.join(acroot, "Plane", "Sounds", "real", "short.wav")
            os.makedirs(os.path.dirname(src))
            with wave.open(src, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
                w.writeframes(np.arange(100, dtype="<i2").tobytes())
            xml = '<PropertyList><fx><engine><mode>looped</mode><path>Aircraft/Plane/Sounds/real/short.wav</path></engine></fx></PropertyList>'
            text, fixed = gen_sounds.lengthen_short(xml, acroot, td, "Plane")
            self.assertEqual(len(fixed), 1)
            self.assertIn("aax/", text)
            import xml.etree.ElementTree as ET
            root = ET.fromstring(text)
            copy_ref = root.find("./fx/engine/path").text
            self.assertTrue(copy_ref.startswith("Aircraft/Plane/"))
            copy_path = os.path.join(acroot, copy_ref[len("Aircraft/"):])
            self.assertGreaterEqual(os.path.getsize(copy_path), gen_sounds.MIN_DATA_BYTES)
            with wave.open(copy_path, "rb") as w:
                self.assertGreater(w.getnframes(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
