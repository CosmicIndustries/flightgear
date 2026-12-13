#!/usr/bin/env python3
"""Offline JSBSim flight tests for the Skymaster UVJ.

Usage: run_tests.py STOCK_CESSNA337_DIR BUILT_UVJ_DIR WORK_DIR [scenario ...]
Needs the standalone JSBSim binary (built with FlightGear) on PATH. No Python packages.
Builds a JSBSim root in WORK_DIR with:
  C337     the stock Cessna337 flight model, untouched
  C337UVJ  the UVJ flight model + the test-only driver system (tests/uvjtest.xml)
then flies each scenario, writes WORK_DIR/<scenario>.csv and prints a summary.
"""
import csv, math, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 1.0 / 120

LOG = ["position/h-sl-ft", "velocities/vc-kts", "aero/alpha-deg", "aero/beta-deg",
       "attitude/theta-deg", "attitude/phi-deg", "attitude/psi-deg",
       "velocities/p-rad_sec", "velocities/q-rad_sec", "velocities/r-rad_sec",
       "accelerations/Nz", "accelerations/Ny", "fcs/elevator-pos-rad", "fcs/aileron-cmd-norm",
       "uvjoint/yaw-deg", "uvjoint/pitch-deg", "uvjoint/locked",
       "uvjoint/htail-dL-lbs", "uvjoint/vtail-dF-lbs",
       "uvjoint/pitch-hinge-moment-lbft", "uvjoint/yaw-hinge-moment-lbft",
       "tests/pitch-accum-deg", "systems/crash-detect/wing-load", "systems/crash-detect/over-g-failure", "propulsion/engine[0]/engine-rpm", "propulsion/engine[1]/engine-rpm"]

INIT = """<?xml version="1.0"?>
<initialize name="%(name)s">
  <vc unit="KTS"> %(kts)s </vc>
  <altitude unit="FT"> %(alt)s </altitude>
  <psi unit="DEG"> 0 </psi>
  <gamma unit="DEG"> %(gamma)s </gamma>
  <running> -1 </running>
</initialize>
"""


def setup(stock, built, work):
    shutil.rmtree(os.path.join(work, "aircraft"), ignore_errors=True)
    variants = [("C337", os.path.join(stock, "Cessna337-JSBSim.xml"), False),
                ("C337UVJ", os.path.join(built, "Cessna337-UVJ-JSBSim.xml"), True)]
    if os.path.exists(os.path.join(built, "Cessna337J-JSBSim.xml")):
        variants += [("C337J", os.path.join(built, "Cessna337J-JSBSim.xml"), False),
                     ("C337JUVJ", os.path.join(built, "Cessna337J-UVJ-JSBSim.xml"), True)]
    for ac, fdm, extra in variants:
        d = os.path.join(work, "aircraft", ac)
        os.makedirs(os.path.join(d, "Systems"))
        x = open(fdm).read()
        x = x.replace('<system file="crash-detect"/>', '<system file="fgprops"/>\n<system file="crash-detect"/>', 1)
        shutil.copy(os.path.join(HERE, "fgprops.xml"), os.path.join(d, "Systems"))
        shutil.copy(os.path.join(HERE, "uvjtest.xml"), os.path.join(d, "Systems"))
        if extra:   # test driver first, then the joint system
            x = re.sub(r'(<system file="uvjoint[^"]*"/>)', '<system file="uvjtest"/>\\n\\1', x, 1)
            [shutil.copy(os.path.join(built, "Systems", f), os.path.join(d, "Systems")) for f in os.listdir(os.path.join(built, "Systems"))]
        else:       # stock: same driver (level hold, wing leveler), after its flight controls
            x = x.replace("</flight_control>", '</flight_control>\n<system file="uvjtest"/>', 1)
        open(os.path.join(d, ac + ".xml"), "w").write(x)
        shutil.copy(os.path.join(stock, "Systems/crash-detect.xml"), os.path.join(d, "Systems"))
        os.makedirs(os.path.join(d, "Engines"))
        for src in (os.path.join(stock, "Engines"), os.path.join(built, "Engines")):
            if os.path.isdir(src):
                for f in os.listdir(src):
                    shutil.copy(os.path.join(src, f), os.path.join(d, "Engines"))
        for name, kts, alt, gamma in (("cruise150", 150, 6000, 0), ("cruise120", 120, 6000, 0),
                                      ("cruise180", 180, 6000, 0), ("fast210", 210, 6000, 0)):
            open(os.path.join(d, name + ".xml"), "w").write(INIT % locals())
    out = os.path.join(work, "log.xml")
    open(out, "w").write('<?xml version="1.0"?>\n<output name="OUT.csv" type="CSV" rate="40">\n'
                         + "".join("  <property>%s</property>\n" % p for p in LOG) + "</output>\n")


