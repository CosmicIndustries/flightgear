"""Cockpit panel art for the Cosmic concept jets (Cosmic Industries, Dec 2026).

Draws the textures the cockpits use: switch panels for the consoles, display bezels with
their soft keys, the lower panel, the airliner glareshield (autopilot), overhead and pedestal,
and still pictures of each display page (shown until the live displays start, and in the
build previews). Everything is drawn here with PIL, so the art is ours to publish."""
import math, random
from PIL import Image, ImageDraw, ImageFont

FD = "/usr/share/fonts/truetype/dejavu/"
def font(sz, bold=True, mono=False):
    n = ("DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf") if mono else ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    return ImageFont.truetype(FD + n, sz)

PLATE = (44, 46, 49); PLATE_D = (34, 35, 38); EDGE = (70, 73, 77); LEG = (226, 228, 224)
SCREW = (92, 95, 99); GRN = (60, 230, 110); AMB = (255, 176, 40); RED = (230, 60, 50); CYAN = (70, 220, 235)
MAG = (230, 90, 230); WHITE = (235, 238, 240)


def plate(d, box, title=None, rnd=None):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=PLATE, outline=EDGE, width=2)
    for sx, sy in ((x0 + 7, y0 + 7), (x1 - 7, y0 + 7), (x0 + 7, y1 - 7), (x1 - 7, y1 - 7)):
        d.ellipse((sx - 3, sy - 3, sx + 3, sy + 3), fill=SCREW); d.line((sx - 2, sy, sx + 2, sy), fill=PLATE_D)
    if title:
        d.text(((x0 + x1) / 2, y0 + 13), title, font=font(13), fill=LEG, anchor="mm")


def toggle(d, x, y, label=None, up=True, guard=False):
    if guard:
        d.rectangle((x - 13, y - 20, x + 13, y + 20), fill=(170, 30, 25), outline=(90, 10, 10))
        for k in range(-20, 20, 8): d.line((x - 13, y + k, x + 13, y + k + 8), fill=(40, 40, 40), width=3)
    d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(150, 152, 156), outline=(40, 40, 42), width=2)
    d.line((x, y, x, y + (-16 if up else 16)), fill=(205, 207, 210), width=5)
    d.ellipse((x - 4, y + (-20 if up else 12), x + 4, y + (-12 if up else 20)), fill=(225, 226, 228))
    if label: d.text((x, y + 30), label, font=font(11), fill=LEG, anchor="mm")


def knob(d, x, y, r=16, label=None, pos=0.3, marks=("OFF", "ON")):
    for k, m in enumerate(marks):
        a = math.radians(-135 + 270 * k / max(1, len(marks) - 1))
        d.text((x + (r + 16) * math.sin(a), y - (r + 12) * math.cos(a)), m, font=font(9), fill=LEG, anchor="mm")
    d.ellipse((x - r, y - r, x + r, y + r), fill=(18, 18, 20), outline=(85, 88, 92), width=2)
    a = math.radians(-135 + 270 * pos)
    d.line((x, y, x + (r - 3) * math.sin(a), y - (r - 3) * math.cos(a)), fill=WHITE, width=3)
    if label: d.text((x, y + r + 14), label, font=font(11), fill=LEG, anchor="mm")


def button(d, x, y, w=38, h=26, top="", bot="", lit=None):
    d.rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), fill=(22, 23, 25), outline=(95, 98, 102), width=2)
    if top: d.text((x, y - h / 4 + 1), top, font=font(9), fill=lit or (150, 150, 150), anchor="mm")
    if bot: d.text((x, y + h / 4), bot, font=font(9), fill=(150, 150, 150), anchor="mm")


def annun(d, x, y, txt, col, w=52, h=20):
    d.rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), fill=tuple(int(c * 0.35) for c in col), outline=(20, 20, 20))
    d.text((x, y), txt, font=font(10), fill=col, anchor="mm")


