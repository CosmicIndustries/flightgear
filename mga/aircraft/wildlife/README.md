# Biological Flight Models

**Project:** Cosmic Wildlife Fleet  
**Subsystem:** `aircraft/wildlife/`  
**Purpose:** Research-backed biological flight, morphology, behavior and ecological modeling for FlightGear  
**Status:** Research and reference-model stage; not a validated general-purpose biological flight simulator

## Overview

The biological flight work models living flyers as distinct physical and behavioral systems. Birds, insects and bats share the problem of producing and controlling aerodynamic forces, but they do not share one interchangeable wing, actuator, sensory or locomotion model.

The project therefore uses a comparative framework rather than treating one species as the universal template. Each species profile records what is measured, what is inferred, what comes from a published computational model, and what remains unknown. The same standard applies to every taxon.

The objective is not to prove that biological flight is inherently superior to engineered flight, nor to force every animal into conventional fixed-wing aircraft assumptions. It is to represent the mechanisms supported by evidence at a level of fidelity appropriate to the available data and the intended simulation.

## Modeling principles

1. **Species before archetypes.** A bird, dragonfly, bat, bee and mosquito do not inherit one generic flight envelope. Shared abstractions are allowed only where their assumptions are explicit.
2. **Evidence before parameterization.** Every physical parameter should carry units, provenance, measurement conditions, sample size where available, and limitations.
3. **Observation and model output stay distinct.** A measured value, a derived quantity, a CFD input, a CFD result and an engineering estimate are different evidence classes.
4. **Uncertainty is data.** Missing values remain unset. A nearby species, a broad taxonomic average or a plausible-looking value is not a substitute for a missing measurement.
5. **Fidelity is modular.** Kinematics, aerodynamics, body dynamics, sensory behavior, ecology and rendering can be developed and validated separately before integration.
6. **No hidden promotion of fidelity.** A visual animation is not a flight model; a kinematic model is not an aerodynamic model; a unit test is not experimental validation; and a standalone solver is not a FlightGear runtime test.
7. **Comparisons are conditional.** Performance depends on body size, morphology, Reynolds number, flight mode, environment, age, sex, condition and the measurement method. Cross-species comparisons must state the relevant conditions.

## Biological flight as a coupled system

A complete biological flight model may include the following interacting layers:

| Layer | Main state or inputs | Outputs | Current project status |
|---|---|---|---|
| Morphology | Body mass, wing area, span, chord distribution, aspect ratio, joints and surfaces | Geometry, inertia and loading | Partial source-backed profiles |
| Wing/body kinematics | Stroke frequency, phase, stroke plane, pitch, body pose | Time-varying wing and body configuration | Dragonfly reference kinematics; limited elsewhere |
| Structural mechanics | Stiffness, damping, mass distribution, hinge and joint constraints | Bending, twist, camber and deformation | Not yet coupled |
| Aerodynamics | Local relative flow, wing geometry and motion, air density and viscosity | Lift, drag, thrust, moments and wake | Published CFD lookup and kinematic inputs; no integrated time-domain solver |
| Rigid-body dynamics | Mass, inertia, gravity, aerodynamic and actuator loads | Position, attitude, velocity and angular rates | Not yet a species-level six-degree-of-freedom FDM |
| Actuation / physiology | Muscle or indirect flight-muscle actuation, power limits and fatigue | Wing motion and energy demand | Not implemented as a physiological model |
| Control and sensing | Vision, mechanosensation, vestibular/proprioceptive cues, delays and noise | Stabilization, steering and target selection | Behavioral primitives only |
| Ecology | Prey, predators, flock/colony structure, habitat and time | Activity, interactions and population state | Offline primitives and documented architecture |
| Rendering | Geometry, animation, LOD and visibility | Visual representation | Architecture only; runtime integration pending |

These layers should not be collapsed into one opaque parameter set. For example, a wingbeat frequency is a kinematic observation; it does not by itself specify the force, power, stability or maneuver envelope.

## Model classes and evidence labels

Use the following labels in code, profile data, documentation and test output.

| Label | Meaning | Appropriate use |
|---|---|---|
| **Measured** | Direct observation or experimental measurement | Parameter with its sample, condition and uncertainty |
| **Derived** | Arithmetic transformation of measured data | SI conversion, aspect ratio or loading calculation with formula |
| **Published model input** | Parameter prescribed by a published simulation | Reproduce that model configuration; do not call it a measurement |
| **Published model output** | Result calculated by a published model | Comparison target with the model's assumptions retained |
| **Comparative proxy** | Data from a related but distinct species or condition | Context only; never silently assign to the target species |
| **Engineering estimate** | Chosen approximation without direct biological measurement | Clearly marked sensitivity studies and provisional visualization |
| **Unknown** | No defensible value established | Keep null/unset; do not fill by intuition |

