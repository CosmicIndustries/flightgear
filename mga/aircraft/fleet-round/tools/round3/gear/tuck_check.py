#!/usr/bin/env python3
"""tuck_check.py: how far the Seminole's retracted main wheel sits below the wing's lower skin.
Reads SenecaII.ac (object locs nested), rotates the GearLeft objects 90 deg about the model's gear axis
(x along, through y=-1.51 z=0.80, FG frame), then compares the lowest wheel point with the lowest skin point of
the wing objects in the same y/x window."""
import math, sys
f = sys.argv[1]
lines = open(f, errors="replace").read().split("\n")
objs = []  # (name, [(x,y,z) FG frame])
stack = []
i = 0
name = None; loc = [0, 0, 0]
pending = []
def off():
    o = [0.0, 0.0, 0.0]
    for l in stack:
        o = [o[k] + l[k] for k in range(3)]
    return o
cur = None
while i < len(lines):
    t = lines[i].split()
    if not t:
        i += 1; continue
    if t[0] == "OBJECT":
        cur = {"name": "?", "loc": [0, 0, 0], "v": []}
    elif t[0] == "name" and cur is not None:
        cur["name"] = " ".join(t[1:]).strip('"')
    elif t[0] == "loc" and cur is not None:
        cur["loc"] = list(map(float, t[1:4]))
    elif t[0] == "numvert":
        n = int(t[1]); o = off()
        for l in lines[i + 1:i + 1 + n]:
            a = list(map(float, l.split()[:3]))
            ax, ay, az = [a[k] + o[k] + cur["loc"][k] for k in range(3)]
            cur["v"].append((ax, -az, ay))
        i += n
    elif t[0] == "kids":
        k = int(t[1])
        objs.append(cur)
        if k > 0:
            stack.append(cur["loc"]); pending.append(k)
        else:
            while pending:
                pending[-1] -= 1
                if pending[-1] > 0:
                    break
                pending.pop(); stack.pop()
    i += 1
def rot(p, ang, cy=-1.51, cz=0.80):
    y, z = p[1] - cy, p[2] - cz
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return (p[0], cy + c * y - s * z, cz + s * y + c * z)
gear = [o for o in objs if o["name"].startswith("GearLeft")]
print("gear objects:", [(o["name"], len(o["v"])) for o in gear])
for ang in (90, -90):
    pts = [rot(p, ang) for o in gear for p in o["v"]]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; zs = [p[2] for p in pts]
    print("rot %+d: x %.3f..%.3f y %.3f..%.3f z %.3f..%.3f" % (ang, min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)))
    wing = [p for o in objs if not o["name"].startswith("Gear") and "Cover" not in o["name"] for p in o["v"]
            if min(xs) <= p[0] <= max(xs) and min(ys) <= p[1] <= max(ys)]
    if wing:
        lo = min(p[2] for p in wing)
        names = sorted({o["name"] for o in objs for p in o["v"] if p in wing})
        print("   skin/structure in that x/y window: lowest z %.3f; wheel lowest z %.3f -> %s by %.0f mm  (%s)" % (
            lo, min(zs), "pokes below" if min(zs) < lo else "inside", abs(min(zs) - lo) * 1000, ", ".join(names[:8])))
