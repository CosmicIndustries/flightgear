# Skymaster UVJ: a universal joint in the tail booms

Invention and concept: Cosmic Industries LLC. Built on the ROCK 5B+, 2026-11-26.

A separate FlightGear aircraft, `Cessna337-UVJ`: the Cessna 337 Skymaster with a two-axis
universal (UV) joint in each tail boom, so the whole tail can swing sideways (fishtailing)
or pitch (back-flip moments). It sits beside the stock Cessna337 package (FGAddon, GPL)
and reuses its cockpit, sounds and systems. No stock file is changed.

Also here: a jet 337 concept (`Cessna337J`, with and without the joint) and the Skymaster
variant spread (336 to O-2, SA-550, Stolifter, Ampaire EEL), each with and without the
joint, all flown through the same tests. Private: kept on the board, not pushed.

## Fly it

    bash aircraft/skymaster-uvj/install.sh      # builds from the stock Cessna337 and adds the new files
    fgfs-mga Cessna337-UVJ                       # any preset works, e.g. fgfs-mga Cessna337-UVJ fast
    fgfs-mga Cessna337J-UVJ                      # the jet 337 (start the turbojet with J)
    fgfs-mga Cessna337-T337-UVJ                  # any variant: Cessna337-<variant>[-UVJ], list below
    bash aircraft/skymaster-uvj/install.sh --undo   # removes only what install.sh added

The joint starts **locked**. Keys:

| Key | What it does |
|---|---|
| `u` | lock / unlock. Locking drives the joint to centre; the pins drop in below 0.3 deg and the plane is then the stock 337 again |
| `q` / `e` | swing the tail left / right, 10% (2 deg) per press, hold to repeat |
| `r` / `f` | pitch the tail up (nose up, back-flip way) / down, 10% per press |
| `R` | centre both joint commands |
| `U` | couple the joint to the controls: pedals drive joint yaw, yoke drives joint pitch |

Each press shows the joint command on screen. For a stick axis, bind it to
`/controls/uvjoint/yaw-cmd-norm` or `/controls/uvjoint/pitch-cmd-norm` (-1..1) in
`fgfs-mga controls gui`. In coupled mode full yoke gives half the pitch range
(`/controls/uvjoint/couple-pitch-gain`, default 0.5), because the joint has about twice
the pitch authority of the whole elevator. Raise it for more.

Limits: yaw +/-20 deg, tail up 20 deg, tail down 15 deg in the air and 5 deg with any wheel
on the ground. Actuators move 60 deg/s.

## Where the joint is, and why

At model x = 2.20 m (just aft of the wing trailing edge), on each boom's centreline
(y = +/-1.525 m, z = 0.55 m).

- Forward of that the boom runs through the wing and carries the wing-to-boom loads, so
  the first place a boom can swing freely is just behind the trailing edge.
- It gives the longest arm to the tail: 2.9 m to the stabiliser, 3.3 m to the fins.
- The rear propeller disc is 0.65 m behind the joint. At 20 deg of yaw the inner boom
  moves 0.22 m toward it, leaving about 0.25 m to the prop tip.

How the two joints move together:

- **Yaw:** both booms swing the same way, as a parallelogram. The fins (rigid on the booms)
  yaw with them; the horizontal tail slides sideways (up to 1.0 m at 20 deg) and stays
  square to the airflow. A real build needs vertical hinge pins where the stabiliser
  meets each fin.
- **Pitch:** both booms pitch about one common axis, so the whole tail rotates as a unit.

## How it is modelled

- `src/Systems/uvjoint.xml` (JSBSim): command, limits, ground limit, actuators, lock, and
  the tail aerodynamics. The stock flight model has its tail lumped into its coefficients,
  so the joint adds only the *change* it causes: the tail's local angle of attack (and the
  fins' local sideslip) shifts by the joint angle, through lift curves that stall near
  15 deg; the extra lift and drag act on the tail arms (15.5 ft and 14.9 ft), the fin side
  force also rolls the plane because the fins sit above the CG, the tail swinging through
  the air is damped (swing rate x arm / airspeed), and swinging the tail mass pushes back on
  the fuselage (inertia from the joint station: 290 slug ft2 at 2.2 m). With the joint locked
  every addition is exactly zero.