A model may contain several evidence classes at once. The profile should preserve the class at the individual dataset or field level rather than assigning one confidence label to the entire species.

## Current reference species

### House sparrow — *Passer domesticus*

**Role in the project:** A small passerine bird reference for avian morphology, takeoff behavior and eventual flapping-flight development.

Current profile data include:
- A published takeoff-trial sample mean body mass of 24.6 g (SD 2.1 g; n=84).
- A takeoff wingbeat-frequency estimate of 22.4 Hz (SE 0.26 Hz; 95% CI 21.9–22.9 Hz; frequency subset n=82).
- Takeoff velocities reported for separate experimental groups. These are takeoff observations, not cruise or maximum airspeed.
- Historical morphology values reproduced in a NASA technical publication and attributed there to Savile (1957).

**Limits:** No empirical cruise/max-speed envelope, stall polar, acceleration limit, maximum turn rate or flight-power envelope has been established in the current profile. The takeoff frequency must not be reused as a universal cruise frequency. The historical morphology table is secondary reproduction and should be checked against its original source before calibration.

### Common hawker dragonfly — *Aeshna juncea*

**Role in the project:** A four-wing insect reference with published hovering kinematics, sex-separated morphology and forward-flight CFD cases.

Current profile data include:
- Norberg's published hovering kinematics, including a 36 Hz wingbeat input, stroke-plane and phase information.
- Sex-separated adult morphology from Grabow and Rüppell (1995): male sample n=10 and female sample n=8.
- Sun and Lan (2004) published hovering-model parameters and output.
- Wang and Sun (2005) forward-flight CFD cases, including four forewing/hindwing phase relationships and six advance-ratio cases.
- A prescribed pitch-reversal profile based on Wang and Sun's Eq. (7), with the physical chord-pitch convention explicitly distinguished from the acute geometric angle of attack.

**Limits:** The 0–3.08 m/s interval in Wang and Sun is the CFD model's prescribed incoming-flow grid, not an observed species speed envelope. The 37 W/kg value is a computational hovering-power result, not a directly measured metabolic power. The model's body-drag coefficient uses *Sympetrum sanguineum* data because target-species body-drag data were unavailable. No direct empirical cruise/max-speed, acceleration, turn-rate or maneuver envelope is established.

### Comparative dragonfly record — *Aeshna cyanea*

A rapid straight-flight record for *Aeshna cyanea* is retained as a distinct congener comparison. Its reported speed lower bound (>10 m/s), pooled wingbeat-frequency range and maneuver context must not be copied into the *A. juncea* profile. It is a comparative record, not a substitute envelope.

## Aerodynamic framework

Biological flapping flight operates across a wide range of Reynolds numbers and wing/body scales. A fixed-wing, steady-flow polar can be useful for limited approximations, but it cannot represent all of the relevant unsteady mechanisms.

The model-selection framework should consider, where data permit:

- Reynolds number, using a clearly stated characteristic chord and local relative velocity.
- Advance ratio and stroke kinematics.
- Leading-edge vortex formation and persistence.
- Wake capture and wing–wake interaction.
- Rotational circulation and added-mass effects.
- Forewing/hindwing interaction in insects with two wing pairs.
- Flexible-wing deformation, including bending, twist and camber.
- Body/wing interference and body drag.
- Environmental turbulence, gusts and proximity to surfaces.

No single method is appropriate for every fidelity tier:

| Method | Strength | Limitation |
|---|---|---|
| Prescribed kinematics | Fast, deterministic, suitable for animation and geometry checks | Does not predict forces or stability |
| Quasi-steady / blade-element | Lower computational cost; useful for bounded analytical studies | Depends on assumptions and calibration; can miss important wake/unsteady effects |
| Semi-empirical unsteady model | Can capture selected maneuvering and force-production effects | Validity depends on species and validation dataset |
| Vortex / wake method | Resolves selected vortex mechanisms at lower cost than full CFD | Requires careful model closure and validation |
| Moving-grid Navier–Stokes CFD | High-detail flow and force analysis | Computationally expensive; sensitive to mesh, time step, boundary conditions and structural assumptions |
| Coupled fluid–structure / neuromechanical model | Can represent wing deformation and actuation coupling | Requires extensive geometry, material, actuator and validation data |

