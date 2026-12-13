#!/usr/bin/env python3
"""ft_probe4.py PORT PLANE: POH-style flight test. The flying is done in the sim by ft.nas (every frame); this
script sets its modes and targets over telnet, times everything in sim seconds and writes one JSON line per
measurement. Tests: takeoff ground roll (full power, book takeoff flaps), Vy and Vx climb rates, cruise TAS at
the book's cruise power, then power-off stalls clean (Vs1) and in landing configuration (Vs0)."""
import json, math, os, socket, sys, time

port, plane = int(sys.argv[1]), sys.argv[2]
P = {
    # vr, vx, vy in KIAS (the Champions' books are in mph; converted here); to_flaps (0..1 control); cruise:
    # ("rpm", target) for fixed pitch, ("mp", inHg, rpm) for constant speed, ("thr", lever) for turbines, flown at
    # "alt" ft MSL; gear: retractable
    "archer":    dict(vr=60, vx=64, vy=76, to_flaps=0.0, cruise=("rpm", 2580), alt=4000, gear=False),
    "archer-trainer": dict(vr=60, vx=64, vy=76, to_flaps=0.0, cruise=("rpm", 2580), alt=4000, gear=False),
    "arrow":     dict(vr=65, vx=78, vy=90, to_flaps=0.0, cruise=("mp", 24.5, 2400), alt=4000, gear=True),
    "seminole":  dict(vr=70, vx=82, vy=88, to_flaps=0.0, cruise=("mp", 24.8, 2400), alt=5000, gear=True),
    "decathlon": dict(vr=50, vx=50, vy=71, to_flaps=0.0, cruise=("mp", 24.0, 2500), alt=4000, gear=False),
    "citabria":  dict(vr=50, vx=52, vy=67, to_flaps=0.0, cruise=("rpm", 2500), alt=4000, gear=False),
    "at502b":    dict(vr=70, vx=85, vy=96, to_flaps=0.333, cruise=("thr", 0.75), alt=3000, gear=False),
    "at802":     dict(vr=80, vx=95, vy=105, to_flaps=0.333, cruise=("thr", 0.75), alt=3000, gear=False),
}[plane]
F = "/cosmic/ft/"
s = socket.create_connection(("127.0.0.1", port), 20)
s.settimeout(20)
buf = b""


def cmd(c):
    global buf
    s.sendall((c + "\r\n").encode())
    if not c.startswith("get"):
        return None
    while b"\n" not in buf:
        chunk = s.recv(65536)
        if not chunk:
            # FlightGear closed the connection: it has exited, so stop instead of spinning forever.
            print(json.dumps({"test": "fg_exited", "plane": plane, "wall": time.strftime("%H:%M:%S")}), flush=True)
            sys.exit(3)
        buf += chunk
    line, buf = buf.split(b"\n", 1)
    return line.decode(errors="replace").strip()


def get(p, d=0.0):
    v = cmd("get " + p)
    try:
        return float(v)
    except (TypeError, ValueError):
        return {"true": 1.0, "false": 0.0}.get(v, d)


def setp(p, v):
    cmd("set %s %s" % (p, v))


def simt():
    return get("/sim/time/elapsed-sec")


cmd("data")
time.sleep(0.3)
T0, S0 = time.time(), simt()


def out(**k):
    k["plane"] = plane
    k["sim_t"] = round(simt() - S0, 1)
    k["t"] = round(time.time() - T0, 1)
    print(json.dumps(k), flush=True)


def wait(sec, until=None, every=1.0):
    """wait `sec` sim seconds (or until until() is true); returns True if until() fired"""
    end = simt() + sec
    w_end = time.time() + 6 * sec + 20
    while time.time() < w_end:
        if until is not None and until():
            return True
        if simt() >= end:
            return False
        time.sleep(every)
    return False


