"""AC3D helpers copied from cosmic-ag-models/generate_models_v2.py (Cosmic Industries).
Model axes: X aft, Y right, Z up, metres."""
import math

# ---------------------------------------------------------------- materials
MATERIALS = [
    # name, rgb, amb, emis, spec, shi, trans
    ("body",    (0.86, 0.87, 0.84), 0.30, 0.0, 0.35, 40, 0.0),   # 0 off-white
    ("accent",  (0.18, 0.42, 0.28), 0.25, 0.0, 0.20, 30, 0.0),   # 1 field green
    ("dark",    (0.13, 0.14, 0.15), 0.20, 0.0, 0.25, 30, 0.0),   # 2 graphite
    ("glass",   (0.10, 0.18, 0.26), 0.20, 0.0, 0.90, 100, 0.70), # 3 canopy (see-through from the cockpit)
    ("metal",   (0.55, 0.57, 0.60), 0.25, 0.0, 0.60, 60, 0.0),   # 4 hardware
    ("hivis",   (0.95, 0.55, 0.08), 0.30, 0.0, 0.30, 30, 0.0),   # 5 orange
    ("propdisc",(0.20, 0.20, 0.20), 0.20, 0.0, 0.00, 1, 0.80),   # 6 prop blur
    ("stealth", (0.33, 0.35, 0.37), 0.25, 0.0, 0.15, 20, 0.0),   # 7 bomber grey
    ("stealthdk",(0.22, 0.23, 0.25), 0.22, 0.0, 0.12, 20, 0.0),  # 8 dark grey
    ("black",   (0.06, 0.06, 0.07), 0.15, 0.0, 0.30, 40, 0.0),   # 9 SR black
    ("exhaust", (0.30, 0.22, 0.18), 0.25, 0.0, 0.40, 40, 0.0),   # 10 nozzle
    ("screen",  (0.03, 0.09, 0.14), 0.10, 0.1, 0.80, 90, 0.0),   # 11 cockpit display glass (faint glow)
    ("panel",   (0.19, 0.20, 0.21), 0.30, 0.0, 0.10, 10, 0.0),   # 12 cockpit panels, matte
    ("seat",    (0.09, 0.09, 0.08), 0.25, 0.0, 0.10, 10, 0.0),   # 13 seat cushions
    ("texpanel",(0.92, 0.92, 0.92), 0.40, 0.0, 0.08, 8, 0.0),    # 14 textured cockpit panels (texture carries the colour)
    ("texlit",  (1.00, 1.00, 1.00), 0.30, 1.0, 0.30, 60, 0.0),   # 15 lit displays: full-bright texture, day or night
    ("hudglass",(0.55, 0.75, 0.60), 0.20, 0.0, 0.90, 100, 0.85), # 16 HUD combiner
    ("plume",   (0.55, 0.50, 1.00), 0.20, 1.0, 0.00, 1, 0.84),   # 17 afterburner plume, faint blue-violet
    ("diamond", (1.00, 0.62, 0.32), 0.20, 1.0, 0.00, 1, 0.60),   # 18 shock diamonds, orange-yellow, see-through by day
    ("hotedge", (0.06, 0.06, 0.07), 0.15, 0.0, 0.30, 40, 0.0),   # 19 SR-72 edges: black until heat makes them glow
    ("duct",    (0.015, 0.015, 0.018), 0.10, 0.0, 0.05, 5, 0.0), # 20 inlet ducts and engine faces, near black
    ("burnt",   (0.36, 0.29, 0.24), 0.25, 0.0, 0.70, 70, 0.0),   # 21 nozzle liners, heat-tinted metal
]
BODY, ACCENT, DARK, GLASS, METAL, HIVIS, PROP, STEALTH, STEALTHDK, BLACK, EXHAUST, SCREEN, PANEL, SEAT, TEXPANEL, TEXLIT, HUDGLASS, \
    PLUME, DIAMOND, HOTEDGE, DUCT, BURNT = range(22)

