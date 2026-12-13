#!/usr/bin/env python3
"""Cosmic Industries fleet cockpits, round 2 (2026-12-05).

Builds a full cockpit for each of the four generated fleet planes (AT-502B, AT-802, Decathlon,
Citabria) as its own submodel: Models/cockpit/cockpit.ac + cockpit.xml + drawn textures.
Layouts follow real cockpit photos (used only as layout reference; no photo is used as a texture).
Every texture here is drawn from scratch by this script (gauge faces, placards, radios).

Axes as in gen_fleet: FlightGear model axes x aft, y right, z up (metres), written to AC as (x, z, -y).
The pilot looks toward -x, so instrument faces face +x.

usage: gen_cockpit.py OUTROOT [plane ...]   (writes OUTROOT/<folder>/Models/cockpit/...)
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont
import gen_fleet as GF

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
FONTFILE = next((f for f in FONTS if os.path.exists(f)), None)


GUIDANCE_FONT = os.environ.get("COSMIC_GUIDANCE_FONT", "courier-bold.txf")  # led.txf has no M or W


def font(px):
    return ImageFont.truetype(FONTFILE, int(px)) if FONTFILE else ImageFont.load_default()


# ============================================================== AC writer with textures
class CMat:
    def __init__(self):
        self.m = []

    def __call__(self, name, rgb, amb=0.4, emis=0.0, spec=0.2, shi=20, trans=0.0):
        for i, x in enumerate(self.m):
            if x[0] == name:
                return i
        self.m.append((name, rgb, amb, emis, spec, shi, trans))
        return len(self.m) - 1


class CObj:
    def __init__(self, name, texture=None):
        self.name, self.tex, self.v, self.f = name, texture, [], []

    def vtx(self, p):
        self.v.append(tuple(p)); return len(self.v) - 1

    def poly(self, pts, mat, uvs=None, flags=0x20):
        idx = [self.vtx(p) for p in pts]
        uvs = uvs or [(0, 0)] * len(pts)
        self.f.append((flags, mat, list(zip(idx, uvs))))


def write_ac(path, mats, objs):
    out = ["AC3Db"]
    for name, rgb, amb, emis, spec, shi, trans in mats.m:
        a = [c * amb / 0.4 * 0.4 for c in rgb]
        e = [c * emis for c in rgb]
        out.append('MATERIAL "%s" rgb %.3f %.3f %.3f amb %.3f %.3f %.3f emis %.3f %.3f %.3f '
                   'spec %.2f %.2f %.2f shi %d trans %.2f' % (name, *rgb, *a, *e, spec, spec, spec, shi, trans))
    objs = [o for o in objs if o.f]
    out += ["OBJECT world", "kids %d" % len(objs)]
    for o in objs:
        out += ["OBJECT poly", 'name "%s"' % o.name]
        if o.tex:
            out.append('texture "%s"' % o.tex)
        out += ["crease 40.0", "numvert %d" % len(o.v)]
        out += ["%.4f %.4f %.4f" % (x, z, -y) for x, y, z in o.v]
        out.append("numsurf %d" % len(o.f))
        for flags, m, refs in o.f:
            out += ["SURF 0x%02x" % flags, "mat %d" % m, "refs %d" % len(refs)]
            out += ["%d %.4f %.4f" % (i, u, v) for i, (u, v) in refs]
        out.append("kids 0")
    open(path, "w").write("\n".join(out) + "\n")


# ============================================================== geometry helpers (FG axes)
def box(o, c, s, m):
    (cx, cy, cz), (sx, sy, sz) = c, s
    x0, x1, y0, y1, z0, z1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2
    P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    for q in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        o.poly([P[i] for i in q], m)


def obox(o, c, ax, ay, az, m):
    """Oriented box: centre c and three half-axis vectors."""
    P = []
    for sx, sy, sz in [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]:
        P.append(tuple(c[k] + sx * ax[k] + sy * ay[k] + sz * az[k] for k in range(3)))
    for q in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        o.poly([P[i] for i in q], m)


def _frame(d):
    L = math.sqrt(sum(c * c for c in d)); d = [c / L for c in d]
    a = (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)
    u = (d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0])
    ul = math.sqrt(sum(c * c for c in u)); u = [c / ul for c in u]
    w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
    return d, u, w, L


def tube(o, p0, p1, r0, m, n=8, r1=None, caps=True):
    r1 = r0 if r1 is None else r1
    d, u, w, L = _frame([p1[k] - p0[k] for k in range(3)])
    rings = []
    for p, r in ((p0, r0), (p1, r1)):
        rings.append([tuple(p[k] + (u[k] * math.cos(2 * math.pi * i / n) + w[k] * math.sin(2 * math.pi * i / n)) * r
                            for k in range(3)) for i in range(n)])
    for i in range(n):
        j = (i + 1) % n
        o.poly([rings[0][i], rings[0][j], rings[1][j], rings[1][i]], m, flags=0x30)
    if caps:
        o.poly(list(reversed(rings[0])), m); o.poly(rings[1], m)


def polyline_tube(o, pts, r, m, n=6):
    for a, b in zip(pts, pts[1:]):
        tube(o, a, b, r, m, n, caps=False)


def disc_x(o, x, y, z, r, m, n=24, tex=False):
    pts, uvs = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        pts.append((x, y + r * math.cos(a), z + r * math.sin(a)))
        uvs.append((0.5 + 0.5 * math.cos(a), 0.5 + 0.5 * math.sin(a)))
    o.poly(pts, m, uvs if tex else None)


def annulus_x(o, x, y, z, r0, r1, m, n=24):
    for i in range(n):
        a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        o.poly([(x, y + r0 * math.cos(a), z + r0 * math.sin(a)), (x, y + r1 * math.cos(a), z + r1 * math.sin(a)),
                (x, y + r1 * math.cos(b), z + r1 * math.sin(b)), (x, y + r0 * math.cos(b), z + r0 * math.sin(b))], m)


def rect_x(o, x, y0, y1, z0, z1, m, uv=(0, 0, 1, 1)):
    u0, v0, u1, v1 = uv
    o.poly([(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)], m, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


def quad(o, p0, p1, p2, p3, m, uv=(0, 0, 1, 1)):
    u0, v0, u1, v1 = uv
    o.poly([p0, p1, p2, p3], m, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])


# ============================================================== drawn textures
def gauge_texture(path, g, px=256):
    """Draw a round gauge face. g: dict(label, units, vmin, vmax, a0, a1, major, minor, numdiv,
    arcs=[(v0, v1, rgb)], red=v or None, face=rgb)."""
    img = Image.new("RGB", (px, px), (8, 8, 8))
    d = ImageDraw.Draw(img)
    c = px / 2; R = px / 2 - 2
    d.ellipse([c - R, c - R, c + R, c + R], fill=g.get("face", (14, 14, 14)))
    ang = lambda v: g["a0"] + (v - g["vmin"]) / (g["vmax"] - g["vmin"]) * (g["a1"] - g["a0"])
    pt = lambda a, r: (c + r * math.sin(math.radians(a)), c - r * math.cos(math.radians(a)))
    for v0, v1, col in g.get("arcs", []):
        a0, a1 = sorted((ang(v0), ang(v1)))
        d.arc([c - R * 0.90, c - R * 0.90, c + R * 0.90, c + R * 0.90], a0 - 90, a1 - 90, fill=col, width=int(R * 0.09))
    ink = g.get("ink", (235, 235, 235))
    if g["minor"]:
        v = g["vmin"]
        while v <= g["vmax"] + 1e-6:
            a = ang(v); d.line([pt(a, R * 0.93), pt(a, R * 0.84)], fill=ink, width=2); v += g["minor"]
    f = font(R * g.get("numsize", 0.20))
    v = g["vmin"]
    while v <= g["vmax"] + 1e-6:
        a = ang(v)
        d.line([pt(a, R * 0.95), pt(a, R * 0.78)], fill=ink, width=4)
        k = (v - g["vmin"]) / g.get("lab", g["major"])
        if g.get("numbers", True) and abs(k - round(k)) < 1e-6:
            s = ("%g" % (v / g.get("numdiv", 1)))
            x, y = pt(a, R * 0.60)
            d.text((x, y), s, fill=ink, font=f, anchor="mm")
        v += g["major"]
    if g.get("red") is not None:
        a = ang(g["red"]); d.line([pt(a, R * 0.97), pt(a, R * 0.74)], fill=(220, 30, 25), width=6)
    ly, uy = (-0.26, 0.28) if g.get("label_top") else (0.36, 0.56)
    d.text((c, c + R * ly), g["label"], fill=ink, font=font(R * 0.15), anchor="mm")
    if g.get("units"):
        d.text((c, c + R * uy), g["units"], fill=(190, 190, 190), font=font(R * 0.11), anchor="mm")
    if g.get("sub"):
        d.text((c, c - R * 0.30), g["sub"], fill=(190, 190, 190), font=font(R * 0.10), anchor="mm")
    img.save(path)


def text_panel(path, w, h, items, bg=(16, 16, 17), px_per_m=1600):
    """Placard / switch-panel texture. items: (x_frac, y_frac, text, size_m, rgb, anchor)."""
    W, H = max(32, int(w * px_per_m)), max(32, int(h * px_per_m))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    for it in items:
        if it[0] == "rect":
            _, x0, y0, x1, y1, col = it
            d.rectangle([x0 * W, y0 * H, x1 * W, y1 * H], outline=col, width=3)
            continue
        if it[0] == "fill":
            _, x0, y0, x1, y1, col = it
            d.rectangle([x0 * W, y0 * H, x1 * W, y1 * H], fill=col)
            continue
        x, y, s, size, col, anchor = it
        d.text((x * W, y * H), s, fill=col, font=font(size * px_per_m), anchor=anchor)
    img.save(path)
    return W, H


# ============================================================== cockpit specs
WHITE = (230, 230, 230)
GREEN, YELLOW, RED, BLUE = (40, 190, 60), (235, 200, 30), (215, 35, 30), (60, 120, 220)


def lin(prop, scale=1.0, offset=0.0):
    return dict(prop=prop, scale=scale, offset=offset)


def at_gauges(hp, max_rpm, fuel_gal_side, hopper_gal, asi):
    tq_red = int(round(5252.0 * hp / max_rpm / 100.0) * 100)
    tq_max = int(math.ceil(tq_red * 1.2 / 500.0) * 500)
    tq_major = 500 if tq_max > 2600 else 250
    v1, v2, v3, v4, vmax = asi
    return {
        "ASI": dict(label="AIRSPEED", units="MPH", vmin=40, vmax=vmax, a0=-150, a1=150, major=20, minor=5, lab=40, label_top=True, numsize=0.17,
                    arcs=[(v1, v2, WHITE), (v2, v3, GREEN), (v3, v4, YELLOW)], red=v4,
                    src=lin("instrumentation/airspeed-indicator/indicated-speed-kt", 1.15078)),
        "TQ": dict(label="TORQUE", units="FT-LB x100", vmin=0, vmax=tq_max, a0=-135, a1=135, major=tq_major, minor=tq_major / 5, lab=1000,
                   numdiv=100, arcs=[(0, tq_red, GREEN)], red=tq_red, src=lin("engines/engine[0]/torque-ftlb")),
        "ITT": dict(label="ITT", units="°C x100", vmin=0, vmax=1100, a0=-135, a1=135, major=100, minor=50, numdiv=100, lab=200,
                    arcs=[(400, 805, GREEN), (805, 1000, YELLOW)], red=805,
                    src=dict(prop="engines/engine[0]/n2", table=[(0, 20), (40, 350), (52, 640), (60, 600), (80, 650), (100, 745)])),
        "NG": dict(label="Ng", units="% RPM", vmin=0, vmax=110, a0=-135, a1=135, major=10, minor=5, lab=20,
                   arcs=[(52, 101.6, GREEN)], red=101.6, src=lin("engines/engine[0]/n2")),
        "NP": dict(label="PROP", units="RPM x100", vmin=0, vmax=int(math.ceil(max_rpm * 1.15 / 500) * 500), a0=-135, a1=135,
                   major=250 if max_rpm < 1900 else 500, minor=50 if max_rpm < 1900 else 100, numdiv=100, lab=500,
                   arcs=[(int(max_rpm * 0.85), max_rpm, GREEN)], red=max_rpm, src=lin("engines/engine[0]/rpm")),
        "FF": dict(label="FUEL FLOW", units="PPH x100", vmin=0, vmax=1000 if hp > 1000 else 600, a0=-135, a1=135,
                   major=100, minor=50, numdiv=100, lab=200, arcs=[], src=lin("engines/engine[0]/fuel-flow-gph", 6.7)),
        "OILP": dict(label="OIL", units="PSI", vmin=0, vmax=200, a0=-135, a1=135, major=40, minor=10,
                     arcs=[(40, 60, YELLOW), (90, 135, GREEN)], red=135,
                     src=dict(prop="engines/engine[0]/n2", table=[(0, 0), (40, 55), (52, 92), (75, 110), (100, 118)])),
        "OILT": dict(label="OIL", units="°C", vmin=0, vmax=140, a0=-135, a1=135, major=20, minor=10,
                     arcs=[(10, 99, GREEN)], red=99,
                     src=dict(prop="engines/engine[0]/n2", table=[(0, 22), (52, 58), (80, 68), (100, 78)])),
        "FUELL": dict(label="FUEL", sub="LEFT", units="US GAL", vmin=0, vmax=fuel_gal_side, a0=-120, a1=120,
                      major=max(10, int(fuel_gal_side / 5 / 10) * 10), minor=0, arcs=[(0, fuel_gal_side * 0.1, YELLOW)],
                      src=lin("consumables/fuel/tank[0]/level-lbs", 1 / 6.7)),
        "FUELR": dict(label="FUEL", sub="RIGHT", units="US GAL", vmin=0, vmax=fuel_gal_side, a0=-120, a1=120,
                      major=max(10, int(fuel_gal_side / 5 / 10) * 10), minor=0, arcs=[(0, fuel_gal_side * 0.1, YELLOW)],
                      src=lin("consumables/fuel/tank[1]/level-lbs", 1 / 6.7)),
        "HOPPER": dict(label="HOPPER", units="US GAL", vmin=0, vmax=hopper_gal, a0=-120, a1=120,
                       major=100, minor=50, lab=200, numbers=True, arcs=[],
                       src=lin("sim/weight[1]/weight-lb", 1 / 8.34)),
        "VOLT": dict(label="VOLTS", units="DC", vmin=16, vmax=32, a0=-120, a1=120, major=4, minor=1,
                     arcs=[(26, 29, GREEN)], red=30,
                     src=dict(prop="engines/engine[0]/running", table=[(0, 24.4), (1, 28.2)])),
    }


def piston_gauges(redline, fuel_gal_side, asi, g_meter):
    v1, v2, v3, v4, vmax = asi
    g = {
        "ASI": dict(label="AIRSPEED", units="MPH", vmin=40, vmax=vmax, a0=-150, a1=150, major=20, minor=5, lab=40, label_top=True, numsize=0.17,
                    arcs=[(v1, v2, WHITE), (v2, v3, GREEN), (v3, v4, YELLOW)], red=v4,
                    src=lin("instrumentation/airspeed-indicator/indicated-speed-kt", 1.15078)),
        "TACH": dict(label="RPM", units="x100", vmin=0, vmax=3500, a0=-135, a1=135, major=500, minor=100, numdiv=100,
                     arcs=[(2000, redline, GREEN)], red=redline, src=lin("engines/engine[0]/rpm")),
        "OILT": dict(label="OIL TEMP", units="°F", vmin=60, vmax=260, a0=-120, a1=120, major=50, minor=10,
                     numbers=False, arcs=[(100, 245, GREEN)], red=245,
                     src=dict(prop="engines/engine[0]/rpm", table=[(0, 70), (800, 120), (2000, 180), (2700, 205)])),
        "OILP": dict(label="OIL PRESS", units="PSI", vmin=0, vmax=120, a0=-120, a1=120, major=20, minor=10,
                     numbers=False, arcs=[(25, 60, YELLOW), (60, 90, GREEN), (90, 100, YELLOW)], red=100,
                     src=dict(prop="engines/engine[0]/rpm", table=[(0, 0), (600, 30), (1200, 62), (2400, 80), (2700, 82)])),
        "FUELL": dict(label="FUEL L", units="GAL", vmin=0, vmax=fuel_gal_side, a0=-120, a1=120, major=5, minor=0,
                      arcs=[(0, 2, RED)], src=lin("consumables/fuel/tank[0]/level-lbs", 1 / 6.0)),
        "FUELR": dict(label="FUEL R", units="GAL", vmin=0, vmax=fuel_gal_side, a0=-120, a1=120, major=5, minor=0,
                      arcs=[(0, 2, RED)], src=lin("consumables/fuel/tank[1]/level-lbs", 1 / 6.0)),
        "VOLT": dict(label="VOLTS", units="DC", vmin=8, vmax=16, a0=-120, a1=120, major=2, minor=1,
                     arcs=[(13, 14.6, GREEN)], src=dict(prop="engines/engine[0]/rpm", table=[(0, 12.3), (900, 13.9), (2700, 14.1)])),
    }
    if g_meter:
        g["GMETER"] = dict(label="G", units="ACCEL", vmin=-6, vmax=8, a0=-180, a1=180 - 360 / 15, major=1, minor=0.5,
                           arcs=[(-5, 6, GREEN)], red=6, numsize=0.17, src=lin("accelerations/pilot-g"))
    return g


STOCK = {"AI": "ai/ai.xml", "ALT": "alt/alt.xml", "VSI": "vsi/vsi.xml", "TC": "tc/tc.xml", "HI": "hi/hi.xml",
         "CLOCK": "clock/clock.xml", "MP": "mp/mp.xml"}

# Panel-local layout: (instrument, y, dz from top-row centre, diameter). y in metres from the centreline.
AT_LAYOUT = [
    ("ASI", -0.100, 0.000, 0.080), ("AI", 0.000, 0.000, 0.080), ("ALT", 0.100, 0.000, 0.080),
    ("TC", -0.100, -0.092, 0.080), ("HI", 0.000, -0.092, 0.080), ("VSI", 0.100, -0.092, 0.080),
    ("TQ", -0.225, -0.040, 0.062), ("ITT", -0.297, -0.040, 0.062), ("NG", -0.369, -0.050, 0.058),
    ("NP", -0.225, -0.110, 0.058), ("FF", -0.297, -0.110, 0.058), ("OILP", -0.369, -0.115, 0.054),
    ("OILT", -0.225, -0.178, 0.054), ("FUELL", -0.297, -0.178, 0.054), ("FUELR", -0.369, -0.180, 0.054),
    ("CLOCK", 0.205, -0.010, 0.058), ("HOPPER", 0.275, -0.035, 0.058), ("VOLT", 0.345, -0.065, 0.050),
]
GA_LAYOUT = [  # Decathlon / Citabria: small engine gauges left, six-pack centre, radios right
    # round 3: respaced so no two bezels overlap (each bezel ring is 1.13 x the face radius); 1 mm or more
    # between every pair, checked by tools/round3/overlap_check.py
    ("OILT", -0.268, -0.008, 0.044), ("OILP", -0.217, -0.002, 0.044),
    ("FUELL", -0.268, -0.064, 0.044), ("FUELR", -0.217, -0.058, 0.044),
    ("VOLT", -0.268, -0.118, 0.040),
    ("ASI", -0.146, 0.000, 0.070), ("AI", -0.064, 0.004, 0.070), ("ALT", 0.018, 0.000, 0.070),
    ("TACH", -0.146, -0.084, 0.070), ("TC", -0.064, -0.080, 0.070), ("VSI", 0.018, -0.084, 0.070),
]

COCKPITS = {
    "at802": dict(kind="at", W=0.46, eye_to_panel=0.66, top=0.09, arch=0.12, height=0.38, lower=0.17,
                  gauges=at_gauges(1350, 1700, 127, 800, (80, 105, 200, 230, 280)), layout=AT_LAYOUT,
                  panel_rgb=(0.07, 0.07, 0.075), interior=(0.93, 0.76, 0.10), seat_rgb=(0.62, 0.12, 0.10),
                  annunciators=True, lightbar=True, guidance=True, flap_lever=False, reg="AT-802"),
    "at502b": dict(kind="at", W=0.42, eye_to_panel=0.64, top=0.09, arch=0.11, height=0.37, lower=0.16,
                   gauges=at_gauges(750, 2200, 108, 500, (65, 85, 170, 200, 240)), layout=AT_LAYOUT,
                   panel_rgb=(0.07, 0.07, 0.075), interior=(0.93, 0.76, 0.10), seat_rgb=(0.55, 0.10, 0.12),
                   annunciators=True, lightbar=True, guidance=True, flap_lever=True, reg="AT-502B"),
    "decathlon": dict(kind="ga", W=0.30, eye_to_panel=0.62, top=0.115, arch=0.05, height=0.30, lower=0.05,
                      gauges=piston_gauges(2700, 20, (54, 54, 160, 200, 220), True), layout=GA_LAYOUT + [("GMETER", 0.250, -0.090, 0.062), ("MP", 0.250, 0.000, 0.062)],
                      panel_rgb=(0.80, 0.78, 0.72), interior=(0.20, 0.30, 0.38), seat_rgb=(0.12, 0.30, 0.42),
                      annunciators=False, lightbar=False, guidance=False, flap_lever=False, reg="N700MG"),
    "citabria": dict(kind="ga", W=0.30, eye_to_panel=0.62, top=0.115, arch=0.05, height=0.30, lower=0.05,
                     gauges=piston_gauges(2700, 17.5, (50, 50, 120, 162, 180), False), layout=[l for l in GA_LAYOUT if l[0] not in ("FUELL", "FUELR")],
                     panel_rgb=(0.27, 0.28, 0.30), interior=(0.30, 0.28, 0.26), seat_rgb=(0.30, 0.20, 0.14),
                     annunciators=False, lightbar=False, guidance=False, flap_lever=False, reg="N701HG"),
}


# ============================================================== builder
class Builder:
    def __init__(self, key, outdir):
        self.key, self.s, self.c = key, GF.SPECS[key], COCKPITS[key]
        self.out = outdir
        os.makedirs(outdir, exist_ok=True)
        self.M = CMat()
        self.objs = []
        self.anims = []
        self.models = []
        sc = self.s["cockpit"]
        self.ex, _, self.ez = sc["eye"][0], 0, sc["eye"][2]
        self.floor = sc["floor_z"]
        self.seats = sc["seats"]
        self.xp = self.ex - self.c["eye_to_panel"]          # panel face plane
        self.ztop = self.ez - self.c["top"]                 # top edge at the centreline
        self.zbot = self.ztop - self.c["height"]            # bottom of the main panel
        self.row0 = self.ztop - 0.062                       # top instrument row centre

    def O(self, name, tex=None):
        o = CObj(name, tex); self.objs.append(o); return o

    def zt(self, y):
        W = self.c["W"]
        return self.ztop - self.c["arch"] * (y / W) ** 2

    # ---------------- panel shell, glareshield, lower switch panel
    def panel(self):
        c, M = self.c, self.M
        pm = M("panel", c["panel_rgb"], amb=0.5, spec=0.15)
        gm = M("glareshield", (0.05, 0.05, 0.05), amb=0.4, spec=0.05)
        o = self.O("Panel")
        W, n = c["W"], 16
        ys = [-W + 2 * W * i / n for i in range(n + 1)]
        for a, b in zip(ys, ys[1:]):
            o.poly([(self.xp, a, self.zbot), (self.xp, b, self.zbot), (self.xp, b, self.zt(b)), (self.xp, a, self.zt(a))], pm)
            # back sheet for thickness
            o.poly([(self.xp - 0.02, a, self.zbot), (self.xp - 0.02, a, self.zt(a)), (self.xp - 0.02, b, self.zt(b)), (self.xp - 0.02, b, self.zbot)], pm)
        for y in (-W, W):
            o.poly([(self.xp, y, self.zbot), (self.xp - 0.02, y, self.zbot), (self.xp - 0.02, y, self.zt(y)), (self.xp, y, self.zt(y))], pm)
        g = self.O("Glareshield")
        for a, b in zip(ys, ys[1:]):
            za, zb = self.zt(a), self.zt(b)
            # top surface forward to the windshield, lip hanging over the panel
            g.poly([(self.xp + 0.03, a, za + 0.012), (self.xp + 0.03, b, zb + 0.012), (self.xp - 0.26, b, zb + 0.045), (self.xp - 0.26, a, za + 0.045)], gm)
            g.poly([(self.xp + 0.03, a, za - 0.012), (self.xp + 0.03, b, zb - 0.012), (self.xp + 0.03, b, zb + 0.012), (self.xp + 0.03, a, za + 0.012)], gm)
            g.poly([(self.xp, a, za - 0.012), (self.xp + 0.03, a, za - 0.012), (self.xp + 0.03, b, zb - 0.012), (self.xp, b, zb - 0.012)], gm)
        # lower switch panel: slanted forward-down, textured with the switch groups
        if c["lower"] > 0.08:
            self.switch_panel()
        else:
            lp = self.O("LowerLip")
            box(lp, (self.xp + 0.015, 0, self.zbot - 0.02), (0.05, 2 * W, 0.04), pm)
            self.ga_switches()

    def switch_panel(self):
        c, M = self.c, self.M
        W = c["W"]; h = c["lower"]
        y0, y1 = -W + 0.03, 0.17
        zt_, zb_ = self.zbot, self.zbot - h
        x_t, x_b = self.xp + 0.005, self.xp - 0.05
        groups = [("LANDING / WORKING LIGHTS", 0.00, 0.50, 0.00, 0.48), ("DISPERSAL SYSTEM / MISC", 0.00, 0.50, 0.52, 1.0),
                  ("FLIGHT LIGHTS / GYROS / FLAPS", 0.52, 1.0, 0.00, 0.48), ("ENGINE OPERATION", 0.52, 1.0, 0.52, 1.0)]
        labels = {"LANDING / WORKING LIGHTS": ["LDG L", "LDG R", "WORK", "TAXI", "STROBE"],
                  "DISPERSAL SYSTEM / MISC": ["SPRAY", "BOOM", "PUMP", "FLOW", "GPS"],
                  "FLIGHT LIGHTS / GYROS / FLAPS": ["NAV", "PANEL", "GYRO", "FLAP", "PITOT"],
                  "ENGINE OPERATION": ["BATT", "GEN", "START", "IGN", "BOOST"]}
        items = []
        for nm, gx0, gx1, gy0, gy1 in groups:
            items.append(("rect", gx0 + 0.01, gy0 + 0.04, gx1 - 0.01, gy1 - 0.02, (200, 200, 200)))
            items.append(((gx0 + gx1) / 2, gy0 + 0.11, nm, 0.0085, (235, 235, 235), "mm"))
            for k, lab in enumerate(labels[nm]):
                items.append((gx0 + (gx1 - gx0) * (k + 0.5) / 5, gy1 - 0.07, lab, 0.0065, (215, 215, 215), "mm"))
        tex = "switches.png"
        text_panel(os.path.join(self.out, tex), y1 - y0, h, items)
        mt = M("tex_white", (1.0, 1.0, 1.0), amb=0.6, emis=0.08, spec=0.05)
        o = self.O("SwitchPanel", tex)
        quad(o, (x_b, y0, zb_), (x_b, y1, zb_), (x_t, y1, zt_), (x_t, y0, zt_), mt)
        # toggle switches: chrome bats sticking out of the slanted plate
        sw = self.O("ToggleSwitches")
        chrome = M("chrome", (0.75, 0.75, 0.78), amb=0.5, spec=0.9, shi=80)
        red = M("guard_red", (0.75, 0.08, 0.06), amb=0.5)
        nx, nz = (x_t - x_b), (zt_ - zb_)
        L = math.hypot(nx, nz); nrm = (nz / L, 0, -nx / L)     # plate normal (aft/up)
        for nm, gx0, gx1, gy0, gy1 in groups:
            for k in range(5):
                fy = gx0 + (gx1 - gx0) * (k + 0.5) / 5
                fz = gy1 - 0.20
                p = (x_b + (x_t - x_b) * (1 - fz), y0 + (y1 - y0) * fy, zb_ + (zt_ - zb_) * (1 - fz))
                tip = tuple(p[i] + nrm[i] * 0.018 + (0, 0, 0.006)[i] for i in range(3))
                tube(sw, p, tip, 0.0026, chrome, n=6)
                if nm == "ENGINE OPERATION" and k in (2, 3):
                    box(sw, tuple(p[i] + nrm[i] * 0.006 for i in range(3)), (0.012, 0.016, 0.012), red)
        # annunciator-style fuel shutoff and the red hopper dump handle
        dump = self.O("DumpHandle")
        hx, hy, hz = self.xp + 0.02, -W + 0.07, self.zbot - 0.03
        tube(dump, (self.xp - 0.01, hy, hz), (hx + 0.02, hy, hz), 0.006, chrome)
        box(dump, (hx + 0.03, hy, hz), (0.02, 0.09, 0.022), M("dump_red", (0.85, 0.06, 0.05), amb=0.55))

    def ga_switches(self):
        M = self.M
        chrome = M("chrome", (0.75, 0.75, 0.78), amb=0.5, spec=0.9, shi=80)
        o = self.O("GASwitches")
        W = self.c["W"]
        for k in range(6):
            y = -W + 0.05 + k * 0.035
            tube(o, (self.xp, y, self.zbot + 0.025), (self.xp + 0.018, y, self.zbot + 0.031), 0.0025, chrome, n=6)
        # ignition key switch and primer
        disc_x(o, self.xp + 0.002, -W + 0.27, self.zbot + 0.03, 0.012, M("key_black", (0.05, 0.05, 0.05)))
        tube(o, (self.xp, -W + 0.32, self.zbot + 0.03), (self.xp + 0.03, -W + 0.32, self.zbot + 0.03), 0.007,
             M("primer", (0.85, 0.85, 0.80), amb=0.5))

    # ---------------- instruments
    def instruments(self):
        M = self.M
        bez = M("bezel", (0.10, 0.10, 0.10), amb=0.4, spec=0.3)
        hoodm = M("hood", (0.06, 0.06, 0.06), amb=0.4, spec=0.05)
        needle = M("needle", (0.97, 0.97, 0.97), amb=0.7, emis=0.35)
        hub = M("hub", (0.02, 0.02, 0.02))
        face = M("gauge_face", (1.0, 1.0, 1.0), amb=0.6, emis=0.12, spec=0.1)
        bz = self.O("Bezels")
        hd = self.O("Hoods")
        for nm, y, dz, dia in self.c["layout"]:
            z = self.row0 + dz
            r = dia / 2
            # bezel ring and a short body behind it
            annulus_x(bz, self.xp + 0.004, y, z, r * 0.97, r * 1.13, bez)
            tube(bz, (self.xp - 0.02, y, z), (self.xp + 0.004, y, z), r * 1.13, bez, n=16, caps=False)
            if self.c["kind"] == "at" and dia >= 0.07:
                # the Air Tractor eyebrow hood over the big gauges
                for i in range(10):
                    a, b = math.pi * i / 10, math.pi * (i + 1) / 10
                    R = r * 1.18
                    hd.poly([(self.xp + 0.004, y + R * math.cos(a), z + R * math.sin(a)), (self.xp + 0.032, y + R * math.cos(a), z + R * math.sin(a)),
                             (self.xp + 0.032, y + R * math.cos(b), z + R * math.sin(b)), (self.xp + 0.004, y + R * math.cos(b), z + R * math.sin(b))], hoodm)
            if nm in STOCK:
                sc = dia / 0.080
                self.models.append((STOCK[nm], self.xp + 0.006, y, z, sc))
                continue
            g = self.c["gauges"][nm]
            tex = "g-%s.png" % nm.lower()
            gauge_texture(os.path.join(self.out, tex), g)
            fo = self.O("Face_%s" % nm, tex)
            disc_x(fo, self.xp + 0.005, y, z, r * 0.97, face, n=28, tex=True)
            no = self.O("Needle_%s" % nm)
            R = r * 0.97
            xn = self.xp + 0.008
            no.poly([(xn, y - R * 0.05, z - R * 0.18), (xn, y + R * 0.05, z - R * 0.18), (xn, y + R * 0.012, z + R * 0.84), (xn, y - R * 0.012, z + R * 0.84)], needle)
            disc_x(no, xn + 0.001, y, z, R * 0.09, hub, n=10)
            self.anims.append(self.needle_anim(nm, g, y, z))

    def needle_anim(self, nm, g, y, z):
        src = g["src"]
        ang = lambda v: g["a0"] + (v - g["vmin"]) / (g["vmax"] - g["vmin"]) * (g["a1"] - g["a0"])
        if "table" in src:
            rows = [(p, ang(max(g["vmin"], min(g["vmax"], v)))) for p, v in src["table"]]
        else:
            s, off = src["scale"], src["offset"]
            rows = [((g["vmin"] - off) / s, g["a0"]), ((g["vmax"] - off) / s, g["a1"])]
        ent = "".join("\n\t\t\t<entry><ind>%.4f</ind><dep>%.2f</dep></entry>" % r for r in rows)
        return """
	<animation>
		<type>rotate</type>
		<object-name>Needle_%s</object-name>
		<property>%s</property>
		<interpolation>%s
		</interpolation>
		<center><x-m>%.4f</x-m><y-m>%.4f</y-m><z-m>%.4f</z-m></center>
		<axis><x>-1</x><y>0</y><z>0</z></axis>
	</animation>""" % (nm, src["prop"], ent, self.xp, y, z)

    # ---------------- annunciators, lightbar, avionics, placards
    def annunciators(self):
        if not self.c["annunciators"]:
            return
        M = self.M
        lamps = [("CHIP", (1, 0.7, 0.1), None), ("OIL PRESS", (1, 0.15, 0.1), "oil"), ("GEN", (1, 0.7, 0.1), "gen"),
                 ("FUEL LOW", (1, 0.15, 0.1), "fuel"), ("START", (1, 0.7, 0.1), None), ("IGN", (0.2, 1.0, 0.3), None),
                 ("BETA", (0.2, 0.8, 1.0), "beta"), ("F.FILTER", (1, 0.7, 0.1), None)]
        n = len(lamps)
        cw, ch = 0.032, 0.014
        W_img = n * 96; H_img = 2 * 40
        img = Image.new("RGB", (W_img, H_img), (10, 10, 10))
        d = ImageDraw.Draw(img)
        for i, (t, col, _) in enumerate(lamps):
            dim = tuple(int(c * 70) for c in col)
            lit = tuple(int(c * 255) for c in col)
            for row, (bg, fg) in enumerate([(dim, (30, 30, 30)), (lit, (20, 20, 20))]):
                d.rectangle([i * 96 + 3, row * 40 + 3, i * 96 + 92, row * 40 + 36], fill=bg)
                d.text((i * 96 + 48, row * 40 + 20), t, fill=fg, font=font(15), anchor="mm")
        img.save(os.path.join(self.out, "annun.png"))
        m_dim = M("annun_dim", (1, 1, 1), amb=0.6, emis=0.05)
        m_lit = M("annun_lit", (1, 1, 1), amb=0.6, emis=0.9)
        z = self.row0 - 0.092 - 0.058
        y_start = -n * (cw + 0.004) / 2
        dim_o = self.O("AnnunDim", "annun.png")
        for i, (t, col, cond) in enumerate(lamps):
            y0 = y_start + i * (cw + 0.004)
            rect_x(dim_o, self.xp + 0.004, y0, y0 + cw, z - ch / 2, z + ch / 2, m_dim, (i / n, 0.5, (i + 1) / n, 1.0))
            if cond:
                lo = self.O("Annun_%s" % cond, "annun.png")
                rect_x(lo, self.xp + 0.0055, y0, y0 + cw, z - ch / 2, z + ch / 2, m_lit, (i / n, 0.0, (i + 1) / n, 0.5))
        conds = {"oil": "<less-than><property>engines/engine[0]/n2</property><value>40</value></less-than>",
                 "gen": "<not><property>engines/engine[0]/running</property></not>",
                 "fuel": "<less-than><property>consumables/fuel/total-fuel-lbs</property><value>200</value></less-than>",
                 "beta": "<less-than><property>controls/engines/engine[0]/throttle</property><value>0.02</value></less-than>"}
        for k, cnd in conds.items():
            self.anims.append("""
	<animation>
		<type>select</type>
		<object-name>Annun_%s</object-name>
		<condition>%s</condition>
	</animation>""" % (k, cnd))

    def lightbar(self):
        """Swath guidance lightbar on the glareshield. 15 LEDs; ag.nas sets /instrumentation/ag/led (-7..7).
        The bar lights from the centre out toward the side to steer; the green centre lights within one LED."""
        if not self.c["lightbar"]:
            return
        M = self.M
        o = self.O("Lightbar")
        x = self.xp - 0.10; z = self.zt(0) + 0.07
        box(o, (x, 0, z - 0.012), (0.05, 0.30, 0.03), M("lightbar_case", (0.08, 0.08, 0.08)))
        box(o, (x + 0.01, 0, z - 0.03), (0.02, 0.04, 0.02), M("lightbar_case", (0.08, 0.08, 0.08)))
        dim = self.O("LedDim")
        for i in range(-7, 8):
            col = (0.1, 1.0, 0.2) if i == 0 else ((1.0, 0.55, 0.05) if abs(i) < 4 else (1.0, 0.1, 0.05))
            k = abs(i) if i else 0
            md = M("led_dim_%d" % k, tuple(c * 0.25 for c in col), amb=0.3, emis=0.04)
            ml = M("led_lit_%d" % k, col, amb=0.5, emis=1.0)
            y0, y1 = i * 0.018 - 0.006, i * 0.018 + 0.006
            rect_x(dim, x + 0.0255, y0, y1, z - 0.018, z - 0.006, md)
            nm = "Led_%s%d" % ("L" if i < 0 else "R", abs(i))
            rect_x(self.O(nm), x + 0.0262, y0, y1, z - 0.018, z - 0.006, ml)
            led = "<property>instrumentation/ag/led</property>"
            if i == 0:
                c = ("<less-than-equals>%s<value>1</value></less-than-equals>"
                     "<greater-than-equals>%s<value>-1</value></greater-than-equals>" % (led, led))
            elif i > 0:
                c = "<greater-than-equals>%s<value>%d</value></greater-than-equals>" % (led, i)
            else:
                c = "<less-than-equals>%s<value>%d</value></less-than-equals>" % (led, i)
            self.anims.append("""
	<animation>
		<type>select</type>
		<object-name>%s</object-name>
		<condition><and><property>instrumentation/ag/ab-set</property>%s</and></condition>
	</animation>""" % (nm, c))

    def avionics(self):
        M = self.M
        W = self.c["W"]
        if self.c["kind"] == "at":
            y0, y1 = 0.16, W - 0.015
            z0, z1 = self.zbot - 0.17, self.row0 - 0.12
        else:
            y0, y1 = 0.065, 0.205
            z0, z1 = self.row0 - 0.125, self.row0 + 0.04
        units = [("GPS", 0.42), ("COM", 0.20), ("NAV", 0.20), ("XPDR", 0.18)]
        Wpx = 512; Hpx = int(Wpx * (z1 - z0) / (y1 - y0))
        img = Image.new("RGB", (Wpx, Hpx), (22, 22, 24))
        d = ImageDraw.Draw(img)
        yy = 0
        for nm, frac in units:
            h = int(Hpx * frac)
            d.rectangle([4, yy + 3, Wpx - 5, yy + h - 3], fill=(36, 36, 38), outline=(70, 70, 72), width=2)
            if nm == "GPS":
                d.rectangle([80, yy + 14, Wpx - 80, yy + h - 14], fill=(18, 40, 70))
                for k in range(6):
                    d.line([(100 + k * 55, yy + h - 20), (150 + k * 55, yy + 20)], fill=(70, 170, 90), width=3)
                d.polygon([(Wpx / 2, yy + h / 2 - 14), (Wpx / 2 - 10, yy + h / 2 + 12), (Wpx / 2 + 10, yy + h / 2 + 12)], fill=(250, 250, 250))
                d.text((Wpx - 70, yy + 22), "TRK 271", fill=(250, 250, 250), font=font(16), anchor="rm")
            else:
                d.rectangle([110, yy + 12, Wpx - 110, yy + h - 12], fill=(10, 20, 10))
                txt = {"COM": "122.900   123.450", "NAV": "110.500   113.200", "XPDR": "1200  ALT"}[nm]
                d.text((Wpx / 2, yy + h / 2), txt, fill=(90, 255, 120), font=font(min(32, h * 0.45)), anchor="mm")
                d.text((60, yy + h / 2), nm, fill=(220, 220, 220), font=font(16), anchor="mm")
                for kx in (Wpx - 60,):
                    d.ellipse([kx - 22, yy + h / 2 - 22, kx + 22, yy + h / 2 + 22], fill=(15, 15, 15), outline=(90, 90, 90), width=2)
            yy += h
        img.save(os.path.join(self.out, "avionics.png"))
        o = self.O("AvionicsFace", "avionics.png")
        rect_x(o, self.xp + 0.022, y0, y1, z0, z1, M("tex_avionics", (1, 1, 1), amb=0.6, emis=0.25))
        box(self.O("AvionicsCase"), (self.xp - 0.02, (y0 + y1) / 2, (z0 + z1) / 2), (0.08, y1 - y0 + 0.01, z1 - z0 + 0.01),
            M("avionics_case", (0.10, 0.10, 0.11)))
        if self.c["guidance"]:
            self.guidance()

    def guidance(self):
        """Spray guidance and flow display above the left flight instruments, as in newer Air Tractor panels.
        Four live lines from ag.nas (/instrumentation/ag/line[0..3]): swath and cross-track, rate,
        flow and pressure, hopper and acres."""
        M = self.M
        gx, gy, gz = self.xp + 0.03, -0.215, self.zt(-0.215) + 0.06
        hw, hh = 0.07, 0.045
        img = Image.new("RGB", (320, 200), (8, 12, 18))
        dd = ImageDraw.Draw(img)
        dd.rectangle([2, 2, 317, 197], outline=(60, 70, 80), width=3)
        for k in range(1, 4):
            dd.line([(10, k * 50), (310, k * 50)], fill=(24, 32, 42), width=2)
        img.save(os.path.join(self.out, "guidance.png"))
        go = self.O("GuidanceScreen", "guidance.png")
        rect_x(go, gx + 0.005, gy - hw, gy + hw, gz - hh, gz + hh, M("tex_screen", (1, 1, 1), amb=0.6, emis=0.5))
        box(self.O("GuidanceCase"), (gx - 0.012, gy, gz), (0.03, 2 * hw + 0.02, 2 * hh + 0.02), M("avionics_case", (0.10, 0.10, 0.11)))
        for k in range(4):
            nm = "GuidanceText%d" % k
            zc = gz + hh - (k + 0.5) * (2 * hh / 4)
            self.anims.append("""
	<text>
		<name>%s</name>
		<offsets><x-m>%.4f</x-m><y-m>%.4f</y-m><z-m>%.4f</z-m></offsets>
		<axis-alignment>yz-plane</axis-alignment>
		<type type="string">text-value</type>
		<property>instrumentation/ag/line[%d]</property>
		<format type="string">%%s</format>
		<font>%s</font>
		<character-size type="double">0.0115</character-size>
		<character-aspect-ratio type="double">1.0</character-aspect-ratio>
		<max-width type="double">%.3f</max-width>
		<font-resolution><width type="int">32</width><height type="int">32</height></font-resolution>
		<alignment>left-center</alignment>
	</text>
	<animation>
		<type>material</type>
		<object-name>%s</object-name>
		<emission><red>0.55</red><green>1.0</green><blue>0.6</blue></emission>
		<diffuse><red>0</red><green>0</green><blue>0</blue></diffuse>
		<ambient><red>0</red><green>0</green><blue>0</blue></ambient>
	</animation>""" % (nm, gx + 0.0065, gy - hw + 0.008, zc, k, GUIDANCE_FONT, 2 * hw - 0.012, nm))

    def placards(self):
        M = self.M
        mt = M("tex_placard", (1, 1, 1), amb=0.6, emis=0.06)
        W = self.c["W"]
        if self.c["kind"] == "at":
            txt = [("THIS AIRPLANE MUST BE OPERATED IN THE", 0.30), ("RESTRICTED CATEGORY", 0.70)]
            y0, y1, z0 = -0.10, 0.10, self.row0 - 0.092 - 0.092
        else:
            txt = [("THIS AIRPLANE APPROVED FOR", 0.30), ("ACROBATIC MANEUVERS", 0.70)] if self.key == "decathlon" else \
                  [("NO SPINS PERMITTED", 0.30), ("WITH REAR SEAT OCCUPIED", 0.70)]
            y0, y1, z0 = -0.10, 0.04, self.zbot + 0.006
        h = 0.020
        items = [(0.5, f, t, 0.0062, (15, 15, 15), "mm") for t, f in txt]
        text_panel(os.path.join(self.out, "placard.png"), y1 - y0, h, items, bg=(235, 232, 220))
        rect_x(self.O("Placard", "placard.png"), self.xp + 0.004, y0, y1, z0, z0 + h, mt)
        items = [(0.5, 0.5, self.c["reg"], 0.010, (240, 240, 240), "mm")]
        text_panel(os.path.join(self.out, "reg.png"), 0.07, 0.016, items, bg=(10, 10, 10))
        rect_x(self.O("RegPlate", "reg.png"), self.xp + 0.004, W - 0.10, W - 0.03, self.zt(W - 0.065) - 0.03, self.zt(W - 0.065) - 0.014, mt)

    # ---------------- seat, harness, frame, floor, stick, pedals, levers
    def interior(self):
        c, M, s = self.c, self.M, self.s
        W = c["W"]
        paint = M("interior_paint", c["interior"], amb=0.5, spec=0.25)
        tubes = M("frame_tube", tuple(min(1, k * 0.95) for k in c["interior"]), amb=0.5, spec=0.35)
        rubber = M("floor_mat", (0.10, 0.10, 0.10), amb=0.4)
        seatm = M("seat_fabric", c["seat_rgb"], amb=0.5, spec=0.05)
        belt = M("harness", (0.12, 0.12, 0.14), amb=0.5)
        buckle = M("buckle", (0.70, 0.70, 0.72), amb=0.5, spec=0.8, shi=70)
        fl = self.floor
        x_end = self.seats[-1] + 0.45
        o = self.O("Floor")
        box(o, ((self.xp - 0.25 + x_end) / 2, 0, fl + 0.005), (x_end - self.xp + 0.25, 2 * W - 0.04, 0.01), paint)
        box(o, (self.xp + 0.20, 0, fl + 0.012), (0.30, 2 * W - 0.25, 0.006), rubber)  # heel mat
        # side frame tubes (steel tube fuselage, painted)
        fr = self.O("FrameTubes")
        zl, zu = fl + 0.10, self.ez - 0.30
        for sgn in (-1, 1):
            y = sgn * (W - 0.005)
            pts = [self.xp - 0.05, (self.xp + self.seats[0]) / 2, self.seats[0] + 0.05, self.seats[-1] + 0.35]
            polyline_tube(fr, [(x, y, zu) for x in pts], 0.011, tubes)
            polyline_tube(fr, [(x, y, zl) for x in pts], 0.011, tubes)
            for a, b in zip(pts, pts[1:]):
                tube(fr, (a, y, zl), (a, y, zu), 0.010, tubes, caps=False)
                tube(fr, (a, y, zl), (b, y, zu), 0.009, tubes, caps=False)
        # canopy / window frame bows
        cx0, cx1, czb, czt, chw = s.get("canopy") or (s["glass"][0] + 0.05, s["glass"][1] - 0.05, 0.40, 0.79, 0.35)
        bows = [cx0 + 0.02, cx0 + (cx1 - cx0) * 0.38, cx1 - 0.05]
        for x in bows:
            arc = [(x, chw * math.cos(t) * 0.98, czb + (czt - czb) * math.sin(t) * 0.98) for t in [math.pi * k / 10 for k in range(11)]]
            polyline_tube(fr, arc, 0.014 if c["kind"] == "at" else 0.010, tubes)
        tube(fr, (cx0 + 0.02, 0, czt * 0.98 + czb * 0.02), (bows[1], 0, czt * 0.98 + czb * 0.02), 0.010, tubes)
        # seats
        st = self.O("Seats")
        for i, sx in enumerate(self.seats):
            cz = self.ez - 0.80 if i == 0 or c["kind"] == "at" else self.ez - 0.80 + 0.06
            back_h = 0.68 if c["kind"] == "at" else 0.52
            box(st, (sx - 0.02, 0, cz), (0.46, 0.46, 0.08), seatm)
            # back leans aft 14 degrees
            t = math.radians(14)
            bc = (sx + 0.23 + math.sin(t) * back_h / 2, 0, cz + 0.04 + math.cos(t) * back_h / 2)
            obox(st, bc, (math.cos(t) * 0.04, 0, -math.sin(t) * 0.04), (0, 0.23, 0), (math.sin(t) * back_h / 2, 0, math.cos(t) * back_h / 2), seatm)
            tube(st, (sx - 0.22, -0.20, fl), (sx - 0.22, -0.20, cz - 0.04), 0.012, tubes)
            tube(st, (sx - 0.22, 0.20, fl), (sx - 0.22, 0.20, cz - 0.04), 0.012, tubes)
            tube(st, (sx + 0.20, -0.20, fl), (sx + 0.20, -0.20, cz - 0.04), 0.012, tubes)
            tube(st, (sx + 0.20, 0.20, fl), (sx + 0.20, 0.20, cz - 0.04), 0.012, tubes)
            # harness: two shoulder straps over the back and a lap belt with a rotary buckle
            top = (bc[0] + math.sin(t) * back_h / 2 - 0.045, 0, bc[2] + math.cos(t) * back_h / 2 - 0.02)
            for sy in (-0.07, 0.07):
                p0 = (top[0], sy, top[2])
                p1 = (sx - 0.05, sy * 0.5, cz + 0.20)
                d = [p1[k] - p0[k] for k in range(3)]; L = math.sqrt(sum(q * q for q in d))
                mid = tuple((p0[k] + p1[k]) / 2 for k in range(3))
                obox(st, mid, tuple(d[k] / 2 for k in range(3)), (0, 0.022, 0), (0.004, 0, 0), belt)
            obox(st, (sx - 0.05, 0, cz + 0.07), (0.004, 0, 0.0), (0, 0.20, 0), (0, 0, 0.025), belt)
            disc_x(st, sx - 0.054, 0, cz + 0.11, 0.030, buckle, n=16)
        # stick(s)
        for i, sx in enumerate(self.seats):
            self.stick(i, sx - (0.42 if c["kind"] == "at" else 0.40))
        self.pedals()
        self.levers()
        # fuel selector on the floor
        fs = self.O("FuelSelector")
        fx = self.xp + 0.24
        disc_x(fs, fx, -0.12, fl + 0.06, 0.04, M("selector_plate", (0.15, 0.15, 0.15)))
        box(fs, (fx + 0.006, -0.12, fl + 0.06), (0.012, 0.012, 0.07), M("selector_red", (0.80, 0.08, 0.06), amb=0.55))

    def stick(self, i, sx):
        M = self.M
        fl = self.floor
        chrome = M("chrome", (0.75, 0.75, 0.78), amb=0.5, spec=0.9, shi=80)
        black = M("grip_black", (0.04, 0.04, 0.045), amb=0.4, spec=0.2)
        boot = M("boot", (0.07, 0.07, 0.07), amb=0.4)
        redb = M("button_red", (0.85, 0.08, 0.06), amb=0.6, emis=0.1)
        nm = "Stick%d" % i
        o = self.O(nm)
        h = (self.ez - 0.33 - fl) if i == 0 else (self.ez - 0.36 - fl)
        piv = (sx, 0, fl + 0.06)
        tube(o, (sx, 0, fl + 0.00), (sx, 0, fl + 0.12), 0.05, boot, n=10, r1=0.016)   # rubber boot
        tube(o, (sx, 0, fl + 0.05), (sx - 0.02, 0, fl + h * 0.78), 0.011, chrome, n=8)
        gb = (sx - 0.02, 0, fl + h * 0.78)
        if self.c["kind"] == "at":
            # big ergonomic Air Tractor grip, leaning forward, with a red spray button on top
            top = (sx - 0.075, 0, fl + h + 0.02)
            d = [top[k] - gb[k] for k in range(3)]
            mid = tuple((gb[k] + top[k]) / 2 for k in range(3))
            obox(o, mid, tuple(d[k] / 2 for k in range(3)), (0, 0.022, 0), (0.026, 0, 0.0), black)
            obox(o, (top[0] - 0.01, 0, top[2] + 0.005), (0.045, 0, 0.0), (0, 0.024, 0), (0, 0, 0.018), black)
            tube(o, (top[0] + 0.005, 0, top[2] + 0.018), (top[0] + 0.005, 0, top[2] + 0.030), 0.008, redb)
            for by in (-0.012, 0.012):
                tube(o, (top[0] + 0.03, by, top[2] + 0.0), (top[0] + 0.042, by, top[2] + 0.0), 0.005, chrome)
        else:
            tube(o, gb, (sx - 0.025, 0, fl + h), 0.016, black, n=10)
            tube(o, (sx - 0.025, 0, fl + h), (sx - 0.025, 0, fl + h + 0.012), 0.006, redb)
        self.anims.append("""
	<animation>
		<type>rotate</type>
		<object-name>%s</object-name>
		<property>controls/flight/elevator</property>
		<factor>-14</factor>
		<center><x-m>%.3f</x-m><y-m>0</y-m><z-m>%.3f</z-m></center>
		<axis><x>0</x><y>1</y><z>0</z></axis>
	</animation>
	<animation>
		<type>rotate</type>
		<object-name>%s</object-name>
		<property>controls/flight/aileron</property>
		<factor>14</factor>
		<center><x-m>%.3f</x-m><y-m>0</y-m><z-m>%.3f</z-m></center>
		<axis><x>-1</x><y>0</y><z>0</z></axis>
	</animation>""" % (nm, piv[0], piv[2], nm, piv[0], piv[2]))

    def pedals(self):
        M = self.M
        fl = self.floor
        alu = M("pedal_alu", (0.55, 0.56, 0.58), amb=0.5, spec=0.6)
        dark = M("pedal_dark", (0.12, 0.12, 0.12), amb=0.4)
        px = self.xp + (0.02 if self.c["kind"] == "at" else -0.05)
        for nm, y, f in (("PedalL", -0.15, 0.06), ("PedalR", 0.15, -0.06)):
            o = self.O(nm)
            tube(o, (px - 0.03, y, fl + 0.36), (px + 0.03, y, fl + 0.14), 0.010, dark, n=6)
            obox(o, (px + 0.045, y, fl + 0.13), (0.010, 0, 0.0), (0, 0.055, 0), (0.02, 0, 0.065), alu)
            self.anims.append("""
	<animation>
		<type>translate</type>
		<object-name>%s</object-name>
		<property>controls/flight/rudder</property>
		<factor>%.3f</factor>
		<axis><x>1</x><y>0</y><z>0</z></axis>
	</animation>""" % (nm, f))

    def levers(self):
        c, M = self.c, self.M
        W = c["W"]
        fl = self.floor
        quadm = M("quadrant", (0.10, 0.10, 0.11), amb=0.4)
        chrome = M("chrome", (0.75, 0.75, 0.78), amb=0.5, spec=0.9, shi=80)
        if c["kind"] == "at":
            qx, qy, qz = self.ex - 0.30, -W + 0.085, self.ez - 0.58
            box(self.O("Quadrant"), (qx, qy, qz), (0.30, 0.10, 0.05), quadm)
            levers = [("PowerLever", -0.028, (0.03, 0.03, 0.03), "controls/engines/engine[0]/throttle", "power_black", (0.03, 0.03, 0.03)),
                      ("PropLever", 0.0, (0.15, 0.35, 0.80), "controls/engines/engine[0]/propeller-pitch", "prop_blue", (0.15, 0.35, 0.80)),
                      ("ConditionLever", 0.028, (0.80, 0.10, 0.08), "controls/engines/engine[0]/condition", "cond_red", (0.80, 0.10, 0.08))]
            arm = 0.17
        else:
            qx, qy, qz = self.ex - 0.38, -W + 0.06, self.ez - 0.50
            box(self.O("Quadrant"), (qx, qy, qz), (0.20, 0.05, 0.04), quadm)
            levers = [("PowerLever", -0.012, None, "controls/engines/engine[0]/throttle", "power_black", (0.03, 0.03, 0.03)),
                      ("MixtureLever", 0.012, None, "controls/engines/engine[0]/mixture", "cond_red", (0.80, 0.10, 0.08))]
            if self.key == "decathlon":
                levers.insert(1, ("PropLever", 0.0, None, "controls/engines/engine[0]/propeller-pitch", "prop_blue", (0.15, 0.35, 0.80)))
                levers[0] = ("PowerLever", -0.018, None, "controls/engines/engine[0]/throttle", "power_black", (0.03, 0.03, 0.03))
                levers[2] = ("MixtureLever", 0.018, None, "controls/engines/engine[0]/mixture", "cond_red", (0.80, 0.10, 0.08))
            arm = 0.12
        for nm, dy, _, prop, mname, rgb in levers:
            o = self.O(nm)
            base = (qx, qy + dy, qz + 0.02)
            tip = (qx, qy + dy, qz + 0.02 + arm)
            tube(o, base, tip, 0.006, chrome, n=6)
            if nm == "PowerLever" and c["kind"] == "at":
                box(o, (tip[0], tip[1] - 0.01, tip[2] + 0.01), (0.04, 0.05, 0.03), M(mname, rgb, amb=0.5))
            else:
                tube(o, (tip[0], tip[1], tip[2] - 0.005), (tip[0], tip[1], tip[2] + 0.028), 0.014, M(mname, rgb, amb=0.55), n=10)
            self.anims.append("""
	<animation>
		<type>rotate</type>
		<object-name>%s</object-name>
		<property>%s</property>
		<factor>-50</factor>
		<offset-deg>25</offset-deg>
		<center><x-m>%.3f</x-m><y-m>%.3f</y-m><z-m>%.3f</z-m></center>
		<axis><x>0</x><y>1</y><z>0</z></axis>
	</animation>""" % (nm, prop, base[0], base[1], base[2]))
        if c["flap_lever"]:
            o = self.O("FlapLever")
            b = (self.ex - 0.10, -W + 0.06, fl + 0.12)
            tube(o, b, (b[0] - 0.05, b[1], b[2] + 0.30), 0.010, chrome)
            tube(o, (b[0] - 0.05, b[1], b[2] + 0.30), (b[0] - 0.05, b[1], b[2] + 0.36), 0.016, M("grip_black", (0.04, 0.04, 0.045)))
            self.anims.append("""
	<animation>
		<type>rotate</type>
		<object-name>FlapLever</object-name>
		<property>surface-positions/flap-pos-norm</property>
		<factor>40</factor>
		<center><x-m>%.3f</x-m><y-m>%.3f</y-m><z-m>%.3f</z-m></center>
		<axis><x>0</x><y>1</y><z>0</z></axis>
	</animation>""" % b)
        # right side breaker panel (AT) / trim wheel (GA)
        if c["kind"] == "at":
            items = []
            for r in range(4):
                for k in range(8):
                    items.append(("fill", 0.06 + k * 0.115, 0.10 + r * 0.22, 0.12 + k * 0.115, 0.18 + r * 0.22, (60, 60, 62)))
            text_panel(os.path.join(self.out, "breakers.png"), 0.24, 0.12, items)
            o = self.O("BreakerPanel", "breakers.png")
            y = W - 0.02
            o.poly([(self.ex - 0.42, y, self.ez - 0.62), (self.ex - 0.18, y, self.ez - 0.62), (self.ex - 0.18, y, self.ez - 0.50), (self.ex - 0.42, y, self.ez - 0.50)],
                   M("tex_white", (1, 1, 1), amb=0.6, emis=0.08), [(1, 0), (0, 0), (0, 1), (1, 1)])
        else:
            o = self.O("TrimWheel")
            tx, ty, tz = self.ex - 0.10, -W + 0.03, self.floor + 0.30
            for k in range(12):
                a, b = 2 * math.pi * k / 12, 2 * math.pi * (k + 1) / 12
                o.poly([(tx + 0.06 * math.cos(a), ty, tz + 0.06 * math.sin(a)), (tx + 0.06 * math.cos(b), ty, tz + 0.06 * math.sin(b)),
                        (tx + 0.06 * math.cos(b), ty + 0.015, tz + 0.06 * math.sin(b)), (tx + 0.06 * math.cos(a), ty + 0.015, tz + 0.06 * math.sin(a))],
                       M("trim_black", (0.06, 0.06, 0.06)))
            self.anims.append("""
	<animation>
		<type>rotate</type>
		<object-name>TrimWheel</object-name>
		<property>controls/flight/elevator-trim</property>
		<factor>-300</factor>
		<center><x-m>%.3f</x-m><y-m>%.3f</y-m><z-m>%.3f</z-m></center>
		<axis><x>0</x><y>1</y><z>0</z></axis>
	</animation>""" % (tx, ty, tz))

    def compass(self):
        self.models.append(("comp/comp.xml", self.xp - 0.11, 0.0, self.zt(0) + 0.045, 1.0))

    def fuel_sights(self):
        """7ECA: direct-reading float fuel gauges in each wing root, seen overhead (MGA systems packet)."""
        M = self.M
        o = self.O("FuelSights")
        case = M("sight_case", (0.12, 0.12, 0.12), amb=0.4)
        glass = M("sight_glass", (0.85, 0.85, 0.80), amb=0.6, emis=0.05)
        flt = M("sight_float", (0.85, 0.10, 0.08), amb=0.6, emis=0.1)
        for sg in (-1, 1):
            y, z, x = sg * 0.30, 0.78, self.ex - 0.05
            tube(o, (x - 0.06, y, z), (x + 0.06, y, z), 0.016, case)
            tube(o, (x - 0.05, y, z - 0.004), (x + 0.05, y, z - 0.004), 0.013, glass, caps=False)
            box(o, (x - 0.01, y, z - 0.016), (0.012, 0.02, 0.006), flt)

    # ---------------- write
    def build(self):
        self.panel()
        self.instruments()
        self.annunciators()
        self.lightbar()
        self.avionics()
        self.placards()
        self.interior()
        if not self.c["lightbar"]:
            self.compass()
        if self.key == "citabria":
            self.fuel_sights()
        write_ac(os.path.join(self.out, "cockpit.ac"), self.M, self.objs)
        mods = "".join("""
	<model>
		<path>Aircraft/Instruments-3d/%s</path>
		<offsets><x-m>%.4f</x-m><y-m>%.4f</y-m><z-m>%.4f</z-m></offsets>%s
	</model>""" % (p, x, y, z, "" if abs(sc - 1) < 0.02 else "\n\t\t<overlay><animation><type>scale</type><x-offset>%.3f</x-offset><y-offset>%.3f</y-offset><z-offset>%.3f</z-offset></animation></overlay>" % (sc, sc, sc))
                       for p, x, y, z, sc in self.models)
        xml = """<?xml version="1.0"?>
<!-- %s cockpit, Cosmic Industries fleet round 2 (2026-12-05), generated by gen_cockpit.py.
     Layout follows real cockpit photos; every texture here was drawn by the generator. -->
<PropertyList>
	<path>cockpit.ac</path>
%s
%s
</PropertyList>
""" % (self.s["name"], "".join(self.anims), mods)
        open(os.path.join(self.out, "cockpit.xml"), "w").write(xml)
        nv = sum(len(o.v) for o in self.objs)
        print("%-10s cockpit: %d objects, %d verts, %d animations, %d stock gauges, panel x %.3f top %.3f bottom %.3f"
              % (self.key, len(self.objs), nv, len(self.anims), len(self.models), self.xp, self.ztop, self.zbot))


def main():
    root = sys.argv[1]
    keys = sys.argv[2:] or list(COCKPITS)
    for k in keys:
        s = GF.SPECS[k]
        Builder(k, os.path.join(root, s["folder"], "Models", "cockpit")).build()


if __name__ == "__main__":
    main()
