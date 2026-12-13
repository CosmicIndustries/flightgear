#!/usr/bin/env python3
"""Cosmic concept aircraft builder: B-21, RQ-180, F-47, SR-72 (Dec 2026).

For each aircraft it writes a FlightGear-ready folder: 3D model (.ac + model .xml),
JSBSim flight model, engine files, -set.xml and a README with every number's source.
Usage: build.py OUTDIR [name ...]     names: b21 rq180 f47 sr72"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aclib import *          # noqa: F401,F403  (Obj, loft, body_of_revolution, cylinder, box, write_ac, materials)
import supersonic
import detail
import fdmgen
import cockpit as cockpitlib
import neonui

# ------------------------------------------------------------------ geometry helpers
def lerp_pts(pts, y):
    """Piecewise-linear x(|y|) through [(y, x), ...] sorted by y."""
    y = abs(y)
    for (y0, x0), (y1, x1) in zip(pts, pts[1:]):
        if y <= y1 + 1e-9:
            return x0 + (x1 - x0) * (y - y0) / (y1 - y0)
    return pts[-1][1]


DETAIL = 2   # sharper meshes (Dec 10): twice the points around and along every surface
_bor = body_of_revolution


def body_of_revolution(obj, stations, mat, n=12, squash=1.0):
    """Smoother bodies: Catmull-Rom between the given stations (DETAIL x as many), DETAIL x the ring points."""
    if DETAIL <= 1 or len(stations) < 3:
        return _bor(obj, stations, mat, n, squash)
    st = list(stations); out = []
    for i in range(len(st) - 1):
        p0 = st[max(i - 1, 0)]; p1 = st[i]; p2 = st[i + 1]; p3 = st[min(i + 2, len(st) - 1)]
        for k in range(DETAIL):
            u = k / DETAIL
            pt = tuple(0.5 * (2 * b + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u ** 3)
                       for a, b, c, d in zip(p0, p1, p2, p3))
            pt = (pt[0], pt[1], max(0.0, pt[2]), max(0.0, pt[3]))
            if (p1[2] == 0 or p2[2] == 0) and k: pt = (pt[0], pt[1], max(pt[2], 0.0), max(pt[3], 0.0))
            out.append(pt)
    out.append(st[-1])
    return _bor(obj, out, mat, n * DETAIL, squash)


def section(chord, t, n=10 * DETAIL):
    xs = [(1 - math.cos(math.pi * i / (n - 1))) / 2 for i in range(n)]
    def half(xc):
        return 5 * t * (0.2969 * math.sqrt(xc) - 0.1260 * xc - 0.3516 * xc ** 2 + 0.2843 * xc ** 3 - 0.1036 * xc ** 4)
    up = [(xc * chord, half(xc) * chord) for xc in reversed(xs)]
    lo = [(xc * chord, -half(xc) * chord) for xc in xs[1:-1]]
    return up + lo


def section_seg(chord, t, f0, f1, n=8 * DETAIL):
    """Closed airfoil piece between chord fractions f0 and f1 (for a control surface or the wing in front of it)."""
    def half(xc):
        return 5 * t * (0.2969 * math.sqrt(xc) - 0.1260 * xc - 0.3516 * xc ** 2 + 0.2843 * xc ** 3 - 0.1036 * xc ** 4)
    xs = [f0 + (f1 - f0) * (1 - math.cos(math.pi * i / (n - 1))) / 2 for i in range(n)]
    up = [(xc * chord, half(xc) * chord) for xc in reversed(xs)]
    lo = [(xc * chord, -half(xc) * chord) for xc in xs]
    return up + lo


def lifting_surface_cs(main, stations, mat, surfaces, anims, kinds, n=8 * DETAIL):
    """A wing with control surfaces cut out of its trailing edge. surfaces: (Obj, y0, y1, frac); each surface becomes
    its own object hinged at (1 - frac) of the local chord, and its hinge line goes into anims for the model XML."""
    st = sorted(stations, key=lambda s_: s_[1])
    cuts = sorted({y for _, y0, y1, _ in surfaces for y in (y0, y1)} | {s_[1] for s_ in st})
    def at(y):
        for a, b in zip(st, st[1:]):
            if a[1] - 1e-9 <= y <= b[1] + 1e-9:
                u = 0 if b[1] == a[1] else (y - a[1]) / (b[1] - a[1])
                return tuple(a[k] + (b[k] - a[k]) * u for k in range(5))
        return st[-1]
    pts = [at(y) for y in cuts if st[0][1] - 1e-9 <= y <= st[-1][1] + 1e-9]
    for a, b in zip(pts, pts[1:]):
        ym = 0.5 * (a[1] + b[1])
        sf = next((x for x in surfaces if min(x[1], x[2]) - 1e-9 <= ym <= max(x[1], x[2]) + 1e-9), None)
        f = 1 - sf[3] if sf else 1.0
        rings = [[(p[0] + px, p[1], p[2] + pz) for px, pz in section_seg(p[3], p[4], 0.0, f, n)] for p in (a, b)]
        loft(main, rings, mat)
        if sf:
            rings = [[(p[0] + px, p[1], p[2] + pz) for px, pz in section_seg(p[3], p[4], f + 0.005, 1.0, n)] for p in (a, b)]
            loft(sf[0], rings, mat)
    for o, y0, y1, frac in surfaces:
        p0, p1 = at(y0), at(y1)
        hinge = [(p[0] + (1 - frac) * p[3], p[1], p[2]) for p in (p0, p1)]
        if hinge[0][1] > hinge[1][1]: hinge = hinge[::-1]
        anims.append((o.name, hinge, kinds[o.name]))


def lifting_surface(obj, stations, mat, n=10 * DETAIL):
    """stations: (x_le, y, z, chord, t) list across the span (left tip -> right tip)."""
    rings = []
    for x_le, y, z, c, t in stations:
        rings.append([(x_le + px, y, z + pz) for px, pz in section(c, t, n)])
    loft(obj, rings, mat)


def fin(obj, root, tip, mat, n=8 * DETAIL):
    """Vertical/canted fin: root=(x_le, y, z, chord, t), tip=(x_le, y, z, chord, t). Section in the fin plane."""
    rings = []
    for x_le, y, z, c, t in (root, tip):
        # thickness across the fin's normal; the fin plane contains x and (root->tip)
        rings.append([(x_le + px, y + pz, z) for px, pz in section(c, t, n)])
    loft(obj, rings, mat)


def planform_props(le, te, semi, steps=400):
    """Area, MAC and MAC leading-edge x for a planform given LE(y), TE(y) breakpoints."""
    S = 0.0; m2 = 0.0; xm = 0.0; ym = 0.0; dy = semi / steps
    for i in range(steps):
        y = (i + 0.5) * dy
        c = lerp_pts(te, y) - lerp_pts(le, y)
        S += 2 * c * dy; m2 += 2 * c * c * dy; xm += 2 * c * lerp_pts(le, y) * dy; ym += 2 * c * y * dy
    return S, m2 / S, xm / S, ym / S


def wheel(obj, x, y, z_ground, r, w, mat):
    cylinder(obj, (x, y - w / 2, z_ground + r), (x, y + w / 2, z_ground + r), r, mat, n=12)


def strut(obj, x, y, z_ground, r, z_top, mat):
    cylinder(obj, (x, y, z_ground + r), (x, y, z_top), 0.09, mat, n=6)


def gear_set(spec, z_top_fn, objs):
    """Builds nose + main gear objects at the spec's gear points."""
    g = Obj("landing_gear")
    zg = spec["z_ground"]
    for name, (x, y, z), share, steer, brake in spec["gear"]["wheels"]:
        r = spec["wheel_r"] * (0.75 if "NOSE" in name else 1.0)
        zt = z_top_fn(x, y)
        strut(g, x, y, zg, r, zt, METAL)
        if "NOSE" in name:
            wheel(g, x, y - 0.18, zg, r, 0.25, DARK); wheel(g, x, y + 0.18, zg, r, 0.25, DARK)
        else:
            wheel(g, x - r * 1.1, y, zg, r, 0.35, DARK); wheel(g, x + r * 1.1, y, zg, r, 0.35, DARK)
            cylinder(g, (x - r * 1.1, y, zg + r), (x + r * 1.1, y, zg + r), 0.07, METAL, n=6)
    objs.append(g)


def gear_pts(cg_x, x_nose, nose_share, track, zg, steer=50):
    """Nose wheel at x_nose; mains placed aft of the CG so the nose carries nose_share of the weight."""
    d = nose_share * (cg_x - x_nose) / (1 - nose_share)
    ms = (1 - nose_share) / 2
    return [("NOSE_LG", (x_nose, 0, zg), nose_share, steer, "NONE"),
            ("LEFT_MLG", (cg_x + d, -track / 2, zg), ms, 0, "LEFT"),
            ("RIGHT_MLG", (cg_x + d, track / 2, zg), ms, 0, "RIGHT")]


def auto_structure(objs, extra=(), pivot=None):
    """Lowest likely ground-strike points: nose, aft-most, wingtips, and the point that
    touches first when the aircraft pitches up about its main wheels (from the mesh)."""
    pts = [p for o in objs if o.name != "landing_gear" for p in o.v]
    if pivot:
        px, pz = pivot
        ft = min((p for p in pts if p[0] > px + 0.05), key=lambda p: math.atan2(p[2] - pz, p[0] - px))
        extra = list(extra) + [("FIRST_TOUCH_L", (ft[0], -abs(ft[1]), ft[2])), ("FIRST_TOUCH_R", (ft[0], abs(ft[1]), ft[2]))]
    nose = min(pts, key=lambda p: p[0]); tail = max(pts, key=lambda p: (p[0], -p[2]))
    low_aft = min((p for p in pts if p[0] > tail[0] - 3.0), key=lambda p: p[2])
    tipL = min(pts, key=lambda p: p[1]); tipR = max(pts, key=lambda p: p[1])
    s = [("NOSE_TIP", nose), ("TAIL_END", tail), ("AFT_LOW", low_aft), ("TIP_L", tipL), ("TIP_R", tipR)]
    return s + list(extra)


