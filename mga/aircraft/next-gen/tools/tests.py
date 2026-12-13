#!/usr/bin/env python3
"""Standalone JSBSim tests for the Cosmic concept aircraft (no FlightGear needed).
Usage: tests.py AIRCRAFT_ROOT name [test ...]   (AIRCRAFT_ROOT holds Cosmic-<X>/ folders)
Tests: ground trim takeoff cruise top ceiling hyper carrier (catapult + arrested landing, maritime types)"""
import math, os, pickle, sys
import jsbsim
from acceptance import evaluate_steady_window

ROOT, NAME = os.path.abspath(sys.argv[1]), sys.argv[2]
KT = 1.68781
DIRS = dict(b21="Cosmic-B21", rq180="Cosmic-RQ180", f47="Cosmic-F47", sr72="Cosmic-SR72", fury="Cosmic-YFQ44", yfq42="Cosmic-YFQ42", faxx="Cosmic-FAXX", x59="Cosmic-X59", vectis="Cosmic-Vectis", x57="Cosmic-X57", x66="Cosmic-X66")
D = os.path.join(ROOT, DIRS[NAME])
SPEC, _ = pickle.load(open(os.path.join(D, ".mesh.pkl"), "rb"))
NENG = len(SPEC["engines"])
RESULTS = []


def new():
    f = jsbsim.FGFDMExec(D, None)
    f.set_debug_level(0)
    f.set_aircraft_path(D)
    f.set_engine_path(os.path.join(D, "Engines"))
    f.load_model(NAME, False)
    return f


def engines(f, thr=0.0):
    if NAME == "x57": f["propulsion/refuel"] = 1   # battery: the 1 lb placeholder tank never empties
    for i in range(NENG):
        f["propulsion/engine[%d]/set-running" % i] = 1
        f["fcs/throttle-cmd-norm[%d]" % i] = thr


def throttle(f, t, scram=None):
    for i in range(NENG):
        is_scram = SPEC["engines"][i][0].startswith("SR72-scram")
        f["fcs/throttle-cmd-norm[%d]" % i] = (scram if (is_scram and scram is not None) else t)


def wow(f):
    out = []
    for i in range(3 + len(SPEC["gear"]["structure"])):
        pre = "gear" if i < 3 else "contact"
        if f["%s/unit[%d]/WOW" % (pre, i)] > 0.5: out.append(i)
    return out


def report(name, ok, text):
    # None means the test is BLOCKED by a missing simulator capability or
    # prerequisite; it is never counted as a pass.
    status = "PASS" if ok is True else ("BLOCKED" if ok is None else "FAIL")
    print("%-34s %-7s %s" % (name, status, text)); sys.stdout.flush()
    RESULTS.append((name, status, text))
    return status


def ground_ic(f):
    f["ic/terrain-elevation-ft"] = 0.0; f["ic/h-agl-ft"] = -SPEC["z_ground"] * 3.28084 - 0.5
    f["ic/vc-kts"] = 0; f["ic/theta-deg"] = 0; f["ic/psi-true-deg"] = 90
    f["ic/lat-geod-deg"] = 32.2; f["ic/long-gc-deg"] = -82.8
    f["gear/gear-cmd-norm"] = 1


