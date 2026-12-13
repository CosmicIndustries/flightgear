#!/usr/bin/env python3
"""Joint-position sweep: the same manoeuvres with the UV joint at several stations along
the boom (model x, metres; wing trailing edge 2.11, stabiliser leading edge 4.66).

Usage: sweep_joint.py STOCK_CESSNA337_DIR BUILT_UVJ_DIR WORK_DIR [x ...]
Uses run_tests.py's JSBSim setup. Prints one table and writes WORK_DIR/sweep.txt.
"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_tests as R

STATIONS = [2.2, 2.8, 3.4, 4.0, 4.4]
GROUND_Z, SKID_X, SKID_Z = -1.333, 5.2, -0.076     # tail-skid point, model axes


def scen(jx):
    T = R.ev(0, R.START + [("tests/wl-on", 1), ("tests/ap-on", 1), ("uvjoint/joint-x-m", jx)], "start")
    REL = R.ev(20, [("tests/ap-on", 0)], "release")
    U = R.ev(22, [("/controls/uvjoint/lock", 0)], "unlock")
    return {
        # fishtail: 20 deg at 0.5 Hz, then 10 deg at 1 Hz
        "fish": ("C337UVJ", "cruise150", 60, [T, REL, U,
                 R.ev(25, [("tests/ft-t0", 25), ("tests/ft-amp", 1.0), ("tests/ft-hz", 0.5), ("tests/ft-on", 1)]),
                 R.ev(41, [("tests/ft-t0", 41), ("tests/ft-amp", 0.5), ("tests/ft-hz", 1.0)]),
                 R.ev(57, [("tests/ft-on", 0)])]),
        # pitch: 10 deg tail-up step for 2 s at 120 kt
        "step": ("C337UVJ", "cruise120", 40, [T, REL, U,
                 R.ev(25, [("tests/pitch-base", 0.5)]), R.ev(27, [("tests/pitch-base", 0)])]),
    }


def window(rows, key, t0, t1):
    T = R.col(rows, "Time"); k = R.col(rows, key)
    return [r[k] for r in rows if t0 <= r[T] <= t1]


def main():
    stock, built, work = sys.argv[1:4]
    xs = [float(x) for x in sys.argv[4:]] or STATIONS
    os.makedirs(work, exist_ok=True)
    R.LOG += ["aero/moment/uvj-yaw-reaction", "aero/moment/uvj-pitch-reaction",
              "uvjoint/yaw-accel-rps2", "uvjoint/pitch-accel-rps2", "uvjoint/inertia-slugft2"]
    R.setup(stock, built, work)
    out = []
    hdr = ("%-6s %8s %9s %9s %9s %9s %9s %8s %8s %8s %8s" %
           ("joint", "inertia", "yaw r", "yaw r", "beta", "yawhinge", "pitch q", "Nz", "pitchhng", "react", "tail"))
    hdr2 = ("%-6s %8s %9s %9s %9s %9s %9s %8s %8s %8s %8s" %
            ("x m", "slugft2", "20/.5Hz", "10/1Hz", "20 deg", "klbft", "dps", "peak", "klbft", "klbft", "slide m"))
    out += [hdr, hdr2]
    for jx in xs:
        S = scen(jx)
        f, _ = R.run(work, "sweep_fish_%.1f" % jx, *S["fish"])
        s, _ = R.run(work, "sweep_step_%.1f" % jx, *S["step"])
        r1 = max(abs(v) for v in window(f, "velocities/r-rad_sec", 29, 41)) * 57.3
        r2 = max(abs(v) for v in window(f, "velocities/r-rad_sec", 45, 57)) * 57.3
        be = max(abs(v) for v in window(f, "aero/beta-deg", 29, 41))
        yh = max(abs(v) for v in window(f, "uvjoint/yaw-hinge-moment-lbft", 25, 57)) / 1000
        yr = max(abs(v) for v in window(f, "aero/moment/uvj-yaw-reaction", 25, 57)) / 1000
        fy = R.col(f, "aero/moment/uvj-yaw-reaction")
        ay = R.col(f, "uvjoint/yaw-accel-rps2")
        yaw_signs = [frow[fy] * frow[ay] for frow in f
                     if 25 <= frow[R.col(f, "Time")] <= 57 and abs(frow[ay]) > 1e-5]
        yaw_reaction_sign_ok = bool(yaw_signs) and all(value < 0 for value in yaw_signs)
        q = max(window(s, "velocities/q-rad_sec", 25, 30)) * 57.3
        nz = max(window(s, "accelerations/Nz", 25, 30))
        ph = max(abs(v) for v in window(s, "uvjoint/pitch-hinge-moment-lbft", 25, 30)) / 1000
        pr = max(abs(v) for v in window(s, "aero/moment/uvj-pitch-reaction", 25, 30)) / 1000
        fp = R.col(s, "aero/moment/uvj-pitch-reaction")
        ap = R.col(s, "uvjoint/pitch-accel-rps2")
        pitch_signs = [srow[fp] * srow[ap] for srow in s
                       if 25 <= srow[R.col(s, "Time")] <= 30 and abs(srow[ap]) > 1e-5]
        pitch_reaction_sign_ok = bool(pitch_signs) and all(value < 0 for value in pitch_signs)
        inert = window(s, "uvjoint/inertia-slugft2", 24, 25)[0]
        slide = (5.12 - jx) * math.sin(math.radians(20))
        out.append("%-6.1f %8.0f %9.1f %9.1f %9.1f %9.1f %9.1f %8.2f %8.1f %8.1f %8.2f" %
                   (jx, inert, r1, r2, be, yh, q, nz, ph, max(yr, pr), slide))
        out.append("   reaction sign: yaw %s, pitch %s (must oppose angular acceleration)" %
                   ("OK" if yaw_reaction_sign_ok else "BAD",
                    "OK" if pitch_reaction_sign_ok else "BAD"))
    # geometry: ground clearance of the tail skid with 5 deg tail-down at 10 deg nose-up rotation
    out.append("")
    out.append("tail-skid height (m) at 10 deg nose-up rotation, joint 5 / 15 deg tail down (stock 0.46):")
    for jx in xs:
        row = []
        for td in (5, 15):
            b = math.radians(-td); dx, dz = SKID_X - jx, SKID_Z - 0.55
            x, z = jx + dx * math.cos(b) - dz * math.sin(b), 0.55 + dx * math.sin(b) + dz * math.cos(b)
            a = math.radians(10); mx, mz = 0.803, GROUND_Z
            row.append(-(x - mx) * math.sin(a) + (z - mz) * math.cos(a))
        out.append("  x %.1f: %.2f / %.2f" % (jx, row[0], row[1]))
    out.append("boom clearance to rear prop tip at 20 deg yaw (m, 0.46 locked): " + ", ".join(
        "x %.1f: %.2f" % (jx, 0.46 - max(0.0, 2.85 - jx) * math.sin(math.radians(20))) for jx in xs))
    txt = "\n".join(out)
    print(txt)
    open(os.path.join(work, "sweep.txt"), "w").write(txt + "\n")


if __name__ == "__main__":
    main()
