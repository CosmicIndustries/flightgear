#!/usr/bin/env python3
"""engine_analyze.py - pull an engine's firing pattern out of a recording.

Steps
  1. band-pass the clip, search RPM (and a linear drift) by cycle-synchronous folding:
     the right RPM makes the 720-degree crank cycle repeat, so the folded average
     explains the most variance
  2. fold at the best RPM -> one averaged 4-stroke cycle (the "cycle profile")
  3. split the cycle into N firing slots, measure each slot's energy (evenness)
  4. Fourier "genome": harmonics of the cycle rate; report how much of the profile
     K = 8 / 16 / 32 / 64 harmonics keep, and split firing harmonics (k multiple of N)
     from unevenness side-bands (k not a multiple of N)
  5. re-synthesise the clip from the truncated genome (closure test) and save wavs

Needs numpy, scipy, matplotlib. Read-only on the input file.
"""
import argparse
import json
import math
import os
import wave

import numpy as np
from scipy import signal


# ---------------------------------------------------------------- io
def read_wav(path):
    """Read uncompressed little-endian PCM WAV, including the common 24-bit format."""
    with wave.open(path, "rb") as w:
        sr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    if sr <= 0 or n <= 0 or ch <= 0:
        raise ValueError("WAV must contain at least one frame, channel, and a valid sample rate")
    expected = n * ch * sw
    if len(raw) != expected:
        raise ValueError("WAV frame data is truncated: expected %d bytes, got %d" % (expected, len(raw)))
    if sw == 1:
        x = (np.frombuffer(raw, "u1").astype(np.float64) - 128.0) / 128.0
    elif sw == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float64) / 32768.0
    elif sw == 3:
        # 24-bit PCM has no native NumPy integer dtype: unpack and sign-extend
        # the little-endian three-byte samples into signed 32-bit integers.
        b = np.frombuffer(raw, "u1").reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v & 0x800000, v - 0x1000000, v)
        x = v.astype(np.float64) / 8388608.0
    elif sw == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError("unsupported sample width %d (expected 8, 16, 24, or 32-bit PCM)" % sw)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if x.size == 0 or not np.isfinite(x).all():
        raise ValueError("WAV contains no usable finite audio samples")
    return x, sr


def write_wav(path, x, sr):
    y = np.clip(x, -1.0, 1.0)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((y * 32767).astype("<i2").tobytes())


def bandpass(x, sr, lo, hi):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 1 or x.size < 32 or not np.isfinite(x).all():
        raise ValueError("band-pass input must be a finite one-dimensional clip of at least 32 samples")
    if not math.isfinite(sr) or sr <= 0:
        raise ValueError("sample rate must be positive")
    if not math.isfinite(lo) or not math.isfinite(hi) or not 0 < lo < hi < sr / 2:
        raise ValueError("band must satisfy 0 < low < high < Nyquist (%.1f Hz)" % (sr / 2))
    sos = signal.butter(4, [lo, hi], btype="band", fs=sr, output="sos")
    try:
        return signal.sosfiltfilt(sos, x)
    except ValueError as exc:
        raise ValueError("audio clip is too short for the requested band-pass filter") from exc


# ---------------------------------------------------------------- folding
def phase_cycles(n, sr, rpm, drift=0.0):
    """crank-cycle phase (in 720-degree cycles) of each sample; rpm drifts linearly by +-drift/2 over the clip"""
    if n <= 0 or not math.isfinite(sr) or sr <= 0 or not math.isfinite(rpm) or rpm <= 0 or not math.isfinite(drift):
        raise ValueError("phase integration needs positive sample count, sample rate, RPM, and finite drift")
    t = np.arange(n) / sr
    T = n / sr
    return (rpm / 120.0) * (t + drift * (t * t / (2.0 * T) - t / 2.0))


def fold(x, ph, nbins):
    idx = np.minimum(((ph % 1.0) * nbins).astype(np.int64), nbins - 1)
    s = np.bincount(idx, weights=x, minlength=nbins)
    c = np.bincount(idx, minlength=nbins)
    return s / np.maximum(c, 1), idx


def fold_score(x, xx, sr, rpm, nbins, drift=0.0):
    if not math.isfinite(xx) or xx <= 0:
        raise ValueError("fold score requires a non-zero input energy")
    if len(x) == 0 or not np.isfinite(x).all():
        raise ValueError("fold score requires a non-empty finite clip")
    if not math.isfinite(sr) or sr <= 0:
        raise ValueError("fold score sample rate must be positive")
    if not math.isfinite(rpm) or rpm <= 0 or nbins <= 0:
        raise ValueError("fold score requires positive RPM and bin count")
    ph = phase_cycles(len(x), sr, rpm, drift)
    prof, idx = fold(x, ph, nbins)
    r = x - prof[idx]
    return 1.0 - float(r @ r) / xx