def ground():
    f = new(); ground_ic(f); f.run_ic(); engines(f, 0)
    f["fcs/left-brake-cmd-norm"] = 1; f["fcs/right-brake-cmd-norm"] = 1
    maxp = 0; maxv = 0
    while f.get_sim_time() < 30:
        f.run(); maxp = max(maxp, abs(f["attitude/theta-deg"])); maxv = max(maxv, f["velocities/vg-fps"] / KT)
    W = f["inertia/weight-lbs"]
    loads = [f["gear/unit[%d]/compression-ft" % i] for i in range(3)]
    # spring = share*Wmax/0.30 (fdmgen); load = spring*compression
    Wmax = SPEC["mass"]["empty_lb"] + sum(t[1] for t in SPEC["mass"]["tanks"]) + SPEC["mass"].get("payload_lb", 0)
    nl = loads[0] * SPEC["gear"]["wheels"][0][2] * Wmax / 0.30 / W
    report("parked, brakes on, idle", maxp < 3 and maxv < 2 and wow(f) == [0, 1, 2],
           "pitch %.2f deg, moved %.1f kt max, wheels on ground %s, nose wheel carries %.0f%%" % (
               f["attitude/theta-deg"], maxv, wow(f), 100 * nl))
    f["fcs/left-brake-cmd-norm"] = 0; f["fcs/right-brake-cmd-norm"] = 0
    t0 = f.get_sim_time()
    while f.get_sim_time() < t0 + 60: f.run()
    v = f["velocities/vg-fps"] / KT
    report("brakes off, idle 60 s", v < 40 and abs(f["attitude/theta-deg"]) < 3, "rolls to %.1f kt" % v)


def air(alt, kt=None, mach=None, gear=0, thr=0.8):
    f = new()
    f["ic/h-sl-ft"] = alt
    if mach: f["ic/mach"] = mach
    else: f["ic/vc-kts"] = kt
    f["ic/gamma-deg"] = 0; f["ic/psi-true-deg"] = 90; f["gear/gear-cmd-norm"] = gear
    f.run_ic(); engines(f, thr)
    return f


class AP:
    """Altitude / vertical-speed / pitch hold on the stick, as a pilot would fly it. Elevator cmd + = nose down."""
    def __init__(self): self.i = 0.0

    def __call__(self, f, alt=None, vs=None, theta=None):
        dt = f.get_delta_t(); q = f["velocities/q-aero-rad_sec"]
        if theta is not None:
            e = theta - f["attitude/theta-deg"]; kp, ki = 0.04, 0.02
        else:
            tv = vs if vs is not None else max(-60, min(60, 0.1 * (alt - f["position/h-sl-ft"])))
            e = tv - f["velocities/h-dot-fps"]; kp, ki = 0.004, 0.0015
        fc = SPEC["fcs"]
        if fc.get("gmax") and not (f["gear/unit[1]/WOW"] or f["gear/unit[2]/WOW"]):   # FBW pitch-rate mode once the mains are off
            # fly-by-wire types: the stick commands pitch rate, so fly the attitude / flight path
            qmax = fc.get("qmax", 0.6); V = max(100.0, f["velocities/vt-fps"])
            if theta is not None: qd = 0.6 * math.radians(e)
            else:
                if vs is None:   # gentler altitude capture when fast: the g limits cap how quickly the flight path can bend
                    e = max(-60, min(60, 0.1 * min(1.0, 1500.0 / V) * (alt - f["position/h-sl-ft"]))) - f["velocities/h-dot-fps"]
                self.i = max(-0.05, min(0.05, self.i + 0.02 * (e / V) * dt))
                qd = 0.5 * (e / V) + self.i
            qd = max(-qmax, min(qmax, qd))
            f["fcs/elevator-cmd-norm"] = max(-1, min(1, -qd / (qmax if qd > 0 else 0.6 * qmax)))
            f.run(); return
        self.i = max(-1, min(1, self.i - ki * e * dt))
        f["fcs/elevator-cmd-norm"] = max(-1, min(1, self.i - kp * e + 0.8 * q))
        f.run()


def trim(f):
    """Run JSBSim trim and require its explicit completion flag."""
    try:
        f["simulation/do_simple_trim"] = 1
        return f["simulation/trim-completed"] == 1
    except Exception:
        return False


