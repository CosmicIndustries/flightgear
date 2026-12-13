# Strict flight-model and cockpit validation standard

**Purpose:** make test results evidence of behavior across an operating envelope, not evidence that one scripted scenario happened to finish. This is a project acceptance standard for Cosmic FlightGear/JSBSim/YASim work. It is not FAA certification or an assurance that a concept model reproduces classified or unpublished aircraft.

## 1. No false-green results

Every requirement must map to one or more named tests and a source-backed acceptance criterion. A test result must carry:
- Requirement ID, test ID and subsystem/build revision.
- Model version, simulator version, test harness version and input fixture.
- Mass, CG, fuel/energy state, configuration, atmosphere, wind, runway/deck, and initial condition.
- Measured outputs, units, sampling rate, uncertainty and acceptance band.
- Pass/fail plus evidence artifact (CSV/log/plot/screenshot/trace).
- Repeat count and deterministic random seed where applicable.

Allowed verdicts: **PASS**, **FAIL**, **BLOCKED**, **NOT TESTED**, **NOT APPLICABLE**. No implicit pass, partial pass counted as green, or silent skipped assertion. If a prerequisite fails (including trim convergence), dependent assertions must be blocked or separately run from an independently valid initial condition.

A test that validates script execution is not a test of physical fidelity. Keep these evidence classes separate:
1. Software correctness (parsing, property wiring, state machines, installation safety).
2. Numerical/model correctness (equations, units, conservation, solver convergence).
3. Physical/model fidelity (comparison with credible experimental or published reference data).
4. Runtime/hardware behavior (actual FlightGear build, rendering, input, timing and resource use).

## 2. Acceptance criteria must be justified

- Numeric limits must come from a named source, a documented derivation, or a labelled engineering assumption with uncertainty.
- Distinguish operational limit, demonstrated envelope, design target, approximate public figure and engineering placeholder.
- Do not replace absent evidence with a convenient tolerance. Mark the point **UNCHARACTERIZED** and prevent an overall envelope pass.
- Set two-sided bands where the reference defines a target; one-sided limits only where the physical requirement is genuinely one-sided.
- Record test configuration: weight, CG, fuel/energy, flaps, gear, power mode, control law, atmosphere and environmental conditions.
- Verify units and independent conversions. No mixing IAS/CAS/EAS/TAS/groundspeed, AGL/MSL/pressure altitude, indicated/true heading, or body/stability/wind axes without an explicit conversion.
- Tolerances must account for source uncertainty, test repeatability and model fidelity. Report the residual; do not widen the tolerance after seeing the result without a documented change review.

## 3. Aircraft flight-dynamics envelope

Every flyable aircraft must have a traceable envelope matrix covering all applicable dimensions, including corners and interactions. A sparse test of one nominal cruise point is not sufficient.

### 3.1 Configuration and loading
- Empty, representative operational, minimum/maximum gross and all supported intermediate loads.
- Forward/aft/left/right CG limits and meaningful combinations with fuel state.
- Fuel imbalance, payload distribution, external stores and asymmetric configurations when modelled.
- Gear up/down/transit, every flap/slat setting, speed brakes, doors, props, rotor states and carrier fittings as applicable.
- Validate mass, CG, inertia tensor, tank sequencing, fuel/payload changes and weight-on-wheels state.

### 3.2 Atmosphere and environment
- Pressure altitude/temperature/density corners across the claimed envelope.
- ISA, hot/high, cold/dense and relevant non-standard conditions.
- Wind direction/speed, gusts, turbulence, wind shear, crosswind and tailwind cases, with airspeed and groundspeed distinguished.
- Icing/precipitation/contamination only where a corresponding aerodynamic/system effect exists; otherwise mark it not modelled.
- Ground effect, runway/deck slope, surface friction and moving-deck velocity where applicable.

### 3.3 Airspeed, Mach and aerodynamic regime
- Static/low-speed, approach, climb, cruise, manoeuvre and high-speed points.
- Boundary sweeps around stall, control effectiveness changes, compressibility, drag rise, transonic/supersonic transitions and propulsion mode transitions where claimed.
- Positive/negative angle of attack, sideslip, dynamic pressure and load-factor coverage within the intended envelope.
- Sweep both increasing and decreasing speed/angle to expose hysteresis, mode switching and numerical discontinuities.
- Compare aerodynamic coefficient tables against source data and independently evaluate dimensional lift, drag, side force, moments and required power.
- Do not use a single peak value over a long run as steady-state performance. Define settling window, stability limits, control state and duration; report peak, transient and stabilized values separately.

### 3.4 Trim and stability
- Trim every required combination of altitude, speed/Mach, mass, CG, configuration and propulsion mode.
- A trim passes only when the simulator's explicit convergence flag is true **and** force/moment/derivative residuals, control positions, actuator limits and attitude are inside declared bounds.
- Capture residuals and solver diagnostics for failed trim. Never proceed to label a failed-trim state as a normal hands-off stability pass.
- Evaluate longitudinal, lateral-directional and coupled modes: static stability, damping, natural frequency, phugoid/short-period, dutch roll, spiral and roll subsidence where the model supports them.
- Disturb with reproducible elevator/aileron/rudder/pitch/yaw/roll inputs and gusts. Test both signs and multiple amplitudes, near boundaries as well as nominal conditions.
- Test control reversals, saturations, rate limits, trim runaway, jammed controls, failed sensors and flight-control law transitions where implemented.
- A bounded 30-second attitude drift check does not replace modal analysis or envelope coverage.