# ------------------------------------------------------------------ consoles
CONSOLE_L = [("FUEL", [("tog", "BOOST", True), ("tog", "XFEED", False), ("knob", "TANK", ("INT", "WING", "EXT"))]),
             ("ENGINE", [("tog", "START", False), ("tog", "IGN", True), ("guard", "FUEL", True)]),
             ("COMM", [("knob", "VOL 1", ("0", "10")), ("knob", "VOL 2", ("0", "10")), ("tog", "SQL", True)]),
             ("FLT CTRL", [("tog", "TRIM", True), ("button", "AP", None), ("button", "FBW RST", None)]),
             ("LIGHTS", [("knob", "PANEL", ("OFF", "BRT")), ("knob", "FLOOD", ("OFF", "BRT")), ("tog", "NVG", False)])]
CONSOLE_R = [("ELEC", [("tog", "BATT", True), ("tog", "GEN 1", True), ("tog", "GEN 2", True)]),
             ("ECS", [("knob", "TEMP", ("C", "H")), ("knob", "FLOW", ("LO", "HI")), ("tog", "OXY", True)]),
             ("SENSORS", [("tog", "RADAR", True), ("tog", "IRST", True), ("tog", "EOTS", False)]),
             ("DEFENSE", [("guard", "JETT", False), ("tog", "CMDS", True), ("knob", "MODE", ("OFF", "SEMI", "AUTO"))]),
             ("NAV", [("knob", "NAV", ("INS", "GPS", "BLND")), ("tog", "TACAN", True), ("tog", "IFF", True)])]


def console(sections, w=420, h=1100, seed=1):
    """A console top seen from above: forward edge at the top of the image."""
    im = Image.new("RGB", (w, h), PLATE_D); d = ImageDraw.Draw(im)
    n = len(sections); sh = h / n
    for i, (title, items) in enumerate(sections):
        y0 = i * sh
        plate(d, (6, y0 + 4, w - 6, y0 + sh - 4), title)
        for k, it in enumerate(items):
            x = w * (k + 1) / (len(items) + 1); y = y0 + sh * 0.55
            if it[0] == "tog": toggle(d, x, y, it[1], it[2])
            elif it[0] == "guard": toggle(d, x, y, it[1], it[2], guard=True)
            elif it[0] == "knob": knob(d, x, y, 18, it[1], 0.5, it[2])
            elif it[0] == "button": button(d, x, y, 54, 34, it[1], "ON" if it[1] == "AP" else "", GRN if it[1] == "AP" else None)
    return im


def lower_panel(w=1024, h=420, kind="fighter"):
    """Panel below the displays: gear handle placard, master arm, caution lights."""
    im = Image.new("RGB", (w, h), PLATE_D); d = ImageDraw.Draw(im)
    plate(d, (6, 6, w * 0.30, h - 6), "LANDING GEAR")
    for k, t in enumerate(("NOSE", "LEFT", "RIGHT")):
        annun(d, 40 + w * 0.30 * (k + 0.5) / 3.3, h * 0.25, t, GRN, 64)
    d.text((w * 0.15, h * 0.88), "DN LOCK REL", font=font(11), fill=LEG, anchor="mm")
    plate(d, (w * 0.31, 6, w * 0.69, h - 6), "CAUTION / WARNING")
    names = [("MASTER CAUT", AMB), ("FIRE", RED), ("FUEL LOW", AMB), ("HYD", AMB), ("OXY", AMB), ("GEN", AMB),
             ("CANOPY", RED), ("FBW", AMB), ("BRAKES", AMB)]
    for k, (t, c) in enumerate(names):
        x = w * 0.31 + (w * 0.38) * ((k % 3) + 0.5) / 3; y = h * (0.28 + 0.22 * (k // 3))
        annun(d, x, y, t, c, 108, 30)
    if kind == "fighter":
        plate(d, (w * 0.70, 6, w - 6, h - 6), "ARMAMENT")
        toggle(d, w * 0.78, h * 0.45, "MASTER ARM", False, guard=True)
        toggle(d, w * 0.90, h * 0.45, "LASER", False)
        button(d, w * 0.84, h * 0.80, 90, 36, "EMER JETT", "", RED)
    else:
        plate(d, (w * 0.70, 6, w - 6, h - 6), "EXTERIOR / ANTI-ICE")
        for k, t in enumerate(("PITOT", "STROBE", "BEACON", "LANDING")):
            toggle(d, w * (0.745 + 0.07 * k), h * 0.45, t, k < 2)
        button(d, w * 0.84, h * 0.80, 90, 36, "WIPER", "")
    return im


def bezel(w_px, h_px, apertures, keys=5):
    """Display surround: dark frame with soft keys along the top and bottom of each aperture.
    apertures: list of (x0, y0, x1, y1) in pixels (the live displays sit over these)."""
    im = Image.new("RGB", (w_px, h_px), (28, 29, 31)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w_px - 1, h_px - 1), outline=EDGE, width=4)
    for x0, y0, x1, y1 in apertures:
        d.rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), fill=(5, 6, 8), outline=(60, 62, 66), width=2)
        for k in range(keys):
            x = x0 + (x1 - x0) * (k + 0.5) / keys
            for y in (y0 - 22, y1 + 22):
                if y > 12 and y < h_px - 12: button(d, x, y, 34, 18)
        for k in range(4):
            y = y0 + (y1 - y0) * (k + 0.5) / 4
            for x in (x0 - 22, x1 + 22):
                if x > 12 and x < w_px - 12: button(d, x, y, 18, 30)
    return im


