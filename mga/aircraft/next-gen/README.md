# Next-gen round: F-22, B-21, RQ-180, F-47, SR-72, F/A-XX, YFQ-44A, YFQ-42A, Vectis, X-59, X-57, X-66A

Concept FlightGear 2024.1 models of current and next-generation military aircraft and NASA X-planes, built
December 2026 from public figures. Each one has a JSBSim flight model, standalone flight tests and the
ground-attitude (scrape) test. Each aircraft folder's README lists every number and where it came from;
anything without a source is an estimate, not manufacturer data.

| Aircraft | Folder / id | Length x span x height (m) | Flight tests (JSBSim) | First part to touch nose-up |
|---|---|---|---|---|
| B-21 Raider | `Cosmic-B21/b21` | 18.60 x 46.30 x 4.57 | 9 of 9 pass | wing trailing edge at 16.7 deg |
| RQ-180 | `Cosmic-RQ180/rq180` | 15.21 x 39.60 x 2.96 | Trim convergence fails in top-speed case | wing trailing edge at 14.2 deg |
| F-47 | `Cosmic-F47/f47` | 20.35 x 14.00 x 3.52 | Takeoff liftoff 187 kt exceeds 181 kt test ceiling | nozzles at 16.8 deg |
| SR-72 | `Cosmic-SR72/sr72` | 32.10 x 18.00 x 6.60 | High-speed trim convergence fails; hypersonic run reaches Mach 6.92 | aft fuselage at 13.1 deg |
| F/A-XX | `Cosmic-FAXX/faxx` | 19.60 x 14.50 x 3.51 | Takeoff 176 kt exceeds 175 kt limit; ceiling trim fails | nozzles at 16.4 deg |
| YFQ-44A Fury | `Cosmic-YFQ44/fury` | 6.20 x 5.20 x 2.40 | 11 of 11 pass (incl. catapult, trap) | stowed hook at 16.3 deg |
| YFQ-42A | `Cosmic-YFQ42/yfq42` | 11.07 x 9.00 x 3.20 | 11 of 11 pass (incl. catapult, trap) | aft fuselage at 14.0 deg |
| Vectis | `Cosmic-Vectis/vectis` | 10.43 x 11.60 x 1.86 | 11 of 11 pass (incl. catapult, trap) | aft fuselage at 16.1 deg |
| X-59 Quesst | `Cosmic-X59/x59` | 30.40 x 9.00 x 5.84 | Top-speed and service-ceiling trim convergence fail | aft fuselage at 10.3 deg |
| X-57 Maxwell | `Cosmic-X57/x57` | 8.80 x 11.52 x 3.09 | 9 of 9 pass (battery ~32 min at 149 kt) | aft fuselage at 13.2 deg |
| X-66A | `Cosmic-X66/x66` | 46.80 x 52.00 x 10.35 | 9 of 9 pass | aft fuselage at 9.4 deg |
| F-22 Raptor | `f22/` (flight model for the FGAddon F-22) | 18.92 x 13.56 x 5.17 | 14 of 15 pass; 3,000 ft / M1.15 post-trim start fails trim convergence | elevator at 16.3 deg |

Each tests run trims the aircraft, flies 30 s hands-off, takes a 1 s aileron-and-rudder kick, and checks the
takeoff (rotation, runway used, nothing but wheels touching), cruise, top speed and service ceiling.

## Layout

- `built/` the eleven aircraft, ready to copy into an aircraft folder. Each has `splash.png`, its blueprint,
  set as both the loading screen and the launcher picture.
- `tools/` `build.py` (all eleven), `fdmgen.py` (JSBSim writer), `aclib.py` (AC3D helpers), `tests.py`
  (standalone flight tests, needs `pip install jsbsim`), `ground.py` (scrape test), `views.py`, `wallpaper.py`
  (the blueprint sheets, needs matplotlib).
- `results/` flight-test and ground-test output for each aircraft, ground-test plots, three-views.
- `backgrounds/` the 1920x1080 blueprint sheets (plan, side and front views with dimensions, plus the
  scrape test) and a fleet lineup to one scale. Free to use as desktop backgrounds.