- The joint station is a setting: `uvjoint/joint-x-m` in the flight model (default 2.20), and
  `UVJ_JOINT_X=4.4 bash install.sh` builds the 3D model split at that station.
- `src/build_uvj.py` makes the flight model (stock + the joint), the exterior model (stock +
  joint animations) and a copy of the 3D model with each boom split at the joint, so only
  the aft part moves.
- Outputs for instruments or logging: `/fdm/jsbsim/uvjoint/` `yaw-deg`, `pitch-deg`,
  `locked`, `pitch-hinge-moment-lbft`, `yaw-hinge-moment-lbft`.

## Test results (2026-11-26, ROCK 5B+)

**Ground-attitude test** (`tests/ground_test_uvj.py`, `tests/results/`): the plane pitched
nose-up about the main wheels with the joint deflected.

| Joint | Tail booms first scrape at |
|---|---|
| locked (stock) | 16 deg nose-up |
| 5 deg tail down | 14 deg (clear to 12) |
| 8 deg tail down | 12 deg (clear to 10) |
| 15 deg tail down | 8 deg |
| 20 deg tail up, or 20 deg yaw | the tail stays clear; the rear fuselage touches at 16 deg as on the stock 337 |

So tail-down is limited to 5 deg on the ground; normal lift-off is 8 to 10 deg.

**Offline JSBSim flights** (`tests/run_tests.py`, standalone JSBSim from the FlightGear
build; level flight held for 20 s, then released hands-off):

- **Locked = stock:** same doublets on the stock 337 and the locked UVJ gave identical
  altitude, attitude and speed over 70 s (largest difference 0.000000).
- **Fishtail works.** At about 140 kt, +/-10 deg joint at 0.5 Hz: yaw rate +/-7 deg/s,
  sideslip +/-3 deg. +/-20 deg: yaw rate +/-12 deg/s, sideslip +/-5.5 deg, +/-0.5 g sideways.
  With wings held level the roll stays within 2.5 deg; hands-off it rolls up to 10 deg and
  wanders 14 deg off heading. It costs about 550 ft over a minute of fishtailing (drag).
  Joint yaw load: up to 13,700 lb-ft at 20 deg.
- **Loops work, flips don't.** (Test pilot fixed 2026-11-27: it used to hold the wings level
  all the way round, which rolled the plane upright when it went inverted and spoiled the
  earlier loop numbers.)
  - Flown as a loop (pilot holds 3 g, never past 12 deg alpha), the 337 goes all the way
    round from 150 or 180 kt in about 30 s, on the joint or on the elevator alike, peaking
    at 3.3 to 3.7 g with no over-g failure. The joint is no better at loops than the
    elevator, and it puts about 7,500 lb-ft on the pitch hinge.
  - A snap back flip (full joint, full yoke or both, at 150 or 180 kt) passes 4.7 to 5.8 g
    after only 60 to 70 deg of rotation. That trips the 337's over-g failure (a crash in
    FlightGear).
  - **Zero-g back flip** (`zgflip` in `tests/run_variants.py`): pull to 70 deg nose-up, push
    to 0 g, and as the nose comes back over the top (about 50 kt) put in full tail-up on
    the joint, full up elevator, or both, for 12 s. No over-g anywhere, but no flip: the
    337 rotates 20 deg on the joint or the elevator alone, and 44 deg with both. With both
    it pitches to about 60 deg alpha and settles into a flat, deep stall at 36 deg alpha,
    falling about 50 ft/s, which the recovery pilot could not break. At 50 kt there is too
    little air over the tail to turn the plane, and with no air force the joint cannot
    rotate the plane by itself (whatever the tail swings one way, the fuselage swings back).
    A real zero-g flip needs a force that does not depend on airspeed: the rear
    propeller's slipstream blowing over the stabiliser (real, but not in the stock flight
    model), or a vectored jet nozzle. Treat the high-alpha part with caution: the stock
    model has no reliable data past about 25 deg alpha.
