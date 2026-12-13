# Cosmic Wildlife Fleet — birds, insects, ambient ecology, and flyable species

**Status:** architecture, source-backed partial species data, game-theory primitives, and a standalone ambient flock-steering kernel exist. No FlightGear wildlife subsystem, biomechanical force model, or flyable JSBSim wildlife aircraft is complete.
**Target simulator:** FlightGear 2024.1.7 on ROCK 5B+.
**Hard requirement:** do not use FlightGear's UFO flight model for wildlife. The UFO FDM is a scenery-inspection controller with throttle-derived translational speed and directly commanded pitch/roll; it is not animal flight physics.

## 1. Two simulation resolutions, one flight model family

Build a Wildlife Flight Dynamics layer with two execution levels:

### Ambient wildlife: reduced-order force-based dynamics

Ambient birds and insects are world agents, not scenery decorations and not UFO aircraft. Each agent owns position, attitude, velocity, angular velocity, mass, inertia, wing geometry, wingbeat state, energy, and a species flight envelope. The simulation integrates forces and moments:

- Lift and induced/profile drag from local relative airflow, wing area, aspect ratio, angle of attack, and species-specific lift curves.
- Wingbeat force and propulsive thrust from stroke frequency, amplitude, phase, and wing kinematics.
- Gravity, wind, gusts, turbulence, and proximity/obstacle forces.
- Tail and asymmetric-wing moments for pitch, roll, and yaw.
- Energy consumption, fatigue, recovery, and glide/soar modes.

Use a reduced-order integration at a bounded AI rate, with force calculations derived from the same species parameter set as the flyable JSBSim aircraft. Do not set latitude/longitude to a target each frame or snap agents to a spline. Position is the integral of velocity; velocity is the integral of acceleration.

Ambient rendering can use batched/instanced meshes and species animation. A custom FlightGear SGSubsystem or an independently testable C++ manager is the preferred long-term implementation. FlightGear's existing model placement manager can attach/update scenery models through property-backed locations, but it is only a renderer/placement facility; it does not supply animal flight mechanics.

### Flyable wildlife: full six-degree-of-freedom JSBSim

Selectable birds and insects are regular FlightGear aircraft with a JSBSim FDM:
- Rigid-body translation and rotation; mass, CG, inertia tensor, aerodynamic reference geometry and moments.
- Species-specific lift/drag/stall curves, stability derivatives and damping.
- Wingbeat-driven aerodynamic forces, propulsion and moments, plus visual wing kinematics.
- Wind/gust/turbulence response and energy limits.
- Controls mapped to species biomechanics, not airplane control-surface assumptions.
- Normal FlightGear aircraft set file, model, sound, views and controls. The package selects JSBSim, never `ufo`, `null`, or a teleport controller.

The existing Cosmic `aircraft/next-gen/tools/fdmgen.py` is the project precedent for generated JSBSim configs. It already emits normal rigid-body FDM sections and uses JSBSim `external_reactions` plus FCS functions for aircraft-specific forces (e.g. catapult, holdback and arrestor-hook loads). A wingbeat propulsion model can be developed with that same mechanism, but force-law syntax and numerical stability must be verified against the pinned JSBSim build before it is accepted.

## 2. Flight-mechanics model

### Shared state and coordinate conventions

Each species definition supplies:
- mass range and mass distribution;
- wing area, span, mean aerodynamic chord, wing loading and aspect ratio;
- wingbeat frequency range, stroke amplitude, wingbeat phase and phase offsets;
- tail geometry and control authority;
- lift/drag/stall and damping data;
- maximum muscle/flight power, endurance, recovery and glide performance;
- takeoff/landing constraints and collision envelope.

All parameters need a provenance field: measured, published estimate, fitted, or provisional. No invented numbers are labelled measured.

The force model uses air-relative velocity, not ground speed. Wind is subtracted before evaluating dynamic pressure. A first-order model is:

`q = 0.5 * rho * |V_air|^2`

`L = q * S * CL(alpha, wingbeat, configuration)`

`D = q * S * CD(alpha, wingbeat, configuration)`

`T = wingbeat_thrust(frequency, stroke_amplitude, phase, airspeed)`

Moments include aerodynamic stability/damping and left/right or fore/aft wingbeat differences. For low-speed flapping flight, `CL` and `T` must include unsteady wing kinematics; a conventional fixed-wing polar alone cannot model hovering. Avoid double-counting lift between the conventional aerodynamic surfaces and explicit flapping forces.

### Bird mechanics

- Flap: positive mechanical power, wingbeat produces lift and thrust.
- Flap-glide: alternate powered strokes and unpowered glides to manage energy.
- Glide: wings extended; lift/drag and sink rate come from the aero model.
- Soar: use ambient vertical velocity and wind shear; thermalling birds bank and circle based on available updrafts.
- Perch/launch/landing: distinct ground-contact, leg impulse and transition states.
- Gust response: species-specific inertia, wing loading and control authority determine the response; do not give sparrows and vultures the same gust model.

Flyable bird controls: throttle axis requests wingbeat frequency/power; pitch controls tail/wing incidence; roll requests left/right differential wingbeat or asymmetric lift; yaw uses tail/wing asymmetry. Include a real glide/soar mode. A bird cannot maintain powered flight indefinitely at a fixed throttle if the species energy budget is depleted.

### Insect mechanics

