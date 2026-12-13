# Second-pass inequality, efficiency and realism audit

**Repository:** CosmicIndustries/fgfs-mga  
**Branch:** `audit/fix-carrier-demo-ci`  
**Reviewed head:** `72e43603fd5f2272c07e50e1ed8a9c1bb2cea42b`  
**Scope:** source-level review of the standalone JSBSim acceptance harness and wildlife reference models. This is not a full FlightGear runtime or ROCK 5B+ hardware sign-off.

## Executive result

The most consequential issue is not a force-model equation: it is **test acceptance logic that can label materially out-of-target aircraft performance as PASS**. The wildlife code is improving its source discipline and kinematics, but it remains a reduced-order reference layer, not a physically complete flying-agent subsystem.

## 1. False-green and inequality defects

### 1.1 Top-speed test is one-sided

**File:** `aircraft/next-gen/tools/tests.py`

The current top-speed acceptance is:

`b >= ref - 0.05`

That checks only that the result is not too slow. It has no upper bound, despite the output describing the reference as a target "about" a particular Mach number. Stored result logs therefore label these materially higher results PASS:

| Aircraft | Stored result | Approximate target | Overshoot |
|---|---:|---:|---:|
| F-47 | M 2.32 | M 2.00 | +16% |
| F/A-XX | M 2.20 | M 1.80 | +22% |
| RQ-180 | M 0.85 | M 0.75 | +13% |
| X-57 | M 0.27 | M 0.23 | +17% |
| X-59 | M 1.53 | M 1.42 | +8% |
| X-66 | M 0.86 | M 0.82 | +5% |

These are discrepancies against the model's own configured reference values, not claims about classified or unpublished real-aircraft performance. Until the reference is explicitly defined as a minimum, the test should use a documented two-sided tolerance band. If it is a minimum, rename the field and report accordingly.

### 1.2 Top speed is a peak, not a demonstrated steady-state envelope

The `top()` routine takes the maximum Mach observed over a 900-second run. It does not return a stable-window average, verify altitude retention over that window, or require a specified duration at the reported Mach. A transient overspeed or altitude/energy exchange can therefore satisfy the test. Record Mach, altitude, dynamic pressure, throttle, fuel state and stability over a defined terminal window.

### 1.3 Takeoff PASS does not validate takeoff performance

The current takeoff pass condition is effectively `not strike` once liftoff has been detected. It does not enforce a maximum liftoff speed, runway distance, climb gradient, or a source-backed rotation/liftoff interval. Stored examples include:

- F-47: 191 kt liftoff against 145 kt rotate reference.
- F/A-XX: 179 kt against 140 kt.
- Fury: 161 kt against 125 kt.
- YFQ-42: 173 kt against 150 kt.
- X-57: 68 kt against 58 kt.

Those results may be explainable by the model's lift margin and control schedule, but the current test cannot decide that. It reports a structural-clearance result as though it were a takeoff-performance result. Split those assertions and add source-backed speed/distance limits.

### 1.4 Trim success is not explicitly verified

The helper `trim(f)` sets `simulation/do_simple_trim` and returns true if the property write does not raise. It does not independently inspect trim convergence or a documented completion/failure state. The stored RQ-180 run log includes JSBSim's "udot doesn't appear to be trimmable" message while its top-speed test still reports PASS. The test should distinguish "trim command accepted" from "trim converged"; a caller must not infer a valid trim from the setter succeeding.

### 1.5 Arrested-landing test assumes wire capture

In the standalone test, the arrestor-wire-engaged property is set when the main gear first reports weight-on-wheels. That tests the post-capture deceleration/run-out calculation, not whether the hook actually intersects and catches a wire. The case also uses a stationary deck and zero wind over deck. Label it as a scripted arrestor-energy test until hook geometry, wire position, moving-deck frame and capture conditions are exercised.

## 2. Inefficiency and scaling risks

### 2.1 Ambient spatial hashing has no dense-population bound

The spatial hash reduces average neighbor-search work, but a dense cell can still contain most of the population. Each agent then scans nearly all other agents, returning to worst-case quadratic work. There is no hard active-agent budget, neighbor cap, density fallback or measured ROCK 5B+ frame budget yet.

