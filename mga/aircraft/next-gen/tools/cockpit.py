"""Cockpits for the crewed Cosmic concept jets (Cosmic Industries, Dec 2026).

Each crewed type gets a cockpit built around the pilot's eye point:
  * live displays (FlightGear Canvas, Nasal/cockpit-displays.nas): attitude with speed and
    altitude, a heading-up navigation or situation display and an engine/fuel/gear page,
    each drawn on its own screen object (a still picture of the page shows until they start);
  * display bezels with soft keys, a glareshield, side consoles with switch panels, the lower
    panel (gear lights, caution lights), canopy sills, an ejection seat or crew seats;
  * a side-stick and throttle (fighters), centre sticks or yokes with a pedestal and thrust
    levers (B-21, X-66, X-57), a gear handle, a HUD combiner on the HUD types, and an overhead
    panel on the two-crew jets.
Layout: the glareshield edge sits about 12 degrees below the eye line (fighter over-the-nose
view), the displays from about 15 to 30 degrees down, 0.70 m ahead of the eyes.
Model axes: x aft, y right, z up, metres."""
import math
from aclib import Obj, box, cylinder, TEXPANEL, TEXLIT, HUDGLASS, PANEL, DARK, SEAT, METAL, HIVIS, BLACK
import pitart

KIND = dict(f47="fighter", faxx="fighter", x59="fighter", sr72="fighter",
            b21="sidebyside", x66="airliner", x57="ga")
HUD = ("sr72",)                        # combiner glass drawn (the X-59 flies on its XVS screen, drawn below)
HMD = ("f47", "faxx")                  # helmet-mounted display instead of a HUD, as on the F-35
PAGES = dict(f47=("pfd", "tsd", "eng"), faxx=("pfd", "tsd", "eng"), sr72=("pfd", "nav", "eng"),
             x59=("pfd", "nav", "eng"), b21=("pfd", "tsd", "eng"), x66=("pfd", "nav", "eng"),
             x57=("pfd", "eng"))
VIEW = dict(fighter=(-5, 70), sidebyside=(-10, 70), airliner=(-12, 70), ga=(-10, 70))   # pitch, field of view
# The helmet display is drawn for the view direction, so the HMD jets can look further down at
# their displays; the fixed 2D HUD (SR-72, X-59) is only right when the view looks ahead.
VIEW_HMD = (-10, 70)


# ------------------------------------------------------------------ small geometry helpers
def _add(a, b, k=1.0): return tuple(a[i] + k * b[i] for i in range(3))
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def quad(o, C, up, n, w, h, mat, uv=(0.0, 0.0, 1.0, 1.0), lift=0.0, flags=0x00):
    """One-sided quad facing along n, centred on C; up is the image's up direction.
    uv = (u0, v0, u1, v1) with v up (AC3D)."""
    r = _cross(up, n)
    C = _add(C, n, lift)
    bl = _add(_add(C, r, -w / 2), up, -h / 2); br = _add(_add(C, r, w / 2), up, -h / 2)
    tr = _add(_add(C, r, w / 2), up, h / 2); tl = _add(_add(C, r, -w / 2), up, h / 2)
    idx = [o.add_v(p) for p in (bl, br, tr, tl)]
    o.f.append((flags, mat, idx))
    u0, v0, u1, v1 = uv
    o.uv[len(o.f) - 1] = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def section_halfwidth(objs, x, z, names=("fuselage", "canopy", "cockpit_hump", "windows", "cockpit_windows", "side_windows")):
    """Half width of the hull at station x and height z (from where its faces cross the plane x)."""
    best = None
    for o in objs:
        if o.name not in names: continue
        for _, _, ix in o.f:
            P = [o.v[i] for i in ix]
            for a, b in zip(P, P[1:] + P[:1]):
                if (a[0] - x) * (b[0] - x) < 0:
                    t = (x - a[0]) / (b[0] - a[0])
                    py = a[1] + t * (b[1] - a[1]); pz = a[2] + t * (b[2] - a[2])
                    if abs(pz - z) < 0.10:
                        best = max(best or 0.0, abs(py))
    return best


class Pit:
    """Collects the cockpit objects, textures and live displays for one aircraft."""
    def __init__(self, name):
        self.name = name
        self.objs = []; self.tex = {}; self.displays = []; self.movers = []; self.select = []
        self.plain = Obj("cockpit")
        self.add(self.plain)

    def add(self, o):
        self.objs.append(o); self.select.append(o.name); return o

    def textured(self, objname, texname, image, C, up, n, w, h, mat=TEXPANEL, lift=0.0):
        o = self.add(Obj(objname, texname))
        self.tex[texname] = image
        quad(o, C, up, n, w, h, mat, lift=lift)
        return o

    def display(self, objname, page, C, up, n, w, h):
        vw = 512; vh = int(round(512 * h / w))
        tex = "pit-page-%s-%dx%d.png" % (page, vw, vh)
        self.textured(objname, tex, pitart.page(page, vw, vh), C, up, n, w, h, TEXLIT, lift=0.003)
        self.displays.append((objname, page, vw, vh))


def _plane(t_deg):
    t = math.radians(t_deg)
    return (-math.sin(t), 0.0, math.cos(t)), (math.cos(t), 0.0, math.sin(t))   # up, normal (toward the pilot)


def _bezel_px(disp_boxes, W, H, px_per_m=1400):
    """Bezel image with apertures for displays given in panel metres [(cy_right, cz_up, w, h)]."""
    iw, ih = int(W * px_per_m), int(H * px_per_m)
    ap = []
    for y, z, w, h in disp_boxes:
        x0 = (y - w / 2 + W / 2) * px_per_m; x1 = (y + w / 2 + W / 2) * px_per_m
        y0 = (H / 2 - (z + h / 2)) * px_per_m; y1 = (H / 2 - (z - h / 2)) * px_per_m
        ap.append((x0, y0, x1, y1))
    return pitart.bezel(iw, ih, ap)