def trim_hands_off():
    vr = SPEC["vr_kt"]; ca, cm = SPEC["cruise"]
    cases = [(3000, vr * 1.35, None, 1), (3000, vr * 1.9, None, 0), (ca, None, cm, 0)]
    if NAME == "x57": cases = [(3000, 115, None, 1), (8000, 149, None, 0), (12000, 130, None, 0)]
    if NAME == "sr72": cases = [(3000, vr * 1.35, None, 1), (30000, None, 0.9, 0), (65000, None, 3.0, 0), (80000, None, 5.0, 0)]
    for alt, kt, mach, gear in cases:
        f = air(alt, kt, mach, gear, thr=0.8 if NAME != "sr72" else (0.95 if (mach or 0) < 2 else (1.0 if (mach or 0) < 3 else 0.0)))
        if NAME == "sr72" and mach and mach >= 3: throttle(f, 0.0, scram=0.55)
        ok_trim = trim(f)
        h0 = f["position/h-sl-ft"]; t0 = f.get_sim_time()
        while f.get_sim_time() < t0 + 30: f.run()
        dh = f["position/h-sl-ft"] - h0; g = -f["accelerations/n-pilot-z-norm"]
        # then a kick: 1 s of aileron and rudder, let go, watch 30 s
        t1 = f.get_sim_time(); worst = 0; late_b = 0
        while f.get_sim_time() < t1 + 31:
            k = f.get_sim_time() - t1
            f["fcs/aileron-cmd-norm"] = 0.3 if k < 1 else 0.0
            f["fcs/rudder-cmd-norm"] = 0.3 if k < 1 else 0.0
            f.run(); worst = max(worst, abs(f["attitude/phi-deg"]))
            if k > 21: late_b = max(late_b, abs(f["aero/beta-deg"]))
        endbank = f["attitude/phi-deg"]
        label = "hands-off %d ft %s%s" % (alt, ("%d kt" % kt) if kt else ("M%.1f" % mach), " gear down" if gear else "")
        report(label, ok_trim and worst < 45 and late_b < 2 and abs(dh) < 1500 and 0.85 < g < 1.15,
               ("trimmed" if ok_trim else "TRIM FAILED") + ", 30 s hands-off: altitude %+.0f ft, %.2f g. After a 1 s aileron+rudder kick: max bank %.0f deg, bank %.0f deg 30 s later, sideslip settles under %.1f deg" % (
                   dh, g, worst, endbank, late_b))