These are complementary methods, not a universal ranking. The appropriate choice depends on the question being asked and the evidence available.

## Behavior and ecology

The offline ecology module contains general game-theory and interaction primitives. They are not a validated animal cognition model and are not yet connected to a live FlightGear population manager.

Behavioral models should represent observable decision processes at the level supported by evidence:
- Flocking and local-neighbor interactions.
- Foraging and prey search.
- Predator avoidance and pursuit.
- Perching, roosting and rest.
- Territorial or reproductive interactions where supported by species-specific observations.
- Activity changes with solar elevation, season, temperature, wind, precipitation, habitat and prey availability.

Do not assume that all species share one activity clock or sensory range. Dusk activity is an environmental and species-specific behavior, not a global switch. Insect emergence, dragonfly foraging, bird feeding and bat emergence should be represented as overlapping distributions with local variation, not a fixed synchronized script.

## Current implementation inventory

| Component | Current function | Boundary |
|---|---|---|
| `species-profiles.json` | Unit-aware, source-backed species datasets and explicit missing fields | Only two target species currently have structured profiles |
| `comparative-flight-data.json` | Keeps related-species records separate from target profiles | Comparative values are not target-species limits |
| `odonate_morphology.py` | Loads and converts sex-separated dragonfly morphology | Morphology is not a flight envelope |
| `dragonfly_cfd_lookup.py` | Represents published Wang–Sun CFD balance cases and pitch-flip inputs | CFD cases are not a time-domain aerodynamic solver |
| `wingbeat.py` | Four-wing translational kinematics | Reduced-order kinematics, not force prediction |
| `wing_pitch.py` | Dragonfly pitch-flip kinematic schedule | Prescribed pitch; no passive hinge dynamics or aerodynamic moment |
| `dragonfly_kinematics.py` | Composes translation and pitch states into a four-wing frame | Kinematic output only |\n| `flapping_aero.py` | Explicit-input quasi-steady blade-element loads; couples local wing translation/pitch rates and body flow to instantaneous force and moment estimates | Engineering baseline only; section geometry and coefficients are not calibrated for *A. juncea*; no LEV, wake capture, added mass, wing-wing interaction or FSI |
| `ambient.py` | Bounded steering, local-neighbor queries and ambient agent state updates | Not a rigid-body flight dynamics model |
| `ecology.py` | Offline behavioral/game-theory primitives | Not integrated into a live wildlife manager |
| `impact.py` | Standalone swept-sphere collision and point-impact mechanics | Not connected to FlightGear damage or aircraft systems |

## Validation plan

Validation should proceed in layers and retain the evidence level in every report.

1. **Data integrity:** schema, units, finite values, provenance, sample sizes, uncertainty and explicit nulls.
2. **Geometry:** compare reconstructed body and wing geometry with source measurements; report deviations by sex/age where applicable.
3. **Kinematics:** compare stroke frequency, phase, amplitude, pitch and body motion against the exact flight condition in the source.
4. **Structural response:** validate wing bending, twist and camber against measured deformation before using flexible-wing outputs.
5. **Aerodynamics:** compare instantaneous and cycle-averaged forces, moments, wake features and power against independent experiments.
6. **Rigid-body dynamics:** validate hover, trim, forward flight, transition and maneuvers against species-specific observations.
7. **Behavior:** validate distributions and transition rates against field observations rather than judging by visual plausibility alone.
8. **Ecology:** test population and predator–prey responses across habitat, season and weather; avoid hard-coded synchronized outcomes.
9. **Runtime:** profile deterministic update cost, population scaling, rendering and memory on target hardware.
10. **FlightGear integration:** verify coordinate frames, time stepping, collision interaction, AI traffic coexistence and reproducible scenarios.

A test should say exactly which layer it validates. A passing unit test cannot establish biological accuracy by itself.

## Research references

The following works provide a cross-taxon foundation. They are background references, not universal parameter sources for every species.

