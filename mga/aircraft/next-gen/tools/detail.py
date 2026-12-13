"""Engine detail for the next-gen jets (Dec 10 2026): intakes with real lips and dark ducts that end at an engine
face, and nozzles with liners, throats and turbine faces, in place of the first round's boxes and plain tubes.
Model axes: X aft, Y right, Z up, metres. Every shape is a generic engineering form (caret, scoop, round
convergent-divergent, 2D, trench); sizes come from each jet's existing layout, not from any drawing."""
import math

from aclib import Obj, loft, ring_x, DARK, METAL, EXHAUST, DUCT, BURNT, FLAT_2SIDED


def _poly(obj, pts, mat):
    obj.face([obj.add_v(p) for p in pts], mat, FLAT_2SIDED)


def _rect(x, y, z, w, h, xo=(0, 0, 0, 0)):
    """Rectangle facing along X; xo = x offsets of the corners (bottom-left, bottom-right, top-right, top-left),
    'left' meaning -Y. Used to rake inlet lips."""
    pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    return [(x + xo[i], y + py, z + pz) for i, (py, pz) in enumerate(pts)]


def _sub(ring, n):
    """Subdivide a closed ring so each side has n segments (smoother lofts and lips)."""
    out = []
    for i in range(len(ring)):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        for k in range(n):
            t = k / n
            out.append(tuple(a[j] + (b[j] - a[j]) * t for j in range(3)))
    return out


def scoop(lip, duct, x, y, z, w, h, depth, skin, rake=(0, 0, 0, 0), lip_t=0.035, cowl=0.9, throat=0.7,
          face=None, aft=(0, 0, 1.0)):
    """A forward-facing inlet: a lip of real thickness around the mouth, a cowl that runs aft into the skin,
    and a dark duct that narrows to the engine face `depth` metres in. aft = (dy, dz, scale) moves and shrinks
    the cowl's aft end so it sinks into the fuselage instead of ending in the open. rake = x offsets of the corners
    (bottom-left, bottom-right, top-right, top-left) for caret or swept lips. face = (y, z) the duct bends
    toward (the engine centreline); defaults to straight back."""
    fy, fz = face if face else (y, z)
    mouth = _sub(_rect(x, y, z, w, h, rake), 3)
    outer = _sub(_rect(x + 0.02, y, z, w + 2 * lip_t, h + 2 * lip_t, rake), 3)
    aft_r = _sub(_rect(x + cowl, y + aft[0], z + aft[1], (w + 2 * lip_t) * aft[2], (h + 2 * lip_t) * aft[2],
                       [r * 0.3 for r in rake]), 3)
    loft(lip, [mouth, outer], METAL, cap_start=False, cap_end=False)          # the lip face
    loft(lip, [outer, aft_r], skin, cap_start=False, cap_end=False)             # cowl back into the skin
    inner = _sub(_rect(x + depth, fy, fz, w * throat, h * throat), 3)
    mid = _sub(_rect(x + depth * 0.45, (y + fy) / 2, (z + fz) / 2, w * (1 + throat) / 2, h * (1 + throat) / 2,
                     [r * 0.5 for r in rake]), 3)
    loft(duct, [mouth, mid, inner], DUCT, cap_start=False, cap_end=True)       # duct ending at the engine face
    # fan or compressor face: a hub and a ring of blade shadows, just visible down the duct
    r = min(w, h) * throat * 0.42
    hub = [(x + depth - 0.01, fy + r * 0.35 * math.cos(a), fz + r * 0.35 * math.sin(a))
           for a in [2 * math.pi * k / 10 for k in range(10)]]
    _poly(duct, hub, METAL)


def cd_nozzle(shell, liner, x0, x1, y, z, r0, r1, teeth=7, tooth=0.10, skin=EXHAUST, n=None):
    """Round convergent-divergent nozzle: outer petals from the airframe (r0 at x0) to the exit (r1 at x1) with
    a saw-tooth trailing edge, a heat-tinted divergent liner down to the throat, and the turbine face beyond."""
    n = n or 2 * teeth
    def ring(xx, rr, saw=False):
        pts = []
        for k in range(n):
            a = 2 * math.pi * k / n
            xk = xx - (tooth if (saw and k % 2) else 0)
            pts.append((xk, y + rr * math.cos(a), z + rr * math.sin(a)))
        return pts
    L = x1 - x0
    loft(shell, [ring(x0, r0), ring(x0 + 0.55 * L, (r0 + r1) / 2 + 0.01), ring(x1, r1, True)], skin, cap_start=False, cap_end=False)
    rin = r1 * 0.94
    loft(liner, [ring(x1 - 0.005, rin, True), ring(x1 - 0.45 * L, r1 * 0.74), ring(x1 - 0.8 * L, r1 * 0.70)], BURNT,
         cap_start=False, cap_end=False)
    face = ring(x1 - 0.8 * L - 0.02, r1 * 0.70)
    _poly(liner, face, DUCT)
    hub = ring(x1 - 0.8 * L - 0.005, r1 * 0.22)
    _poly(liner, hub, METAL)                                         # tail cone of the turbine


