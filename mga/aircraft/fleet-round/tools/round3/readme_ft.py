#!/usr/bin/env python3
"""readme_ft.py README: add the round 3 flight-test section (table from ft/book_table.py) to the fleet-round
README in the worktree, replacing the "Flight tests ... in progress" bullet."""
import subprocess, sys
p = sys.argv[1]
s = open(p).read()
table = subprocess.run(["python3", "/home/radxa/cosmic-fleet/round3/ft/book_table.py"], capture_output=True,
                       text=True, check=True).stdout.strip()
old = "- Flight tests against the POH are in progress; results and any tuning come in the next commit.\n"
assert old in s, "bullet not found"
s = s.replace(old, "")
sec = """
### Flight tests against the book

`tools/round3/ft/`: `ft_test.sh` starts each plane at KEZM (one FlightGear at a time, sound off, no wind or
turbulence) and `ft.nas` flies it every frame while `ft_probe4.py` sets the targets over telnet and times
everything in sim seconds: takeoff ground roll (book takeoff flaps, rotate at book Vr, runway centreline
tracked), Vy and Vx climbs, cruise at the book's power, then power-off stalls clean and in landing
configuration (held at altitude nose-up until the break). Book-weight runs (`FT_GROSS=1`) spread the extra
weight over the seats. `book_table.py` builds this table from the runs:

{table}

Fixes from the tests:

- **Tailwheel steering was reversed** on the Citabria, Decathlon, AT-502B and AT-802 (`gen_fleet.py`): a
  tailwheel sits behind the CG, so the rudder must steer it the other way from a nosewheel. Right rudder turned
  them left on the ground, and the loaded Citabria ground-looped. Now the Citabria at gross rolls 656 ft
  (book 650) and the Air Tractors track straight.
- **Seminole drag**: its FDM came from the Seneca II datcom file (CD 0.036 at zero alpha) and cruised about 12%
  slow. `tools/round3/tune/seminole_drag.py` adds a constant -0.0106 drag coefficient in
  `PA44-180-jsbsim.xml`: climb 1,339 fpm against the book's 1,340, cruise 156 KTAS on 72% power.
- **G5 standby** (Arrow, Archer): the PA28 package's settings dialog restored a saved "standard" option, which
  froze the G5 on its "G5 sim" splash, and it waited for its own power button. `glass.nas` now keeps it in G5
  mode and boots it when the avionics bus comes up, like the real one.

Notes on the table:

- The Archer and Arrow are the PA28 package's flight models, unchanged: climb and cruise land within 6% of the
  book at gross. The Archer's ground roll is long: it lifts off about 5 kt above the book's 60 KIAS and the KEZM
  test runway climbs about 1%. Long earlier rolls (2,190 ft) were the test steering off the pavement, not the
  model.
- The sim stalls a little below the book on the Arrow in landing configuration (46 vs 55 KIAS); not tuned.
- No book figures were found for the Air Tractors; they fly empty (ferry) weights.
- FlightGear 2024.1.7 died without a message five times during the day's tests, in different phases and planes
  (no out-of-memory kill). `ft_test.sh` now keeps a core file in `cores/` so the next one can be traced.
"""
anchor = "### Known gaps (round 3)"
assert anchor in s
s = s.replace(anchor, sec.format(table=table).strip("\n") + "\n\n" + anchor, 1)
open(p, "w").write(s)
print("README flight-test section added")
