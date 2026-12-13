# MGA fleet round: Arrow, Seminole, Decathlon, Citabria, AT-502B, AT-802

Rough FlightGear models for the MGA training fleet, built 2026-11-26 on the ROCK 5B+.
They are sized from published specs and tuned to book numbers, not detailed replicas.

| Launcher name | Aircraft | Folder / id | Flight model |
|---|---|---|---|
| `arrow` | Piper Arrow (PA-28R-201) | `PA28/PA28R-201` | JSBSim, PA28 FDM + IO-360 200 hp, constant-speed prop, retractable gear |
| `seminole` | Piper Seminole (PA-44-180) | `SenecaII/PA44-180` | JSBSim, Seneca FDM resized + O-360 180 hp x2, T-tail overlay |
| `decathlon` | American Champion 8KCAB Decathlon | `Cosmic-Decathlon/decathlon` | YASim, 180 hp, constant-speed |
| `citabria` | American Champion 7ECA Citabria (MGA N701HG) | `Cosmic-Citabria/citabria` | YASim, 115 hp, fixed pitch |
| `archer` | Piper Archer TX (PA-28-181), MGA G1000 panel | `PA28/PA28-181-MGA` | JSBSim, PA28 package 180 hp FDM |
| `archer-trainer` | Archer TX with G1000 plus small six-pack | `PA28/PA28-181-MGA-trainer` | JSBSim, as `archer` |
| `at502b` | Air Tractor AT-502B | `Cosmic-AT502B/at502b` | YASim, PT6A-34AG 750 shp |
| `at802` | Air Tractor AT-802 | `Cosmic-AT802/at802` | YASim, PT6A-67AG 1350 shp |

The Arrow and Seminole reuse the PA28 and SenecaII packages already on the board (cockpit, panel, sounds).
Their new files sit beside the originals; nothing in those packages is overwritten.

## Layout

- `src/` generators and the Arrow/Seminole XML. `build_round.py PA28_DIR SENECA_DIR STAGE` rebuilds all six into STAGE.
- `built/` the output of that build, ready to copy into `~/.fgfs/Aircraft`.
- `tools/` checks: `ac_info.py` (part bounding boxes), `ac_points.py` (point cloud), `fleetview.py`
  (three-view and the ground-clearance pitch sweep plots, needs matplotlib), `cg_tune.py` (YASim nose ballast
  to a target % MAC), `probe.py` + `test_start.sh` (60 s ground start at KEZM through fgfs-mga, one fgfs at a time).

