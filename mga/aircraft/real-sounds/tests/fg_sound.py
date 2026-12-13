#!/usr/bin/env python3
"""Engine-start sound check for any aircraft on the AeonWave build.

Usage: FG_AC=arrow fg_sound.py OUTDIR
Starts FlightGear on the ground (refuses if one is already running), runs the
aircraft's own Autostart, holds the starter on both engines as a pilot would,
then counts the AeonWave buffer errors in the log and reads which engine and
starter sounds are playing. Stops only the FlightGear it started.
"""
import os, signal, socket, subprocess, sys, time

PORT = 5512
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
AC = os.environ.get("FG_AC", "arrow")
logp = os.path.join(out, "fg-sound-%s.log" % AC)
logf = open(logp, "w")
report = open(os.path.join(out, "sound-%s.txt" % AC), "w")


def say(s):
    print(s, flush=True); report.write(s + "\n"); report.flush()


if subprocess.run(["pgrep", "-x", "fgfs"], capture_output=True).returncode == 0:
    say("BUSY: another FlightGear is running, not starting a second one"); sys.exit(1)

cmd = [os.path.expanduser("~/.local/bin/fgfs-mga"), AC, "fast", "--aeonwave", "--no-ffb",
       "--no-terrasync", "--no-photoscenery", "--input", "off", "--",
       "--telnet=%d" % PORT, "--timeofday=noon", "--disable-real-weather-fetch"]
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
        self.s.sendall(("set %s %s\r\n" % (p, v)).encode())


def count(*keys):
    return sum(1 for l in open(logp, errors="replace") if any(k in l for k in keys))


try:
    t0 = time.time(); P = None
    while time.time() - t0 < 420:
        time.sleep(5)
        if fg.poll() is not None:
            say("FlightGear exited early (code %s)" % fg.returncode); sys.exit(1)
        try:
            P = P or Props()
            if P.get("/sim/sceneryloaded") in ("true", "1"):
                break
        except OSError:
            P = None
    else:
        say("TIMEOUT waiting for scenery"); sys.exit(1)
    time.sleep(8)
    say("aircraft %s, sound backend %s" % (P.get("/sim/aircraft"), P.get("/sim/sound/backend")))
    say("before start: buffer errors in log %d" % count("aaxEmitterAddBuffer", "Unable to create buffer"))
    P.set("/sim/model/autostart", "true"); time.sleep(2)
    for e in (0, 1):     # the same switches by hand, for planes with no autostart
        for k, v in (("magnetos", 3), ("mixture", 1), ("condition", 1), ("cutoff", "false"),
                     ("propeller-pitch", 1), ("fuel-pump", "true")):
            P.set("/controls/engines/engine[%d]/%s" % (e, k), v)
    P.set("/controls/electric/battery-switch", "true"); P.set("/controls/engines/engine[0]/master-bat", "true")
    say("autostart: magnetos %s %s, battery %s" % (P.get("/controls/engines/engine[0]/magnetos"),
        P.get("/controls/engines/engine[1]/magnetos"), P.get("/controls/engines/engine[0]/master-bat")))
    for e in (0, 1):
        P.set("/controls/engines/engine[%d]/throttle" % e, 0.15)
        P.set("/controls/engines/engine[%d]/starter" % e, "true")
        P.set("/controls/engines/engine[%d]/magnetos-switch" % e, 4)   # key to START (PA28)
    time.sleep(1.5)
    say("starter held: cranking %s %s, rpm %.0f %.0f" % (P.get("/engines/engine[0]/cranking"),
        P.get("/engines/engine[1]/cranking"), P.num("/engines/engine[0]/rpm"), P.num("/engines/engine[1]/rpm")))
    J = "/fdm/jsbsim/"
    say("while cranking: mixture %s %s, throttle %s, magneto_cmd %s, starter_cmd %s, cutoff %s" % (
        P.get(J + "fcs/mixture-pos-norm[0]"), P.get(J + "fcs/mixture-pos-norm[1]"), P.get(J + "fcs/throttle-pos-norm[0]"),
        P.get(J + "propulsion/magneto_cmd"), P.get(J + "propulsion/starter_cmd"),
        P.get("/controls/engines/engine[0]/cutoff")))
    say("fuel: tanks %s / %s / %s / %s lbs, fuel flow %s %s pph, starved %s" % (
        P.get(J + "propulsion/tank[0]/contents-lbs"), P.get(J + "propulsion/tank[1]/contents-lbs"),
        P.get(J + "propulsion/tank[2]/contents-lbs"), P.get(J + "propulsion/tank[3]/contents-lbs"),
        P.get("/engines/engine[0]/fuel-flow-gph"), P.get("/engines/engine[1]/fuel-flow-gph"),
        P.get(J + "propulsion/engine[0]/starved")))
    time.sleep(4)
    for e in (0, 1):
        P.set("/controls/engines/engine[%d]/starter" % e, "false")
        P.set("/controls/engines/engine[%d]/magnetos-switch" % e, 3)   # key back to BOTH
    time.sleep(8)
    if P.get("/engines/engine[1]/n2") not in ("", None) and P.get("/engines/engine[1]/running") != "true":
        # a turbine on engine 1: starter first, fuel once N2 passes 20%
        P.set("/controls/engines/engine[1]/cutoff", "true"); P.set("/controls/engines/engine[1]/starter", "true")
        for _ in range(40):
            time.sleep(1)
            if P.num("/engines/engine[1]/n2") > 20:
                P.set("/controls/engines/engine[1]/cutoff", "false")
            if P.get("/engines/engine[1]/running") == "true":
                break
        P.set("/controls/engines/engine[1]/starter", "false"); time.sleep(4)
        say("jet start: running %s, n2 %.0f" % (P.get("/engines/engine[1]/running"), P.num("/engines/engine[1]/n2")))
    say("after start: running %s %s, rpm %.0f %.0f" % (P.get("/engines/engine[0]/running"),
        P.get("/engines/engine[1]/running"), P.num("/engines/engine[0]/rpm"), P.num("/engines/engine[1]/rpm")))
    say("after start: n1 %.0f %.0f" % (P.num("/engines/engine[0]/n1"), P.num("/engines/engine[1]/n1")))
    say("after start: buffer errors in log %d (aaxEmitterAddBuffer %d, Unable to create buffer %d)" % (
        count("aaxEmitterAddBuffer", "Unable to create buffer"), count("aaxEmitterAddBuffer"), count("Unable to create buffer")))
    say("after start: sound files not found %d" % count("SGSoundSample not found", "can't find:"))
    say("after start: sound entries misconfigured %d" % count("without <property> or <condition>"))
    for l in open(logp, errors="replace"):
        if "SGSoundSample not found" in l:
            say("   " + l.strip()[-140:])
finally:
    try:
        os.killpg(fg.pid, signal.SIGTERM); time.sleep(6); os.killpg(fg.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    say("FlightGear stopped")