Insects require a separate parameter family, not bird coefficients scaled down:
- Dragonflies: four independently phased wings; phase and amplitude differences produce translation, hover, braking and yaw.
- Bees/bumblebees: high-frequency flapping, hover/approach control, gust sensitivity, payload/nectar mass changes, and energy/temperature state.
- Butterflies: lower-frequency flapping, glide phases, and wind-assisted travel.
- Small insects: low mass and low inertia make gusts, boundary-layer effects and numerical integration especially important.

For the first flyable insect, choose a dragonfly because its four-wing actuation makes the six-axis control problem explicit and visibly different from a bird. Use conservative integration substeps and test the force model at hover, transition, forward flight, braking, and gust entry.

## 3. Ambient ecology and agent behavior

Ambient behavior is separate from the flight integrator. It chooses goals and control requests; the force model decides how the animal can physically achieve them.

### Flocking and swarming

Use neighborhood-limited interactions, not all-to-all comparisons:
- separation prevents collisions;
- alignment encourages similar velocity/heading;
- cohesion keeps a flock together;
- obstacle and terrain avoidance constrain routes;
- wind-aware route selection changes effort and formation.
Add species-specific formation rules: geese/V formations, shorebird murmurations, starling-like dense flocks, swallow feeding groups, and loose soaring aggregations. These are behavior profiles, not one universal Boids preset.

### Game-theoretic behavior

Model local decisions as repeated games with bounded payoffs. Agents should respond to resource value, risk, group size, energy and memory; do not script fixed outcomes.

**Anti-predator vigilance — volunteer's dilemma.** A sentinel pays a vigilance cost `c`; the group receives benefit `b` if at least one individual watches. For a group of `n` and `b > c`, a symmetric mixed-strategy reference probability is:

`p_watch = 1 - (c / b)^(1 / (n - 1))`

Use this as a baseline, then adjust for position, hunger, visibility, prior alerts and individual condition. Alarm propagation has a latency and false-positive cost.

**Food/perch contests — Hawk-Dove game.** Let resource value be `V` and contest injury/energy cost be `C`. When `C > V`, the symmetric hawk frequency is `V / C` in the classic two-strategy model. Use it as a starting payoff model for territorial birds or insects contesting a scarce feeding site, not as a claim that every species behaves identically.

**Producer-scrounger foraging.** Compare the payoff from searching/discovering a patch against joining another agent's discovered patch. Search efficiency, patch size, handling time, depletion, group size and predation risk determine whether an animal searches independently or follows/scrounges.

**Predator-prey pursuit/evasion.** A hawk, falcon, dragonfly or other hunter selects pursuit trajectories that trade interception probability against energy and collision risk. Prey selects escape maneuvers that trade distance gained against turning cost, wing loading and nearby obstacles. Use bounded acceleration/turn rates from the flight model; no instant direction reversals.

**Territory and mating competition.** Resource value, season, territory quality, dominance/injury costs and opportunity cost can drive contest, retreat, display or avoidance. Keep reproductive behavior as a later optional subsystem with explicit welfare/content safeguards; do not make ambient populations endlessly reproduce.

### Insect-specific collective behavior

- Honeybee-like colony agents: scouts search; discovered resource quality is communicated; recruits choose whether to follow information or search independently. Recruitment is probability-weighted by quality, distance, handling time and colony demand.
- Bumblebees: individual foraging with local resource depletion and flower-choice learning, not honeybee colony-level recruitment by default.
- Butterflies: patch choice and wind-assisted migration with rest/nectar stops.
- Dragonflies: territory/perch patrol and aerial prey interception.

## 4. Population, habitat, weather and performance

- Habitat layers: coastal marsh, estuary, beach/dune, freshwater wetland, pine/hardwood forest, farm/open field, urban/suburban, and airport/airfield fringe.
- Time-of-day and season affect activity windows, feeding, migration, breeding and roosting.

### Crepuscular aerial food web — dusk and dawn

Treat twilight as a coupled ecological transition, not a global on/off switch or a single fixed clock time. Drive activity from solar elevation/local sunset and sunrise, then modulate each species by season, temperature, wind, cloud, habitat, prey availability and local population.

- **Flying insects:** represent species-specific emergence and swarm windows. Dipterans (including midges and mosquitoes), moths, winged ants/termites and other taxa can form short-lived dusk/dawn prey pulses; do not make every insect species crepuscular.
- **Dragonflies:** retain a primarily diurnal baseline, with species- and condition-dependent crepuscular activity. Some dragonflies can exploit twilight insect concentrations; do not force all Odonata to hunt after sunset.
- **Starlings:** add flock-level insect-foraging behavior and configurable twilight activity. Distinguish aerial hawking from ground/vegetation foraging; do not assume every starling flock hunts flying insects at dusk in every habitat.
- **Bats:** add roost emergence followed by species-specific aerial-hawking routes and echolocation-led prey interception. Emergence time should respond to prey pulses, body size, foraging strategy, weather, roost exposure and predation risk; not every bat species emerges at the same time.
- **Interactions:** dragonflies, insectivorous birds and bats compete for overlapping prey, with different visual/echolocation capabilities and activity windows. Predators alter prey density and swarm shape; prey availability feeds back into predator route choice, residence time and energy budget. Include missed attacks, handling/turn costs, satiation and search switching rather than guaranteed captures.
- **Temporal staggering:** model observed offsets between insect and predator peaks as species/site-dependent distributions, not a universal fixed delay. A field lidar study documented twilight peaks and a 37-minute offset between insect and bat peaks at one rice-field site; it also observed swallows apparently hunting insects at twilight. This is evidence for a testable interaction pattern, not a universal timetable or direct evidence for starlings specifically.