## Install

    cp -rn built/* ~/.fgfs/Aircraft/

`-n` keeps any existing file. The launcher's fleet table (launcher/src/fgfs-mga) maps the short names above.

## How the planes were checked

- Axes: FlightGear reads AC files Y-up, so model (x aft, y right, z up) is written to AC as (x, z, -y).
- Ground-clearance pitch sweep: each model is pitched nose-up about the main wheels from 0 deg past the
  tail-down attitude, every part's height above ground checked at each step, side views plotted with any
  part below ground in red. Taildraggers sit on their tailwheel at 11-12.5 deg with the rudder clear;
  the rudder or tail cone reaches the ground only at about 14-16 deg. Arrow is clear to 16 deg; Seminole's
  tail cone reaches the ground at about 13-14 deg.
- JSBSim (Arrow, Seminole) flown offline in python-jsbsim 1.3.3:
  Arrow 2720 lb: 138 KTAS gear up at 6000 ft and 71% power, 124 KTAS gear down, about 710 fpm climb at Vy.
  Seminole 3730 lb: 155 KTAS at 5500 ft, about 1,070 fpm two-engine climb, 229 fpm single-engine with
  the dead prop feathered (book 212).
- YASim (four new planes): solved with the yasim tool from 2024.1.7. Wing and tail positions are mid-chord
  root points; nose ballast tuned so the CG sits at 27-28% MAC; approach elevator -0.3 to -0.5.
  YASim prints its "possible convergence problem" note for all four; that is its oscillation-damping
  heuristic kicking in, and each solution finished with sane numbers.

## Known gaps

- Seminole keeps the Seneca II cockpit, panel and airspeed markings.
- Arrow has no gear auto-extend system.
- The four YASim planes have simple cockpits (3D gauges from fgdata), no spray system, and were not
  flown against book climb or cruise numbers beyond the YASim solve.

## In-sim start at KEZM (2026-11-26, ROCK 5B+, fgfs-mga fast preset, 2024.1.7 build)

Each plane was started on the ground at KEZM through `fgfs-mga NAME fast`, one FlightGear at a time.
`tools/test_start2.sh` waits for scenery to load, then reads the properties 15 s and 35 s later.
The KEZM start spot has about 1.8 deg of roll in every aircraft, so that comes from the ground there.

| Plane | Pitch on ground | Wheels on ground | Engine at start | Notes |
|---|---|---|---|---|
| Arrow | 1.8 deg | all three, gear down and locked | off (cold start) | 2,280 lb loaded |
| Seminole | 0.8 deg | all three | off (cold start) | 3,168 lb loaded |
| Decathlon | 12.8 deg tail-down (design 12.5) | mains + tailwheel | off | 1,654 lb |
| Citabria | 12.5 deg tail-down (design 12) | mains + tailwheel | off | 1,347 lb |
| AT-502B | 12.0 deg tail-down (design 11.5) | mains + tailwheel | turbine running at idle, N2 70% | 5,710 lb |
| AT-802 | 11.5 deg tail-down (design 11) | mains + tailwheel | turbine running at idle, N2 70% | 7,715 lb |

No aircraft errors in the logs. Every start except the Arrow's also logged a canvas GUI error from fgdata
(`Nasal/canvas/gui/Widget.nas` line 153). It comes from the GUI layer, not from these aircraft files.
Not done yet: flying each plane against book climb and cruise numbers in the sim.

## Round 2 (2026-12-05): cockpits

The four Cosmic planes get a real cockpit submodel in place of the round-1 box panel.

- `src/gen_cockpit.py OUTROOT [plane ...]` writes `<folder>/Models/cockpit/` (`cockpit.ac`, `cockpit.xml`,
  textures). `src/gen_fleet.py` (`NEW_COCKPIT = True`) now leaves the old CockpitInterior, Stick and
  ThrottleLever out of the exterior model and includes `Models/cockpit/cockpit.xml`.
- **AT-802 and AT-502B**: black panel with six-pack (stock attitude, altimeter, turn coordinator, heading,
  VSI; own ASI in mph), turbine column (torque, ITT, Ng, Np, fuel flow, oil pressure and temperature,
  left/right fuel), hopper gauge, volts, clock, annunciator row (oil, generator, fuel, beta lights wired),
  GPS/COM/NAV/transponder stack, labelled switch panel with the red dump handle, breaker panel,
  power/prop/condition levers, stick, pedals, harness, canopy bows. The AT-802 has an LED lightbar,
  the AT-502B a guidance display and flap lever. Yellow interior, restricted-category placard.
- **Decathlon (MGA N700MG)**: ASI marked from MGA's tailwheel guide (green 54-160, yellow 160-200,
  red 200 mph), tach, MP, G-meter, oil, left/right fuel (2 x 20 gal), volts, ACROBATIC placard, white
  with navy belly and wingtips.
- **Citabria (MGA N701HG, 7ECA)**: ASI green 50-120, yellow 120-162, red 162 mph; no panel fuel
  gauges (float sight gauges in the wing roots, as on the real 7ECA); white with red wings and trim.
- Needles: ASI, tach, torque, Ng, Np, fuel flow, fuel, hopper, G read live properties; ITT, oil and
  volts are faked from Ng or rpm (YASim has no such properties).
- `src/render_view.py` draws a pilot's-eye preview offline; `REFERENCES.md` lists what was looked at.
- Exterior geometry is unchanged apart from removing the old cockpit boxes (vertex check), and the
  YASim files are identical, so the ground sweep is the same as round 1: tailwheel touches at
  12.5 / 12 / 11.5 / 11 deg and nothing else touches first.
- Air Tractors: the fuselage skin is left open under the bubble canopy (it hid the top of the panel
  from the pilot's eye in the first in-sim test); `fleetlib.loft_mat` skips a quad when its material
  function returns None. In-sim views: `docs/round2-insim-cockpits.jpg`.
- Tested 2026-12-05 at KEZM through fgfs-mga, one FlightGear at a time: pitch on the ground 13.0 /
  12.3 / 12.0 / 11.5 deg (tailwheel down, all three wheels loaded), engines running, no model or
  texture errors in the logs.
- Known gaps: the Citabria flight model still uses the 150 hp 7GCAA numbers (MGA's is a 115 hp
  7ECA); the Arrow and Seminole keep the stock steam-gauge panels, while MGA's have Garmin G500 NXi.

## Round 3 (2026-12-05): glass panels, Archer TX and trainer, control schemes, gear, overlaps

Everything below was installed on the board, tested at KEZM through `fgfs-mga` one FlightGear at a time, and
backed up first. Scripts are in `tools/round3/`.

### MGA glass panels

FlightGear has no G500 NXi or G1000 NXi, so these use the FG1000 (fgdata's G1000: GDU 1040 bezels running the
PFD and MFD software). FlightGear only runs `<nasal>` from the aircraft's top model, so the FG1000 is started by
`Models/Cosmic-G500/glass.nas`, loaded from each `-set.xml`; it reports `/cosmic/glass/status` (`ok` on all
three in the sim).

- **Arrow (`arrow`)**: six-pack and VOR heads hidden, G500 stand-in (FG1000 PFD at 85%) where the six-pack was,
  G5 standby in the old VOR1 hole, blanking plate over VOR2.
- **Seminole (`seminole`)**: the Seneca's six-pack hidden, G500 stand-in at 77% between the clock and ADF and
  the radar altimeter, clear of the gear placard and annunciators.
- **Archer TX (`archer`, `PA28/PA28-181-MGA`)**: MGA's 18 Archers (N261MG-N268MG, N278MG, N279MG, N280HG,
  N290MG-N292MG, N297MG, N298MG, N1075R, N718KT). PA28 package's 180 hp airframe and flight model unchanged;
  G1000 PFD and MFD at 85%, G5 standby and GMA 1347 audio panel on a dark sub-panel between them; the sound
  pack's piston recordings (Arrow sound file, read only).
- **Archer trainer (`archer-trainer`, `PA28/PA28-181-MGA-trainer`)**: same airframe, G1000 PFD and MFD at 78%
  with a small mechanical six-pack (the PA28's own ASI, AI, altimeter, turn coordinator, DG and VSI at 62%) on
  the sub-panel between them; the PA28 engine gauges stay. Its own launcher entry and control scheme.
- Bezels sit 2 mm in front of the panel face (the PA28 hole rims at x -1.7245 showed through the screens at
  first). The launcher's `archer` now opens the MGA Archer TX.

### Archer G1000 engine indication data (2026-12-13)

The Archer TX's G1000 MFD uses FlightGear's stock C182T EIS page. The stock single-engine FG1000 publisher omitted the CHT field even though the page displayed it; the EIS controller therefore defaulted that gauge data to zero. Round 3 now supplies `Models/Cosmic-G500/GenericEISPublisher-PA28.nas`, mapping `CHTDegF` to the JSBSim `/engines/engine[0]/cht-degf` property. The loader selects this publisher only for aircraft with the Cosmic glass MFD enabled, including the Archer trainer by inheritance. A static test checks that the source and built files stay aligned.

This is a data-wiring correction, not a claim that the whole C182T EIS is a validated Archer EIS. Main/essential bus values are still shared generic properties and the stock publisher uses a synthetic 157-hour fallback if engine hours are absent. The Seminole remains PFD-only; a dual-engine EIS requires a separate two-engine publisher and display/controller work. The CHT display itself still needs a live ROCK 5B+ check.

### No overlapping instruments

`tools/round3/overlap_check.py` checks every pair of bezels (and the radio stack) in the generated cockpits.
The Decathlon and Citabria six-packs overlapped by up to 5.8 mm; `gen_cockpit.py`'s `GA_LAYOUT` is respaced
(six-pack 70 mm on 82 mm centres, engine gauges 44 mm on 51 mm), smallest gap now 1.6 mm on all four. Every
cockpit was checked again in the sim from the pilot's seat: Archer TX, trainer, Arrow, Seminole, Decathlon,
Citabria, AT-502B, AT-802.

### Control schemes, AeonWave

- `set_schemes.py` writes a scheme per type into `~/.config/fgfs-mga/controls.json` through
  `fgfs-mga-controls`' own `write_all()` (old Input/Event XML backed up): deadzone, expo and smoothing per axis,
  split rudder, prop and mixture smoothing on the twins, eased turbine power on the Air Tractors, spray on the
  Cyborg 3D trigger. Archer TX and trainer share the Arrow's yoke feel.
- Deflections from TCDS where found: Decathlon A21CE (aileron 20/20, elevator 30/30, rudder 30), Citabria
  A-759 7ECA (aileron 27.5 up / 19 down, elevator 24/24, rudder 25); YASim trim authority set to +-0.55
  elevator, +-0.15 aileron and rudder (the solver needs about 0.5 to trim for approach).
- Air Tractors: flap notches 0, 1/3, 2/3 and full, hopper spray and dump (`J`) draining `/sim/weight[1]` (rates are
  estimates), mixture lever drives the condition lever.
- `r3_test.sh`: AeonWave backend on every plane, no sound errors; surfaces move full travel both ways on all
  eight; each stick curve matches the scheme exactly.
- Citabria corrected to MGA's 1997 7ECA (115 hp O-235, 1,650 lb gross); it was a 150 hp 7GCAA.

### Retractable gear (Arrow, Seminole)

`tools/round3/gear/gear_test.sh` starts each in the air, cycles the gear with an in-sim autopilot holding
altitude, and takes side and underside shots: both retract and extend fully (position 0 and 1 on all three
legs), three greens only when down and locked, gear-up warning on at idle with the gear up and off with it down.
The Seminole's main wheels sit 23 mm inside the wing skin when up (`tuck_check.py`).

### Flight tests against the book

`tools/round3/ft/`: `ft_test.sh` starts each plane at KEZM (one FlightGear at a time, sound off, no wind or
turbulence) and `ft.nas` flies it every frame while `ft_probe4.py` sets the targets over telnet and times
everything in sim seconds: takeoff ground roll (book takeoff flaps, rotate at book Vr, runway centreline
tracked), Vy and Vx climbs, cruise at the book's power, then power-off stalls clean and in landing
configuration (held at altitude nose-up until the break). Book-weight runs (`FT_GROSS=1`) spread the extra
weight over the seats. `book_table.py` builds this table from the runs:

| Plane | Weight lb | Ground roll ft | Vy climb fpm | Cruise KTAS | Stall Vs1 / Vs0 KIAS |
|---|---|---|---|---|---|
| archer | 2550 | 1,563 vs 1,135 (+38%) | 645 vs 600 (+8%) | 132 vs 125 (+6%) | 47 / 41 vs 50 / 45 |
| arrow | 2750 | 1,346 | 782 vs 831 (-6%) | 137 vs 137 (+0%) | 56 / 46 vs 60 / 55 |
| seminole | 3800 | 1,138 vs 880 (+29%) | 1,339 vs 1,340 (+0%) | 156 vs 158 (-1%) | 60 / 57 vs 57 / 55 |
| decathlon | 1800 | 483 vs 580 (-17%) | 1,342 vs 1,130 (+19%) | 118 vs 123 (-4%) | 48 / 49 vs 50 / - |
| citabria | 1650 | 656 vs 650 (+1%) | 682 vs 740 (-8%) | 97 vs 100 (-3%) | 47 / 48 vs 45 / - |
| at502b | 5710 | 809 | 1,388 | 121 | 66 / 68 vs ? / - |
| at802 | 7715 | 928 | 2,418 | 183 | 69 / 63 vs ? / - |

- archer: MGA Archer POH packet (climb ~600 fpm at 2,000 ft, 2,550 lb; 75% cruise 125 KTAS; Vs 50, Vso 45); roll: Plane & Pilot, Archer III
- arrow: MGA Arrow packet speeds; 75% cruise 137 KTAS; climb 831 fpm (spec sheets); roll not sourced
- seminole: MGA Seminole packet (Vs 57, Vso 55; 162 KTAS at 75%, so about 158 at the 72% the test could reach); climb and roll: Plane & Pilot (1979, 3,800 lb)
- decathlon: American Champion figures, mph converted (Wikipedia gives 1,280 fpm climb)
- citabria: American Champion 7ECA figures, mph converted
- at502b: no book figures found
- at802: no book figures found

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
  mode and boots it when the avionics bus comes up, like the real one. Since fd43d73 it also boots with the
  avionics master while the sim is still paused (the launcher starts paused), and the trainer has one too.

Notes on the table:

- The Archer and Arrow are the PA28 package's flight models, unchanged: climb and cruise land within 6% of the
  book at gross. The Archer's ground roll is long: it lifts off about 5 kt above the book's 60 KIAS and the KEZM
  test runway climbs about 1%. Long earlier rolls (2,190 ft) were the test steering off the pavement, not the
  model.
- The PA28s stall a few knots below the book: Archer 47 / 41 vs 50 / 45 KIAS, Arrow 56 / 46 vs 60 / 55. Not
  tuned (the indicated-speed error near the stall isn't modelled).
- The Archer's landing-configuration stall was missing at first because of the test pilot, not the plane:
  after the clean stall, `ft.nas` began its recovery with the stick still full aft, saw the nose 35 deg low and
  pulled harder, so the Archer sat in a steady 19 deg angle-of-attack, 4,000 fpm mush down to the ground. `ft.nas`
  v14 has an angle-of-attack guard (13 deg; the stall entry itself is exempt) that unloads first, as a pilot
  would. Re-flown at 2,550 lb on 2026-12-06: both stalls broke and recovered, and the Archer's whole row above
  is from that flight.
- The Seminole's roll is 29% over Plane & Pilot's 880 ft but within the 1,100 ft other spec sheets give.
- The Decathlon and Citabria have no flaps, so their second stall figure is a repeat of the clean one. The
  Decathlon was flown before the tailwheel steering fix (it held its heading anyway).
- No book figures were found for the Air Tractors; they fly empty (ferry) weights.
- FlightGear 2024.1.7 died without a message five times during the day's tests, in different phases and planes
  (no out-of-memory kill). `ft_test.sh` now keeps a core file in `cores/` so the next one can be traced.

### Known gaps (round 3)

- The Arrow's sound file has no gear-up horn sound (the warning property works; sound files belong to the
  sound thread).
- G500 NXi and GTN 650/750 are stand-ins: FG1000 PFD only, the GNS530 stays as the PA28 package draws it.
- No published AT-802 control deflections were found; the Air Tractors keep 20/25/25 degrees.
- The PA28 package's shared flight controls differ from the Arrow's TCDS throws (stabilator 16 up / 2 down,
  rudder 28); not changed, because the Warrior and Archer use the same file.

In-sim views: `docs/round3-glass-panels.jpg` (Archer TX, trainer MFD side, Arrow, Seminole), `docs/round3-steam-panels.jpg` (Decathlon, Citabria, AT-502B, AT-802), `docs/round3-gear.jpg` (Arrow and Seminole gear up and down).

## Round 4 (2026-12-10): Air Tractor spray system

The AT-502B and AT-802 now spray like the real airplanes work, not on a timer.

- **Flow controller:** holds the set rate in gallons per acre as ground speed changes (GPM = GPA x swath ft x mph / 495). Default 2.0 GPA; 0.5 to 10 from the Air Tractor menu.
- **Wind-driven pump:** pressure available grows with airspeed squared (about 70 psi at 110 KIAS, 75 psi cap). The nozzles are sized for 2 GPA at 40 psi and working speed, so a slow pass can't hold a high rate and the screen shows the rate actually going out. Nozzle check valves open at 7 psi, so nothing comes out on the ground.
- **Hopper:** mix weighed as water, 8.34 lb/gal, from /sim/weight[1]. A full AT-502B hopper (500 gal) lasts about 13.6 minutes at 2 GPA, an AT-802 (800 gal) about 17. The boom shuts itself off when the hopper is empty. Dump gate: about 6 s for a full hopper (estimate). Loading only works on the ground, stopped.
- **Swath guidance:** the first time the boom opens, the A-B line is set along the ground track. The screen shows swath number, cross-track error from the nearest swath centre, actual and set rate, GPM, PSI, gallons and acres. The lightbar steers you: fly toward the lit LEDs, 1.5 ft per LED, green centre within one LED. It flips correctly on the reciprocal pass. Clear the line from the menu.
- **What you see:** boom mist along the whole boom while the valve is open, and a dump plume under the hopper gate.
- **Controls:** spray on the stick trigger, dump on J, and an Air Tractor menu (load hopper, rate up/down, clear A-B line, boom on/off).

Swath (65 ft AT-502B, 75 ft AT-802), design speeds (140 and 155 mph), pump curve and dump time are working estimates for the model, not one operator's calibration.

Build and install: `tools/round4/make_round4.py OUT` writes ag.nas, spray-fx.xml and the cockpits; `tools/round4/install-round4.sh FLEET_ROUND_DIR` backs up both installed Air Tractors and hooks it all in; `tools/round4/agtest.sh at502b|at802` is the 2-minute in-air check.

2-minute checks on the ROCK 5B+ (2024.1.7, fgfs-mga fast preset, KEZM):
- AT-802: held 2.0 GPA at 173 to 186 kt (60 to 64 GPM, 66 to 73 psi), 28 acres in about 60 s, swath count and lightbar followed a 10 degree drift off the line, dump took 376 gal in about 3 s. No Nasal errors.
- AT-502B: same system; started in a fast dive (a test-start quirk, not the airplane), where the pump hit its 75 psi cap and the screen honestly showed 1.1 to 1.6 GPA going out against 2.0 set.
- The guidance screen first used FlightGear's led.txf font, which has no M or W; it now uses courier-bold.txf.

## Additional simulator workstreams

- [Avionics references: G1000 NXi, Black Square/TDS, Sky4Sim, G3000 PRIME, AXIS, cloud immersion and weather radar](docs/AVIONICS-REFERENCE-NXI-SKY4SIM.md)
- [Wildlife fleet: bird/insect FDM architecture, ambient ecology and game-theoretic behavior](docs/WILDLIFE-FLEET-ARCHITECTURE.md)
- [Wildlife game-theory code and tests](../wildlife/)

## Project migration radar

See [MIGRATION-RADAR.md](docs/MIGRATION-RADAR.md) for the cross-workstream status of the FlightGear/SimGear audit, fleet FDMs, avionics, weather, board safety, audio/FFB and wildlife engineering.