twin = cmd("get /engines/engine[1]/running") not in ("", None)
eng = [0, 1] if twin else [0]
asi = "/instrumentation/airspeed-indicator/indicated-speed-kt"
if cmd("get " + asi) in ("", None):
    asi = "/velocities/airspeed-kt"
if not wait(20, lambda: get(F + "loaded") > 0.5):
    out(test="error", what="ft.nas not loaded")
    sys.exit(2)


def power(v):
    setp(F + "power-mode", "none")
    for e in eng:
        setp("/controls/engines/engine[%d]/throttle" % e, v)


hot_started = []


def start_engines():
    for p, v in (("/controls/electrical/switches/battery", 1), ("/controls/electrical/switches/alternator", 1),
                 ("/controls/electric/battery-switch", 1), ("/controls/switches/master-bat", 1),
                 ("/controls/switches/master-alt", 1)):
        setp(p, v)
    for e in eng:
        for p, v in (("magnetos", 3), ("mixture", 1), ("propeller-pitch", 1), ("condition", 1), ("primer", 3),
                     ("magneto[0]", 1), ("magneto[1]", 1), ("fuel-pump", 1)):
            setp("/controls/engines/engine[%d]/%s" % (e, p), v)
        setp("/controls/fuel/tank[%d]/fuel_selector-position" % e, 1)
        setp("/controls/fuel/tank[%d]/fuel_selector" % e, 1)
    for e in eng:
        if get("/engines/engine[%d]/running" % e) > 0.5:
            continue
        setp("/controls/engines/engine[%d]/throttle" % e, 0.2)
        setp("/controls/engines/engine[%d]/magnetos-switch" % e, 4)
        setp("/controls/electric/circuitbreaker/cb_0_2", 0)
        setp("/controls/engines/engine[%d]/starter-switch" % e, 1)
        setp("/controls/engines/engine[%d]/starter" % e, 1)
        wait(15, lambda: get("/engines/engine[%d]/running" % e) > 0.5 or get("/engines/engine[%d]/rpm" % e) > 900, 0.5)
        wait(2)
        setp("/controls/engines/engine[%d]/starter-switch" % e, 0)
        setp("/controls/engines/engine[%d]/starter" % e, 0)
        if get("/engines/engine[%d]/running" % e) < 0.5:
            # same as the aircraft's own Hot Start tutorial
            setp("/engines/engine[%d]/running" % e, 1)
            hot_started.append(e)
        setp("/controls/engines/engine[%d]/magnetos-switch" % e, 3)
        setp("/controls/engines/engine[%d]/throttle" % e, 0.0)


setp("/sim/sound/enabled", "false")   # tests run silent, nothing on the board speaker
setp("/sim/sound/volume", 0)
setp("/sim/freeze/clock", 0)
setp("/cosmic/test/banner", "COSMIC TEST FLIGHT: scripted POH test, hands off")
w0, st0 = time.time(), simt()
time.sleep(5)
out(test="sim_rate", sim_per_wall=round((simt() - st0) / (time.time() - w0), 3), fps=get("/sim/frame-rate"))
start_engines()
out(test="engines", hot_started=hot_started, running=[get("/engines/engine[%d]/running" % e) for e in eng],
    rpm=[round(get("/engines/engine[%d]/rpm" % e)) for e in eng])
if plane.startswith("at"):
    setp("/sim/weight[1]/weight-lb", 0)          # empty hopper for the book's ferry numbers
wt = get("/fdm/jsbsim/inertia/weight-lbs", 0) or get("/yasim/gross-weight-lbs", 0)
BOOK_GROSS = {"archer": 2550, "archer-trainer": 2550, "arrow": 2750, "seminole": 3800,
              "decathlon": 1800, "citabria": 1650}
