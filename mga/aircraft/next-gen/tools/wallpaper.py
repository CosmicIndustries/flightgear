#!/usr/bin/env python3
"""Blueprint wallpapers (1920x1080): plan, side and front views with dimensions, plus the
ground-attitude (scrape) test, one sheet per aircraft, and a fleet lineup to one scale.
Usage: wallpaper.py ROOT OUTDIR [names]      (names from DIRS, plus f22)"""
import glob, json, math, os, pickle, re, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection, LineCollection
from matplotlib.patches import Arc, Polygon

ROOT, OUT = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.environ.get("WP_RES", os.path.join(os.path.dirname(HERE), "results"))
F22 = os.environ.get("WP_F22", os.path.join(os.path.dirname(os.path.dirname(HERE)), "f22-test"))
DIRS = dict(b21="Cosmic-B21", rq180="Cosmic-RQ180", f47="Cosmic-F47", sr72="Cosmic-SR72", fury="Cosmic-YFQ44",
            yfq42="Cosmic-YFQ42", faxx="Cosmic-FAXX", x59="Cosmic-X59", vectis="Cosmic-Vectis", x57="Cosmic-X57", x66="Cosmic-X66")
ORDER = ["f22", "b21", "rq180", "f47", "sr72", "faxx", "fury", "yfq42", "vectis", "x59", "x57", "x66"]
NAMES = sys.argv[3].split(",") if len(sys.argv) > 3 else ORDER
SHORT = dict(f22="F-22 RAPTOR", b21="B-21 RAIDER", rq180="RQ-180", f47="F-47", sr72="SR-72", faxx="F/A-XX",
             fury="YFQ-44A FURY", yfq42="YFQ-42A", vectis="VECTIS", x59="X-59 QUESST", x57="X-57 MAXWELL", x66="X-66A")
MAKER = dict(f22="Lockheed Martin", b21="Northrop Grumman", rq180="Northrop Grumman", f47="Boeing", sr72="Lockheed Martin Skunk Works",
             faxx="Boeing", fury="Anduril", yfq42="General Atomics", vectis="Lockheed Martin Skunk Works", x59="NASA / Lockheed Martin Skunk Works",
             x57="NASA", x66="NASA / Boeing")
ROLE = dict(f22="air dominance fighter", b21="stealth strategic bomber", rq180="stealth high-altitude ISR drone", f47="sixth-generation fighter",
            sr72="hypersonic reconnaissance concept", faxx="carrier sixth-generation fighter", fury="collaborative combat aircraft",
            yfq42="collaborative combat aircraft", vectis="collaborative combat aircraft", x59="low-boom supersonic X-plane",
            x57="all-electric X-plane", x66="truss-braced wing X-plane")
FRIENDLY = {"wing": "wing trailing edge", "nozzles": "engine nozzles", "nozzle": "engine nozzle", "fuselage": "aft fuselage",
            "t_tail": "T-tail", "tail": "tail cone", "stabilators": "stabilators", "elevon_out_L": "outer elevon", "exhaust": "exhaust",
            "arresting_hook": "stowed hook"}

BG0, BG1 = "#04101f", "#0f2d55"
CY, DIM, AMB, RED, WH = "#9fe6ff", "#5b9fd1", "#ffb347", "#ff6464", "#e9f6ff"
MONO = "DejaVu Sans Mono"
W, H = 1920, 1080


def ft(m):
    f = m * 3.28084; a = int(f); i = int(round((f - a) * 12))
    if i == 12: a, i = a + 1, 0
    return "%d ft %d in" % (a, i)


