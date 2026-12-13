#!/usr/bin/env python3
"""Ground-attitude test for the Skymaster UVJ, with the boom joint deflected.

For each joint setting (yaw, pitch) the tail is moved exactly as the FlightGear model
animates it, then the whole aircraft is pitched nose-up about the main-wheel contact
in steps. Prints each part's height above the ground and writes a point sample
(CSV) for the side-view plots. Pure Python, no packages.

Usage: ground_test_uvj.py Cessna337_Skymaster-UVJ.ac OUT_PREFIX
"""
import math, sys

JX, JY, JZ = 2.20, 1.525, 0.55
STAB_ARM = 2.92
MAIN_X, MAIN_Z = 0.803, -1.333          # main-wheel contact (JSBSim gear location)
RIGHT = {"ColaDER_aft", "TimonDER", "AntiestaticaTimonDER", "LuzNAV_Timon"}
LEFT = {"ColaIZQ_aft", "TimonIZQ", "AntiestaticaTimonIZQ"}
STAB = {"EstabH", "Elevador_01", "Elevador_02"}
GEAR = ("Rueda", "Tren", "CompTren")
JOINTS = [(0, 0), (0, -5), (0, -8), (0, -15), (0, 20), (20, 0), (-20, -5)]   # (yaw deg, pitch deg)
ANGLES = [0, 4, 8, 10, 12, 14, 16]
REPORT = {"tail booms": RIGHT | LEFT | {"ColaDER_fwd", "ColaIZQ_fwd"}, "stab+elevator": STAB,
          "fuselage": {"Fuselaje"}, "rear prop": {"HeliceTRAS_01", "HeliceTRAS_02", "HeliceTRAS_03",
                                                  "HeliceTRAS_04", "GiroHeliceTRAS_01", "GiroHeliceTRAS_02"},
          "wing+flaps": {"Alas", "Flaps_01", "Flaps_02", "Flaps_03", "Flaps_04"},
          "front prop": {"HeliceDEL_01", "HeliceDEL_02", "HeliceDEL_03", "HeliceDEL_04",
                         "GiroHeliceDEL_01", "GiroHeliceDEL_02"}}
PLOT_ANGLES = (0, 8, 12)


def load(path):
    L = open(path, errors="replace").read().splitlines()
    objs, i, name = {}, 0, None
    while i < len(L):
        t = L[i].split()
        if t and t[0] == "name":
            name = t[1].strip('"')
        elif t and t[0] == "numvert":
            n = int(t[1])
            vs = []
            for j in range(n):
                x, y, z = map(float, L[i + 1 + j].split()[:3])
                vs.append((x, -z, y))
            objs.setdefault(name, []).extend(vs)
            i += n
        i += 1
    return objs


def joint(p, name, yaw, pitch):
    x, y, z = p
    a = math.radians(yaw)
    if name in RIGHT or name in LEFT:
        cy = JY if name in RIGHT else -JY
        dx, dy = x - JX, y - cy                   # rotate about +z (aft goes to +y)
        x, y = JX + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)
    elif name in STAB:
        x, y = x - STAB_ARM * (1 - math.cos(a)), y + STAB_ARM * math.sin(a)
    else:
        return p
    b = math.radians(pitch)                       # + = tail up
    dx, dz = x - JX, z - JZ
    return (JX + dx * math.cos(b) - dz * math.sin(b), y, JZ + dx * math.sin(b) + dz * math.cos(b))


def nose_up(p, deg):
    a = math.radians(deg)
    dx, dz = p[0] - MAIN_X, p[2] - MAIN_Z
    return (MAIN_X + dx * math.cos(a) + dz * math.sin(a), p[1], -dx * math.sin(a) + dz * math.cos(a))


def main():
    objs = load(sys.argv[1])
    out = sys.argv[2]
    pts = {}
    summary = open(out + "-summary.txt", "w")

    def say(s):
        print(s); summary.write(s + "\n")

    groups = {}
    for n in objs:
        g = next((k for k, v in REPORT.items() if n in v), None)
        if any(n.startswith(p) for p in GEAR):
            g = "gear"
        groups[n] = g or "other"
    say("Skymaster UVJ ground-attitude test: pitch nose-up about the mains (x %.2f m, ground z %.3f m)" % (MAIN_X, MAIN_Z))
    say("heights are the lowest point of each part above the ground, m (negative = below ground)")
    for yaw, pitch in JOINTS:
        say("\njoint yaw %+d deg, pitch %+d deg (%s)" % (yaw, pitch, "tail up" if pitch > 0 else "tail down" if pitch < 0 else "neutral"))
        say("  %-5s %-24s %s" % ("pitch", "first to touch", "  ".join("%-12s" % k for k in REPORT)))
        moved = {n: [joint(p, n, yaw, pitch) for p in vs] for n, vs in objs.items()}
        for deg in ANGLES:
            low = {}
            for n, vs in moved.items():
                g = groups[n]
                if g == "gear":
                    continue
                pv = [nose_up(p, deg) for p in vs]
                h = min(p[2] for p in pv)
                if g not in low or h < low[g][0]:
                    low[g] = (h, n)
                if deg in PLOT_ANGLES:
                    pts.setdefault((yaw, pitch, deg), []).extend((p[0], p[2], g) for p in pv[::3])
            first = min(low.items(), key=lambda kv: kv[1][0])
            hit = "%s %s" % (first[0], "SCRAPES" if first[1][0] < 0 else "%.2f m" % first[1][0])
            say("  %-5s %-24s %s" % ("%d" % deg, hit, "  ".join("%-12.2f" % low[k][0] for k in REPORT)))
    summary.close()
    plot(pts, out + "-sideviews.png")


def plot(pts, path):
    """Side views, one row per joint setting, columns = nose-up angle. Red = below ground."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("no PIL, skipping plots"); return
    W, H, S = 520, 190, 52.0             # panel size px, px per metre
    img = Image.new("RGB", (W * len(PLOT_ANGLES), H * len(JOINTS) + 30), "white")
    d = ImageDraw.Draw(img)
    for r, (yaw, pitch) in enumerate(JOINTS):
        for c, deg in enumerate(PLOT_ANGLES):
            ox, oy = c * W, 30 + r * H
            gy = oy + H - 30                       # ground line
            d.line([(ox, gy), (ox + W, gy)], fill=(139, 69, 19), width=2)
            for x, z, g in pts[(yaw, pitch, deg)]:
                px, py = ox + W / 2 + (x - 1.5) * S, gy - z * S
                col = (220, 30, 30) if z < -0.01 else (40, 90, 200) if g in ("tail booms", "stab+elevator") else (150, 150, 150)
                d.point((px, py), fill=col)
            d.text((ox + 6, oy + 4), "joint yaw %+d pitch %+d | nose-up %d deg" % (yaw, pitch, deg), fill="black")
            d.rectangle([ox, oy, ox + W - 1, oy + H - 1], outline=(200, 200, 200))
    d.text((6, 8), "Skymaster UVJ ground-attitude test: side views, tail in blue, anything below ground in red",
           fill="black")
    img.save(path)
    print("wrote", path)


if __name__ == "__main__":
    main()
