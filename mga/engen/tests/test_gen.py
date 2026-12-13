#!/usr/bin/env python3
"""EnGen tests: closure (render -> re-analyze -> compare), RPM tracking on a ramp, level exponent."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUT, cruise_genome  # noqa: E402  (also puts engen/ on sys.path)
import engine_analyze as ea  # noqa: E402
import engine_gen as eg  # noqa: E402

SR = 44100
GENOME = cruise_genome()


def test_closure():
    gn = eg.load_genome(GENOME)
    y = eg.render(gn, eg.constant_rpm(gn["rpm_ref"], 3.6, SR), SR)
    assert np.isfinite(y).all() and np.abs(y).max() < 1.0
    path = os.path.join(OUT, "gen_closure.wav")
    ea.write_wav(path, y, SR)
    # The genome already carries one pass of the analyzer's 40-2000 Hz band-pass. Re-analyzing with the same band
    # would filter k=3 (56 Hz) a second time (measured 0.948 vs 0.947 predicted), so use a wider low edge here.
    r = ea.analyze(path, gn["cyl"], gn["rpm_ref"] * 0.9, gn["rpm_ref"] * 1.1, (5.0, 2000.0), OUT)
    orig = json.load(open(GENOME))
    rpm_err = abs(r["rpm"] - gn["rpm_ref"]) / gn["rpm_ref"] * 100
    a0 = np.array(orig["genome"]["harm_amp"][:16])
    a1 = np.array(r["genome"]["harm_amp"][:16])
    big = a0 > 0.01 * a0.max()
    rel = np.abs(a1[big] - a0[big]) / a0[big]
    s0 = np.array(orig["slots"]["slot_rel_amplitude"])
    s1 = np.array(r["slots"]["slot_rel_amplitude"])
    print("closure: rpm err %.4f%%  harmonic rel err max %.4f (n=%d)  slot err max %.4f  periodic %.3f"
          % (rpm_err, rel.max(), big.sum(), np.abs(s1 - s0).max(), r["periodic_fraction"]))
    print("  slots orig", np.round(s0, 3), "regen", np.round(s1, 3))
    assert rpm_err < 0.02, "rpm not recovered"
    assert rel.max() < 0.03, "harmonic amplitudes not reproduced"
    assert np.abs(s1 - s0).max() < 0.03, "slot pattern not reproduced"
    assert r["periodic_fraction"] > 0.99, "regenerated clip should be fully periodic"


def peak_hz(seg, sr, lo=40.0, hi=140.0):
    nfft = 1 << 17
    X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), nfft))
    f = np.fft.rfftfreq(nfft, 1.0 / sr)
    s = (f >= lo) & (f <= hi)
    i = np.argmax(X[s])
    return float(f[s][i])


def test_ramp():
    gn = eg.load_genome(GENOME)
    secs = 5.0
    n = int(secs * SR)
    curve = np.linspace(1800.0, 2400.0, n)
    y = eg.render(gn, curve, SR)
    assert np.isfinite(y).all() and np.abs(y).max() < 1.0
    ea.write_wav(os.path.join(OUT, "gen_ramp.wav"), y, SR)
    worst = 0.0
    win = int(0.5 * SR)
    for c in np.linspace(0.6, secs - 0.6, 9):
        i = int(c * SR)
        rpm_mid = curve[i]
        want = rpm_mid * gn["cyl"] / 120.0
        got = peak_hz(y[i - win // 2:i + win // 2], SR)
        worst = max(worst, abs(got - want))
    print("ramp: worst firing-frequency error %.2f Hz across 9 windows (rpm 1800 -> 2400)" % worst)
    assert worst < 1.5, "firing frequency does not follow rpm"


def test_level_exp():
    gn = eg.load_genome(GENOME)
    a_ref = eg.amps_at_rpm(gn, gn["rpm_ref"], level_exp=0.0)
    a_exp = eg.amps_at_rpm(gn, gn["rpm_ref"], level_exp=1.0)
    assert np.allclose(a_ref, a_exp), "level_exp must not change the reference point"
    a_hi = eg.amps_at_rpm(gn, gn["rpm_ref"] * 1.2, level_exp=1.0)
    a_hi0 = eg.amps_at_rpm(gn, gn["rpm_ref"] * 1.2, level_exp=0.0)
    ok = a_hi0 > 0
    assert np.allclose(a_hi[ok] / a_hi0[ok], 1.2), "level exponent not applied"
    print("level_exp: reference point unchanged, 1.2x rpm gives 1.2x level at exponent 1")


if __name__ == "__main__":
    test_closure()
    test_ramp()
    test_level_exp()
    print("EnGen tests passed")