def mcp(w=1600, h=150):
    """Airliner glareshield autopilot panel (mode control panel)."""
    im = Image.new("RGB", (w, h), (52, 54, 57)); d = ImageDraw.Draw(im)
    plate(d, (4, 4, w - 4, h - 4))
    blocks = [("IAS/MACH", "250"), ("HDG", "360"), ("ALT", "12000"), ("V/S", "+0000")]
    for k, (t, v) in enumerate(blocks):
        x = w * (0.16 + 0.22 * k)
        d.text((x, 26), t, font=font(16), fill=LEG, anchor="mm")
        d.rectangle((x - 70, 42, x + 70, 82), fill=(10, 10, 10)); d.text((x, 62), v, font=font(30, mono=True), fill=AMB, anchor="mm")
        knob(d, x, 115, 18, None, 0.4, ())
        for j, b in enumerate(("SEL", "HOLD")):
            button(d, x + (j * 2 - 1) * 105, 100, 60, 30, b)
    for k, b in enumerate(("FD", "A/THR")):
        button(d, w * 0.035, 45 + k * 55, 64, 36, b, "", GRN)
    for k, b in enumerate(("LNAV", "VNAV", "APP")):
        button(d, w * 0.905, 30 + k * 42, 64, 32, b, "", GRN if k == 0 else None)
    for k, b in enumerate(("AP 1", "AP 2")):
        button(d, w * 0.965, 45 + k * 55, 52, 40, b, "", GRN if k == 0 else None)
    return im


def overhead(w=1200, h=600):
    im = Image.new("RGB", (w, h), PLATE_D); d = ImageDraw.Draw(im)
    secs = [("ELEC", 4), ("HYD", 3), ("FUEL", 4), ("AIR", 3), ("ANTI-ICE", 3), ("LIGHTS", 5)]
    x = 6
    for t, n in secs:
        ww = (w - 12) * n / 22
        plate(d, (x, 6, x + ww - 4, h - 6), t)
        for k in range(n):
            cx = x + ww * (k + 0.5) / n
            button(d, cx, h * 0.30, 54, 40, "ON" if k % 2 == 0 else "AUTO", "", GRN if k % 3 == 0 else None)
            toggle(d, cx, h * 0.65, ("1", "2", "3", "4", "5")[k])
        x += ww
    return im


