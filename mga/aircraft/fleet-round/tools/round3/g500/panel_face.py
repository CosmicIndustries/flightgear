#!/usr/bin/env python3
"""Find the instrument panel face in an AC model: for each object, the FG-frame x of vertices that lie in a
y/z window (the instrument area). AC frame -> FG frame: x=x, y=-z, z=y (plus OBJECT loc offsets, nested).
Usage: panel_face.py file.ac ymin ymax zmin zmax"""
import sys, collections
f, y0, y1, z0, z1 = sys.argv[1], *map(float, sys.argv[2:6])
lines = open(f, errors="replace").read().split("\n")
stats = collections.defaultdict(list)
stack = []  # (loc, kids_left)
name = "?"; loc = [0, 0, 0]; i = 0
def cur_off():
    o = [0, 0, 0]
    for l, _ in stack:
        o = [o[k] + l[k] for k in range(3)]
    return o
pending_loc = [0, 0, 0]
while i < len(lines):
    t = lines[i].split()
    if not t:
        i += 1; continue
    if t[0] == "OBJECT":
        name = "?"; pending_loc = [0, 0, 0]
    elif t[0] == "name":
        name = " ".join(t[1:]).strip('"')
    elif t[0] == "loc":
        pending_loc = list(map(float, t[1:4]))
    elif t[0] == "numvert":
        n = int(t[1]); off = cur_off()
        for l in lines[i + 1:i + 1 + n]:
            a = list(map(float, l.split()[:3]))
            ax, ay, az = a[0] + off[0] + pending_loc[0], a[1] + off[1] + pending_loc[1], a[2] + off[2] + pending_loc[2]
            fx, fy, fz = ax, -az, ay
            if y0 <= fy <= y1 and z0 <= fz <= z1:
                stats[name].append(fx)
        i += n
    elif t[0] == "kids":
        k = int(t[1])
        # pop finished parents
        if k > 0:
            stack.append((pending_loc, k))
        else:
            while stack:
                l, left = stack.pop()
                if left - 1 > 0:
                    stack.append((l, left - 1)); break
    i += 1
for nm, xs in sorted(stats.items(), key=lambda kv: -len(kv[1]))[:15]:
    xs.sort()
    print(f"{nm:30s} n={len(xs):5d} x min {xs[0]:.4f} median {xs[len(xs)//2]:.4f} max {xs[-1]:.4f}")