def takeoff():
    f = new(); ground_ic(f); f.run_ic(); engines(f, 0)
    if NAME in ("x57", "x66"): f["fcs/flap-cmd-norm"] = 1.0
    for _ in range(240): f.run()
    full = 1.0 if NAME in ("f47", "sr72", "faxx", "x59") else 0.98
    throttle(f, full, scram=0.0)
    vr = SPEC["vr_kt"]; th = dict(b21=11, rq180=11, f47=12, sr72=10, fury=10, yfq42=10, faxx=12, x59=9, vectis=10, x57=8, x66=8)[NAME]
    t0 = f.get_sim_time(); lift = None; maxth = 0; strike = False; ap = AP()
    fbw = bool(SPEC["fcs"].get("gmax")); ri = -0.3
    while f.get_sim_time() < t0 + 90:
        v = f["velocities/vc-kts"]
        # Rotation as a pilot flies it (Cosmic Dec 10 2026): a firm pull at Vr for about 4 deg/s, easing off near the takeoff
        # attitude, then hold it once the mains are off. Before, an attitude hold chased a slowly ramping target and the
        # stick inputs were so small that the fast-accelerating fighters lifted off at 205 to 230 kt.
        if v < vr: f["fcs/elevator-cmd-norm"] = 0; f.run(); tgt = f["attitude/theta-deg"]
        elif lift is None and fbw and (f["gear/unit[1]/WOW"] or f["gear/unit[2]/WOW"]):
            q = math.degrees(f["velocities/q-aero-rad_sec"]); want = max(0.0, min(4.0, th - f["attitude/theta-deg"]))
            ri = max(-1.0, min(0.3, ri - 0.3 * (want - q) * f.get_delta_t()))
            f["fcs/elevator-cmd-norm"] = max(-1.0, min(1.0, ri - 0.08 * (want - q))); f.run(); tgt = f["attitude/theta-deg"]
        else: tgt = min(th, max(tgt, f["attitude/theta-deg"]) + 4.0 * f.get_delta_t()); ap(f, theta=tgt)
        maxth = max(maxth, f["attitude/theta-deg"])
        w = wow(f)
        if any(u >= 3 for u in w): strike = True
        if lift is None and not w and f["position/h-agl-ft"] > 1:
            lift = (v, f["position/distance-from-start-mag-mt"], f.get_sim_time() - t0, f["attitude/theta-deg"], maxth)
        if lift and f.get_sim_time() > lift[2] + t0 + 15: break
    if lift:
        h_after_15s = f["position/h-agl-ft"]
        speed_band = SPEC.get("liftoff_speed_band_kt")
        roll_limit = SPEC.get("takeoff_ground_roll_max_ft")
        climb_ok = h_after_15s >= 100.0
        attitude_ok = 0.0 <= lift[3] <= 25.0
        early_liftoff = lift[0] < vr
        sourced_speed_ok = (
            speed_band is not None
            and len(speed_band) == 2
            and float(speed_band[0]) <= lift[0] <= float(speed_band[1])
        )
        sourced_roll_ok = roll_limit is not None and lift[1] * 3.28084 <= float(roll_limit)
        hard_fail = strike or not climb_ok or not attitude_ok or early_liftoff
        if hard_fail:
            status = False
        elif speed_band is None or roll_limit is None:
            status = None
        else:
            status = sourced_speed_ok and sourced_roll_ok
        band_text = (
            "%.0f-%.0f kt" % (float(speed_band[0]), float(speed_band[1]))
            if speed_band is not None else "UNSPECIFIED (no sourced liftoff band)"
        )
        roll_text = (
            "%.0f ft" % float(roll_limit)
            if roll_limit is not None else "UNSPECIFIED (no sourced takeoff-roll limit)"
        )
        return report("takeoff (%s), rotate %d kt" % ("full burner" if full == 1.0 else "full dry power", vr), status,
                      "airborne at %.0f kt (sourced band %s) after %.0f ft (sourced roll limit %s) at %.1f deg pitch; "
                      "15 s later %.0f ft AGL; climb %s, attitude %s, early-liftoff %s, structural strike %s" % (
                          lift[0], band_text, lift[1] * 3.28084, roll_text, lift[3],
                          h_after_15s, "PASS" if climb_ok else "FAIL",
                          "PASS" if attitude_ok else "FAIL", "yes" if early_liftoff else "no",
                          "yes" if strike else "no"))
    return report("takeoff", False, "no liftoff in 90 s; speed %.0f kt" % f["velocities/vc-kts"])