### 2.2 Redundant sorting in the ambient update path

`SpatialHash.query()` sorts returned agents by ID, and `flock_acceleration()` sorts the filtered candidates again. Preserve deterministic order once and avoid the second sort, or document why the intermediate ordering is not trusted.

### 2.3 Full per-agent updates are not an LOD strategy

The code currently rebuilds one grid and advances every active agent at the same update cadence. The architecture describes distance/importance LOD, but that is not implemented in this reference kernel. A production subsystem needs near/mid/far update rates, per-species caps, deterministic thinning and a worst-case budget.

## 3. Physical realism boundaries

### 3.1 Ambient wildlife is kinematic steering, not flight dynamics

`ambient.py` bounds requested acceleration, airspeed and heading-change rate, but it has no gravity, lift, drag polar, stall, bank-angle/centripetal coupling, glide, climb power, ground contact or terrain response. This is acceptable for a clearly labelled ambient steering approximation; it must not be presented as a physically constrained flight model or used as the flyable species FDM.

### 3.2 Energy accounting is a placeholder

Ambient energy use is a constant cruise-power-per-mass draw. It does not depend on acceleration, climb, turn, hover, wind or species flight mode. When energy reaches zero, the agent remains active and holds its state until an external LOD removal. A realistic behavior layer needs energy-state transitions (continue, glide, perch/roost, recover) or explicit population removal.

### 3.3 Translation and pitch-flip are not yet one coupled wing model

The four-wing translation rig and Eq. (7) pitch schedule now exist as separate kinematic components. They are not yet integrated into one per-wing state that drives geometry, local relative flow, unsteady aerodynamic forces, hinge moments and body forces/moments. The 24 Wang–Sun cases are CFD balance solutions at selected phase/advance-ratio points; they are not a time-domain aerodynamic force model or a validated performance envelope.

### 3.4 Collision/impact remains translational

The wildlife impact solver uses swept spheres and a centre/point translational impulse. It does not include contact-point rotational effective mass, wing deformation, articulated geometry, propeller ingestion or aircraft-specific damage response. Keep it as a reference mechanics component, not a complete bird-strike model.

### 3.5 Dusk ecology remains design-level

The insect–dragonfly–starling–bat food web is documented, but the dusk/dawn emergence, prey-field dynamics, predator search/handling, species-specific sensory range and population feedback are not yet wired into a FlightGear subsystem.

## 4. Verification status and required gates

- Hosted CI has exercised the wildlife unit tests, including the new Eq. (7) pitch-flip test. The latest floating-point reversal-boundary correction is awaiting its own run at the reviewed head.
- The next-gen standalone JSBSim test harness is not part of the current launcher-checks workflow. The checked-in flight-test logs are evidence for their recorded runs, not a fresh CI or current-board run.
- The ROCK 5B+ Desktop Commander device was offline at the time of this audit. No current board build, FlightGear live flight envelope, wildlife rendering, or performance measurement is claimed.
- SonarCloud's last observed Quality Gate was failing on an earlier head; re-check the current head before treating static analysis as cleared.

### Recommended order

1. Correct the top-speed acceptance semantics and require a steady-state window.
2. Split takeoff structural-clearance checks from source-backed speed/runway performance checks.
3. Verify JSBSim trim convergence explicitly and prevent downstream tests from treating an unverified trim as valid.
4. Rename the carrier arrestor test as a post-capture mechanics check until real capture geometry is tested.
5. Add dense-swarm stress tests and explicit ROCK 5B+ agent/CPU budgets.
6. Couple wing translation and pitch schedules only after the coordinate conventions and per-wing geometry are explicit; then add validated unsteady force/moment dynamics.
7. Keep the flyable bird/insect FDM gate closed until empirical species flight envelopes and six-DOF validation exist.

## Evidence discipline

A result must state whether it is **documented**, **static**, **unit/automated**, **standalone JSBSim**, **FlightGear runtime**, or **ROCK 5B+ hardware** evidence. A PASS at one level must never silently promote the next level.