GROSS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "GROSS_PLANES")
at_gross = bool(os.environ.get("FT_GROSS")) or (os.path.exists(GROSS_FILE) and plane in open(GROSS_FILE).read().split())
if at_gross and plane in BOOK_GROSS and wt > 0:
    # Load up to the book's gross weight, since the book's climb and takeoff figures are at gross. The extra weight
    # is spread over the first four seats (as four people would sit), not piled on the pilot seat: that put the CG
    # so far forward the Archer couldn't rotate (2,485 ft roll).
    need = BOOK_GROSS[plane] - wt
    if need > 0:
        jsb = get("/fdm/jsbsim/inertia/weight-lbs", 0) > 0
        slots = []
        for i in range(4):
            sw = "/sim/weight[%d]/weight-lb" % i
            pm = "/fdm/jsbsim/inertia/pointmass-weight-lbs[%d]" % i
            has_sw, has_pm = get(sw, -1) >= 0, jsb and get(pm, -1) >= 0
            if has_sw or has_pm:
                # FlightGear copies /sim/weight[n] into JSBSim's pointmasses when the set file defines them
                slots.append([q for q, h in ((sw, has_sw), (pm, has_pm)) if h])
        share = need / max(1, len(slots))
        for qs in slots:
            for q in qs:
                setp(q, round(get(q) + share, 1))
        wait(2)
        wt = get("/fdm/jsbsim/inertia/weight-lbs", 0) or get("/yasim/gross-weight-lbs", 0)
out(test="weight", gross_lb=round(wt), fuel_lb=round(get("/consumables/fuel/total-fuel-lbs")),
    at_book_gross=at_gross, cg_x_in=round(get("/fdm/jsbsim/inertia/cg-x-in", 0), 1))
setp("/controls/flight/flaps", P["to_flaps"])
setp("/controls/flight/elevator-trim", 0)
setp("/controls/gear/brake-parking", 1)
power(1.0)
wait(6)
rwy = get("/orientation/heading-deg")
setp(F + "hdg", "%.2f" % rwy)
setp(F + "vr", P["vr"])
setp(F + "rotate-pitch", 8)
if P.get("to_rud") and not os.environ.get("FT_TO_RUD"):
    setp(F + "to-rudder-gain", P["to_rud"])   # taildragger: firmer heading hold on the roll
if os.environ.get("FT_TO_RUD"):
    setp(F + "to-rudder-gain", float(os.environ["FT_TO_RUD"]))   # experiment: nosewheel steering effect on the roll
if P.get("tail_up"):
    setp(F + "tail-up-kias", P["tail_up"][0])
    setp(F + "tail-up-pitch", P["tail_up"][1])
for b in ("brake-parking", "brake-left", "brake-right"):
    setp("/controls/gear/" + b, 0)
setp(F + "mode", "takeoff")
lifted = wait(90, lambda: get(F + "liftoff") > 0.5)
out(test="takeoff_roll", ok=lifted, ground_roll_ft=round(get(F + "liftoff-ft" if lifted else F + "roll-ft")),
    seconds=round(get(F + "liftoff-s" if lifted else F + "roll-s"), 1), liftoff_kias=round(get(F + "liftoff-kias"), 1),
    hdg_err=round(((get("/orientation/heading-deg") - rwy + 540) % 360) - 180, 1), flaps=P["to_flaps"],
    runway_hdg=round(rwy, 1), oat_c=round(get("/environment/temperature-degc"), 1), field_ft=round(get("/position/altitude-ft")))
if not lifted:
    setp(F + "mode", "off")
    power(0)
    sys.exit(1)
if os.environ.get("FT_TAKEOFF_ONLY"):
    setp(F + "mode", "off")
    power(0)
    sys.exit(0)

# ---------- climb out at Vy, clean up
setp(F + "pitch-lo", 0); setp(F + "pitch-hi", 14); setp(F + "pitch-base", 6); setp(F + "kias", P["vy"])
setp(F + "mode", "speed")
wait(10)
if P["gear"]:
    setp("/controls/gear/gear-down", "false")
setp("/controls/flight/flaps", 0)
wait(20)
field = get("/position/altitude-ft")


