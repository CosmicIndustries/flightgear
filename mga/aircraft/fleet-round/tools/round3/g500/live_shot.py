#!/usr/bin/env python3
"""live_shot.py PORT OUT.png [pitch] [heading]: look at the panel from the pilot's seat of the running sim,
take FlightGear's own screenshot, put the view back, and print the PFD's inputs."""
import glob, os, shutil, socket, sys, time
port, out = int(sys.argv[1]), sys.argv[2]
pitch = sys.argv[3] if len(sys.argv) > 3 else "-16"
hdg = sys.argv[4] if len(sys.argv) > 4 else "8"
s = socket.create_connection(("127.0.0.1", port), 10); s.settimeout(10)
buf = b""
def cmd(c):
    global buf
    s.sendall((c + "\r\n").encode())
    if not c.startswith("get"):
        time.sleep(0.2); return None
    while b"\n" not in buf:
        buf += s.recv(65536)
    l, buf = buf.split(b"\n", 1)
    return l.decode(errors="replace").strip()
cmd("data"); time.sleep(0.3)
for p in ("/cosmic/glass/status", "/velocities/airspeed-kt", "/instrumentation/airspeed-indicator/indicated-speed-kt",
          "/position/altitude-ft", "/instrumentation/altimeter/indicated-altitude-ft", "/orientation/pitch-deg",
          "/orientation/heading-deg", "/systems/electrical/volts", "/sim/frame-rate", "/sim/current-view/view-number"):
    print(p, "=", cmd("get " + p))
v0 = [cmd("get /sim/current-view/" + k) for k in ("pitch-offset-deg", "heading-offset-deg", "field-of-view")]
cmd("set /sim/current-view/pitch-offset-deg " + pitch)
cmd("set /sim/current-view/heading-offset-deg " + hdg)
cmd("set /sim/current-view/field-of-view 50")
time.sleep(3)
before = time.time()
cmd("run screen-capture")
time.sleep(6)
found = []
for root in (os.path.expanduser("~"), "/tmp"):
    base = root.count(os.sep)
    for d, subs, files in os.walk(root):
        if d.count(os.sep) - base >= 4:
            subs[:] = []
        subs[:] = [x for x in subs if not x.startswith((".cache", "builds", "cosmic-fleet", ".npm", ".local"))]
        for f in files:
            if f.startswith("fgfs-") and f.endswith((".png", ".jpg")) and os.path.getmtime(os.path.join(d, f)) >= before - 1:
                found.append(os.path.join(d, f))
if found:
    shutil.copy(found[0], out); os.remove(found[0]); print("shot", out)
else:
    print("no screenshot")
for k, v in zip(("pitch-offset-deg", "heading-offset-deg", "field-of-view"), v0):
    if v not in (None, ""):
        cmd("set /sim/current-view/%s %s" % (k, v))
s.close()