def ev(t, sets, name=None):
    s = "".join('      <set name="%s" value="%s"/>\n' % kv for kv in sets)
    return ('    <event name="%s">\n      <condition>simulation/sim-time-sec ge %g</condition>\n%s    </event>\n'
            % (name or "t%g" % t, t, s))


START = [("fcs/mixture-cmd-norm[0]", 1), ("fcs/mixture-cmd-norm[1]", 1),
         ("fcs/advance-cmd-norm[0]", 1), ("fcs/advance-cmd-norm[1]", 1),
         ("fcs/throttle-cmd-norm[0]", 0.75), ("fcs/throttle-cmd-norm[1]", 0.75),
         ("propulsion/magneto_cmd", 3), ("gear/gear-cmd-norm", 0)]


def scenarios():
    S = {}
    T = ev(0, START + [("tests/wl-on", 1), ("tests/ap-on", 1)], "start")
    REL = ev(20, [("tests/ap-on", 0)], "release")      # trimmed, hands-off from here
    # 1. locked: stock vs UVJ, same doublets. Should match to the last digit.
    lock_ev = [T, REL,
               ev(25, [("tests/elev-base", 0.1)]), ev(26, [("tests/elev-base", -0.1)]),
               ev(27, [("tests/elev-base", 0)]),
               ev(40, [("fcs/rudder-cmd-norm", 0.3)]), ev(41, [("fcs/rudder-cmd-norm", -0.3)]),
               ev(42, [("fcs/rudder-cmd-norm", 0)])]
    S["locked_stock"] = ("C337", "cruise150", 70, lock_ev)
    S["locked_uvj"] = ("C337UVJ", "cruise150", 70, lock_ev)
    # 2. fishtail at ~150 kt: unlock at 22 s, 10 deg sine at 0.5 Hz 25-50 s, 20 deg 50-65 s,
    #    lock again at 70 s. Wing leveler on (pilot holds wings level), then hands-off.
    for tag, wl in (("held", 1), ("handsoff", 0)):
        S["fishtail_" + tag] = ("C337UVJ", "cruise150", 90, [
            T, REL, ev(21, [("tests/wl-on", wl)]),
            ev(22, [("/controls/uvjoint/lock", 0)], "unlock"),
            ev(25, [("tests/ft-t0", 25), ("tests/ft-amp", 0.5), ("tests/ft-hz", 0.5), ("tests/ft-on", 1)]),
            ev(50, [("tests/ft-amp", 1.0)]),
            ev(65, [("tests/ft-on", 0)]),
            ev(70, [("/controls/uvjoint/lock", 1)], "lock")])
    # 3. back flip: full throttle, full joint tail-up, from ~150 kt and ~180 kt level,
    #    joint alone, joint + full back yoke, and yoke alone (joint locked) to compare.
    for ic in ("cruise150", "cruise180"):
        for tag, joint, yoke in (("joint", 1, 0), ("joint_yoke", 1, 1), ("yoke_only", 0, 1)):
            evs = [T, REL,
                   ev(18, [("fcs/throttle-cmd-norm[0]", 1), ("fcs/throttle-cmd-norm[1]", 1)]),
                   ev(21, [("/controls/uvjoint/lock", 0 if joint else 1)]),
                   ev(22, [("tests/accum-t0", 22), ("tests/wl-on", 0), ("tests/pitch-base", joint)]
                       + ([("tests/elev-base", -1)] if yoke else []), "pull"),
                   ev(52, [("tests/pitch-base", 0), ("tests/elev-base", 0)], "let go")]
            S["flip_%s_%s" % (ic, tag)] = ("C337UVJ", ic, 65, evs)
    # 3b. loop as a pilot would fly it: hold 3.5 g but never past 12 deg alpha,
    #     on the joint (yoke centred) or on the elevator (joint locked).
    for ic in ("cruise150", "cruise180"):
        for tag, uj in (("joint", 1), ("elevator", 0)):
            S["loop_%s_%s" % (ic, tag)] = ("C337UVJ", ic, 70, [
                T, REL,
                ev(18, [("fcs/throttle-cmd-norm[0]", 1), ("fcs/throttle-cmd-norm[1]", 1)]),
                ev(21, [("/controls/uvjoint/lock", 0 if uj else 1), ("tests/loop-use-joint", uj)]),
                ev(22, [("tests/accum-t0", 22), ("tests/wl-on", 0), ("tests/loop-on", 1)], "pull"),
                ev(55, [("tests/loop-on", 0)], "let go")])
    # 3c. loop from 210 kt (near the 337's never-exceed speed), pull 2 s after start
    for tag, uj in (("joint", 1), ("elevator", 0)):
        S["loop_fast210_%s" % tag] = ("C337UVJ", "fast210", 50, [
            ev(0, START + [("tests/wl-on", 1), ("tests/ap-on", 1), ("fcs/throttle-cmd-norm[0]", 1),
                           ("fcs/throttle-cmd-norm[1]", 1)], "start"),
            ev(1, [("tests/ap-on", 0), ("/controls/uvjoint/lock", 0 if uj else 1), ("tests/loop-use-joint", uj)]),
            ev(2, [("tests/accum-t0", 2), ("tests/wl-on", 0), ("tests/loop-on", 1)], "pull"),
            ev(40, [("tests/loop-on", 0)], "let go")])
    # 5. the spread: piston vs jet, with and without the joint
    for pre, base, uvj in (("piston", "C337", "C337UVJ"), ("jet", "C337J", "C337JUVJ")):
        S["%s_topspeed" % pre] = (base, "cruise150", 120, [
            T, ev(5, [("fcs/throttle-cmd-norm[0]", 1), ("fcs/throttle-cmd-norm[1]", 1)])])
        S["%s_fishtail" % pre] = (uvj, "cruise150", 70, [
            T, REL, ev(22, [("/controls/uvjoint/lock", 0)]),
            ev(25, [("tests/ft-t0", 25), ("tests/ft-amp", 1.0), ("tests/ft-hz", 0.5), ("tests/ft-on", 1)]),
            ev(45, [("tests/ft-on", 0)]), ev(50, [("/controls/uvjoint/lock", 1)])])
        for ic in ("cruise150", "fast210"):
            for tag, uj in (("joint", 1), ("elevator", 0)):
                ac = uvj
                start = 22 if ic == "cruise150" else 2
                evs = ([T, REL, ev(18, [("fcs/throttle-cmd-norm[0]", 1), ("fcs/throttle-cmd-norm[1]", 1)])]
                       if ic == "cruise150" else
                       [ev(0, START + [("tests/wl-on", 1), ("tests/ap-on", 1), ("fcs/throttle-cmd-norm[0]", 1),
                                        ("fcs/throttle-cmd-norm[1]", 1)], "start"), ev(1, [("tests/ap-on", 0)])])
                evs += [ev(start - 1, [("/controls/uvjoint/lock", 0 if uj else 1), ("tests/loop-use-joint", uj)]),
                        ev(start, [("tests/accum-t0", start), ("tests/wl-on", 0), ("tests/loop-on", 1)], "pull"),
                        ev(start + 38, [("tests/loop-on", 0)], "let go")]
                S["%s_loop_%s_%s" % (pre, ic, tag)] = (ac, ic, start + 48, evs)
    # 4. joint authority at 120 kt: 10 deg steps in yaw, then pitch
    S["steps120"] = ("C337UVJ", "cruise120", 60, [
        T, REL, ev(21, [("/controls/uvjoint/lock", 0)]),
        ev(25, [("tests/yaw-base", 0.5)]), ev(28, [("tests/yaw-base", 0)]),
        ev(40, [("tests/pitch-base", 0.5)]), ev(43, [("tests/pitch-base", 0)]),
        ev(55, [("/controls/uvjoint/lock", 1)])])
    return S