# ---------- data ----------
def load(name):
    """Return dict with tris {view: [poly]}, gear tris, dims, ground-test data, text."""
    if name == "f22":
        return load_f22()
    spec, objs = pickle.load(open(os.path.join(ROOT, DIRS[name], ".mesh.pkl"), "rb"))
    body = [o for o in objs if o.name != "landing_gear"]; gear = [o for o in objs if o.name == "landing_gear"]
    def polys(os_, i, j):
        return [[(o.v[k][i], o.v[k][j]) for k in ix] for o in os_ for _, m, ix in o.f]
    allv = [v for o in body if o.name not in ("refuel_probe", "launchbar") for v in o.v]   # length without the probe
    zg = spec["z_ground"]
    xs = [v[0] for v in allv]; ys = [v[1] for v in allv]; zs = [v[2] for v in allv]
    main = spec["gear"]["wheels"][1][1]
    track = 2 * abs(main[1])
    # ground test, as tools/ground.py: angle at which each part first comes down
    first = {}
    for o in body:
        angs = [math.degrees(math.atan2(z - zg, x - main[0])) for x, y, z in o.v if x > main[0] + 0.05]
        if angs:
            a = min(angs); k = int(np.argmin(angs)); pts = [v for v in o.v if v[0] > main[0] + 0.05]
            first[o.name] = (a, pts[k])
    part, (ang, tp) = min(first.items(), key=lambda kv: kv[1][0])
    side_all = polys(objs, 0, 2)
    tests = json.load(open(os.path.join(RES, "tests.json"))).get(name, "") if os.path.exists(os.path.join(RES, "tests.json")) else ""
    f = os.path.join(RES, "%s-flight-tests.txt" % name)
    if os.path.exists(f):
        t = open(f).read(); n = len(re.findall(r"\bPASS\b", t)) - (1 if "ALL PASS" in t else 0)
        fl = len(re.findall(r"\bFAIL\b", t)); tests = "%d of %d pass" % (n, n + fl)
    eng = engines_text(spec)
    return dict(name=name, plan=polys(body, 1, 0), plan_gear=polys(gear, 1, 0), side=polys(body, 0, 2), side_gear=polys(gear, 0, 2),
                front=polys(body, 1, 2), front_gear=polys(gear, 1, 2), side_all=side_all, side_body_n=len(polys(body, 0, 2)),
                length=max(xs) - min(xs), span=max(ys) - min(ys), height=max(zs) - zg, xmin=min(xs), xmax=max(xs),
                zg=zg, pivot=(main[0], zg), track=track, part=part, ang=ang, tp=(tp[0], tp[2]), tests=tests, eng=eng,
                spec_len=spec["length_m"], spec_span=spec["b_m"], kind="mesh",
                tris=sum(len(o.f) for o in objs))


def engines_text(spec):
    cnt = {}
    for e in spec["engines"]: cnt[e[0]] = cnt.get(e[0], 0) + 1
    out = []
    for d in spec["engine_defs"]:
        n = cnt.get(d["name"], 1)
        if d["kind"] == "eprop": out.append("%d x %d kW electric cruise motors" % (n, d["watts"] / 1000))
        elif d["kind"] == "scram": out.append("%d x scramjet (%s lbf)" % (n, format(d["mil"], ",")))
        elif d["kind"] == "tbcc": out.append("%d x turbine, %s lbf with burner" % (n, format(d["max"], ",")))
        elif "max" in d: out.append("%d x %s lbf with burner" % (n, format(d["max"], ",")))
        else: out.append("%d x %s lbf turbofan" % (n, format(d["mil"], ",")))
    return " + ".join(out)