- Liu, H., Wang, S. and Liu, T. (2024). “Vortices and Forces in Biological Flight: Insects, Birds, and Bats.” *Annual Review of Fluid Mechanics* 56, 147–170. https://doi.org/10.1146/annurev-fluid-120821-032304
- Shyy, W. et al. (2016). “Flapping wing aerodynamics: from insects to vertebrates.” *Journal of Experimental Biology* 219, 920–932. https://doi.org/10.1242/jeb.042317
- Colognesi, V., Ronsse, R. and Chatelain, P. (2021). “Model coupling biomechanics and fluid dynamics for the simulation of controlled flapping flight.” *Bioinspiration & Biomimetics* 16, 026023. https://doi.org/10.1088/1748-3190/abdd9c
- Liu, H. (2009). “Integrated modeling of insect flight: From morphology, kinematics to aerodynamics.” *Journal of Computational Physics* 228, 439–459. https://doi.org/10.1016/j.jcp.2008.09.020
- Wootton, R. J. (2020). “The Geometry and Mechanics of Insect Wing Deformations in Flight: A Modelling Approach.” *Insects* 11(7), 446. https://doi.org/10.3390/insects11070446
- Walker, S. M. and Taylor, G. K. (2021). “A semi-empirical model of the aerodynamics of manoeuvring insect flight.” *Journal of the Royal Society Interface* 18, 20210103. https://doi.org/10.1098/rsif.2021.0103
- Altshuler, D. L. et al. (2015). “The biophysics of bird flight: functional relationships integrate aerodynamics, morphology, kinematics, muscles, and sensors.” *Canadian Journal of Zoology*. https://doi.org/10.1139/cjz-2015-0103

## Rebuild and test

The biological reference models are Python modules with focused unit tests. Run the tests from the repository root:

```bash
python3 -m unittest discover -s aircraft/wildlife -p 'test_*.py' -v
```

This validates software behavior and internal consistency only. It does not establish experimental accuracy or FlightGear/ROCK 5B+ runtime performance.

## Known gaps

- No integrated biological six-degree-of-freedom flight model is currently established for the target species.
- No species-specific measured flight envelope is currently established for the house sparrow or *Aeshna juncea* in the profile registry.
- Dragonfly translation and pitch schedules are kinematic; wing structure, hinge dynamics, unsteady forces and moments remain uncoupled.
- Ambient steering is a bounded kinematic approximation, not a lift/drag/bank/stall-constrained flight model.
- Energy use is not yet a species-calibrated physiological model.
- Ecology primitives and dusk/dawn food-web architecture are not yet wired into FlightGear.
- Rendering, LOD, population budgets and target-board performance require runtime validation.
- The current reference species set is intentionally small and should expand only with usable source data and clearly defined validation targets.

## Interpretation

This subsystem is a comparative research and simulation framework under development. Its present strengths are source traceability, explicit uncertainty, modular reference calculations and testable software components. Its current limits are incomplete species coverage, incomplete physical coupling and lack of end-to-end runtime validation. Both statements should remain visible as the project evolves.


## Runtime population safety and energy lifecycle (Dec 13 2026)

The ambient-agent update now has explicit hard work ceilings via `PopulationBudget`:
- Maximum agents per population frame.
- Maximum occupied spatial-hash cells.
- Maximum grid cells visited by any neighbor query.
- Maximum candidate agent visits per query.

Exceeding a ceiling raises `PopulationBudgetExceeded` and fails the frame closed; it does not silently truncate neighbors and bias steering. The default ceilings (512 agents, 512 occupied cells, 27 query cells and 96 candidate visits) are conservative software guardrails, **not** ROCK 5B+ frame-time measurements or a validated optimum. Target-board profiling is still required before setting production budgets or adding near/mid/far update cadence.

Agent energy now has an explicit `powered` / `depleted` / `inactive` state. When an agent exhausts its modeled energy, it is removed from the active population and its velocity is cleared; it no longer remains active and visibly frozen. This is a lifecycle safety transition, not a biological recovery model. A species-calibrated glide, landing/perching and rest/relaunch cycle still requires measured glide/sink, energy and recovery parameters; none are invented here.


## Initial kinematics-to-load coupling (Dec 13 2026)

`flapping_aero.py` now provides a deliberately limited quasi-steady blade-element baseline. It consumes the composed wing-translation and pitch states (angles and rates), explicit hinge/axis geometry, spanwise section geometry, body translational/angular velocity, wind and air density. For each section it calculates local relative velocity, angle of attack, bounded lift coefficient, drag coefficient, dynamic pressure, force, pitching moment and moment arm. It returns per-section, per-wing and total body-axis force/moment estimates, plus a signed aerodynamic power diagnostic.