- **FlightGear** (`tests/fg_insim.py`): loads as `Cessna337-UVJ` with no errors from the
  new files; starts locked; keys `u` + 5x `e` gave 10.0 deg of yaw; full commands gave
  20.0 deg yaw and 20.0 deg tail up; tail down stopped at 5.0 deg on the ground; relocking
  returned both to 0 with the pins in. The tail visibly swings and pitches about the joint.
  An in-air FlightGear run flown by a scripted test pilot over telnet was not usable (the
  script's corrections over the network were too slow and it lost control before the
  joint was used), so the flight numbers above come from the offline runs of the same
  flight model.

## Where along the boom should the joint go? (joint-position sweep)

`tests/sweep_joint.py` flew the same manoeuvres with the joint at five stations
(`tests/results/joint-position-sweep.txt`): fishtail 20 deg at 0.5 Hz and 10 deg at 1 Hz at
about 140 kt, and a 10 deg tail-up step for 2 s at 120 kt.

| Joint at x | Swung inertia | Yaw rate, 20 deg fishtail | Pitch rate, 10 deg step | Yaw hinge load | Pitch hinge load | Tail slides sideways at 20 deg |
|---|---|---|---|---|---|---|
| 2.2 m (behind wing) | 290 slug ft2 | 12.1 deg/s | 46.9 deg/s | 13,400 lb-ft | 10,300 lb-ft | 1.00 m |
| 2.8 m | 179 | 12.3 | 47.3 | 10,800 | 7,800 | 0.79 m |
| 3.4 m | 97 | 12.4 | 47.6 | 8,300 | 5,500 | 0.59 m |
| 4.0 m | 41 | 12.4 | 47.7 | 5,800 | 3,400 | 0.38 m |
| 4.4 m (just ahead of the stabiliser) | 18 | 12.4 | 47.7 | 4,100 | 2,100 | 0.25 m |

- The control effect hardly changes with station: what turns the plane is the angle of the
  tail surfaces, and their arm to the CG is the same wherever the joint is. The aft joints
  are even 2 to 5% quicker, because less boom swings through the air.
- Everything that costs weight and risk falls fast as the joint moves aft: hinge loads drop
  to about a third (yaw) and a fifth (pitch), the swung inertia to 1/16, the reaction kick
  into the fuselage from 2,700 to 200 lb-ft, and the sideways slide of the tail to a quarter.
- Ground clearance also improves: with 5 deg tail-down at a 10 deg rotation the tail skid
  clears by 0.23 m at 2.2 m and 0.42 m at 4.4 m. With 15 deg tail-down it hits the ground at
  2.2 m and 2.8 m and clears from 3.4 m aft.
- At 2.2 m the swinging boom passes 0.24 m from the rear prop tip at 20 deg yaw; from 2.8 m
  aft there is no change from the stock 0.46 m.

So the best station in this model is the farthest aft that still leaves room for the joint
hardware, about 4.4 m, just ahead of the stabiliser and fins. At that point the "boom joint"
works like an all-moving tail on a short stub.

## Jet 337 (concept): `Cessna337J`, `Cessna337J-UVJ`

No factory 337J exists; this is a Cosmic Industries concept. `src/build_jet.py`:

