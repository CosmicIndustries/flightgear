#!/usr/bin/env python3
"""Shaded close-up of a next-gen jet straight from the generator (no FlightGear), for checking intakes and
nozzles by eye. Usage: shade.py NAME OUT.png "ex,ey,ez" "tx,ty,tz" [fov] ...more views as extra triples.
Model axes: X aft, Y right, Z up. Transparent materials (glass, plume) are skipped."""
import math, sys
import numpy as np
from PIL import Image
import build, supersonic
from aclib import MATERIALS


def tris(objs):
    out = []
    for o in objs:
        for _, m, ix in o.f:
            P = [o.v[i] for i in ix]
            for k in range(1, len(P) - 1):
                out.append((np.array([P[0], P[k], P[k + 1]], float), m))
    return out


def render(T, eye, tgt, fov=40, W=640, H=420):
    eye = np.array(eye, float); fwd = np.array(tgt, float) - eye; fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0, 0, 1.0]); right /= np.linalg.norm(right); up = np.cross(right, fwd)
    f = (W / 2) / math.tan(math.radians(fov / 2))
    img = np.zeros((H, W, 3), np.float32); img[:] = (0.62, 0.72, 0.85)
    zb = np.full((H, W), np.inf, np.float32)
    light = np.array([0.3, -0.4, 0.85]); light /= np.linalg.norm(light)
    yy, xx = np.mgrid[0:H, 0:W]
    for P, m in T:
        name, rgb, amb, emis, spec, shi, trans = MATERIALS[m]
        if trans > 0.3: continue
        Q = P - eye; d = Q @ fwd
        if (d < 0.05).any(): continue
        sx = W / 2 + f * (Q @ right) / d; sy = H / 2 - f * (Q @ up) / d
        x0, x1 = max(0, int(sx.min())), min(W - 1, int(sx.max()) + 1); y0, y1 = max(0, int(sy.min())), min(H - 1, int(sy.max()) + 1)
        if x0 > x1 or y0 > y1: continue
        (ax, bx, cx), (ay, by, cy) = sx, sy
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9: continue
        X = xx[y0:y1 + 1, x0:x1 + 1] + 0.5; Y = yy[y0:y1 + 1, x0:x1 + 1] + 0.5
        w0 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den; w1 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den; w2 = 1 - w0 - w1
        ins = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not ins.any(): continue
        dep = 1 / np.where(ins, w0 / d[0] + w1 / d[1] + w2 / d[2], 1e-9)
        zs = zb[y0:y1 + 1, x0:x1 + 1]; vis = ins & (dep < zs)
        if not vis.any(): continue
        n = np.cross(P[1] - P[0], P[2] - P[0]); nl = np.linalg.norm(n)
        n = n / nl if nl else n
        if n @ (eye - P.mean(0)) < 0: n = -n
        sh = amb + (1 - amb) * max(0.0, float(n @ light))
        col = np.clip(np.array(rgb) * sh + emis * np.array(rgb), 0, 1)
        img[y0:y1 + 1, x0:x1 + 1][vis] = col; zs[vis] = dep[vis]
    return img


if __name__ == "__main__":
    name, out = sys.argv[1], sys.argv[2]
    spec, objs = build.BUILDERS[name]()
    if "--fit" in sys.argv or "--pit" in sys.argv: build.fit_out(name, spec, objs)
    if "--pit" in sys.argv: build.cockpit(name, spec, objs)
    T = tris(objs)
    views = [a for a in sys.argv[3:] if not a.startswith("--")]
    tiles = []
    for k in range(0, len(views), 3):
        e = [float(v) for v in views[k].split(",")]; t = [float(v) for v in views[k + 1].split(",")]
        tiles.append(render(T, e, t, float(views[k + 2])))
    cols = 2 if len(tiles) > 1 else 1; rows = (len(tiles) + 1) // 2
    H, W = tiles[0].shape[:2]; S = np.zeros((rows * H, cols * W, 3), np.float32)
    for i, t in enumerate(tiles): S[(i // cols) * H:(i // cols + 1) * H, (i % cols) * W:(i % cols + 1) * W] = t
    Image.fromarray((S * 255).astype(np.uint8)).save(out)
