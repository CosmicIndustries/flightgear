#!/usr/bin/env python3
"""Round 3: per-type control schemes in ~/.config/fgfs-mga/controls.json, written through fgfs-mga-controls'
own write_all() so the Input/Event XML is rebuilt the normal way (it also moves the old XML to a backup).
Only "shapes" for these aircraft and the unbound "spray" button are touched; every other binding stays."""
import importlib.machinery, importlib.util, json, os, sys
HOME = os.path.expanduser("~")
src = os.path.join(HOME, "builds/fgfs-mga-repo/launcher/src/fgfs-mga-controls")
ld = importlib.machinery.SourceFileLoader("fmc", src)
spec = importlib.util.spec_from_loader("fmc", ld)
m = importlib.util.module_from_spec(spec)
ld.exec_module(m)

def stick(dz, expo, smooth):
    return {"deadzone": dz, "expo": expo, "smooth": smooth, "sensitivity": 1.0, "limit": 1.0, "offset": 0.0}

S = {
    # 8KCAB: aerobatic, 30 deg elevator and rudder; crisp and close to linear
    "decathlon": {"aileron": stick(0.05, 0.15, 0.08), "elevator": stick(0.05, 0.20, 0.08),
                  "rudder": {"deadzone": 0.05, "sensitivity": 1.0, "split": True}},
    # 7ECA (MGA's N701HG): light trainer, a little softer around centre
    "citabria": {"aileron": stick(0.06, 0.22, 0.12), "elevator": stick(0.06, 0.25, 0.12),
                 "rudder": {"deadzone": 0.06, "sensitivity": 1.0, "split": True}},
    # PA-28R-201 Arrow and PA-28-181 Archer: yoke feel, nosewheel steering on the rudder
    "PA28R-201": {"aileron": stick(0.07, 0.30, 0.20), "elevator": stick(0.08, 0.30, 0.20),
                  "rudder": {"deadzone": 0.07, "sensitivity": 0.9, "split": True},
                  "propeller": {"smooth": 0.1}},
    "PA28-161-180": {"aileron": stick(0.07, 0.30, 0.20), "elevator": stick(0.08, 0.30, 0.20),
                     "rudder": {"deadzone": 0.07, "sensitivity": 0.9, "split": True}},
    "PA28-181-MGA": {"aileron": stick(0.07, 0.30, 0.20), "elevator": stick(0.08, 0.30, 0.20),
                     "rudder": {"deadzone": 0.07, "sensitivity": 0.9, "split": True}},
    "PA28-181-MGA-trainer": {"aileron": stick(0.07, 0.30, 0.20), "elevator": stick(0.08, 0.30, 0.20),
                             "rudder": {"deadzone": 0.07, "sensitivity": 0.9, "split": True}},
    # PA-44-180 Seminole: heavier twin; full rudder travel kept for engine-out (Vmc) work
    "PA44-180": {"aileron": stick(0.07, 0.30, 0.22), "elevator": stick(0.08, 0.32, 0.22),
                 "rudder": {"deadzone": 0.06, "sensitivity": 1.0, "split": True},
                 "propeller": {"smooth": 0.1}, "mixture": {"smooth": 0.1}},
    # Air Tractors: big, heavy controls; softer centre, more smoothing, turbine power lever eased
    "at502b": {"aileron": stick(0.07, 0.38, 0.25), "elevator": stick(0.08, 0.40, 0.28),
               "rudder": {"deadzone": 0.06, "sensitivity": 1.0, "split": True},
               "throttle": {"smooth": 0.15}},
    "at802": {"aileron": stick(0.07, 0.42, 0.30), "elevator": stick(0.08, 0.45, 0.30),
              "rudder": {"deadzone": 0.06, "sensitivity": 1.0, "split": True},
              "throttle": {"smooth": 0.18}},
}
mp = m.load_map()
for ac, jobs in S.items():
    mp.setdefault("shapes", {})[ac] = jobs
spray = next((a for a in sys.argv[1:] if "=" in a), None)
if spray and "spray" not in mp["buttons"]:
    dev, code = spray.rsplit("=", 1)
    used = [(v["dev"], v["code"]) for v in mp["buttons"].values()]
    assert (dev, int(code)) not in used, "button already used"
    mp["buttons"]["spray"] = {"dev": dev, "code": int(code)}
dup = m.duplicates(mp)
assert not dup, dup
devs = m.find_devices(False)
sys.exit(m.write_all(devs, mp, "--dry-run" in sys.argv))
