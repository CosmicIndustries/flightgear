#!/usr/bin/env python3
"""Aquila jet helmet for FlightGear's walker (headgear 4).

usage: helmet.py OUTDIR      writes aquila-helmet.ac, aquila-helmet.png, aquila-helmet.xml

A modern jet helmet (shell, visor housing, smoked visor down, rubber edge trim, oxygen-mask
receivers) in the Aquila Flight Program design: black-seafoam #0B2220 shell, an acid-lime
#DFFF00 centre stripe over the top edged in electric-cyan #00E5FF, lime swooshes down both
sides like the suit's, the Aquila patch on each side and "AQUILA" with the pilot wings on the
back. Sized to FlightGear's stock walker heads (Waldo and Amelia, with hair), in the walker's
own frame: x aft, y right, z up, metres; he faces -x."""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SEAFOAM = (11, 34, 32); LIME = (223, 255, 0); CYAN = (0, 229, 255); IVORY = (232, 232, 220)

C = (0.008, 0.0, 0.700)            # shell centre
R = (0.132, 0.112, 0.136)          # shell radii x (fore-aft), y, z  -> top at 0.836 m, sides +-0.112 m
EDGE = [(0, 0.742), (38, 0.742), (72, 0.625), (110, 0.598), (180, 0.596)]   # lower edge height by azimuth (deg from front)


def interp(tab, a):
    a = abs(a)
    for (a0, z0), (a1, z1) in zip(tab, tab[1:]):
        if a <= a1: return z0 + (z1 - z0) * (a - a0) / (a1 - a0)
    return tab[-1][1]


def ell(theta, phi, s=1.0):
    """Point on the shell: theta azimuth from the front (+ toward his right, +y), phi polar from the top."""
    return (C[0] - s * R[0] * math.sin(phi) * math.cos(theta), C[1] + s * R[1] * math.sin(phi) * math.sin(theta),
            C[2] + s * R[2] * math.cos(phi))


def phi_at(theta, z, s=1.0):
    return math.acos(max(-1.0, min(1.0, (z - C[2]) / (s * R[2]))))


class Obj:
    def __init__(self, name, mat, tex=None, flags=0x10):
        self.name, self.mat, self.tex, self.flags = name, mat, tex, flags
        self.v, self.f = [], []           # faces: (idx list, uv list or None)

    def quad(self, pts, uv=None, centre=C):
        n = len(self.v)
        self.v += pts
        idx = list(range(n, n + len(pts)))
        # wind outward (away from the head centre)
        a, b, c = pts[0], pts[1], pts[2]
        if len(pts) == 4 and (a == b or b == c):
            a, b, c = pts[0], pts[2], pts[3]
        u = [b[i] - a[i] for i in range(3)]; w = [c[i] - a[i] for i in range(3)]
        nrm = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        m = [sum(p[i] for p in pts) / len(pts) - centre[i] for i in range(3)]
        if sum(nrm[i] * m[i] for i in range(3)) < 0:
            idx = idx[::-1]; uv = uv[::-1] if uv else None
        self.f.append((idx, uv))


def surface_band(o, th0, th1, z_lo, z_hi, s, nt=24, nz=4, uvf=None):
    """Band of the shell scaled by s between azimuths th0..th1 (rad) and heights z_lo(theta)..z_hi(theta)."""
    for i in range(nt):
        ta, tb = th0 + (th1 - th0) * i / nt, th0 + (th1 - th0) * (i + 1) / nt
        for j in range(nz):
            def P(t, k):
                lo, hi = z_lo(t), z_hi(t)
                z = hi + (lo - hi) * k / nz
                return ell(t, phi_at(t, z, s), s)
            o.quad([P(ta, j), P(tb, j), P(tb, j + 1), P(ta, j + 1)])