def search_rpm(x, sr, lo, hi, nbins, top=5):
    if not math.isfinite(lo) or not math.isfinite(hi) or not 0 < lo < hi:
        raise ValueError("RPM search bounds must satisfy 0 < rpm_min < rpm_max")
    if nbins < 4 or top < 1:
        raise ValueError("RPM search needs at least 4 bins and one candidate")
    if len(x) < 32 or not np.isfinite(x).all() or float(x @ x) <= 0:
        raise ValueError("RPM search requires a non-silent finite clip")
    n = len(x)
    xx = float(x @ x)
    cycles_hi = hi / 120.0 * n / sr
    step = 0.35 / (nbins * cycles_hi)
    grid = lo * np.exp(np.arange(0.0, np.log(hi / lo) + step, step))
    sc = np.array([fold_score(x, xx, sr, r, nbins) for r in grid])
    pk, _ = signal.find_peaks(sc, distance=max(1, int(0.02 / step)))
    pk = pk[np.argsort(sc[pk])[::-1]][:top]
    if len(pk) == 0:
        pk = np.array([int(np.argmax(sc))])
    return [(float(grid[i]), float(sc[i])) for i in pk], step


def refine(x, sr, rpm0, step0, nfinal):
    """two finer fold stages, then a small rpm x drift search at full resolution"""
    n = len(x)
    xx = float(x @ x)
    best = rpm0
    span = 6.0 * step0
    for nb in (120, nfinal):
        cyc = best / 120.0 * n / sr
        st = 0.35 / (nb * cyc)
        g = best * np.exp(np.arange(-span, span + st, st))
        s = [fold_score(x, xx, sr, r, nb) for r in g]
        best = float(g[int(np.argmax(s))])
        span = 2.0 * st * (nb / 120.0 if nb == nfinal else 1.0) * 3
    cyc = best / 120.0 * n / sr
    st = 0.35 / (nfinal * cyc)
    best_sc, best_r, best_d = -1.0, best, 0.0
    for d in np.linspace(-0.03, 0.03, 13):
        g = best * np.exp(np.arange(-8 * st, 8 * st + st, st))
        for r in g:
            sc = fold_score(x, xx, sr, r, nfinal, d)
            if sc > best_sc:
                best_sc, best_r, best_d = sc, float(r), float(d)
    return best_r, best_d, best_sc