def pedestal(w=600, h=900, cdu=True):
    im = Image.new("RGB", (w, h), PLATE_D); d = ImageDraw.Draw(im)
    if cdu:
        for k in range(2):
            x0 = 10 + k * w / 2; x1 = x0 + w / 2 - 20
            plate(d, (x0, 10, x1, h * 0.52), "FMS %d" % (k + 1))
            d.rectangle((x0 + 20, 40, x1 - 20, 200), fill=(6, 8, 10))
            for j, t in enumerate(("ROUTE", "LEGS", "PERF", "PROG")):
                d.text((x0 + 30, 52 + j * 36), t, font=font(14, mono=True), fill=GRN if j else WHITE)
            for r in range(5):
                for c in range(5):
                    button(d, x0 + 40 + c * (x1 - x0 - 60) / 4.4, 240 + r * 42, 40, 30, "ABCDEFGHIJKLMNOPQRSTUVWXY"[r * 5 + c])
    plate(d, (10, h * 0.55, w - 10, h - 10), "RADIO / TRANSPONDER")
    for k in range(2):
        x = w * (0.28 + 0.44 * k)
        d.rectangle((x - 110, h * 0.62, x + 110, h * 0.68), fill=(6, 8, 10))
        d.text((x, h * 0.65), "121.500" if k == 0 else "XPDR 7000", font=font(22, mono=True), fill=AMB, anchor="mm")
        knob(d, x, h * 0.80, 26, None, 0.3, ())
    return im


def ga_panel(w=1400, h=500):
    """Right-hand side of a light aircraft panel: switch row, breakers, placard."""
    im = Image.new("RGB", (w, h), (40, 41, 44)); d = ImageDraw.Draw(im)
    plate(d, (6, 6, w * 0.55, h * 0.45), "MOTORS / BATTERY")
    for k, t in enumerate(("MASTER", "BUS A", "BUS B", "CRUISE L", "CRUISE R", "HLP")):
        toggle(d, 50 + k * (w * 0.5) / 6, h * 0.22, t)
    plate(d, (w * 0.56, 6, w - 6, h * 0.45), "CIRCUIT BREAKERS")
    for r in range(2):
        for c in range(9):
            x = w * 0.59 + c * (w * 0.39) / 9; y = h * (0.15 + 0.15 * r)
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(25, 25, 25), outline=(120, 120, 120))
    plate(d, (6, h * 0.48, w - 6, h - 6), None)
    d.text((w / 2, h * 0.62), "X-57 MAXWELL  -  NASA DISTRIBUTED ELECTRIC PROPULSION", font=font(20), fill=LEG, anchor="mm")
    d.text((w / 2, h * 0.80), "Flight test aircraft. Concept model by Cosmic Industries.", font=font(16, False), fill=(180, 180, 180), anchor="mm")
    return im


# ------------------------------------------------------------------ still display pages
def _att(d, cx, cy, r, pitch=3.0, roll=-8.0):
    """Attitude ball inside a square of half-size r."""
    ppd = r / 25.0
    a = math.radians(-roll)   # bank left: horizon turns clockwise on the display
    def tr(x, y):
        y = y + pitch * ppd
        return (cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a))
    big = 4 * r
    d.polygon([tr(-big, -big), tr(big, -big), tr(big, 0), tr(-big, 0)], fill=(40, 105, 190))
    d.polygon([tr(-big, 0), tr(big, 0), tr(big, big), tr(-big, big)], fill=(125, 80, 40))
    d.line([tr(-big, 0), tr(big, 0)], fill=WHITE, width=3)
    for p in range(-20, 25, 5):
        if p == 0: continue
        l = r * (0.30 if p % 10 == 0 else 0.15)
        d.line([tr(-l, -p * ppd), tr(l, -p * ppd)], fill=WHITE, width=2)
        if p % 10 == 0:
            d.text(tr(-l - 18, -p * ppd), str(abs(p)), font=font(14), fill=WHITE, anchor="mm")
    # aircraft symbol
    d.line((cx - r * 0.45, cy, cx - r * 0.15, cy), fill=AMB, width=6); d.line((cx + r * 0.15, cy, cx + r * 0.45, cy), fill=AMB, width=6)
    d.rectangle((cx - 4, cy - 4, cx + 4, cy + 4), fill=AMB)