The module has no default species section map or aerodynamic coefficient set. Its unit tests use explicitly synthetic section coefficients to validate the implementation and the adapter from the published dragonfly kinematic schedule. The test results do **not** validate those synthetic coefficients as *A. juncea* biology.

This is a first coupling step, not the final biological model. It omits leading-edge-vortex growth/decay, wake capture, rotational circulation, added mass, forewing/hindwing aerodynamic interference, passive hinge response, structural flexibility and fluid-structure interaction. The published Wang–Sun values in `dragonfly_force_scale.py` are mean CFD balance coefficients; they are not time-resolved section coefficients and must not be copied into the per-section model as though they were.


## Reproducible constrained-host population benchmark

Run from the repository root:

```bash
python3 aircraft/wildlife/bench_population.py \
  --counts 16,32,64,128,256,512 \
  --patterns uniform,clustered,sparse \
  --repeats 10 --warmup 2 \
  --output /tmp/wildlife-bench.json
```

The JSON records host metadata, population distribution, occupied cells, budget-exceeded outcomes and per-frame p50/p95/max timing. It is deterministic by default (seed `20261213`) and accepts explicit budget overrides for controlled experiments. Its evidence scope is **the Python ambient kernel only**; it does not measure FlightGear rendering, JSBSim, GPU, weather, cockpit, audio or thermal throttling. Run the same command on the ROCK 5B+ and a workstation to compare the bounded kernel, then separately profile the whole simulator.


## First 3D wildlife mesh set

Native FlightGear/AC3D model assets now live under `aircraft/wildlife/models/`:

| Species | Mesh | FlightGear model XML | Articulation |
|---|---|---|---|
| House sparrow (*Passer domesticus*) | `models/house-sparrow/house-sparrow.ac` | `models/house-sparrow/house-sparrow.xml` | Left/right feathered wings and wing-pitch groups |
| Common hawker dragonfly (*Aeshna juncea*) | `models/aeshna-juncea/aeshna-juncea.ac` | `models/aeshna-juncea/aeshna-juncea.xml` | Four distinct fore/hind, left/right membrane-and-vein wing groups |
| European starling (*Sturnus vulgaris*) | `models/european-starling/european-starling.ac` | `models/european-starling/european-starling.xml` | Separate left/right wing-root and wing-pitch groups; tail and seasonal fleck geometry |
| Big brown bat (*Eptesicus fuscus*) | `models/big-brown-bat/big-brown-bat.ac` | `models/big-brown-bat/big-brown-bat.xml` | Separate articulated membrane wings with finger-like spar geometry |
| Noctuid moth (Noctuidae visual family prototype) | `models/noctuid-moth/noctuid-moth.ac` | `models/noctuid-moth/noctuid-moth.xml` | Four separately articulated fore/hind wings |

The house sparrow uses a 0.231 m wingspan from a secondary reproduction of a historical morphology table. The dragonfly uses published fore/hind wing lengths and mean chords as dimensional anchors. The starling, bat and moth dimensions are currently visual engineering scales only; they are not biological measurements. Body, head, feather, abdomen, membrane, antenna and detailed planform contours remain visual mesh proportions. See `models/model-manifest.json` for each asset's evidence class and limitations.

The starling and big brown bat are tagged as dusk/crepuscular insectivores, while the noctuid moth is a family-level dusk-prey visual prototype. Those tags describe the intended ecological scenario; they do not imply that the prey-search, flock-foraging, echolocation or insect-avoidance controllers are already integrated.

These are genuine 3D meshes, not camera-facing sprites. The default LOD contract is full mesh, simplified mesh, low-poly mesh and only then a far-field sprite when **both** the distance (at least 750 m) and projected size (at most 1.5 px) gates are met. Interactive, collision-relevant or trainer-relevant agents must remain geometry-based. Near/mid sprite selection is not permitted.

### Ocular and display calibration

`visual_profile.py` adds opt-in per-user visual calibration without storing or inferring diagnoses. Physical screen size/resolution/eye distance determine monitor FOV and pixels per degree; the user eye-point offset and IPD tune cockpit POV/stereo; explicitly entered acuity/contrast values can adjust visual detail retention by illumination and eccentricity. Low-light acuity is used only when explicitly calibrated by the user. It is not inferred from astigmatism or any other diagnosis.

The model validation suite checks AC3D structure, vertex indices, materials, object names and XML animation targets. It does not yet prove the models render in FlightGear or that their animation properties are published at runtime.
