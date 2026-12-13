#!/usr/bin/env python3
"""Fly every Skymaster variant through the same offline JSBSim tests.

Usage: run_variants.py STOCK_CESSNA337_DIR BUILT_DIR WORK_DIR [variant ...]
BUILT_DIR must hold the output of build_uvj.py, build_jet.py and build_variants.py.
Per variant:
  top6k        level top speed at 6,000 ft, full power, best-power mixture, light (pilot + half fuel)
  top6k_gross  the same at the variant's max gross weight
  top16k       level top speed at 16,000 ft, light (shows the turbochargers)
  fishtail     UV joint +-20 deg at 0.5 Hz, 150 kt, light
  loop         loop on the UV joint from 150 kt, full power, light, pilot holds 3 g
  zgflip       zero-g back flip: pull up to 70 deg nose-up, push to 0 g, and once the
               nose has come over the top (back to 10 deg), full tail-up on the joint plus full
               up elevator for 12 s, then a recovery pilot levels off. 337 and 337J also
               fly zgflip_joint (joint only) and zgflip_elev (elevator only, no joint).
Writes a table to stdout.
"""
import json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import HERE, INIT, LOG, ev, run, col   # noqa: E402

PILOT, FUEL = 180, 450
LEAN16 = float(os.environ.get("LEAN16", "0.6"))   # best-power mixture at 16,000 ft (tests/engine_power.py)
LEAN6 = 0.85                                        # best-power mixture at 6,000 ft
LOGX = LOG + ["tests/phase", "jet/nozzle-deg", "propulsion/engine[1]/pitch-angle-rad", "propulsion/engine[0]/thrust-lbs", "propulsion/engine[1]/thrust-lbs", "inertia/weight-lbs",
        "propulsion/engine[0]/power-hp", "propulsion/engine[1]/power-hp", "propulsion/engine[0]/map-inhg"]


def variants(stock, built):
    meta = json.load(open(os.path.join(built, "variants.json")))
    V = {"337": dict(desc="Cessna 337 (stock FlightGear model): 2 x 210 hp, 4,200 lb", engines=2,
                     empty=2700, gross=4200, extra_lb=0,
                     fdm=os.path.join(stock, "Cessna337-JSBSim.xml"), uvj=os.path.join(built, "Cessna337-UVJ-JSBSim.xml"))}
    for vid, m in meta.items():
        V[vid] = dict(m, fdm=os.path.join(built, "Cessna337-%s-JSBSim.xml" % vid),
                      uvj=os.path.join(built, "Cessna337-%s-UVJ-JSBSim.xml" % vid))
    if os.path.exists(os.path.join(built, "Cessna337J-JSBSim.xml")):
        V["337J"] = dict(desc="Jet 337 concept: front IO-360 + 1,000 lbf rear turbojet", engines=2, empty=2700,
                         gross=4200, extra_lb=-225, fdm=os.path.join(built, "Cessna337J-JSBSim.xml"),
                         uvj=os.path.join(built, "Cessna337J-UVJ-JSBSim.xml"))
    return V


def setup(stock, built, work, V):
    shutil.rmtree(os.path.join(work, "aircraft"), ignore_errors=True)
    for vid, v in V.items():
        for ac, fdm, uvj in (("V" + vid, v["fdm"], False), ("V" + vid + "UVJ", v["uvj"], True)):
            d = os.path.join(work, "aircraft", ac)
            os.makedirs(os.path.join(d, "Systems"))
            os.makedirs(os.path.join(d, "Engines"))
            x = open(fdm).read()
            x = x.replace('<system file="crash-detect"/>', '<system file="fgprops"/>\n<system file="crash-detect"/>', 1)
            if uvj:
                x = re.sub(r'(<system file="uvjoint[^"]*"/>)', '<system file="uvjtest"/>\\n\\1', x, 1)
            else:
                x = x.replace("</flight_control>", '</flight_control>\n<system file="uvjtest"/>', 1)
            open(os.path.join(d, ac + ".xml"), "w").write(x)
            for f in os.listdir(os.path.join(built, "Systems")):   # joint systems, throttle lags
                shutil.copy(os.path.join(built, "Systems", f), os.path.join(d, "Systems"))
            for f in ("fgprops.xml", "uvjtest.xml"):
                shutil.copy(os.path.join(HERE, f), os.path.join(d, "Systems"))
            shutil.copy(os.path.join(stock, "Systems/crash-detect.xml"), os.path.join(d, "Systems"))
            for src in (os.path.join(stock, "Engines"), os.path.join(built, "Engines")):
                for f in os.listdir(src):
                    shutil.copy(os.path.join(src, f), os.path.join(d, "Engines"))
            for name, kts, alt, gamma in (("cruise150", 150, 6000, 0), ("alt16k", 140, 16000, 0)):
                open(os.path.join(d, name + ".xml"), "w").write(INIT % locals())
    open(os.path.join(work, "log.xml"), "w").write(
        '<?xml version="1.0"?>\n<output name="OUT.csv" type="CSV" rate="40">\n'
        + "".join("  <property>%s</property>\n" % p for p in LOGX) + "</output>\n")


