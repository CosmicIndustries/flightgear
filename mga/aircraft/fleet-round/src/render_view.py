#!/usr/bin/env python3
"""Pilot's-eye preview of a generated aircraft: textured z-buffer render of the exterior AC
plus the cockpit submodel. Stock Instruments-3d gauges (not available off the board) are drawn
as grey dials with a white index so their placement can be checked.
Usage: render_view.py OUTROOT plane out.png [yaw_deg pitch_deg fov_deg]"""
import math, os, re, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import gen_fleet as GF


def parse_ac(path):
    base = os.path.dirname(path)
    lines = open(path).read().split("\n")
    mats, tris = [], []
    i = 0
    tex_cache = {}
    stack = []

    def obj_block(i, tex):
        verts = []
        while i < len(lines):
            L = lines[i].strip(); i += 1
            if L.startswith("texture"):
                tex = L.split('"')[1]
            elif L.startswith("numvert"):
                n = int(L.split()[1])
                for k in range(n):
                    verts.append([float(v) for v in lines[i + k].split()])
                i += n
            elif L.startswith("numsurf"):
                ns = int(L.split()[1])
                for _ in range(ns):
                    # SURF, mat, refs
                    while not lines[i].strip().startswith("SURF"):
                        i += 1
                    i += 1
                    m = int(lines[i].split()[1]); i += 1
                    nr = int(lines[i].split()[1]); i += 1
                    refs = []
                    for k in range(nr):
                        p = lines[i + k].split(); refs.append((int(p[0]), float(p[1]), float(p[2])))
                    i += nr
                    for k in range(1, nr - 1):
                        tri = [refs[0], refs[k], refs[k + 1]]
                        tris.append(([verts[r[0]] for r in tri], [(r[1], r[2]) for r in tri], m, tex))
            elif L.startswith("kids"):
                nk = int(L.split()[1])
                for _ in range(nk):
                    while not lines[i].strip().startswith("OBJECT"):
                        i += 1
                    i = obj_block(i + 1, None)
                return i
        return i

    for L in lines:
        if L.startswith("MATERIAL"):
            rgb = [float(v) for v in re.search(r"rgb ([\d.\-]+) ([\d.\-]+) ([\d.\-]+)", L).groups()]
            em = [float(v) for v in re.search(r"emis ([\d.\-]+) ([\d.\-]+) ([\d.\-]+)", L).groups()]
            tr = float(re.search(r"trans ([\d.]+)", L).group(1))
            mats.append((np.array(rgb), np.array(em), tr))
    while i < len(lines):
        if lines[i].startswith("OBJECT world"):
            i = obj_block(i + 1, None)
            break
        i += 1
    texs = {}
    for _, _, _, tx in tris:
        if tx and tx not in texs:
            p = os.path.join(base, tx)
            texs[tx] = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32) / 255 if os.path.exists(p) else None
    return mats, tris, texs


def stock_gauges(xml_path):
    out = []
    t = open(xml_path).read()
    for m in re.finditer(r"<model>(.*?)</model>", t, re.S):
        b = m.group(1)
        if "Instruments-3d" not in b:
            continue
        g = lambda k: float(re.search(r"<%s>([-\d.]+)</%s>" % (k, k), b).group(1))
        sc = re.search(r"<x-offset>([\d.]+)</x-offset>", b)
        out.append((g("x-m"), g("y-m"), g("z-m"), float(sc.group(1)) if sc else 1.0, re.search(r"Instruments-3d/(\w+)", b).group(1)))
    return out



def clip_near(P, uv, d, near):
    """Clip a triangle against the plane d >= near; yields triangles (P, uv)."""
    pts = list(zip(P, uv, d))
    out = []
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        if a[2] >= near:
            out.append(a)
        if (a[2] >= near) != (b[2] >= near):
            s = (near - a[2]) / (b[2] - a[2])
            out.append((a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s, near))
    for k in range(1, len(out) - 1):
        tri = [out[0], out[k], out[k + 1]]
        yield np.array([q[0] for q in tri]), [tuple(q[1]) for q in tri]