def climb_test(v, name, secs):
    setp(F + "pitch-lo", -2); setp(F + "pitch-hi", 16); setp(F + "kias", v)
    wait(25)                                                   # settle
    a0, t0 = get("/position/altitude-ft"), simt()
    sp = []
    wait(secs, lambda: sp.append(get(asi)) and False, 2.0)
    fpm = (get("/position/altitude-ft") - a0) / max(1e-3, simt() - t0) * 60
    out(test=name, target_kias=v, mean_kias=round(sum(sp) / max(1, len(sp)), 1), climb_fpm=round(fpm),
        from_ft=round(a0), to_ft=round(get("/position/altitude-ft")), oat_c=round(get("/environment/temperature-degc"), 1),
            hp=round(get("/fdm/jsbsim/propulsion/engine[0]/power-hp", 0), 1))


climb_test(P["vy"], "climb_vy", 45)
climb_test(P["vx"], "climb_vx", 30)
target_alt = max(P["alt"], field + 1500)
setp(F + "kias", P["vy"])
wait(300, lambda: get("/position/altitude-ft") > target_alt - 100, 2.0)

# ---------- cruise
c = P["cruise"]
setp(F + "alt-ft", target_alt)
setp(F + "mode", "alt")
if c[0] == "rpm":
    setp(F + "power-target", c[1])
elif c[0] == "mp":
    setp(F + "power-target", c[1]); setp(F + "rpm-target", c[2])
else:
    setp(F + "power-target", c[1])
setp(F + "power-mode", c[0])
wait(100)
tas_prop = "/instrumentation/airspeed-indicator/true-speed-kt"
if cmd("get " + tas_prop) in ("", None):
    tas_prop = "/fdm/jsbsim/velocities/vtrue-kts"
ktas = []
wait(40, lambda: ktas.append(get(tas_prop)) and False, 2.0)
mp = cmd("get /engines/engine[0]/mp-osi") or cmd("get /engines/engine[0]/mp-inhg")
out(test="cruise", setting=list(c), ktas=round(sum(ktas) / max(1, len(ktas)), 1), kias=round(get(asi), 1),
    alt_ft=round(get("/position/altitude-ft")), rpm=round(get("/engines/engine[0]/rpm")), mp=mp,
    throttle=round(get("/controls/engines/engine[0]/throttle"), 3), tas_source=tas_prop,
    hp=round(get("/fdm/jsbsim/propulsion/engine[0]/power-hp", 0), 1), oat_c=round(get("/environment/temperature-degc"), 1))


def stall(name, flaps, gear_down):
    if P["gear"]:
        setp("/controls/gear/gear-down", "true" if gear_down else "false")
    setp("/controls/flight/flaps", flaps)
    setp(F + "power-mode", "none")
    power(0.0)
    setp(F + "mode", "alt")
    wait(8)
    setp(F + "mode", "stall")
    done = wait(120, lambda: get(F + "stall-done") > 0.5)
    w = get(F + "stall-warn")
    out(test=name, stall_kias=round(get(F + "stall-min"), 1), broke=done, warning_kias=None if w < 0 else round(w, 1),
        flaps=flaps, gear_down=gear_down, alt_lost_ft=round(get(F + "stall-alt-lost")))
    power(1.0)
    setp(F + "pitch-lo", -10); setp(F + "pitch-hi", 12); setp(F + "kias", P["vy"])
    setp(F + "mode", "speed")
    wait(20)
    setp("/controls/flight/flaps", 0)
    if P["gear"]:
        setp("/controls/gear/gear-down", "false")
    setp(F + "pitch-lo", -2); setp(F + "pitch-hi", 16)
    wait(90, lambda: get("/position/altitude-ft") > target_alt - 50, 2.0)
    setp(F + "mode", "alt")
    power(0.6)


power(0.6)
setp(F + "mode", "alt")
wait(30)
stall("stall_clean_vs1", 0.0, False)
stall("stall_landing_vs0", 1.0, True)
power(0.3)
out(test="done")
s.close()