def cruise():
    """Hold cruise and require a continuous stabilized window, not just a final sample."""
    alt, M = SPEC["cruise"]
    f = air(alt, mach=M, thr=0.7)
    ok_trim = trim(f)
    ap = AP()
    if NAME == "sr72":
        throttle(f, 0.0, scram=0.6)
    t0 = f.get_sim_time()
    thr = 0.7 if NAME != "sr72" else 0.6
    ff = []
    samples = []
    next_sample = t0 + 121.0
    while f.get_sim_time() < t0 + 240:
        err = M - f["velocities/mach"]
        thr = max(0.0, min(0.98, thr + 0.02 * err * 10 * (1 / 120)))
        if NAME == "sr72":
            throttle(f, 0.0, scram=thr)
        else:
            throttle(f, thr)
        ap(f, alt=alt)
        now = f.get_sim_time()
        if now + 1e-9 >= next_sample:
            samples.append((
                now - t0,
                f["velocities/mach"],
                f["position/h-sl-ft"],
                f["aero/qbar-psf"],
            ))
            next_sample += 1.0
            ff.append(sum(
                f["propulsion/engine[%d]/fuel-flow-rate-pps" % i]
                for i in range(NENG)
            ))
    steady = evaluate_steady_window(samples)
    if not ok_trim:
        return report("cruise %d ft Mach %.2f" % (alt, M), False,
                      "initial trim failed; cruise performance result is inadmissible")
    if steady is None:
        return report("cruise %d ft Mach %.2f" % (alt, M), False,
                      "no continuous 60 s stabilized window: Mach span/drift, altitude drift, "
                      "dynamic-pressure span or sample coverage exceeded the strict criteria")

    mach_error = abs(steady["mean_mach"] - M)
    altitude_error = abs(steady["mean_altitude_ft"] - alt)
    within_reference = mach_error <= 0.03 and altitude_error <= 500.0 and thr < 0.97
    stable_summary = (
        "steady Mach %.3f (target %.3f), altitude %.0f ft (target %d), "
        "window %.0f s, Mach span %.4f, Mach drift %.5f/min, "
        "altitude drift %.1f ft/min, qbar span %.2f%%" % (
            steady["mean_mach"], M, steady["mean_altitude_ft"], alt,
            steady["duration_s"], steady["mach_span"],
            steady["mach_drift_per_min"], steady["altitude_drift_fpm"],
            100 * steady["qbar_relative_span"],
        )
    )

    if NAME == "x57":
        kw = sum(
            f["propulsion/engine[%d]/thrust-lbs" % i]
            for i in range(NENG)
        ) * f["velocities/vtrue-fps"] / 0.82 / 737.6
        hours = 47.0 / (kw / 0.90)
        return report(
            "cruise %d ft %.0f kt" % (alt, f["velocities/vtrue-kts"]),
            None,
            stable_summary + (
                "; estimated shaft power %.0f kW and nominal battery time %.0f min "
                "(BLOCKED as performance acceptance: model has no validated SOC/depletion, "
                "thermal limits or reserve model)" % (kw, hours * 60)
            ),
        )

    pph = 3600 * sum(ff) / max(len(ff), 1)
    fuel = sum(t[1] for t in SPEC["mass"]["tanks"])
    tas_kt = f["velocities/vtrue-kts"]
    hours = 0.85 * fuel / max(pph, 1)
    ok = within_reference
    return report(
        "cruise %d ft Mach %.2f" % (alt, M),
        ok,
        stable_summary + (
            "; throttle %.1f%%, fuel flow %.0f lb/h, 85%% usable-fuel estimate "
            "%.1f h / %.0f nm (no climb or reserve)" % (
                100 * thr, pph, hours, hours * tas_kt
            )
        ),
    )


def top():
    """Measure transient peak and a stabilized full-power Mach plateau separately.

    A failed trim invalidates the run. A peak reached during acceleration is
    diagnostic only and cannot satisfy the steady-state top-speed requirement.
    """
    alt, mach_ref, mode = SPEC["top"]
    full = 1.0 if mode == "burner" else 0.98
    f = air(alt, mach=SPEC.get("top_start", 0.85 if NAME != "sr72" else 2.0) if NAME != "x57" else 0.18, thr=full)
    if NAME == "sr72": throttle(f, full, scram=0.0)
    ok_trim = trim(f)
    if not ok_trim:
        return {"trim_ok": False, "peak_mach": None, "steady": None}
    throttle(f, full, scram=0.0 if NAME == "sr72" else None)
    ap = AP()
    peak = f["velocities/mach"]
    t0 = f.get_sim_time()
    samples = []
    next_sample = t0 + 1.0
    while f.get_sim_time() < t0 + 900:
        ap(f, alt=alt)
        mach = f["velocities/mach"]
        peak = max(peak, mach)
        now = f.get_sim_time()
        if now + 1e-9 >= next_sample:
            samples.append((now - t0, mach, f["position/h-sl-ft"], f["aero/qbar-psf"]))
            next_sample += 1.0
    steady = evaluate_steady_window(samples)
    return {"trim_ok": True, "peak_mach": peak, "steady": steady}


