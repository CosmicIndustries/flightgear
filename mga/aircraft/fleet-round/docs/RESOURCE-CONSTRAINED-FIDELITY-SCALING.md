# Resource-constrained simulation and fidelity scaling contract

**Purpose:** make FlightGear/MGA useful on severely constrained hardware without changing the truth of the simulation. The ROCK 5B+ is the constrained development target, not a validated performance baseline yet: the remote device was offline during this audit. All numerical budgets must be measured on the actual board before being described as achieved.

## 1. Core invariant

**Reduce presentation cost before reducing simulation correctness.** The same aircraft configuration, flight model, control logic, instrument bindings, scenario state and trainer scoring rules must remain authoritative across hardware tiers.

A lower-end machine may render fewer distant objects or use lower-cost visual effects. It must not:
- Change a vehicle's mass, CG, aerodynamic coefficients, engine response or control authority to meet a frame-rate target.
- Substitute stale, guessed or proxy values for live cockpit measurements.
- Skip a trainer event or alter scoring because a display was throttled.
- Teleport a flyable agent, skip collision-critical motion or silently change its energy/flight state.
- Change a weather training scenario's reflectivity, range or position because the PPI renderer is degraded.

The graphics frame rate is not the physics time base. Rendering may run at variable cadence; the authoritative simulation must preserve its declared integration cadence and must report overload rather than silently stretching simulation time.

## 2. Fidelity dimensions are independent

Select each dimension independently. Do not make a single "low/medium/high" switch that couples unrelated fidelity domains.

| Dimension | Constrained profile | Expanded profile | Invariant |
|---|---|---|---|
| Aircraft flight dynamics | Same FDM, same model and limits | Same FDM; more aircraft/sessions may be supported | No physics shortcut to preserve FPS |
| Cockpit and instruments | Same source properties and validity rules; reduced decorative effects | Same source properties; higher-resolution assets/animations | Instrument values, flags, modes and trainer events remain correct |
| Wildlife population | Lower configured population cap; fixed, disclosed seed | Higher cap with same population model | No teleportation or frozen depleted agents |
| Wildlife flight fidelity | Near/user-relevant agents use full available force model; distant agents may use labelled ambient approximation | More agents can use higher-order aero/FSI | Approximation is explicit; never claim ambient proxy is full biological flight |
| Weather | Same scenario and aircraft snapshot; cheaper raster styling | Higher visual resolution/layers | Training data, time stamps and units unchanged |
| Scenery | Lower far-distance LOD, texture resolution, shadows and object density | Higher LOD and denser scenery | Runway, terrain and collision-relevant geometry are not replaced by visual-only proxies |
| Audio | Reduce distant/low-priority voices and effects | More concurrent voices and higher spatial detail | Warnings, radios and training cues retain priority and timing |
| Screen layout | Lower-resolution render targets and optional secondary-display refresh | Higher-resolution displays and more panels | Page content, units and source validity unchanged |

## 3. Quality profiles

Panel Studio / launcher should offer named hardware profiles with visible capability limits:

### Constrained
- Target: ROCK 5B+ and similar single-board systems.
- Conservative population and spatial-query budgets.
- Reduced far-scene LOD, texture resolution, shadow quality and decorative effects.
- Limit nonessential audio voices and distant animation.
- Keep authoritative aircraft systems, PFD/MFD values, warnings and active trainers at their required update cadence.
- Fail visibly if resource ceilings are exceeded; do not silently truncate a critical update.

### Balanced
- Mainstream desktop / laptop class.
- More ambient agents, scenery density, audio sources and display resolution.
- Same authoritative model and validity contract as Constrained.

### Expanded
- Workstation / multi-screen simulator class.
- Higher scenery and wildlife budgets, more aircraft/traffic, more display surfaces and richer aerodynamic/neuromechanical models where available.
- May add higher-order wake, flexible-wing, fluid-structure or camera processing when the relevant model and validation data exist.
- Added compute must increase fidelity, not simply increase uncontrolled population.

These profiles are capability presets. Their actual per-device caps must come from repeatable tests and saved benchmark artifacts, not assumptions about CPU/NPU/GPU labels.

## 4. Scheduling and load shedding

### Must retain authoritative priority
- JSBSim/YASim aircraft state integration and control-system updates.
- Flight-critical control inputs and actuator state.
- Instrument source-property updates, validity flags and annunciation state.
- Trainer scenario clock, event capture, fault injection and scoring.
- Collision/ground-contact processing for the ownship and nearby interactive agents.
- Weather scenario and aircraft snapshot identity/time consistency.

### May be reduced with explicit configuration
- Far-field scenery LOD and texture detail.
- Distant ambient-agent visual animation.
- Distant, non-interactive ambient population density.
- Decorative cockpit effects, reflections and nonessential post-processing.
- Nonessential audio voices and distant sound detail.
- Weather visualization resolution and purely decorative overlays.

