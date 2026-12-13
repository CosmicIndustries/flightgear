#!/usr/bin/env python3
"""In-sim check of the Skymaster UVJ in FlightGear on the board.

Usage: fg_insim.py ground|air OUTDIR
Starts `fgfs-mga Cessna337-UVJ fast` (one FlightGear at a time, its own process group),
waits for the scenery, drives the joint through the telnet property server, reads the
joint and the aircraft back, takes screenshots of the outside view, then stops only the
FlightGear it started. Refuses to start if another fgfs is already running.
"""
import math, os, signal, socket, subprocess, sys, time

PORT = 5512
mode, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
logf = open(os.path.join(out, "fg-%s.log" % mode), "w")
report = open(os.path.join(out, "insim-%s.txt" % mode), "w")


def say(s):
    print(s, flush=True); report.write(s + "\n"); report.flush()


if subprocess.run(["pgrep", "-x", "fgfs"], capture_output=True).returncode == 0:
    say("BUSY: another FlightGear is running, not starting a second one"); sys.exit(1)

extra = ["--telnet=%d" % PORT, "--timeofday=noon", "--disable-real-weather-fetch"]
if mode == "air":
    extra += ["--in-air", "--altitude=8000", "--vc=140", "--heading=200", "--enable-freeze"]
AC = os.environ.get("FG_AC", "Cessna337-UVJ")      # any UVJ aircraft, e.g. Cessna337J-UVJ
cmd = [os.path.expanduser("~/.local/bin/fgfs-mga"), AC, "fast", "--no-ffb",
       "--no-terrasync", "--no-photoscenery", "--input", "off", "--"] + extra
fg = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)


class Props:
    def __init__(self):
        self.s = socket.create_connection(("127.0.0.1", PORT), timeout=30)
        self.f = self.s.makefile("rwb", buffering=0)
        self.s.sendall(b"data\r\n")

    def get(self, p):
        self.s.sendall(("get %s\r\n" % p).encode())
        return self.f.readline().decode(errors="replace").strip()

    def num(self, p):
        try:
            return float(self.get(p))
        except ValueError:
            return float("nan")

    def set(self, p, v):
        self.s.sendall(("set %s %s\r\n" % (p, v)).encode())   # data mode: no reply


def shot(name):
    """Capture only the FlightGear window (never the rest of the desktop)."""
    p = os.path.join(out, name)
    w = subprocess.run(["xdotool", "search", "--name", "^FlightGear"], capture_output=True, text=True).stdout.split()
    if w:
        subprocess.run(["import", "-display", ":0", "-window", w[-1], "-resize", "960x", p], capture_output=True)
    return p