def page(kind, w=640, h=512, title=""):
    im = Image.new("RGB", (w, h), (4, 6, 10)); d = ImageDraw.Draw(im)
    if kind in ("pfd", "isfd"):
        cx, cy, r = w * 0.5, h * 0.47, min(w, h) * (0.34 if kind == "pfd" else 0.40)
        _att(d, cx, cy, r)
        im2 = Image.new("RGB", (w, h), (4, 6, 10)); m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rectangle((cx - r, cy - r, cx + r, cy + r), fill=255)
        im = Image.composite(im, im2, m); d = ImageDraw.Draw(im)
        for x, v, t in ((cx - r - 62, "450", "KT"), (cx + r + 70, "25000", "FT")):
            d.rectangle((x - 52, cy - 22, x + 52, cy + 22), fill=(0, 0, 0), outline=WHITE, width=2)
            d.text((x, cy), v, font=font(24, mono=True), fill=WHITE, anchor="mm")
            d.text((x, cy - 40), t, font=font(14), fill=CYAN, anchor="mm")
        d.text((cx, cy + r + 26), "HDG 360", font=font(22, mono=True), fill=GRN, anchor="mm")
        if kind == "pfd":
            d.text((cx - r - 62, cy + 60), "M 0.78", font=font(18, mono=True), fill=GRN, anchor="mm")
            d.text((cx - r - 62, cy + 90), "G 1.0", font=font(18, mono=True), fill=GRN, anchor="mm")
            d.text((cx + r + 70, cy + 60), "VS +0", font=font(18, mono=True), fill=GRN, anchor="mm")
    elif kind in ("nav", "tsd"):
        cx, cy, R = w / 2, h * 0.62, h * 0.48
        for rr in (R, R * 0.66, R * 0.33):
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(80, 140, 160), width=2)
        for k in range(36):
            a = math.radians(k * 10); l = 16 if k % 3 == 0 else 8
            d.line((cx + R * math.sin(a), cy - R * math.cos(a), cx + (R - l) * math.sin(a), cy - (R - l) * math.cos(a)), fill=WHITE, width=2)
            if k % 3 == 0:
                d.text((cx + (R - 30) * math.sin(a), cy - (R - 30) * math.cos(a)), "N" if k == 0 else str(k), font=font(16), fill=WHITE, anchor="mm")
        d.polygon([(cx, cy - 16), (cx - 12, cy + 14), (cx, cy + 6), (cx + 12, cy + 14)], fill=AMB)
        d.text((10, 10), "GS 450", font=font(20, mono=True), fill=GRN)
        d.text((w - 10, 10), "40 NM", font=font(20, mono=True), fill=CYAN, anchor="ra")
        # no made-up contacts: the live page plots only real AI and multiplayer traffic
    elif kind in ("eng", "eicas"):
        n = 2
        for k in range(n):
            x0 = w * (0.12 + 0.40 * k)
            for j, (t, v) in enumerate((("THR", 0.72), ("N2", 0.86), ("FF", 0.55))):
                x = x0 + j * w * 0.12; y0, y1 = h * 0.12, h * 0.62
                d.rectangle((x - 16, y0, x + 16, y1), outline=WHITE, width=2)
                d.rectangle((x - 14, y1 - (y1 - y0) * v, x + 14, y1 - 2), fill=GRN)
                d.text((x, y1 + 18), t, font=font(14), fill=CYAN, anchor="mm")
        d.text((w * 0.05, h * 0.78), "FUEL 18400 LB", font=font(24, mono=True), fill=WHITE)
        d.text((w * 0.05, h * 0.88), "GEAR UP  FLAPS 0", font=font(22, mono=True), fill=GRN)
    elif kind == "xvs":
        d.rectangle((0, 0, w, h * 0.55), fill=(60, 95, 140)); d.rectangle((0, h * 0.55, w, h), fill=(70, 80, 55))
        d.text((w / 2, h * 0.1), "XVS", font=font(22), fill=GRN, anchor="mm")
    if title: d.text((w / 2, h - 14), title, font=font(13), fill=(120, 130, 140), anchor="mm")
    return im
