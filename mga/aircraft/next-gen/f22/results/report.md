# FGAddon F-22 test on the board (Dec 9 2026)

Verdict: keep the 3D model, rebuild the flight model.

## What was installed
- FGAddon `Lockheed-Martin-FA-22A-Raptor` rev 1435 (Fabrizio Fracaroli, GPL), zip md5 847adcaf5f95e87b9a8b90a71db44fbf = catalog.
- Board: ~/.fgfs/Aircraft-eval/Lockheed-Martin-FA-22A-Raptor (own folder; not in ~/.fgfs/Aircraft, not in the launcher's normal aircraft list).
- Test scripts: ~/builds/claude-perf/f22eval/ (run.sh, run2.sh, profile_ground.sh, hull.py, eval.conf). Launched through fgfs-mga with FGFS_MGA_CONF=eval.conf (your config + the eval folder), sound off, shared lock /tmp/fgfs-board.lock, autosave checked (unchanged).

## 3D model: good base
- Main mesh ~30,000 triangles (24.5k surfaces), cockpit consoles ~700. Well under the board budget (c182s ~83k surfaces, F-15 ~274k).
- Size from the mesh: length 18.92 m, span 13.56 m, height 5.18 m. Fact sheet: 18.9 / 13.6 / 5.1 m. Match within 1.5%.
- Animated parts present: gear, doors, weapon bays, control surfaces, 2-D thrust vectoring nozzles, canopy.
- 10 animations point at object names the mesh doesn't have (e.g. right-up-engine-vector, right-main-door-outer/inner, right-gear-scissor). 568 ALRT/WARN lines in the log.
- Files referenced but missing from the package: F-22-AFCS.xml, Hud/F-22-hud.xml, Systems/radar.xml, AOA and G-meter instruments, three light models, splash.

## Flight model (JSBSim): not usable as is
- Numbers that match the fact sheet: span 44.49 ft, wing area 840 ft2, empty 43,430 lb (sheet 43,340), fuel 18,700 lb (sheet 18,000), F119 37,000 lbf with afterburner.
- Wheel contact points don't match the drawn wheels: nose contact 3.4 m and main contacts 7.1 m behind the drawn wheels, 0.31 m higher (wheels sink into the runway). Wheelbase 9.45 m in the flight model vs 5.77 m in the mesh. CG sits 0.47 m from the tail end of the mesh.
- In-air start (3,000 ft, 300 kt): JSBSim trim failed; it fell to the ground.
- Runway start at KEZM, twice: it accelerated by itself to ~100 kt in under 10 s, then pitched and tumbled (pitch -77 to +48 deg, bounced up to ~400 ft). The Warrior on the same start sat still (pitch 1.8 deg).
- YASim variant: main gear placed asymmetrically (x -2.50 vs -1.52 m) and 9,645 lb of ballast on top of the empty weight. Not tested in the sim.

## Ground-attitude test (drawn wheels as the pivot)
Plot: f22-ground-test.png. Tool: ground_test_hull.py (works on side-profile hulls; the board's matplotlib is broken by numpy 2, so the plot was made in the cloud).
- 0 deg: all three wheels on the ground (nose 0.01 m difference).
- 13 deg: lowest are the nozzle flaps 0.40 m, stabilator 0.44 m.
- 16 deg: stabilator tip 0.05 m.
- 20 deg: stabilator, aft fuselage and nozzles scrape.
- So tail strike starts at about 16 deg nose-up. (No published F-22 tail-strike angle to compare with.)
- With the flight model's own contact points as the pivot, nothing ever touches, so the sim can't produce a tail strike until the contacts are fixed.

## Frame rate: no clean number yet
- The board had ~150-600 MB free during the runs (browser ~2.1 GB, Claude desktop ~0.6 GB, Xvfb). The memory guard stopped every Warrior run and most F-22 runs before 30 s of steady data.
- F-22 readings: 23-32 fps (median ~27) sitting on the ground after the in-air crash; 27-38 fps while tumbling. Warrior: 9-12 fps in its few seconds in the air (old baseline 10-11). Same settings, but different views and states, so not a fair A/B.
- A fair A/B needs the board's free memory up (browser closed) and a stable F-22 on the runway (needs the new flight model first).

## Next step
Write a new JSBSim flight model for this mesh: contacts at the drawn wheels, CG/inertia from the fact-sheet weights, F119 engines with vectoring, trimmable in the air and still on the runway. Then rerun the frame-rate A/B and flight tests from f-22-raptor-plan.md.

## Current standalone regression status (Dec 13 2026)

The latest hosted JSBSim 1.3.3 regression run exercises 15 assertions across ground stance, brake release, engine spool/afterburner, five hands-off trim cases, high-dynamic-pressure stability, a commanded 9 g pull, an in-air start after FlightGear-style trim, takeoff, burner/military-power acceleration and climb ceiling.

**Result: 14/15 assertions pass.** The single failure is the 3,000 ft / Mach 1.15 in-air start: both engines reach 97.1% N2, but JSBSim's simple trim routine returns `Trim Failed`. The 10,000 ft / Mach 0.60 and 30,000 ft / Mach 0.90 post-trim starts remain stable and pass their post-trim roll/g checks.

The separate hands-off 3,000 ft / Mach 1.15 high-q stability test passes at approximately 0.99 g with qbar about 1,479 psf. Therefore the current evidence isolates the issue to **trim convergence at this high-dynamic-pressure initial condition**, not an observed post-trim oscillation in that separate test. It does not prove that the aircraft is trimmable at that condition.

Do not work around this by treating a failed trim as a pass, suppressing the exception, or silently removing the test point. Next diagnostic work should capture JSBSim trim axis/iteration residuals, final control positions and actuator saturation for this one condition, then compare with a controlled nearby Mach/altitude sweep. Any change to the FCS or trim path must rerun the full regression and preserve the existing high-q and 9 g checks.

Evidence level: hosted standalone JSBSim 1.3.3. This is not a current FlightGear or ROCK 5B+ runtime result.

## High-q trim boundary diagnosis (Dec 13 2026)

The full standalone JSBSim 1.3.3 regression remains **14/15**. The failed acceptance point is still 3,000 ft / Mach 1.15. It is not waived, and the 30-second high-q hands-off test is a separate post-trim stability check rather than proof that the failed trim point is reachable.

A non-gating diagnostic sweep found:
- At 3,000 ft, the standard full-trim solver converges through Mach 1.14 and fails at Mach 1.15 and 1.20.
- At Mach 1.15, it converges at 5,000, 10,000 and 20,000 ft.
- Lower dry throttle (0.75), full dry throttle (0.97) and an actually pre-lit burner state (0.98) all fail at 3,000 ft / Mach 1.15. The hypothesis that the failure is only caused by an afterburner command during trim is therefore not supported.
- At the failed point the solver reports Wdot about -20.8 ft/s² and Qdot about +0.42 to +0.44 rad/s² across throttle states; Udot changes sign with thrust, but the vertical and pitch residuals remain very large.
- A pitch-trim response test in ordinary running mode showed that the FCS command moves the stabilators, but this was not the same control path used during JSBSim trim (the F-22 switches to direct stabilator control when simulation dt is zero). Those normal-mode response figures must not be interpreted as proof of trim-mode authority.

The current diagnostic revision now reproduces the trim-mode switch (`simulation/dt=0`, `fcs/trimming=1`) and probes the alpha/pitch-trim response surface at the failed alpha-axis value (-0.54 deg). In that fixture, the pitch-trim command moves the stabilator and changes Qdot from about +0.639 rad/s² at zero command to about -81.74 rad/s² at +1.0 command; the zero crossing is on the positive-command side. However, this probe's dynamic pressure is about 1,756 psf, while the failed full trim case was about 1,441 psf, and it does not reproduce the preceding alpha/throttle solver iterations exactly. The solver's reported pitch-trim value (-0.00053) and Qdot residual (+0.441 rad/s²) therefore remain unexplained. This diagnostic is non-gating. Do not change FCS gains, alpha schedule, pitch-trim authority or acceptance envelope until the actual trim-axis iteration and its sign/units are reproduced and a regression demonstrates a convergence fix.

Evidence class: hosted standalone JSBSim 1.3.3. No new FlightGear or ROCK 5B+ runtime validation is claimed.

### Trim-mode pitch-control response (Dec 13 2026 follow-up)

The diagnostic now reproduces JSBSim trim entry more faithfully: `set_trim_status(True)` plus `suspend_integration()` yields `simulation/dt=0` and the F-22 FCS `fcs/trimming=1` switch. In that mode the diagnostic pitch-trim command visibly selects the direct stabilator path:
- At command 0, the test fixture reports elevator position about +0.010 normalized, Wdot about +0.46 ft/s² and Qdot about -0.03 rad/s².
- At command -1, elevator position reaches about -0.99 normalized, with Wdot about +64 ft/s² and Qdot about +51 rad/s².
- At command +1, elevator position reaches +1.00 normalized, with Wdot about -62 ft/s² and Qdot about -67 rad/s².

This proves that the suspended-trim FCS branch responds to pitch-trim commands in the diagnostic fixture; it does **not** establish that the full trim solver can converge at the failing point. The probe's live angle of attack after engine spool/initialization is about -0.39 deg, whereas the failed trim report's alpha-axis value is about -0.54 deg, and the preceding trim axes also alter throttle and aircraft state. The response surface must therefore be repeated at the exact pitch-axis state left by the alpha and throttle solvers before inferring a control-authority boundary.

Current status remains unchanged: **high-q trim FAIL at 3,000 ft / Mach 1.15**. No FCS gains, trim authority or aerodynamic tables have been changed to hide it.
