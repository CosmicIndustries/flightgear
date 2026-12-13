#!/usr/bin/env python3
"""Top, side and front views of each mesh, to check shapes by eye. Usage: views.py ROOT OUT.png"""
import os, pickle, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
ROOT, OUT = sys.argv[1], sys.argv[2]
names = [(a, b) for a, b in [x.split(":") for x in (sys.argv[3].split(",") if len(sys.argv) > 3 else ["b21:Cosmic-B21", "rq180:Cosmic-RQ180", "f47:Cosmic-F47", "sr72:Cosmic-SR72"])]]
fig, axes = plt.subplots(len(names), 3, figsize=(15, 4 * len(names)))
for row, (n, d) in zip(axes, names):
    spec, objs = pickle.load(open(os.path.join(ROOT, d, ".mesh.pkl"), "rb"))
    for ax, (i, j, title) in zip(row, ((1, 0, "top"), (0, 2, "side"), (1, 2, "front"))):
        polys = []; cols = []
        for o in objs:
            c = "0.6" if o.name != "landing_gear" else "tab:orange"
            for _, m, ix in o.f:
                polys.append([(o.v[k][i], o.v[k][j]) for k in ix]); cols.append(c)
        ax.add_collection(PolyCollection(polys, facecolors=cols, edgecolors="0.25", linewidths=0.15, alpha=0.5))
        ax.autoscale(); ax.set_aspect("equal")
        if title == "top": ax.invert_yaxis()
        ax.set_title("%s %s" % (spec["title"].split(" (")[0], title), fontsize=9)
plt.tight_layout(); plt.savefig(OUT, dpi=55)
