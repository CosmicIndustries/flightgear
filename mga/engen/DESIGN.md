# EnGen and SimGine design

Copied from the "EnGen and SimGine design" document on 2026-12-12. The two diagrams (architecture, roadmap) live in that document and are described in words here.

## Goal and what exists

Two linked tools: a **SimGine** that models a piston powerplant and its systems well enough to drive FlightGear and an in-sim tablet, and an **EnGen** that turns SimGine's cylinder events into engine sound and evolves engine designs toward a target sound or performance. Real aircraft files stay unchanged; the e-turbo is a hypothetical variant, and every piece is tested before anything is pushed.

| Piece | Status | Evidence |
|---|---|---|
| Audio analyzer | Built, tested | Recovered a synthetic 2250 rpm engine to 0.0007% and its uneven cylinders to within 0.04 |
| EnGen prototype | Built, tested | Rendered genome re-analyzes to the same RPM and harmonics; firing frequency tracks a 1800 to 2400 rpm ramp |
| SimGine | Design only | This document |
| FlightGear hook and tablet | Not started | Nothing has run in FlightGear yet |

On the real cruise recording (Cessna 172S, IO-360, labelled 2250 rpm) the analyzer found 2248.5 rpm and four unequal firing slots (1.04, 1.09, 1.00, 0.86). Sixteen cycle harmonics reproduce the averaged 720 degree cycle almost exactly; eight lose detail on the pulse shoulders. The idle clip locks only weakly (about 1290 rpm, 25% periodic) and the start clip does not lock, because its RPM changes throughout.

## Architecture

SimGine is the hub: it feeds EnGen with cylinder pulses and the tablet with engine properties, while recordings and the evolution loop sit on either side of it.

Diagram (8 parts, 2 built), in words: top row, recordings become a genome that drives EnGen. Below it, SimGine, still design only, and the loop that tunes it.

| Interface | From to | Content |
|---|---|---|
| Genome JSON | Analyzer to EnGen | Cycle harmonics 1 to 64 (amplitude, phase), cylinder count, reference RPM, RPM drift |
| Cylinder pulses | SimGine to EnGen | Per-cylinder crank angle and strength, RPM, manifold pressure |
| Engine properties | SimGine to FlightGear | RPM, manifold pressure, fuel flow, EGT and head temperatures, oil, bus load, turbo shaft speed |
| Settings | Loop to SimGine | Physical genes: exhaust, valve timing, turbo, e-turbo, prop |
| Score | SimGine and EnGen to loop | Sound distance and performance measures |

## SimGine: powerplant and systems physics

SimGine is a C core with three fidelity levels, each built and tested before the next, so the turbo-lag test does not wait for the sound work.

| Level | What it models | Outputs | Built for |
|---|---|---|---|
| 0 Mean-value | Throttle, manifold pressure, RPM, torque from tables; turbo shaft as a differential equation with wastegate; prop and governor | MAP, RPM, power, fuel flow, shaft speed | Throttle-step response, critical altitude, e-turbo A/B |
| 1 Cycle-resolved | Per-cylinder single-zone burn (Wiebe), valve events, crank inertia | RPM ripple, per-cylinder pulses, per-cylinder EGT | Excitation for EnGen, tablet cylinder view |
| 2 Exhaust acoustics | Lumped or one-dimensional exhaust pipes shared with EnGen | Pipe resonances from geometry | Replacing EnGen's fitted exhaust filter with physics |

The e-turbo is one extra term on the turbo shaft. Motor mode adds shaft power and removes lag; generator mode takes power off the shaft and feeds the aircraft bus, which SimGine limits by available bus capacity.

```
J * w * dw/dt = P_turb - P_comp + P_em
```

Systems modelled beside the engine, each as a small state with its own test: fuel flow and mixture, cylinder head and exhaust temperatures, oil temperature and pressure, and electrical bus load.

**FlightGear hook.** SimGine writes only the aircraft's own engine and system properties each frame, so the fix stays in the aircraft and not in the simulator's world. Whether the core runs as a library or a helper process is decided once the Rock 5B is reachable and the existing engine definitions can be inspected.

**Tablet.** A Canvas page that only reads properties: RPM, manifold pressure, fuel flow, per-cylinder EGT and head temperature, oil, bus load, and turbo shaft speed.

## EnGen: genome sound generator

EnGen v0 is built and passes its tests. It sums the harmonics of the 720 degree crank cycle, with the phase following an RPM curve, so the engine's tone, firing pattern and unevenness come out of a few dozen numbers.

```
y(t) = sum_{k=1..K} A_k(rpm(t)) * cos(2*pi*k*phi(t) + theta_k),    phi(t) = integral of rpm/120 dt
```

The genome is the analyzer's JSON: the reference RPM, the cylinder count, and amplitude and phase for harmonics 1 to 64. Harmonics that are multiples of the cylinder count are the firing harmonics; the others carry cylinder-to-cylinder unevenness. Sixteen harmonics are the working size, since on the cruise clip they reproduce the averaged cycle almost exactly and eight lose the pulse shoulders.

**RPM scaling.** Exhaust resonances sit at fixed frequencies in Hz, so EnGen keeps one amplitude-versus-Hz envelope for firing harmonics and one for the rest, and re-reads them at the new harmonic frequencies. Phases are kept, and an overall level exponent is held at zero until recordings calibrate it.

**Tests that pass** (cruise genome, 2248.5 rpm):