# ------------------------------------------------------------------ the kits
def build(name, spec, objs):
    kind = KIND[name]
    ex, ey, ez = spec["eye"]
    P = Pit(name)
    plain = P.plain
    seats = [ey] if kind == "fighter" else ([ey] if kind == "ga" else [ey, -ey])
    hw = section_halfwidth(objs, ex - 0.2, ez - 0.45)
    if kind == "fighter":
        W = min(0.40, max(0.30, (hw or 0.42) - 0.04))
        pw = 2 * W - 0.06                                  # panel width
    elif kind == "ga":
        W = min(0.62, max(0.45, (hw or 0.58) - 0.04)); pw = 2 * W - 0.04
    else:
        W = abs(ey) + 0.45; pw = 2 * W - 0.04
    D = 0.70 if kind == "fighter" else 0.72
    up, n = _plane(20)
    Cd = (ex - D, 0.0, ez - (0.37 if kind == "airliner" else 0.285))   # centre of the display row
    pages = PAGES[name]

    # ---- display row: (y, page, width, height)
    if kind == "fighter":
        if name in ("f47", "faxx"):                         # one wide touch display, two halves
            row = [(-0.138, pages[0], 0.27, 0.19), (0.138, pages[1], 0.27, 0.19)]
        else:
            row = [(-0.15, pages[0], 0.21, 0.19), (0.15, pages[1], 0.21, 0.19)]
    elif kind == "ga":
        s = seats[0]
        row = [(s, pages[0], 0.24, 0.18), (s + 0.30, pages[1], 0.24, 0.18)]
    else:
        row = []
        for s in seats:
            out = 1 if s > 0 else -1
            row += [(s + out * 0.13, pages[0], 0.22, 0.19), (s - out * 0.13, pages[1], 0.22, 0.19)]
        row.append((0.0, pages[2], 0.22, 0.19))
    bh = 0.30
    bez = [(y, 0.0, w, h) for y, _, w, h in row]
    P.textured("pit_bezel", "pit-bezel-%s.png" % name, _bezel_px(bez, pw, bh), Cd, up, n, pw, bh)
    box(plain, Cd[0] - 0.06, 0, Cd[2], 0.10, pw, bh + 0.02, PANEL)            # panel body behind the bezel
    for i, (y, pg, w, h) in enumerate(row):
        side = "l" if y < -0.01 else ("r" if y > 0.01 else "c")
        P.display("disp_%s_%d" % (side, i), pg, _add(Cd, (0, y, 0)), up, n, w, h)

    # ---- lower panel: gear and caution lights, engine page on the fighters
    Cl = _add(Cd, up, -(bh / 2 + 0.13))
    lw = pw if kind == "fighter" else min(pw, 0.9)
    P.textured("pit_lower", "pit-lower-%s.png" % kind, pitart.lower_panel(1024, 420, kind), Cl, up, n, lw, 0.26)
    box(plain, Cl[0] - 0.06, 0, Cl[2], 0.10, lw, 0.28, PANEL)
    if kind == "fighter":
        P.display("disp_c_eng", pages[2], _add(Cl, (0, 0.0, 0.0)), up, n, 0.17, 0.13)
    gh = Obj("gear_handle"); P.add(gh)                                     # gear handle, left of the lower panel
    gx, gy, gz = _add(Cl, (0, -lw / 2 + 0.10, 0.02))
    box(gh, gx + 0.03, gy, gz, 0.06, 0.012, 0.012, METAL)
    cylinder(gh, (gx + 0.06, gy - 0.02, gz), (gx + 0.06, gy + 0.02, gz), 0.022, BLACK, n=10)
    P.movers.append(("gear_handle", gx, gy, gz, "gear"))

    # ---- glareshield (edge 12 deg below the eye line)
    gz_top = ez - 0.13
    gw = pw + 0.04
    box(plain, ex - D - 0.08, 0, gz_top - 0.015, 0.26, gw, 0.03, BLACK)
    box(plain, ex - D + 0.06, 0, gz_top - 0.03, 0.02, gw, 0.03, PANEL)        # lip
    if kind == "airliner":                                                     # autopilot panel on the glareshield
        P.textured("pit_mcp", "pit-mcp.png", pitart.mcp(), (ex - D + 0.071, 0, gz_top - 0.035), (0, 0, 1), (1, 0, 0), 0.9, 0.07)
        box(plain, ex - D + 0.03, 0, gz_top - 0.035, 0.08, 0.92, 0.075, PANEL)
    if name in HUD:                                                            # HUD: base, posts, combiner glass
        hx = ex - D - 0.06
        box(plain, hx, 0, gz_top + 0.012, 0.16, 0.18, 0.025, DARK)
        hu, hn = _plane(-25)
        Cc = (hx + 0.04, 0.0, gz_top + 0.055)
        g = P.add(Obj("hud_glass"))
        quad(g, Cc, hu, hn, 0.14, 0.08, HUDGLASS, flags=0x20)
        for s in (-1, 1):
            cylinder(plain, (hx + 0.06, s * 0.075, gz_top + 0.02), (hx + 0.025, s * 0.075, gz_top + 0.095), 0.004, DARK, n=6)

    if name == "x59":   # eXternal Vision System: the X-59 has no forward window; a 4K screen stands where it would be
        xu, xn = _plane(6)
        xw, xh = 0.34, 0.19
        Cx = (ex - D - 0.02, 0.0, gz_top + 0.01 + xh / 2 + 0.02)
        mon = P.add(Obj("xvs_monitor"))
        box(mon, Cx[0] - 0.035, 0, Cx[2], 0.05, xw + 0.03, xh + 0.03, DARK)
        box(mon, Cx[0] - 0.02, 0, gz_top + 0.005, 0.12, 0.10, 0.02, DARK)
        P.display("disp_xvs", "xvs", Cx, xu, xn, xw, xh)
        dz = Cx[2] - ez
        spec["xvs"] = dict(vfov=math.degrees(2 * math.atan(xh / 2 / D)), es=math.degrees(math.atan2(dz, D)))

    # ---- rudder pedals: one pair per seat under the panel, moving with the rudder
    for k, s in enumerate(seats):
        for side in (-1, 1):
            pd = P.add(Obj("pedal_%s_%d" % ("l" if side < 0 else "r", k)))
            px, py, pz = ex - D + 0.10, s + side * 0.11, ez - 0.86
            cylinder(pd, (px + 0.10, py, pz + 0.16), (px, py, pz), 0.012, METAL, n=6)          # pedal arm
            box(pd, px - 0.01, py, pz - 0.02, 0.03, 0.09, 0.16, DARK)                       # pedal plate
            P.movers.append((pd.name, px, py, pz, "pedal_l" if side < 0 else "pedal_r"))

    # ---- consoles / pedestal / walls
    if kind == "fighter":
        for side, secs in ((-1, pitart.CONSOLE_L), (1, pitart.CONSOLE_R)):
            cy = side * (W - 0.09)
            box(plain, ex - 0.02, cy, ez - 0.66, 0.84, 0.17, 0.12, PANEL)
            P.textured("pit_console_%s" % ("l" if side < 0 else "r"), "pit-console-%s.png" % ("l" if side < 0 else "r"),
                       pitart.console(secs), (ex - 0.02, cy, ez - 0.60), (-1, 0, 0), (0, 0, 1), 0.17, 0.82, lift=0.001)
            box(plain, ex - 0.05, side * (W + 0.004), ez - 0.51, 1.1, 0.008, 0.20, PANEL)   # tub wall up to the sill
            box(plain, ex - 0.02, side * (W + 0.02), ez - 0.40, 1.25, 0.05, 0.05, DARK)     # canopy sill
    else:
        for side in (-1, 1):
            if kind == "ga" and side > 0: continue
            sy = side * (W - 0.10)
            box(plain, ex - 0.05, sy, ez - 0.72, 0.80, 0.18, 0.12, PANEL)
            P.textured("pit_console_%s" % ("l" if side < 0 else "r"), "pit-console-%s.png" % ("l" if side < 0 else "r"),
                       pitart.console(pitart.CONSOLE_L if side < 0 else pitart.CONSOLE_R), (ex - 0.05, sy, ez - 0.66),
                       (-1, 0, 0), (0, 0, 1), 0.18, 0.78, lift=0.001)
        if kind in ("sidebyside", "airliner"):                                 # centre pedestal between the seats
            px, pz = ex - 0.28, ez - 0.66
            box(plain, px, 0, pz - 0.10, 0.72, 0.30, 0.18, PANEL)
            P.textured("pit_pedestal", "pit-pedestal-%s.png" % kind, pitart.pedestal(600, 900, cdu=(kind == "airliner")),
                       (px, 0, pz - 0.009), (-1, 0, 0), (0, 0, 1), 0.28, 0.70, lift=0.002)
            P.textured("pit_overhead", "pit-overhead.png", pitart.overhead(), (ex - 0.30, 0, ez + 0.36), (1, 0, 0), (0, 0, -1),
                       min(pw * 0.6, 0.9), 0.45)
        if kind == "ga":
            ry = (seats[0] + 0.30 + 0.14 + pw / 2) / 2; rw = pw / 2 - (seats[0] + 0.30 + 0.14) - 0.01
            P.textured("pit_ga_right", "pit-ga-right.png", pitart.ga_panel(), _add(Cd, (0, ry, 0.0)), up, n, rw, rw * 500 / 1400, lift=0.002)

    # ---- seats
    for s in seats:
        box(plain, ex + 0.36, s, ez - 0.40, 0.13, 0.48, 0.80, SEAT)                  # back
        box(plain, ex + 0.10, s, ez - 0.84, 0.52, 0.48, 0.12, SEAT)                  # cushion
        if kind == "fighter":
            box(plain, ex + 0.40, s, ez + 0.08, 0.20, 0.34, 0.28, DARK)              # ejection seat head box
            box(plain, ex + 0.29, s, ez + 0.13, 0.01, 0.20, 0.04, HIVIS)             # placard stripe
            for d in (-1, 1):
                cylinder(plain, (ex + 0.42, s + d * 0.27, ez - 0.85), (ex + 0.42, s + d * 0.27, ez + 0.10), 0.02, METAL, n=6)
            cylinder(plain, (ex - 0.14, s - 0.06, ez - 0.80), (ex - 0.14, s + 0.06, ez - 0.80), 0.012, HIVIS, n=6)  # ejection handle
        else:
            box(plain, ex + 0.38, s, ez + 0.06, 0.16, 0.30, 0.20, SEAT)              # headrest
    box(plain, ex - 0.15, 0, ez - 1.02, 1.6, 2 * W, 0.04, PANEL)                      # floor

    # ---- controls
    for k, s in enumerate(seats):
        st = Obj("stick" if k == 0 else "stick_r"); P.add(st)
        if kind == "fighter":                                                  # side-stick on the right console
            sx, sy, sz = ex - 0.06, W - 0.09, ez - 0.60
            box(st, sx, sy, sz + 0.02, 0.08, 0.08, 0.04, BLACK)                # boot
            cylinder(st, (sx, sy, sz + 0.03), (sx - 0.02, sy, sz + 0.12), 0.019, DARK, n=8)
            box(st, sx - 0.025, sy, sz + 0.15, 0.06, 0.045, 0.07, DARK)          # grip head
            box(st, sx - 0.06, sy, sz + 0.13, 0.015, 0.02, 0.03, METAL)          # trigger
            box(st, sx - 0.02, sy, sz + 0.19, 0.02, 0.02, 0.012, METAL)          # hat switch
            P.movers.append((st.name, sx, sy, sz, "stick"))
        elif kind == "sidebyside":                                             # centre stick
            sx, sy, sz = ex - 0.30, s, ez - 0.95
            cylinder(st, (sx, sy, sz), (sx, sy, sz + 0.48), 0.018, DARK, n=8)
            box(st, sx, sy, sz + 0.53, 0.05, 0.045, 0.10, DARK)
            P.movers.append((st.name, sx, sy, sz, "stick"))
        else:                                                                  # yoke
            cx, cz = ex - D + 0.24, ez - 0.43
            cylinder(st, (ex - D + 0.02, s, cz), (cx, s, cz), 0.02, DARK)
            box(st, cx + 0.01, s, cz, 0.03, 0.30, 0.03, DARK)
            for d in (-1, 1): box(st, cx + 0.01, s + d * 0.14, cz + 0.06, 0.03, 0.03, 0.12, DARK)
            P.movers.append((st.name, cx, s, cz, "yoke"))
    th = Obj("throttle"); P.add(th)
    if kind == "fighter":                                                      # throttle on the left console
        tx, ty, tz = ex - 0.10, -(W - 0.09), ez - 0.60
        box(plain, ex - 0.12, ty, tz + 0.002, 0.26, 0.012, 0.004, BLACK)          # slot
        box(th, tx, ty, tz + 0.06, 0.07, 0.05, 0.10, DARK)
        box(th, tx - 0.03, ty + 0.025, tz + 0.09, 0.02, 0.01, 0.02, METAL)
    else:
        tx, ty = (ex - 0.30, 0.0) if kind != "ga" else (ex - D + 0.20, seats[0] + 0.30)
        tz = ez - 0.66 if kind != "ga" else ez - 0.55
        if kind == "ga":
            box(plain, tx + 0.02, ty, tz - 0.04, 0.16, 0.16, 0.08, PANEL)
        for d in (-0.035, 0.035):
            cylinder(th, (tx + 0.05, ty + d, tz), (tx, ty + d, tz + 0.12), 0.008, METAL, n=6)
            box(th, tx, ty + d, tz + 0.13, 0.03, 0.05, 0.025, DARK)
    if kind == "fighter": P.select.remove("cockpit")      # seen through the canopy from outside too
    spec["cockpit"] = dict(kind=kind, movers=P.movers, select=P.select, throttle=(tx, ty, tz),
                           displays=P.displays, view=VIEW_HMD if name in HMD else VIEW[kind], tex=P.tex)
    return P