def stop():
    try:
        os.killpg(fg.pid, signal.SIGTERM); time.sleep(6); os.killpg(fg.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


try:
    t0 = time.time(); P = None
    while time.time() - t0 < 420:
        time.sleep(5)
        if fg.poll() is not None:
            say("FlightGear exited early (code %s)" % fg.returncode); sys.exit(1)
        ma = int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemAvailable")))
        if ma < 450000:
            say("ABORT: board memory low"); sys.exit(1)
        try:
            P = P or Props()
            if P.get("/sim/sceneryloaded") in ("true", "1"):
                break
        except OSError:
            P = None
    else:
        say("TIMEOUT waiting for scenery"); sys.exit(1)
    say("scenery loaded after %.0f s (freeze %s, alt %.0f ft, %.0f kt)" % (time.time() - t0,
        P.get("/sim/freeze/master"), P.num("/position/altitude-ft"), P.num("/velocities/airspeed-kt")))
    time.sleep(10)
    say("aircraft %s, aero %s" % (P.get("/sim/aircraft"), P.get("/sim/aero")))
    J = "/fdm/jsbsim/uvjoint/"
    say("start: lock=%s locked=%s yaw=%.1f pitch=%.1f" % (P.get("/controls/uvjoint/lock"), P.get(J + "locked"),
                                                         P.num(J + "yaw-deg"), P.num(J + "pitch-deg")))
    say("key u bound: %s | key e: %s | key r: %s" % (P.get("/input/keyboard/key[117]/desc"),
                                                   P.get("/input/keyboard/key[101]/desc"),
                                                   P.get("/input/keyboard/key[114]/desc")))
    names = [P.get("/sim/view[%d]/name" % i) for i in range(8)]
    ext = next((i for i, n in enumerate(names) if "Helicopter" in n), 1)
    P.set("/sim/current-view/view-number", ext)

    if mode == "ground":
        time.sleep(2)
        P.set("/sim/current-view/heading-offset-deg", 90); P.set("/sim/current-view/pitch-offset-deg", -10)
        time.sleep(3); shot("ground-1-locked-side.png")
        # keyboard path: press u then e five times through the X server, as a pilot would
        subprocess.run(["xdotool", "search", "--name", "FlightGear", "windowactivate", "--sync"], capture_output=True)
        subprocess.run(["xdotool", "key", "u"]); time.sleep(0.5)
        for _ in range(5):
            subprocess.run(["xdotool", "key", "e"]); time.sleep(0.3)
        time.sleep(2)
        say("after keys u + 5x e: lock=%s yaw-cmd=%s joint yaw=%.1f deg" % (
            P.get("/controls/uvjoint/lock"), P.get("/controls/uvjoint/yaw-cmd-norm"), P.num(J + "yaw-deg")))
        P.set("/controls/uvjoint/lock", 0)
        P.set("/controls/uvjoint/yaw-cmd-norm", 1); time.sleep(2)
        say("yaw cmd +1: joint yaw %.1f deg (limit 20)" % P.num(J + "yaw-deg"))
        P.set("/sim/current-view/heading-offset-deg", 180); P.set("/sim/current-view/pitch-offset-deg", 60)
        time.sleep(3); shot("ground-2-yaw20-above.png")
        P.set("/controls/uvjoint/yaw-cmd-norm", 0); P.set("/controls/uvjoint/pitch-cmd-norm", 1); time.sleep(2)
        say("pitch cmd +1 (tail up): joint pitch %.1f deg (limit 20)" % P.num(J + "pitch-deg"))
        P.set("/sim/current-view/heading-offset-deg", 90); P.set("/sim/current-view/pitch-offset-deg", -5)
        time.sleep(3); shot("ground-3-tailup20-side.png")
        P.set("/controls/uvjoint/pitch-cmd-norm", -1); time.sleep(2)
        say("pitch cmd -1 (tail down) on the ground: joint pitch %.1f deg (ground limit -5)" % P.num(J + "pitch-deg"))
        time.sleep(1); shot("ground-4-taildown5-side.png")
        P.set("/controls/uvjoint/pitch-cmd-norm", 0); P.set("/controls/uvjoint/lock", 1); time.sleep(2)
        say("lock again: locked=%s yaw=%.2f pitch=%.2f" % (P.get(J + "locked"), P.num(J + "yaw-deg"), P.num(J + "pitch-deg")))
        say("on ground: wow %s %s %s, pitch %.1f roll %.1f" % (P.get("/gear/gear[0]/wow"), P.get("/gear/gear[1]/wow"),
            P.get("/gear/gear[2]/wow"), P.num("/orientation/pitch-deg"), P.num("/orientation/roll-deg")))
    else:
        # started frozen at 6000 ft so it can't dive while the scenery loads
        for e in (0, 1):
            P.set("/controls/engines/engine[%d]/magnetos" % e, 3)
            P.set("/controls/engines/engine[%d]/mixture" % e, 1)
            P.set("/controls/engines/engine[%d]/propeller-pitch" % e, 1)
            P.set("/controls/engines/engine[%d]/throttle" % e, 0.75)
        P.set("/controls/gear/gear-down", "false")
        P.set("/fdm/jsbsim/propulsion/set-running", -1)
        P.set("/sim/freeze/clock", "false"); P.set("/sim/freeze/master", "false")
        time.sleep(2)
        say("engines running: %s %s rpm %.0f %.0f" % (P.get("/engines/engine[0]/running"), P.get("/engines/engine[1]/running"),
            P.num("/engines/engine[0]/rpm"), P.num("/engines/engine[1]/rpm")))
        P.set("/sim/current-view/heading-offset-deg", 180); P.set("/sim/current-view/pitch-offset-deg", 45)

        def sample(secs, label, fn=None):
            rows = []; ts = time.time()
            while time.time() - ts < secs:
                t = time.time() - ts
                if fn:
                    fn(t)
                # a pilot holding 3 deg nose-up and wings level (ailerons and elevator only)
                th, ph = P.num("/orientation/pitch-deg"), P.num("/orientation/roll-deg")
                q, pr = P.num("/fdm/jsbsim/velocities/q-rad_sec"), P.num("/fdm/jsbsim/velocities/p-rad_sec")
                P.set("/controls/flight/aileron", "%.3f" % max(-0.5, min(0.5, -0.02 * ph - 0.3 * pr)))
                P.set("/controls/flight/elevator", "%.3f" % max(-0.5, min(0.5, 0.012 * (th - 2) + 0.5 * q)))
                rows.append((t, P.num("/orientation/heading-deg"), P.num("/fdm/jsbsim/aero/beta-deg"),
                             P.num("/orientation/pitch-deg"), P.num("/orientation/roll-deg"),
                             P.num("/fdm/jsbsim/accelerations/Nz"), P.num(J + "yaw-deg"), P.num(J + "pitch-deg"),
                             P.num("/velocities/airspeed-kt"), P.num("/position/altitude-ft")))
                time.sleep(0.1)
            def r(i):
                v = [x[i] for x in rows]; return "%.1f..%.1f" % (min(v), max(v))
            hd = [x[1] for x in rows]; h0 = hd[0]
            dh = [((h - h0 + 180) % 360) - 180 for h in hd]
            say("%-26s hdg swing %.1f..%.1f  beta %s  pitch %s  roll %s  Nz %s  joint yaw %s pitch %s  kt %s  alt %s"
                % (label, min(dh), max(dh), r(2), r(3), r(4), r(5), r(6), r(7), r(8), r(9)))
            return rows

        sample(25, "settle (pilot holds attitude)")
        sample(8, "locked")
        P.set("/controls/uvjoint/lock", 0)
        sample(16, "fishtail +/-10 deg 0.5 Hz",
               lambda t: P.set("/controls/uvjoint/yaw-cmd-norm", "%.3f" % (0.5 * math.sin(math.pi * t))))
        shot("air-1-fishtail.png")
        P.set("/controls/uvjoint/yaw-cmd-norm", 0); sample(5, "joint centred")
        sample(2, "tail up 4 deg (+0.2)", lambda t: P.set("/controls/uvjoint/pitch-cmd-norm", 0.2))
        shot("air-2-tailup.png")
        P.set("/controls/uvjoint/pitch-cmd-norm", 0); sample(6, "joint centred again")
        P.set("/controls/uvjoint/lock", 1); time.sleep(2)
        say("relocked: locked=%s, crashed=%s, over-g=%s" % (P.get(J + "locked"), P.get("/sim/crashed"),
            P.get("/fdm/jsbsim/systems/crash-detect/over-g")))
    errs = [l.strip() for l in open(os.path.join(out, "fg-%s.log" % mode), errors="replace")
            if any(k in l.lower() for k in ("uvj", "uvjoint", "cessna337-uvj"))
            and any(k in l.lower() for k in ("error", "fail", "not found", "cannot", "unknown"))]
    say("log lines mentioning the UVJ files with an error: %d" % len(errs))
    for e in errs[:10]:
        say("   " + e)
finally:
    stop()
    say("FlightGear stopped")
