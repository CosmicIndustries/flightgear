#!/usr/bin/env python3
"""Standalone JSBSim tests for an F-22 flight model (no FlightGear needed).
Usage: fdm_tests.py <root dir> <model name>   (root holds aircraft/<model>/ and its Engines/)"""
import math, sys
import jsbsim

ROOT, MODEL = sys.argv[1], sys.argv[2]
KT = 1.68781


def new():
    f = jsbsim.FGFDMExec(ROOT, None)
    f.set_debug_level(0)
    f.set_engine_path("aircraft/%s/Engines" % MODEL)
    f.set_systems_path("aircraft/%s/Systems" % MODEL)
    f.load_model(MODEL)
    return f


def engines(f, on=True):
    for i in range(2):
        f["propulsion/engine[%d]/set-running" % i] = 1 if on else 0


def contacts_wow(f):
    # The F-22 model has exactly three physical gear units. Do not hide a
    # missing/bad property by catching arbitrary JSBSim exceptions.
    return [i for i in range(3) if f["gear/unit[%d]/WOW" % i] > 0.5]


def report(name, ok, text):
    print("%-30s %-5s %s" % (name, "PASS" if ok else "FAIL", text))
    return ok


def ground_sit():
    f = new()
    f["ic/h-agl-ft"] = 0.0; f["ic/terrain-elevation-ft"] = 0.0; f["ic/h-sl-ft"] = 0.0
    f["ic/vc-kts"] = 0; f["ic/theta-deg"] = 0; f["ic/psi-true-deg"] = 90
    f["ic/lat-geod-deg"] = 32.2; f["ic/long-gc-deg"] = -82.8
    f["fcs/gear-cmd-norm"] = 1; f["gear/gear-cmd-norm"] = 1
    f.run_ic(); engines(f)
    f["fcs/throttle-cmd-norm[0]"] = 0; f["fcs/throttle-cmd-norm[1]"] = 0
    f["fcs/left-brake-cmd-norm"] = 1; f["fcs/right-brake-cmd-norm"] = 1
    gp0 = f["gear/gear-pos-norm"]
    t = 0; maxp = 0; maxv = 0
    while f.get_sim_time() < 30:
        f.run(); maxp = max(maxp, abs(f["attitude/theta-deg"])); maxv = max(maxv, f["velocities/vg-fps"] / KT)
    s1 = "gear-pos at start %.2f, braked 30 s: pitch %.2f deg (max %.2f), speed max %.1f kt, wow units %s, nose load %.0f%%" % (
        gp0, f["attitude/theta-deg"], maxp, maxv, contacts_wow(f),
        100 * f["gear/unit[0]/compression-ft"] * 30000 / max(1, f["inertia/weight-lbs"]))
    ok1 = report("parked, brakes on, idle", maxp < 3 and maxv < 2 and contacts_wow(f) == [0, 1, 2], s1)
    f["fcs/left-brake-cmd-norm"] = 0; f["fcs/right-brake-cmd-norm"] = 0
    t0 = f.get_sim_time()
    while f.get_sim_time() < t0 + 60: f.run()
    v = f["velocities/vg-fps"] / KT
    ok2 = report("brakes off, idle 60 s", v < 40 and abs(f["attitude/theta-deg"]) < 3,
                 "groundspeed %.1f kt, pitch %.2f, throttle pos %.2f" % (v, f["attitude/theta-deg"], f["fcs/throttle-pos-norm"]))
    return ok1 and ok2


def air(alt, kt=None, mach=None, gear=0, throttle=0.75):
    """Start in the air, level, no trim (the FCS holds 1 g)."""
    f = new()
    f["ic/h-sl-ft"] = alt
    if mach is not None: f["ic/mach"] = mach
    else: f["ic/vc-kts"] = kt
    f["ic/gamma-deg"] = 0; f["ic/psi-true-deg"] = 90
    f["fcs/gear-cmd-norm"] = gear; f["gear/gear-cmd-norm"] = gear
    f.run_ic(); engines(f)
    f["fcs/throttle-cmd-norm[0]"] = throttle; f["fcs/throttle-cmd-norm[1]"] = throttle
    return f


def hold(f, alt=None, vs=None, theta=None):
    """Simple autopilot on the stick (the FCS is pitch-rate command)."""
    if theta is not None:
        cmd = -(0.08 * (theta - f["attitude/theta-deg"]) - 0.8 * f["velocities/q-aero-rad_sec"])
    else:
        target_vs = vs if vs is not None else max(-50, min(50, 0.1 * (alt - f["position/h-sl-ft"])))
        cmd = -(0.004 * (target_vs - f["velocities/h-dot-fps"]) - 0.8 * f["velocities/q-aero-rad_sec"])
    f["fcs/elevator-cmd-norm"] = max(-1, min(1, cmd))
    f.run()