# ------------------------------------------------------------------ live displays (Nasal / Canvas)
NASAL = r'''# Cosmic Industries cockpit displays: %(title)s
# Generated by cosmic-mil/tools/cockpit.py. Each screen object in the 3D model gets a Canvas
# with one page: pfd (attitude, speed, altitude), nav or tsd (heading-up rose), eng (engines,
# fuel, gear). Pages update 15 times a second.
var D2R = math.pi / 180;
var FONT = "LiberationFonts/LiberationMono-Bold.ttf";
var num = func(p, d = 0) { var v = getprop(p); return (v == nil) ? d : v; };
var WHITE = [0.92, 0.93, 0.94]; var GRN = [0.24, 0.90, 0.43]; var CYAN = [0.27, 0.86, 0.92];
var AMB = [1.0, 0.69, 0.16]; var RED = [0.90, 0.24, 0.20]; var DIM = [0.31, 0.55, 0.63];
var NENG = %(neng)d; var ELECTRIC = %(electric)d;

var txt = func(g, x, y, sz, col, align = "left-center") {
    return g.createChild("text").setFont(FONT).setFontSize(sz, 1).setColor(col[0], col[1], col[2])
            .setAlignment(align).setTranslation(x, y);
};
var ln = func(g, x0, y0, x1, y1, col, w = 2) {
    return g.createChild("path").moveTo(x0, y0).lineTo(x1, y1).setColor(col[0], col[1], col[2]).setStrokeLineWidth(w);
};
var rc = func(g, x, y, w, h, col, fill = nil, lw = 2) {
    var p = g.createChild("path").rect(x, y, w, h).setColor(col[0], col[1], col[2]).setStrokeLineWidth(lw);
    if (fill != nil) p.setColorFill(fill[0], fill[1], fill[2]);
    return p;
};

var pfd = func(g, w, h) {
    var m = {};
    var cx = w / 2; var cy = h * 0.47; var r = (w < h ? w : h) * 0.34; var ppd = r / 25;
    var clip = g.createChild("group");
    clip.set("clip", sprintf("rect(%%dpx, %%dpx, %%dpx, %%dpx)", cy - r, cx + r, cy + r, cx - r));
    var roll = clip.createChild("group"); roll.setTranslation(cx, cy);
    var pg = roll.createChild("group");
    rc(pg, -4 * r, -8 * r, 8 * r, 8 * r, [0.16, 0.41, 0.75], [0.16, 0.41, 0.75], 1);
    rc(pg, -4 * r, 0, 8 * r, 8 * r, [0.49, 0.31, 0.16], [0.49, 0.31, 0.16], 1);
    ln(pg, -4 * r, 0, 4 * r, 0, WHITE, 3);
    for (var p = -60; p <= 60; p += 5) {
        if (p == 0) continue;
        var l = r * ((math.mod(p, 10) == 0) ? 0.30 : 0.15);
        ln(pg, -l, -p * ppd, l, -p * ppd, WHITE, 2);
        if (math.mod(p, 10) == 0) txt(pg, -l - 6, -p * ppd, 15, WHITE, "right-center").setText(sprintf("%%d", abs(p)));
    }
    ln(g, cx - r * 0.45, cy, cx - r * 0.15, cy, AMB, 6); ln(g, cx + r * 0.15, cy, cx + r * 0.45, cy, AMB, 6);
    rc(g, cx - 4, cy - 4, 8, 8, AMB, AMB, 1);
    rc(g, cx - r, cy - r, 2 * r, 2 * r, DIM, nil, 2);
    var sx = cx - r - 60; var ax = cx + r + 66;
    rc(g, sx - 52, cy - 22, 104, 44, WHITE, [0, 0, 0], 2); rc(g, ax - 56, cy - 22, 112, 44, WHITE, [0, 0, 0], 2);
    txt(g, sx, cy - 40, 15, CYAN, "center-center").setText("KT");
    txt(g, ax, cy - 40, 15, CYAN, "center-center").setText("FT");
    m.spd = txt(g, sx, cy, 26, WHITE, "center-center");
    m.alt = txt(g, ax, cy, 24, WHITE, "center-center");
    m.mach = txt(g, sx, cy + 60, 18, GRN, "center-center");
    m.g = txt(g, sx, cy + 88, 18, GRN, "center-center");
    m.aoa = txt(g, sx, cy + 116, 18, GRN, "center-center");
    m.vs = txt(g, ax, cy + 60, 18, GRN, "center-center");
    m.hdg = txt(g, cx, cy + r + 24, 22, GRN, "center-center");
    m.update = func {
        pg.setTranslation(0, num("/orientation/pitch-deg") * ppd);
        roll.setRotation(-num("/orientation/roll-deg") * D2R);
        m.spd.setText(sprintf("%%3d", num("/velocities/airspeed-kt")));
        m.alt.setText(sprintf("%%5d", num("/position/altitude-ft")));
        m.mach.setText(sprintf("M %%.2f", num("/velocities/mach")));
        m.g.setText(sprintf("G %%.1f", num("/fdm/jsbsim/accelerations/Nz", 1)));
        m.aoa.setText(sprintf("AOA %%.0f", num("/fdm/jsbsim/aero/alpha-deg")));
        m.vs.setText(sprintf("VS %%+d", num("/velocities/vertical-speed-fps") * 60));
        m.hdg.setText(sprintf("HDG %%03d", num("/orientation/heading-magnetic-deg", num("/orientation/heading-deg"))));
    };
    return m;
};

var nav = func(g, w, h, tsd = 0) {
    var m = {};
    var cx = w / 2; var cy = h * 0.60; var R = h * 0.46;
    var rose = g.createChild("group"); rose.setTranslation(cx, cy);
    foreach (var rr; [R, R * 0.66, R * 0.33]) g.createChild("path").circle(rr, cx, cy).setColor(DIM[0], DIM[1], DIM[2]).setStrokeLineWidth(2);
    for (var k = 0; k < 36; k += 1) {
        var a = k * 10 * D2R; var l = (math.mod(k, 3) == 0) ? 16 : 8;
        ln(rose, R * math.sin(a), -R * math.cos(a), (R - l) * math.sin(a), -(R - l) * math.cos(a), WHITE, 2);
        if (math.mod(k, 3) == 0)
            txt(rose, (R - 30) * math.sin(a), -(R - 30) * math.cos(a), 16, WHITE, "center-center").setText(k == 0 ? "N" : (k == 9 ? "E" : (k == 18 ? "S" : (k == 27 ? "W" : sprintf("%%d", k)))));
    }
    g.createChild("path").moveTo(cx, cy - 16).lineTo(cx - 12, cy + 14).lineTo(cx, cy + 6).lineTo(cx + 12, cy + 14).close()
        .setColor(AMB[0], AMB[1], AMB[2]).setColorFill(AMB[0], AMB[1], AMB[2]);
    ln(g, cx, cy - R - 4, cx, cy - R + 18, AMB, 4);
    m.gs = txt(g, 10, 18, 20, GRN);
    m.hd = txt(g, cx, 18, 22, WHITE, "center-center");
    m.wind = txt(g, w - 10, 18, 18, CYAN, "right-center");
    m.pos = txt(g, 10, h - 16, 15, DIM);
    txt(g, w - 10, h - 16, 15, CYAN, "right-center").setText(tsd ? "TSD  40 NM" : "MAP  40 NM");
    # real traffic only: FlightGear's AI and multiplayer aircraft, tankers, ships and carriers within 40 NM
    # (ring at R), plus the active route waypoint. Redrawn 3 times a second.
    var tracks = g.createChild("group"); var tick = 0;
    var draw_tracks = func(hd) {
        tracks.removeAllChildren();
        var own = geo.aircraft_position();
        var ai = props.globals.getNode("/ai/models");
        if (ai != nil) foreach (var n; ai.getChildren()) {
            var t = n.getName();
            if (t != "aircraft" and t != "multiplayer" and t != "tanker" and t != "carrier" and t != "ship") continue;
            if (!(n.getValue("valid") or 0)) continue;
            var la = n.getValue("position/latitude-deg"); var lo = n.getValue("position/longitude-deg");
            if (la == nil or lo == nil) continue;
            var c = geo.Coord.new().set_latlon(la, lo);
            var d = own.distance_to(c) / 1852; if (d > 40) continue;
            var a = (own.course_to(c) - hd) * D2R; var px = cx + R * d / 40 * math.sin(a); var py = cy - R * d / 40 * math.cos(a);
            var col = (t == "carrier" or t == "ship") ? WHITE : ((t == "tanker") ? GRN : CYAN);
            if (t == "carrier" or t == "ship")
                tracks.createChild("path").moveTo(px, py - 8).lineTo(px + 8, py).lineTo(px, py + 8).lineTo(px - 8, py).close()
                    .setColor(col[0], col[1], col[2]).setStrokeLineWidth(2);
            else rc(tracks, px - 6, py - 6, 12, 12, col, nil, 2);
            var cs = n.getValue("callsign") or n.getValue("name") or "";
            if (cs != "") txt(tracks, px + 10, py - 8, 12, col).setText(substr(cs, 0, 8));
        }
        var wla = getprop("/autopilot/route-manager/wp/latitude-deg"); var wlo = getprop("/autopilot/route-manager/wp/longitude-deg");
        if (getprop("/autopilot/route-manager/active") and wla != nil and wlo != nil) {
            var c = geo.Coord.new().set_latlon(wla, wlo);
            var d = own.distance_to(c) / 1852;
            if (d <= 40) {
                var a = (own.course_to(c) - hd) * D2R; var px = cx + R * d / 40 * math.sin(a); var py = cy - R * d / 40 * math.cos(a);
                tracks.createChild("path").circle(7, px, py).setColor(1.0, 0.35, 0.95).setStrokeLineWidth(2);
            }
        }
    };
    m.update = func {
        var hd = num("/orientation/heading-magnetic-deg", num("/orientation/heading-deg"));
        rose.setRotation(-hd * D2R);
        m.gs.setText(sprintf("GS %%3d", num("/velocities/groundspeed-kt")));
        m.hd.setText(sprintf("%%03d", hd));
        m.wind.setText(sprintf("%%03d/%%2d", num("/environment/wind-from-heading-deg"), num("/environment/wind-speed-kt")));
        m.pos.setText(sprintf("%%.3f %%.3f", num("/position/latitude-deg"), num("/position/longitude-deg")));
        tick += 1; if (math.mod(tick, 5) == 1) draw_tracks(hd);
    };
    return m;
};

var eng = func(g, w, h) {
    var m = {bars: [], vals: []};
    var top = h * 0.14; var bot = h * 0.60; var bw = 26;
    for (var i = 0; i < NENG; i += 1) {
        var x = w * (0.5 + (i - (NENG - 1) / 2) * (NENG > 2 ? 0.22 : 0.34));
        rc(g, x - bw / 2, top, bw, bot - top, WHITE, nil, 2);
        append(m.bars, rc(g, x - bw / 2 + 2, bot - 2, bw - 4, 1, GRN, GRN, 1));
        txt(g, x, top - 14, 14, CYAN, "center-center").setText(ELECTRIC ? sprintf("MOT %%d", i + 1) : sprintf("ENG %%d", i + 1));
        append(m.vals, txt(g, x, bot + 18, 16, WHITE, "center-center"));
    }
    m.fuel = txt(g, 12, h * 0.78, 22, WHITE);
    m.gear = txt(g, 12, h * 0.91, 20, GRN);
    m.update = func {
        for (var i = 0; i < NENG; i += 1) {
            var e = "/engines/engine[" ~ i ~ "]/";
            var pct = num(e ~ "n2");
            pct = (pct < 0) ? 0 : ((pct > 110) ? 110 : pct);
            var hh = (bot - top - 4) * pct / 110;
            m.bars[i].reset();
            m.bars[i].rect(m.bars[i].x0, bot - 2 - hh, bw - 4, hh > 1 ? hh : 1);
            m.vals[i].setText(sprintf("%%3.0f%%%%", pct));
        }
        var thr = 0;
        for (var i = 0; i < NENG; i += 1) thr += num("/engines/engine[" ~ i ~ "]/thrust_lb");
        m.fuel.setText(ELECTRIC ? sprintf("THRUST %%4d LB", thr)
                                : sprintf("FUEL %%6d LB", num("/consumables/fuel/total-fuel-lbs")));
        var gp = num("/gear/gear[0]/position-norm");
        m.gear.setText(sprintf("GEAR %%s  FLAP %%2d%%%%  SPBK %%s", gp > 0.99 ? "DN" : (gp < 0.01 ? "UP" : "--"),
                       num("/surface-positions/flap-pos-norm") * 100, num("/surface-positions/speedbrake-pos-norm") > 0.05 ? "OUT" : "IN"));
    };
    for (var i = 0; i < NENG; i += 1) m.bars[i].x0 = w * (0.5 + (i - (NENG - 1) / 2) * (NENG > 2 ? 0.22 : 0.34)) - bw / 2 + 2;
    return m;
};

var XVS_VFOV = %(xvs_vfov).2f; var XVS_ES = %(xvs_es).2f;
# X-59 eXternal Vision System screen. The real one shows a forward camera picture with symbology over it;
# here a synthetic sky and ground stand in for the camera. The screen is conformal: it spans XVS_VFOV degrees
# as seen from the pilot's eye and sits XVS_ES degrees off the nose line, so its horizon lines up with the
# real one beside the nose, as the camera picture does.
var xvs = func(g, w, h) {
    var m = {};
    var ppd = h / XVS_VFOV; var cx = w / 2; var cy = h / 2; var by = cy + XVS_ES * ppd;
    var roll = g.createChild("group"); roll.setTranslation(cx, by);
    var pg = roll.createChild("group");
    rc(pg, -3 * w, -6 * h, 6 * w, 6 * h, [0.27, 0.46, 0.70], [0.27, 0.46, 0.70], 1);
    rc(pg, -3 * w, 0, 6 * w, 6 * h, [0.33, 0.31, 0.22], [0.33, 0.31, 0.22], 1);
    for (var k = 1; k <= 6; k += 1) ln(pg, -3 * w, k * k * 4, 3 * w, k * k * 4, [0.27, 0.26, 0.19], 1);
    ln(pg, -3 * w, 0, 3 * w, 0, WHITE, 2);
    for (var p = -30; p <= 30; p += 5) {
        if (p == 0) continue;
        var l = w * ((math.mod(p, 10) == 0) ? 0.09 : 0.045);
        ln(pg, -l, -p * ppd, l, -p * ppd, GRN, 2);
        if (math.mod(p, 10) == 0) txt(pg, l + 6, -p * ppd, 13, GRN).setText(sprintf("%%d", p));
    }
    ln(g, cx - 18, by, cx - 8, by, GRN, 2); ln(g, cx + 8, by, cx + 18, by, GRN, 2);   # nose (boresight)
    var fpm = g.createChild("group");
    fpm.createChild("path").circle(8, 0, 0).setColor(GRN[0], GRN[1], GRN[2]).setStrokeLineWidth(2);
    ln(fpm, -20, 0, -8, 0, GRN, 2); ln(fpm, 8, 0, 20, 0, GRN, 2); ln(fpm, 0, -8, 0, -16, GRN, 2);
    m.spd = txt(g, 10, cy, 18, GRN, "left-center");
    m.alt = txt(g, w - 10, cy, 18, GRN, "right-center");
    m.mach = txt(g, 10, cy + 22, 14, GRN, "left-center");
    m.hdg = txt(g, cx, 14, 15, GRN, "center-center");
    txt(g, 8, h - 10, 11, DIM, "left-center").setText("XVS  SYNTHETIC");
    m.update = func {
        pg.setTranslation(0, num("/orientation/pitch-deg") * ppd);
        roll.setRotation(-num("/orientation/roll-deg") * D2R);
        fpm.setTranslation(cx - num("/fdm/jsbsim/aero/beta-deg") * ppd, by + num("/fdm/jsbsim/aero/alpha-deg") * ppd);
        m.spd.setText(sprintf("%%3d KT", num("/velocities/airspeed-kt")));
        m.alt.setText(sprintf("%%5d FT", num("/position/altitude-ft")));
        m.mach.setText(sprintf("M %%.2f", num("/velocities/mach")));
        m.hdg.setText(sprintf("%%03d", num("/orientation/heading-magnetic-deg", num("/orientation/heading-deg"))));
    };
    return m;
};

%(hmd_code)s
var HMD_ON = %(hmd)d;
var SCREENS = [%(screens)s];
var pages = [];
var started = 0;
var start = func {
    if (started) return;
    started = 1;
    foreach (var s; SCREENS) {
        var cv = canvas.new({"name": "cosmic-" ~ s[0], "size": [512, 512], "view": [s[2], s[3]], "mipmapping": 1});
        cv.addPlacement({"node": s[0], "emission": 1});
        cv.setColorBackground(0.015, 0.024, 0.04, 1);
        var g = cv.createGroup();
        var p = (s[1] == "pfd") ? pfd(g, s[2], s[3]) : ((s[1] == "eng") ? eng(g, s[2], s[3]) :
                ((s[1] == "xvs") ? xvs(g, s[2], s[3]) : nav(g, s[2], s[3], s[1] == "tsd")));
        append(pages, p);
    }
    if (HMD_ON) { hmd.init(); append(pages, hmd); }
    var t = maketimer(1 / 15, func { foreach (var p; pages) p.update(); });
    t.start();
    print("Cosmic cockpit displays: ", size(pages), " screens live");
};
setlistener("/sim/signals/fdm-initialized", func(n) { if (n.getBoolValue()) start(); }, 1, 0);
'''


