#!/usr/bin/env python3
"""overlap_check.py GEN_COCKPIT_DIR: every pair of instruments in the generated cockpits (Air Tractors, Decathlon,
Citabria), compared by the outer edge of each bezel ring (radius x 1.13, as gen_cockpit.py draws it) and the
radio stack's rectangle. Prints each pair closer than 1 mm and the smallest gap per cockpit."""
import importlib.util, itertools, math, os, sys
d = sys.argv[1]
sys.path.insert(0, d)
spec = importlib.util.spec_from_file_location("gc", os.path.join(d, "gen_cockpit.py"))
gc = importlib.util.module_from_spec(spec); spec.loader.exec_module(gc)
bad_total = 0
for key, c in gc.COCKPITS.items():
    items = [(nm, y, dz, dia / 2 * 1.13) for nm, y, dz, dia in c["layout"]]
    worst = (9, None)
    bad = []
    for a, b in itertools.combinations(items, 2):
        gap = math.hypot(a[1] - b[1], a[2] - b[2]) - a[3] - b[3]
        if gap < worst[0]:
            worst = (gap, (a[0], b[0]))
        if gap < 0.001:
            bad.append("%s-%s %.1f mm" % (a[0], b[0], gap * 1000))
    # radio stack (GA: y 0.065..0.205, z row0-0.125..row0+0.04; AT: y 0.16..W-0.015, below row0-0.12)
    if c["kind"] == "ga":
        y0, y1, z0, z1 = 0.065, 0.205, -0.125, 0.04
    else:
        y0, y1, z0, z1 = 0.16, c["W"] - 0.015, -9, -0.12
    for nm, y, dz, r in items:
        cy, cz = min(max(y, y0), y1), min(max(dz, z0), z1)
        gap = math.hypot(y - cy, dz - cz) - r
        if gap < 0.001:
            bad.append("%s-radios %.1f mm" % (nm, gap * 1000))
        if gap < worst[0]:
            worst = (gap, (nm, "radios"))
    edge = max(abs(y) + r for nm, y, dz, r in items)
    if edge > c["W"] - 0.005:
        bad.append("outer gauge edge %.3f past panel half-width %.3f" % (edge, c["W"]))
    print("%-10s smallest gap %.1f mm (%s)%s" % (key, worst[0] * 1000, "/".join(worst[1]),
                                                ("  OVERLAPS: " + "; ".join(bad)) if bad else "  ok"))
    bad_total += len(bad)
sys.exit(1 if bad_total else 0)