def start(n, throttle, piston=True, mixture=1):
    s = []
    for i in range(n):
        s += [("fcs/mixture-cmd-norm[%d]" % i, mixture), ("fcs/advance-cmd-norm[%d]" % i, 1),
              ("fcs/throttle-cmd-norm[%d]" % i, throttle)]
    return s + ([("propulsion/magneto_cmd", 3)] if piston else []) + [("gear/gear-cmd-norm", 0)]


def evc(name, conds, sets, delay=None):
    """Event fired once when every condition line is true (after delay s, if given)."""
    c = "".join("        %s\n" % x for x in conds)
    st = "".join('      <set name="%s" value="%s"/>\n' % kv for kv in sets)
    d = "      <delay>%g</delay>\n" % delay if delay else ""
    return '    <event name="%s">\n      <condition>\n%s      </condition>\n%s%s    </event>\n' % (name, c, d, st)


def zgflip(n, T, REL, FULL, joint, elev, vec=False, vertical=False):
    """vertical: pull to 85 deg nose-up and ride the up-line at 0 g until 25 kt (a hammerhead-
    style flip at almost no airspeed); otherwise flip over the top of a 70 deg zero-g arc."""
    flipset = ([("tests/loop-on", 0), ("tests/phase", 3), ("tests/pitch-base", 1 if joint else 0),
                ("tests/elev-base", -1 if elev else 0)] + ([("/controls/jet/vector-cmd-norm", 1)] if vec else []))
    flips = [evc("flip", ["tests/phase eq 2", "attitude/theta-deg le 10"], flipset)]
    if vertical:
        flips.append(evc("flip_slow", ["tests/phase eq 2", "velocities/vc-kts le 25"], flipset))
    return [T, REL, FULL(18),
            ev(21, [("/controls/uvjoint/lock", 0 if joint else 1), ("tests/loop-use-joint", 0)]),
            ev(22, [("tests/accum-t0", 22), ("tests/wl-on", 1 if vertical else 0), ("tests/nz-target", 3.0),
                    ("tests/loop-on", 1), ("tests/phase", 1)], "pull"),
            evc("unload", ["tests/phase eq 1", "attitude/theta-deg ge %d" % (85 if vertical else 70)],
                [("tests/nz-target", 0.0), ("tests/phase", 2), ("tests/wl-on", 0)])] + flips + [
            evc("recover", ["tests/phase eq 3"],
                [("tests/pitch-base", 0), ("tests/elev-base", 0), ("tests/phase", 4)]
                + ([("/controls/jet/vector-cmd-norm", 0)] if vec else []) + [
                 ("/controls/uvjoint/lock", 1), ("tests/wl-on", 1), ("tests/ap-on", 1)], delay=12)]


def tests(vid, v):
    n = v["engines"]
    payload = max(0, v["gross"] - (v["empty"] + PILOT + FUEL + v["extra_lb"]))
    # JSBSim only defines propulsion/magneto_cmd when the first engine is a piston
    piston = (v.get("engine_kinds") or ["piston"])[0] in ("piston", "stock")
    T = ev(0, start(n, 0.75, piston) + [("tests/wl-on", 1), ("tests/ap-on", 1)], "start")
    # at 16,000 ft the pilot leans: best-power mixture for the normally aspirated pistons
    # top-speed runs: the pilot also keeps the ball centred with rudder
    T6 = ev(0, start(n, 0.75, piston, LEAN6) + [("tests/wl-on", 1), ("tests/ap-on", 1), ("tests/rudder-on", 1)], "start")
    T16 = ev(0, start(n, 0.75, piston, LEAN16) + [("tests/wl-on", 1), ("tests/ap-on", 1), ("tests/rudder-on", 1)], "start")
    FULL = lambda t: ev(t, [("fcs/throttle-cmd-norm[%d]" % i, 1) for i in range(n)])
    REL = ev(20, [("tests/ap-on", 0)], "release")      # trimmed, hands-off from here
    S = {}
    S["top6k"] = ("V" + vid, "cruise150", 120, [T6, FULL(5)])
    S["top6k_gross"] = ("V" + vid, "cruise150", 150, [T6, FULL(5), ev(0.01, [("inertia/pointmass-weight-lbs[1]", payload)], "payload")])
    S["top16k"] = ("V" + vid, "alt16k", 150, [T16, FULL(5)])
    S["fishtail"] = ("V" + vid + "UVJ", "cruise150", 70, [
        T, REL, ev(22, [("/controls/uvjoint/lock", 0)]),
        ev(25, [("tests/ft-t0", 25), ("tests/ft-amp", 1.0), ("tests/ft-hz", 0.5), ("tests/ft-on", 1)]),
        ev(45, [("tests/ft-on", 0)]), ev(50, [("/controls/uvjoint/lock", 1)])])
    S["loop"] = ("V" + vid + "UVJ", "cruise150", 75, [
        T, REL, FULL(18), ev(21, [("/controls/uvjoint/lock", 0), ("tests/loop-use-joint", 1)]),
        ev(22, [("tests/accum-t0", 22), ("tests/wl-on", 0), ("tests/loop-on", 1)], "pull"),
        ev(65, [("tests/loop-on", 0)], "let go")])
    S["zgflip"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, True))
    if vid in ("337", "337J"):
        S["zgflip_joint"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, False))
        S["zgflip_elev"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, False, True))
    if vid == "337J":   # the vectoring nozzle: with the joint lifting the tail, and with the joint locked
        S["zgflip_vector"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, True, vec=True))
        S["zgflip_vector_nojoint"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, False, True, vec=True))
        S["zgflip_vertical_vector"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, True, vec=True, vertical=True))
        S["zgflip_vertical_novector"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, True, vertical=True))
    if vid == "337":
        S["zgflip_vertical"] = ("V" + vid + "UVJ", "cruise150", 95, zgflip(n, T, REL, FULL, True, True, vertical=True))
    want = os.environ.get("TESTS")
    if want:
        S = {k: x for k, x in S.items() if k in want.split(",")}
    return S, payload