HMD_NAS = r'''
# ---------------------------------------------------------------- helmet-mounted display
# Drawn on the screen (Canvas desktop) only in the cockpit view. The pitch ladder, horizon,
# nose and flight path marker are placed where they really are in the direction the pilot
# looks, so they stay on the horizon when the head turns. Speed, altitude, Mach, g, AoA and
# the heading the pilot is looking at stay fixed in the visor.
var HG = [0.35, 1.0, 0.45];
var hmd = {
    init: func {
        var desk = canvas.getDesktop();
        me.g = desk.createChild("group", "cosmic-hmd");
        me.lad = me.g.createChild("path").setColor(HG[0], HG[1], HG[2]).setStrokeLineWidth(2);
        me.labels = [];
        for (var i = 0; i < 18; i += 1) { var t = txt(me.g, 0, 0, 16, HG, "right-center"); t.hide(); append(me.labels, t); }
        me.nose = me.g.createChild("path").moveTo(-24, 0).lineTo(-10, 0).lineTo(-5, 8).lineTo(0, 0).lineTo(5, 8).lineTo(10, 0).lineTo(24, 0)
                    .setColor(HG[0], HG[1], HG[2]).setStrokeLineWidth(2);
        me.fpm = me.g.createChild("path").circle(8, 0, 0).moveTo(-8, 0).lineTo(-20, 0).moveTo(8, 0).lineTo(20, 0).moveTo(0, -8).lineTo(0, -16)
                    .setColor(HG[0], HG[1], HG[2]).setStrokeLineWidth(2);
        me.spd = txt(me.g, 0, 0, 24, HG, "right-center"); me.alt = txt(me.g, 0, 0, 24, HG, "left-center");
        me.hdg = txt(me.g, 0, 0, 22, HG, "center-center"); me.info = txt(me.g, 0, 0, 17, HG, "left-top");
        me.alt2 = txt(me.g, 0, 0, 15, HG, "left-center");
        me.boxes = me.g.createChild("path").setColor(HG[0], HG[1], HG[2]).setStrokeLineWidth(2);
        me.lastw = -1;
    },
    rot: func(v, h, p, r) {     # NED vector -> body (x fwd, y right, z down); h, p, r in radians
        var ch = math.cos(h); var sh = math.sin(h); var cp = math.cos(p); var sp = math.sin(p); var cr = math.cos(r); var sr = math.sin(r);
        var x1 = ch * v[0] + sh * v[1]; var y1 = -sh * v[0] + ch * v[1]; var z1 = v[2];
        var x2 = cp * x1 - sp * z1; var z2 = sp * x1 + cp * z1;
        var y3 = cr * y1 + sr * z2; var z3 = -sr * y1 + cr * z2;
        return [x2, y3, z3];
    },
    update: func {
        var show = (getprop("/sim/current-view/view-number") == 0) and !getprop("/sim/freeze/replay-state");
        me.g.setVisible(show);
        if (!show) return;
        var W = num("/sim/startup/xsize", 1280); var H = num("/sim/startup/ysize", 720);
        var cx = W / 2; var cy = H / 2;
        var fov = num("/sim/current-view/field-of-view", 60) * D2R;
        var f = cx / math.tan(fov / 2);
        var hv = num("/sim/current-view/heading-offset-deg") * D2R; var pv = num("/sim/current-view/pitch-offset-deg") * D2R;
        var cpv = math.cos(pv);
        var c = [cpv * math.cos(-hv), cpv * math.sin(-hv), -math.sin(pv)];
        var r = [-math.sin(-hv), math.cos(-hv), 0];
        var d = [c[1] * r[2] - c[2] * r[1], c[2] * r[0] - c[0] * r[2], c[0] * r[1] - c[1] * r[0]];
        var proj = func(vb) {
            var Z = vb[0] * c[0] + vb[1] * c[1] + vb[2] * c[2];
            if (Z < 0.2) return nil;
            return [cx + f * (vb[0] * r[0] + vb[1] * r[1] + vb[2] * r[2]) / Z, cy + f * (vb[0] * d[0] + vb[1] * d[1] + vb[2] * d[2]) / Z];
        };
        var hd = num("/orientation/heading-deg") * D2R; var th = num("/orientation/pitch-deg") * D2R; var ph = num("/orientation/roll-deg") * D2R;
        var ch = math.cos(hd); var sh = math.sin(hd); var cp = math.cos(th); var sp = math.sin(th); var cr = math.cos(ph); var sr = math.sin(ph);
        var y1 = cr * c[1] - sr * c[2]; var z1 = sr * c[1] + cr * c[2];          # look vector, body -> NED
        var x2 = cp * c[0] + sp * z1;
        var A = math.atan2(sh * x2 + ch * y1, ch * x2 - sh * y1);               # azimuth the pilot looks at
        me.lad.reset();
        var li = 0;
        foreach (var lab; me.labels) lab.hide();
        for (var el = -80; el <= 80; el += 5) {
            var er = el * D2R; var ce = math.cos(er);
            var half = (el == 0 ? 0.20 : (math.mod(el, 10) == 0 ? 0.07 : 0.035)) / (ce > 0.2 ? ce : 0.2);
            var p0 = proj(me.rot([ce * math.cos(A - half), ce * math.sin(A - half), -math.sin(er)], hd, th, ph));
            var p1 = proj(me.rot([ce * math.cos(A + half), ce * math.sin(A + half), -math.sin(er)], hd, th, ph));
            if (p0 == nil or p1 == nil) continue;
            if (el < 0) {
                for (var k = 0; k < 4; k += 1) {
                    var a = k / 8; var b = a + 0.07;
                    me.lad.moveTo(p0[0] + (p1[0] - p0[0]) * a, p0[1] + (p1[1] - p0[1]) * a).lineTo(p0[0] + (p1[0] - p0[0]) * b, p0[1] + (p1[1] - p0[1]) * b);
                    me.lad.moveTo(p1[0] - (p1[0] - p0[0]) * a, p1[1] - (p1[1] - p0[1]) * a).lineTo(p1[0] - (p1[0] - p0[0]) * b, p1[1] - (p1[1] - p0[1]) * b);
                }
            } elsif (el == 0) {
                me.lad.moveTo(p0[0], p0[1]).lineTo(p1[0], p1[1]);
            } else {
                var a = 0.38;
                me.lad.moveTo(p0[0], p0[1]).lineTo(p0[0] + (p1[0] - p0[0]) * a, p0[1] + (p1[1] - p0[1]) * a);
                me.lad.moveTo(p1[0], p1[1]).lineTo(p1[0] - (p1[0] - p0[0]) * a, p1[1] - (p1[1] - p0[1]) * a);
            }
            if (el != 0 and math.mod(el, 10) == 0 and li < size(me.labels) and p0[0] > 0 and p0[0] < W and p0[1] > 0 and p0[1] < H) {
                me.labels[li].setTranslation(p0[0] - 6, p0[1]);
                me.labels[li].setText(sprintf("%d", abs(el)));
                me.labels[li].show();
                li += 1;
            }
        }
        var pn = proj([1, 0, 0]);
        me.nose.setVisible(pn != nil);
        if (pn != nil) me.nose.setTranslation(pn[0], pn[1]);
        var al = num("/fdm/jsbsim/aero/alpha-deg") * D2R; var be = num("/fdm/jsbsim/aero/beta-deg") * D2R;
        var pf = (num("/velocities/airspeed-kt") > 40) ? proj([math.cos(al) * math.cos(be), math.sin(be), math.sin(al) * math.cos(be)]) : nil;
        me.fpm.setVisible(pf != nil);
        if (pf != nil) me.fpm.setTranslation(pf[0], pf[1]);
        var sx = cx - 0.30 * W; var ax = cx + 0.30 * W;
        if (W != me.lastw) {
            me.boxes.reset();
            me.boxes.rect(sx - 90, cy - 18, 96, 36);
            me.boxes.rect(ax - 6, cy - 18, 110, 36);
            me.lastw = W;
        }
        me.spd.setTranslation(sx, cy); me.spd.setText(sprintf("%d", num("/velocities/airspeed-kt")));
        me.alt.setTranslation(ax, cy); me.alt.setText(sprintf("%d", num("/position/altitude-ft")));
        me.alt2.setTranslation(ax, cy + 34); me.alt2.setText(sprintf("VS %+d", num("/velocities/vertical-speed-fps") * 60));
        var look = math.mod(A / D2R - num("/environment/magnetic-variation-deg") + 720, 360);
        me.hdg.setTranslation(cx, 0.08 * H); me.hdg.setText(sprintf("%03d", look));
        me.info.setTranslation(sx - 90, cy + 34);
        me.info.setText(sprintf("M %.2f\nG %.1f\nAOA %.0f", num("/velocities/mach"), num("/fdm/jsbsim/accelerations/Nz", 1), num("/fdm/jsbsim/aero/alpha-deg")));
    },
};
'''


def nasal(spec):
    c = spec["cockpit"]
    screens = ", ".join('["%s", "%s", %d, %d]' % (o, p, w, h) for o, p, w, h in c["displays"])
    return NASAL % dict(title=spec["title"], neng=max(1, len(spec["engines"])), electric=1 if spec.get("electric") else 0,
                        maxrpm=int(spec.get("max_rpm", 2700)), screens=screens,
                        hmd=1 if spec["name"] in HMD else 0, hmd_code=HMD_NAS if spec["name"] in HMD else "",
                        xvs_vfov=spec.get("xvs", {}).get("vfov", 15.0), xvs_es=spec.get("xvs", {}).get("es", 0.0))