def trims():
    allok = True
    for alt, kt, mach, gear in ((3000, 300, None, 0), (3000, 180, None, 1), (20000, None, 0.9, 0), (40000, None, 0.9, 0), (40000, None, 1.5, 0)):
        f = air(alt, kt, mach, gear)
        worst = 0
        while f.get_sim_time() < 10: f.run()
        h0 = f["position/h-sl-ft"]
        while f.get_sim_time() < 40:
            f.run(); worst = max(worst, abs(f["attitude/theta-deg"]), abs(f["attitude/phi-deg"]))
        dh = f["position/h-sl-ft"] - h0
        ok = worst < 15 and 0.9 < -f["accelerations/n-pilot-z-norm"] < 1.1
        allok &= report("hands-off %d ft %s%s" % (alt, ("%d kt" % kt) if kt else ("M%.1f" % mach), " gear down" if gear else ""), ok,
                        "after settling, 30 s: altitude %+.0f ft, worst pitch/bank %.1f deg, g %.2f" % (dh, worst, -f["accelerations/n-pilot-z-norm"]))
    return allok


def takeoff():
    f = new()
    f["ic/h-agl-ft"] = 0.0; f["ic/terrain-elevation-ft"] = 0.0; f["ic/h-sl-ft"] = 0.0
    f["ic/vc-kts"] = 0; f["ic/psi-true-deg"] = 90; f["ic/lat-geod-deg"] = 32.2; f["ic/long-gc-deg"] = -82.8
    f["fcs/gear-cmd-norm"] = 1; f.run_ic(); engines(f)
    for _ in range(240): f.run()
    f["fcs/throttle-cmd-norm[0]"] = 1; f["fcs/throttle-cmd-norm[1]"] = 1
    x0 = f["position/distance-from-start-mag-mt"]; t0 = f.get_sim_time()
    lift = None; maxth = 0; strike = False
    while f.get_sim_time() < t0 + 60:
        v = f["velocities/vc-kts"]
        if v < 140: f["fcs/elevator-cmd-norm"] = 0; f.run()
        else: hold(f, theta=12)
        maxth = max(maxth, f["attitude/theta-deg"])
        w = contacts_wow(f)
        if any(u >= 3 for u in w): strike = True
        if lift is None and not w and f["position/h-agl-ft"] > 1:
            lift = (v, f["position/distance-from-start-mag-mt"] - x0, f.get_sim_time() - t0)
        if lift and f.get_sim_time() > lift[2] + t0 + 15: break
    if lift:
        # Broad model-regression envelope around the recorded 156 kt / 326 m /
        # 975 ft result. A test is not allowed to pass on "no strike" alone.
        liftoff_speed_ok = 120 <= lift[0] <= 180
        runway_ok = 0 < lift[1] <= 650
        pitch_ok = 0 < maxth <= 18
        climb_ok = f["position/h-agl-ft"] >= 500 and f["velocities/vc-kts"] >= lift[0]
        ok = not strike and liftoff_speed_ok and runway_ok and pitch_ok and climb_ok
        return report("full-burner takeoff, rotate 140 kt", ok,
                      "liftoff %.0f kt [%s] after %.0f m (%.0f ft) [%s], %.1f s; max pitch %.1f deg [%s]; "
                      "tail strike: %s; 15 s later %.0f ft, %.0f kt [%s]" % (
                          lift[0], "PASS" if liftoff_speed_ok else "FAIL", lift[1], lift[1] * 3.281,
                          "PASS" if runway_ok else "FAIL", lift[2], maxth, "PASS" if pitch_ok else "FAIL",
                          "yes" if strike else "no", f["position/h-agl-ft"], f["velocities/vc-kts"],
                          "PASS" if climb_ok else "FAIL"))
    return report("full-burner takeoff", False, "no liftoff in 60 s; speed %.0f kt" % f["velocities/vc-kts"])


def level_accel(alt, throttle, secs=900, m0=0.9):
    f = air(alt, mach=m0, throttle=throttle)
    best = 0; t0 = f.get_sim_time(); fuel0 = f["propulsion/total-fuel-lbs"]
    while f.get_sim_time() < t0 + secs and f["propulsion/total-fuel-lbs"] > 0.3 * fuel0:
        hold(f, alt=alt); best = max(best, f["velocities/mach"])
    return best, f["velocities/mach"], f["position/h-sl-ft"], f["propulsion/total-fuel-lbs"], f.get_sim_time() - t0


def speed():
    r = level_accel(40000, 1.0, 900)
    ok1 = 2.0 <= r[0] <= 2.4
    report("full burner at 40,000 ft", ok1, "top Mach %.2f in %.0f s, until 30%% fuel left (altitude %.0f ft); fact sheet 'Mach two class', reported 2.25" % (r[0], r[4], r[2]))
    r2 = level_accel(40000, 0.97, 1200)
    ok2 = 1.5 <= r2[0] <= 1.9
    report("military power (no burner), 40k ft", ok2, "top Mach %.2f in %.0f s (supercruise); reported 1.82" % (r2[0], r2[4]))
    return ok1 and ok2