A useful first scenario is a warm, calm coastal-marsh evening: insect swarms build near wetland edges; dragonflies patrol while light remains sufficient; starling flocks make configurable insect-feeding passes; bats emerge and begin echolocation-guided feeding as darkness increases. Weather, temperature, moon/light conditions, habitat and species profiles must be able to change or suppress this sequence.

- Weather affects flight behavior: wind direction/speed, gusts, thermals, rain, cloud/visibility and temperature. Tiny insects should be affected much more strongly than large birds.
- Population counts are bounded by habitat suitability and performance budget. Add deterministic random seeds so test scenarios reproduce.
- Use distance/importance LOD: full agent dynamics close to the user; reduced flock-centroid/formation state at medium range; batched impostors or sparse events at far range. Do not run hundreds of full JSBSim instances on the ROCK board.
- Use a spatial hash/neighbor grid for flock and collision interactions. Cap active agents per habitat and update behavior less often than the FDM/render loop.
- Ambient wildlife can be disabled independently of flyable wildlife; per-species and global density/behavior sliders are required.

## 5. Initial species roster

The first roster should prioritize clearly different mechanics and behaviors over sheer count.

| Group | Species archetype | Distinctive flight/behavior |
|---|---|---|
| Bird | House sparrow | Small flapping bird; short bursts, perch/launch, quick low-altitude turns |
| Bird | Barn swallow | Fast agile flapping, aerial insect feeding, tight group maneuvers |
| Bird | Turkey vulture | Broad-wing glide and thermal soaring; low-energy circling |
| Bird | Osprey | Soaring and powered search; fish-hunt dive as a later scenario |
| Bird | Great blue heron | Slow wingbeat, long-legged takeoff/landing, wetland routes |
| Bird | Canada goose | Heavy wing loading, flock coordination, formation flight |
| Bird | European starling | Dense flock coordination; configurable insect-foraging passes and twilight activity, alongside non-aerial foraging |
| Insect | Dragonfly | Four-wing hover, acceleration, braking and aerial pursuit |
| Mammal | Insectivorous bat (species profiles required) | Roost emergence, echolocation-guided aerial hawking, species-specific twilight/night activity |
| Insect | Monarch butterfly | Flap-glide flight, wind-assisted migration, nectar stops |
| Insect | Honeybee | Hover/approach, payload changes, colony recruitment |
| Insect | Bumblebee | Hovering with larger payload and individual flower choice |
| Insect | Firefly | Low-speed night flight and light signaling; later visual/behavioral profile |

Start with one bird and one insect flyable prototype: **house sparrow** and **dragonfly**. Ambient populations can use additional species profiles with simpler LOD models. Each species requires a documented source packet for weight, wingspan, wing area, flight-speed range, wingbeat range, glide ratio or hover envelope, and relevant habitat/behavior. Do not fabricate species parameters to fill missing fields.

## 6. Test gates

### FDM and biomechanics
- XML parses and JSBSim loads the FDM without unknown functions/properties.
- Mass, CG and inertia are positive and physically consistent.
- Bird: stable trim, powered climb, flap-glide transition, glide descent, stall/recovery, turn/bank, landing/perch, gust response and power depletion.
- Dragonfly: stable hover, forward transition, lateral translation, braking, yaw/roll coupling, gust rejection, power limit and safe recovery.
- Validate lift, drag, required power, turn rate and endurance against measured/published references. Distinguish fitted parameters from independently validated outcomes.
- Wing animation phase matches the aerodynamic wingbeat state; no cosmetic flapping disconnected from the forces.

### Ambient agents and game theory
- Deterministic seeded behavior tests.
- Neighbor lookup scales sub-quadratically for test populations.
- No agent teleports or exceeds its species envelope.
- Flock cohesion/separation and collision avoidance remain stable around terrain, trees, buildings and the user aircraft.
- Vigilance/foraging game frequencies respond sensibly to group size, reward, cost and risk.
- Predator escape respects turn/acceleration limits and does not tunnel through terrain.
- Population, particle/model count and CPU time remain bounded on ROCK 5B+.

## 9. Impact mechanics and collision consequences

The wildlife system includes a separate impact-physics layer. Ambient and flyable entities use the same collision-event format, while the resolution depends on the entity LOD and the struck object.

### Collision detection and contact

- Use swept-volume/time-of-impact detection for fast small bodies; point sampling once per frame can miss an insect or bird passing through a wing or propeller between frames.
- Use broad-phase spatial hashing to find candidate pairs, then more accurate sphere/capsule/convex or aircraft-component collision shapes at close range.
- Resolve relative air/world velocity and contact normal. Wind changes the animal's air-relative flight mechanics, but collision uses the actual world-relative velocity of both colliding bodies.
- Contact geometry must include the actual point of impact and lever arm for angular impulse. The initial reference solver is translational and point-mass only; it does not yet compute rotational impulse.
- Record a deterministic event with timestamp, participants, species, masses, relative velocity, surface/component, contact normal, impulse, energy and scenario seed.

### Physical quantities