def ceiling():
    alt, M = SPEC["cruise"]
    SUP = dict(f47=1.3, faxx=1.3, x59=1.4)
    if NAME in SUP: f = air(40000, mach=SUP[NAME], thr=1.0)
    elif NAME == "x57": f = air(5000, mach=0.19, thr=0.98)
    else: f = air(alt - 10000 if alt > 30000 else 30000, mach=min(M, 0.85), thr=0.98)
    for i, (_, cap) in enumerate(SPEC["mass"]["tanks"]):
        f["propulsion/tank[%d]/contents-lbs" % i] = 0.5 * cap
    ok_trim = trim(f); throttle(f, 1.0 if NAME in SUP else 0.98); ap = AP()
    m_hold = SUP.get(NAME, 0.19 if NAME == "x57" else min(M, 0.85))
    t0 = f.get_sim_time(); log = []; n = 0
    while f.get_sim_time() < t0 + 3600 and (NAME == "x57" or f["propulsion/total-fuel-lbs"] > 0.1 * sum(t[1] for t in SPEC["mass"]["tanks"])):
        m = f["velocities/mach"]
        ap(f, vs=max(-20, min(400 if NAME in SUP else (15 if NAME == "x57" else 120), 1500 * (m - m_hold))))   # speed on the pitch: climb at the climb Mach
        n += 1
        if n % 120 == 0: log.append((f.get_sim_time(), f["position/h-sl-ft"], m))
    # service ceiling: highest altitude where the 60 s average climb was still 100 ft/min or more at the climb Mach
    hi = 0
    for i in range(60, len(log)):
        (t_a, h_a, _), (t_b, h_b, _) = log[i - 60], log[i]
        if (h_b - h_a) / (t_b - t_a) * 60 >= 100 and min(x[2] for x in log[i - 60:i + 1]) >= m_hold - 0.04 \
                and max(x[2] for x in log[i - 60:i + 1]) <= m_hold + 0.04:
            hi = max(hi, h_b)
    return hi, ok_trim


def hyper():
    """SR-72: from Mach 3.2 at 75,000 ft, scramjet full, climb to 80,000 ft and accelerate."""
    f = air(75000, mach=3.2, thr=0.0)
    throttle(f, 0.0, scram=0.6); ok_trim = trim(f); throttle(f, 0.0, scram=1.0); ap = AP()
    best = 0; t0 = f.get_sim_time(); t6 = None
    while f.get_sim_time() < t0 + 900 and f["propulsion/total-fuel-lbs"] > 5000:
        ap(f, alt=80000); m = f["velocities/mach"]; best = max(best, m)
        if t6 is None and m >= 6.0: t6 = f.get_sim_time() - t0
    return best, t6, f["position/h-sl-ft"], f["propulsion/total-fuel-lbs"], ok_trim