def load_f22():
    """F-22: FGAddon mesh. Side = per-part hulls (f22_hulls.json). Plan and front were traced from
    outline data measured on the board from the same .ac (envelopes per station), see notes."""
    d = json.load(open(os.path.join(F22, "f22_hulls.json")))["hulls"]
    side = [[tuple(p) for p in v] for k, v in d.items()]
    # half planform (x aft, y right), traced: vertex envelope forward of the wing tip, part-hull envelope aft
    half = [(-9.46, 0), (-9.0, 0.29), (-8.5, 0.43), (-7.8, 0.62), (-7.3, 0.73), (-6.4, 0.84), (-5.2, 0.87), (-4.7, 0.95),
            (-4.3, 1.4), (-4.0, 1.84), (-1.2, 1.92), (3.31, 6.78), (4.41, 6.78), (6.94, 3.9), (7.57, 4.24), (7.88, 4.43),
            (8.83, 4.43), (9.14, 3.84), (9.46, 2.8), (9.46, 0.6), (9.0, 0.0)]
    plan = [[(y, x) for x, y in half] + [(-y, x) for x, y in reversed(half)]]
    fr = [[-6.78, -0.68, -0.61], [-5.97, -0.7, -0.57], [-4.61, -0.71, -0.47], [-3.39, -1.29, 0.0], [-3.05, -1.36, 2.57],
          [-2.71, -1.42, 2.01], [-2.37, -1.48, 1.46], [-2.03, -1.54, 0.9], [-1.7, -1.6, 0.35], [-1.36, -1.7, 0.37],
          [-1.02, -1.7, 0.43], [-0.68, -1.7, 0.49], [-0.34, -1.7, 0.6], [0.0, -1.7, 0.83]]
    fr = fr + [[-a, b, c] for a, b, c in reversed(fr[:-1])]
    front = [[(y, hi) for y, lo, hi in fr] + [(y, lo) for y, lo, hi in reversed(fr)]]
    zg = -2.58
    gear_front = [[(-1.9, zg), (-1.5, zg), (-1.5, -1.6), (-1.9, -1.6)], [(1.5, zg), (1.9, zg), (1.9, -1.6), (1.5, -1.6)],
                  [(-0.12, zg), (0.12, zg), (0.12, -1.7), (-0.12, -1.7)]]
    gear_names = {"nosewheel", "left-main-wheel", "left-gear-strut", "nosegear-strut", "left-main-door-down", "left-nosegear-door"}
    sideb = [[tuple(p) for p in v] for k, v in d.items() if k not in gear_names]
    sideg = [[tuple(p) for p in v] for k, v in d.items() if k in gear_names]
    px, pz = 2.29, -2.58
    first = {}
    for k, v in d.items():
        if k in gear_names: continue
        for x, z in v:
            if x > px + 0.05:
                a = math.degrees(math.atan2(z - pz, x - px))
                if k not in first or a < first[k][0]: first[k] = (a, (x, z))
    part, (ang, tp) = min(first.items(), key=lambda kv: kv[1][0])
    return dict(name="f22", plan=plan, plan_gear=[], side=sideb, side_gear=sideg, front=front, front_gear=gear_front,
                side_all=side, side_body_n=len(sideb), length=18.92, span=13.56, height=0.0 + max(p[1] for v in d.values() for p in v) - zg,
                xmin=-9.46, xmax=9.46, zg=zg, pivot=(px, pz), track=3.4, part=part.replace("left-", ""), ang=ang, tp=tp,
                tests="11 of 11 pass with the new flight model", eng="2 x 35,000 lbf F119 with burner", spec_len=18.92, spec_span=13.56,
                kind="hull", tris=30000)


# ---------- drawing helpers ----------
def background(ax):
    yy, xx = np.mgrid[0:H:4, 0:W:4]
    r = np.sqrt(((xx - W * 0.42) / W) ** 2 + ((yy - H * 0.55) / H) ** 2)
    t = np.clip(r / 0.75, 0, 1)
    c0 = np.array(matplotlib.colors.to_rgb(BG1)); c1 = np.array(matplotlib.colors.to_rgb(BG0))
    img = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    ax.imshow(img, extent=(0, W, 0, H), origin="lower", zorder=0, interpolation="bilinear")
    segs = [((x, 0), (x, H)) for x in range(0, W + 1, 24)] + [((0, y), (W, y)) for y in range(0, H + 1, 24)]
    ax.add_collection(LineCollection(segs, colors=CY, linewidths=0.4, alpha=0.05, zorder=1))
    segs = [((x, 0), (x, H)) for x in range(0, W + 1, 120)] + [((0, y), (W, y)) for y in range(0, H + 1, 120)]
    ax.add_collection(LineCollection(segs, colors=CY, linewidths=0.6, alpha=0.10, zorder=1))
    ax.add_patch(matplotlib.patches.Rectangle((18, 18), W - 36, H - 36, fill=False, ec=CY, lw=1.2, alpha=0.5, zorder=2))
    ax.add_patch(matplotlib.patches.Rectangle((26, 26), W - 52, H - 52, fill=False, ec=CY, lw=0.5, alpha=0.3, zorder=2))


