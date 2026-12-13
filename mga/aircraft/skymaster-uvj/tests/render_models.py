#!/usr/bin/env python3
"""Offline renders of the Skymaster UVJ 3D models (no FlightGear needed).

Usage: render_models.py BUILT_CESSNA337_DIR OUT.jpg
BUILT dir = an installed or built Cessna337 package holding Models/Cessna337_Skymaster-UVJ.ac
(and Models/jet-tailpipe.ac for the jet). Draws four panels: fishtail (joint yawed 20 deg),
back flip (tail pitched up 20 deg), the jet 337 side view with its plume, and the SA-550.
Flat-shaded, painter's algorithm, needs Pillow.
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

JX, JY, JZ = 2.20, 1.525, 0.55
STAB_ARM = 5.12 - JX
RIGHT = {"ColaDER_aft", "TimonDER", "AntiestaticaTimonDER", "LuzNAV_Timon"}
LEFT = {"ColaIZQ_aft", "TimonIZQ", "AntiestaticaTimonIZQ"}
STAB = {"EstabH", "Elevador_01", "Elevador_02", "TrimElevador"}
SKIP_PREFIX = ("GiroHelice", "Luz", "Sombra", "Shadow", "Vidrio", "Glass", "Cristal")


def parse_ac(path):
    """-> materials, list of (name, [(verts in model xyz)], [(mat, [idx...])])"""
    L = open(path, errors="replace").read().split("\n")
    mats, objs = [], []
    i = 0

    def obj(i, off):
        name, loc, verts, surfs, kids = "", (0, 0, 0), [], [], 0
        i += 1
        while i < len(L):
            t = L[i].split()
            if not t:
                i += 1; continue
            k = t[0]
            if k == "name":
                name = L[i][5:].strip().strip('"')
            elif k == "loc":
                loc = tuple(map(float, t[1:4]))
            elif k == "data":
                i += 1
            elif k == "numvert":
                n = int(t[1])
                o = (off[0] + loc[0], off[1] + loc[1], off[2] + loc[2])
                for j in range(n):
                    a, b, c = map(float, L[i + 1 + j].split()[:3])
                    a, b, c = a + o[0], b + o[1], c + o[2]
                    verts.append((a, -c, b))          # AC (x, y up, z) -> model (x, y right, z up)
                i += n
            elif k == "numsurf":
                n = int(t[1]); i += 1
                for _ in range(n):
                    m, refs = 0, []
                    while True:
                        t2 = L[i].split()
                        if t2 and t2[0] == "mat":
                            m = int(t2[1])
                        elif t2 and t2[0] == "refs":
                            r = int(t2[1])
                            refs = [int(L[i + 1 + j].split()[0]) for j in range(r)]
                            i += r + 1
                            break
                        i += 1
                    surfs.append((m, refs))
                continue
            elif k == "kids":
                kids = int(t[1]); i += 1
                objs.append((name, verts, surfs))
                o = (off[0] + loc[0], off[1] + loc[1], off[2] + loc[2])
                for _ in range(kids):
                    i = obj(i, o)
                return i
            i += 1
        return i

    while i < len(L):
        if L[i].startswith("MATERIAL"):
            t = L[i].split()
            j = t.index("rgb"); tr = float(t[t.index("trans") + 1]) if "trans" in t else 0
            mats.append((tuple(float(x) for x in t[j + 1:j + 4]), tr))
            i += 1
        elif L[i].startswith("OBJECT"):
            i = obj(i, (0, 0, 0))
        else:
            i += 1
    return mats, objs


def rot_z(p, c, a):
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a), p[2])


def rot_y_up(p, cx, cz, a):      # + a = tail up
    x, z = p[0] - cx, p[2] - cz
    return (cx + x * math.cos(a) - z * math.sin(a), p[1], cz + x * math.sin(a) + z * math.cos(a))


def pose(name, v, yaw_deg, pitch_deg):
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    if name in RIGHT or name in LEFT:
        side = 1 if sum(q[1] for q in v) > 0 else -1
        v = [rot_z(q, (JX, side * JY), y) for q in v]
    elif name in STAB:
        dy, dx = STAB_ARM * math.sin(y), -STAB_ARM * (1 - math.cos(y))
        v = [(q[0] + dx, q[1] + dy, q[2]) for q in v]
    else:
        return v
    return [rot_y_up(q, JX, JZ, p) for q in v]


def render(mats, objs, view, size, yaw=0, pitch=0, hide=(), extra_polys=(), title=""):
    W, H = size
    az, el = math.radians(view[0]), math.radians(view[1])
    # camera: look direction from (az, el); screen x right, y up
    fwd = (math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    right = (-math.sin(az), math.cos(az), 0)
    up = (fwd[1] * right[2] - fwd[2] * right[1], fwd[2] * right[0] - fwd[0] * right[2], fwd[0] * right[1] - fwd[1] * right[0])
    light = (0.3, -0.5, 0.8)
    ln = math.sqrt(sum(c * c for c in light)); light = tuple(c / ln for c in light)
    tris = []
    for name, verts, surfs in objs:
        if not verts or name.startswith(SKIP_PREFIX) or any(name.startswith(h) for h in hide):
            continue
        v = pose(name, verts, yaw, pitch)
        for m, refs in surfs:
            if len(refs) < 3 or m >= len(mats) or mats[m][1] > 0.4:
                continue
            pts = [v[r] for r in refs if r < len(v)]
            if len(pts) < 3:
                continue
            a, b, c = pts[0], pts[1], pts[2]
            u1 = [b[k] - a[k] for k in range(3)]; u2 = [c[k] - a[k] for k in range(3)]
            n = (u1[1] * u2[2] - u1[2] * u2[1], u1[2] * u2[0] - u1[0] * u2[2], u1[0] * u2[1] - u1[1] * u2[0])
            nl = math.sqrt(sum(x * x for x in n)) or 1
            sh = abs(sum(n[k] * light[k] for k in range(3)) / nl)
            col = tuple(int(255 * min(1, mats[m][0][k] * (0.35 + 0.65 * sh))) for k in range(3))
            depth = sum(sum(p[k] * fwd[k] for k in range(3)) for p in pts) / len(pts)
            tris.append((depth, pts, col))
    for pts, col in extra_polys:
        depth = sum(sum(p[k] * fwd[k] for k in range(3)) for p in pts) / len(pts)
        tris.append((depth - 50, pts, col))     # overlays drawn last
    proj = lambda p: (sum(p[k] * right[k] for k in range(3)), sum(p[k] * up[k] for k in range(3)))
    xs, ys = [], []
    for _, pts, _ in tris:
        for p in pts:
            x, y = proj(p); xs.append(x); ys.append(y)
    s = 0.9 * min(W / (max(xs) - min(xs)), (H - 30) / (max(ys) - min(ys)))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    img = Image.new("RGB", (W, H), (236, 240, 244))
    d = ImageDraw.Draw(img, "RGBA")
    for _, pts, col in sorted(tris, key=lambda t: -t[0]):
        q = [(W / 2 + (proj(p)[0] - cx) * s, (H + 20) / 2 - (proj(p)[1] - cy) * s) for p in pts]
        d.polygon(q, fill=col)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    except OSError:
        f = ImageFont.load_default()
    d.text((12, 8), title, fill=(30, 30, 30), font=f)
    return img


def plume_polys():
    """Jet plume (canted 10 deg down, 7 deg spread) as a translucent side-view wedge."""
    c = math.radians(10); x0, z0 = 3.042, 0.203; L = 2.8
    top0, bot0 = z0 + 0.13, z0 - 0.13
    x1 = x0 + L * math.cos(c)
    zc1 = z0 - L * math.sin(c); r1 = 0.13 + L * math.tan(math.radians(7))
    quad = [(x0, 0, top0), (x1, 0, zc1 + r1), (x1, 0, zc1 - r1), (x0, 0, bot0)]
    return [(quad, (239, 159, 39, 110))]


def main():
    built, out = sys.argv[1], sys.argv[2]
    mats, objs = parse_ac(os.path.join(built, "Models/Cessna337_Skymaster-UVJ.ac"))
    tp = os.path.join(built, "Models/jet-tailpipe.ac")
    jm, jo = parse_ac(tp) if os.path.exists(tp) else ([], [])
    off = len(mats)
    jet_objs = objs + [(n, v, [(m + off, r) for m, r in s]) for n, v, s in jo]
    rear_prop = ("HeliceTRAS", "GiroHeliceTRAS")
    front_prop = ("HeliceDEL", "GiroHeliceDEL")
    P = (620, 390)
    panels = [
        render(mats, objs, (-140, 35), P, yaw=20, title="UV joint: fishtail, tail yawed 20 deg"),
        render(mats, objs, (-90, 4), P, pitch=20, title="UV joint: back flip, tail pitched up 20 deg"),
        render(mats + jm, jet_objs, (-90, 4), P, hide=rear_prop, extra_polys=plume_polys(),
               title="Jet 337: turbo front, turbojet nozzle canted 10 deg"),
        render(mats, objs, (-35, 25), P, hide=front_prop, title="SA-550: front engine removed, rear turboprop"),
    ]
    img = Image.new("RGB", (P[0] * 2 + 6, P[1] * 2 + 6), (255, 255, 255))
    for k, pnl in enumerate(panels):
        img.paste(pnl, ((k % 2) * (P[0] + 6), (k // 2) * (P[1] + 6)))
    img.save(out, quality=72)
    print("wrote", out, img.size)


if __name__ == "__main__":
    main()