def last(rows, key, t0=None):
    c = col(rows, key)
    return rows[-1][c] if c else None


def rng(rows, key, t0, t1):
    c, T = col(rows, key), col(rows, "Time")
    v = [r[c] for r in rows if t0 <= r[T] <= t1] if c else []
    return (min(v), max(v)) if v else (None, None)


def zg_summary(rows):
    g = lambda k: [x[col(rows, k)] for x in rows]
    T, ph, acc = g("Time"), g("tests/phase"), g("tests/pitch-accum-deg")
    nz, al, kt, h = g("accelerations/Nz"), g("aero/alpha-deg"), g("velocities/vc-kts"), g("position/h-sl-ft")
    th, phi = g("attitude/theta-deg"), g("attitude/phi-deg")
    fail = [T[i] for i, x in enumerate(g("systems/crash-detect/over-g-failure")) if x > 0.5]
    i3 = next((i for i, p in enumerate(ph) if p >= 3), None)
    if i3 is None:
        return dict(flipped=False, note="never reached the flip point (over the top at 0 g)",
                    overg=fail[0] if fail else None)
    i4 = next((i for i, p in enumerate(ph) if p >= 4), len(ph) - 1)
    seg = range(i3, i4 + 1)
    unl = [i for i, p in enumerate(ph) if p == 2]
    return dict(flipped=True, t_flip=T[i3], kts_flip=kt[i3], theta_flip=th[i3],
                nz_unload=(min(nz[i] for i in unl), max(nz[i] for i in unl)) if unl else None,
                rot=max(acc[i] for i in seg) - acc[i3], nz=(min(nz[i] for i in seg), max(nz[i] for i in seg)),
                alpha=(min(al[i] for i in seg), max(al[i] for i in seg)),
                minkts=min(kt[i] for i in seg), alt_loss=h[i3] - min(h[i3:]),
                level_end=abs(th[-1]) < 15 and abs(phi[-1]) < 30, overg=fail[0] if fail else None)


def zg_line(z):
    if not z.get("flipped"):
        return z["note"] + ("; over-g failure at %.1f s" % z["overg"] if z.get("overg") else "")
    s = ("flip at %.0f kt, %.0f deg nose-up; rotated %.0f deg in 12 s; g %.1f..%.1f; alpha %.0f..%.0f deg; "
         "slowest %.0f kt; height lost %.0f ft; %s; over-g failure %s"
         % (z["kts_flip"], z["theta_flip"], z["rot"], z["nz"][0], z["nz"][1], z["alpha"][0], z["alpha"][1],
            z["minkts"], z["alt_loss"], "recovered to level" if z["level_end"] else "NOT level at the end",
            ("at %.1f s" % z["overg"]) if z["overg"] else "no"))
    if z["nz_unload"]:
        s += "; unload g %.1f..%.1f" % z["nz_unload"]
    return s