# ------------------------------------------------------------------ aircraft
def b21():
    semi = 46.3 / 2
    le = [(0, 0.0), (semi, 0.70 * semi)]                       # 35 deg leading edge
    te = [(0, 18.6), (9.5, 13.2), (semi, 0.70 * semi + 1.6)]   # W trailing edge
    S, mac, xmac, ymac = planform_props(le, te, semi)
    ys = [-semi, -16, -9.5, -4.5, -1.6, 0, 1.6, 4.5, 9.5, 16, semi]
    def tk(y): return 0.135 if abs(y) < 2 else (0.12 if abs(y) <= 4.5 else (0.09 if abs(y) <= 9.5 else 0.07))
    wingo = Obj("wing"); anims = []; surfs = []; kinds = {}
    for side, nm in ((-1, "L"), (1, "R")):
        a_, b_ = Obj("elevon_in_" + nm), Obj("elevon_out_" + nm)
        surfs += [(a_, side * 9.5, side * 16.0, 0.25), (b_, side * 16.0, side * 22.6, 0.22)]
        kinds[a_.name] = kinds[b_.name] = "elevon_" + nm
    lifting_surface_cs(wingo, [(lerp_pts(le, y), y, 0.0, lerp_pts(te, y) - lerp_pts(le, y), tk(y)) for y in ys], STEALTH, surfs, anims, kinds)
    hump = Obj("cockpit_hump")
    body_of_revolution(hump, [(1.2, 0.55, 0.0, 0.0), (2.5, 0.75, 0.9, 0.45), (4.5, 0.95, 1.3, 0.62), (7.5, 0.85, 1.25, 0.5),
                              (10.5, 0.55, 0.9, 0.3), (12.0, 0.4, 0.0, 0.0)], STEALTH, n=14, squash=1.3)
    glass = Obj("windows")
    for s in (-1, 1):
        box(glass, 3.45, s * 0.55, 1.32, 0.9, 0.55, 0.05, GLASS)
    eng = Obj("engine_humps"); inl = Obj("inlets"); exh = Obj("exhaust"); duct = Obj("inlet_ducts"); liner = Obj("exhaust_decks")
    hump_st = [(5.2, 0.6, 0.0, 0.0), (6.0, 0.75, 0.75, 0.42), (9.0, 0.8, 0.85, 0.45), (12.5, 0.45, 0.7, 0.25),
               (14.0, 0.25, 0.0, 0.0)]
    for s in (-1, 1):
        tmp = Obj("tmp")
        body_of_revolution(tmp, hump_st, STEALTHDK, n=12, squash=1.4)
        off = len(eng.v)
        eng.v += [(x, y + s * 3.4, z) for x, y, z in tmp.v]
        eng.f += [(fl, m, [i + off for i in ix]) for fl, m, ix in tmp.f]
        # flush dorsal inlets on the engine humps, hot exhaust hidden in top-surface trenches
        detail.scoop(inl, duct, 5.9, s * 3.4, 1.0, 1.2, 0.3, 2.2, STEALTHDK, rake=(0.1, 0.1, 0, 0),
                     cowl=1.6, face=(s * 3.5, 0.75), aft=(0, -0.15, 0.6))
        detail.trench(exh, liner, 14.0, 16.2, s * 3.6, 1.3, [wingo])
    objs = [wingo, hump, glass, eng, inl, duct, exh, liner] + [x[0] for x in surfs]
    cg_x = xmac + 0.25 * mac
    spec = dict(anims=anims, name="b21", folder="Cosmic-B21", title="Northrop Grumman B-21 Raider (Cosmic concept)",
                length_m=18.6, b_m=46.3, S_m2=S, mac_m=mac, z_ground=-3.0, wheel_r=0.55,
                cg=(cg_x, 0, -0.2), eye=(3.6, -0.5, 1.25))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 2.6, 0.12, 8.4, -3.0))
    def ztop(x, y): return -0.06 * (lerp_pts(te, y) - lerp_pts(le, y))
    gear_set(spec, ztop, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    A = 46.3 ** 2 / S
    spec["mass"] = dict(empty_lb=120000, payload_lb=20000, radii=(0.30, 0.34, 0.45),
                        tanks=[((cg_x, -5.0, -0.2), 55000), ((cg_x, 5.0, -0.2), 55000)])
    spec["engines"] = [("B21-engine-cosmic", (15.0, -3.6, 0.1)), ("B21-engine-cosmic", (15.0, 3.6, 0.1))]
    spec["engine_defs"] = [dict(name="B21-engine-cosmic", mil=28000, tsfc=0.62, bpr=0.6, kind="fan", lapse=0.7)]
    spec["aero"] = dict(CLa=3.8, alpha_stall=17, CLmax=1.10, CL0=0.0, mach_cl_cap=1.3, CLde=0.35, CLflap=0.0,
                        CD0=[(0, 0.0070), (0.75, 0.0070), (0.85, 0.0085), (0.92, 0.016), (1.0, 0.035), (1.2, 0.04)],
                        k=[(0, 1 / (math.pi * A * 0.85)), (0.9, 1.1 / (math.pi * A * 0.85)), (1.2, 0.3)],
                        CDgear=0.012, CDsb=0.02, CDdr=0.03, static_margin=0.05, Cm0=0.0, Cmq=-8.0, Cmde=-0.45,
                        CYb=-0.08, Clb=-0.05, Clp=-0.45, Clr=0.10, Clda=0.10, Cnb=0.012, Cnr=-0.06, Cndr=-0.025, Cnda=-0.002)
    spec["fcs"] = dict(kq=0.9, kp=0.6, kr=2.5, kb=1.5, gmax=3.0, gmin=-1.0, qmax=0.25, de_max=0.45)
    spec["vr_kt"] = 155; spec["cruise"] = (40000, 0.80); spec["top"] = (40000, 0.85, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def rq180():
    semi = 39.6 / 2
    le = [(0, 0.0), (5.5, 5.5), (semi, 5.5 + (semi - 5.5) * math.tan(math.radians(30)))]
    te = [(0, 14.0), (5.5, 10.0), (semi, le[-1][1] + 1.45)]
    S, mac, xmac, ymac = planform_props(le, te, semi)
    ys = [-semi, -12, -5.5, -2, 0, 2, 5.5, 12, semi]
    def tk(y): return 0.13 if abs(y) < 2.5 else (0.10 if abs(y) <= 5.5 else 0.08)
    wingo = Obj("wing"); anims = []; surfs = []; kinds = {}
    for side, nm in ((-1, "L"), (1, "R")):
        a_, b_ = Obj("elevon_in_" + nm), Obj("elevon_out_" + nm)
        surfs += [(a_, side * 5.5, side * 12.0, 0.25), (b_, side * 12.0, side * 19.0, 0.25)]
        kinds[a_.name] = kinds[b_.name] = "elevon_" + nm
    lifting_surface_cs(wingo, [(lerp_pts(le, y), y, 0.0, lerp_pts(te, y) - lerp_pts(le, y), tk(y)) for y in ys], BODY, surfs, anims, kinds)
    hump = Obj("spine")
    body_of_revolution(hump, [(1.0, 0.3, 0.0, 0.0), (3.0, 0.55, 0.9, 0.4), (7.0, 0.6, 1.0, 0.42), (11.0, 0.35, 0.7, 0.2),
                              (12.5, 0.2, 0.0, 0.0)], BODY, n=12, squash=1.3)
    inl = Obj("inlet"); exh = Obj("exhaust"); duct = Obj("inlet_duct"); liner = Obj("exhaust_deck")
    detail.scoop(inl, duct, 3.85, 0, 0.85, 1.1, 0.24, 2.0, BODY, cowl=1.5, face=(0, 0.55), aft=(0, -0.12, 0.6))
    detail.trench(exh, liner, 12.3, 13.7, 0, 1.3, [wingo, hump])
    objs = [wingo, hump, inl, duct, exh, liner] + [x[0] for x in surfs]
    cg_x = xmac + 0.25 * mac
    spec = dict(anims=anims, name="rq180", folder="Cosmic-RQ180", title="Northrop Grumman RQ-180 (Cosmic concept)",
                length_m=15.2, b_m=39.6, S_m2=S, mac_m=mac, z_ground=-1.9, wheel_r=0.33,
                cg=(cg_x, 0, -0.1), eye=(2.0, 0, 1.2))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 2.4, 0.12, 5.2, -1.9))
    def ztop(x, y): return -0.05 * (lerp_pts(te, y) - lerp_pts(le, y))
    gear_set(spec, ztop, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    A = 39.6 ** 2 / S
    spec["mass"] = dict(empty_lb=15000, radii=(0.33, 0.30, 0.45),
                        tanks=[((cg_x, -4.0, -0.1), 12000), ((cg_x, 4.0, -0.1), 12000)])
    spec["engines"] = [("RQ180-engine-cosmic", (12.2, -0.4, 0.15)), ("RQ180-engine-cosmic", (12.2, 0.4, 0.15))]
    spec["engine_defs"] = [dict(name="RQ180-engine-cosmic", mil=8500, tsfc=0.55, bpr=4.0, kind="fan")]
    spec["aero"] = dict(CLa=4.6, alpha_stall=15, CLmax=1.25, CL0=0.05, mach_cl_cap=1.3, CLde=0.35,
                        CD0=[(0, 0.0080), (0.65, 0.0080), (0.75, 0.0095), (0.85, 0.020), (1.0, 0.05)],
                        k=[(0, 1 / (math.pi * A * 0.85)), (0.8, 1.1 / (math.pi * A * 0.85)), (1.0, 0.2)],
                        CDgear=0.015, CDsb=0.02, CDdr=0.03, static_margin=0.06, Cm0=0.01, Cmq=-9.0, Cmde=-0.5,
                        CYb=-0.08, Clb=-0.06, Clp=-0.55, Clr=0.12, Clda=0.12, Cnb=0.015, Cnr=-0.07, Cndr=-0.03, Cnda=-0.002)
    spec["fcs"] = dict(kq=0.9, kp=0.6, kr=2.5, kb=1.5, gmax=3.0, gmin=-1.0, qmax=0.25, de_max=0.45)
    spec["vr_kt"] = 105; spec["cruise"] = (60000, 0.60); spec["top"] = (40000, 0.75, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def f47():
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, -0.1, 0.0, 0.0), (1.2, -0.08, 0.32, 0.25), (3.0, 0.0, 0.70, 0.55), (5.5, 0.0, 1.15, 0.70),
                             (8.5, 0.0, 1.55, 0.78), (13.5, 0.0, 1.65, 0.75), (17.5, 0.0, 1.45, 0.6), (19.0, 0.0, 1.25, 0.52),
                             (19.25, 0.0, 1.2, 0.5)], STEALTH, n=16, squash=1.7)
    can = Obj("canopy")
    body_of_revolution(can, [(2.3, 0.45, 0.0, 0.0), (3.2, 0.62, 0.38, 0.38), (4.6, 0.72, 0.48, 0.45), (6.2, 0.6, 0.35, 0.3),
                             (6.8, 0.5, 0.0, 0.0)], GLASS, n=12)
    semi = 7.0
    le = [(0, 8.3), (1.4, 10.0), (semi, 10.0 + (semi - 1.4) * math.tan(math.radians(50)))]
    te = [(0, 18.6), (1.4, 18.6), (semi, le[-1][1] + 1.4)]
    S, mac, xmac, ymac = planform_props(le, te, semi)
    ys = [-semi, -1.4, 0, 1.4, semi]
    dih = math.tan(math.radians(3))
    wingo = Obj("wing"); anims = []; surfs = []; kinds = {}
    for side, nm in ((-1, "L"), (1, "R")):
        a_ = Obj("elevon_" + nm); surfs.append((a_, side * 1.6, side * 6.6, 0.25)); kinds[a_.name] = "elevon_" + nm
    lifting_surface_cs(wingo, [(lerp_pts(le, y), y, -0.25 + (abs(y) - 1.4) * dih if abs(y) > 1.4 else -0.25,
                                lerp_pts(te, y) - lerp_pts(le, y), 0.045 if abs(y) > 1.4 else 0.06) for y in ys], STEALTH, surfs, anims, kinds)
    cand = Obj("canards")
    cl = [(0, 5.0), (1.1, 5.0), (3.3, 5.0 + 2.2 * math.tan(math.radians(50)))]
    cstn = []
    for y in (-3.3, -1.1, 1.1, 3.3):
        x_le = lerp_pts(cl, y); c = 2.6 if abs(y) <= 1.1 else 0.9
        cstn.append((x_le, y, 0.1 + (abs(y) - 1.1) * math.tan(math.radians(6)), c, 0.05))
    canL, canR = Obj("canard_L"), Obj("canard_R")
    lifting_surface(canL, cstn[:2], STEALTHDK); lifting_surface(canR, cstn[2:], STEALTHDK)
    for o_, (r_, t_) in ((canL, (cstn[1], cstn[0])), (canR, (cstn[2], cstn[3]))):
        hinge = sorted([(r_[0] + 0.45 * r_[3], r_[1], r_[2]), (t_[0] + 0.45 * t_[3], t_[1], t_[2])], key=lambda p_: p_[1])
        anims.append((o_.name, hinge, "canard"))
    inl = Obj("inlets"); duct = Obj("inlet_ducts"); noz = Obj("nozzles"); liner = Obj("nozzle_liners")
    for s in (-1, 1):   # caret inlets (raked lips, inboard edge on the fuselage side) and serrated round nozzles
        detail.scoop(inl, duct, 6.45, s * 1.62, -0.35, 0.55, 0.75, 3.0, STEALTH,
                     rake=(0.45, 0.25, 0.0, 0.2) if s < 0 else (0.25, 0.45, 0.2, 0.0),
                     cowl=2.4, face=(s * 0.62, -0.05), aft=(-s * 0.32, 0.1, 0.55))
        detail.cd_nozzle(noz, liner, 19.15, 20.35, s * 0.62, -0.05, 0.52, 0.46, skin=STEALTHDK)
    objs = [fus, can, wingo, canL, canR, inl, duct, noz, liner] + [x[0] for x in surfs]
    cg_x = xmac + 0.28 * mac
    spec = dict(anims=anims, name="f47", folder="Cosmic-F47", title="Boeing F-47 (Cosmic concept)",
                length_m=20.35, b_m=14.0, S_m2=S, mac_m=mac, z_ground=-2.35, wheel_r=0.42,
                cg=(cg_x, 0, -0.1), eye=(4.1, 0, 0.75))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 6.6, 0.11, 3.8, -2.35, 45))
    def ztop(x, y): return -0.55
    gear_set(spec, ztop, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=45000, radii=(0.28, 0.34, 0.47),
                        tanks=[((cg_x, -0.6, -0.1), 12500), ((cg_x, 0.6, -0.1), 12500)])
    spec["engines"] = [("F47-engine-cosmic", (20.3, -0.62, -0.05)), ("F47-engine-cosmic", (20.3, 0.62, -0.05))]
    spec["engine_defs"] = [dict(name="F47-engine-cosmic", mil=27000, max=38000, tsfc=0.72, atsfc=1.9, bpr=0.4, kind="jet")]
    spec["aero"] = dict(CLa=3.2, alpha_stall=28, CLmax=1.45, CL0=0.0, CLde=0.25,
                        CD0=[(0, 0.016), (0.85, 0.016), (0.95, 0.024), (1.1, 0.040), (1.4, 0.037), (2.0, 0.036), (2.5, 0.042)],
                        k=[(0, 0.16), (0.9, 0.18), (1.2, 0.25), (2.0, 0.36), (2.5, 0.42)],
                        CDgear=0.02, CDsb=0.04, CDdr=0.02, static_margin=0.03, Cm0=0.0, Cmq=-5.0, Cmde=-0.75,
                        CYb=-0.5, Clb=-0.06, Clp=-0.35, Clr=0.08, Clda=0.08, Cnb=0.025, Cnr=-0.12, Cndr=-0.05, Cnda=-0.003,
                        mach_tuck=0.15)
    spec["fcs"] = dict(kq=0.8, kp=0.5, kr=2.0, kb=1.2, gmax=9.0, gmin=-3.0, de_max=0.45)
    spec["vr_kt"] = 145; spec["cruise"] = (40000, 0.9); spec["top"] = (40000, 2.0, "burner")
    spec["notes"] = dict(planform=(S, mac, xmac, 14.0 ** 2 / S))
    return spec, objs


def sr72():
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, 0.0, 0.0, 0.0), (3.0, 0.05, 0.75, 0.32), (8.0, 0.1, 1.7, 0.62), (12.0, 0.1, 2.4, 0.85),
                             (18.0, 0.1, 2.8, 1.0), (24.0, 0.1, 2.6, 0.95), (29.0, 0.1, 2.0, 0.8), (31.5, 0.1, 1.52, 0.63)], BLACK, n=16, squash=2.6)
    semi = 9.0
    le = [(0, 9.0), (2.0, 13.0), (semi, 13.0 + 7.0 * math.tan(math.radians(65)))]
    te = [(0, 31.0), (2.0, 31.0), (semi, le[-1][1] + 2.0)]
    S, mac, xmac, ymac = planform_props(le, te, semi)
    wingo = Obj("wing"); anims = []; surfs = []; kinds = {}
    for side, nm in ((-1, "L"), (1, "R")):
        a_ = Obj("elevon_" + nm); surfs.append((a_, side * 2.4, side * 8.6, 0.2)); kinds[a_.name] = "elevon_" + nm
    lifting_surface_cs(wingo, [(lerp_pts(le, y), y, -0.1, lerp_pts(te, y) - lerp_pts(le, y), 0.035) for y in (-semi, -2.0, 0, 2.0, semi)],
                       BLACK, surfs, anims, kinds)
    tails = Obj("tails"); rudders = []
    for s in (-1, 1):
        rud = Obj("rudder_" + ("L" if s < 0 else "R")); rudders.append(rud)
        sec = [(x_le, h, c, s * (2.0 + (h - 0.7) * math.tan(math.radians(15)))) for (x_le, h, c) in ((25.0, 0.7, 6.0), (29.2, 3.6, 1.8))]
        loft(tails, [[(x_le + px, y + pz, h) for px, pz in section_seg(c, 0.05, 0.0, 0.7)] for x_le, h, c, y in sec], BLACK)
        loft(rud, [[(x_le + px, y + pz, h) for px, pz in section_seg(c, 0.05, 0.705, 1.0)] for x_le, h, c, y in sec], BLACK)
        anims.append((rud.name, [(x_le + 0.7 * c, y, h) for x_le, h, c, y in sec], "rudder"))
    inl = Obj("inlet"); noz = Obj("nozzle"); win = Obj("windows"); duct = Obj("inlet_duct"); liner = Obj("nozzle_liner")
    # chin 2D inlet: the upper ramp runs ahead of the cowl lip (external compression); shared 2D nozzle
    detail.scoop(inl, duct, 9.0, 0, -0.95, 2.2, 0.45, 3.5, BLACK, rake=(0.35, 0.35, 0, 0), cowl=3.0,
                 face=(0, -0.6), aft=(0, 0.25, 0.7))
    detail.nozzle_2d(noz, liner, 31.2, 32.0, 0, 0.1, 2.4, 0.9, 2.4, 0.8, flap=0.25, skin=BLACK)
    box(win, 5.2, 0, 0.62, 1.2, 0.7, 0.06, GLASS)
    objs = [fus, wingo, tails, inl, duct, noz, liner, win] + [x[0] for x in surfs] + rudders
    cg_x = xmac + 0.25 * mac
    spec = dict(anims=anims, name="sr72", folder="Cosmic-SR72", title="Lockheed Martin SR-72 (Cosmic concept)",
                length_m=32.0, b_m=18.0, S_m2=S, mac_m=mac, z_ground=-3.0, wheel_r=0.48,
                cg=(cg_x, 0, -0.1), eye=(5.0, 0, 0.7))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 9.0, 0.14, 4.6, -3.0, 45))
    def ztop(x, y): return -0.7
    gear_set(spec, ztop, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=70000, radii=(0.25, 0.36, 0.45),
                        tanks=[((cg_x, -1.2, -0.1), 35000), ((cg_x, 1.2, -0.1), 35000)])
    spec["engines"] = [("SR72-turbine-cosmic", (31.8, -0.7, 0.1)), ("SR72-turbine-cosmic", (31.8, 0.7, 0.1)),
                       ("SR72-scramjet-cosmic", (31.8, 0.0, 0.1))]
    spec["engine_defs"] = [dict(name="SR72-turbine-cosmic", mil=24000, max=34000, tsfc=0.8, atsfc=2.0, bpr=0.2, kind="tbcc", mach_cut=3.4, strat=0.7),
                           dict(name="SR72-scramjet-cosmic", mil=90000, tsfc=2.4, bpr=0.0, kind="scram")]
    spec["aero"] = dict(CLa=2.4, alpha_stall=30, CLmax=1.15, CL0=0.0, mach_cl_cap=1.3, CLde=0.2,
                        CD0=[(0, 0.012), (0.85, 0.012), (1.05, 0.030), (1.5, 0.026), (2.0, 0.022), (3.0, 0.018),
                             (4.0, 0.0155), (5.0, 0.014), (6.0, 0.0135), (8.0, 0.0135)],
                        k=[(0, 0.30), (0.9, 0.32), (1.5, 0.40), (2.0, 0.50), (4.0, 0.70), (6.0, 0.85), (8.0, 0.95)],
                        CDgear=0.02, CDsb=0.03, static_margin=0.03, Cm0=0.0, Cmq=-4.0, Cmde=-0.45,
                        CYb=-0.6, Clb=-0.05, Clp=-0.30, Clr=0.06, Clda=0.06, Cnb=0.10, Cnr=-0.20, Cndr=-0.06, Cnda=-0.002,
                        mach_tuck=0.10)
    spec["fcs"] = dict(kq=0.7, kp=0.5, kr=1.0, kb=0.0, gmax=3.0, gmin=-1.0, qmax=0.20, fbw_w=30.0, fbw_ki=10.0, de_max=0.40)
    spec["vr_kt"] = 175; spec["cruise"] = (80000, 6.0); spec["top"] = (60000, 3.0, "burner")
    spec["notes"] = dict(planform=(S, mac, xmac, 18.0 ** 2 / S))
    return spec, objs