def run(work, name, ac, ic, end, events):
    sp = os.path.join(work, "scripts")
    os.makedirs(sp, exist_ok=True)
    p = os.path.join(sp, name + ".xml")
    script_text = ('<?xml version="1.0"?>\n<runscript name="%s">\n  <use aircraft="%s" initialize="%s"/>\n'
                   '  <run start="0" end="%g" dt="%.8f">\n%s  </run>\n</runscript>\n'
                   % (name, ac, ic, end, DT, "".join(events)))
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(script_text)
    with open(os.path.join(work, "log.xml"), encoding="utf-8") as fh:
        log = fh.read().replace("OUT.csv", name + ".csv")
    lp = os.path.join(sp, name + "-log.xml")
    with open(lp, "w", encoding="utf-8") as fh:
        fh.write(log)
    csv_path = os.path.join(work, name + ".csv")
    # Remove stale results before execution; a failed simulation must not look like
    # a successful run by leaving yesterday's CSV in place.
    if os.path.exists(csv_path):
        os.remove(csv_path)
    proc = subprocess.run(["JSBSim", "--root=" + work, "--script=" + p, "--logdirectivefile=" + lp],
                           cwd=work, capture_output=True, text=True)
    output = proc.stdout + proc.stderr
    bad = [line for line in output.splitlines()
           if "rror" in line or "ailed" in line or "nknown" in line]
    if proc.returncode != 0:
        raise RuntimeError("JSBSim scenario %s exited %d:\\n%s" % (name, proc.returncode, output[-6000:]))
    if not os.path.isfile(csv_path) or os.path.getsize(csv_path) == 0:
        raise RuntimeError("JSBSim scenario %s produced no fresh CSV output:\\n%s" % (name, output[-6000:]))
    with open(csv_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    rows = [{k.strip(): float(v) for k, v in row.items() if v.strip() not in ("",)} for row in rows]
    if len(rows) < 2:
        raise RuntimeError("JSBSim scenario %s produced only %d data row(s)" % (name, len(rows)))
    if bad:
        raise RuntimeError("JSBSim scenario %s reported diagnostic errors:\\n%s"
                           % (name, "\\n".join(bad[:20])))
    return rows, bad


def col(rows, key):
    k = [c for c in rows[0] if c == key or c.endswith("/" + key)]
    return k[0] if k else None


def summary(name, rows):
    T = col(rows, "Time")
    g = lambda key: [r[col(rows, key)] for r in rows]
    def rng(key, t0=0, t1=1e9):
        v = [r[col(rows, key)] for r in rows if t0 <= r[T] <= t1]
        return (min(v), max(v)) if v else (0, 0)
    out = {"name": name}
    if name.startswith("locked"):
        out["alt 20-70"] = rng("position/h-sl-ft", 20, 70); out["theta 20-70"] = rng("attitude/theta-deg", 20, 70)
        out["phi 20-70"] = rng("attitude/phi-deg", 20, 70); out["kts 20-70"] = rng("velocities/vc-kts", 20, 70)
    elif name.startswith("fishtail"):
        hd = [((r[col(rows, "attitude/psi-deg")] + 180) % 360) - 180 for r in rows if 25 <= r[T] <= 65]
        out["heading swing deg"] = (min(hd), max(hd))
        out["beta 25-50"] = rng("aero/beta-deg", 25, 50); out["beta 50-65"] = rng("aero/beta-deg", 50, 65)
        out["r dps 25-50"] = tuple(x * 57.3 for x in rng("velocities/r-rad_sec", 25, 50))
        out["r dps 50-65"] = tuple(x * 57.3 for x in rng("velocities/r-rad_sec", 50, 65))
        out["Ny g 50-65"] = rng("accelerations/Ny", 50, 65)
        out["phi 25-65"] = rng("attitude/phi-deg", 25, 65)
        out["alt 20-90"] = rng("position/h-sl-ft", 20, 90)
        out["yaw hinge lbft"] = rng("uvjoint/yaw-hinge-moment-lbft", 25, 65)
        out["joint yaw 72-90"] = rng("uvjoint/yaw-deg", 72, 90)
        out["locked end"] = rows[-1][col(rows, "uvjoint/locked")]
    elif name.endswith("_topspeed"):
        out["level speed after 120 s, full power, kts"] = rows[-1][col(rows, "velocities/vc-kts")]
        out["alt"] = rng("position/h-sl-ft", 60, 120)
    elif name.endswith("_fishtail"):
        hd = [((r[col(rows, "attitude/psi-deg")] + 180) % 360) - 180 for r in rows if 25 <= r[T] <= 45]
        out["heading swing deg"] = (min(hd), max(hd))
        out["r dps"] = tuple(x * 57.3 for x in rng("velocities/r-rad_sec", 27, 45))
        out["beta"] = rng("aero/beta-deg", 27, 45)
        out["kts 25-45"] = rng("velocities/vc-kts", 25, 45)
    elif name.startswith("flip") or "loop" in name:
        acc = g("tests/pitch-accum-deg")
        tt = g("Time")
        full = next((tt[i] for i, a in enumerate(acc) if a >= 360), None)
        out["pitch rotation max deg"] = max(acc)
        out["full 360 at s"] = full
        t0 = 2 if "fast210" in name else 22
        out["Nz g 22-52"] = rng("accelerations/Nz", t0, t0 + 30)
        out["alpha 22-52"] = rng("aero/alpha-deg", t0, t0 + 30)
        out["kts 22-52"] = rng("velocities/vc-kts", t0, t0 + 30)
        out["alt 22-65"] = rng("position/h-sl-ft", t0, t0 + 40)
        out["pitch hinge lbft"] = rng("uvjoint/pitch-hinge-moment-lbft", t0, t0 + 30)
        out["q max dps"] = max(g("velocities/q-rad_sec")) * 57.3
        ph = [abs(r[col(rows, "attitude/phi-deg")]) for r in rows if t0 <= r[T] <= t0 + 30]
        out["max |roll| deg (180 = inverted)"] = max(ph)
        fail = [r[T] for r in rows if r[col(rows, "systems/crash-detect/over-g-failure")] > 0.5]
        out["over-g failure (FG crash)"] = ("YES at %.1f s" % fail[0]) if fail else "no"
    else:
        hd = [((r[col(rows, "attitude/psi-deg")] + 180) % 360) - 180 for r in rows if 24 <= r[T] <= 38]
        out["heading"] = (min(hd), max(hd)); out["r dps"] = tuple(x * 57.3 for x in rng("velocities/r-rad_sec", 24, 38))
        out["beta"] = rng("aero/beta-deg", 24, 38); out["theta"] = rng("attitude/theta-deg", 39, 55)
        out["Nz"] = rng("accelerations/Nz", 39, 55); out["q dps"] = tuple(x * 57.3 for x in rng("velocities/q-rad_sec", 39, 55))
    return out


def fmt(v):
    if isinstance(v, tuple):
        return "%.1f .. %.1f" % v
    if isinstance(v, float):
        return "%.1f" % v
    return str(v)


def main():
    stock, built, work = sys.argv[1:4]
    only = sys.argv[4:]
    os.makedirs(work, exist_ok=True)
    setup(stock, built, work)
    S = scenarios()
    res = {}
    for name, (ac, ic, end, evs) in S.items():
        if only and name not in only:
            continue
        rows, bad = run(work, name, ac, ic, end, evs)
        res[name] = rows
        s = summary(name, rows)
        print("== %s (%s, %s)" % (name, ac, ic))
        for k, v in s.items():
            if k != "name":
                print("   %-24s %s" % (k, fmt(v)))
        for b in bad[:5]:
            print("   !! " + b)
    if "locked_stock" in res and "locked_uvj" in res:
        a, b = res["locked_stock"], res["locked_uvj"]
        worst = 0
        for key in ("position/h-sl-ft", "attitude/theta-deg", "attitude/psi-deg", "attitude/phi-deg", "velocities/vc-kts"):
            ka, kb = col(a, key), col(b, key)
            worst = max(worst, max(abs(x[ka] - y[kb]) for x, y in zip(a, b)))
        print("== locked UVJ vs stock: largest difference in alt/theta/psi/phi/kts over 60 s = %.6f" % worst)


if __name__ == "__main__":
    main()