def wire(ax, polys, fn, kind, color=CY, lw=0.35, alpha_e=0.45, alpha_f=0.05, z=5):
    P = [[fn(p) for p in poly] for poly in polys]
    if kind == "hull":
        ax.add_collection(PolyCollection(P, facecolors=(*matplotlib.colors.to_rgb(color), 0.10), edgecolors=(*matplotlib.colors.to_rgb(color), 0.9),
                                         linewidths=0.8, zorder=z))
    else:
        ax.add_collection(PolyCollection(P, facecolors=(*matplotlib.colors.to_rgb(color), alpha_f),
                                         edgecolors=(*matplotlib.colors.to_rgb(color), alpha_e), linewidths=lw, zorder=z))


def dim(ax, p0, p1, text, off, vertical=False, size=13, color=WH):
    """Dimension line with extension lines; off = offset (px) perpendicular to the measured span."""
    (x0, y0), (x1, y1) = p0, p1
    if vertical:
        xa = x0 + off
        ax.plot([x0, xa + np.sign(off) * 8], [y0, y0], color=CY, lw=0.7, alpha=0.6, zorder=8)
        ax.plot([x1, xa + np.sign(off) * 8], [y1, y1], color=CY, lw=0.7, alpha=0.6, zorder=8)
        ax.annotate("", (xa, y0), (xa, y1), arrowprops=dict(arrowstyle="<|-|>", color=CY, lw=1.1, mutation_scale=12), zorder=9)
        ax.text(xa + (-14 if off < 0 else 14), (y0 + y1) / 2, text, rotation=90, color=color, fontsize=size, family=MONO,
                ha="center", va="center", zorder=10, bbox=dict(fc=BG0, ec="none", alpha=0.7, pad=2))
    else:
        ya = y0 + off
        ax.plot([x0, x0], [y0, ya + np.sign(off) * 8], color=CY, lw=0.7, alpha=0.6, zorder=8)
        ax.plot([x1, x1], [y1, ya + np.sign(off) * 8], color=CY, lw=0.7, alpha=0.6, zorder=8)
        ax.annotate("", (x0, ya), (x1, ya), arrowprops=dict(arrowstyle="<|-|>", color=CY, lw=1.1, mutation_scale=12), zorder=9)
        ax.text((x0 + x1) / 2, ya + (12 if off > 0 else -12), text, color=color, fontsize=size, family=MONO,
                ha="center", va="center", zorder=10, bbox=dict(fc=BG0, ec="none", alpha=0.7, pad=2))


def label(ax, x, y, s, size=11, color=DIM, **kw):
    ax.text(x, y, s, color=color, fontsize=size, family=MONO, zorder=10, **kw)


def bbox_of(polys):
    a = np.array([p for poly in polys for p in poly]); return a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max()