### 3.5 Manoeuvres, stalls and recovery
- Control-surface direction, travel, rate, authority and mixing under each configuration.
- Stall onset/recovery clean and in every supported flap/gear/power state; speed, alpha, load factor, sink, wing drop and recovery altitude.
- Spin/incipient spin only where the model and flight-control system claim a meaningful representation.
- Steep turns, climbs, descents, acceleration/deceleration, sideslip, cross-controlled conditions and abrupt control input.
- Structural limits and buffet/thermal constraints must be represented where claimed; absent limit models must be explicit gaps.
- FBW envelope protections require boundary and failure tests, including sensor disagreement, invalid AoA, actuator saturation and degraded/reversion modes.

### 3.6 Takeoff, landing and ground operation
- All weights/CG/configurations and runway surfaces claimed; head/cross/tailwind corners, density altitude, slope and friction.
- Brake release/acceleration, directional control, rotation initiation and achieved pitch rate, liftoff IAS, runway distance, obstacle clearance, climb gradient and gear-retraction logic.
- Rejected takeoff, engine failure before/after decision speed, brake overheat/fade and asymmetric thrust when supported.
- Approach speed, configuration, glide path, flare, touchdown rate, float, landing distance, braking and go-around.
- Surface/prop/wing/tail strikes must be swept geometrically and checked dynamically; ground contact points and load paths must be credible enough for the claimed purpose.
- Carrier operations require relative ship/aircraft kinematics, actual hook geometry, hook-down state, wire collision/capture event, wire payout/tension/absorbed energy, engagement speed/load limits, stopping distance and bolter. Weight-on-wheels alone is not a wire-capture event.
- Catapult tests must verify launch-bar engagement, holdback, stroke, shuttle/aircraft relative velocity, acceleration/G limits, deck-edge condition, lift-off state and safe climb-out. A scripted impulse alone is not a complete catapult test.

### 3.7 Propulsion, fuel and energy
- Starting, ignition, spool-up/down, throttle response, steady thrust/power, fuel flow, TSFC/BSFC, altitude/Mach lapse and mode transitions.
- Engine count, failed engine, asymmetric thrust, windmilling/feathering, relight and surge/stall only where modelled.
- Thermal limits, compressor/turbine speeds and afterburner/light-off transients when applicable.
- Electric aircraft: voltage/current/power, SOC, energy integration, thermal limits, motor failures, propeller efficiency, reserve, climb and repeated power demand. A continuously replenished dummy tank is not an energy model.
- Verify mass/energy conservation and integrated fuel/SOC depletion against power draw.

### 3.8 Systems and automation
- Electrical buses, batteries, alternators/generators, hydraulic, fuel, pressurization, ECS, anti-ice, oxygen, fire protection, landing gear, brakes, radios, transponder and nav sources as applicable.
- Normal, degraded, failed, reset and recovery paths for every implemented system.
- Autopilot/flight director modes: capture, tracking, transitions, mode annunciation, disconnect, sensor failures, servo saturation and go-around.
- Failure injection must test both the initiating fault and resulting crew indication/alert/action path.

## 4. Cockpit, avionics and trainer envelope

Every display must be validated as a complete chain: source property -> adapter -> units/transform -> display model -> rendered canvas -> pilot-visible indication -> user interaction.

Test:
- Every page, indication, label, annunciation, softkey/touch/knob/action and mode transition.
- Cold/hot start, pause/resume, simulator reset, reload, avionics power-off/on, low-voltage, brownout and restoration.
- Nil/missing, stale, frozen, invalid, out-of-range and contradictory sensor values.
- Independent source identity for each engine, bus and sensor; no accidental duplication of left/right or main/essential values.
- Heading/track/course, airspeed types, altitude references, wind direction conventions, units and sign conventions.
- PFD attitude scale, horizon response, slip/skid, flight-path vector, AoA, g, tapes, bug/limit and failure flags.
- Map/TSD position, projection, range scaling, orientation, route sequencing, track identity, traffic age and collision/relative-motion correctness.
- EIS values, limits, normalization, engine count, warnings, start/shutdown sequencing and display-page consistency.
- HUD/HMD/XVS boresight, FOV, eye/head reference, latency, symbol registration, image/data mismatch, loss/failure and reversion.
- MFD/FMS route-edit round-trip, procedure/page state, checklist operation, timer, nearest data, invalid navdata and stale route state.
- Brightness, day/night, contrast, color independence, text sizing, pixel density, mipmapping, parallax, reflections, bezel clipping, seat/pilot-eye sightlines and head movement.
- Supported resolutions/aspect ratios and multi-monitor layout.
- Update-rate and end-to-end latency measurement, not just timer configuration.
- CPU/GPU/RAM/VRAM/frame-time impact with all displays, traffic, scenery and sound active; measure on target hardware.
- Trainer mode isolation, deterministic replay, event timestamps, score calculation, fault-injection reversibility and session cleanup.