- Closure: rendering the genome and re-analyzing it returns the RPM to 0.0002%, harmonics within 1.5%, and the four slot amplitudes within 0.002.
- Ramp: across 1800 to 2400 rpm the firing frequency follows RPM within 0.16 Hz.

**What these tests do not show.** Closure is circular: it proves the pipeline is consistent, not that the result sounds like the aircraft. The ramp checks frequency tracking only. How amplitude and phase change with RPM and load has no ground truth until multi-RPM recordings exist. About 14% of the cruise clip's energy is not periodic with the engine cycle (wind, noise, the propeller) and is not modelled yet, and the 2-blade propeller's blade-pass frequency lands on the same 75 Hz as the firing frequency at 2250 rpm.

**Next.** Split the model into excitation (SimGine's per-cylinder pulses) through an exhaust filter fitted from recordings, so SimGine drives the sound directly. Cost on the Rock 5B is unmeasured.

## Evolution loop: design toward a target

The loop mutates SimGine's physical settings, runs SimGine and EnGen on each candidate, scores the result against a target sound and target performance, and keeps the best. It is not built yet; it needs SimGine level 1 first.

- **Genes.** Physical settings such as exhaust pipe length and diameter, valve timing, turbo size, wastegate setpoint, e-turbo motor power and prop pitch. The sound genome is not evolved directly; it falls out of the physics.
- **Fitness.** A weighted sum of two parts. Sound: distance between the candidate's 16 harmonic amplitudes and a target genome, which costs a few dozen numbers per candidate and needs no audio render. Performance: power at altitude, throttle response time, fuel flow.
- **Hard limits.** Candidates that break cylinder head temperature, manifold pressure or RPM limits are rejected, not penalized.
- **Search.** A simple (1+lambda) evolution strategy with an adaptive step to start. A trade-off front between sound and performance (NSGA-II) is added only if a single weighted score proves too blunt.

**Test before use.** Plant a known answer: generate a target from chosen settings, start the loop from random settings, and require it to recover them. This is the loop's equivalent of the analyzer's ground-truth test.

**Guardrail.** Evolved designs are hypothetical variants. The real aircraft files stay unchanged, and a result is checked against the POH limits before anyone treats it as a design.

## Validation and data to collect

Every piece gets a test with a known answer before it is used, and nothing is pushed untested.

| Check | Method | Status |
|---|---|---|
| Analyzer recovers RPM and cylinder pattern | Synthetic engine with known RPM and uneven cylinders | Passed |
| EnGen reproduces its genome and tracks RPM | Render, re-analyze, compare; 1800 to 2400 rpm ramp | Passed |
| SimGine level 0 power | Steady-state power against the POH tables for each fleet engine | Planned |
| Turbo lag and e-turbo | Throttle step on the baseline, then with the motor; critical altitude | Planned |
| SimGine energy balance | Fuel energy equals shaft work plus heat plus exhaust, within a stated tolerance | Planned |
| Evolution loop | Recover planted settings from random starts | Planned |
| Sound against the real aircraft | Compare EnGen output with run-up recordings at several RPM values | Needs recordings |

**Recordings that would close the biggest gap.** The current clips are 128 kbps previews with one known RPM. With the school's permission, record each fleet aircraft during run-up in lossless WAV or FLAC at several steady RPM settings, about 20 seconds each, and photograph the RPM and manifold pressure gauges at every step. Note the microphone position and distance, and the cylinder count and propeller blade count of each aircraft.

## Milestones and open questions

Five phases in build order; phase 1 is done, and phases 2, 4 and 5 can run without the Rock 5B. (The roadmap diagram, 5 phases with 5 gates, is in the original document.)

**Open questions**

- Hook style: run SimGine as a library or a helper process? Decide once the board is reachable and the existing engine definitions can be inspected.
- Test aircraft: as last noted, only the R44 and R22 were installed on the board, so the Seneca II or PA-28 would need installing before the in-sim turbo test. The SimGine-only test does not need them.
- Audio: FlightGear sound on the board was silent when last checked, so EnGen's output cannot be judged in the sim until that is fixed.
- Genome order: 16 harmonics fit the cruise clip; confirm on more clips before making it the default.
- Idle and start clips: the Piper's cylinder count is assumed to be 4 and the start clip needs an RPM tracker, so neither is a trusted genome yet.
- The in-game MSFS tablet mod remembered from earlier is still unidentified; if its name turns up, its fields can be compared with the tablet list.

## Later: sound as a diagnostic

The analyzer's method, fit a model of the healthy sound and flag where the real one deviates, extends beyond engine sound. It is outside the five phases above and starts only after phase 4.

| Target | What is listened to | Status and limit |
|---|---|---|
| Engine health | Per-cylinder firing slots; a slot drifting from its own baseline | The slots are already measured (cruise clip: 1.04, 1.09, 1.00, 0.86). Whether that spread is normal is unknown until healthy baselines exist |
| Airframe and structures | Acoustic emission and guided-wave sensors on the structure | Established inspection techniques, stated here from general knowledge and not sourced |
| Human body | Surface motion such as heartbeat and breathing, by radar or laser | Airborne sound cannot reach inside the body: about 99.9% reflects off skin. Medical device territory that needs clinical validation, so it comes last |

Order: engines, then structures, then bodies. Gate for each: record a healthy baseline, plant a known fault, and detect it in a test before claiming anything.