# ---------- one sheet ----------
def sheet(A, idx, total, path):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    background(ax)
    k = A["kind"]

    # plan view, nose up, left panel
    y0, y1, x0b, x1b = bbox_of(A["plan"] + A["plan_gear"]) if False else (None, None, None, None)
    ys = [p[0] for poly in A["plan"] for p in poly]; xs = [p[1] for poly in A["plan"] for p in poly]
    span_l, span_r, xmin, xmax = min(ys), max(ys), min(xs), max(xs)
    RX0, RX1, RY0, RY1 = 150, 1010, 110, 960
    s = 0.92 * min((RX1 - RX0) / (span_r - span_l), (RY1 - RY0) / (xmax - xmin))
    cx, cy = (RX0 + RX1) / 2, (RY0 + RY1) / 2
    xm, ym = (xmin + xmax) / 2, (span_l + span_r) / 2
    fp = lambda p: (cx + (p[0] - ym) * s, cy - (p[1] - xm) * s)
    if A["plan_gear"]: wire(ax, A["plan_gear"], fp, k, color=DIM, alpha_e=0.35)
    wire(ax, A["plan"], fp, k)
    # centreline
    ax.plot([cx - ym * s + 0, cx - ym * s], [fp((0, xmin))[1] + 30, fp((0, xmax))[1] - 30], color=CY, lw=0.6, ls=(0, (12, 4, 2, 4)), alpha=0.4, zorder=6)
    top = fp((0, xmin))[1]; bot = fp((0, xmax))[1]; L = fp((span_l, 0))[0]; R = fp((span_r, 0))[0]
    dim(ax, (L, top), (R, top), "SPAN %.2f m  /  %s" % (A["span"], ft(A["span"])), 42)
    dim(ax, (L, top), (L, bot), "LENGTH %.2f m  /  %s" % (A["length"], ft(A["length"])), -(L - RX0 + 60) if L - RX0 < 40 else -50, vertical=True)
    label(ax, RX0 - 90, 70, "PLAN VIEW", 12, CY)
    bar = max(b for b in (1, 2, 5, 10, 20) if b * s <= 320)
    ax.plot([RX0 + 70, RX0 + 70 + bar * s], [76, 76], color=CY, lw=2.2, zorder=9)
    for t in range(11):
        ax.plot([RX0 + 70 + t * bar * s / 10] * 2, [76, 82 if t % 5 else 88], color=CY, lw=1, zorder=9)
    label(ax, RX0 + 82 + bar * s, 70, "%d m   ·   nose up" % bar, 10, DIM)

    # title block (top right)
    TX = 1090
    label(ax, TX, 1000, SHORT[A["name"]], 40, WH, weight="bold", va="center")
    label(ax, TX, 952, "%s  ·  %s" % (MAKER[A["name"]], ROLE[A["name"]]), 13, CY, va="center")
    label(ax, TX, 926, "COSMIC INDUSTRIES  ·  FLIGHTGEAR MODEL  ·  SHEET %02d / %02d" % (idx, total), 11, DIM, va="center")
    ax.plot([TX, 1880], [905, 905], color=CY, lw=0.8, alpha=0.5)

    # side + front views share a scale
    sides = A["side"]; sx0, sx1, sz0, sz1 = bbox_of(sides + A["side_gear"])
    fr = A["front"]; fy0, fy1, fz0, fz1 = bbox_of(fr + A["front_gear"])
    s2 = min(760 / (sx1 - sx0), 760 / (fy1 - fy0), 175 / (sz1 - A["zg"]), 175 / (fz1 - A["zg"])) * 0.9
    SB = min(720, 872 - (sz1 - A["zg"]) * s2)  # side ground line, tucked under the header
    fs = lambda p: (TX + 30 + (p[0] - sx0) * s2, SB + (p[1] - A["zg"]) * s2)
    ax.plot([TX, TX + 40 + (sx1 - sx0) * s2], [SB, SB], color=DIM, lw=1.0, alpha=0.7, zorder=4)
    wire(ax, A["side_gear"], fs, k, color=DIM, alpha_e=0.4)
    wire(ax, sides, fs, k)
    hx = fs((sx1, 0))[0]
    dim(ax, (hx, SB), (hx, SB + A["height"] * s2), "%.2f m" % A["height"], 34, vertical=True, size=11)
    label(ax, TX, SB - 28, "SIDE  ·  HEIGHT %.2f m / %s" % (A["height"], ft(A["height"])), 11, CY)

    FB = 445
    ffn = lambda p: (TX + 380 + (p[0] - (fy0 + fy1) / 2) * s2, FB + (p[1] - A["zg"]) * s2)
    ax.plot([ffn((fy0, 0))[0] - 20, ffn((fy1, 0))[0] + 20], [FB, FB], color=DIM, lw=1.0, alpha=0.7, zorder=4)
    wire(ax, A["front_gear"], ffn, k, color=DIM, alpha_e=0.4)
    wire(ax, fr, ffn, k)
    label(ax, TX, FB - 28, "FRONT  ·  MAIN-WHEEL TRACK %.2f m / %s" % (A["track"], ft(A["track"])), 11, CY)

    # ground-attitude (scrape) test
    GX0, GB = TX + 20, 175
    px, pz = A["pivot"]
    sc = min(560 / (sx1 - sx0), 150 / max(1.0, (sz1 - A["zg"]) + (sx1 - px) * math.sin(math.radians(A["ang"])))) * 0.95
    fg = lambda p: (GX0 + 40 + (p[0] - sx0) * sc, GB + (p[1] - pz) * sc)
    def rot(p, deg):
        a = math.radians(deg); dx, dz = p[0] - px, p[1] - pz
        return (px + dx * math.cos(a) + dz * math.sin(a), pz - dx * math.sin(a) + dz * math.cos(a))
    ax.plot([GX0, 1880], [GB, GB], color=AMB, lw=1.6, alpha=0.8, zorder=4)
    for xh in range(int(GX0), 1880, 14):
        ax.plot([xh, xh - 8], [GB, GB - 8], color=AMB, lw=0.6, alpha=0.4, zorder=4)
    wire(ax, A["side"], fg, k, color=DIM, alpha_e=0.18, alpha_f=0.0, lw=0.3)
    poly_rot = [[rot(p, A["ang"]) for p in poly] for poly in A["side"]]
    gear_rot = [[rot(p, A["ang"]) for p in poly] for poly in A["side_gear"]]
    wire(ax, gear_rot, fg, k, color=DIM, alpha_e=0.3)
    wire(ax, poly_rot, fg, k, color=AMB, alpha_e=0.55, alpha_f=0.06)
    tp = fg(rot(A["tp"], A["ang"]))
    ax.plot(*tp, "o", ms=9, mfc=RED, mec=WH, mew=1.2, zorder=12)
    pp = fg((px, pz)); ax.plot(*pp, "o", ms=7, mfc=CY, mec=WH, mew=1, zorder=12)
    r = 70
    ax.add_patch(Arc(pp, 2 * r, 2 * r, theta1=180 - A["ang"], theta2=180, color=AMB, lw=1.5, zorder=12))
    ax.plot([pp[0], pp[0] - (r + 25)], [pp[1], pp[1]], color=AMB, lw=0.8, alpha=0.7, zorder=11)
    a = math.radians(A["ang"])
    ax.plot([pp[0], pp[0] - (r + 25) * math.cos(a)], [pp[1], pp[1] + (r + 25) * math.sin(a)], color=AMB, lw=0.8, alpha=0.7, zorder=11)
    ax.text(pp[0] - r - 12, pp[1] + 22, "%.1f°" % A["ang"], color=AMB, fontsize=14, family=MONO, weight="bold", ha="right", zorder=12)
    part = FRIENDLY.get(A["part"], A["part"].replace("_", " "))
    label(ax, TX, 368, "GROUND-ATTITUDE (SCRAPE) TEST", 13, WH, weight="bold")
    label(ax, TX, 346, "nose-up about the main wheels until something touches", 10, DIM)
    label(ax, TX, 116, "FIRST TOUCH  %s at %.1f°" % (part.upper(), A["ang"]), 14, AMB, weight="bold")
    xx = TX
    for deg in (0, 5, 8, 11, 13, 16, 20):
        ok = deg < A["ang"] - 0.05
        ax.text(xx, 84, "%2d°" % deg, color=CY if ok else RED, fontsize=12, family=MONO, zorder=10,
                bbox=dict(fc=BG0, ec=CY if ok else RED, lw=0.8, alpha=0.8, boxstyle="round,pad=0.25"))
        xx += 62
    label(ax, xx + 6, 84, "clear / scrapes", 10, DIM)

    # data strip (bottom of right column)
    rows = [("ENGINES", A["eng"]), ("FLIGHT TESTS", A["tests"] + ", JSBSim")]
    yy = 54
    for kx, v in rows[1:]:
        label(ax, TX, yy, "%-13s %s" % (kx, v), 10, DIM)
    label(ax, RX0 - 90, 44, "ENGINES  %s" % A["eng"], 10, DIM)
    note = ("dimensions measured from the FlightGear model; public-figure estimates, not manufacturer data"
            if A["kind"] == "mesh" else "FGAddon mesh (GPL); plan and front traced from mesh outline data")
    label(ax, RX0 - 90, 26 + 4, note, 8, DIM, alpha=0.8)
    fig.savefig(path, dpi=100, facecolor=BG0)
    plt.close(fig)