For a first rigid-body collision reference, the normal impulse is calculated from relative velocity, masses and coefficient of restitution:

`J_n = -(1 + e) v_n / (1/m_a + 1/m_b)`

The tangential impulse is limited by Coulomb friction:

`|J_t| <= mu * J_n`

This determines the post-impact translational velocities and dissipated kinetic energy for the simplified contact model. Average contact force is impulse divided by contact duration; peak force cannot be inferred without a validated force-time pulse. Structural damage must therefore not be assigned from an arbitrary “impact strength” slider.

### Impact categories and effects

| Event | Physical model | Possible simulator consequences |
|---|---|---|
| Bird vs. wing/fuselage/tail | Bird mass, impact point, local relative speed, surface normal, airframe local structure | Localized damage state, control-surface/skin penalty only when the aircraft-specific vulnerability data supports it |
| Bird vs. windshield/canopy | Panel geometry, glass material/lamination, contact energy and angle | Visibility obstruction/crack/failure state; do not break glass from an unvalidated universal threshold |
| Bird vs. propeller | Blade radius, rotation speed, phase, strike location and bird mass | Blade imbalance/damage, vibration, thrust degradation or shutdown if configured by a validated scenario |
| Bird ingestion into turbine/engine | Ingestion geometry, engine type, mass/fragment distribution, compressor stages and engine response | Separate ingestion/failure scenario; do not approximate it as an ordinary fuselage collision impulse |
| Insect vs. windshield/leading edge | Low mass, high relative speed, wet/dry material and contact area | Visual splatter/drag/visibility effect, usually no structural damage unless a validated model says otherwise |
| Wildlife vs. wildlife | Two species' mass, inertia, body envelope and relative motion | Separation, injury/escape state or predation event; never teleport or instantly reverse velocity |
| Wildlife vs. terrain/tree/building | Shape, material, contact normal, landing/perch state | Bounce/slide/landing, or injury/death state based on a species-specific threshold and scenario rules |

### Aircraft damage integration

FlightGear/JSBSim aircraft damage is not to be inferred from the reference point-impact solver alone. Each supported aircraft needs a component vulnerability map and an explicit response adapter. A strike can create a recorded event first; aircraft effects are then applied through validated, aircraft-specific properties or a dedicated damage model. Candidate effects include windshield visibility, local structural integrity, control response, propeller imbalance, engine vibration and engine failure. Use no effect where there is no supported damage path.

Engine ingestion is a distinct physical event from a bird striking an external surface. A piston intake, tractor propeller, turbofan inlet and open rotor have different geometry and failure mechanisms. The model must not claim certified bird-strike compliance or reproduce certification-test outcomes without the relevant validated data.

### Implemented reference code

- `aircraft/wildlife/impact.py` now contains swept-sphere time-of-impact detection and a translational point-impact solver with restitution, Coulomb-limited friction, momentum conservation, energy loss and average contact force.
- `aircraft/wildlife/test_impact.py` tests fast-crossing detection, no-contact cases, inelastic impact, a bird/aircraft mass-ratio example, momentum conservation, non-approaching bodies, friction limits and invalid inputs.
- `aircraft/wildlife/ambient.py` contains a standalone ambient-agent kinematics/steering kernel: deterministic 3D spatial hashing, species-scoped separation/alignment/cohesion, air-relative alignment under wind, bounded acceleration/airspeed/turn rate, small-step integration and a simple energy budget. It integrates position from velocity and never assigns target positions. This is a steering/kinematics reference, not a 6-DOF or flapping-wing force model.
- `aircraft/wildlife/wingbeat.py` loads the measured *Aeshna juncea* hovering kinematics from `species-profiles.json`: 36 Hz, 69° end-to-end stroke excursion, 60° stroke plane, 5.5°/17.5° mean fore/hind flapping angles and 180° hindwing phase lead. It integrates the paper's translational velocity equation into a sinusoidal position with 34.5° half-range and generates four deterministic angle/rate channels for animation only. It does not implement the separate pitch-flip schedule or calculate aerodynamic lift/thrust or moments.
- `aircraft/wildlife/dragonfly_cfd_lookup.py` exposes the 24 Wang–Sun 2005 forward-flight CFD balance cases through interpolation in advance ratio while keeping hindwing phase discrete. It returns down/upstroke AoA, forewing/hindwing and total mean force coefficients, modeled flow speed, the body-drag proxy source (`Sympetrum sanguineum`), and residuals versus the paper's weight-support/body-drag targets. It flags when an interpolated point is outside the paper's stated iteration tolerances and refuses extrapolation outside J=0–0.75. It is a paper-table lookup, not an aerodynamic solver or validated species flight envelope.
- `aircraft/wildlife/species-profiles.json` and `test_species_profiles.py` preserve provenance, units, flight-condition labels and known gaps for house sparrow and common hawker dragonfly datasets. Unsupported envelope limits are deliberately null.
- `aircraft/wildlife/test_ambient.py` covers neighbourhood filtering, deterministic order, species isolation, wind-relative alignment, speed/turn/acceleration bounds, timestep limits and energy depletion.
- CI runs impact tests alongside the ecology, ambient steering and species-provenance tests.

**Not yet implemented:** rotational contact impulses, aircraft-component collision meshes, flexible/deformable tissue or glass, propeller blade strikes, engine ingestion, per-aircraft damage adapters, wildlife injury states, particle debris, and live FlightGear/JSBSim integration. The solver currently operates as a standalone physics reference, not as a live simulator subsystem.