def ceiling():
    f = air(40000, mach=1.5, throttle=1.0)
    top = 0; t0 = f.get_sim_time()
    while f.get_sim_time() < t0 + 1500 and f["propulsion/total-fuel-lbs"] > 1500:
        m = f["velocities/mach"]
        hold(f, vs=(15 if m > 1.4 else (0 if m > 1.2 else -15)))
        top = max(top, f["position/h-sl-ft"])
    return report("full-burner climb ceiling", top > 50000,
                  "highest %.0f ft holding Mach 1.2-1.4+; fact sheet: above 50,000 ft" % top)


def engine():
    """Spool and afterburner timing, parked at sea level (Cosmic, Dec 2026)."""
    f = ground_sit_quiet()
    def until(cond, limit=30):
        t0 = f.get_sim_time()
        while f.get_sim_time() < t0 + limit:
            f.run()
            if cond(): return f.get_sim_time() - t0
        return None
    for i in range(2): f["fcs/throttle-cmd-norm[%d]" % i] = 0.97
    t_up = until(lambda: all(f["propulsion/engine[%d]/n2" % i] >= 97 for i in range(2)))
    for i in range(2): f["fcs/throttle-cmd-norm[%d]" % i] = 1.0
    t_ab = until(lambda: all(f["fcs/burner-pos-%d" % i] >= 0.999 for i in range(2)))
    thrust = [f["propulsion/engine[%d]/thrust-lbs" % i] for i in range(2)]
    thrust_mean = sum(thrust) / 2
    thrust_mismatch = abs(thrust[0] - thrust[1]) / max(thrust_mean, 1.0)
    for i in range(2): f["fcs/throttle-cmd-norm[%d]" % i] = 0.0
    t_out = until(lambda: all(f["fcs/burner-pos-%d" % i] <= 0.001 for i in range(2)))
    t_dn = until(lambda: all(f["propulsion/engine[%d]/n2" % i] <= 60 for i in range(2)))
    ok = (t_up is not None and 3 <= t_up <= 6 and t_ab is not None and 1.5 <= t_ab <= 3.2 and
          t_out is not None and t_out <= 0.4 and t_dn is not None and 3 <= t_dn <= 7 and thrust_mismatch < 0.05)
    return report("spool and afterburner", ok,
                  "idle to 97%% N2 %.1f s; both burners full %.1f s later; thrust %.0f/%.0f lbf (%.1f%% mismatch); "
                  "both burners out %.2f s; both engines spool down to 60%% %.1f s" %
                  (t_up or -1, t_ab or -1, thrust[0], thrust[1], 100 * thrust_mismatch,
                   t_out if t_out is not None else -1, (t_dn or -1)))


def ground_sit_quiet():
    f = new()
    f["ic/h-agl-ft"] = 0.0; f["ic/terrain-elevation-ft"] = 0.0; f["ic/h-sl-ft"] = 0.0
    f["ic/vc-kts"] = 0; f["ic/theta-deg"] = 0; f["ic/psi-true-deg"] = 90
    f["ic/lat-geod-deg"] = 32.2; f["ic/long-gc-deg"] = -82.8
    f["fcs/gear-cmd-norm"] = 1; f["gear/gear-cmd-norm"] = 1
    f.run_ic(); engines(f)
    f["fcs/left-brake-cmd-norm"] = 1; f["fcs/right-brake-cmd-norm"] = 1
    for i in range(2): f["fcs/throttle-cmd-norm[%d]" % i] = 0
    while f.get_sim_time() < 10: f.run()
    return f


def highq():
    """Low and fast (Cosmic, Dec 10 2026): hands off at 3,000 ft and Mach 1.15 the pitch loop used to shake the jet
    about 5 times a second between -4.6 and +5.5 g; and a held full pull overshot 9 g to 11.5-13 g."""
    f = air(3000, mach=1.15, throttle=0.9)
    nz = []
    while f.get_sim_time() < 20:
        f.run()
        if f.get_sim_time() > 8: nz.append(-f["accelerations/n-pilot-z-norm"])
    ok1 = report("hands-off 3000 ft M1.15", 0.8 < min(nz) and max(nz) < 1.2,
                 "seconds 8-20: g %.2f to %.2f (qbar %.0f psf)" % (min(nz), max(nz), f["aero/qbar-psf"]))
    f = air(3000, mach=0.9, throttle=0.9)
    while f.get_sim_time() < 3: f.run()
    f["fcs/elevator-cmd-norm"] = -1; g = []
    while f.get_sim_time() < 8: f.run(); g.append(-f["accelerations/n-pilot-z-norm"])
    ok2 = report("full aft stick 3000 ft M0.9", 8.0 <= max(g) <= 9.5 and min(g[360:]) > 7.5,
                 "5 s pull: peak %.1f g, last 2 s %.1f to %.1f g; F-22 limit 9 g" % (max(g), min(g[360:]), max(g[360:])))
    return ok1 and ok2