### Must fail closed
- Population/query budget exceeded.
- Instrument source missing or stale.
- UDP data from a paused simulator presented as live data.
- Missing weather/camera stream presented as a valid live sensor.
- Trainer isolation lost or fault state leaking into the aircraft model.
- Unavailable measured property replaced by an unrelated surrogate.

Report overloads with frame time, simulation time, dropped presentation work, queue depth, active agent count, candidate visits and reason. Do not catch and suppress budget exceptions without a user-visible diagnostic.

## 5. Wildlife scaling model

Use explicit populations and update regions:
- **Near / interactive:** full available rigid-body dynamics, local interaction, collision and required behavior updates.
- **Mid-field:** same state representation, less frequent behavior decisions with interpolation between updates; retain continuous collision-safe integration for agents that can reach the aircraft.
- **Far-field:** ambient ecological presence can be represented by lower-cost flock/flow models. Such agents are scenery/ambient approximations, not individually flight-validated animals.

The current `PopulationBudget` defaults (512 agents, 512 occupied cells, 27 query cells and 96 candidate visits per query) are defensive software ceilings. They are not a validated ROCK 5B+ optimum. Benchmark at several population sizes and spatial distributions, including dense clusters, boundary crossings, spawn/despawn bursts and timestep spikes before changing them.

A future capability ladder may allocate more of the same declared model:
1. Kinematic ambient agents.
2. Rigid-body six-degree-of-freedom agents with forces/moments.
3. Unsteady aerodynamic wing loads and wake interaction.
4. Flexible wing, passive hinge and fluid-structure coupling.
5. Coupled neuromechanics, energetics and ecology.

Do not label one tier as an exact species model when its required evidence is missing.

## 6. Cockpit / Panel Studio scaling

- A cockpit layout, binding schema and trainer definition are hardware-independent.
- Vector/SVG assets are preferred for scalable UI elements; legacy raster textures remain valid for simulator compatibility.
- Lower-end tiers may lower texture mip levels, render target size or decorative animation rate, but not the displayed sensor value, units, warning threshold, mode annunciation or invalid/stale state.
- Secondary display redraw cadence may be reduced only if source-data age remains visible and critical annunciations are not delayed.
- HUD/HMD/XVS registration and end-to-end latency must be measured on each supported hardware profile. A visually pleasing layout on a workstation does not establish usable boresight on the ROCK board.

## 7. Benchmark protocol

For each board / workstation profile, record:
- Exact hardware model, memory, OS/kernel, GPU driver, FlightGear/SimGear revision, graphics backend and display resolution.
- Aircraft and cockpit profile, scenery location, weather, traffic, audio and wildlife population.
- CPU/GPU utilization, resident memory, frame-time p50/p95/p99, frame drops and thermal throttling.
- Simulation-time vs wall-clock-time ratio and maximum integration backlog.
- Cockpit source update rate, value age, input-to-display latency and annunciation latency.
- Wildlife active count, update rate, candidate visits, cell count, collisions and deterministic replay checksum.
- Audio voices, dropouts and warning latency.
- At least one sustained soak run and reproducible worst-case stress scenarios.

A hardware profile is **benchmarked** only when the above artifacts exist. A single FPS reading or a successful launch does not qualify.

## 8. Current status and next measurements

- Software has hard ambient population/query ceilings and explicit energy-depleted lifecycle handling.
- Panel Studio now has a machine-readable universal cockpit/trainer catalog and source-linked proxy-binding audits.
- Weather UDP live mode requires advancing FlightGear simulation time; paused snapshots are explicitly labelled static.
- No current ROCK 5B+ frame-time, temperature, memory, wildlife-density or multi-display benchmark is claimed because the device is offline.
- First board session after reconnection should measure the baseline with a single aircraft and one display, then add cockpit pages, weather, audio, traffic and wildlife in controlled increments. Do not tune multiple subsystems simultaneously.

## 9. Design rule

**Scale detail, not truth.** The constrained machine proves that the architecture can remain correct with little compute. A larger simulator earns more concurrent entities, finer aerodynamic detail, additional displays and richer environments by spending additional resources on explicitly validated work.


### Ambient-kernel benchmark harness

`aircraft/wildlife/bench_population.py` records repeatable p50/p95/max per-frame timings for uniform, clustered and sparse populations, plus host metadata, occupied-cell counts and budget-exceeded outcomes. Example:

```bash
python3 aircraft/wildlife/bench_population.py \
  --counts 16,32,64,128,256,512 \
  --patterns uniform,clustered,sparse \
  --repeats 10 --warmup 2 \
  --output /tmp/wildlife-bench.json
```

This measures only the Python ambient kernel, not whole-FlightGear frame time. The ROCK 5B+ result remains pending until the device reconnects.
