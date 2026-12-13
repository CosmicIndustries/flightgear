#!/usr/bin/env python3
"""Engine power vs altitude for the Skymaster variants, at best-power mixture.

Usage: engine_power.py WORK_DIR VARIANT [VARIANT ...]
WORK_DIR must already hold the aircraft built by run_variants.py (it reuses them).
For each altitude it flies 12 s at 140 kt, full throttle, level hold, for each mixture
setting and keeps the best total shaft horsepower.
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import INIT, ev, run, col   # noqa: E402

ALTS = [int(a) for a in os.environ.get("ALTS", "500,6000,12000,16000,20000").split(",")]
MIX = [1.0, 0.85, 0.7, 0.6, 0.5]


def hp(rows):
    tot = 0
    for k in ("propulsion/engine/power-hp", "propulsion/engine[1]/power-hp"):
        c = col(rows, k)
        if c:
            tot += max(0, rows[-1][c])
    return tot


def main():
    work = sys.argv[1]
    for vid in sys.argv[2:]:
        ac = "V" + vid
        d = os.path.join(work, "aircraft", ac)
        x = open(os.path.join(d, ac + ".xml")).read()
        n = x.count("<engine file=")
        first = x[x.index('<engine file="') + 14:].split('"')[0]
        piston = "piston_engine" in open(os.path.join(d, "Engines", first + ".xml")).read()
        out = []
        for alt in ALTS:
            name = "pw%d" % alt
            open(os.path.join(d, name + ".xml"), "w").write(INIT % dict(name=name, kts=140, alt=alt, gamma=0))
            best = (0, None)
            for m in (MIX if piston else [1.0]):
                s = []
                for i in range(n):
                    s += [("fcs/mixture-cmd-norm[%d]" % i, m), ("fcs/advance-cmd-norm[%d]" % i, 1),
                          ("fcs/throttle-cmd-norm[%d]" % i, 1)]
                if piston:
                    s.append(("propulsion/magneto_cmd", 3))
                rows, bad = run(work, "pw_%s_%d" % (vid, alt), ac, name, 12,
                                [ev(0, s + [("gear/gear-cmd-norm", 0), ("tests/wl-on", 1), ("tests/ap-on", 1)], "start")])
                p = hp(rows)
                if p > best[0]:
                    best = (p, m)
            out.append("%5d ft: %4.0f hp (mixture %s)" % (alt, best[0], best[1]))
        print("== %s  (%d engine%s) total shaft hp at full throttle:" % (vid, n, "s" if n > 1 else ""))
        for o in out:
            print("   " + o)
        sys.stdout.flush()


if __name__ == "__main__":
    main()
