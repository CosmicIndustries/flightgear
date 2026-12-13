#!/usr/bin/env python3
"""gear_probe.py PORT NAME SHOTDIR: retractable gear check over telnet, the plane already in the air.
Gear up -> wait -> freeze -> record positions, lever, lights, horn -> side and underside shots from the outside view;
then gear down and the same. Prints one line per measurement."""
import glob, os, shutil, socket, sys, time

port, name, shotdir = int(sys.argv[1]), sys.argv[2], sys.argv[3]
s = socket.create_connection(("127.0.0.1", port), 20)
s.settimeout(20)
buf = b""


def cmd(c):
    global buf
    s.sendall((c + "\r\n").encode())
    if not c.startswith("get"):
        time.sleep(0.05)
        return None
    while b"\n" not in buf:
        buf += s.recv(65536)
    line, buf = buf.split(b"\n", 1)
    return line.decode(errors="replace").strip()


def get(p):
    return cmd("get " + p)


def num(p, d=0.0):
    v = get(p)
    try:
        return float(v)
    except (TypeError, ValueError):
        return {"true": 1.0, "false": 0.0}.get(v, d)


def setp(p, v):
    cmd("set %s %s" % (p, v))


cmd("data")
time.sleep(0.3)
twin = get("/engines/engine[1]/running") not in ("", None)
eng = [0, 1] if twin else [0]


def simwait(sec):
    t = num("/sim/time/elapsed-sec")
    w = time.time() + 6 * sec + 10
    while num("/sim/time/elapsed-sec") < t + sec and time.time() < w:
        time.sleep(0.5)


def hold_level(sec):
    """the in-sim autopilot (ft.nas, mode alt) holds altitude and heading every frame; just wait sim time"""
    simwait(sec)


def state(tag):
    pos = [round(num("/gear/gear[%d]/position-norm" % i), 3) for i in range(3)]
    mp = [num("/engines/engine[%d]/mp-inhg" % e) or num("/engines/engine[%d]/mp-osi" % e) for e in eng]
    line = {
        "tag": tag, "gear_down_lever": get("/controls/gear/gear-down"), "position_norm": pos,
        "three_green": all(p >= 0.999 for p in pos), "in_transit": any(0.001 < p < 0.999 for p in pos),
        "arrow_horn_prop": get("/fdm/jsbsim/systems/gear/warning-horn"),
        "seminole_horn_cond": (any(p < 0.95 for p in pos) and any(m < 14 for m in mp)) if twin else None,
        "mp": [round(m, 1) for m in mp], "throttle": [num("/controls/engines/engine[%d]/throttle" % e) for e in eng],
        "agl_ft": round(num("/position/altitude-agl-ft")), "kias": round(num("/velocities/airspeed-kt")),
        "cosmic_glass": get("/cosmic/glass/status"),
    }
    print(line, flush=True)
    return line


def find_shots(before):
    found = []
    for root in (os.path.expanduser("~"), "/tmp"):
        base = root.count(os.sep)
        for d, subs, files in os.walk(root):
            if d.count(os.sep) - base >= 4:
                subs[:] = []
            subs[:] = [x for x in subs if not x.startswith((".cache", "builds", "cosmic-fleet", ".npm", ".local"))]
            for f in files:
                if f.startswith("fgfs-") and f.endswith((".png", ".jpg")):
                    pth = os.path.join(d, f)
                    if os.path.getmtime(pth) >= before - 1:
                        found.append(pth)
    return found


def shot(label):
    before = time.time()
    cmd("run screen-capture")
    time.sleep(6)
    fs = find_shots(before)
    if fs:
        dst = os.path.join(shotdir, "%s-%s.png" % (name, label))
        shutil.copy(fs[0], dst)
        os.remove(fs[0])
        print("shot", dst, flush=True)
    else:
        print("no screenshot file for", label, flush=True)