def render(root, plane, out, yaw=0.0, pitch=-10.0, fov=72.0, W=960, H=600):
    s = GF.SPECS[plane]
    eye = np.array(s["cockpit"]["eye"], float)
    ext = os.path.join(root, s["folder"], "Models", s["folder"] + ".ac")
    ck = os.path.join(root, s["folder"], "Models", "cockpit", "cockpit.ac")
    scenes = [parse_ac(ext), parse_ac(ck)]
    # camera basis: forward is -x in model axes; AC stores (x, z, -y)
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    fwd = np.array([-cy * cp, sy * cp, sp])          # yaw + looks right
    right = np.array([sy, cy, 0.0])
    up = np.cross(right, fwd)
    f = (W / 2) / math.tan(math.radians(fov / 2))
    img = np.zeros((H, W, 3), np.float32); img[:] = (0.55, 0.70, 0.90)
    img[H // 2:] = (0.45, 0.50, 0.38)
    zb = np.full((H, W), np.inf, np.float32)
    light = np.array([-0.3, 0.4, 0.85]); light /= np.linalg.norm(light)
    yy, xx = np.mgrid[0:H, 0:W]
    def draw_tri(P, uvs, rgb, em, tx):
        d = P @ fwd
        sx = W / 2 + f * (P @ right) / d
        sy_ = H / 2 - f * (P @ up) / d
        x0, x1 = int(max(0, math.floor(sx.min()))), int(min(W - 1, math.ceil(sx.max())))
        y0, y1 = int(max(0, math.floor(sy_.min()))), int(min(H - 1, math.ceil(sy_.max())))
        if x0 > x1 or y0 > y1:
            return
        (ax, bx, cx), (ay, by, cyy) = sx, sy_
        den = (by - cyy) * (ax - cx) + (cx - bx) * (ay - cyy)
        if abs(den) < 1e-9:
            return
        X = xx[y0:y1 + 1, x0:x1 + 1] + 0.5; Y = yy[y0:y1 + 1, x0:x1 + 1] + 0.5
        w0 = ((by - cyy) * (X - cx) + (cx - bx) * (Y - cyy)) / den
        w1 = ((cyy - ay) * (X - cx) + (ax - cx) * (Y - cyy)) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            return
        iz = w0 / d[0] + w1 / d[1] + w2 / d[2]
        depth = 1 / np.where(inside, iz, 1e-9)
        zsub = zb[y0:y1 + 1, x0:x1 + 1]
        vis = inside & (depth < zsub)
        if not vis.any():
            return
        n = np.cross(P[1] - P[0], P[2] - P[0]); nl = np.linalg.norm(n)
        n = n / nl if nl > 0 else n
        if n @ (-P.mean(0)) < 0:
            n = -n                                   # two-sided for the preview
        shade = 0.45 + 0.55 * max(0.0, float(n @ light))
        tex = cur['texs'].get(tx) if tx else None
        if tex is not None:
            uv = np.array(uvs)
            u = (w0 * uv[0, 0] / d[0] + w1 * uv[1, 0] / d[1] + w2 * uv[2, 0] / d[2]) * depth
            v = (w0 * uv[0, 1] / d[0] + w1 * uv[1, 1] / d[1] + w2 * uv[2, 1] / d[2]) * depth
            th, tw = tex.shape[:2]
            ti = np.clip(((1 - v) * th).astype(int), 0, th - 1); tj = np.clip((u * tw).astype(int), 0, tw - 1)
            col = tex[ti, tj] * np.clip(shade + em.mean(), 0, 1.2)
        else:
            col = np.clip(rgb * shade + em, 0, 1)[None, None, :]
        sub = img[y0:y1 + 1, x0:x1 + 1]
        sub[vis] = (np.broadcast_to(col, sub.shape))[vis] if col.ndim == 3 else col
        zsub[vis] = depth[vis]

    cur = {}
    for mats, tris, texs in scenes:
        cur['texs'] = texs
        for verts, uvs, m, tx in tris:
            P0 = np.array([[v[0], -v[2], v[1]] for v in verts]) - eye
            d0 = P0 @ fwd
            if (d0 < 0.03).all():
                continue
            rgb, em, tr = mats[m]
            if tr > 0.3:
                continue
            for P, uvs_c in clip_near(P0, np.array(uvs, float), d0, 0.03):
                draw_tri(P, uvs_c, rgb, em, tx)
        continue
    # stock gauges as grey dials
    for gx, gy, gz, sc, nm in stock_gauges(os.path.join(root, s["folder"], "Models", "cockpit", "cockpit.xml")):
        P = np.array([gx, gy, gz]) - eye
        d = P @ fwd
        if d <= 0.05:
            continue
        cx_ = W / 2 + f * (P @ right) / d; cy_ = H / 2 - f * (P @ up) / d
        r = f * 0.040 * sc / d
        m = (xx - cx_) ** 2 + (yy - cy_) ** 2 < r * r
        m &= zb > d - 0.01
        img[m] = (0.18, 0.18, 0.20)
        ring = m & ((xx - cx_) ** 2 + (yy - cy_) ** 2 > (r * 0.85) ** 2)
        img[ring] = (0.75, 0.75, 0.75)
        tick = m & (abs(xx - cx_) < max(1, r * 0.06)) & (yy < cy_ - r * 0.4)
        img[tick] = (1, 1, 1)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(out)


if __name__ == "__main__":
    a = sys.argv
    render(a[1], a[2], a[3], *[float(v) for v in a[4:7]])