SMOOTH_2SIDED = 0x30
FLAT_2SIDED = 0x20


class Obj:
    def __init__(self, name, tex=None):
        self.name = name
        self.v = []
        self.f = []  # (flags, mat, [idx...])
        self.tex = tex   # texture file next to the .ac (one per object)
        self.uv = {}     # face index -> [(u, v), ...] (v up, AC3D convention)

    def add_v(self, p):
        self.v.append(tuple(p))
        return len(self.v) - 1

    def face(self, idx, mat, flags=SMOOTH_2SIDED):
        self.f.append((flags, mat, list(idx)))


# ---------------------------------------------------------------- primitives
def ring_x(x, cy, cz, ry, rz, n=12, squash=1.0):
    """Ring of points around the X axis (fuselage cross-section).
    squash > 1 flattens the sides toward a rounded box."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        if squash != 1.0:
            c = math.copysign(abs(c) ** (1 / squash), c)
            s = math.copysign(abs(s) ** (1 / squash), s)
        pts.append((x, cy + ry * c, cz + rz * s))
    return pts


def loft(obj, rings, mat, cap_start=True, cap_end=True, flags=SMOOTH_2SIDED):
    """Join rings (each the same point count) with quads; cap the ends."""
    n = len(rings[0])
    base = []
    for r in rings:
        base.append([obj.add_v(p) for p in r])
    for a, b in zip(base, base[1:]):
        for i in range(n):
            j = (i + 1) % n
            obj.face([a[i], a[j], b[j], b[i]], mat, flags)
    if cap_start:
        obj.face(list(reversed(base[0])), mat, FLAT_2SIDED)
    if cap_end:
        obj.face(base[-1], mat, FLAT_2SIDED)


def body_of_revolution(obj, stations, mat, n=12, squash=1.0):
    """stations: list of (x, cz, ry, rz). Zero radius allowed at the ends."""
    rings = []
    for x, cz, ry, rz in stations:
        rings.append(ring_x(x, 0.0, cz, max(ry, 1e-4), max(rz, 1e-4), n, squash))
    loft(obj, rings, mat)


def airfoil(chord, t, n=8):
    """Symmetric section in the x-z plane, LE at x=0, TE at x=chord.
    Returns 2n-2 points going round (upper TE->LE, lower LE->TE)."""
    xs = [(1 - math.cos(math.pi * i / (n - 1))) / 2 for i in range(n)]  # 0..1
    def half(xc):
        return 5 * t * (0.2969 * math.sqrt(xc) - 0.1260 * xc - 0.3516 * xc ** 2
                        + 0.2843 * xc ** 3 - 0.1036 * xc ** 4)
    upper = [(xc * chord, half(xc) * chord) for xc in reversed(xs)]
    lower = [(xc * chord, -half(xc) * chord) for xc in xs[1:-1]]
    return upper + lower


def wing(obj, sections, mat, t=0.12, n=8, vertical=False):
    """sections: list of (x_le, y, z, chord) from one tip to the other
    (or root to tip). vertical=True builds a fin in the x-z plane
    (sections are then (x_le, y, z, chord) with z the span station)."""
    rings = []
    for x_le, y, z, chord in sections:
        pts = []
        for px, pz in airfoil(chord, t, n):
            if vertical:
                pts.append((x_le + px, y + pz, z))
            else:
                pts.append((x_le + px, y, z + pz))
        rings.append(pts)
    loft(obj, rings, mat)


def airfoil_seg(chord, t, n, f0, f1):
    """Like airfoil() but only the part from f0*chord to f1*chord (a control
    surface or the fixed part ahead of it): closed loop, flat cut faces."""
    xs = [f0 + (f1 - f0) * (1 - math.cos(math.pi * i / (n - 1))) / 2 for i in range(n)]
    def half(xc):
        return 5 * t * (0.2969 * math.sqrt(xc) - 0.1260 * xc - 0.3516 * xc ** 2
                        + 0.2843 * xc ** 3 - 0.1036 * xc ** 4)
    upper = [(xc * chord, half(xc) * chord) for xc in reversed(xs)]
    lower = [(xc * chord, -half(xc) * chord) for xc in xs]
    return upper + lower


def wing_seg(obj, sections, mat, f0, f1, t=0.12, n=8, vertical=False):
    """wing() for the chordwise band f0..f1 only."""
    rings = []
    for x_le, y, z, chord in sections:
        pts = []
        for px, pz in airfoil_seg(chord, t, n, f0, f1):
            pts.append((x_le + px, y + pz, z) if vertical else (x_le + px, y, z + pz))
        rings.append(pts)
    loft(obj, rings, mat)


def box(obj, cx, cy, cz, sx, sy, sz, mat):
    x0, x1 = cx - sx / 2, cx + sx / 2
    y0, y1 = cy - sy / 2, cy + sy / 2
    z0, z1 = cz - sz / 2, cz + sz / 2
    v = [obj.add_v(p) for p in [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]]
    for q in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        obj.face([v[i] for i in q], mat, FLAT_2SIDED)


def cylinder(obj, p0, p1, r, mat, n=8):
    """Round bar between two points."""
    d = [p1[i] - p0[i] for i in range(3)]
    L = math.sqrt(sum(c * c for c in d))
    d = [c / L for c in d]
    # any vector not parallel to d
    a = (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)
    u = (d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0])
    ul = math.sqrt(sum(c * c for c in u)); u = [c / ul for c in u]
    w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    rings = []
    for p in (p0, p1):
        ring = []
        for i in range(n):
            ang = 2 * math.pi * i / n
            c, s = math.cos(ang) * r, math.sin(ang) * r
            ring.append(tuple(p[k] + u[k] * c + w[k] * s for k in range(3)))
        rings.append(ring)
    loft(obj, rings, mat)


def disc_x(obj, x, cy, cz, r, mat, n=24):
    """Prop disc facing along X."""
    idx = [obj.add_v((x, cy + r * math.cos(2 * math.pi * i / n),
                      cz + r * math.sin(2 * math.pi * i / n))) for i in range(n)]
    obj.face(idx, mat, FLAT_2SIDED)


def mirror_y(obj_src, name):
    o = Obj(name)
    o.v = [(x, -y, z) for x, y, z in obj_src.v]
    o.f = [(fl, m, list(reversed(ix))) for fl, m, ix in obj_src.f]
    return o


# ---------------------------------------------------------------- writer
def write_ac(path, objects):
    out = ["AC3Db"]
    for name, rgb, amb, emis, spec, shi, trans in MATERIALS:
        out.append('MATERIAL "%s" rgb %.3f %.3f %.3f amb %.2f %.2f %.2f emis %.1f %.1f %.1f '
                   'spec %.2f %.2f %.2f shi %d trans %.2f'
                   % (name, *rgb, amb, amb, amb, emis, emis, emis, spec, spec, spec, shi, trans))
    out += ["OBJECT world", "kids %d" % len(objects)]
    for o in objects:
        out += ["OBJECT poly", 'name "%s"' % o.name]
        if getattr(o, "tex", None):
            out.append('texture "%s"' % o.tex)
        out += ["crease 50.0", "numvert %d" % len(o.v)]
        for x, y, z in o.v:
            # FlightGear model (x, y, z) -> AC3D (x, z, -y)
            out.append("%.4f %.4f %.4f" % (x, z, -y))
        out.append("numsurf %d" % len(o.f))
        uvs = getattr(o, "uv", {})
        for k, (flags, mat, idx) in enumerate(o.f):
            out += ["SURF 0x%02x" % flags, "mat %d" % mat, "refs %d" % len(idx)]
            t = uvs.get(k)
            out += ["%d %.4f %.4f" % (i, t[j][0], t[j][1]) if t else "%d 0 0" % i for j, i in enumerate(idx)]
        out.append("kids 0")
    with open(path, "w") as fh:
        fh.write("\n".join(out) + "\n")