views = {}
for i in range(12):
    v = get("/sim/view[%d]/name" % i)
    if v:
        views[i] = v
print("views", views, flush=True)
ext = next((i for i, v in views.items() if "helicopter" in v.lower()), None)
if ext is None:
    ext = next((i for i, v in views.items() if "chase" in v.lower() or "model" in v.lower()), 1)


def outside_shots(label):
    setp("/sim/current-view/view-number", ext)
    time.sleep(2)
    for tag, hdg, pitch in (("side", 90, 0), ("under-a", 50, 35), ("under-b", 50, -35), ("front-under", 180, 30)):
        setp("/sim/current-view/heading-offset-deg", hdg)
        setp("/sim/current-view/pitch-offset-deg", pitch)
        setp("/sim/current-view/field-of-view", 45)
        setp("/sim/current-view/z-offset-m", 11)
        time.sleep(3)
        shot("%s-%s" % (label, tag))
    setp("/sim/current-view/view-number", 0)


# power for level flight with the in-sim autopilot holding altitude and heading, then gear up
for e in eng:
    setp("/controls/engines/engine[%d]/mixture" % e, 1)
    setp("/controls/engines/engine[%d]/propeller-pitch" % e, 1)
setp("/cosmic/ft/hdg", "%.1f" % num("/orientation/heading-deg"))
setp("/cosmic/ft/alt-ft", "%.0f" % num("/position/altitude-ft"))
setp("/cosmic/ft/power-target", 0.8)
setp("/cosmic/ft/power-mode", "thr")
setp("/cosmic/ft/mode", "alt")
simwait(8)
state("start")
setp("/controls/gear/gear-down", "false")
t0 = time.time()
seen = []
for k in range(40):
    hold_level(0.5)
    seen.append([round(num("/gear/gear[%d]/position-norm" % i), 2) for i in range(3)])
    if all(p <= 0.0 for p in seen[-1]):
        break
print("retract trace", seen[::3], flush=True)
hold_level(3)
up = state("gear up, cruise power")
setp("/cosmic/ft/power-target", 0.0)
hold_level(4)
horn = state("gear up, throttle idle (horn should be on)")
setp("/cosmic/test/banner", "TEST PAUSED: gear photos, the sim resumes by itself")
setp("/sim/freeze/master", "true")
outside_shots("up")
setp("/sim/freeze/master", "false")
setp("/cosmic/test/banner", "COSMIC TEST: gear check, hands off")
setp("/cosmic/ft/power-target", 0.8)
setp("/controls/gear/gear-down", "true")
seen = []
for k in range(40):
    hold_level(0.5)
    seen.append([round(num("/gear/gear[%d]/position-norm" % i), 2) for i in range(3)])
    if all(p >= 1.0 for p in seen[-1]):
        break
print("extend trace", seen[::3], flush=True)
hold_level(3)
setp("/cosmic/ft/power-target", 0.0)
hold_level(4)
down = state("gear down, throttle idle (horn should be off)")
setp("/cosmic/test/banner", "TEST PAUSED: gear photos, the sim resumes by itself")
setp("/sim/freeze/master", "true")
outside_shots("down")
# cockpit view of the gear lever and lights, gear down
setp("/sim/current-view/view-number", 0)
setp("/sim/current-view/heading-offset-deg", -25 if not twin else 0)
setp("/sim/current-view/pitch-offset-deg", -30)
setp("/sim/current-view/field-of-view", 55)
time.sleep(3)
shot("down-cockpit-gear")
print("SUMMARY", {"retracts": all(p <= 0.001 for p in up["position_norm"]),
                  "extends": down["three_green"],
                  "horn_on_gear_up_idle": horn["arrow_horn_prop"] in ("1", "true") or bool(horn["seminole_horn_cond"]),
                  "horn_off_gear_down": not (down["arrow_horn_prop"] in ("1", "true") or bool(down["seminole_horn_cond"]))},
      flush=True)
s.close()
