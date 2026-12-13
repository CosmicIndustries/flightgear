#!/usr/bin/env python3
"""ctl_probe3.py PORT [--scheme]: round 3 in-sim checks through FlightGear's telnet property interface.
- starts a cold engine (mags BOTH, mixture/prop forward, starter) and reports whether it caught
- flight controls to +1/-1, surface positions read back
- throttle(s) to full for 10 s with the parking brake on
- with --scheme (event input on): writes raw stick values where the user's sticks write them and checks that the
  per-aircraft scheme turns them into the expected control value (same maths as fgfs-mga-controls)
- Air Tractors: flap detents, hopper spray and dump drain the hopper weight, mixture lever drives condition"""
import importlib.machinery, importlib.util, os, socket, sys, time

port = int(sys.argv[1])
scheme = "--scheme" in sys.argv
s = socket.create_connection(("127.0.0.1", port), 20)
s.settimeout(15)
buf = b""


def cmd(c):
    global buf
    s.sendall((c + "\r\n").encode())
    if not c.startswith("get"):
        time.sleep(0.05)
        return None
    while b"\n" not in buf:
        buf += s.recv(4096)
    line, buf = buf.split(b"\n", 1)
    return line.decode(errors="replace").strip()


def get(p):
    v = cmd("get " + p)
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def setp(p, v):
    cmd("set %s %s" % (p, v))


fails = []
cmd("data")
time.sleep(0.3)
ac = get("/sim/aircraft")
twin = get("/engines/engine[1]/running") not in ("", None)
engines = [0, 1] if twin else [0]
print("aircraft %s  sound: enabled=%s volume=%s backend=%s device=%s" % (
    ac, get("/sim/sound/enabled"), get("/sim/sound/volume"), get("/sim/sound/backend"), get("/sim/sound/device-name")))
turbine = get("/engines/engine[0]/n2") not in ("", None)

# ---- engine start if cold
setp("/controls/gear/brake-parking", 1)
for e in engines:
    if str(get("/engines/engine[%d]/running" % e)).lower() in ("true", "1"):
        print("engine[%d] already running at start, rpm %s" % (e, get("/engines/engine[%d]/rpm" % e)))
        continue
    for p, v in (("magnetos", 3), ("mixture", 1), ("propeller-pitch", 1), ("condition", 1), ("throttle", 0.2),
                 ("fuel-pump", 1), ("primer", 3)):
        setp("/controls/engines/engine[%d]/%s" % (e, p), v)
    setp("/controls/fuel/tank[%d]/fuel_selector" % e, 1)
    setp("/controls/engines/engine[%d]/starter" % e, 1)
    t0 = time.time()
    while time.time() - t0 < 15 and str(get("/engines/engine[%d]/running" % e)).lower() not in ("true", "1"):
        time.sleep(0.5)
    time.sleep(1.5)
    setp("/controls/engines/engine[%d]/starter" % e, 0)
    time.sleep(3)
    r = get("/engines/engine[%d]/running" % e)
    print("engine[%d] was cold; start attempt -> running=%s rpm %s" % (e, r, get("/engines/engine[%d]/rpm" % e)))
    setp("/controls/engines/engine[%d]/throttle" % e, 0)
time.sleep(3)

# ---- surfaces
surf = [("elevator", "/controls/flight/elevator", "/surface-positions/elevator-pos-norm"),
        ("aileron", "/controls/flight/aileron", "/surface-positions/left-aileron-pos-norm"),
        ("aileron(R)", "/controls/flight/aileron", "/surface-positions/right-aileron-pos-norm"),
        ("rudder", "/controls/flight/rudder", "/surface-positions/rudder-pos-norm")]
for name, ctl, pos in surf:
    out = []
    for v in (1.0, -1.0, 0.0):
        setp(ctl, v)
        time.sleep(2.0)
        out.append(get(pos))
    moved = all(isinstance(x, float) for x in out) and abs(out[0] - out[1]) > 0.5
    if not moved:
        fails.append("surface " + name)
    print("control %-10s +1 -> %s   -1 -> %s   0 -> %s   %s" % (name, out[0], out[1], out[2], "OK" if moved else "NOT MOVING"))

# ---- trim authority (YASim planes report the elevator position including trim)
if get("/sim/flight-model") == "yasim":
    setp("/controls/flight/elevator", 0)
    setp("/controls/flight/elevator-trim", 1)
    time.sleep(2)
    tp = get("/surface-positions/elevator-pos-norm")
    setp("/controls/flight/elevator-trim", 0)
    print("elevator trim full nose-down -> elevator position %s (expect about 0.55)" % tp)
    if not (isinstance(tp, float) and 0.45 < tp < 0.65):
        fails.append("trim authority")

