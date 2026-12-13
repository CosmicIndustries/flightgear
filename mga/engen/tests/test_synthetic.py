#!/usr/bin/env python3
"""Ground-truth test: build a 4-cyl engine with known RPM and known uneven cylinders, run the analyzer, compare."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUT  # noqa: E402  (also puts engen/ on sys.path)
import engine_analyze as ea  # noqa: E402


def synth(rpm=2250.0, gains=(1.0, 0.8, 1.15, 0.9), sr=44100, secs=3.6, drift=0.0, noise=0.5, seed=1):
    rng = np.random.default_rng(seed)
    n = int(sr * secs)
    ph = ea.phase_cycles(n, sr, rpm, drift)
    t = np.arange(n) / sr
    N = len(gains)
    imp = np.zeros(n)
    for c in range(int(ph[-1]) + 1):
        for k in range(N):
            e = c + (180.0 * k + 20.0) / 720.0
            if e > ph[-1]:
                continue
            ti = np.interp(e, ph, t)
            imp[int(round(ti * sr))] += gains[k]
    tk = np.arange(int(0.05 * sr)) / sr
    h = np.exp(-tk / 0.006) * (np.sin(2 * np.pi * 170 * tk) + 0.5 * np.sin(2 * np.pi * 340 * tk + 1.0))
    x = np.convolve(imp, h)[:n]
    nz = rng.standard_normal(n)
    nz = ea.bandpass(nz, sr, 30, 4000)
    x = x / np.sqrt(np.mean(x ** 2)) + noise * nz / np.sqrt(np.mean(nz ** 2))
    return x / np.abs(x).max() * 0.5, sr


def run(label, drift, noise, assert_ok):
    gains = (1.0, 0.8, 1.15, 0.9)
    x, sr = synth(drift=drift, noise=noise)
    path = os.path.join(OUT, "synth_%s.wav" % label)
    ea.write_wav(path, x, sr)
    r = ea.analyze(path, 4, 1900.0, 2600.0, (40.0, 2000.0), OUT)
    truth = np.array(gains) / np.sqrt(np.mean(np.array(gains) ** 2))
    got = np.array(r["slots"]["slot_rel_amplitude"])
    best = min((np.abs(np.roll(got, s) - truth).max(), s) for s in range(4))
    rpm_err = abs(r["rpm"] - 2250.0) / 2250.0 * 100
    print("%-10s rpm=%.2f err=%.4f%% drift=%.3f periodic=%.3f slot_err=%.3f  slots=%s truth=%s"
          % (label, r["rpm"], rpm_err, r["rpm_drift_over_clip"], r["periodic_fraction"], best[0],
             np.round(np.roll(got, best[1]), 3), np.round(truth, 3)))
    if assert_ok:
        assert rpm_err < 0.15, "rpm error too big"
        assert best[0] < 0.10, "slot amplitudes off"
        assert r["genome"]["captured_by_first_K_cycle_harmonics"]["64"] > 0.9
    return r


def test_clean():
    run("clean", 0.0, 0.5, True)


def test_drift_0_3pct():
    run("drift0.3", 0.003, 0.5, True)


def report_only_cases():
    """known limits, printed but not asserted: heavy noise, and 1.5% drift (where the lock is lost)"""
    run("noisy", 0.0, 1.5, False)
    run("drift1.5", 0.015, 0.5, False)


if __name__ == "__main__":
    test_clean()
    test_drift_0_3pct()
    report_only_cases()
    print("synthetic ground-truth checks passed")