- **Front:** turbocharged TSIO-360 (210 hp held to altitude, the T337's engine).
- **Rear:** the IO-360 and propeller come out (-225 lb net) and a 1,000 lbf turbojet
  sits in their place (start it with `J`). Its nozzle is **canted 10 deg down**, so the
  exhaust plume passes under the horizontal stabiliser: 0.17 m clear at its leading edge
  and 0.22 m at its trailing edge, counting a 7 deg plume spread
  (`tests/results/jet-plume.txt`). The straight nozzle it replaced put the plume into the
  stabiliser. The canted thrust line tilts the thrust 10 deg up (1.5% less forward thrust).
- **Joint on the jet:** tail-down pitch is limited to 3 deg (`Systems/uvjoint-jet.xml`),
  because at the 2.2 m joint station more than about 3 deg tail-down puts the stabiliser
  back in the plume. With the joint at 4.4 m the limit could be about 8 deg.
- **Results:** 235 kt level at 6,000 ft and 213 kt at 16,000 ft (piston 337: 171 and
  119). That is past the real 337's speed limit, so a real airframe would need its
  structure and flutter margins checked first. Fishtail +/-16 deg/s. It loops on the joint
  from 150 or 210 kt without an over-g; on the elevator it passes 4.4 to 5.0 g on the way
  down the back side and trips the over-g failure. Zero-g flip: 33 to 53 deg of rotation,
  no flip.
- **Vectoring nozzle** (`Systems/jet-vector.xml`): the nozzle swivels in pitch from 30 deg
  exhaust-down to 45 deg exhaust-up. Exhaust up pushes the tail down, which is the
  back-flip direction. Keys: `y` / `Y` exhaust up / down, `o` back to cruise, `O` makes the
  nozzle follow the yoke. The nozzle never points the plume into the stabiliser. Its up
  limit follows the tail's pitch on the joint, which lifts the stabiliser out of the way:
  -7 deg with the tail centred, 0 with the tail 5 deg up, +19 deg with it 20 deg up
  (0.05 m clear, 7 deg plume spread). The jet without the joint can only vector down, plus
  3 deg up from cruise. The tailpipe swivels in the 3D model.
- **Vectored zero-g flip** (`tests/results/jet-vector.txt`): still no flip. With the joint
  tail-up, full up elevator and the nozzle at its +19 deg limit, the jet rotates 61 deg over
  the top of the zero-g arc (53 deg without the nozzle). Riding a vertical climb up to 35 kt
  first gives 38 deg. The nozzle's 330 lbf of downward push at the tail can't beat the
  airframe's nose-down pitching moment at high angle of attack, even at 35 to 70 kt.
  Ignoring the stabiliser to find what it would take: 2,000 lbf with 19 deg gives 123 deg;
  2,000 lbf with 45 deg gives 2.4 full flips in 12 s, staying between -0.7 and 2.8 g; 3,000
  lbf with 45 deg flips too, but overstresses the wing (5.6 g). So a flipping jet 337 needs
  about twice the thrust and an exhaust that can point 45 deg up without hitting the tail,
  for example a longer tailpipe that ends behind the stabiliser.
- Loads in FlightGear (`FG_AC=Cessna337J-UVJ tests/fg_insim.py ground`): the joint keys
  work, tail-down stops at 3.0 deg on the ground, no errors from the new files.

## The Skymaster spread: every variant, with and without the joint

`src/build_variants.py` builds each as `Cessna337-<id>` and `Cessna337-<id>-UVJ`. They are
parameter changes to the same stock flight model (engine power, turbocharging, gear,
weights, a STOL lift increment, stores drag), not separately tuned models. Values with no
source found are marked assumed in each set file and in `tests/results/variants.txt`.

| id | What it is | Changes in the model |
|---|---|---|
| 336 | 1964, fixed gear | 2 x 195 hp IO-360-A, gear fixed down, 3,900 lb |
| 337C | 337B to 337E | 2 x 210 hp, 4,400 lb |
| 337G | 337F to 337H, Reims F337 | 2 x 210 hp, 4,630 lb |
| T337 | turbo | 2 x 210 hp TSIO-360, 4,630 lb |
| P337 | pressurised | 2 x 225 hp TSIO-360-C, 4,700 lb (assumed) |
| FTB337G | Reims Milirole | Robertson-type STOL wing (+0.25 CLmax), 2 pods on pylons (drag, 260 lb assumed) |
| O-2A | forward air control | 2,848 lb empty, 5,400 lb gross, 4 pylons with pods (drag, 420 lb assumed) |
| O-2B | loudspeaker psy-ops | 2,848 lb empty, 5,400 lb gross, speakers (180 lb, small drag, assumed) |
| SA550 | Spectrum SA-550 | front engine out, rear PT6A-27 550 shp, 4,800 lb, STOL wing |
| Stolifter | Conroy Stolifter | rear engine out, front TPE331 (575 shp assumed), STOL wing |
| EEL | Ampaire Electric EEL | front 160 kW electric motor, rear IO-360, 400 lb battery (assumed) |

Summit Sentry O2-337 flies like the O-2A here. The RevCon gyroplane and AVE Mizar flying car
are left out. The turboprops are modelled as constant-power shafts (JSBSim's electric
engine) with a 2 s spool-up lag: no fuel burn and no altitude lapse.

Results (`tests/run_variants.py`, `tests/results/variants.txt`). Top speed is level, full
power, best-power mixture; light = pilot and half fuel:

| id | 6,000 ft light | 6,000 ft gross | 16,000 ft | Fishtail | Loop on the joint | Zero-g flip |
|---|---|---|---|---|---|---|
| 337 | 171 kt | 156 | 119 | +/-12.3 deg/s | 30 s, 3.6 g | 44 deg |
| 336 | 156 | 150 | 115 | 12.2 | 32 s, 3.6 g | 42 deg |
| 337C / 337G | 171 | 153 / 150 | 119 | 12.3 | 30 s, 3.6 g | 44 deg |
| T337 | 175 | 166 | 161 | 14.0 | 30 s, 3.7 g | 52 deg |
| P337 | 179 | 169 | 166 | 14.6 | 30 s, 3.8 g | 54 deg |
| FTB337G | 148 | 139 | 111 | 11.9 | 33 s, 3.6 g | 40 deg |
| O-2A | 143 | 130 | 107 | 11.8 | 353 deg, stalled at the top | 37 deg |
| O-2B | 157 | 137 | 114 | 12.2 | 358 deg | 41 deg |
| SA550 | 198 | 195 | 177 | 14.2 | 23 s, 4.1 g, over-g | 90 deg |
| Stolifter | 202 | 192 | 177 | 15.8 | 22 s, 4.1 g | rolled off in the pull-up (prop torque), never got there |
| EEL | 173 | 166 | 138 | 12.7 | 29 s, 3.5 g, over-g (heavier) | 46 deg |
| 337J | 235 | 226 | 213 | 16.0 | 24 s, 4.1 g | 53 deg |

- The fishtail works the same on every variant (12 to 16 deg/s); it scales with airspeed.
- Loops: the 337's over-g failure is a fixed 13,000 lb wing load, so the heavier versions
  (EEL with its battery) trip it at a lower g; the powerful ones (SA-550) build speed down
  the back side and overshoot.
- No variant does a zero-g back flip. The SA-550 comes closest (90 deg), because it is
  still doing 73 kt over the top.
- The turbochargers hold power to altitude: T337 and P337 lose only 9 to 13 kt between
  6,000 and 16,000 ft, the normally aspirated ones about 50.

## Known gaps

- The stock 337 flight model is an early (ALPHA) coefficient model: nothing past about
  25 deg alpha, and no real spin or tumble, is trustworthy. A true flip test needs a better
  high-alpha model.
- The tail-strike contact points in the flight model don't move with the joint; the
  ground limit stands in for that.
- The tail mass (about 60 kg of boom and surfaces) is assumed; moving it does not shift the
  CG in the sim (about 2 cm). The structure is rigid: no boom flex, flutter or joint play.
- No cockpit indicator for the joint yet (the on-screen message shows the command), no
  actuator sound, and other multiplayer pilots see the tail centred.
- Variants: the O-2 pylons and pods, the STOL wing cuffs and the SA-550 / Stolifter nose
  shapes are not drawn in 3D (the removed engine's propeller is hidden). The turboprops and
  the electric motor use the stock piston sounds and gauges. Engine power is calibrated
  against the stock IO-360 (about 217 hp per engine at sea level in this model).
- Single-engine conversions yaw with their one big propeller: hold the ball with rudder.