def build():
    shell = Obj("helmet_shell", 0, "aquila-helmet.png", 0x30)
    NT, NP = 72, 22
    th = [-math.pi + 2 * math.pi * i / NT for i in range(NT + 1)]
    def pe(t): return phi_at(t, interp(EDGE, math.degrees(t)))
    def uv(t, k): return (0.5 - t / (2 * math.pi), 1.0 - k / NP)
    for i in range(NT):
        ta, tb = th[i], th[i + 1]
        for j in range(NP):
            ka, kb = j, j + 1
            pts = [ell(ta, pe(ta) * ka / NP), ell(tb, pe(tb) * ka / NP), ell(tb, pe(tb) * kb / NP), ell(ta, pe(ta) * kb / NP)]
            shell.quad(pts, [uv(ta, ka), uv(tb, ka), uv(tb, kb), uv(ta, kb)])
    # rubber edge trim: a roll along the lower edge
    trim = Obj("helmet_trim", 2, None, 0x10)
    for i in range(NT):
        ta, tb = th[i], th[i + 1]
        a0, b0 = pe(ta), pe(tb)
        trim.quad([ell(ta, a0 - 0.05, 1.012), ell(tb, b0 - 0.05, 1.012), ell(tb, b0, 1.012), ell(ta, a0, 1.012)])
        trim.quad([ell(ta, a0, 1.012), ell(tb, b0, 1.012), ell(tb, b0, 0.95), ell(ta, a0, 0.95)])
    # visor housing above the brow, with a lime lip
    house = Obj("visor_housing", 1, None, 0x10)
    span = math.radians(78)
    surface_band(house, -span, span, lambda t: 0.746, lambda t: 0.792 - 0.02 * (abs(t) / span) ** 2, 1.075, nt=30, nz=3)
    for s in (-1, 1):                                   # housing end caps meet the shell
        t = s * span
        house.quad([ell(t, phi_at(t, 0.746, 1.0), 1.0), ell(t, phi_at(t, 0.746, 1.075), 1.075),
                    ell(t, phi_at(t, 0.772, 1.075), 1.075), ell(t, phi_at(t, 0.772, 1.0), 1.0)], centre=(C[0] + 0.2, C[1] - s * 0.3, C[2]))
    lip = Obj("visor_lip", 3, None, 0x10)
    surface_band(lip, -span, span, lambda t: 0.744, lambda t: 0.752, 1.08, nt=30, nz=1)
    # smoked visor, down
    visor = Obj("visor", 4, None, 0x30)
    vs = math.radians(84)
    surface_band(visor, -vs, vs, lambda t: 0.640 + 0.03 * (abs(t) / vs) ** 2, lambda t: 0.748, 1.12, nt=36, nz=5)
    # visor pivots and oxygen-mask receivers
    fit = Obj("helmet_fittings", 5, None, 0x10)
    for s in (-1, 1):
        for t, z, sz in ((s * math.radians(86), 0.756, 0.014), (s * math.radians(66), 0.655, 0.016)):
            c = ell(t, phi_at(t, z, 1.06), 1.06)
            box(fit, c, sz)
    return [shell, trim, house, lip, visor, fit]


def box(o, c, s):
    x, y, z = c; h = s / 2
    P = [(x - h, y - h, z - h), (x + h, y - h, z - h), (x + h, y + h, z - h), (x - h, y + h, z - h),
         (x - h, y - h, z + h), (x + h, y - h, z + h), (x + h, y + h, z + h), (x - h, y + h, z + h)]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        o.quad([P[i] for i in f], centre=c)


MATS = [("aquila_shell", (1, 1, 1), 0.35, 0.55, 70, 0.0),        # textured shell, glossy
        ("visor_housing", (0.05, 0.14, 0.13), 0.30, 0.50, 60, 0.0),
        ("rubber", (0.05, 0.05, 0.05), 0.25, 0.10, 10, 0.0),
        ("lime", (0.87, 1.0, 0.0), 0.35, 0.40, 40, 0.0),
        ("visor_smoke", (0.04, 0.05, 0.07), 0.25, 0.95, 120, 0.25),
        ("metal", (0.62, 0.64, 0.66), 0.25, 0.70, 60, 0.0)]


def write_ac(path, objs):
    out = ["AC3Db"]
    for n, rgb, amb, spec, shi, tr in MATS:
        out.append('MATERIAL "%s" rgb %.3f %.3f %.3f amb %.2f %.2f %.2f emis 0 0 0 spec %.2f %.2f %.2f shi %d trans %.2f'
                   % (n, *rgb, amb, amb, amb, spec, spec, spec, shi, tr))
    out += ["OBJECT world", "kids %d" % len(objs)]
    for o in objs:
        out += ["OBJECT poly", 'name "%s"' % o.name]
        if o.tex: out.append('texture "%s"' % o.tex)
        out += ["crease 45.0", "numvert %d" % len(o.v)]
        out += ["%.5f %.5f %.5f" % (x, z, -y) for x, y, z in o.v]      # FlightGear (x, y, z) -> AC3D (x, z, -y)
        out.append("numsurf %d" % len(o.f))
        for idx, uv in o.f:
            out += ["SURF 0x%02x" % o.flags, "mat %d" % o.mat, "refs %d" % len(idx)]
            out += ["%d %.4f %.4f" % (i, *(uv[k] if uv else (0, 0))) for k, i in enumerate(idx)]
        out.append("kids 0")
    open(path, "w").write("\n".join(out) + "\n")


