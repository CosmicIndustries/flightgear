#!/usr/bin/env python3
"""Ground-attitude test ("this is how we test planes"): pitch the model nose-up about the
main-wheel contact in steps, report each part's clearance and what touches first, and
draw side views. Usage: ground.py AIRCRAFT_ROOT name OUT.png"""
import math, os, pickle, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT, NAME, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
DIRS = dict(b21="Cosmic-B21", rq180="Cosmic-RQ180", f47="Cosmic-F47", sr72="Cosmic-SR72", fury="Cosmic-YFQ44", yfq42="Cosmic-YFQ42", faxx="Cosmic-FAXX", x59="Cosmic-X59", vectis="Cosmic-Vectis", x57="Cosmic-X57", x66="Cosmic-X66")
spec, objs = pickle.load(open(os.path.join(ROOT, DIRS[NAME], ".mesh.pkl"), "rb"))
main = spec["gear"]["wheels"][1][1]
PX, PZ = main[0], spec["z_ground"]
ANGLES = [0, 5, 8, 11, 13, 16, 20]


def pitch(p, deg):
    a = math.radians(deg); dx, dz = p[0] - PX, p[2] - PZ
    return (PX + dx * math.cos(a) + dz * math.sin(a), p[1], PZ - dx * math.sin(a) + dz * math.cos(a))


parts = {o.name: o.v for o in objs if o.name != "landing_gear" and not o.name.startswith("ab_")}   # plumes are light, not structure
# exact angle at which each part first touches (points aft of the mains come down)
first = {}
for n, vs in parts.items():
    angs = [math.degrees(math.atan2(z - PZ, x - PX)) for x, y, z in vs if x > PX + 0.05]
    if angs: first[n] = min(angs)
order = sorted(first.items(), key=lambda kv: kv[1])
lines = ["%s ground-attitude test: pivot = main wheels at x %.2f m, ground z %.2f m (model axes)" % (spec["title"], PX, PZ),
         "First touch, by part: " + ", ".join("%s at %.1f deg" % (n, a) for n, a in order[:5])]
fig, axes = plt.subplots(len(ANGLES), 1, figsize=(12, 2.4 * len(ANGLES)))
xmin = min(v[0] for vs in parts.values() for v in vs) - 1; xmax = max(v[0] for vs in parts.values() for v in vs) + 1
for ax, deg in zip(axes, ANGLES):
    lows = {}
    for n, vs in list(parts.items()) + [("landing_gear", [v for o in objs if o.name == "landing_gear" for v in o.v])]:
        pv = [pitch(v, deg) for v in vs]
        lows[n] = min(p[2] for p in pv) - PZ
        ax.scatter([p[0] for p in pv], [p[2] - PZ for p in pv], s=0.3,
                   color="tab:red" if (lows[n] < -0.01 and n != "landing_gear") else ("tab:gray" if n == "landing_gear" else "tab:blue"))
    hit = [n for n, z in sorted(lows.items(), key=lambda kv: kv[1]) if z < -0.01 and n != "landing_gear"]
    status = ("SCRAPES: " + ", ".join(hit)) if hit else "nothing scrapes"
    clr = ", ".join("%s %.2f" % (n, z) for n, z in sorted(lows.items(), key=lambda kv: kv[1]) if n != "landing_gear")
    lines.append("%2d deg: %s | clearance (m): %s" % (deg, status, clr))
    ax.axhline(0, color="saddlebrown", lw=2); ax.set_aspect("equal")
    ax.set_xlim(xmin, xmax); ax.set_ylim(-1, max(6, (xmax - xmin) * 0.12))
    ax.set_title("%s, nose-up %d deg: %s" % (spec["title"].split(" (")[0], deg, status), fontsize=10)
plt.tight_layout(); plt.savefig(OUT, dpi=60)
print("\n".join(lines))