# ---------- fleet lineup ----------
def fleet(As, path):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
    background(ax)
    label(ax, 70, 1010, "COSMIC INDUSTRIES  ·  NEXT-GEN FLIGHTGEAR FLEET", 30, WH, weight="bold", va="center")
    label(ax, 70, 968, "plan views to one scale  ·  first-touch scrape angle in amber", 13, CY, va="center")
    # pack to one scale: rows of planes sorted by length, choose the split with the largest scale
    As = sorted(As, key=lambda A: -A["length"]); n = len(As); GAP, LAB = 46, 84
    best = None
    import itertools
    for nr in (2, 3):
        for cuts in itertools.combinations(range(1, n), nr - 1):
            rows = [As[a:b] for a, b in zip((0,) + cuts, cuts + (n,))]
            sw = min((W - 140 - GAP * (len(r) - 1)) / sum(A["span"] for A in r) for r in rows)
            sh = (835 - LAB * len(rows) - 20 * (len(rows) - 1)) / sum(max(A["length"] for A in r) for r in rows)
            sc = min(sw, sh)
            slot = lambda A, sc: max(A["span"] * sc, 170)
            if any(170 * len(r) + GAP * (len(r) - 1) > W - 140 for r in rows): continue
            while any(sum(slot(A, sc) for A in r) + GAP * (len(r) - 1) > W - 140 for r in rows): sc *= 0.97
            if best is None or sc > best[0]: best = (sc, rows)
    s, rows = best
    top = 905
    for r in rows:
        sl = lambda A: max(A["span"] * s, 170)
        rw = sum(sl(A) for A in r) + GAP * (len(r) - 1); x = (W - rw) / 2
        rl = max(A["length"] for A in r) * s
        for A in r:
            cx = x + sl(A) / 2
            ys = [p[0] for poly in A["plan"] for p in poly]; xs = [p[1] for poly in A["plan"] for p in poly]
            ym = (min(ys) + max(ys)) / 2; xmin = min(xs)
            fp = lambda p, cx=cx, top=top, ym=ym, xmin=xmin: (cx + (p[0] - ym) * s, top - (p[1] - xmin) * s)
            wire(ax, A["plan"], fp, A["kind"], lw=0.3)
            yb = top - rl
            label(ax, cx, yb - 26, SHORT[A["name"]], 13, WH, weight="bold", ha="center")
            label(ax, cx, yb - 48, "%.1f x %.1f m" % (A["length"], A["span"]), 10, CY, ha="center")
            label(ax, cx, yb - 68, "scrape %.1f°" % A["ang"], 10, AMB, ha="center")
            x += sl(A) + GAP
        top = yb - LAB - 20
    sb = 10 * s
    ax.plot([70, 70 + sb], [60, 60], color=CY, lw=2); label(ax, 70 + sb + 12, 55, "10 m", 11, CY)
    label(ax, W - 70, 40, "dimensions measured from the FlightGear models; estimates, not manufacturer data", 9, DIM, ha="right")
    fig.savefig(path, dpi=100, facecolor=BG0); plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    As = []
    for i, n in enumerate(NAMES):
        A = load(n); As.append(A)
        p = os.path.join(OUT, "%02d-%s-blueprint.png" % (ORDER.index(n) + 1, n))
        sheet(A, ORDER.index(n) + 1, len(ORDER), p)
        print("%-7s L %.2f  b %.2f  h %.2f  track %.2f  first touch %s %.1f deg  -> %s" % (n, A["length"], A["span"], A["height"], A["track"], A["part"], A["ang"], os.path.basename(p)))
    if len(As) == len(ORDER):
        fleet(As, os.path.join(OUT, "00-fleet-lineup.png")); print("fleet -> 00-fleet-lineup.png")