# ---- throttle
before = [(get("/engines/engine[%d]/rpm" % e), get("/engines/engine[%d]/n2" % e)) for e in engines]
for e in engines:
    setp("/controls/engines/engine[%d]/throttle" % e, 1)
time.sleep(10)
after = [(get("/engines/engine[%d]/rpm" % e), get("/engines/engine[%d]/n2" % e)) for e in engines]
for e in engines:
    setp("/controls/engines/engine[%d]/throttle" % e, 0)
for e, b, a in zip(engines, before, after):
    up = isinstance(a[0], float) and isinstance(b[0], float) and a[0] > max(b[0] * 1.2 + 50, 1000)
    if not up and isinstance(a[1], float) and isinstance(b[1], float):
        up = a[1] > b[1] + 5
    if not up:
        fails.append("throttle engine[%d]" % e)
    print("throttle engine[%d] idle rpm %s n2 %s -> full rpm %s n2 %s   %s" % (e, b[0], b[1], a[0], a[1], "OK" if up else "NO RESPONSE"))
time.sleep(3)

# ---- per-aircraft scheme, through the same raw properties the sticks write
if scheme:
    src = os.path.expanduser("~/builds/fgfs-mga-repo/launcher/src/fgfs-mga-controls")
    ld = importlib.machinery.SourceFileLoader("fmc", src)
    sp = importlib.util.spec_from_loader("fmc", ld)
    m = importlib.util.module_from_spec(sp)
    ld.exec_module(m)
    mp = m.load_map()
    outs = {"aileron": "/controls/flight/aileron", "elevator": "/controls/flight/elevator", "rudder": "/controls/flight/rudder",
            "throttle": "/controls/engines/engine[0]/throttle", "mixture": "/controls/engines/engine[0]/mixture",
            "propeller": "/controls/engines/engine[0]/propeller-pitch"}
    print("scheme for %s: %s" % (ac, "own" if ac in (mp.get("shapes") or {}) else "default"))
    for job, prop in outs.items():
        if job not in mp["axes"]:
            continue
        sh = m.get_shape(mp, job, ac)
        tests = (0.03, 0.5, 1.0) if job in m.STICKS else (0.25, 0.75)
        row = []
        for x in tests:
            setp(m.RAW + job, x)
            time.sleep(2.5)
            got = get(prop)
            want = m.apply_shape(job, x, sh)
            ok = isinstance(got, float) and abs(got - want) < 0.02
            if not ok:
                fails.append("scheme %s %s" % (job, x))
            row.append("in %.2f -> %s (want %.3f)%s" % (x, got if not isinstance(got, float) else "%.3f" % got, want, "" if ok else " WRONG"))
        setp(m.RAW + job, 0.0 if job in m.STICKS else (1.0 if job in ("mixture", "propeller") else 0.0))
        print("  %-9s dz %.2f expo %.2f sens %.2f smooth %.2f: %s" % (job, sh["deadzone"], sh["expo"], sh["sensitivity"],
                                                                     sh["smooth"], "; ".join(row)))
    time.sleep(2)

# ---- Air Tractor systems
if str(ac).startswith("at"):
    setp("/controls/flight/flaps", 0)
    time.sleep(1)
    sets = [get("/sim/flaps/setting[%d]" % i) for i in range(4)]
    print("flap detents (/sim/flaps/setting): %s" % sets)
    if sets[1] in ("", None):
        fails.append("flap detents")
    setp("/controls/engines/engine[0]/mixture", 0.4)
    time.sleep(0.5)
    c = get("/controls/engines/engine[0]/condition")
    setp("/controls/engines/engine[0]/mixture", 1)
    print("mixture lever 0.4 -> condition %s" % c)
    if not (isinstance(c, float) and abs(c - 0.4) < 0.01):
        fails.append("condition lever")
    mx = get("/sim/weight[1]/max-lb")
    setp("/sim/weight[1]/weight-lb", mx)
    setp("/controls/ag/spray", 1)
    time.sleep(5)
    w1 = get("/sim/weight[1]/weight-lb")
    setp("/controls/ag/spray", 0)
    setp("/controls/ag/dump", 1)
    time.sleep(3)
    w2 = get("/sim/weight[1]/weight-lb")
    time.sleep(5)
    w3 = get("/sim/weight[1]/weight-lb")
    print("hopper max %s lb: spray 5 s -> %s lb; dump 3 s -> %s lb; dump 8 s -> %s lb, dump flag now %s" % (
        mx, w1, w2, w3, get("/controls/ag/dump")))
    if not (isinstance(w1, float) and isinstance(w3, float) and w1 < mx and w3 < 1):
        fails.append("hopper")
print("CONTROLS %s" % ("ALL OK" if not fails else "%d PROBLEM(S): %s" % (len(fails), ", ".join(fails))))
s.close()