# ---------------------------------------------------------------- cycle analysis
def slot_analysis(prof, N):
    prof = np.asarray(prof, dtype=np.float64)
    if N <= 0 or prof.ndim != 1 or prof.size == 0 or len(prof) % N:
        raise ValueError("slot analysis needs a non-empty profile divisible by a positive cylinder count")
    if not np.isfinite(prof).all():
        raise ValueError("slot profile must contain only finite samples")
    nb = len(prof)
    P = nb // N
    w = max(3, nb // 72)
    k = np.ones(w) / w
    env = np.convolve(np.concatenate([prof ** 2] * 3), k, mode="same")[nb:2 * nb]
    m = env.reshape(N, P).mean(axis=0)
    phi0 = int(np.argmin(m))
    rolled = np.roll(prof, -phi0)
    slots = rolled.reshape(N, P)
    E = (slots ** 2).sum(axis=1)
    if not np.isfinite(E).all() or E.mean() <= 0:
        raise ValueError("slot analysis found no measurable signal energy")
    rel = np.sqrt(E / E.mean())
    return {
        "slot_start_deg": [float(((phi0 + j * P) % nb) / nb * 720.0) for j in range(N)],
        "slot_rel_amplitude": [float(v) for v in rel],
        "slot_peak": [float(np.abs(s).max()) for s in slots],
        "evenness_cv": float(np.std(E) / np.mean(E)),
    }


def genome(prof, N, kmax=64):
    nb = len(prof)
    C = np.fft.rfft(prof) / nb
    amp = 2.0 * np.abs(C[1:kmax + 1])
    ph = np.angle(C[1:kmax + 1])
    var = float(np.sum((prof - prof.mean()) ** 2))
    if not math.isfinite(var) or var <= 0:
        raise ValueError("genome analysis requires a non-constant cycle profile")

    def keep(ks):
        Z = np.zeros_like(C)
        Z[0] = C[0]
        for k in ks:
            if k < len(C):
                Z[k] = C[k]
        return np.fft.irfft(Z * nb, nb)  # C was divided by nb above, so scale back

    out = {"harm_amp": [float(a) for a in amp], "harm_phase": [float(p) for p in ph]}
    out["captured_by_first_K_cycle_harmonics"] = {}
    for K in (8, 16, 32, 64):
        r = prof - keep(range(1, K + 1))
        out["captured_by_first_K_cycle_harmonics"][str(K)] = 1.0 - float(r @ r) / var
    out["captured_by_first_K_firing_harmonics_only"] = {}
    for K in (8, 16):
        r = prof - keep([N * j for j in range(1, K + 1)])
        out["captured_by_first_K_firing_harmonics_only"][str(K)] = 1.0 - float(r @ r) / var
    ks = np.arange(1, kmax + 1)
    pw = amp ** 2
    even = float(pw[ks % N == 0].sum())
    odd = float(pw[ks % N != 0].sum())
    # Treat energy at floating-point noise level as absent. JSON has no
    # standard NaN/Infinity values, so an undefined ratio is emitted as null.
    even_floor = np.finfo(np.float64).eps * max(even + odd, np.finfo(np.float64).tiny) * 16.0
    out["unevenness_amp_ratio"] = float(np.sqrt(odd / even)) if even > even_floor else None
    out["_keep"] = keep
    return out


def resynth(x, sr, rpm, drift, nfinal, g, K, rms):
    ph = phase_cycles(len(x), sr, rpm, drift)
    prof = g["_keep"](range(1, K + 1))
    idx = np.minimum(((ph % 1.0) * len(prof)).astype(np.int64), len(prof) - 1)
    y = prof[idx]
    return y * (rms / (np.sqrt(np.mean(y ** 2)) + 1e-12))


def spectral_peaks(x, sr, lo=20.0, hi=1500.0, top=10):
    n = len(x)
    nfft = 1 << int(np.ceil(np.log2(n * 4)))
    X = np.abs(np.fft.rfft(x * np.hanning(n), nfft))
    f = np.fft.rfftfreq(nfft, 1.0 / sr)
    sel = (f >= lo) & (f <= hi)
    pk, _ = signal.find_peaks(X[sel], prominence=X[sel].max() * 0.03, distance=int(2.0 / (f[1] - f[0])))
    pk = pk[np.argsort(X[sel][pk])[::-1]][:top]
    ff, XX = f[sel], X[sel]
    return [(float(ff[i]), float(20 * np.log10(XX[i] / XX.max()))) for i in pk], f, X


# ---------------------------------------------------------------- plots
def make_plot(path, name, xb, sr, res, prof, g, N, fcyc, f, X):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 2, figsize=(13, 8))
    fmax = min(max(600.0, fcyc * N * 8), 1500.0)
    sel = f <= fmax
    ax[0, 0].plot(f[sel], 20 * np.log10(X[sel] / X.max() + 1e-9), lw=0.6, color="0.3")
    for k in range(1, int(fmax / fcyc) + 1):
        ax[0, 0].axvline(k * fcyc, color="tab:red" if k % N == 0 else "tab:blue",
                         lw=1.0 if k % N == 0 else 0.4, alpha=0.7)
    ax[0, 0].set_ylim(-70, 3)
    ax[0, 0].set_title("%s spectrum  (red = firing harmonics, blue = other cycle harmonics)" % name, fontsize=9)
    ax[0, 0].set_xlabel("Hz")

    nb = len(prof)
    deg = np.arange(nb) / nb * 720.0
    ax[0, 1].plot(deg, prof, color="0.2", lw=0.8, label="folded cycle")
    ax[0, 1].plot(deg, g["_keep"](range(1, 9)), lw=1.0, label="8 harmonics")
    ax[0, 1].plot(deg, g["_keep"](range(1, 17)), lw=1.0, label="16 harmonics")
    for s in res["slots"]["slot_start_deg"]:
        ax[0, 1].axvline(s, color="tab:green", lw=0.6, ls="--")
    ax[0, 1].set_title("averaged 720 deg cycle, slot boundaries, truncated fits", fontsize=9)
    ax[0, 1].set_xlabel("crank deg (origin arbitrary)")
    ax[0, 1].legend(fontsize=7)

    ax[1, 0].bar(range(1, N + 1), res["slots"]["slot_rel_amplitude"], color="tab:green")
    ax[1, 0].axhline(1.0, color="k", lw=0.5)
    ax[1, 0].set_title("firing slot amplitude (1.0 = even)  cv=%.3f" % res["slots"]["evenness_cv"], fontsize=9)
    ax[1, 0].set_xlabel("slot (time order)")

    amp = np.array(g["harm_amp"])
    ks = np.arange(1, len(amp) + 1)
    ax[1, 1].bar(ks, amp, color=["tab:red" if k % N == 0 else "tab:blue" for k in ks])
    ax[1, 1].set_yscale("log")
    ax[1, 1].axvline(8.5, color="k", lw=0.5, ls=":")
    ax[1, 1].axvline(16.5, color="k", lw=0.5, ls=":")
    ax[1, 1].set_title("Fourier genome: cycle-harmonic amplitude (dotted: 8, 16)", fontsize=9)
    ax[1, 1].set_xlabel("harmonic of cycle rate")
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