## 8. Implemented research code (not yet connected to FlightGear)

The branch contains a pure-Python game-theory kernel at `aircraft/wildlife/ecology.py` with unit tests at `aircraft/wildlife/test_ecology.py`. It implements:
- symmetric volunteer's-dilemma vigilance probability;
- Hawk-Dove equilibrium frequency and payoff matrix;
- expected foraging utility including patch share, detection, handling, flight energy and predation risk;
- stable softmax action probabilities and caller-seeded action selection;
- pursuit/evasion expected utility including capture reward, energy, injury and collision penalties.

These functions are designed as small, deterministic behavior primitives to call from a future wildlife manager. The separate `ambient.py` kernel creates and advances reduced-order ambient agents using bounded steering accelerations and explicitly supplied motion limits; `wingbeat.py` supplies separate kinematic animation signals. The two modules are not yet coupled, and neither provides a rigid-body force/moment solution, FlightGear model placement, or control of flyable JSBSim aircraft. CI runs their unit tests; successful unit tests validate formulas and software invariants, not ecological calibration or in-simulator behavior.

## 8.5 Source-backed species research profiles

The initial data registry is `aircraft/wildlife/species-profiles.json`. It intentionally stores measured and model-derived values as separate datasets, with condition and source provenance attached to every dataset.

### House sparrow (*Passer domesticus*)