def texture(path, W=2048, H=512):
    """Shell art in (u, t) space: u = 0.5 at the front, 0.25 his right, 0.75 his left, 0/1 the back;
    t = 0 at the crown down to 1 at the lower edge (rows top to bottom)."""
    im = Image.new("RGB", (W, H), SEAFOAM); d = ImageDraw.Draw(im)
    def X(u): return u * W
    def Y(t): return t * H
    # centre stripe over the top, front (u=0.5) and back (u=0, 1): constant 26 mm wide on the shell
    for t in range(H):
        tt = t / H
        circ = 2 * math.pi * 0.12 * max(0.06, math.sin(tt * 2.2))
        hw = min(0.25, 0.013 / circ)          # half width in u
        pw = min(0.25, 0.017 / circ)          # with the cyan piping
        for uc in ((0.5, 0.0, 1.0) if tt < 0.50 else (0.5,)):     # the back end stops above the wings
            d.line((X(uc - pw), t, X(uc + pw), t), fill=CYAN)
            d.line((X(uc - hw), t, X(uc + hw), t), fill=LIME)
    # side swooshes: from low at the front up and back over the ear, like the suit's chest swooshes
    for side in (-1, 1):                      # u = 0.5 - side*0.25 is the side centre
        def U(a): return 0.5 - side * a       # a = azimuth fraction of a turn from the front
        poly = [(U(0.16), 0.95), (U(0.20), 0.92), (U(0.40), 0.40), (U(0.43), 0.34), (U(0.40), 0.46), (U(0.22), 0.97)]
        d.polygon([(X(u), Y(t)) for u, t in poly], fill=LIME)
        for off in (0.012,):
            poly2 = [(U(0.16 + off), 0.95 + 0.02), (U(0.40 + off), 0.40 + 0.03)]
            d.line([(X(u), Y(t)) for u, t in poly2], fill=CYAN, width=5)
    # Aquila patch on each side, behind the swoosh
    logo = Image.open(os.path.join(HERE, "..", "art", "logo.png")).convert("RGBA")
    lw, lh = 210, int(210 * logo.size[1] / logo.size[0] * 0.62)        # 0.62: rows are taller than columns on the shell
    lg = logo.resize((lw, lh), Image.LANCZOS)
    for side in (-1, 1):
        u = 0.5 - side * 0.31
        im.paste(lg, (int(X(u) - lw / 2), int(Y(0.66) - lh / 2)), lg)
    # back: AQUILA over the pilot wings, centred on the seam at u = 0 / 1
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
    tw = int(d.textlength("AQUILA", font=f)) + 8
    timg = Image.new("RGBA", (tw, 60), (0, 0, 0, 0))
    ImageDraw.Draw(timg).text((tw / 2, 30), "AQUILA", font=f, fill=IVORY + (255,), anchor="mm")
    timg = timg.resize((tw, int(60 * 0.62)))
    wings = Image.open(os.path.join(HERE, "..", "art", "wings.png")).convert("RGBA")
    ww = 230; wg = wings.resize((ww, int(ww * wings.size[1] / wings.size[0] * 0.62)), Image.LANCZOS)
    for img, t in ((wg, 0.60), (timg, 0.80)):
        w_, h_ = img.size
        for x0 in (-w_ // 2, W - w_ // 2):
            im.paste(img, (x0, int(Y(t)) - h_ // 2), img)
    im.save(path)


XML = """<?xml version="1.0"?>
<!-- Aquila jet helmet for the FlightGear walker (headgear 4). Cosmic Industries, made by aquila-walker/src/helmet.py. -->
<PropertyList>
  <path>aquila-helmet.ac</path>
  <animation>
    <enable-hot type="bool">false</enable-hot>
  </animation>
</PropertyList>
"""

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    write_ac(os.path.join(out, "aquila-helmet.ac"), build())
    texture(os.path.join(out, "aquila-helmet.png"))
    open(os.path.join(out, "aquila-helmet.xml"), "w").write(XML)
    print("wrote", out)
