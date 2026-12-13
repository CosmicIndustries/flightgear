#!/usr/bin/env python3
"""Input-validation regressions for EnGen recording analysis and synthesis."""
import json
import os
import sys
import tempfile
import unittest
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import engine_analyze as ea
import engine_gen as eg


def write_pcm24(path, values, channels=1, sr=44100):
    raw = bytearray()
    for value in values:
        raw.extend((int(value) & 0xFFFFFF).to_bytes(3, "little", signed=False))
    with wave.open(path, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(3)
        w.setframerate(sr)
        w.writeframes(bytes(raw))


class EnGenInputValidationTests(unittest.TestCase):
    def test_read_wav_decodes_signed_little_endian_24_bit_pcm(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "sample24.wav")
            values = [-8388608, -1, 0, 8388607]
            write_pcm24(path, values)
            samples, sr = ea.read_wav(path)
        self.assertEqual(sr, 44100)
        self.assertEqual(samples.size, len(values))
        expected = np.array(values, dtype=np.float64) / 8388608.0
        np.testing.assert_allclose(samples, expected, atol=1e-12)

    def test_read_wav_rejects_empty_files(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "empty.wav")
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(44100)
            with self.assertRaisesRegex(ValueError, "at least one frame"):
                ea.read_wav(path)

    def test_bandpass_rejects_cutoff_at_or_above_nyquist(self):
        with self.assertRaisesRegex(ValueError, "Nyquist"):
            ea.bandpass(np.ones(1024), 8000, 40, 4000)

    def test_bandpass_rejects_too_short_clip(self):
        with self.assertRaisesRegex(ValueError, "at least 32 samples"):
            ea.bandpass(np.ones(16), 44100, 40, 2000)

    def test_fold_score_rejects_zero_energy(self):
        samples = np.zeros(256, dtype=np.float64)
        with self.assertRaisesRegex(ValueError, "non-zero input energy"):
            ea.fold_score(samples, 0.0, 44100, 2000.0, 720)

    def test_phase_integration_rejects_zero_duration(self):
        with self.assertRaisesRegex(ValueError, "positive sample count"):
            ea.phase_cycles(0, 44100, 2000.0)

    def test_slot_analysis_rejects_zero_energy(self):
        with self.assertRaisesRegex(ValueError, "no measurable signal energy"):
            ea.slot_analysis(np.zeros(720), 4)

    def test_genome_rejects_constant_profile_and_emits_standard_json(self):
        with self.assertRaisesRegex(ValueError, "non-constant cycle profile"):
            ea.genome(np.ones(720), 4)
        profile = np.sin(2 * np.pi * np.arange(720) / 720.0)
        genome = ea.genome(profile, 4)
        self.assertIsNone(genome["unevenness_amp_ratio"])
        json.dumps({k: v for k, v in genome.items() if not k.startswith("_")}, allow_nan=False)

    def test_load_genome_rejects_mismatched_harmonic_arrays(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "bad.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"rpm": 2200, "cyl": 4, "genome": {"harm_amp": [1.0], "harm_phase": []}}, fh)
            with self.assertRaisesRegex(ValueError, "equal length"):
                eg.load_genome(path)

    def test_generator_rejects_zero_rpm_and_empty_render(self):
        gn = {"rpm_ref": 2200.0, "cyl": 4,
              "amp": np.array([1.0, 0.5]), "phase": np.array([0.0, 0.1]), "drift": 0.0}
        with self.assertRaisesRegex(ValueError, "RPM must be positive"):
            eg.amps_at_rpm(gn, 0.0)
        with self.assertRaisesRegex(ValueError, "at least two positive samples"):
            eg.render(gn, np.array([2200.0]))
        with self.assertRaisesRegex(ValueError, "duration must be positive"):
            eg.constant_rpm(2200.0, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