- Crawford et al. report mean body mass 24.6 ± 2.1 g for 84 birds and an untagged takeoff wingbeat estimate of 22.4 Hz (95% CI 21.9–22.9 Hz; n=82). The wingbeat value describes takeoff, not cruise.
- The same study reports Day 0 untagged takeoff-velocity group means of 2.64 m/s (glue-assigned group, n=39) and 2.65 m/s (harness-assigned group, n=43). These are takeoff observations, not cruise speed or a maximum-air-speed limit.
- A historical morphology table attributed to Savile (1957) and reproduced in a NASA technical publication lists 27.6 g, 100 cm² wing surface, 23.1 cm span, 2.76 kg/m² wing loading and aspect ratio 5.34. It is kept as a separate historical dataset, not averaged with Crawford et al.'s newer sample.
- Sources: [Crawford et al., Ornithology (2026)](https://doi.org/10.1093/ornithology/ukaf046); [NASA technical publication, Table 8](https://ntrs.nasa.gov/api/citations/19800019485/downloads/19800019485.pdf).

### Common hawker dragonfly (*Aeshna juncea*)

- Norberg's 1975 free-hovering observations, reproduced in later primary computational papers, report 754 mg sample mass; fore/hindwing lengths 4.74/4.60 cm; mean fore/hind chord 0.81/1.12 cm; 36 Hz wingbeat frequency; stroke amplitude Φ≈69°; stroke-plane angle β≈60°; mean flapping angles Φ̄≈5.5° (forewing) and 17.5° (hindwing); and a 180° hindwing lead in hovering. The wingbeat profile stores amplitude, stroke plane and mean flapping angles separately.
- Grabow and Rüppell (1995) measured separate adult male/female morphology samples (n=10/8): males 753±32 mg and 19.9±1.18 cm² total wing area; females 836±77 mg and 21.6±1.30 cm². Reported mass wing loading is 37.9±2.53 and 38.7±2.77 mg/cm² respectively; right forewing length is 4.65±0.14 and 4.73±0.14 cm; aspect ratio 4.30 and 4.14. The profile keeps these sex-specific sample means separate and converts the reported mass wing loadings to approximately 3.716 and 3.795 N/m² using standard gravity. These are morphology data, not flight envelopes.
`aircraft/wildlife/odonate_morphology.py` exposes those samples as a typed SI morphology record. Callers must choose the published dataset and an explicit sex; the loader returns the source-reported wing loading and a separately derived value from rounded mass/area means, preserving their small rounding difference. It will not combine fields from Norberg's hovering individual and Grabow–Rüppell's separate population sample. `test_odonate_morphology.py` covers conversion, source/sample identity, invalid values and refusal to fill missing fields from another dataset.
- Sun and Lan's 2004 hovering CFD study uses β=52° for its model and reports 37 W/kg mass-specific aerodynamic power. These are model setup/output values, not replacements for Norberg's β≈60° measured hovering kinematics. The power is computational aerodynamic power, not directly measured metabolic power or a general flight-power limit.
- Wang and Sun's 2005 forward-flight CFD study tests advance ratios J=0 to 0.75, corresponding to model incoming-flow speeds 0 to 3.08 m/s. It keeps Φ=69° and n=36 Hz approximately fixed, uses β=52° for the model, and adjusts downstroke/upstroke angles of attack to balance modeled vertical force with weight and thrust with body drag. The paper explicitly notes that Aeshna juncea body-drag data were unavailable and substitutes coefficients from Sympetrum sanguineum. These speeds are computational test conditions, not measured cruise/max speeds or a validated species envelope.
- Four-wing phase and force interaction, delayed-stall leading-edge vortices, wing-pitch reversal and unsteady aerodynamics are material; a simple fixed-wing polar or sinusoidal angle animation is insufficient for an operational flyable FDM.
- Sources: [Norberg (1975), original hovering kinematics](https://www.researchgate.net/publication/280025229_Hovering_flight_of_the_dragonfly_Aeschna_juncea_L_kinematics_and_aerodynamics_Pp_763-781_In_Wu_T_Y-T_Brokaw_C_J_and_Brennen_C_Eds_Swimming_and_Flying_in_Nature_Volume_2_Plenum_Prtess_New_York); [Sun and Lan, Journal of Experimental Biology (2004)](https://doi.org/10.1242/jeb.00969); [Wang and Sun, Journal of Experimental Biology (2005)](https://doi.org/10.1242/jeb.01852); [PubMed record](https://pubmed.ncbi.nlm.nih.gov/15107443/).
- Wang and Sun (2005) Table 2 is preserved as 24 phase/advance-ratio rows, including all four forewing/hindwing component force coefficients and the two totals. The lookup interpolates downstroke/upstroke angles of attack and per-wing/total mean force coefficients only between adjacent J samples for one of the four reported hindwing-phase configurations. It also reports the residual from the paper's required weight-support coefficient (1.35) and its cross-species body-drag coefficient target. A few table cases are outside the iteration goal of <0.05 vertical coefficient error or roughly <0.01 drag coefficient error; the lookup now exposes those residuals rather than implying every row is a perfectly balanced trim point. These are CFD model outputs, not measurements. The published component and total coefficients are rounded independently, so their displayed sums can differ slightly. [Wang and Sun (2005), Table 1 and Table 2](https://doi.org/10.1242/jeb.01852).

The registry deliberately leaves `flight_envelope_limits` unset for both species. For *Aeshna juncea*, the reviewed material now supports hovering kinematics, sex-separated morphology and a prescribed CFD pitch-flip schedule, but not a directly measured cruise/max-speed envelope, acceleration limit, turn-rate limit, stall speed or validated lift/drag polar. The 0–3.08 m/s Wang–Sun values are CFD incoming-flow cases, not observed speed limits. A separate >10 m/s rapid-flight result for *Aeshna cyanea* is stored only in `comparative-flight-data.json` and is not transferable to *A. juncea*. Numeric values used by steering unit-test fixtures are not species claims.

### Comparative flight data — *Aeshna cyanea* (not transferable to *A. juncea*)

A separate comparator record lives in `aircraft/wildlife/comparative-flight-data.json`. Rüppell and Hilfert's 1993 Table I explicitly uses *Aeshna cyanea* to represent the Anisoptera column, with rapid straight forward-flight observations combined from Rüppell (1989). The table reports:

- Maximum forward-flight speed **greater than 10 m/s** (a lower bound, not an exact maximum).
- Wingbeat frequency **29–46.4 Hz** across analyzed maneuvers.
- Stroke amplitude **90°**, flight distance per wingbeat **250 mm**, advance ratio **3.42**, phase difference **90°**, and upstroke:downstroke duration ratio **1:1.3**.

These figures belong to *A. cyanea*. They are preserved as comparative literature only and must **not** populate *A. juncea* cruise/max speed, acceleration, turn-rate or wingbeat envelope fields. The available *A. juncea* forward-flight velocity grid in Wang and Sun (2005) remains a **CFD input sweep**, not a measurement of its actual speed range. The source-backed *A. juncea* registry therefore continues to leave `flight_envelope_limits` unset.

Sources: [Rüppell and Hilfert (1993), The flight of the relict dragonfly *Epiophlebia superstes* in comparison with modern Odonata, Table I](https://natuurtijdschriften.nl/pub/592043/OJIOS1993022003002.pdf); [Rüppell (1989), Kinematic analysis of symmetrical flight maneuvers of Odonata](https://doi.org/10.1242/jeb.144.1.13).

`test_comparative_flight_data.py` ensures the *A. cyanea* comparator remains separately identified and cannot silently enter the *A. juncea* datasets.

### Kinematic wingbeat driver

`aircraft/wildlife/wingbeat.py` converts source-backed frequency, stroke excursion, stroke-plane angle, mean fore/hind flapping angles and hindwing phase into deterministic periodic wing-angle/angular-rate signals. It follows the translational part of Wang and Sun's Eq. (6): with `U = 2 Φ n r₂` and `φ̇ = uₜ/r₂`, integration gives the sinusoidal position `φ(t) = mean − (Φ/2) cos(2πnt + phase)`. Therefore the reported Φ≈69° is the end-to-end angle traversed from one stroke reversal to the other; the sinusoid uses a ±34.5° half-range, not ±69°. The rig uses mean offsets of 5.5° (forewing) and 17.5° (hindwing), β≈60°, and the 180° hovering hindwing lead. Its maximum translational angular rate is `π Φ n` (about 7,807°/s for Φ=69°, n=36 Hz). This is still a sinusoidal kinematic approximation. It does **not** implement the separate wing pitch/flip rotation in Eq. (7), which changes angle of attack near stroke reversal; the paper's modeled peak pitch rate of 20,000°/s is not the same quantity as the translational stroke rate. Spanwise deformation, unsteady aerodynamic forces and moments remain unimplemented. For the house sparrow, a two-channel left/right animation can use the published takeoff frequency only when the caller explicitly supplies visual stroke amplitude and plane angle; those are tagged as caller-configured, not measured species values.

`test_wingbeat.py` verifies data-driven setup, four-wing phase offsets, periodic advance, deterministic replay and rejection of incomplete profiles. `test_dragonfly_cfd_lookup.py` verifies exact table reproduction, within-phase interpolation, body-drag provenance, per-wing coefficient reconciliation, force-balance residuals, zero-drag handling, endpoints and refusal to extrapolate. This still does not make either species flyable.

### Pitch-flip / stroke-reversal driver

`aircraft/wildlife/wing_pitch.py` implements the separate rotational degree of freedom using Wang–Sun (2005) Eq. (7). It consumes the selected CFD point's `alpha_d` and `alpha_u`, together with the paper's model reference values (U=2.5\,\mathrm{m/s}), (c=0.0081\,\mathrm{m}), `Delta tau_r=3.36`, and flip axis at 24% chord from the leading edge. The schedule uses the integrated half-cosine rate pulse:

[
\psi(s)=\psi_0+\Delta\psi\left(s-\frac{\sin(2\pi s)}{2\pi}\right),
\qquad
\dot\psi(s)=\frac{\Delta\psi}{T_r}\left(1-\cos(2\pi s)\right),
\]

where (s\in[0,1]), (T_r=\Delta\tau_r c/U), and the peak physical pitch rate is (2|\Delta\psi|/T_r). The code distinguishes three values: physical chord pitch (psi), the acute plane angle min(psi, 180°-psi), and signed angle of attack relative to the active stroke direction. A separate dragonfly kinematics study defines alpha=psi on downstroke and alpha=180°-psi on upstroke. Therefore the physical pitch endpoints are psi_d=alpha_d and psi_u=180°-alpha_u, not simply the two acute angles themselves. During a flip, the acute plane angle remains distinct from the stroke-relative signed AoA; both are returned independently. This explicit convention reproduces approximately 20,209°/s for the paper's approximate alpha_d=50°, alpha_u=20° calibration example. It is a kinematic interpretation of the model, not a measured Aeshna juncea wing-pitch time history.

The rig centers each rotation window on a stroke reversal and offsets the hindwing using the selected forewing/hindwing phase difference. It returns physical pitch, the acute plane angle, signed stroke-relative angle of attack, pitch rate, stroke direction, flip progress and the assumed pitch-axis chord station. It does not model wing torsion, flexible deformation, hinge inertia, passive rotation, aerodynamic moment or force production.

Sources: [Wang and Sun (2005), Eq. (7), reference values and 24%-chord flip axis](https://doi.org/10.1242/jeb.01852); [dragonfly wing/body kinematics study (2018), downstroke/upstroke alpha–psi convention](https://doi.org/10.1038/s41598-018-19237-w). The model's 20,000°/s setting is a reference assumption informed by measurements on other dragonflies, not a direct A. juncea measurement.

`test_wing_pitch.py` checks Eq. (7) integration, zero-rate endpoints, peak rate, upstroke/downstroke angle mapping, phase-shifted fore/hind flips, and periodicity.

The four-wing translation/pitch composition now lives in `aircraft/wildlife/dragonfly_kinematics.py`. `DragonflyKinematicRig.from_cfd_point()` creates both subsystems from one selected advance-ratio and hindwing-phase case, then samples all four wings against one simulation clock. The caller cannot accidentally combine a 90° forward-flight CFD phase for pitch with a 180° hover phase for translation. Each channel returns the translation pose and the physical pitch/acute-plane/signed-AoA state side by side. This is still a kinematic animation frame, not a force-based model.

`test_dragonfly_kinematics.py` verifies the 180° hover case, a 90° non-hover CFD phase override, synchronized time advancement, and rejection of unsupported phase values or mismatched frequencies. The full pipeline test does not validate aerodynamic force, structural response or actual FlightGear rendering.

### One-cycle kinematics export

`aircraft/wildlife/export_dragonfly_kinematics.py` samples a complete wingbeat cycle and writes a deterministic JSON asset for downstream visualization. It accepts one published Wang–Sun advance ratio and one of the four tabulated hindwing phase differences, and emits per-frame translation position/rate plus physical pitch, acute plane angle, signed stroke-relative AoA, pitch rate, reversal state and the 24%-chord pitch-axis station for fore-left, fore-right, hind-left and hind-right wings.

Example:

```bash
cd aircraft/wildlife
python3 export_dragonfly_kinematics.py \
  --advance-ratio 0.30 \
  --hindwing-phase-deg 90 \
  --frames-per-cycle 144 \
  --output /tmp/aeshna-juncea-forward-kinematics.json
```

The JSON header carries dataset identifiers, DOI/URL provenance, selected CFD case, frequency, cycle period, sample interval and non-flight-dynamics limitations. It is a prescribed kinematics/animation export—not an FDM state history, CFD re-simulation, lift/thrust calculation, or measured flight envelope. `test_export_dragonfly_kinematics.py` checks repeatable one-cycle sampling, four-wing completeness, shared fore/hind phase selection, CLI output and explicit limitations.

### Dimensional scaling of published mean CFD coefficients

Wang and Sun define their mean vertical/thrust coefficients with the normalization
`0.5 * rho * U^2 * (S_f + S_h)`. Their model values are (U=2.5\,\mathrm{m/s}), (S_f=3.81\,\mathrm{cm^2}) and (S_h=5.26\,\mathrm{cm^2}), where each area is explicitly the planform area of **one** forewing or **one** hindwing. The code stores the combined reference area (9.07\times10^{-4}\,\mathrm{m^2}) separately from Grabow–Rüppell's population-level total wing-area samples.

`aircraft/wildlife/dragonfly_force_scale.py` converts one selected CFD table estimate to newtons only when the caller supplies an explicit fluid density. It reports the force scale per coefficient, forewing/hindwing forces, the combined forewing-plus-hindwing vertical/thrust forces on the paper's coefficient basis, the body-drag proxy, the target coefficient force and balance residuals. The reference area is fixed to the published coefficient basis; the API intentionally rejects caller area overrides because multiplying the unchanged published coefficient by a different area would alter the force incorrectly. The caller supplies density only. It preserves the paper's central symmetry-plane description and applies **no extra symmetry multiplier**. This is dimensionalization of published mean coefficients, not a time-resolved aerodynamic model or a validated whole-animal load result. Output names explicitly say 'paper basis'; the right-half-domain/mirror convention must be reconciled before connecting these values to a body FDM.

Example:

```python
from pathlib import Path
from dragonfly_force_scale import dimensionalize_cfd_point

forces = dimensionalize_cfd_point(
    Path("species-profiles.json"),
    air_density_kg_m3=1.2,  # caller-supplied scenario density
    advance_ratio=0.30,
    hindwing_phase_difference_deg=90.0,
)
print(forces.combined_fore_hind_vertical_force_on_paper_basis_n,\n      forces.combined_fore_hind_thrust_force_on_paper_basis_n)
print(forces.symmetry_note)
```

The supplied density in this example is an input assumption, not a value measured by Wang and Sun or by the *A. juncea* morphology studies. `test_dragonfly_force_scale.py` verifies the fixed coefficient basis, explicit density scaling, rejection of area overrides, and preservation of the cross-species drag proxy/symmetry caveat.
The helper also exposes a cross-check against Norberg's reported 754 mg *A. juncea* individual. At \(\rho=1.2\,\mathrm{kg/m^3}\), the coefficient target implies 4.592 mN. The full-body mass weighs 7.394 mN; half of that is 3.697 mN. Thus the same paper-basis target is 0.621 of full-body weight but 1.242 of half-body weight. The implied density required to reconcile the target is 1.932 kg/m³ under the full-body interpretation and 0.966 kg/m³ under the half-body interpretation. The paper says only the right side of the symmetry plane is computed and the left wing is represented by central mirroring, but it does not explicitly state whether its reported force coefficients/weight target have already been postprocessed to a whole-animal value. The helper exposes both comparisons and applies no symmetry multiplier. Until that force-domain bookkeeping is reconciled, the dimensional values are diagnostic paper-basis quantities only—not validated whole-animal forces or loads for an FDM.

Source: [Wang and Sun (2005), Eqs. (3)–(5), model geometry and symmetry method](https://doi.org/10.1242/jeb.01852).




### Twilight ecology reference

- [The bat–bird–bug battle (2018), Royal Society Open Science](https://pmc.ncbi.nlm.nih.gov/articles/PMC5936944/) used high-resolution lidar to monitor insects and vertebrate aerial activity simultaneously. It reported dusk/dawn activity peaks, a 37-minute insect/bat peak offset at its study site, and twilight insect-hunting behavior by swallows. Treat these as site-specific observations, not universal constants.
- [Pavey (2001), Biotropica — bat diet and twilight foraging](https://www.online-keys.net/sciaroidea/2000_/Pavey_2001_bat_diet.pdf) discusses bats exploiting twilight peaks of small flies, winged termites/ants and some diurnal insects, including dragonflies.
- Starling twilight insect-foraging is included as a configurable behavior profile to test against local observations and species-specific references; the cited lidar study's bird observations were primarily swallows, not starlings.

## 7. FlightGear source findings and implementation decision

- FlightGear's `FGAIStatic` is explicitly a static object. It is suitable for perched/resting models, not flying wildlife.
- `FGAIAircraft` has waypoint/target-speed/heading/altitude AI movement. It is useful for traffic-like ambient routes but is still an AI kinematic path controller, not a bird/insect biomechanical FDM.
- FlightGear's `FGModelMgr` places and updates scenery models through `/models/model[]` property nodes. It is a rendering/placement service, not an FDM.
- FlightGear's UFO model is controlled by a special FDM that derives speed from throttle and directly advances attitude/position. It is explicitly unsuitable and will not be reused.
- The appropriate scalable route is a new wildlife agent subsystem (or isolated testable wildlife dynamics library) for ambient force-based agents, plus individual JSBSim aircraft packages for flyable species.

Source references:
- [FlightGear AI manager](https://github.com/FlightGear/flightgear/blob/next/src/AIModel/AIManager.cxx)
- [FlightGear AI aircraft controller](https://github.com/FlightGear/flightgear/blob/next/src/AIModel/AIAircraft.cxx)
- [FlightGear static AI object](https://github.com/FlightGear/flightgear/blob/next/src/AIModel/AIStatic.cxx)
- [FlightGear dynamic model placement manager](https://github.com/FlightGear/flightgear/blob/next/src/Model/modelmgr.cxx)
- [FlightGear UFO flight model](https://github.com/FlightGear/flightgear/blob/next/src/FDM/UFO.cxx)
- [Cosmic JSBSim generator precedent](https://github.com/CosmicIndustries/fgfs-mga/blob/audit/fix-carrier-demo-ci/aircraft/next-gen/tools/fdmgen.py)