def catapult():
    """Catapult launch at full weight from a 60 ft deck: launch bar down, full power on the brakes, fire."""
    mt = SPEC["maritime"]
    f = new(); ground_ic(f); f.run_ic(); engines(f, 0)
    f["fcs/left-brake-cmd-norm"] = 1; f["fcs/right-brake-cmd-norm"] = 1
    f["systems/launchbar/cmd-norm"] = 1
    while f.get_sim_time() < 3: f.run()
    throttle(f, 1.0)
    while f.get_sim_time() < 6: f.run()
    lb = f["systems/launchbar/pos-norm"]; nose = f["gear/unit[0]/WOW"]
    f["fcs/left-brake-cmd-norm"] = 0; f["fcs/right-brake-cmd-norm"] = 0
    f["systems/catapult/cmd"] = 1
    h0 = f["position/h-sl-ft"]; t0 = f.get_sim_time(); dist = 0.0; end = None; edge = None; peak = 0; minh = 0; strike = False
    ap = AP(); tgt = None; maxn = 0
    while f.get_sim_time() < t0 + 25:
        dt = f.get_delta_t()
        if f.get_sim_time() > t0 + 0.5: f["systems/catapult/cmd"] = 0          # key released; the shot is latched
        firing = f["systems/catapult/launch"] > 0.5
        if firing or end is None:
            f.run()
        elif tgt is None and f["attitude/theta-deg"] < 9:
            f["fcs/elevator-cmd-norm"] = -0.8; f.run()            # catapult trim / FCS rotation off the end of the stroke
        else:
            tgt = 12.0; ap(f, theta=tgt)
        dist += f["velocities/vg-fps"] * dt
        if firing: peak = max(peak, f["accelerations/udot-ft_sec2"] / 32.174)
        if end is None and not firing and f.get_sim_time() > t0 + 0.3:
            end = (f["velocities/vc-kts"], dist, f.get_sim_time() - t0)
        if edge is None and dist > mt["stroke_ft"] + 40:
            edge = f.get_sim_time(); f["position/terrain-elevation-asl-ft"] = -60.0
        if os.environ.get("CATDBG") and int(f.get_sim_time() * 4) != int((f.get_sim_time() - dt) * 4) and f.get_sim_time() < t0 + 10:
            print("   t %.2f dist %.0f kt %.0f theta %.1f alpha %.1f h %.1f vs %.0f elev %.2f wow %s" % (f.get_sim_time() - t0, dist, f["velocities/vc-kts"],
                  f["attitude/theta-deg"], f["aero/alpha-deg"], f["position/h-sl-ft"] - h0, f["velocities/h-dot-fps"], f["fcs/elevator-cmd-norm"], wow(f)))
        if edge is not None:
            minh = min(minh, f["position/h-sl-ft"] - h0)
            if f.get_sim_time() > edge + 2: f["gear/gear-cmd-norm"] = 0
        hit = [u for u in wow(f) if u >= 3]
        if hit and not strike:
            strike = True; print("   structure contact %s at t=%.1f s, %.0f ft, theta %.1f, firing %d" % (
                [SPEC["gear"]["structure"][u - 3][0] for u in hit], f.get_sim_time() - t0, dist, f["attitude/theta-deg"], firing))
    vs = f["velocities/h-dot-fps"]; h = f["position/h-sl-ft"] - h0
    ok = (end is not None and end[0] >= SPEC["vr_kt"] and minh > -20 and vs > 0 and h > 0 and peak <= 5 and not strike
          and lb > 0.9 and nose)
    # This is only a static-deck JSBSim subsystem exercise. A full carrier launch
    # remains BLOCKED until FlightGear proves relative ship motion, launch-bar /
    # shuttle contact, holdback release, stroke geometry and actual deck-edge state.
    return report("catapult subsystem, static deck (%.0f lb)" % mt["Wmax_lb"], None if ok else False,
                  "static-deck mechanism subset %s; C-13-1 model stroke %.0f ft, launch bar %s, shuttle %.0f lbf: "
                  "off stroke at %.0f kt after %.0f ft in %.1f s, peak %.1f g; 25 s later %+.0f ft, "
                  "climb %.0f ft/min; structural contact: %s. FULL CARRIER INTEGRATION BLOCKED." % (
                      "met its internal checks" if ok else "failed its internal checks",
                      mt["stroke_ft"], "down" if lb > 0.9 else "NOT DOWN", mt["cat_force_lbf"],
                      end[0] if end else 0, end[1] if end else 0, end[2] if end else 0,
                      peak, h, vs * 60, "yes" if strike else "no"))


def trap():
    """Do not claim a carrier arrestment in standalone JSBSim.

    This harness has no physical wire span/contact geometry. The previous
    implementation forced the arrestor-wire-engaged property at main-gear WOW,
    which was not a hook capture event and could create an artificial PASS.
    The real test must run in FlightGear with a moving deck and prove the
    engine-generated hook/wire engagement transition.
    """
    return report(
        "carrier wire capture",
        None,
        "BLOCKED: standalone JSBSim has no carrier-wire collision geometry; "
        "never force-set arrestor-wire-engaged-hook. Validate actual hook/wire "
        "contact, relative deck speed, engagement speed, tension, payout, "
        "absorbed energy, run-out and bolter in integrated FlightGear."
    )