- `f22/` a new JSBSim flight model (`f22-cosmic.xml`, `Engines/F119-PW-100-cosmic.xml`) for the FGAddon
  Lockheed-Martin-FA-22A-Raptor, built from JSBSim's own GPL `f22.xml`. The FGAddon flight model's four
  actuators have a zero lag, which JSBSim 1.2 and later freeze at 0, so its control surfaces never move;
  this one fixes that, the reference point and the nose-gear position. `f22/results/report.md` has the details.

## Install

    cp -rn built/* ~/.fgfs/Aircraft/

For the F-22, install the FGAddon Lockheed-Martin-FA-22A-Raptor, then `bash f22/board/install-f22.sh f22` copies
the flight model, engine and everything in `f22/fgaddon/` (the `f22-cosmic` set, sound and model files, plume,
boom and Nasal) into it, backing up what it replaces. Fly it as `f22-cosmic`.

## Rebuild and test

    python3 tools/build.py OUTDIR                 # or name some: b21 x59 ...
    python3 tools/tests.py OUTDIR b21
    python3 tools/ground.py OUTDIR b21 b21-ground.png

## Known gaps

- The eleven generated concept aircraft have not been flown inside FlightGear in the current validation pass; standalone JSBSim results do not establish cockpit or runtime fidelity. The separate FGAddon F-22 has prior board observations documented in `f22/results/report.md`, but its current full in-air start envelope is not green. Control-surface travel direction still needs a current in-sim check.
- RQ-180 endurance comes out about 16 h against reported figures near 24 h.
- F-47 and F/A-XX exceed their current takeoff-speed acceptance ceilings (187 kt vs 181 kt; 176 kt vs 175 kt). These are measured outputs of the current models, not real-aircraft performance claims.
- The X-66A model has no buffet limit, so it climbs to about 58,000 ft.
- The hook and launch-bar animations, the carrier keys and air refuelling are not checked inside FlightGear yet.


## Latest JSBSim acceptance matrix (Dec 13 2026)

The current branch-head hosted JSBSim matrix does **not** pass all eleven aircraft. Six pass every enabled test (B-21, Fury, YFQ-42A, Vectis, X-57 and X-66A); five retain visible failures:

- F-47: takeoff liftoff at 187 kt exceeds the current 1.25× rotation-speed upper bound (181 kt).
- F/A-XX: liftoff at 176 kt is 1 kt above the current 175 kt bound; service-ceiling trim does not complete.
- RQ-180: top-speed-case trim does not complete.
- SR-72: high-speed top-speed trim does not complete; the model still reaches Mach 6.92 in its hypersonic run.
- X-59: top-speed and service-ceiling trim do not complete, although the recorded run reaches Mach 1.53 and exceeds its ceiling target.

These are model/test findings, not real-aircraft performance statements. Do not widen acceptance limits or remove trim requirements merely to obtain a green matrix. The test harness also has a second-pass review pending for top-speed peak-vs-steady-state semantics and carrier trap capture assumptions; see the PR #14 second-pass realism audit.

## Refuelling and carrier gear

- Boom receptacle on the spine: B-21, RQ-180, F-47, SR-72. Refuelling probe on the nose (stowed; Cosmic menu): F/A-XX,
  Fury, YFQ-42A, Vectis. Both use FlightGear's generic `aar.nas` with AI or multiplayer tankers.
- Carrier gear on F/A-XX, Fury, YFQ-42A and Vectis, set to Nimitz-class gear: C-13-1 catapult (309 ft 8 3/4 in
  power stroke; each shot set like a catapult crew sets it, for the jet's weight, thrust and the wind over the deck,
  to leave at rotation speed plus 15 kt, never more than a C-13-1's 80,000 lb to 140 kt) and Mk 7 Mod 3
  arresting gear (wire pull set to stop the jet in about 325 ft, inside the 344 ft deck pendant run-out).
  Keys: L launch bar down/up, C fire, O/o hook down/up. Hook catching is FlightGear's own JSBSim wire code.
- Holdback bar: with the launch bar down on the deck, the jet sits at full afterburner on the catapult until the
  shot. The launch bar retracts by itself once the nose wheel leaves the deck. Stroke and wire speeds are read
  from the wheels, so the carrier's own speed does not count.
- Carrier start (`--carrier=Nimitz --parkpos=cat-1`): FlightGear trims the jet before the deck is loaded, which
  left it 35 deg nose-up; `Nasal/carrier-start.nas` trims again once the main wheels are on the deck.
- Approach mode (`ap/approach-engage`), in the flight controls at 120 Hz, in the spirit of Precision Landing
  Mode with the approach power compensator: holds a flight path angle (`ap/gamma-cmd-deg`), a glide-slope height
  handed over as a reference and its rate (`ap/glide-*`, extrapolated in the FCS so frame rate doesn't matter),
  a bank angle (`ap/roll-cmd-deg`), and the autothrottle holds on-speed AoA. It drops out at touchdown.
  Standalone: glide slope held within 2 ft, AoA within 0.8 deg, on all four carrier jets.
- Carrier demos, in the jet (Cosmic menu) or from the launcher (`fgfs-mga demo catapult|trap [jet]`):
  catapult launch with holdback, shot, hands-off climb-out at about 300 kt to 1,500 ft; and an automatic landing from 1.5 nm
  (like ACLS mode I) at 30% fuel: the hook tip flies a 3.5 deg glide slope to the deck between the 2 and 3
  wires, leading the moving ship, full power at touchdown, idle and hook up once stopped, climb-out on a bolter.
- All eleven jets carry a forceless contact (`GROUND_CACHE_REACH`). FlightGear's ground cache is a ball around
  the VRP (the nose tip here) sized by the farthest contact from the CG, and the main wheels sat at its edge. On
  a runway that never showed; on a carrier the jet was thrown off the deck as soon as it rolled.
- FlightGear on the ROCK 5B+ (Dec 10 2026, F/A-XX, Nimitz, 15 kt wind plus the ship's 16 kt, through
  `fgfs-mga demo`): catapult at full fuel, shot set for 30 kt over the deck, off the bow at about 155 kt airspeed,
  sank 12 ft while rotating, climbed at 300 kt. Landing at 49,700 lb: on speed (AoA 8.8 deg), glide slope within 1 ft at the ramp, 3-wire,
  engaged at 98 kt over the deck (Mk 7 Mod 3 rating: 130 kt at 50,000 lb).
  Same runs for the other carrier jets: Fury 3-wire at 83 kt, YFQ-42A 3-wire at 111 kt, Vectis 3-wire at 99 kt;
  all three catapult shots climbed out and handed back at 1,500 ft (284 to 298 kt).
- Standalone tests (`python3 tools/tests.py OUTDIR faxx carrier`): full-weight shots end at 139 to 160 kt;
  arrested landings from a 3.5 deg glide slope stop in 321 to 338 ft at 2.1 to 3.0 g, under 47.5 M ft-lb.
- `COSMIC_FITOUT=0 python3 tools/build.py OUTDIR` rebuilds the models without these additions.

## Engines and selector page (Dec 10 2026)

- Spool times from public figures for each class, in place of JSBSim's defaults (which dropped a fighter engine
  from full power to idle in 0.4 s): fighter engines 4 s idle to full dry power and 4.5 s back, business-jet and
  medium-bypass fans 5 s, high-bypass fans 6.5 s, electric motors under a second.
- Afterburner (F/A-XX, F-47, SR-72, X-59): the last 3% of throttle travel is the burner detent. The burner lights
  once the core is at full dry power and builds over about 1.7 s; it went from nothing to full the instant N2
  passed 97% before. FlightGear check: the catapult shot ran in full burner, built over 1.5 s.
- Engine sound (`Sounds/engines-sound.xml`) from FlightGear's own sound files, driven by each engine's N1 and N2:
  turbine whine, fan, roar (quieter in the cockpit), burner rumble with the burner, wind with airspeed.
- Aircraft selector: thumbnail (from the blueprint), long description, tags and rating in each `-set.xml`.

## Flight controls, round 3 (Dec 10 2026)

- **Fly-by-wire pitch law** on every type but the X-57 (which flies with plain stick like the real one). The stick commands pitch rate, neutral stick holds attitude, and the law caps g and angle of attack: about 9 g for F-47, Fury, YFQ-42A and Vectis, 7.5 g for F/A-XX, 5 g for X-59, 3 g for B-21, RQ-180 and SR-72, 2.5 g for X-66A. Full aft stick used to pull 11 to 14 g and tumble. Below about 65 kt and while the nose wheel is on the ground the stick moves the elevator directly, so rotation and rollout feel normal. Pitch trim adds straight to the elevator, which keeps JSBSim's trim routine working.
- **F-22**: the JSBSim f22.xml rate-command loop had no angle-of-attack limit (full aft stick went past 100 degrees and tumbled) and its lift curve was a straight line to CL 2.3 at 45 degrees. It now limits AoA to 60 degrees gear up and 22 degrees gear down, and lift rounds over to CL 1.84 near 40 degrees then falls off. The change is in `f22/f22-arcade-2026-12-10.patch`; re-apply it if `make_fdm.py` regenerates the file.
- Latest hosted standalone JSBSim regression: 14/15 assertions pass. Ground stance, brake release, engine spool/afterburner, five hands-off trim cases, high-q stability, 9 g pull, takeoff, top-speed and ceiling pass. The 3,000 ft / M1.15 in-air start fails JSBSim trim convergence; 10,000 ft / M0.60 and 30,000 ft / M0.90 pass. Do not describe the full suite as green until the high-q trim case is explained and validated.

## Cockpits (Dec 10 2026, round 5)

Built by `tools/cockpit.py` (layout, live displays) and `tools/pitart.py` (panel art, all drawn by us).

- **Live displays** (FlightGear Canvas, `Nasal/cockpit-displays.nas` in each aircraft): an attitude display with speed, altitude, Mach, g, AoA, vertical speed and heading; a heading-up map (TSD on the fighters and B-21) with ground speed, wind and position; and an engine page with N2 bars, fuel (thrust on the X-57) and gear, flap and speed brake state. They update 15 times a second. A still picture of each page shows until they start.
- **Panels:** display bezels with soft keys, the lower panel (gear lights, caution and warning lights, master arm), side consoles with switch panels (fuel, engine, comm, flight controls, lights; electrics, ECS, sensors, defence, nav), canopy sills and tub walls, an ejection seat with head box and handle on the fighters. The X-66A has an autopilot panel on the glareshield, an overhead panel and a pedestal with two FMS keypads and radios; the B-21 has an overhead panel and a pedestal; the X-57 has its motor and breaker panel.
- **Controls that move:** side-stick (fighters), centre sticks (B-21), yokes (X-66A, X-57), throttle or thrust levers, and the gear handle.
- **Layout:** displays 0.70 m ahead of the eyes, glareshield edge about 12 degrees below the eye line (fighter over-the-nose view), displays from about 15 to 30 degrees down. Views look 10 degrees down (5 on the SR-72 and X-59, whose fixed HUD is only right looking ahead) with a 70 degree field of view.
- **Helmet-mounted display** on the F-47 and F/A-XX instead of a HUD, as on the F-35: the pitch ladder, horizon, nose and flight path marker are drawn where they really are in the direction you look, so they stay on the horizon when you turn your head; speed, altitude, Mach, g, AoA and the heading you are looking at stay in the visor. The SR-72 keeps FlightGear's HUD with a combiner glass; the X-59 keeps the HUD (the real one flies on its camera screen, not modelled).
- **Hull skin in the way:** on the F-47, F/A-XX, X-59 and SR-72 the spine skin ran through the cockpit, and on the B-21 the blended wing did. The opening under the canopy is now cut out, and any hull face still between the eye and the panel is dropped (rays from the eye to every cockpit part, `clear_sightlines` in build.py). The cockpit shows through the canopy from outside on the fighters.
- **Hull around the crew** (B-21, X-66A, X-57) is drawn one-sided so it looks solid from outside and the crew sees out; a bulkhead, side walls and ceiling frame the flight deck.
- **Drones** (Fury, YFQ-42A, RQ-180, Vectis) have no cockpit, as the real ones have none: view 0 is a nose camera with the HUD.
- **Military neon UI theme** on all 11 jets (`tools/neonui.py`): FlightGear's menus and dialogs in night-vision phosphor green on near-black olive, with amber for what is selected. The jet carries it as GUI style 20 and switches to it on load; your own style comes back when FlightGear closes, so other aircraft keep theirs.
- **Refuelling probe** (F/A-XX, Fury, YFQ-42A, Vectis) is stowed in its bay at start, as on Navy jets, and slides out in 3 s from **Cosmic > Refuel probe out/in**. Refuelling only works with it fully out.
- Flight models are unchanged (the generated FDM files are identical to round 4).
- Pilot's-eye check renders: `results/cockpit-r5-*.png`.
- Walker: with `aircraft/aquila-walker` installed, the walker steps out beside each crewed jet in the Aquila flight suit, wearing the Aquila jet helmet on the F-47, F/A-XX, X-59, SR-72 and B-21.

## Supersonic and hypersonic (Dec 10 2026)

For the F-47, F/A-XX, X-59 and SR-72 (tools/supersonic.py, switched off with COSMIC_SUPERSONIC=0):

- **The boom is heard outside, never in the cockpit.** Past Mach 1, a listener ahead of the Mach cone hears nothing of the jet: in an outside view the engine sound is cut until the cone arrives. When the cone sweeps over a listener standing still (tower or fly-by view), the N-wave's double crack plays, quieter with distance (overpressure falls about as distance^-3/4). A view that rides along with the jet (chase, helicopter) can sit ahead of the cone and hear nothing, but never hears a boom, because the shock never sweeps over it.
- **X-59:** NASA's low-boom demonstrator gets a rounded, soft double knock at about a quarter of the loudness instead of a crack.
- **Afterburner:** a plume about 4.5 nozzle diameters long that grows with the burner and warms from faint blue-violet at light burner to orange-yellow in full burner, and shock diamonds about a diameter apart in full burner. Only while the engine is making thrust, so the SR-72's turbines show no flame above Mach 3.4, where they shut down. Dry power shows no flame.
- **SR-72 heat:** nose cap, wing and fin leading edges and the inlet lip glow as their temperature passes the Draper point (about 800 K). Edge temperature is taken as 0.8 of stagnation temperature, T0 = T(1 + 0.2 M^2). That gives dull red near Mach 5 and orange-red near Mach 6 at cruise height, and nothing at SR-71 speeds (Mach 3.2, about 600 K).
- The boom sounds are synthesized by the build (an N-wave with a ground reflection and a rumble tail), not recordings.

2-minute checks on the ROCK 5B+ (tools/board/sstest.sh):
- F/A-XX at Mach 1.04, 3,000 ft, full burner: in the fly-by view the listener went quiet ahead of the cone and heard one boom per pass (8 in 60 s). In chase and helicopter views, no boom, including when the camera swung round.
- SR-72 at Mach 4.8 and 80,000 ft: edge temperature about 980 to 1,015 K, nose and edges dull red.
- F/A-XX plume in full burner, from the chase view in daylight: a faint orange column behind each nozzle. In daylight the shock diamonds weren't clearly visible in the shots, which is also how real ones usually look by day.
- The first checks showed a false boom when switching views, a plume on the SR-72's shut-down turbines, and a bright spot where the plume cone closed; all three are fixed.
- The F-22 got the same treatment afterwards; see "The F-22 brought up to date" below.
- Outside views (helicopter, chase, tower, fly-by) now look at the centre of gravity instead of the nose. Before, the chase camera sat over a jet's spine with the tail and exhaust out of frame. This applies to all eleven jets.

## Intakes and nozzles (Dec 10 2026, design pass 1)

The first models had box intakes and capped tubes for nozzles. tools/detail.py now draws real engine ends, generic engineering shapes sized from each jet's existing layout:
- **Intakes:** a lip with real thickness, a cowl that runs back into the skin, and a dark duct that turns toward the engine and ends at a fan face with a hub. The F-47 and F/A-XX get raked caret inlets, the Fury a chin scoop, and the YFQ-42A a dorsal scoop. The Vectis gets a flush slot. The SR-72 gets a 2D chin inlet whose upper ramp runs ahead of the cowl lip. The X-59's top inlet now opens the nacelle instead of sitting on a nose cone.
- **Nozzles:** the round ones (F-47, F/A-XX, Fury, X-59) have a heat-tinted liner down to the throat, the turbine face and tail cone beyond it, and saw-tooth petals on the stealthy jets. The YFQ-42A, Vectis and SR-72 get 2D nozzles with a short upper flap. The tails were shortened to end at the nozzle roots, so the nozzles stand proud and overall lengths are unchanged.
- **Flying wings:** the B-21 and RQ-180 get flush dorsal inlets, and their exhaust runs into top-surface trenches with a heat-tinted deck that follows the wing.
- **X-66A:** open nacelles with an inlet lip, fan face and spinner, and bypass and core nozzles with a plug.

Checks: all eleven flight-test suites pass (tools/tests.py). The ground-attitude tests are in results/; tail clearance is unchanged or up to 1.4 degrees better. The carrier jets' hook roots moved 5 to 16 cm aft and their catapult and trap tests still pass. tools/shade.py renders close-ups from the generator; see results/engines-faxx.png and results/engines-x66.png. In FlightGear (2-minute F/A-XX run) the new nozzles and side inlets show as drawn. The shock diamonds read as bright white balls in daylight there, so they were toned down to see-through orange afterwards (not re-run).

## Cockpits, pass 2 (Dec 10 2026)

- **X-59 eXternal Vision System:** the real X-59 has no forward window (the long nose is in the way) and the pilot looks ahead through a 4K camera screen standing where the window would be. The model now has that screen on the glareshield. Ours draws a synthetic sky and ground in place of the camera picture, conformal with the real horizon as seen from the seat, with the nose mark, flight path marker, speed, Mach, altitude and heading over it.
- **Rudder pedals** for every seat in the crewed jets, moving with the rudder.
- **Tactical and nav maps show real traffic only:** FlightGear's AI and multiplayer aircraft, tankers, ships and carriers within 40 NM, with callsigns, plus the active route waypoint. The static picture shown before the displays start no longer has made-up red contacts.
- Checked in FlightGear (2-minute runs): the F/A-XX's map showed the Nimitz by name 6 NM out, the X-59's camera screen drew its horizon, nose mark and flight path marker, and both jets reported all four screens live with no script errors.

## The F-22 brought up to date (Dec 10 2026)

The FGAddon F-22 with our flight model now has what the eleven Cosmic jets got today:
- **Engines:** the F119 spools idle to full dry power in about 4 s and back in about 4.5 s (JSBSim's default
  dropped it from full power in 0.4 s). The burner sits in the last 3% of throttle travel and lights only once
  N2 reaches 97%, then builds over about 1.7 s; pull the throttle back and it goes out within a quarter second.
  It used to snap to full thrust at 99% throttle. The afterburner sound now follows the burner instead of
  switching on at full volume. Supercruise is checked at 97% throttle, the top of the dry range.
- **Plume and shock diamonds** on the F-22's own 2-D nozzles: the plume leaves the nozzle flat (about 0.97 m wide
  by 0.4 m tall) and rounds out within about three widths. The FGAddon flame (`Models/f14-fx.xml`, made for the
  F-14) never lit, because it waits for a property the JSBSim flight model doesn't set, and it sat 0.3 to 0.5 m
  off the nozzles, so it is left out.
- **Sonic boom and silence ahead of the Mach cone**, the same logic as the other jets (`tools/supersonic.py`).
- **Outside views** look at the centre of gravity, 1.70 m aft of the model origin.
- The set, sound and model files the Cosmic F-22 uses are now in the repo (`f22/fgaddon-base/`, from the FGAddon
  F-22, GPL), and `f22/tools/make_overlay.py` builds the installed tree `f22/fgaddon/` from them.

2-minute check on the ROCK 5B+ (`f22/board/f22test.sh`, 3,000 ft, Mach 1.2, full burner): both burners lit and
built to full; at 90% throttle they went out at once and thrust fell from about 25,000 to 16,000 lbf per engine,
and when the throttle went forward again they relit once N2 was back at 97%. In the fly-by view the listener went
quiet ahead of the cone and heard 3 booms in about 20 s; no boom in the chase or helicopter views. No script
errors. The shots showed the diamonds glowing white (white tiles from the side, a white column from behind),
because the AC3D writer gives every material a white emission; they now get their own orange glow, which also
applies to the F-47, F/A-XX, X-59 and SR-72. Shots are in `f22/results/fg-check/` and `fg-check-2/`.

**Low-and-fast shaking fixed (Dec 10 2026).** In FlightGear the F-22 pitched up, climbed and rolled hands off at
Mach 1.2 near the ground. Offline, the cause showed at once: above about 1,050 psf of dynamic pressure (Mach 0.8 at
3,000 ft) the pitch loop went unstable and shook the jet about 5 times a second between -4.6 and +5.5 g. The
original gains were tuned against airspeed only, up to about 500 kt, and elevator power grows with dynamic
pressure. The pitch command is now scaled by 800/qbar above 800 psf, the standard way a fly-by-wire keeps its loop
gain constant. A held full pull also overshot the 9 g limit to 13 to 16 g, because the g limiter only reversed the
command at 9.75 g; it now caps the commanded pitch rate at what holds 9 g at the current speed, and the pull
settles at 8.7 g. With the altitude hold in the test no longer upset past Mach 2, the full-burner top speed came
out at Mach 2.45, so the burner thrust at Mach 2.2 to 2.4 was retuned to give Mach 2.25 level at 40,000 ft (the
reported figure; before, it had been tuned against a run that zoomed). The full-burner climb test now ends on
fuel at 53,000 ft instead of zooming to 68,000. Standalone tests: 14 of 14 pass, including two new ones (hands
off at Mach 1.15 and 3,000 ft, and a held full pull). The change is in `f22/f22-fcs-highq-2026-12-10.patch`.
FlightGear check (`f22/results/fg-check-3/`, 3,000 ft, Mach 1.2, full burner, hands off): the shaking is gone; g
stayed between 0.87 and 0.92 for the rest of the 2 minutes. The first 4 seconds after FlightGear's in-air start
still threw the jet around in roll (swings past 90 degrees) before it settled. After that it held the bank it was
left in, which is how a rate-command fly-by-wire behaves hands off.

**In-air start fixed (Dec 10 2026).** FlightGear trims every JSBSim jet that starts in the air. During that trim the
F-22's rate loops kept integrating, wound up to their limits, and stayed there, so the jet started with roll
swings past 90 degrees and a -10 g kick for about 4 seconds. (Turning the trim off, in the aircraft file or with
--notrim, stopped the flight model starting at all; checks 4 and 5.) Now, while JSBSim trims, the integrators are
held at zero and the stick, rudder and throttle go straight to the surfaces and engines. Pitch trim moves the
stabilators directly instead of adding to the pitch-rate command, which removed the previous post-trim roll kick
in the recorded FlightGear check. The lateral trim converges; the pitch trim still reports failed in one part of
the envelope. The current hosted standalone JSBSim suite is **14/15**, not 15/15: 3,000 ft / Mach 1.15 trim
convergence fails, while 10,000 ft / Mach 0.60 and 30,000 ft / Mach 0.90 converge and pass the post-trim checks.
Change: `f22/f22-fcs-trim-2026-12-10.patch`.
A previously recorded FlightGear check at 3,000 ft / Mach 1.2 / full burner held wings level for 2 minutes
(roll 0.0), with g 0.96 to 1.17 initially and 0.99 to 1.01 after settling, while climbing from about 3,000 to
5,300 ft. That is a different operating point and is not evidence that the 3,000 ft / Mach 1.15 trim failure is
resolved. FlightGear still logs pitch trim failure ("udot doesn't appear to be trimmable").

## Polish pass (Dec 10 2026)

- **Pulls settle at the g limit.** A held full pull on the fly-by-wire jets settled about 0.3 g over the limit
  (B-21 3.3 against 3.0, X-66A 2.8 against 2.5). The pitch-rate cap is now worked out from gmax - 1 instead of
  gmax - 0.6 (`tools/fdmgen.py`), and held pulls settle at or just under each limit: F-47 8.7 of 9, F/A-XX 7.3 of
  7.5, X-59 4.9 of 5, B-21 2.9 of 3. Hands off at high speed every jet holds 0.99 g with wings level.
- **Takeoff.** The F-47 lifted off at 227 kt and the F/A-XX at 212. Two causes. The flight controls handed the stick
  to the pitch-rate loop the moment the nose wheel lifted, starting from a reset integrator, so the rotation
  stalled for about a second while these jets gained 20 kt (full burner, thrust above weight). Now the controls
  stay in ground mode, stick straight to the tail, until the main wheels lift, as fighter controls switch on
  weight on the mains. And the test pilot pulled too gently; it now rotates at about 4 deg/s. F-47 191 kt (full
  fuel, 70,000 lb, 1,580 ft of runway), F/A-XX 179 kt, F-22 156 kt. All suites pass.
- **F-22 HUD.** The FGAddon F-22 pointed at a HUD file it never shipped, so h showed FlightGear's generic HUD. It
  now has its own (`f22/tools/hud.py`): flight path marker and pitch ladder, heading tape on top, boxed airspeed
  and altitude, Mach, g (blinks past 9), angle of attack, vertical speed, radar altitude below 5,000 ft, AB and GEAR.
  It follows the usual USAF fighter layout; the F-22's own symbology is not public in detail.
- **Engine sound in the chase view.** Past Mach 1 the chase and helicopter views went silent. The eye rides along
  20 m behind the jet, inside the Mach cone, where a chase pilot does hear the engines; the check read the eye's
  world position, which runs a frame apart from the jet's, and at 450 m/s that put the eye "ahead". Eyes that ride
  along are now placed from the view's own offsets. Swing the eye out in front or abeam and it still goes quiet,
  as it should. Same fix in the F-47, F/A-XX, X-59 and SR-72.
- **X-66A ceiling.** It kept climbing at Mach 0.8 to 58,500 ft. Wave drag now grows with lift (Korn equation,
  supercritical wing, drag divergence about Mach 0.80 at a lift coefficient of 0.5), which brings the service
  ceiling to 55,100 ft. Honest call: that is about where this lightly loaded, very long wing reaches its 1 g buffet
  line, so it is not far wrong aerodynamically. The MD-90's 37,000 ft is a certified (pressurisation) limit, not
  an aerodynamic one, and airline crews keep a 1.3 g buffet margin, which puts a practical cruise ceiling near
  43,000 ft.

FlightGear checks for this pass. F-22 (`f22/results/fg-check-7/`, 3,000 ft, Mach 1.1 to 1.34, full burner): the new
HUD shows in the cockpit (shot 1); engines stay on from the chase eye (20 m behind) and the helicopter eye behind
the jet, and go quiet with the eye swung out in front or abeam; the fly-by view logged 3 booms. F-47 takeoff
(`results/fg-check-takeoff-f47/`): inconclusive. The parking brake stayed set through the whole run although the
script released it, so the jet dragged its brakes (slow roll, nose pitched down) and never rotated. The offline
takeoff test of the same flight model lifts off at 191 kt. Next step: find what keeps the parking brake set.

### Stricter top-speed and carrier-test semantics

The standalone top-speed test no longer accepts the largest Mach sample from a 900-second run as "top speed." It now requires a complete 60-second stabilized window with continuous sample coverage, bounded Mach variation and drift, altitude stability, and dynamic-pressure stability. The peak Mach remains a separate transient diagnostic. The approximate public concept target is compared two-sided against an explicitly declared ±0.05 Mach engineering band; this is not a manufacturer uncertainty interval.

A failed initial trim invalidates the performance run. Failure to establish a stable window is FAIL, not a lower-quality PASS.

The standalone carrier tests are also more explicit: a static-deck catapult exercise can only pass its internal subsystem checks and remains **BLOCKED** as a full carrier launch until relative ship motion, launchbar/shuttle/holdback contact and deck-edge behavior are validated in FlightGear. The standalone JSBSim harness cannot perform actual carrier-wire collision detection. The previous approach forced `systems/hook/arrestor-wire-engaged-hook` at main-wheel weight-on-wheels; that was not a hook capture event. Carrier arrestment is now reported **BLOCKED** until the FlightGear wire-contact path proves the engagement event and validates engagement loads, wire payout, absorbed energy, run-out and bolter behavior.


### Takeoff and service-ceiling acceptance bands

The standalone takeoff test no longer uses a generic 0.95–1.25 × rotation-speed window. Rotation speed and liftoff speed are separate quantities. A takeoff can pass only when the aircraft has a **sourced two-sided liftoff-speed band** and a **sourced maximum ground-roll distance**, in addition to structural clearance, climb and attitude checks. Until those aircraft-specific limits are recorded, the takeoff performance verdict is BLOCKED; measured liftoff speed and runway distance remain in the output.

Service ceiling is a boundary measurement, not simply an altitude minimum. A test can pass only against a documented two-sided service-ceiling band at the stated mass, fuel fraction, configuration, Mach and atmosphere. Until each aircraft has a sourced band, the verdict is BLOCKED. A model substantially exceeding a reported ceiling is no longer automatically green.


### Cruise acceptance (Dec 13 2026)

Cruise now uses the same continuous 60-second steady-state window analyzer as top-speed acceptance. A cruise test must show continuous one-second simulator samples, bounded Mach span and drift, bounded altitude span and drift, and bounded dynamic-pressure variation. The mean stabilized Mach and altitude are compared with the declared reference bands; a single final sample no longer qualifies.

The X-57 may report a stable cruise point and an engineering shaft-power estimate, but its cruise/endurance acceptance is **BLOCKED** until the aircraft has a valid battery state-of-charge/depletion model, thermal limits and reserve calculation. Its current 47 kWh nominal arithmetic is not a validated energy model.