def airstart():
    """FlightGear trims every in-air start with JSBSim's full trim (Cosmic, Dec 10 2026). On this fly-by-wire the
    trim used to wind the rate loops' integrators up and leave them there, so the jet started with roll swings past
    90 degrees and a -10 g kick. Checks the 8 s after that trim, hands off."""
    ok = True; txt = []
    for alt, mach in ((3000, 1.15), (10000, 0.6), (30000, 0.9)):
        f = new()
        f["ic/h-sl-ft"] = alt; f["ic/mach"] = mach; f["ic/gamma-deg"] = 0; f["ic/psi-true-deg"] = 270
        f["fcs/gear-cmd-norm"] = 0; f["gear/gear-cmd-norm"] = 0
        f.run_ic(); engines(f)
        # Establish military-power core speed before trim, but do not hold
        # the afterburner detent during a steady-state trim. In this engine
        # model 0.97 is the full-dry-power command; 1.0 requests augmentation.
        # Keeping the burner lit at 3,000 ft / M1.15 can create excess thrust
        # that a level-flight trim cannot balance.
        for i in range(2):
            f["fcs/throttle-cmd-norm[%d]" % i] = 0.97
        spool_start = f.get_sim_time()
        while f.get_sim_time() < spool_start + 8 and min(
            f["propulsion/engine[%d]/n2" % i] for i in range(2)
        ) < 97:
            f.run()
        n2 = [f["propulsion/engine[%d]/n2" % i] for i in range(2)]
        if min(n2) < 97:
            ok = False
            txt.append("%d ft M%.2f: engine spool FAILED before trim (N2 %.1f/%.1f%%)" %
                       (alt, mach, n2[0], n2[1]))
            continue
        # The trim solver must see a steady-state throttle setting, not the
        # spool-up command. At 3,000 ft / M1.15, holding 0.97 produced a
        # positive longitudinal acceleration residual (udot) and prevented
        # a level-flight solution. Use the same 0.75 setting as the standard
        # in-air test setup after both cores have reached military-power speed.
        for i in range(2):
            f["fcs/throttle-cmd-norm[%d]" % i] = 0.75
        # Keep solver diagnostics on this boundary case until convergence is
        # demonstrated; never suppress a failed trim.
        if alt == 3000 and mach == 1.15:
            # Level 2 exposes FGTrim bracketing and secant iterations for the
            # dedicated tQdot/tPitchTrim axis; keep this scoped to the known
            # boundary case so logs remain actionable.
            f.set_debug_level(2)
        try:
            f["simulation/do_simple_trim"] = 1
        except jsbsim.TrimFailureError as exc:
            ok = False
            txt.append("%d ft M%.2f: JSBSim trim FAILED after N2 %.1f/%.1f%%: %s" %
                       (alt, mach, n2[0], n2[1], exc))
            continue
        worst = 0; gs = []; t0 = f.get_sim_time()
        while f.get_sim_time() < t0 + 8:
            f.run(); worst = max(worst, abs(f["attitude/phi-deg"]))
            if f.get_sim_time() - t0 > 1: gs.append(-f["accelerations/n-pilot-z-norm"])
        case_ok = bool(gs) and worst < 5 and min(gs) > 0.5 and max(gs) < 1.6
        ok = ok and case_ok
        if gs:
            txt.append("%d ft M%.2f: worst roll %.1f deg, g %.2f to %.2f%s" %
                       (alt, mach, worst, min(gs), max(gs), "" if case_ok else " FAIL"))
        else:
            txt.append("%d ft M%.2f: simulation ended before any post-trim samples" % (alt, mach))
    return report("in-air start after FG trim", ok, "; ".join(txt))


if __name__ == "__main__":
    which = sys.argv[3:] or ["ground", "engine", "trim", "highq", "airstart", "takeoff", "speed", "ceiling"]
    res = []
    if "ground" in which: res.append(ground_sit())
    if "engine" in which: res.append(engine())
    if "trim" in which: res.append(trims())
    if "highq" in which: res.append(highq())
    if "airstart" in which: res.append(airstart())
    if "takeoff" in which: res.append(takeoff())
    if "speed" in which: res.append(speed())
    if "ceiling" in which: res.append(ceiling())
    passed = all(res) and bool(res)
    print("ALL PASS" if passed else "SOME FAILED")
    sys.exit(0 if passed else 1)