def main():
    stock, built, work = sys.argv[1:4]
    only = sys.argv[4:]
    os.makedirs(work, exist_ok=True)
    V = variants(stock, built)
    if only:
        V = {k: v for k, v in V.items() if k in only}
    setup(stock, built, work, V)
    table = []
    for vid, v in V.items():
        S, payload = tests(vid, v)
        r = {k: None for k in ("top6k", "top6k_gross", "top16k", "light_weight", "gross_weight", "thrust",
             "fishtail_r_dps", "fishtail_beta", "loop_360_s", "loop_max_deg", "loop_g", "loop_min_kts", "loop_hinge", "loop_overg")}
        r.update({k + "_alt": (None, None) for k in ("top6k", "top6k_gross", "top16k")})
        r["id"] = vid
        for tname, (ac, ic, end, evs) in S.items():
            rows, bad = run(work, "%s_%s" % (vid, tname), ac, ic, end, evs)
            for b in bad[:3]:
                print("   !! %s %s: %s" % (vid, tname, b))
            if tname.startswith("top"):
                r[tname] = last(rows, "velocities/vc-kts")
                r[tname + "_alt"] = rng(rows, "position/h-sl-ft", end - 30, end)
                r[tname + "_hp"] = sum(x for x in (last(rows, "propulsion/engine/power-hp"),
                                                   last(rows, "propulsion/engine[1]/power-hp")) if x)
                if tname == "top6k_gross":
                    r["gross_weight"] = last(rows, "inertia/weight-lbs")
                if tname == "top6k":
                    r["light_weight"] = last(rows, "inertia/weight-lbs")
                    r["thrust"] = sum(x for x in (last(rows, "propulsion/engine/thrust-lbs"),
                                                  last(rows, "propulsion/engine[1]/thrust-lbs")) if x)
            elif tname == "fishtail":
                lo, hi = rng(rows, "velocities/r-rad_sec", 27, 45)
                r["fishtail_r_dps"] = max(abs(lo), abs(hi)) * 57.3
                lo, hi = rng(rows, "aero/beta-deg", 27, 45)
                r["fishtail_beta"] = max(abs(lo), abs(hi))
            elif tname.startswith("zgflip"):
                r[tname] = zg_summary(rows)
            else:
                acc = [x[col(rows, "tests/pitch-accum-deg")] for x in rows]
                tt = [x[col(rows, "Time")] for x in rows]
                full = next((tt[i] for i, a in enumerate(acc) if a >= 360), None)
                r["loop_360_s"] = (full - 22) if full else None
                r["loop_max_deg"] = max(acc)
                r["loop_g"] = rng(rows, "accelerations/Nz", 22, 60)[1]
                r["loop_min_kts"] = rng(rows, "velocities/vc-kts", 22, 60)[0]
                fail = [x[col(rows, "Time")] for x in rows if x[col(rows, "systems/crash-detect/over-g-failure")] > 0.5]
                r["loop_overg"] = fail[0] if fail else None
                r["loop_hinge"] = rng(rows, "uvjoint/pitch-hinge-moment-lbft", 22, 60)[0]
        table.append(r)
        print("== %-10s %s" % (vid, v["desc"]))
        f = lambda x, p="%.0f": "-" if x is None else p % x
        print("   weight light/gross lb  %s / %s   (payload added %d lb)" % (f(r["light_weight"]), f(r["gross_weight"]), payload))
        print("   top speed kt  6k light %s | 6k gross %s | 16k light %s   (static-ish thrust at top speed %s lbf)"
              % (f(r["top6k"]), f(r["top6k_gross"]), f(r["top16k"]), f(r["thrust"])))
        for k in ("top6k", "top6k_gross", "top16k"):
            lo, hi = r[k + "_alt"]
            if lo is not None and hi - lo > 150:
                print("   !! %s did not hold level (alt %.0f..%.0f ft): reading is not a level speed" % (k, lo, hi))
        print("   shaft hp at top speed  6k %s | 6k gross %s | 16k %s" % tuple(f(r.get(k + "_hp")) for k in ("top6k", "top6k_gross", "top16k")))
        print("   fishtail      yaw rate +-%s deg/s, sideslip +-%s deg" % (f(r["fishtail_r_dps"], "%.1f"), f(r["fishtail_beta"], "%.1f")))
        print("   loop (joint)  360 in %s s, max rotation %s deg, peak %s g, slowest %s kt, pitch hinge %s lbft, over-g failure %s"
              % (f(r["loop_360_s"], "%.1f"), f(r["loop_max_deg"]), f(r["loop_g"], "%.1f"), f(r["loop_min_kts"]),
                 f(r["loop_hinge"]), "at %.1f s" % r["loop_overg"] if r["loop_overg"] else "no"))
        for k in sorted(x for x in r if x.startswith("zgflip")):
            print("   %-13s %s" % (k, zg_line(r[k])))
        for nt in v.get("notes", []):
            print("   note: " + nt)
        sys.stdout.flush()
    json.dump(table, open(os.path.join(work, "variants-results.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