if __name__ == "__main__":
    which = sys.argv[3:] or ["ground", "trim", "takeoff", "cruise", "top"] + (["hyper"] if NAME == "sr72" else ["ceiling"])
    print("== %s ==" % SPEC["title"])
    if "ground" in which: ground()
    if "trim" in which: trim_hands_off()
    if "takeoff" in which: takeoff()
    if "cruise" in which: cruise()
    if "top" in which:
        alt, ref, mode = SPEC["top"]
        result = top()
        if not result["trim_ok"]:
            report("top speed at %d ft (%s)" % (alt, mode), False,
                   "trim did not converge; no performance result is admissible")
        elif result["steady"] is None:
            peak = result["peak_mach"]
            report("top speed at %d ft (%s)" % (alt, mode), False,
                   "transient peak Mach %.3f; NO 60 s stabilized window within 900 s; target %.3f" % (peak, ref))
        else:
            steady = result["steady"]
            # ±0.05 Mach is a declared comparison band for approximate public
            # concept targets, not an uncertainty interval or certification limit.
            tolerance = float(SPEC.get("top_tolerance_mach", 0.05))
            steady_mach = steady["mean_mach"]
            in_band = abs(steady_mach - ref) <= tolerance
            report("top speed at %d ft (%s)" % (alt, mode), in_band,
                   "steady Mach %.3f (target %.3f ± %.3f); transient peak %.3f; "
                   "window %.0f s, Mach span %.4f, altitude drift %.1f ft/min, "
                   "qbar span %.2f%%" % (
                       steady_mach, ref, tolerance, result["peak_mach"],
                       steady["duration_s"], steady["mach_span"],
                       steady["altitude_drift_fpm"], 100 * steady["qbar_relative_span"]))
    if "ceiling" in which:
        tgt = dict(b21=50000, rq180=60000, f47=55000, sr72=60000, fury=45000, yfq42=45000, faxx=50000, x59=55000, vectis=45000, x57=14000, x66=37000)[NAME]
        h, ok_trim = ceiling()
        ceiling_band = SPEC.get("service_ceiling_band_ft")
        if not ok_trim or h <= 0:
            status = False
        elif ceiling_band is None:
            status = None
        else:
            status = float(ceiling_band[0]) <= h <= float(ceiling_band[1])
        band_text = (
            "%.0f-%.0f ft" % (float(ceiling_band[0]), float(ceiling_band[1]))
            if ceiling_band is not None else "UNSPECIFIED (no sourced two-sided ceiling band)"
        )
        report("service ceiling (half fuel)", status,
               "measured 100 ft/min boundary %.0f ft; reported reference %.0f ft; acceptance band %s; trim %s" %
               (h, tgt, band_text, "PASS" if ok_trim else "FAIL"))
    if NAME == "x59" and ("top" in which):
        f = air(55000, mach=1.42, thr=1.0); trim(f); throttle(f, 1.0); ap = AP(); t0 = f.get_sim_time()
        while f.get_sim_time() < t0 + 180: ap(f, alt=55000)
        m = f["velocities/mach"]
        report("design cruise, Mach 1.42 at 55,000 ft", m >= 1.40, "after 3 min on full burner holding 55,000 ft: Mach %.2f, %.0f lb/h" % (
            m, 3600 * f["propulsion/engine[0]/fuel-flow-rate-pps"]))
    if "carrier" in which or ("maritime" in SPEC and not sys.argv[3:]):
        catapult(); trap()
    if "hyper" in which:
        b, t6, h, fu, ok_trim = hyper()
        report("scramjet run to Mach 6 at 80,000 ft", ok_trim and b >= 5.9 and 75000 <= h <= 85000 and fu > 0,
               "reaches Mach %.2f%s; altitude %.0f ft; %.0f lb fuel left; trim %s" % (
                   b, (" (Mach 6 after %.0f s)" % t6) if t6 else "", h, fu, "PASS" if ok_trim else "FAIL"))
    counts = {state: sum(1 for result in RESULTS if result[1] == state)
              for state in ("PASS", "FAIL", "BLOCKED")}
    print("RESULT SUMMARY: %d PASS, %d FAIL, %d BLOCKED" %
          (counts["PASS"], counts["FAIL"], counts["BLOCKED"]))
    if counts["FAIL"] == 0 and counts["BLOCKED"] == 0:
        print("ALL PASS")
    else:
        print("NOT GREEN: required tests failed or are blocked")
        sys.exit(1)