Static images are layout evidence only. A displayed `status=ok` flag is not proof every source field is correct.

## 5. Wildlife and biological-flight validation

- Separate morphology observations, kinematic measurements, aerodynamic model outputs and comparative proxies.
- Validate units, sex/species/sample size, body/wing mass, area, span, chord, aspect ratio and scaling assumptions.
- Sweep Reynolds number, advance ratio, frequency, stroke amplitude, stroke plane, wing pitch, phase lag, hinge freedom and flexibility where represented.
- Compare per-wing forces/moments and integrated body forces/moments against published data; do not treat a CFD lookup as an unsteady solver.
- Test cycle-to-cycle periodicity, wake/wing interaction, energy accounting, turning, climb, descent, stall/failed stroke, takeoff/landing and gust response as capabilities are implemented.
- Exercise population sizes, clustered and uniform spatial distributions, cell-boundary crossings, high-density worst cases, spawn/despawn, timestep spikes and deterministic replay.
- Energy depletion must transition to an explicit behavior (glide, land, perch, recover or die according to species model); an exhausted agent must not freeze invisibly in mid-air.
- Test ecological activity against local time/solar elevation/season/weather/prey distributions with sources and uncertainty visible.
- Do not claim a flyable bird/insect model until six-degree-of-freedom forces, moments, mass/inertia, wing-state dynamics and validated control/behavior are coupled.

## 6. Numerical robustness and software quality

- Unit tests and analytical tests for core equations; dimensional consistency and sign conventions.
- Grid/boundary tests and convergence studies for time step, integration method, mesh/resolution and interpolation.
- Deterministic seeded replay and cross-run variance measurement.
- Property-based/randomized testing around thresholds, with minimized reproducer for every failure.
- Fuzz invalid properties, malformed XML, missing assets, partial downloads and corrupted state where applicable.
- Race/lock/recovery, interrupted write/install, rollback, stale cache and disk-full scenarios for tooling.
- Resource tests under stress and long-duration soak runs; memory growth, handle leaks, timers and background processes.
- Preserve failed artifacts and logs. A test runner returning zero without recording its actual executed assertions is unacceptable.

## 7. Coverage model and release decision

Maintain a requirements-to-tests matrix with one row per capability and one column per evidence layer:
- Static/source verified
- Unit/analytical verified
- Subsystem verified
- Integrated FlightGear verified
- Stress/soak verified
- Target-hardware verified
- Reference-data validated

A subsystem's release status is the weakest mandatory evidence layer for its claimed capability. "Not modelled" is an acceptable documented status; it is not a pass. A system may be **usable for visual familiarization** while not validated for procedural training or performance prediction—those are different capability claims.

Before a release:
1. All critical requirements have at least one positive and one negative/failure-path test.
2. All declared envelope corners and transitions have passed or are explicitly excluded from the claimed envelope.
3. No unresolved critical numerical, trim, source-data, display-integrity or safety annunciation failures remain.
4. Regression suite passes on the release commit and artifacts are attached.
5. Target hardware/runtime evidence is current and names the hardware/build.
6. Known limitations and evidence gaps are visible in the release notes.

## 8. Immediate application to current work

### F-22
- Current hosted suite showed a high-q trim failure at 3,000 ft / Mach 1.15. Solver diagnostics reported failed alpha, throttle/longitudinal acceleration and pitch-trim residuals.
- Changing trim throttle from 1.0 to 0.97 did not fix the condition in the subsequent run. A follow-up attempt to hold 0.75 after spool-up is a diagnostic hypothesis only; it requires a fresh complete regression before any claim of improvement.
- Keep the failed trim visible. Sweep nearby altitude/Mach points and inspect alpha/throttle/pitch-trim residuals, control positions, available thrust and engine spool state. Do not delete the point, force the trim flag or allow the failed state to count as stable.

### Next-generation fleet
- Replace peak-Mach-only reporting with separately defined acceleration transient and stabilized speed tests.
- Trim must be valid before any test that relies on trimmed initial conditions.
- Rework takeoff acceptance around sourced rotation/liftoff bands, runway distance and climb/obstacle criteria.
- Carrier trap acceptance must require actual geometric hook/wire capture and energy-limited arresting behavior.
- A run with an unexplained failure is FAIL, not a partial pass hidden in a total count.

### Panel Studio and cockpit
- Apply Section 4 to FG1000, the custom next-gen Canvas suite, analog standby instruments, HUD/HMD/XVS, EIS, nav/TSD, systems pages and operator stations.
- Each cockpit display must ship with a matching trainer and deterministic fixture where the display is trainable.
- The Panel Studio import contract is specified in `PANEL-STUDIO-UNIVERSAL-COCKPIT-SPEC.md`.

### Wildlife
- Apply Section 5 before calling any species flyable. Visual ambient agents, prescribed wingbeat animation, semi-empirical aerodynamics and coupled 6-DOF flight are separate milestones.