# ---------------------------------------------------------------- main
def analyze(path, cyl, rpm_lo, rpm_hi, band, outdir, peaks_only=False):
    name = os.path.splitext(os.path.basename(path))[0]
    if not isinstance(cyl, int) or cyl <= 0:
        raise ValueError("cylinder count must be a positive integer")
    if not math.isfinite(rpm_lo) or not math.isfinite(rpm_hi) or not 0 < rpm_lo < rpm_hi:
        raise ValueError("RPM bounds must satisfy 0 < rpm_min < rpm_max")
    if len(band) != 2:
        raise ValueError("band must contain low and high cutoff frequencies")
    x, sr = read_wav(path)
    xb = bandpass(x, sr, band[0], band[1])
    energy = float(xb @ xb)
    if not math.isfinite(energy) or energy <= np.finfo(np.float64).eps:
        raise ValueError("selected band contains no measurable audio energy")
    res = {"file": os.path.basename(path), "sr": sr, "seconds": len(x) / sr, "cyl": cyl}
    pk, f, X = spectral_peaks(xb, sr)
    res["spectral_peaks_hz_db"] = pk
    if peaks_only:
        return res
    nfinal = 180 * cyl
    cands, step = search_rpm(xb, sr, rpm_lo, rpm_hi, 24)
    res["rpm_candidates_coarse"] = [{"rpm": r, "score": s} for r, s in cands]
    # The coarse 24-bin fold slightly favours higher RPM (shorter bins), so an alias that only carries the
    # firing harmonics (e.g. 4/3 x the true RPM) can edge out the true cycle there. Refine every close
    # coarse candidate at full resolution and keep the best fine score.
    close = [c for c in cands if c[1] >= cands[0][1] - 0.05][:3]
    rpm, drift, sc = max((refine(xb, sr, c[0], step, nfinal) for c in close), key=lambda t: t[2])
    res["rpm"] = rpm
    res["rpm_drift_over_clip"] = drift
    res["firing_hz"] = rpm * cyl / 120.0
    res["periodic_fraction"] = sc
    ph = phase_cycles(len(xb), sr, rpm, drift)
    prof, _ = fold(xb, ph, nfinal)
    res["slots"] = slot_analysis(prof, cyl)
    g = genome(prof, cyl)
    res["genome"] = {k: v for k, v in g.items() if not k.startswith("_")}
    rms = float(np.sqrt(np.mean(xb ** 2)))
    os.makedirs(outdir, exist_ok=True)
    res["resynth_periodic_fraction"] = {}
    xx = float(xb @ xb)
    for K in (8, 16):
        y = resynth(xb, sr, rpm, drift, nfinal, g, K, rms)
        write_wav(os.path.join(outdir, "%s.resynth_K%d.wav" % (name, K)), y, sr)
        # how much of the clip does the K-harmonic model explain (gain fitted by least squares)
        a = float(xb @ y) / float(y @ y)
        r = xb - a * y
        res["resynth_periodic_fraction"][str(K)] = 1.0 - float(r @ r) / xx
    make_plot(os.path.join(outdir, name + ".png"), name, xb, sr, res, prof, g, cyl, rpm / 120.0, f, X)
    with open(os.path.join(outdir, name + ".json"), "w") as fh:
        json.dump(res, fh, indent=1)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--cyl", type=int, default=4)
    ap.add_argument("--rpm-min", type=float, default=500.0)
    ap.add_argument("--rpm-max", type=float, default=3000.0)
    ap.add_argument("--band", type=float, nargs=2, default=[40.0, 2000.0])
    ap.add_argument("--out", default="out")
    ap.add_argument("--peaks-only", action="store_true")
    a = ap.parse_args()
    r = analyze(a.wav, a.cyl, a.rpm_min, a.rpm_max, a.band, a.out, a.peaks_only)
    print(json.dumps({k: v for k, v in r.items() if k != "genome"}, indent=1))
    if "genome" in r:
        g = r["genome"]
        print("captured by first K cycle harmonics:", {k: round(v, 3) for k, v in g["captured_by_first_K_cycle_harmonics"].items()})
        print("captured by firing harmonics only  :", {k: round(v, 3) for k, v in g["captured_by_first_K_firing_harmonics_only"].items()})
        ratio = g["unevenness_amp_ratio"]
        print("unevenness amp ratio:", "n/a (no firing harmonics)" if ratio is None else round(ratio, 3))


if __name__ == "__main__":
    main()