def nozzle_2d(shell, liner, x0, x1, y, z, w0, h0, w, h, flap=0.25, skin=EXHAUST):
    """Rectangular (2D) nozzle: walls from the airframe to the exit, the upper flap running past the lower one
    (a short beaver-tail, as on low-observable designs), burnt liner and a dark exit face."""
    a = _sub(_rect(x0, y, z, w0, h0), 2)
    b = _sub(_rect(x1, y, z, w, h, (0, 0, flap, flap)), 2)
    loft(shell, [a, b], skin, cap_start=False, cap_end=False)
    li = _sub(_rect(x1 - 0.005, y, z, w * 0.92, h * 0.8, (0, 0, flap, flap)), 2)
    th = _sub(_rect(x1 - 0.6 * (x1 - x0), y, z, w * 0.85, h * 0.45), 2)
    loft(liner, [li, th], BURNT, cap_start=False, cap_end=True)


def top_z(objs, x, y):
    """Height of the highest skin above (x, y): ray-cast down through the given objects' faces."""
    best = None
    for o in objs:
        for _, m, ix in o.f:
            P = [o.v[i] for i in ix]
            for k in range(1, len(P) - 1):
                a, b, c = P[0], P[k], P[k + 1]
                den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
                if abs(den) < 1e-12: continue
                w0 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / den
                w1 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                w2 = 1 - w0 - w1
                if min(w0, w1, w2) < -1e-6: continue
                z = w0 * a[2] + w1 * b[2] + w2 * c[2]
                if best is None or z > best: best = z
    return best


def trench(shell, liner, x0, x1, y, w, skin_objs, depth=0.12):
    """Top-surface exhaust trench (flying-wing bombers): a dark slot exit at the front, a heat-tinted deck
    running aft between low side walls, so the hot gas is hidden from below. Follows the skin of skin_objs."""
    def zz(x):
        v = [top_z(skin_objs, x, y + s_ * w / 2) for s_ in (-1, 1)]
        return max(v) if None not in v else None
    z0 = zz(x0)
    while zz(x1) is None and x1 > x0 + 0.3:   # stop the deck at the trailing edge
        x1 -= 0.05
    z1 = zz(x1)
    deck = [(x0, y - w / 2, z0 - depth), (x1, y - w / 2, z1 + 0.005), (x1, y + w / 2, z1 + 0.005), (x0, y + w / 2, z0 - depth)]
    _poly(liner, deck, BURNT)
    for sgn in (-1, 1):
        wall = [(x0, y + sgn * w / 2, z0 - depth), (x1, y + sgn * w / 2, z1), (x1, y + sgn * w / 2, z1 + 0.05), (x0, y + sgn * w / 2, z0 + 0.08)]
        _poly(shell, wall, EXHAUST)
    slot = [(x0, y - w / 2, z0 - depth), (x0, y + w / 2, z0 - depth), (x0, y + w / 2, z0 + 0.08), (x0, y - w / 2, z0 + 0.08)]
    _poly(liner, slot, DUCT)
    lip = [(x0 - 0.35, y - w / 2 - 0.05, z0 + 0.03), (x0 - 0.35, y + w / 2 + 0.05, z0 + 0.03), (x0, y + w / 2, z0 + 0.08), (x0, y - w / 2, z0 + 0.08)]
    _poly(shell, lip, EXHAUST)


def pod(shell, inner, x0, x1, y, z, r, skin):
    """Turbofan pod front and back for an underwing or pylon engine: inlet lip ring, dark fan face with a
    spinner, and at the back a bypass exit with the core nozzle and plug."""
    n = 16
    def ring(xx, rr):
        return [(xx, y + rr * math.cos(2 * math.pi * k / n), z + rr * math.sin(2 * math.pi * k / n)) for k in range(n)]
    loft(shell, [ring(x0 - 0.02, r * 0.86), ring(x0 - 0.01, r * 1.01), ring(x0 + 0.12, r * 1.02)], METAL, cap_start=False, cap_end=False)
    loft(inner, [ring(x0 - 0.01, r * 0.86), ring(x0 + 0.45, r * 0.84)], DUCT, cap_start=False, cap_end=True)
    loft(inner, [ring(x0 + 0.44, r * 0.30), ring(x0 + 0.20, 0.02)], METAL, cap_start=True, cap_end=False)   # spinner
    loft(inner, [ring(x1, r * 0.52), ring(x1 - 0.5, r * 0.48)], DUCT, cap_start=False, cap_end=True)        # bypass exit
    loft(shell, [ring(x1 - 0.05, r * 0.36), ring(x1 + 0.55, r * 0.30)], BURNT, cap_start=False, cap_end=False)  # core nozzle
    loft(inner, [ring(x1 + 0.4, r * 0.26), ring(x1 + 0.95, 0.02)], BURNT, cap_start=True, cap_end=False)     # plug