def fury():
    """Anduril YFQ-44A Fury (estimates from public figures: 6.1 m long, 5.2 m span, 5,000 lb, FJ44-4M)."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, 0.0, 0.0, 0.0), (0.6, 0.0, 0.22, 0.18), (1.6, 0.05, 0.38, 0.32), (3.0, 0.05, 0.45, 0.36),
                             (4.6, 0.05, 0.42, 0.34), (5.8, 0.05, 0.30, 0.26)], STEALTH, n=14, squash=1.6)
    inl = Obj("inlet"); noz = Obj("nozzle"); duct = Obj("inlet_duct"); liner = Obj("nozzle_liner")
    detail.scoop(inl, duct, 1.7, 0, -0.4, 0.5, 0.26, 1.2, STEALTH, rake=(0.08, 0.08, 0, 0), cowl=1.2,
                 face=(0, 0.0), aft=(0, 0.12, 0.6))
    detail.cd_nozzle(noz, liner, 5.7, 6.25, 0, 0.05, 0.22, 0.19, teeth=6, tooth=0.05, skin=STEALTHDK)
    le = [(0, 2.4), (0.35, 2.4), (2.6, 3.75)]; te = [(0, 4.6), (0.35, 4.6), (2.6, 4.45)]
    S, mac, xmac, ymac = planform_props(le, te, 2.6)
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, 0.0, lerp_pts(te, y) - lerp_pts(le, y), 0.05) for y in (-2.6, -0.35, 0, 0.35, 2.6)], STEALTH)
    stab = Obj("stabilators")
    for side in (-1, 1):
        lifting_surface(stab, [(5.0, side * 0.3, 0.05, 1.0, 0.05), (5.6, side * 1.5, 0.05, 0.45, 0.05)][::side], STEALTHDK)
    tail = Obj("fin")
    fin(tail, (4.6, 0, 0.3, 1.4, 0.06), (5.5, 0, 1.45, 0.55, 0.06), STEALTHDK)
    objs = [fus, inl, duct, noz, liner, wingo, stab, tail]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="fury", folder="Cosmic-YFQ44", title="Anduril YFQ-44A Fury (Cosmic concept)",
                length_m=6.1, b_m=5.2, S_m2=S, mac_m=mac, z_ground=-0.95, wheel_r=0.2,
                cg=(cg_x, 0, 0.0), eye=(0.6, 0, 0.25))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 1.4, 0.12, 1.5, -0.95, 45))
    gear_set(spec, lambda x, y: -0.25, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=3100, payload_lb=400, radii=(0.30, 0.36, 0.48),
                        tanks=[((cg_x, -0.3, 0.0), 750), ((cg_x, 0.3, 0.0), 750)])
    spec["engines"] = [("YFQ44-FJ44-cosmic", (6.1, 0, 0.05))]
    spec["engine_defs"] = [dict(name="YFQ44-FJ44-cosmic", mil=3800, tsfc=0.48, bpr=2.3, kind="fan", lapse=0.8)]
    A = 5.2 ** 2 / S
    spec["aero"] = dict(CLa=3.4, alpha_stall=22, CLmax=1.25, CL0=0.0, CLde=0.25, mach_cl_cap=1.3,
                        CD0=[(0, 0.020), (0.80, 0.020), (0.90, 0.024), (0.97, 0.040), (1.05, 0.060)],
                        k=[(0, 1 / (math.pi * A * 0.8)), (0.9, 1.1 / (math.pi * A * 0.8)), (1.05, 0.25)],
                        CDgear=0.025, CDsb=0.03, static_margin=0.08, Cm0=0.0, Cmq=-12.0, Cmde=-1.0,
                        CYb=-0.6, Clb=-0.08, Clp=-0.35, Clr=0.08, Clda=0.08, Cnb=0.12, Cnr=-0.25, Cndr=-0.08, Cnda=-0.002)
    spec["fcs"] = dict(kq=0.6, kp=0.4, kr=1.0, kb=0.0, gmax=9.0, gmin=-3.0, de_max=0.40)
    spec["vr_kt"] = 125; spec["cruise"] = (30000, 0.80); spec["top"] = (25000, 0.90, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def yfq42():
    """General Atomics YFQ-42A (no official figures; Army Recognition estimates ~11 m long, ~9 m span, ~8,000 kg)."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, 0.0, 0.0, 0.0), (1.0, 0.0, 0.35, 0.3), (2.6, 0.05, 0.62, 0.5), (5.0, 0.1, 0.72, 0.58),
                             (7.5, 0.1, 0.68, 0.52), (9.8, 0.1, 0.48, 0.38), (10.4, 0.1, 0.40, 0.33)], STEALTH, n=14, squash=1.8)
    inl = Obj("dorsal_inlet"); noz = Obj("nozzle"); duct = Obj("inlet_duct"); liner = Obj("nozzle_liner")
    detail.scoop(inl, duct, 3.7, 0, 0.66, 0.85, 0.32, 2.0, STEALTH, rake=(0, 0, 0.2, 0.2), cowl=2.8,
                 face=(0, 0.2), aft=(0, -0.12, 0.5))
    detail.nozzle_2d(noz, liner, 10.3, 11.0, 0, 0.15, 0.75, 0.4, 0.75, 0.3, flap=0.2, skin=STEALTHDK)
    t35 = math.tan(math.radians(35))
    le = [(0, 3.8), (0.6, 3.8), (4.5, 3.8 + 3.9 * t35)]; te = [(0, 7.6), (0.6, 7.6), (4.5, 3.8 + 3.9 * t35 + 0.9)]
    S, mac, xmac, ymac = planform_props(le, te, 4.5)
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, -0.05, lerp_pts(te, y) - lerp_pts(le, y), 0.06) for y in (-4.5, -0.6, 0, 0.6, 4.5)], STEALTH)
    vt = Obj("v_tails")
    c35, s35 = math.cos(math.radians(35)), math.sin(math.radians(35))
    for side in (-1, 1):
        rings = []
        for (x_le, r, c) in ((8.6, 0.0, 1.9), (9.9, 1.7, 0.7)):
            y0 = side * (0.4 + r * s35); z0 = 0.3 + r * c35
            rings.append([(x_le + px, y0 + pz * c35 * side, z0 - pz * s35) for px, pz in section(c, 0.05, 8)])
        loft(vt, rings, STEALTHDK)
    objs = [fus, inl, duct, noz, liner, wingo, vt]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="yfq42", folder="Cosmic-YFQ42", title="General Atomics YFQ-42A (Cosmic concept)",
                length_m=11.0, b_m=9.0, S_m2=S, mac_m=mac, z_ground=-1.5, wheel_r=0.3,
                cg=(cg_x, 0, 0.0), eye=(1.0, 0, 0.35))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 2.4, 0.12, 2.4, -1.5, 45))
    gear_set(spec, lambda x, y: -0.4, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=11000, payload_lb=800, radii=(0.30, 0.34, 0.47),
                        tanks=[((cg_x, -0.5, 0.0), 2900), ((cg_x, 0.5, 0.0), 2900)])
    spec["engines"] = [("YFQ42-engine-cosmic", (11.0, 0, 0.15))]
    spec["engine_defs"] = [dict(name="YFQ42-engine-cosmic", mil=9000, tsfc=0.75, bpr=0.6, kind="fan", lapse=0.75)]
    A = 9.0 ** 2 / S
    spec["aero"] = dict(CLa=3.8, alpha_stall=18, CLmax=1.15, CL0=0.0, CLde=0.25, mach_cl_cap=1.3,
                        CD0=[(0, 0.016), (0.82, 0.016), (0.92, 0.022), (1.0, 0.040), (1.1, 0.050)],
                        k=[(0, 1 / (math.pi * A * 0.82)), (0.9, 1.1 / (math.pi * A * 0.82)), (1.1, 0.25)],
                        CDgear=0.022, CDsb=0.03, static_margin=0.06, Cm0=0.0, Cmq=-10.0, Cmde=-0.8,
                        CYb=-0.5, Clb=-0.07, Clp=-0.40, Clr=0.08, Clda=0.09, Cnb=0.08, Cnr=-0.18, Cndr=-0.06, Cnda=-0.002)
    spec["fcs"] = dict(kq=0.7, kp=0.5, kr=1.2, kb=0.0, gmax=9.0, gmin=-3.0, de_max=0.40)
    spec["vr_kt"] = 150; spec["cruise"] = (35000, 0.80); spec["top"] = (30000, 0.90, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def faxx():
    """Boeing F/A-XX (award Sept 29, 2026; no design figures public). Carrier fighter sized to Super Hornet decks."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, -0.1, 0.0, 0.0), (1.2, -0.08, 0.34, 0.27), (3.0, 0.0, 0.75, 0.58), (5.5, 0.0, 1.25, 0.72),
                             (8.5, 0.0, 1.65, 0.80), (13.0, 0.0, 1.75, 0.78), (17.0, 0.0, 1.55, 0.62), (18.3, 0.0, 1.3, 0.54),
                             (18.6, 0.0, 1.25, 0.5)], STEALTH, n=16, squash=1.7)
    can = Obj("canopy")
    body_of_revolution(can, [(2.4, 0.47, 0.0, 0.0), (3.3, 0.65, 0.38, 0.38), (4.8, 0.75, 0.48, 0.46), (6.4, 0.62, 0.35, 0.3),
                             (7.0, 0.52, 0.0, 0.0)], GLASS, n=12)
    semi = 7.25; t45 = math.tan(math.radians(45))
    le = [(0, 7.8), (1.5, 9.4), (semi, 9.4 + (semi - 1.5) * t45)]
    te = [(0, 18.2), (1.5, 18.2), (semi, le[-1][1] + 1.6)]
    S, mac, xmac, ymac = planform_props(le, te, semi)
    dih = math.tan(math.radians(2))
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, -0.25 + max(0, abs(y) - 1.5) * dih, lerp_pts(te, y) - lerp_pts(le, y),
                             0.05 if abs(y) > 1.5 else 0.06) for y in (-semi, -1.5, 0, 1.5, semi)], STEALTH)
    cand = Obj("canards"); cl = [(0, 4.8), (1.15, 4.8), (3.6, 4.8 + 2.45 * math.tan(math.radians(50)))]
    cst = [(lerp_pts(cl, y), y, 0.1 + max(0, abs(y) - 1.15) * math.tan(math.radians(5)), 2.7 if abs(y) <= 1.15 else 0.95, 0.05)
           for y in (-3.6, -1.15, 1.15, 3.6)]
    lifting_surface(cand, cst[:2], STEALTHDK); lifting_surface(cand, cst[2:], STEALTHDK)
    inl = Obj("inlets"); duct = Obj("inlet_ducts"); noz = Obj("nozzles"); liner = Obj("nozzle_liners"); hook = Obj("tailhook")
    for side in (-1, 1):   # caret inlets and serrated round nozzles, as on the F-47
        detail.scoop(inl, duct, 6.25, side * 1.68, -0.35, 0.6, 0.8, 3.0, STEALTH,
                     rake=(0.45, 0.25, 0.0, 0.2) if side < 0 else (0.25, 0.45, 0.2, 0.0),
                     cowl=2.4, face=(side * 0.65, -0.05), aft=(-side * 0.35, 0.1, 0.55))
        detail.cd_nozzle(noz, liner, 18.5, 19.6, side * 0.65, -0.05, 0.54, 0.48, skin=STEALTHDK)
    cylinder(hook, (16.5, 0, -0.55), (18.6, 0, -0.75), 0.06, METAL, n=6)
    objs = [fus, can, wingo, cand, inl, duct, noz, liner, hook]
    cg_x = xmac + 0.28 * mac
    spec = dict(name="faxx", folder="Cosmic-FAXX", title="Boeing F/A-XX (Cosmic concept)",
                length_m=19.6, b_m=14.5, S_m2=S, mac_m=mac, z_ground=-2.3, wheel_r=0.42,
                cg=(cg_x, 0, -0.1), eye=(4.2, 0, 0.78))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 5.8, 0.12, 3.6, -2.3, 70))
    gear_set(spec, lambda x, y: -0.55, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=40000, payload_lb=4000, radii=(0.28, 0.34, 0.47),
                        tanks=[((cg_x, -0.6, -0.1), 9500), ((cg_x, 0.6, -0.1), 9500)])
    spec["engines"] = [("FAXX-engine-cosmic", (19.5, -0.65, -0.05)), ("FAXX-engine-cosmic", (19.5, 0.65, -0.05))]
    spec["engine_defs"] = [dict(name="FAXX-engine-cosmic", mil=22000, max=32000, tsfc=0.74, atsfc=1.9, bpr=0.5, kind="jet")]
    spec["aero"] = dict(CLa=3.3, alpha_stall=28, CLmax=1.5, CL0=0.0, CLde=0.25, CLflap=0.25, CDflap=0.03,
                        CD0=[(0, 0.017), (0.85, 0.017), (0.95, 0.026), (1.1, 0.042), (1.4, 0.039), (2.0, 0.038), (2.5, 0.044)],
                        k=[(0, 0.15), (0.9, 0.17), (1.2, 0.25), (2.0, 0.36), (2.5, 0.42)],
                        CDgear=0.022, CDsb=0.04, CDdr=0.02, static_margin=0.03, Cm0=0.0, Cmq=-5.0, Cmde=-0.75, Cmflap=-0.02,
                        CYb=-0.5, Clb=-0.06, Clp=-0.35, Clr=0.08, Clda=0.08, Cnb=0.025, Cnr=-0.12, Cndr=-0.05, Cnda=-0.003,
                        mach_tuck=0.15)
    spec["fcs"] = dict(kq=0.8, kp=0.5, kr=2.0, kb=1.2, gmax=7.5, gmin=-3.0, de_max=0.45)
    spec["vr_kt"] = 140; spec["cruise"] = (40000, 0.85); spec["top"] = (40000, 1.8, "burner")
    spec["notes"] = dict(planform=(S, mac, xmac, 14.5 ** 2 / S))
    return spec, objs


def x59():
    """Lockheed Martin X-59 Quesst: 30.4 m long, 9.0 m span, MTOW 32,300 lb, one F414 (22,000 lbf with burner),
    cruise Mach 1.42 at 55,000 ft, top Mach 1.5 (NASA / Wikipedia). Everything else estimated."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, 0.0, 0.0, 0.0), (3.0, 0.0, 0.18, 0.15), (7.0, 0.05, 0.40, 0.33), (10.0, 0.1, 0.60, 0.50),
                             (13.0, 0.1, 0.75, 0.60), (18.0, 0.15, 0.85, 0.65), (23.0, 0.15, 0.80, 0.60), (27.0, 0.15, 0.60, 0.50),
                             (30.4, 0.15, 0.35, 0.35)], BODY, n=16, squash=1.5)
    win = Obj("side_windows")
    for side in (-1, 1): box(win, 11.0, side * 0.55, 0.55, 1.2, 0.05, 0.28, GLASS)
    nac = Obj("engine_nacelle"); inl = Obj("top_inlet"); noz = Obj("nozzle")
    # nacelle starts at the inlet (open front), so the duct, not a nose cone, fills the mouth
    loft(nac, [ring_x(x, 0.0, cz, ry, rz, 12) for x, cz, ry, rz in ((19.0, 1.05, 0.55, 0.45), (25.0, 1.0, 0.60, 0.45), (28.6, 0.8, 0.45, 0.36))],
         BODY, cap_start=False, cap_end=True)
    duct = Obj("inlet_duct"); liner = Obj("nozzle_liner")
    detail.scoop(inl, duct, 18.5, 0, 1.05, 1.04, 0.84, 2.2, BODY, rake=(0.12, 0.12, 0, 0), cowl=0.6,
                 face=(0, 0.95), aft=(0, 0, 1.0))
    detail.cd_nozzle(noz, liner, 28.45, 29.25, 0, 0.8, 0.40, 0.36, teeth=8, tooth=0.0)
    le = [(0, 13.5), (0.8, 13.5), (2.5, 17.5), (4.5, 22.0)]; te = [(0, 26.0), (0.8, 26.0), (4.5, 24.5)]
    S, mac, xmac, ymac = planform_props(le, te, 4.5)
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, -0.2, lerp_pts(te, y) - lerp_pts(le, y), 0.035) for y in (-4.5, -2.5, -0.8, 0, 0.8, 2.5, 4.5)], BODY)
    can = Obj("canards")
    lifting_surface(can, [(12.9, -2.0, 0.15, 0.6, 0.05), (12.4, -0.6, 0.15, 1.2, 0.05)], DARK)
    lifting_surface(can, [(12.4, 0.6, 0.15, 1.2, 0.05), (12.9, 2.0, 0.15, 0.6, 0.05)], DARK)
    stab = Obj("stabilators")
    lifting_surface(stab, [(28.6, -2.4, 0.1, 1.0, 0.05), (27.4, -0.4, 0.1, 2.2, 0.05)], BODY)
    lifting_surface(stab, [(27.4, 0.4, 0.1, 2.2, 0.05), (28.6, 2.4, 0.1, 1.0, 0.05)], BODY)
    tail = Obj("fin_and_t_tail")
    fin(tail, (25.4, 0, 1.2, 4.0, 0.05), (28.3, 0, 3.6, 1.5, 0.05), BODY)
    lifting_surface(tail, [(28.6, -1.8, 3.6, 1.0, 0.05), (28.3, 0, 3.6, 1.5, 0.05), (28.6, 1.8, 3.6, 1.0, 0.05)], BODY)
    objs = [fus, win, nac, inl, duct, noz, liner, wingo, can, stab, tail]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="x59", folder="Cosmic-X59", title="Lockheed Martin X-59 Quesst (Cosmic concept)",
                length_m=30.4, b_m=9.0, S_m2=S, mac_m=mac, z_ground=-2.2, wheel_r=0.33,
                cg=(cg_x, 0, 0.0), eye=(11.0, 0, 0.75))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 9.0, 0.10, 3.0, -2.2, 45))
    gear_set(spec, lambda x, y: -0.45, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=24500, payload_lb=300, radii=(0.22, 0.38, 0.47),
                        tanks=[((cg_x, -0.4, 0.0), 3750), ((cg_x, 0.4, 0.0), 3750)])
    spec["engines"] = [("X59-F414-cosmic", (29.0, 0, 0.8))]
    spec["engine_defs"] = [dict(name="X59-F414-cosmic", mil=13000, max=22000, tsfc=0.80, atsfc=1.85, bpr=0.25, kind="jet")]
    A = 9.0 ** 2 / S
    spec["aero"] = dict(CLa=2.7, alpha_stall=20, CLmax=1.05, CL0=0.0, CLde=0.2, mach_cl_cap=1.3,
                        CD0=[(0, 0.0105), (0.85, 0.0105), (0.95, 0.016), (1.1, 0.023), (1.42, 0.0195), (1.55, 0.0235), (2.0, 0.030)],
                        k=[(0, 1 / (math.pi * A * 0.75)), (0.9, 1.1 / (math.pi * A * 0.75)), (1.2, 0.30), (1.5, 0.36), (2.0, 0.45)],
                        CDgear=0.015, CDsb=0.02, static_margin=0.05, Cm0=0.0, Cmq=-8.0, Cmde=-0.9,
                        CYb=-0.5, Clb=-0.06, Clp=-0.30, Clr=0.06, Clda=0.06, Cnb=0.10, Cnr=-0.25, Cndr=-0.06, Cnda=-0.002,
                        mach_tuck=0.10)
    spec["fcs"] = dict(kq=0.7, kp=0.5, kr=1.0, kb=0.0, gmax=5.0, gmin=-2.0, qmax=0.40, de_max=0.40)
    spec["vr_kt"] = 175; spec["cruise"] = (30000, 0.80); spec["top"] = (45000, 1.42, "burner"); spec["top_start"] = 1.2
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def vectis():
    """Lockheed Martin Skunk Works Vectis: about 34 ft long, 38 ft span, tailless lambda wing, single engine,
    submerged top inlet (Skunk Works via TWZ). Weights, engine and performance are estimates."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, -0.05, 0.0, 0.0), (0.8, -0.05, 0.35, 0.18), (2.5, 0.0, 0.75, 0.40), (5.0, 0.0, 0.85, 0.46),
                             (7.8, 0.0, 0.75, 0.40), (9.9, 0.0, 0.44, 0.27)], STEALTH, n=16, squash=2.2)
    inl = Obj("submerged_inlet"); noz = Obj("nozzle"); turret = Obj("sensor_fairing")
    duct = Obj("inlet_duct"); liner = Obj("nozzle_liner")
    detail.scoop(inl, duct, 3.6, 0, 0.42, 0.85, 0.14, 1.8, STEALTH, cowl=0.4, face=(0, 0.1), aft=(0, -0.05, 0.9))
    detail.nozzle_2d(noz, liner, 9.75, 10.45, 0, 0.05, 0.9, 0.32, 0.85, 0.2, flap=0.25, skin=STEALTHDK)
    box(turret, 1.6, 0, -0.32, 0.6, 0.35, 0.2, STEALTHDK)
    t42 = math.tan(math.radians(42))
    le = [(0, 3.4), (0.7, 3.4), (5.8, 3.4 + 5.1 * t42)]; te = [(0, 10.0), (2.2, 8.8), (5.8, 3.4 + 5.1 * t42 + 1.0)]
    S, mac, xmac, ymac = planform_props(le, te, 5.8)
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, -0.05, lerp_pts(te, y) - lerp_pts(le, y), 0.06 if abs(y) > 0.7 else 0.08)
                            for y in (-5.8, -2.2, -0.7, 0, 0.7, 2.2, 5.8)], STEALTH)
    objs = [fus, inl, duct, noz, liner, turret, wingo]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="vectis", folder="Cosmic-Vectis", title="Lockheed Martin Vectis (Cosmic concept)",
                length_m=10.4, b_m=11.6, S_m2=S, mac_m=mac, z_ground=-1.4, wheel_r=0.28,
                cg=(cg_x, 0, 0.0), eye=(1.4, 0, 0.15))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 2.6, 0.12, 2.6, -1.4, 45))
    gear_set(spec, lambda x, y: -0.35, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=8500, payload_lb=800, radii=(0.32, 0.33, 0.47),
                        tanks=[((cg_x, -0.6, 0.0), 2350), ((cg_x, 0.6, 0.0), 2350)])
    spec["engines"] = [("Vectis-engine-cosmic", (10.4, 0, 0.05))]
    spec["engine_defs"] = [dict(name="Vectis-engine-cosmic", mil=7500, tsfc=0.72, bpr=0.6, kind="fan", lapse=0.75)]
    A = 11.6 ** 2 / S
    spec["aero"] = dict(CLa=3.4, alpha_stall=20, CLmax=1.1, CL0=0.0, CLde=0.3, mach_cl_cap=1.3,
                        CD0=[(0, 0.0125), (0.82, 0.0125), (0.92, 0.019), (1.0, 0.040), (1.1, 0.050)],
                        k=[(0, 1 / (math.pi * A * 0.82)), (0.9, 1.1 / (math.pi * A * 0.82)), (1.1, 0.25)],
                        CDgear=0.02, CDsb=0.02, CDdr=0.03, static_margin=0.05, Cm0=0.0, Cmq=-7.0, Cmde=-0.5,
                        CYb=-0.10, Clb=-0.05, Clp=-0.40, Clr=0.08, Clda=0.10, Cnb=0.012, Cnr=-0.06, Cndr=-0.03, Cnda=-0.002)
    spec["fcs"] = dict(kq=0.8, kp=0.6, kr=2.5, kb=1.5, gmax=9.0, gmin=-3.0, de_max=0.45)
    spec["vr_kt"] = 140; spec["cruise"] = (35000, 0.80); spec["top"] = (30000, 0.88, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def x57():
    """NASA X-57 Maxwell Mod IV: 10.0 m span, 6.22 m2 wing, 3,000 lb, two 60 kW wingtip cruise motors, twelve 10.5 kW
    high-lift motors, cruise 149 kt at 8,000 ft, stall 58 kt with the high-lift props (NASA / Wikipedia). Program cancelled
    June 2023 before it flew. Fuselage: Tecnam P2006T (8.7 m). High-lift props are modelled as flap lift."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, 0.05, 0.0, 0.0), (0.4, 0.05, 0.35, 0.40), (1.5, 0.15, 0.58, 0.68), (3.5, 0.2, 0.62, 0.72),
                             (5.0, 0.25, 0.45, 0.55), (7.0, 0.4, 0.22, 0.30), (8.7, 0.5, 0.08, 0.10)], BODY, n=14, squash=1.3)
    win = Obj("windows")
    for side in (-1, 1): box(win, 2.0, side * 0.6, 0.45, 1.6, 0.05, 0.45, GLASS)
    box(win, 1.2, 0, 0.62, 0.05, 0.9, 0.35, GLASS)
    semi = 5.0; c = 6.22 / (2 * semi) * 1.0
    wingo = Obj("wing")
    lifting_surface(wingo, [(2.2, -semi, 0.75, 0.52, 0.13), (2.15, 0, 0.75, 0.72, 0.15), (2.2, semi, 0.75, 0.52, 0.13)], BODY)
    S = 6.22; mac = 0.63; xmac = 2.18
    tails = Obj("tail")
    fin(tails, (7.0, 0, 0.6, 1.4, 0.10), (8.0, 0, 2.0, 0.8, 0.10), BODY)
    lifting_surface(tails, [(8.0, -1.6, 2.0, 0.75, 0.10), (7.9, 0, 2.0, 0.85, 0.10), (8.0, 1.6, 2.0, 0.75, 0.10)], BODY)
    motors = Obj("motors"); discs = Obj("propellers")
    for side in (-1, 1):
        cylinder(motors, (1.9, side * semi, 0.75), (2.7, side * semi, 0.75), 0.12, METAL, n=8)
        disc_x(discs, 1.88, side * semi, 0.75, 0.76, PROP)
        for k in range(6):
            yy = side * (0.95 + k * 0.62)
            cylinder(motors, (1.75, yy, 0.72), (2.25, yy, 0.72), 0.07, METAL, n=6)
            disc_x(discs, 1.73, yy, 0.72, 0.29, PROP)
    objs = [fus, win, wingo, tails, motors, discs]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="x57", folder="Cosmic-X57", title="NASA X-57 Maxwell Mod IV (Cosmic concept)",
                length_m=8.7, b_m=10.0, S_m2=S, mac_m=mac, z_ground=-1.05, wheel_r=0.22,
                cg=(cg_x, 0, 0.35), eye=(1.6, -0.3, 0.55))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 0.9, 0.12, 2.6, -1.05, 30))
    gear_set(spec, lambda x, y: -0.6, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    # The battery is part of the empty weight. JSBSim's electric engine kicks the airframe hard when its propeller
    # spins up, so each motor+prop is written as a thrust curve (efficiency x power / airspeed) on a 'direct' thruster.
    # The 1 lb 'fuel' tank only keeps JSBSim's engine fed: tsfc is zero, so nothing burns.
    spec["mass"] = dict(empty_lb=2800, payload_lb=200, radii=(0.30, 0.32, 0.42), tanks=[((cg_x, 0, 0.1), 1)])
    spec["engines"] = [("X57-cruise-motor", (1.88, -semi, 0.75)), ("X57-cruise-motor", (1.88, semi, 0.75))]
    spec["engine_defs"] = [dict(name="X57-cruise-motor", mil=300, watts=60000, eta=0.82, tsfc=0.0, bpr=0.0, kind="eprop")]
    spec["electric"] = True
    A = 10.0 ** 2 / S
    spec["aero"] = dict(CLa=5.4, alpha_stall=14, CLmax=1.6, CL0=0.25, CLde=0.35, CLflap=2.3, CDflap=0.12, Cmflap=-0.05,
                        mach_cl_cap=1.2, CD0=[(0, 0.037), (0.3, 0.037), (0.5, 0.040)],
                        k=[(0, 1 / (math.pi * A * 0.85)), (0.5, 1 / (math.pi * A * 0.85))],
                        CDgear=0.010, CDsb=0.0, static_margin=0.12, Cm0=-0.02, Cmq=-18.0, Cmde=-2.6,
                        CYb=-0.5, Clb=-0.08, Clp=-0.45, Clr=0.12, Clda=0.15, Cnb=0.07, Cnr=-0.10, Cndr=-0.07, Cnda=-0.005,
                        mach_tuck=0.0)
    spec["fcs"] = dict(kq=0.3, kp=0.2, kr=0.4, kb=0.0, de_max=0.40)
    spec["vr_kt"] = 58; spec["cruise"] = (8000, 0.233); spec["top"] = (8000, 0.23, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


def x66():
    """Boeing / NASA X-66A truss-braced wing demonstrator: modified MD-90 (46.5 m), 52 m (170 ft) braced high wing,
    cruise Mach 0.80 (NASA / Wikipedia). Paused by Boeing in 2025. Weights and engines estimated."""
    fus = Obj("fuselage")
    body_of_revolution(fus, [(0, -0.3, 0.0, 0.0), (1.2, -0.2, 0.9, 0.95), (4.0, 0.0, 1.62, 1.67), (30.0, 0.0, 1.67, 1.60),
                             (36.0, 0.7, 1.35, 1.15), (42.0, 1.2, 0.85, 0.70), (46.5, 1.4, 0.25, 0.25)], BODY, n=18)
    win = Obj("cockpit_windows")
    box(win, 2.4, 0, 0.9, 0.9, 1.6, 0.35, GLASS)
    semi = 26.0; t14 = math.tan(math.radians(14))
    le = [(0, 17.0), (1.7, 17.0), (semi, 17.0 + (semi - 1.7) * t14)]; te = [(0, 21.2), (1.7, 21.2), (semi, le[-1][1] + 1.45)]
    S, mac, xmac, ymac = planform_props(le, te, semi)
    wingo = Obj("wing")
    lifting_surface(wingo, [(lerp_pts(le, y), y, 1.85, lerp_pts(te, y) - lerp_pts(le, y), 0.10)
                            for y in (-semi, -14.0, -1.7, 0, 1.7, 14.0, semi)], BODY)
    struts = Obj("truss_struts")
    for side in (-1, 1):
        xw = lerp_pts(le, 14.0) + 0.6
        cylinder(struts, (19.5, side * 1.4, -1.0), (xw, side * 14.0, 1.75), 0.14, METAL, n=8)
        cylinder(struts, (xw - 1.0, side * 8.5, 0.15), (xw - 1.3, side * 8.5, 1.75), 0.08, METAL, n=6)
    nac = Obj("engines"); nac_d = Obj("engine_lips_nozzles"); nac_i = Obj("engine_fans_exhausts")
    for side in (-1, 1):
        x0 = lerp_pts(le, 6.5) - 3.2
        body_of_revolution_y = None
        # open-fronted nacelle: lip, fan face and spinner, and the bypass and core nozzles at the back
        loft(nac, [ring_x(x0, side * 6.5, 0.5, 1.0, 1.0, 16), ring_x(x0 + 0.3, side * 6.5, 0.5, 1.03, 1.03, 16),
                   ring_x(x0 + 3.5, side * 6.5, 0.5, 1.0, 1.0, 16), ring_x(x0 + 4.4, side * 6.5, 0.5, 0.55, 0.55, 16)],
             STEALTHDK, cap_start=False, cap_end=False)
        detail.pod(nac_d, nac_i, x0, x0 + 4.4, side * 6.5, 0.5, 1.0, STEALTHDK)
        cylinder(nac, (x0 + 2.2, side * 6.5, 1.4), (x0 + 3.2, side * 6.5, 1.9), 0.18, BODY, n=6)
    tail = Obj("t_tail")
    fin(tail, (39.5, 0, 1.2, 6.0, 0.10), (44.0, 0, 7.0, 2.8, 0.10), BODY)
    lifting_surface(tail, [(45.3, -6.2, 7.0, 1.4, 0.10), (43.8, 0, 7.0, 3.0, 0.10), (45.3, 6.2, 7.0, 1.4, 0.10)], BODY)
    objs = [fus, win, wingo, struts, nac, nac_d, nac_i, tail]
    cg_x = xmac + 0.25 * mac
    spec = dict(name="x66", folder="Cosmic-X66", title="Boeing X-66A truss-braced wing (Cosmic concept)",
                length_m=46.5, b_m=52.0, S_m2=S, mac_m=mac, z_ground=-3.2, wheel_r=0.55,
                cg=(cg_x, 0, 0.0), eye=(2.3, -0.5, 0.9))
    spec["gear"] = dict(wheels=gear_pts(cg_x, 4.0, 0.08, 5.0, -3.2, 70))
    gear_set(spec, lambda x, y: -1.2, objs)
    spec["gear"]["structure"] = auto_structure(objs, pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["mass"] = dict(empty_lb=90000, payload_lb=6000, radii=(0.30, 0.36, 0.47),
                        tanks=[((cg_x, -6.0, 1.85), 19000), ((cg_x, 6.0, 1.85), 19000)])
    ex = lerp_pts(le, 6.5) + 1.2
    spec["engines"] = [("X66-engine-cosmic", (ex, -6.5, 0.5)), ("X66-engine-cosmic", (ex, 6.5, 0.5))]
    spec["engine_defs"] = [dict(name="X66-engine-cosmic", mil=25000, tsfc=0.55, bpr=6.0, kind="fan", lapse=0.8)]
    A = 52.0 ** 2 / S
    spec["aero"] = dict(CLa=5.6, alpha_stall=14, CLmax=1.45, CL0=0.25, CLde=0.35, CLflap=0.6, CDflap=0.04, Cmflap=-0.10,
                        mach_cl_cap=1.5, CD0=[(0, 0.0185), (0.76, 0.0185), (0.82, 0.0205), (0.86, 0.030), (0.95, 0.060)],
                        k=[(0, 1 / (math.pi * A * 0.80)), (0.8, 1.1 / (math.pi * A * 0.80)), (0.95, 0.06)],
                        CDgear=0.015, CDsb=0.03, static_margin=0.12, Cm0=0.02, Cmq=-25.0, Cmde=-1.3,
                        CYb=-0.8, Clb=-0.08, Clp=-0.50, Clr=0.15, Clda=0.12, Cnb=0.10, Cnr=-0.18, Cndr=-0.08, Cnda=-0.004,
                        mach_tuck=0.0,
                        # Korn: supercritical section (0.95), 15 deg sweep, 11.8% thick, so drag divergence is about Mach 0.80
                        # at CL 0.5 (estimated; Boeing's numbers are not public). Caps the ceiling near 43,000 ft.
                        korn=dict(mcrit0=0.7485, kcl=0.111, cl_ref=0.35))
    spec["fcs"] = dict(kq=0.8, kp=0.5, kr=1.5, kb=0.0, gmax=2.5, gmin=-1.0, qmax=0.20, de_max=0.40)
    spec["vr_kt"] = 135; spec["cruise"] = (35000, 0.80); spec["top"] = (35000, 0.82, "dry")
    spec["notes"] = dict(planform=(S, mac, xmac, A))
    return spec, objs


BUILDERS = dict(b21=b21, rq180=rq180, f47=f47, sr72=sr72, fury=fury, yfq42=yfq42, faxx=faxx,
                x59=x59, vectis=vectis, x57=x57, x66=x66)


# ------------------------------------------------------------------ refuel ports and carrier gear (Dec 10)
REFUEL = dict(b21="boom", rq180="boom", f47="boom", sr72="boom", faxx="probe", fury="probe", yfq42="probe", vectis="probe")
MARITIME = ("faxx", "fury", "yfq42", "vectis")


def fit_out(name, spec, objs):
    """Adds an air-refuelling port (boom receptacle or probe) and, for the carrier types, a nose-gear
    catapult launch bar and an arresting hook. Hook and launch bar are drawn in their reference pose and
    turned by animations; their numbers go into spec["maritime"] for the flight model."""
    body = [o for o in objs if o.name != "landing_gear"]
    V = [v for o in body for v in o.v]
    L = spec["length_m"]; sc = min(1.3, max(0.45, L / 20.0)); zg = spec["z_ground"]
    def near(x, dx, ymax, ymin=None):
        for k in (1, 2, 4, 8):                    # widen the window until the mesh has points there
            pts = [v for v in V if abs(v[0] - x) < dx * k and abs(v[1]) < ymax and (ymin is None or v[1] > ymin)]
            if pts: return pts
        return []
    def top_z(x): return max(v[2] for v in near(x, 0.35 * sc, 0.35 * sc))
    def bot_z(x):
        pts = near(x, 0.35 * sc, 0.5 * sc); return min(v[2] for v in pts) if pts else None
    ex = spec["eye"][0]; nose_x = min(v[0] for v in V)
    kind = REFUEL.get(name)
    if kind == "boom":
        o = Obj("refuel_receptacle"); x = ex + max(1.2, 0.06 * L); z = top_z(x)
        box(o, x, 0, z + 0.01, 0.75 * sc, 0.45 * sc, 0.06, DARK)
        for side in (-1, 1):                                    # white lead-in lines painted ahead of the slipway
            box(o, x - 1.4 * sc, side * 0.28 * sc, top_z(x - 1.4 * sc) + 0.012, 1.8 * sc, 0.05 * sc, 0.02, BODY)
        objs.append(o); spec["refuel"] = dict(type="boom", pos=(round(x, 2), 0, round(z, 2)))
    elif kind == "probe":
        o = Obj("refuel_probe"); xb = ex + 0.6 * sc
        side = [v for v in near(xb, 0.4 * sc, 9.0, 0.0)]
        yp = 0.6 * max(v[1] for v in side); zp = top_z(xb) - 0.18 * sc
        tip = (nose_x - 0.45 * sc, yp, zp + 0.10 * sc)
        cylinder(o, (xb, yp, zp), tip, 0.045 * sc, METAL, n=8)
        cylinder(o, (tip[0] - 0.22 * sc, yp, tip[2]), (tip[0] + 0.02, yp, tip[2]), 0.085 * sc, METAL, n=10)
        objs.append(o); spec["refuel"] = dict(type="probe", pos=tuple(round(c, 2) for c in tip),
                                              stroke=round(xb - tip[0] + 0.25, 2))   # slides aft into its bay when stowed
    if name not in MARITIME:
        return
    objs[:] = [o for o in objs if o.name != "tailhook"]          # F/A-XX's fixed hook is replaced by the moving one
    body = [o for o in objs if o.name != "landing_gear"]
    # launch bar: hinged on the nose strut, drawn down (tip on the deck ahead of the nose wheel)
    nx = spec["gear"]["wheels"][0][1][0]; rn = spec["wheel_r"] * 0.75
    lb_len = max(0.45, 3.5 * rn); cgx, cgz = spec["cg"][0], spec["cg"][2]
    # bar angle so the pull's downward part holds the nose down against the pitch-up from pulling low (1.2x margin)
    a = math.atan(1.2 * (cgz - (zg + 0.06)) / (cgx - nx + lb_len)); a = max(math.radians(12), min(math.radians(40), a))
    hinge = (nx - 0.05, 0, zg + 0.06 + lb_len * math.sin(a))
    lb_tip = (hinge[0] - lb_len * math.cos(a), 0, hinge[2] - lb_len * math.sin(a))
    lb = Obj("launchbar"); cylinder(lb, hinge, lb_tip, 0.05 * max(0.6, rn / 0.3), METAL, n=6)
    box(lb, lb_tip[0], 0, lb_tip[2] + 0.04, 0.14, 0.22 * max(0.6, rn / 0.3), 0.08, HIVIS)
    objs.append(lb)
    # arresting hook: root under the aft fuselage, drawn straight aft (0 deg); FG/JSBSim turns it down
    V = [v for o in objs if o.name in ("fuselage", "nozzle", "nozzles") for v in o.v] or V   # hook hangs from the fuselage (and nozzles, which end the tail)
    xm = spec["gear"]["wheels"][1][1][0]
    x_aft = max(v[0] for v in V if abs(v[1]) < 0.6 * sc)
    xh = xm + 0.55 * (x_aft - xm); zh = bot_z(xh)
    hl = min(2.4, max(0.9, 0.11 * L)); drop = zh - zg + 0.25
    if drop > 0.95 * hl: hl = drop / 0.95
    fi_max = math.degrees(math.asin(drop / hl))
    zb = bot_z(min(xh + hl, x_aft - 0.05)); zb = zh if zb is None else zb
    fi_min = math.degrees(math.asin(max(-0.9, min(0.9, (zh - zb) / hl)))) - 1.0
    hk = Obj("arresting_hook")                                   # drawn stowed (fi_min); turned by (angle - fi_min)
    cf, sf = math.cos(math.radians(fi_min)), math.sin(math.radians(fi_min))
    ht = (xh + hl * cf, 0, zh - hl * sf)
    cylinder(hk, (xh, 0, zh), ht, 0.045 * max(0.6, sc), METAL, n=6)
    box(hk, ht[0] - 0.08 * cf, 0, ht[2] - 0.03, 0.16, 0.16 * max(0.6, sc), 0.07, HIVIS)
    objs.append(hk)
    hook_expr = ("<difference> <property>fdm/jsbsim/systems/hook/tailhook-pos-deg</property> <value>%.2f</value> </difference>" % fi_min)
    spec["anims"] = spec.get("anims", []) + [("arresting_hook", ((xh, -1.0, zh), (xh, 1.0, zh)), hook_expr),
                                              ("launchbar", ((hinge[0], -1.0, hinge[2]), (hinge[0], 1.0, hinge[2])), "launchbar")]
    Wmax = spec["mass"]["empty_lb"] + sum(t[1] for t in spec["mass"]["tanks"]) + spec["mass"].get("payload_lb", 0)
    d = spec["engine_defs"][0]; n_eng = len(spec["engines"]); T = n_eng * d.get("max", d["mil"])
    # Nimitz-class gear (NAVEDTRA 14310; LSO reference manual): C-13-1 steam catapult, power stroke 309 ft 8 3/4 in,
    # rated 80,000 lb to 140 kt; Mk 7 Mod 3 arresting gear, deck pendant run-out 344 ft, rated 50,000 lb at 130 kt,
    # 47,500,000 ft-lb maximum energy. The wire pull is set to stop the jet in about 325 ft, inside the 344 ft. The shuttle force is what the jet needs, never more than a C-13-1 can give.
    v_end = (spec["vr_kt"] + 15) * 1.68781; stroke = 309.73
    f_c13 = 80000 / 32.174 * (140 * 1.68781) ** 2 / (2 * stroke)
    f_cat = min(f_c13, max(0.0, Wmax / 32.174 * v_end ** 2 / (2 * stroke) - 0.75 * T))
    spec["maritime"] = dict(hook_root=(xh, 0, zh), hook_len_m=hl, fi_min=fi_min, fi_max=fi_max, hinge=hinge, lb_len=lb_len,
                            cat_force_lbf=round(f_cat, -2), stroke_ft=stroke, runout_ft=325.0, v_end_kt=spec["vr_kt"] + 15,
                            lb_tip=lb_tip, lb_angle_deg=math.degrees(a),
                            # on-speed AoA for the approach autothrottle: JSBSim trim at the approach speed, landing weight
                            # (empty + payload + 30% fuel), gear and flaps down, 3.5 deg glide path (tests.py, Dec 10 2026)
                            onspeed_aoa=dict(faxx=8.8, vectis=5.8, yfq42=10.4, fury=13.8).get(spec["name"], 8.5),
                            Wmax_lb=Wmax)
    # strike points again, now with the stowed hook and the probe (the launch bar rides on the deck by design)
    spec["gear"]["structure"] = auto_structure([o for o in objs if o.name != "launchbar"],
                                               pivot=(spec["gear"]["wheels"][1][1][0], spec["z_ground"]))
    spec["gear"]["nose_stiff"] = 3.0          # carrier nose gear: about 3x a land nose gear, for catapult and trap loads


# ------------------------------------------------------------------ FlightGear files
EXPR = {
    "elevon_L": "<sum> <product> <property>surface-positions/elevator-pos-norm</property> <value>20</value> </product> "
                "<product> <property>surface-positions/left-aileron-pos-norm</property> <value>20</value> </product> </sum>",
    "elevon_R": "<sum> <product> <property>surface-positions/elevator-pos-norm</property> <value>20</value> </product> "
                "<product> <property>surface-positions/left-aileron-pos-norm</property> <value>-20</value> </product> </sum>",
    "canard": "<product> <property>surface-positions/elevator-pos-norm</property> <value>-15</value> </product>",
    "rudder": "<product> <property>surface-positions/rudder-pos-norm</property> <value>-25</value> </product>",
    "hook": "<property>fdm/jsbsim/systems/hook/tailhook-pos-deg</property>",
    "launchbar": "<product> <difference> <value>1</value> <property>fdm/jsbsim/systems/launchbar/pos-norm</property> </difference> <value>25</value> </product>",
}


def anim_xml(spec):
    out = []
    for name, (p1, p2), kind in spec.get("anims", []):
        out.append("""  <animation>
    <type>rotate</type>
    <object-name>%s</object-name>
    <expression> %s </expression>
    <axis> <x1-m>%.3f</x1-m> <y1-m>%.3f</y1-m> <z1-m>%.3f</z1-m> <x2-m>%.3f</x2-m> <y2-m>%.3f</y2-m> <z2-m>%.3f</z2-m> </axis>
  </animation>""" % (name, kind if kind.startswith("<") else EXPR[kind], p1[0], p1[1], p1[2], p2[0], p2[1], p2[2]))
    return "\n".join(out)



# ---------------------------------------------------------------- cockpits (Dec 10)
# Crewed types get a cockpit: seat(s), main panel with display glass, glareshield, consoles,
# a stick or yoke and throttle that move with the controls, and FlightGear's working 3D
# standby gauges (fgdata Aircraft/Instruments-3d). Uncrewed types get a nose camera view.
COCKPIT = dict(f47="fighter", faxx="fighter", x59="fighter", sr72="fighter",
               b21="sidebyside", x66="airliner", x57="ga")
DRONES = ("fury", "yfq42", "rq180", "vectis")
HUD_TYPES = ("f47", "faxx", "x59", "sr72") + DRONES
GAUGES = [("asi", "Aircraft/Instruments-3d/asi300/asi300-3d.xml"),
          ("adi", "Aircraft/Instruments-3d/attitude-indicator.xml"),
          ("alt", "Aircraft/Instruments-3d/alt/alt.xml"),
          ("hdg", "Aircraft/Instruments-3d/hi/hi.xml"),
          ("vsi", "Aircraft/Instruments-3d/vsi/vsi.xml")]


def cockpit(name, spec, objs):
    if name in DRONES:
        V = [p for o in objs if o.name not in ("landing_gear", "launchbar", "refuel_probe") for p in o.v]
        nx = min(p[0] for p in V); nz = [p[2] for p in V if p[0] < nx + 0.08]
        spec["eye"] = (round(nx - 0.25, 2), 0.0, round(sum(nz) / len(nz), 2))
        spec["view_name"] = "Nose camera"
        return
    if name not in COCKPIT: return
    P = cockpitlib.build(name, spec, objs)
    ex = spec["eye"][0]
    if name in OPENING:
        for o in objs:
            if o.name == OPENING[name][0]: cut_opening(o, ex, spec["eye"][2], OPENING[name][1])
    if name in CULL:
        for o in objs:
            if o.name == CULL[name]: see_through_from_inside(o, ex)
        half = abs(spec["eye"][1]) + 0.42 if COCKPIT[name] != "ga" else 0.58
        if COCKPIT[name] != "fighter":          # fighters see out through the canopy, no walls or ceiling
            flight_deck_walls(P.plain, spec, COCKPIT[name], half)
    objs += P.objs
    clear_sightlines(objs, spec, P)


GLASSY = ("canopy", "windows", "cockpit_windows", "side_windows")


def clear_sightlines(objs, spec, P):
    """Drop hull faces that still stand between the eye and the cockpit (rays from the eye to points
    on every cockpit object). Glass and the one-sided see-through shells are left alone."""
    import numpy as np
    eye = np.array(spec["eye"], float)
    targets = []
    for o in P.objs:
        V = np.array(o.v, float)
        for fl, m, ix in o.f:
            targets.append(V[ix].mean(0))
    targets = np.array([t for t in targets if t[0] < eye[0] - 0.15 and t[2] < eye[2]])   # panel and consoles ahead and below
    skip = set(P.select) | {"cockpit"} | set(GLASSY) | {CULL.get(spec["name"], "")}
    for o in objs:
        if o.name in skip or not o.f: continue
        V = np.array(o.v, float)
        keep = []
        for fl, m, ix in o.f:
            hit = False
            for k in range(1, len(ix) - 1):
                v0, v1, v2 = V[ix[0]], V[ix[k]], V[ix[k + 1]]
                e1, e2 = v1 - v0, v2 - v0
                D = targets - eye; L = np.linalg.norm(D, axis=1); D = D / L[:, None]
                h = np.cross(D, e2); a = h @ e1
                ok = np.abs(a) > 1e-12; f = np.where(ok, 1 / np.where(ok, a, 1), 0)
                s = eye - v0; u = f * (h @ s); q = np.cross(s, e1); v = f * (D @ q); t = f * (e2 @ q)
                if np.any(ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0.02) & (t < L - 0.02)):
                    hit = True; break
            if not hit: keep.append((fl, m, ix))
        if len(keep) != len(o.f):
            spec.setdefault("sightline_cuts", {})[o.name] = len(o.f) - len(keep)
            o.f = keep


CULL = dict(b21="cockpit_hump", x66="fuselage", x57="fuselage")
# Hull skin that ran through the cockpit (found by rays from the eye to the displays): cut the opening
# under the canopy (fighters) or under the cockpit hump (B-21's blended wing). name: (object, half width)
OPENING = dict(f47=("fuselage", 0.40), faxx=("fuselage", 0.40), x59=("fuselage", 0.40), sr72=("fuselage", 0.40),
               b21=("wing", 1.10))


def cut_opening(obj, ex, ez, half_w=0.40):
    """Remove the hull skin inside the cockpit opening under the canopy glass."""
    keep = []
    for fl, m, ix in obj.f:
        P = [obj.v[i] for i in ix]
        cx = sum(p[0] for p in P) / len(P); cy = sum(p[1] for p in P) / len(P); cz = sum(p[2] for p in P) / len(P)
        if ex - 1.3 < cx < ex + 0.7 and abs(cy) < half_w and cz > ez - 0.45:
            continue
        keep.append((fl, m, ix))
    obj.f = keep


def see_through_from_inside(obj, ex):
    """Make an opaque shell one-sided with outward faces, so the crew sees out through it
    (the shell still looks solid from outside). Used where the cockpit sits inside a hull
    that has no modelled windscreen. Faces are re-wound outward first."""
    import math as _m
    cache = {}
    xmid = (min(p[0] for p in obj.v) + max(p[0] for p in obj.v)) / 2
    def centre(x):
        k = round(x, 1)
        if k not in cache:
            pts = [p for p in obj.v if abs(p[0] - x) < 0.35] or obj.v
            cache[k] = (sum(p[1] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts))
        return cache[k]
    nf = []
    for fl, m, ix in obj.f:
        P = [obj.v[i] for i in ix]
        if len(P) < 3: nf.append((fl, m, ix)); continue
        a, b_, c = P[0], P[1], P[2]
        u = [b_[i] - a[i] for i in range(3)]; w = [c[i] - a[i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        cx = sum(p[0] for p in P) / len(P); cy, cz = centre(cx)
        cyf = sum(p[1] for p in P) / len(P); czf = sum(p[2] for p in P) / len(P)
        out = (0.0, cyf - cy, czf - cz)
        nn = _m.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
        if abs(n[0]) > 0.8 * nn or abs(cyf - cy) + abs(czf - cz) < 1e-6:   # end caps face fore or aft
            out = (-1.0 if cx < xmid else 1.0, 0, 0)
        if n[0] * out[0] + n[1] * out[1] + n[2] * out[2] < 0: ix = list(reversed(ix))
        nf.append((fl & ~0x20, m, ix))
    obj.f = nf


def flight_deck_walls(pit, spec, kind, half):
    """Aft bulkhead and side walls up to the window sill for crew inside a see-through hull."""
    ex, ey, ez = spec["eye"]
    box(pit, ex + 0.70, 0, ez - 0.45, 0.05, 2 * half + 0.2, 1.3, PANEL)          # bulkhead behind the seats
    for side in (-1, 1):
        box(pit, ex - 0.20, side * (half + 0.08), ez - 0.62, 1.8, 0.04, 0.85, PANEL)  # side walls to the sill
    box(pit, ex - 0.20, 0, ez + 0.42, 1.8, 2 * half + 0.2, 0.04, PANEL)          # ceiling


def cockpit_xml(spec):
    c = spec.get("cockpit")
    if not c: return ""
    out = []
    for obj, x, y, z, kind in c["movers"]:
        if kind in ("pedal_l", "pedal_r"):   # right rudder pushes the right pedal forward (-x) and the left one back
            out.append("""  <animation> <type>translate</type> <object-name>%s</object-name> <property>controls/flight/rudder</property> <factor>%s</factor>
    <axis> <x>1</x> <y>0</y> <z>0</z> </axis> </animation>""" % (obj, "0.06" if kind == "pedal_l" else "-0.06"))
            continue
        if kind == "gear":
            out.append("""  <animation> <type>rotate</type> <object-name>%s</object-name> <property>controls/gear/gear-down</property> <factor>-50</factor> <offset-deg>25</offset-deg>
    <center> <x-m>%.3f</x-m> <y-m>%.3f</y-m> <z-m>%.3f</z-m> </center> <axis> <x>0</x> <y>1</y> <z>0</z> </axis> </animation>""" % (obj, x, y, z))
            continue
        out.append("""  <animation> <type>rotate</type> <object-name>%s</object-name> <property>controls/flight/elevator</property> <factor>%s</factor>
    <center> <x-m>%.3f</x-m> <y-m>%.3f</y-m> <z-m>%.3f</z-m> </center> <axis> <x>0</x> <y>1</y> <z>0</z> </axis> </animation>""" % (
            obj, "-12" if kind != "yoke" else "0", x, y, z))
        if kind == "yoke":
            out.append("""  <animation> <type>translate</type> <object-name>%s</object-name> <property>controls/flight/elevator</property> <factor>0.10</factor>
    <axis> <x>-1</x> <y>0</y> <z>0</z> </axis> </animation>""" % obj)
        out.append("""  <animation> <type>rotate</type> <object-name>%s</object-name> <property>controls/flight/aileron</property> <factor>%s</factor>
    <center> <x-m>%.3f</x-m> <y-m>%.3f</y-m> <z-m>%.3f</z-m> </center> <axis> <x>%s</x> <y>0</y> <z>0</z> </axis> </animation>""" % (
            obj, "20" if kind != "yoke" else "60", x, y, z, "-1" if kind == "yoke" else "1"))
    out.append("""  <animation> <type>translate</type> <object-name>throttle</object-name> <property>controls/engines/engine[0]/throttle</property> <factor>0.10</factor>
    <axis> <x>-1</x> <y>0</y> <z>0</z> </axis> </animation>""")
    out.append("""  <animation> <type>select</type> %s
    <condition> <property>sim/current-view/internal</property> </condition> </animation>""" % " ".join("<object-name>%s</object-name>" % o for o in c["select"]))
    return "\n" + "\n".join(out)


def model_xml(spec):
    return """<?xml version="1.0"?>
<!-- %s 3D model. Generated by cosmic-mil/tools/build.py. Gear hidden when retracted. -->
<PropertyList>
  <path>%s.ac</path>
  <animation>
    <type>select</type>
    <object-name>landing_gear</object-name>%s
    <condition> <greater-than> <property>gear/gear[0]/position-norm</property> <value>0.05</value> </greater-than> </condition>
  </animation>
%s
</PropertyList>
""" % (spec["title"], spec["name"], "\n    <object-name>launchbar</object-name>" if spec.get("maritime") else "", anim_xml(spec) + cockpit_xml(spec) + probe_xml(spec)
   + (supersonic.model_xml(spec["name"]) if spec.get("supersonic") else ""))


def probe_xml(spec):
    """Retractable refuelling probe: stowed in its bay unless the pilot puts it out (Cosmic menu)."""
    r = spec.get("refuel")
    if not r or r["type"] != "probe": return ""
    return """
  <animation> <type>translate</type> <object-name>refuel_probe</object-name> <property>systems/refuel/probe-pos-norm</property>
    <factor>%.2f</factor> <offset-m>%.2f</offset-m> <axis> <x>1</x> <y>0</y> <z>0</z> </axis> </animation>
  <animation> <type>select</type> <object-name>refuel_probe</object-name>
    <condition> <greater-than> <property>systems/refuel/probe-pos-norm</property> <value>0.02</value> </greater-than> </condition> </animation>""" % (-r["stroke"], r["stroke"])


CARRIER_NAS = r'''# Carrier start and carrier demos (Cosmic Industries).
#
# Start: FlightGear trims a JSBSim jet on the deck while the carrier's deck is not yet in the ground cache, which
# leaves the jet nose-high on the catapult. Once the deck is there, trim again on the ground so the jet sits
# level on all three wheels.
#
# Demos, chosen with --prop:/sim/cosmic/demo=catapult|trap (fgfs-mga demo catapult|trap) or the Cosmic menu:
#   catapult  launch bar down, run up to full power on the holdback, shot, climb out hands-off to 1,500 ft
#   trap      automatic carrier landing in the jet's approach mode (like ACLS mode I): lands at 30% fuel,
#             leads the ship onto the angled deck, aims the hook between the 2 and 3 wires, full power at
#             touchdown as the Navy does, idle once the wire has the jet. A bolter goes around.
# Nimitz numbers come from the FlightGear model: wire 3 at 139.75 m aft of the ship's origin, wire 2 at 151.75 m,
# angled deck 7.7 deg to port (the line through the wire centres), deck 20.1 m above the origin.

var say = func(m) { setprop("/sim/messages/copilot", m); print("Cosmic carrier: ", m); };
var cp = "/ai/models/carrier";
var on_carrier = func { var c = getprop("/sim/presets/carrier"); return c != nil and c != ""; };
var setthr = func(v) { for (var i = 0; i < 4; i += 1) setprop("/controls/engines/engine[" ~ i ~ "]/throttle", v); };

var retrim = func {
    # A trim asked for while the deck is still loading fails and stops the flight model (0.25 s and 0.5 s after
    # start froze FlightGear; 2 s and 2.5 s worked). Look from 1.75 s on and trim once JSBSim's own main wheels
    # touch the deck, unless the jet is already level on all three wheels. Gives up after 10 s.
    var tries = 0;
    var t = maketimer(0.25, func {
        tries += 1;
        if (tries > 32) { t.stop(); return; }
        if (!getprop("/fdm/jsbsim/gear/unit[1]/WOW") or !getprop("/fdm/jsbsim/gear/unit[2]/WOW")) return;
        t.stop();
        var level = math.abs(getprop("/orientation/pitch-deg") or 0) < 3 and math.abs(getprop("/orientation/roll-deg") or 0) < 3;
        if (level and getprop("/fdm/jsbsim/gear/unit[0]/WOW")) return;
        setprop("/fdm/jsbsim/simulation/do_simple_trim", 2);
    });
    settimer(func t.start(), 1.75);
};

# ---- catapult demo ----
var climb = nil;
var climb_out = func {
    # hands-off climb-out after the shot: 8 deg flight path, wings level, gear and flaps up, 300 kt; hand back at 1,500 ft
    setprop("/fdm/jsbsim/ap/at-engage", 0); setprop("/fdm/jsbsim/ap/roll-cmd-deg", 0); setprop("/fdm/jsbsim/ap/glide-engage", 0);
    setprop("/fdm/jsbsim/ap/gamma-cmd-deg", 8); setprop("/fdm/jsbsim/ap/approach-engage", 1);
    # rotate briskly off the bow (8 deg/s, like a hands-off launch), then back to the gentle approach-mode rate
    setprop("/fdm/jsbsim/ap/q-max-rad_sec", 0.14); settimer(func setprop("/fdm/jsbsim/ap/q-max-rad_sec", 0.0698), 4);
    settimer(func setprop("/controls/gear/gear-down", 0), 3);
    settimer(func setprop("/controls/flight/flaps", 0), 6);
    climb = maketimer(0.5, func {
        # full power until about 280 kt, then hold about 300 kt in the climb, as a pilot would
        var ias = getprop("/velocities/airspeed-kt") or 0;
        setthr(math.max(0.3, math.min(1.0, 0.6 + 0.02 * (300 - ias))));
        if ((getprop("/position/altitude-agl-ft") or 0) < 1500) return;
        climb.stop(); setprop("/fdm/jsbsim/ap/approach-engage", 0); setprop("/fdm/jsbsim/ap/at-engage", 1);
        say(sprintf("1,500 ft, %.0f kt: you have the jet.", ias));
    });
    climb.start();
};
# The catapult crew sets each shot for the jet's weight, its thrust and the wind over the deck, so it leaves the
# bow at its end airspeed (rotation speed plus 15 kt), never more than a C-13-1 gives: 80,000 lb to 140 kt.
var set_shot = func {
    var ve = getprop("/fdm/jsbsim/systems/catapult/end-airspeed-kt") or 0; if (ve <= 0) return;
    var wod = math.max(0, getprop("/velocities/airspeed-kt") or 0);         # on the catapult, airspeed is the wind over the deck
    var w = getprop("/fdm/jsbsim/inertia/weight-lbs") or 0;
    var thrust = math.max(0, getprop("/fdm/jsbsim/forces/fbx-prop-lbs") or 0);
    var v = math.max(0, ve - wod) * 1.68781; var stroke = getprop("/fdm/jsbsim/systems/catapult/stroke-max-ft") or 309.73;
    var c13 = 80000 / 32.174 * (140 * 1.68781) * (140 * 1.68781) / (2 * stroke);
    var f = math.max(0, math.min(c13, w / 32.174 * v * v / (2 * stroke) - 0.9 * thrust));
    setprop("/fdm/jsbsim/systems/catapult/force-lbs", f);
    say(sprintf("Shot set for %.0f kt over the deck: %.0f kt end airspeed.", wod, ve));
};
setlistener("/controls/gear/catapult-launch-cmd", func(n) { if (n.getBoolValue() and on_carrier()) set_shot(); }, 0, 0);

var demo_catapult = func {
    if (!getprop("/fdm/jsbsim/gear/unit[0]/WOW")) { say("Catapult demo: start on a catapult (--parkpos=cat-1)."); return; }
    setprop("/controls/gear/brake-parking", 0); setprop("/controls/flight/flaps", 1);
    setprop("/controls/gear/launchbar", 1); say("Launch bar down, taking tension on the holdback.");
    settimer(func { setthr(1.0); say("Full power. Wipe out the controls."); }, 3);
    settimer(func { setprop("/controls/gear/catapult-launch-cmd", 1); say("Shoot!"); }, 10);   # engines and burner at full by now
    settimer(func { setprop("/controls/gear/catapult-launch-cmd", 0); setprop("/controls/gear/launchbar", 0); }, 10.5);
    # once all the wheels leave the deck after the shot, fly the climb-out (the launch bar's fired latch
    # resets when the bar comes up at 10.5 s, before the end of the stroke, so it can't be the trigger)
    var w = maketimer(0.05, func {
        if (getprop("/fdm/jsbsim/gear/unit[0]/WOW") or getprop("/fdm/jsbsim/gear/unit[1]/WOW") or getprop("/fdm/jsbsim/gear/unit[2]/WOW")) return;
        w.stop(); climb_out();
    });
    settimer(func w.start(), 10.2);
};

# ---- automatic carrier landing ----
var ad = -7.7;
var wires = [163.15, 151.75, 139.75, 127.9];
var demo_trap = func {
    if (getprop("/fdm/jsbsim/gear/unit[1]/WOW")) { say("Carrier landing: start in the air behind the ship (--carrier-position=FLOLS --in-air)."); return; }
    for (var i = 0; i < 8; i += 1) {
        # FlightGear copies /consumables into JSBSim's tanks, so set the fuel there
        var c = getprop("/consumables/fuel/tank[" ~ i ~ "]/level-lbs");
        if (c != nil) setprop("/consumables/fuel/tank[" ~ i ~ "]/level-lbs", c * 0.3);
    }
    setprop("/controls/gear/tailhook", 1); setprop("/controls/gear/gear-down", 1); setprop("/controls/flight/flaps", 1);
    setprop("/fdm/jsbsim/ap/at-engage", 1); setprop("/fdm/jsbsim/ap/approach-engage", 1);
    say("Hook down, gear down, flaps. Approach mode coupled; landing at 30% fuel.");
    var hookx = (getprop("/fdm/jsbsim/systems/hook/tailhook-offset-x-in") or 660) * 0.0254;
    var hookz = (getprop("/fdm/jsbsim/systems/hook/tailhook-offset-z-in") or -24) * 0.0254;
    var hookl = getprop("/fdm/jsbsim/systems/hook/tailhook-length-ft") or 7;
    var td = 0; var caught = 0; var t_td = 0; var bolter = 0;
    var fly = maketimer(0.05, func {
        var cl = geo.Coord.new().set_latlon(getprop(cp ~ "/position/latitude-deg"), getprop(cp ~ "/position/longitude-deg"));
        var ch = getprop(cp ~ "/orientation/true-heading-deg"); var lh = ch + ad;
        var deck = (getprop(cp ~ "/position/altitude-ft") or 0) + 20.1 * 3.28084;
        var aimw = geo.Coord.new(cl); aimw.apply_course_distance(ch + 180, 145.75); aimw.apply_course_distance(ch + 90, -4.0);
        var aim = geo.Coord.new(aimw); aim.apply_course_distance(lh, hookx);     # nose position when the hook is on the aim point
        var a = geo.aircraft_position();
        var dist = a.distance_to(aim); var brg = a.course_to(aim) - lh;
        while (brg > 180) brg -= 360; while (brg < -180) brg += 360;
        var D = dist * math.cos(brg * D2R); var e = dist * math.sin(brg * D2R);
        var vs = getprop(cp ~ "/velocities/speed-kts") or 0; var vg = math.max(60, getprop("/velocities/groundspeed-kt") or 140);
        var wow = getprop("/fdm/jsbsim/gear/unit[1]/WOW") or getprop("/fdm/jsbsim/gear/unit[2]/WOW") or getprop("/fdm/jsbsim/gear/unit[0]/WOW");
        var wire = getprop("/fdm/jsbsim/systems/hook/arrestor-wire-engaged-hook") or 0;
        var rel = (getprop("/velocities/groundspeed-kt") or 0) - vs;
        if (!td and wow) { td = 1; t_td = getprop("/sim/time/elapsed-sec"); setprop("/fdm/jsbsim/ap/approach-engage", 0); setprop("/fdm/jsbsim/ap/glide-engage", 0); setthr(1.0); }
        if (td) {
            if (wire > 0 and !caught) {
                caught = 1;
                var ca = cl.distance_to(a) * math.cos((cl.course_to(a) - ch) * D2R);
                var hx = -ca + hookx * math.cos(ad * D2R); var best = 0;
                for (var i = 1; i < 4; i += 1) if (math.abs(hx - wires[i]) < math.abs(hx - wires[best])) best = i;
                say(sprintf("Trap: %d-wire, engaged at %.0f kt over the deck.", best + 1, rel));
            }
            if (caught) { if (rel < 40) { setthr(0); setprop("/controls/gear/brake-parking", 1); setprop("/controls/gear/tailhook", 0); } return; }
            if (!bolter and !wow and getprop("/sim/time/elapsed-sec") - t_td > 1.5) {
                bolter = 1; say("Bolter! Full power, climbing away."); setprop("/controls/gear/tailhook", 1); climb_out();
            }
            return;
        }
        # the hook tip, not the nose, flies the glide slope down to the deck at the aim point
        # at the on-speed pitch, not the live pitch: a live pitch would feed back (nose up, target up, nose up more)
        var th = math.max(0, (getprop("/fdm/jsbsim/ap/alpha-cmd-deg") or 8) - 3.0) * D2R;
        var hb = (-hookz + hookx * math.sin(th)) * 3.28084 + 0.85 * hookl;
        var h = getprop("/position/altitude-ft"); var hdes = deck + hb + D * 3.28084 * math.tan(3.5 * D2R);
        # 3.5 deg to the deck, which steams away: a shallower path through the air
        var g0 = math.atan(math.tan(3.5 * D2R) * (vg - vs * math.cos(ad * D2R)) / vg) * R2D;
        setprop("/fdm/jsbsim/ap/gamma-cmd-deg", -g0);
        # the height loop runs in the flight controls: hand it the glide-slope height (in its own frame) and its rate
        setprop("/fdm/jsbsim/ap/glide-ref-ft", (getprop("/fdm/jsbsim/position/h-sl-ft") or h) + hdes - h);
        setprop("/fdm/jsbsim/ap/glide-rate-fps", -(vg - vs * math.cos(ad * D2R)) * 1.68781 * math.tan(3.5 * D2R));
        setprop("/fdm/jsbsim/ap/glide-ref-time-sec", getprop("/fdm/jsbsim/simulation/sim-time-sec") or 0);
        setprop("/fdm/jsbsim/ap/glide-engage", 1);
        setprop("/sim/cosmic/trap/range-m", D); setprop("/sim/cosmic/trap/glide-error-ft", hdes - h);
        var lead = math.asin(math.min(0.5, vs * math.sin(-ad * D2R) / vg)) * R2D;      # lead the ship like a duck hunter
        var tcmd = lh + lead + math.max(-8, math.min(8, e * 0.15));
        var trk = getprop("/orientation/track-deg") or getprop("/orientation/heading-deg");
        var te = tcmd - trk; while (te > 180) te -= 360; while (te < -180) te += 360;
        setprop("/fdm/jsbsim/ap/roll-cmd-deg", math.max(-20, math.min(20, te * 4.0)));
    });
    fly.start();
};

var demo = func(which) {
    if (!on_carrier()) { say("Carrier demos need a carrier start (fgfs-mga demo catapult|trap)."); return; }
    if (which == "catapult") demo_catapult(); elsif (which == "trap") demo_trap();
};

setlistener("/sim/signals/fdm-initialized", func(n) {
    if (!n.getBoolValue() or !on_carrier()) return;
    if (getprop("/sim/presets/onground")) retrim();
    var d = getprop("/sim/cosmic/demo") or "";
    if (d == "catapult") settimer(func demo("catapult"), 5);
    if (d == "trap") settimer(func demo("trap"), 1);
}, 0, 0);
'''


WALKER_DEMO_NAS = r'''# Walker demo (Cosmic Industries): --prop:/sim/cosmic/demo=walker (fgfs-mga demo walker). Five seconds after
# start the pilot climbs out in the Aquila jet helmet (when the Aquila walker is installed) and the view orbits.
setlistener("/sim/signals/fdm-initialized", func(n) {
    if (!n.getBoolValue() or (getprop("/sim/cosmic/demo") or "") != "walker") return;
    settimer(func {
        if (getprop("/sim/walker/outside") == nil) { setprop("/sim/messages/copilot", "Walker demo: the Aquila walker is not installed."); return; }
        if (!getprop("/sim/walker/outside")) setprop("/sim/walker/key-triggers/outside-toggle", !getprop("/sim/walker/key-triggers/outside-toggle"));
        settimer(func {
            var v = view.indexof("Walker Orbit View");
            if (v != nil and v >= 0) setprop("/sim/current-view/view-number", v);
            # stand back 6 m, eye at head height, aimed at the chest, so the whole pilot is in frame
            setprop("/sim/current-view/z-offset-m", 6.0); setprop("/sim/current-view/y-offset-m", 1.7);
            setprop("/sim/current-view/target-y-offset-m", 1.1);
            setprop("/sim/current-view/heading-offset-deg", 160); setprop("/sim/current-view/pitch-offset-deg", 0);
        }, 3);
    }, 5);
}, 0, 0);
'''


PROBE_NAS = r'''# Retractable refuelling probe (Cosmic Industries). Stowed at start; Cosmic > Refuel probe out/in
# moves it in 3 s. Refuelling (FlightGear's aar.nas) only works with the probe fully out.
setprop("/systems/refuel/probe-pos-norm", 0);
setprop("/systems/refuel/serviceable", 0);
setlistener("/controls/refuel/probe-cmd", func(n) {
    interpolate("/systems/refuel/probe-pos-norm", n.getBoolValue() ? 1 : 0, 3);
}, 0, 0);
setlistener("/systems/refuel/probe-pos-norm", func(n) {
    setprop("/systems/refuel/serviceable", n.getValue() > 0.98);
}, 0, 0);
'''


KEYS = [(67, "C", "Catapult launch (hold until the shuttle fires)", "/controls/gear/catapult-launch-cmd", "bool", True),
        (79, "O", "Arresting hook down", "/controls/gear/tailhook", "double", 1.0),
        (111, "o", "Arresting hook up", "/controls/gear/tailhook", "double", 0.0)]


def extras_xml(spec):
    """-set.xml additions: air-to-air refuelling (FlightGear's generic aar.nas, AI and multiplayer tankers)
    and, for carrier types, key bindings plus a property rule that feeds the controls to JSBSim."""
    out = ""
    r = spec.get("refuel")
    if r:
        out += """
  <systems>
    <refuel>
      <type>%s</type>
      <serviceable type="bool">%s</serviceable>
      <max-fuel-transfer-lbs-min type="double">%d</max-fuel-transfer-lbs-min>
    </refuel>
  </systems>""" % (r["type"], "true" if r["type"] == "boom" else "false", 6000 if r["type"] == "boom" else 2000)

    mods = []
    if r: mods.append("<aar> <file>Aircraft/Generic/aar.nas</file> </aar>")
    if r and r["type"] == "probe": mods.append("<cosmic_probe> <file>Aircraft/%s/Nasal/refuel-probe.nas</file> </cosmic_probe>" % spec["folder"])
    if spec.get("cockpit"): mods.append("<cosmic_displays> <file>Aircraft/%s/Nasal/cockpit-displays.nas</file> </cosmic_displays>" % spec["folder"])
    mods.append("<cosmic_neon> <file>Aircraft/%s/Nasal/neon-ui.nas</file> </cosmic_neon>" % spec["folder"])
    if spec.get("supersonic"): mods.append("<cosmic_supersonic> <file>Aircraft/%s/Nasal/supersonic.nas</file> </cosmic_supersonic>" % spec["folder"])
    if spec.get("maritime"): mods.append("<cosmic_carrier> <file>Aircraft/%s/Nasal/carrier-start.nas</file> </cosmic_carrier>" % spec["folder"])
    if spec.get("cockpit"): mods.append("<cosmic_walker_demo> <file>Aircraft/%s/Nasal/walker-demo.nas</file> </cosmic_walker_demo>" % spec["folder"])
    if mods: out += "\n  <nasal> %s </nasal>" % " ".join(mods)
    if spec.get("maritime"):
        keys = []
        for n, name, desc, prop, typ, val in KEYS:
            up = ""
            if name == "C":
                up = "<mod-up> <binding> <command>property-assign</command> <property>%s</property> <value type=\"bool\">false</value> </binding> </mod-up>" % prop
            keys.append("""      <key n="%d"> <name>%s</name> <desc>%s</desc>
        <binding> <command>property-assign</command> <property>%s</property> <value type="%s">%s</value> </binding> %s
      </key>""" % (n, name, desc, prop, typ, str(val).lower() if typ == "bool" else val, up))
        keys.append("""      <key n="76"> <name>L</name> <desc>Launch bar down/up</desc>
        <binding> <command>property-toggle</command> <property>/controls/gear/launchbar</property> </binding>
      </key>""")
        out += """
  <input>
    <keyboard>
%s
    </keyboard>
  </input>
  <!-- Carrier keys: L launch bar down/up, C catapult (hold), O/o hook down/up. -->""" % "\n".join(keys)
    return out


def maritime_rules_xml(spec):
    pairs = [("/controls/gear/tailhook", "/fdm/jsbsim/systems/hook/tailhook-cmd-norm"),
             ("/controls/gear/launchbar", "/fdm/jsbsim/systems/launchbar/cmd-norm"),
             ("/controls/gear/catapult-launch-cmd", "/fdm/jsbsim/systems/catapult/cmd"),
             ("/fdm/jsbsim/systems/hook/tailhook-pos-norm", "/gear/tailhook/position-norm"),
             ("/fdm/jsbsim/systems/launchbar/pos-norm", "/gear/launchbar/position-norm")]
    f = "\n".join("""  <filter> <name>%s</name> <type>gain</type> <gain>1</gain> <input>%s</input> <output>%s</output> </filter>""" % (b.split("/")[-2] + "-" + b.split("/")[-1], a, b) for a, b in pairs)
    return '<?xml version="1.0"?>\n<!-- Carrier controls to JSBSim (Cosmic Industries). -->\n<PropertyList>\n%s\n</PropertyList>\n' % f


# Aircraft selector (FlightGear launcher): one paragraph each, what the real aircraft is and what this model has.
SELECTOR = {
    "b21": ("Northrop Grumman's stealth bomber for the US Air Force, which first flew in November 2023. Flying-wing concept "
            "model from public figures, two non-afterburning engines, boom refuelling receptacle.",
            "bomber jet military stealth twin-engine flying-wing retractable-gear tricycle"),
    "rq180": ("A long-endurance stealth reconnaissance drone reported to be flying for the US Air Force; almost nothing about it "
              "is public, so this flying-wing model is an informed guess.",
              "uav jet military stealth reconnaissance twin-engine flying-wing retractable-gear tricycle"),
    "f47": ("Boeing's sixth-generation fighter for the US Air Force (NGAD), awarded in March 2025. Concept model with fly-by-wire, "
            "afterburners, a full cockpit with helmet display, and boom refuelling.",
            "fighter jet military stealth supersonic twin-engine afterburner retractable-gear tricycle"),
    "sr72": ("Lockheed Martin Skunk Works' proposed Mach 6 reconnaissance aircraft. Concept model with turbine engines for takeoff "
             "and a scramjet that takes over above Mach 2.5.",
             "jet military reconnaissance hypersonic supersonic scramjet afterburner retractable-gear tricycle"),
    "fury": ("Anduril's Collaborative Combat Aircraft for the US Air Force. Small uncrewed jet with one FJ44-class engine; this "
             "concept model adds carrier gear (catapult launch, arrested landing) and a refuelling probe.",
             "uav jet military single-engine carrier retractable-gear tricycle"),
    "yfq42": ("General Atomics' Collaborative Combat Aircraft for the US Air Force. Uncrewed jet; this concept model adds carrier "
              "gear (catapult launch, arrested landing) and a refuelling probe.",
              "uav jet military single-engine carrier retractable-gear tricycle"),
    "faxx": ("The US Navy's sixth-generation carrier fighter. Concept model with fly-by-wire, afterburners, a full cockpit with "
             "helmet display, carrier gear on Nimitz-class specs, an automatic carrier landing and a refuelling probe.",
             "fighter jet military stealth supersonic twin-engine afterburner carrier retractable-gear tricycle"),
    "x59": ("NASA and Lockheed Martin's quiet supersonic X-plane, built to turn the sonic boom into a soft thump. Long thin nose, "
            "one F414 with afterburner. The real jet has no forward window; its pilot sees ahead through a camera system.",
            "experimental jet supersonic single-engine afterburner nasa retractable-gear tricycle"),
    "vectis": ("Lockheed Martin Skunk Works' Collaborative Combat Aircraft concept, shown in 2025. Concept model with carrier "
               "gear (catapult launch, arrested landing) and a refuelling probe.",
               "uav jet military stealth single-engine carrier retractable-gear tricycle"),
    "x57": ("NASA's all-electric X-plane, built from a Tecnam P2006T with two wingtip cruise motors. Concept model of the final "
            "Mod IV layout, with electric motors and batteries.",
            "experimental electric twin-engine nasa propeller retractable-gear tricycle"),
    "x66": ("Boeing and NASA's Transonic Truss-Braced Wing demonstrator, a long thin wing held up by a strut to burn less fuel. "
            "Concept model with two high-bypass turbofans.",
            "experimental jet airliner twin-engine nasa retractable-gear tricycle"),
}


def selector_xml(spec):
    long_desc, tags = SELECTOR.get(spec["name"], ("", ""))
    o = ["    <thumbnail>thumbnail.jpg</thumbnail>"]
    if long_desc: o.append("    <long-description>%s Every number the makers have not published is an estimate (see README.md).</long-description>" % long_desc)
    if tags: o.append("    <tags>%s</tags>" % "".join("<tag>%s</tag>" % t for t in tags.split()))
    o.append("    <rating> <FDM type=\"int\">3</FDM> <systems type=\"int\">2</systems> <cockpit type=\"int\">%d</cockpit> <model type=\"int\">2</model> </rating>"
             % (2 if spec.get("cockpit") else 1))
    return "\n".join(o)


def write_thumbnail(d):
    """The launcher's 171 x 128 thumbnail, cut from the middle of the splash picture."""
    from PIL import Image
    im = Image.open(os.path.join(d, "splash.png")).convert("RGB")
    w, h = im.size; tw = int(h * 4 / 3)
    im = im.crop(((w - tw) // 2, 0, (w - tw) // 2 + tw, h)).resize((171, 128), Image.LANCZOS)
    im.save(os.path.join(d, "thumbnail.jpg"), quality=90)


def sound_xml(spec):
    """Engine sound from FlightGear's own sound files, per engine, driven by the engine's own N1 and N2 so it
    spools up and down with the engine: turbine whine on N2, fan on N1, jet roar rising with N1 (quieter in the
    cockpit), a burner rumble that follows the afterburner's light-off, and wind noise with airspeed."""
    defs = {d["name"]: d for d in spec.get("engine_defs", [])}
    fx = []
    quiet = "<not> <property>/sim/cosmic/sonic/silent</property> </not>" if spec.get("supersonic") else ""
    def entry(name, wav, cond, vols, pitch, mode="looped"):
        if quiet and mode == "looped":   # ahead of the Mach cone, an outside listener hears nothing yet
            cond = ("<and> %s %s </and>" % (cond, quiet)) if cond else quiet
        c = ("    <condition> %s </condition>\n" % cond) if cond else ""
        v = "".join("    <volume> %s </volume>\n" % x for x in vols)
        return ("   <engine>\n    <name>%s</name> <mode>%s</mode> <path>Sounds/%s</path>\n%s%s    <pitch> %s </pitch>\n   </engine>\n"
                % (name, mode, wav, c, v, pitch))
    inside = "<property>/sim/current-view/internal</property> <factor>-0.55</factor> <offset>1</offset>"
    for i, e in enumerate(spec["engines"]):
        d = defs.get(e[0], {}); n1 = "/engines/engine[%d]/n1" % i; n2 = "/engines/engine[%d]/n2" % i
        if d.get("kind") == "eprop":   # electric motor: a high, clean whine with power, no roar
            fx.append(entry("motor-%d" % i, "whine.wav", "<greater-than> <property>%s</property> <value>1</value> </greater-than>" % n2,
                            ["<property>%s</property> <factor>0.004</factor> <max>0.4</max>" % n2],
                            "<property>%s</property> <factor>0.010</factor> <offset>0.8</offset>" % n2))
            continue
        if d.get("kind") == "scram":   # no turbine: the scramjet only roars when it makes thrust
            fx.append(entry("scram-%d" % i, "rumble.wav", "<greater-than> <property>/engines/engine[%d]/thrust_lb</property> <value>100</value> </greater-than>" % i,
                            ["<property>/engines/engine[%d]/thrust_lb</property> <factor>0.00004</factor> <max>1</max>" % i, inside],
                            "<value>0.7</value>"))
            continue
        on = "<greater-than> <property>%s</property> <value>5</value> </greater-than>" % n2
        fx.append(entry("whine-%d" % i, "whine.wav", on, ["<property>%s</property> <factor>0.006</factor> <max>0.6</max>" % n2],
                        "<property>%s</property> <factor>0.009</factor> <offset>0.4</offset>" % n2))
        fx.append(entry("fan-%d" % i, "turbojet_fan.wav", on, ["<property>%s</property> <factor>0.008</factor> <max>0.8</max>" % n1],
                        "<property>%s</property> <factor>0.006</factor> <offset>0.6</offset>" % n1))
        fx.append(entry("roar-%d" % i, "jet.wav", "<greater-than> <property>%s</property> <value>20</value> </greater-than>" % n1,
                        ["<property>%s</property> <factor>0.012</factor> <offset>-0.3</offset> <min>0</min> <max>1</max>" % n1, inside],
                        "<property>%s</property> <factor>0.003</factor> <offset>0.8</offset>" % n1))
        if d.get("max"):
            fx.append(entry("burner-%d" % i, "rumble.wav", "<greater-than> <property>/fdm/jsbsim/fcs/burner-pos-%d</property> <value>0.02</value> </greater-than>" % i,
                            ["<property>/fdm/jsbsim/fcs/burner-pos-%d</property> <factor>1.0</factor> <max>1</max>" % i, inside],
                            "<property>/fdm/jsbsim/fcs/burner-pos-%d</property> <factor>0.2</factor> <offset>0.8</offset>" % i))
    fx.append(entry("wind", "wind.wav", "<greater-than> <property>/velocities/airspeed-kt</property> <value>40</value> </greater-than>",
                    ["<property>/velocities/airspeed-kt</property> <factor>0.0015</factor> <max>0.5</max>"],
                    "<property>/velocities/airspeed-kt</property> <factor>0.0025</factor> <offset>0.6</offset>"))
    if spec.get("supersonic"):     # heard only outside, when the Mach cone sweeps over the viewer
        fx.append(entry("sonic-boom", "boom.wav", "<property>/sim/cosmic/sonic/boom</property>",
                        ["<property>/sim/cosmic/sonic/boom-vol</property>"], "<value>1</value>", mode="once")
                  .replace("<path>Sounds/boom.wav</path>", "<path>Aircraft/%s/Sounds/boom.wav</path>" % spec["folder"]))
    return ('<?xml version="1.0"?>\n<!-- %s engine sound (Cosmic Industries): FlightGear\'s own sound files, driven by each engine\'s N1/N2. -->\n'
            '<PropertyList>\n <fx>\n%s </fx>\n</PropertyList>\n' % (spec["title"], "".join(fx)))


def outside_views_xml(spec):
    """Outside views look at the centre of gravity, not the model origin at the nose; otherwise a 20 to 32 m
    jet puts the chase camera over its own spine with the tail and exhaust out of frame (seen Dec 10)."""
    return "".join("""
    <view n="%d"> <config> <target-z-offset-m archive="y" type="double">%.1f</target-z-offset-m> </config> </view>"""
                   % (n, spec["cg"][0]) for n in (1, 2, 3, 4, 5, 6))


def set_xml(spec):
    ex, ey, ez = spec["eye"]
    engines = "\n".join('      <engine n="%d"> <running>true</running> </engine>' % i for i in range(len(spec["engines"])))
    return """<?xml version="1.0"?>
<!-- %s: Cosmic Industries concept model (Dec 2026). See README.md for every number's source. -->
<PropertyList>
  <sim>
    <description>%s</description>
    <author>Cosmic Industries</author>
    <status>concept</status>
    <aircraft-version>0.1</aircraft-version>
    <flight-model>jsb</flight-model>
    <aero>%s</aero>
    <startup> <splash-texture>Aircraft/%s/splash.png</splash-texture> </startup>
    <sound> <path>Aircraft/%s/Sounds/engines-sound.xml</path> </sound>
%s
    <previews>
      <preview> <type>exterior</type> <splash type="bool">true</splash> <path>splash.png</path> </preview>
    </previews>
    <model> <path>Aircraft/%s/Models/%s.xml</path> </model>
    <view n="0">%s
      <internal archive="y">true</internal>
      <config>
        <x-offset-m archive="y">%.2f</x-offset-m>
        <y-offset-m archive="y">%.2f</y-offset-m>
        <z-offset-m archive="y">%.2f</z-offset-m>
        <pitch-offset-deg>%d</pitch-offset-deg>%s
      </config>
    </view>%s%s%s%s
  </sim>
  <controls>
    <gear> <brake-parking>1</brake-parking> </gear>
  </controls>
  <engines>
%s
  </engines>%s%s
</PropertyList>
""" % (spec["title"], spec["title"], spec["name"], spec["folder"], spec["folder"], selector_xml(spec), spec["folder"], spec["name"],
       ("\n      <name>%s</name>" % spec["view_name"]) if spec.get("view_name") else "", ey, ez, ex,
       spec["cockpit"]["view"][0] if spec.get("cockpit") else -8,
       ("\n        <default-field-of-view-deg type=\"double\">%d</default-field-of-view-deg>" % spec["cockpit"]["view"][1]) if spec.get("cockpit") else "",
       ("\n    <hud> <path n=\"1\">Huds/default.xml</path> <visibility n=\"1\">true</visibility> </hud>" if (spec["name"] in HUD_TYPES and spec["name"] not in cockpitlib.HMD) or spec.get("hud") else ""),
       outside_views_xml(spec),
       neonui.style_xml(),
       ("\n    <systems> <property-rule n=\"100\"> <name>maritime-controls</name> <path>Aircraft/%s/Systems/maritime-controls.xml</path> </property-rule> </systems>" % spec["folder"]) if spec.get("maritime") else "",
       engines,
       "\n  <fdm> <jsbsim> <propulsion> <refuel type=\"bool\">true</refuel> </propulsion> </jsbsim> </fdm>" if spec.get("electric") else "",
       extras_xml(spec))


def build(outdir, name):
    spec, objs = BUILDERS[name]()
    # Concept top-speed references are approximate public comparators. Require
    # a two-sided band rather than the old one-sided "at least" check. This is
    # a model-comparison tolerance, not a manufacturer uncertainty interval.
    spec.setdefault("top_tolerance_mach", 0.05)
    if os.environ.get("COSMIC_FITOUT", "1") == "1":   # refuel ports + carrier gear (set COSMIC_FITOUT=0 for the Dec 9 models)
        fit_out(name, spec, objs)
    if os.environ.get("COSMIC_COCKPIT", "1") == "1":
        cockpit(name, spec, objs)
    if os.environ.get("COSMIC_SUPERSONIC", "1") == "1":   # plumes, shock diamonds, SR-72 heat glow (Dec 10)
        objs = objs + supersonic.objs(name); spec["supersonic"] = name in supersonic.JETS
    d = os.path.join(outdir, spec["folder"])
    os.makedirs(os.path.join(d, "Models"), exist_ok=True); os.makedirs(os.path.join(d, "Engines"), exist_ok=True)
    write_ac(os.path.join(d, "Models", spec["name"] + ".ac"), objs)
    open(os.path.join(d, "Models", spec["name"] + ".xml"), "w").write(model_xml(spec))
    open(os.path.join(d, spec["name"] + ".xml"), "w").write(fdmgen.fdm_xml(spec))
    for e in spec["engine_defs"]:
        open(os.path.join(d, "Engines", e["name"] + ".xml"), "w").write(fdmgen.engine_xml(e))
    for pr in spec.get("props", []):
        open(os.path.join(d, "Engines", pr["name"] + ".xml"), "w").write(fdmgen.prop_xml(pr))
    open(os.path.join(d, "Engines", "direct.xml"), "w").write(
        '<?xml version="1.0"?>\n<direct name="Direct"> </direct>\n')
    os.makedirs(os.path.join(d, "Sounds"), exist_ok=True)
    open(os.path.join(d, "Sounds", "engines-sound.xml"), "w").write(sound_xml(spec))
    if spec.get("supersonic"):
        supersonic.write_wav(os.path.join(d, "Sounds", "boom.wav"), name)
    if os.path.exists(os.path.join(d, "splash.png")): write_thumbnail(d)
    sx = set_xml(spec)
    items = []                                             # Cosmic menu, inside the existing <sim>
    if spec.get("refuel", {}).get("type") == "probe":
        items.append('      <item> <label>Refuel probe out/in</label> <binding> <command>property-toggle</command> <property>/controls/refuel/probe-cmd</property> </binding> </item>')
        sx = sx.replace("  <controls>\n", "  <controls>\n    <refuel> <probe-cmd type=\"bool\">false</probe-cmd> </refuel>\n", 1)
    if spec.get("maritime"):
        items.append('      <item> <label>Carrier: catapult launch (on a catapult)</label> <binding> <command>nasal</command> <script>cosmic_carrier.demo("catapult");</script> </binding> </item>')
        items.append('      <item> <label>Carrier: automatic landing (behind the ship)</label> <binding> <command>nasal</command> <script>cosmic_carrier.demo("trap");</script> </binding> </item>')
    if items:
        sx = sx.replace("  </sim>\n", """    <menubar> <default> <menu n="91"> <label>Cosmic</label> <enabled type="bool">true</enabled>
%s
    </menu> </default> </menubar>
  </sim>\n""" % "\n".join(items), 1)
    open(os.path.join(d, spec["name"] + "-set.xml"), "w").write(sx)
    os.makedirs(os.path.join(d, "Nasal"), exist_ok=True)
    open(os.path.join(d, "Nasal", "neon-ui.nas"), "w").write(neonui.nasal())
    if spec.get("supersonic"):
        open(os.path.join(d, "Nasal", "supersonic.nas"), "w").write(supersonic.nasal(name))
    if spec.get("refuel", {}).get("type") == "probe":
        open(os.path.join(d, "Nasal", "refuel-probe.nas"), "w").write(PROBE_NAS)
    if spec.get("maritime"):
        open(os.path.join(d, "Nasal", "carrier-start.nas"), "w").write(CARRIER_NAS)
    if spec.get("cockpit"):
        open(os.path.join(d, "Nasal", "walker-demo.nas"), "w").write(WALKER_DEMO_NAS)
    c = spec.get("cockpit")
    if c:
        for fn, im in c["tex"].items():
            im.save(os.path.join(d, "Models", fn), optimize=True)
        os.makedirs(os.path.join(d, "Nasal"), exist_ok=True)
        open(os.path.join(d, "Nasal", "cockpit-displays.nas"), "w").write(cockpitlib.nasal(spec))
    if spec.get("maritime"):
        os.makedirs(os.path.join(d, "Systems"), exist_ok=True)
        open(os.path.join(d, "Systems", "maritime-controls.xml"), "w").write(maritime_rules_xml(spec))
    tris = sum(max(len(ix) - 2, 0) for o in objs for _, _, ix in o.f)
    info = dict(S_m2=round(spec["S_m2"], 1), S_ft2=round(spec["S_m2"] * 10.7639, 0), mac_m=round(spec["mac_m"], 2),
                cg_x=round(spec["cg"][0], 2), triangles=tris,
                gear=[(n, [round(c, 2) for c in p]) for n, p, *_ in spec["gear"]["wheels"]],
                structure=[(n, [round(c, 2) for c in p]) for n, p in spec["gear"]["structure"]])
    json.dump(dict(info=info, spec={k: (v if k != "cockpit" else {a: b_ for a, b_ in v.items() if a != "tex"}) for k, v in spec.items() if k not in ("gear",)}), open(os.path.join(d, "build-info.json"), "w"),
              indent=1, default=str)
    import pickle
    sp = dict(spec)
    if sp.get("cockpit"): sp["cockpit"] = {k: v for k, v in sp["cockpit"].items() if k != "tex"}
    pickle.dump((sp, objs), open(os.path.join(d, ".mesh.pkl"), "wb"))
    return spec, objs, info


if __name__ == "__main__":
    out = sys.argv[1]
    for n in (sys.argv[2:] or list(BUILDERS)):
        s, o, i = build(out, n)
        print(n, json.dumps(i))
