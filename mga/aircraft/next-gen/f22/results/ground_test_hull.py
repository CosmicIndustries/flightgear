#!/usr/bin/env python3
"""Ground-attitude test ("this is how we test planes") on side-profile hulls.
Pitch the model nose-up about the main-wheel contact in steps, report each part's
clearance above the ground, and draw side views.
Usage: ground_test_hull.py hulls.json out.png [pivot_x pivot_z]
Default pivot = bottom of the drawn main wheel."""
import json, math, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ANGLES = [0, 5, 8, 11, 13, 16, 20]
d = json.load(open(sys.argv[1])); H = d["hulls"]
wheel = H["left-main-wheel"]
px = sum(p[0] for p in wheel) / len(wheel)
pz = min(p[1] for p in wheel)
if len(sys.argv) > 4: px, pz = float(sys.argv[3]), float(sys.argv[4])
SKIP = {"left-main-wheel", "left-gear-strut", "left-main-door-down"}   # the pivot itself


def pitch(p, deg):
    a = math.radians(deg); dx, dz = p[0] - px, p[1] - pz
    return (px + dx * math.cos(a) + dz * math.sin(a), pz - dx * math.sin(a) + dz * math.cos(a))


fig, axes = plt.subplots(len(ANGLES), 1, figsize=(13, 2.4 * len(ANGLES)))
print("pivot (main wheel contact) x=%.2f z=%.2f m" % (px, pz))
print("%-7s %-34s %s" % ("pitch", "result", "lowest parts, clearance above ground (m)"))
for ax, deg in zip(axes, ANGLES):
    lows = {}
    for n, pts in H.items():
        pv = [pitch(p, deg) for p in pts]
        lows[n] = min(p[1] for p in pv) - pz
        c = "tab:red" if lows[n] < -0.01 and n not in SKIP else ("tab:green" if n in SKIP else "tab:blue")
        xs = [p[0] for p in pv] + [pv[0][0]]; zs = [p[1] - pz for p in pv] + [pv[0][1] - pz]
        ax.fill(xs, zs, color=c, alpha=0.35, lw=0.6, ec=c)
    order = sorted((z, n) for n, z in lows.items() if n not in SKIP)
    hit = [n for z, n in order if z < -0.01]
    res = ("SCRAPES: " + ", ".join(hit)) if hit else "nothing touches"
    print("%-7s %-34s %s" % ("%d deg" % deg, res[:34], ", ".join("%s %.2f" % (n, z) for z, n in order[:4])))
    ax.axhline(0, color="saddlebrown", lw=2)
    ax.set_aspect("equal"); ax.set_xlim(-10, 10); ax.set_ylim(-0.6, 6)
    ax.set_title("F-22 (FGAddon) nose-up %d deg about main wheels: %s" % (deg, res), fontsize=10)
plt.tight_layout(); plt.savefig(sys.argv[2], dpi=70)
