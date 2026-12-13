# Cloud immersion, precipitation, and airborne weather-radar reference

**Target:** FlightGear 2024.1.7 / ROCK 5B+  
**Status:** source audit and architecture only; no CloudSurf port or operational weather radar is claimed complete.

## 1. Reference add-ons

### CloudSurf — FlightSim.to 117893

[Product page](https://flightsim.to/addon/117893/cloudsurf-fly-through-clouds)  
[Source repository](https://github.com/Whisperb0x/cloudsurf)  
[License](https://github.com/Whisperb0x/cloudsurf/blob/main/LICENSE.md)

CloudSurf v1.1 is an MSFS 2024 WASM module plus toolbar panel. Its key visual technique is to spawn soft cloud effects at fixed world locations ahead of the aircraft, so they move past the windscreen and wings. It also generates a wing-wisp effect, scales density/brightness/quantity against the simulator's cloud-density report, uses cloud-layer bounds when the user has opened its panel, and offers an automatic effect budget intended to keep frame rate within approximately 10% of the pre-cloud baseline. It removes its puffs behind the aircraft and fades remaining forward puffs after leaving cloud.

Important limitations reported by the developer:
- MSFS 2024 only; the effect uses the 2024 WASM VFX API and is not compatible with MSFS 2020.
- The simulator reports the cloud the aircraft is in, not the complete cloud volume ahead. CloudSurf therefore synthesizes puffs in front of the aircraft rather than reading a full volumetric cloud field.
- Aircraft-light glow is experimental and the developer says it does not yet work reliably.
- The panel must be opened at least once per flight to read cloud-layer tops/bases.
- Some users report visible artificial puff spawning, poor integration in dark cloud, occasional performance costs and freezing.

#### Licensing boundary

CloudSurf's complete repository—including source, effects, materials, textures and documentation—is CC BY-NC-SA 4.0. That license prohibits commercial use and requires ShareAlike for adaptations. Do **not** copy its C++ source, textures, VFX XML, panel code or derivative work into Cosmic Industries' project without separate written permission and a license compatible with the intended distribution. We can study the published behavior and independently implement a FlightGear-native system with independently authored assets and code.

### A339X Weather Radar — FlightSim.to 57937

[Product page](https://flightsim.to/addon/57937/a339x-weather-radar-for-headwind-simulations-a330)

This is an MSFS aircraft compatibility mod for the Headwind A330-900 development version. The description says it adds the default Asobo A320neo weather-radar functionality to the Headwind A330. It is not a new radar simulation engine.

The cockpit SYS selector routes the radar to one display:
- SYS 1: captain-side weather radar.
- SYS 2: first-officer-side weather radar.

The listed package is version 1.0, approximately 254 KB, published and updated about three years before the current audit. The page's comments report breakage on later Headwind A330 builds, MSFS 2024, display initialization, and even battery-voltage side effects. These are user reports rather than controlled reproductions, but they make this a poor dependency for our project.

**Reusable ideas:** aircraft-specific system integration, independent captain/FO display routing, clear SYS 1/SYS 2 selection, and keeping radar controls separate from the display renderer. Do not port its MSFS/Asobo aircraft files into FlightGear.

## 2. What FlightGear 2024.1.7 exposes

The pinned FlightGear source was inspected at commit `7241807173248abd838e2ab11337fbc5b2ae20b0`.

### Cloud layers

`FGEnvironmentMgr` binds the following cloud-layer fields under `/environment/clouds/layer[i]`:
- `elevation-ft`
- `thickness-ft`
- `transition-ft`
- `coverage`
- `coverage-type`
- `visibility-m`
- `alpha`

The sky owns the cloud-layer objects and the renderer builds cloud fields using these definitions. These values describe cloud decks, not an airborne radar's three-dimensional precipitation reflectivity.

### Precipitation

The `FGPrecipitationMgr` consumes:
- `/environment/rain-norm`
- `/environment/snow-norm`
- `/environment/temperature-degc`
- `/environment/dewpoint-degc`
- `/environment/wind-from-heading-deg`
- `/environment/wind-speed-kt`

It computes a precipitation top from cloud-layer coverage/elevation or boundary-layer entries, then enables or suppresses the rendered rain/snow around the aircraft's altitude. It can also read an externally supplied precipitation level via:
- `/environment/params/use-external-precipitation-level`
- `/environment/params/external-precipitation-level-m`

**Critical limitation:** `rain-norm` and `snow-norm` are scalar environment intensities, not a georeferenced, range-resolved reflectivity field and not calibrated dBZ. Mapping a single scalar to every radar pixel would produce a decorative global precipitation overlay, not a weather radar simulation.

FlightGear's Basic Weather documentation also describes weather being applied across the world rather than providing localized storm cells. A localized radar therefore needs a spatial data source or a dedicated synthetic storm-volume model.

### Particle-system caution

FlightGear's legacy XML particle-system documentation warns that the existing system has historical rendering/scene-graph limitations and has been considered fragile and a candidate for replacement. Do not assume that copying CloudSurf's visual effect into a legacy aircraft `<particlesystem>` block is a robust high-count solution. Prototype the renderer against the pinned build first; a custom OSG/scene-graph subsystem or instanced shader-driven geometry is the preferred long-term direction if the native particle implementation cannot meet performance and lifecycle requirements.

## 2A. Existing FlightGear radar assets discovered in FGData

A second source pass found that FlightGear is **not starting from zero**. The FGData `next` tree contains several historical radar displays and weather-overlay paths:

- `Aircraft/Instruments/wxradar.xml` is a layered instrument display. Its target layers read properties under `/ai/models/thunderstorm[0]/radar/` and show range-limited storm symbols, range rings and storm altitude. This is a texture/property-driven display tied to a thunderstorm AI model; it is not a general 3-D reflectivity-volume scanner.
- `Aircraft/Instruments-3d/RDR-160/` includes an RDR-160 display, radar XML and wx-radar hotspot UI. Its image layer is driven by `/instrumentation/radar/switch`, status and range properties.
- `Aircraft/Instruments-3d/primus-1000/MFD/radar.xml` provides a texture-layer radar page in the Primus 1000 MFD. The inspected XML switches a radar data texture layer from an instrument property; it does not itself calculate weather returns.
- `Aircraft/Instruments-3d/radar2/radar2.nas` is a **tactical target / RWR radar**, not weather radar. It sweeps azimuth and tracks AI aircraft, carriers and multiplayer targets, with B-scan/PPI-like display positions and closure-rate calculations. It is a useful example of scan timing and target presentation, but its target model and physics are not precipitation.
- `Nasal/canvas/map/WXR.lcontroller.nas` queries `/instrumentation/wxradar/storm[]`, computes distance to storm centers and uses a nominal 3-degree beam-width calculation against storm top altitude, then places storm symbols on the map. This is a storm-location overlay, not volumetric reflectivity sampling.
- `Nasal/canvas/map/WXR_live.symbol.nas` reads the public RainViewer map timestamp and downloads a radar tile around the aircraft. It updates approximately every 600 simulator seconds, saves the tile as an image and places/rotates it on the map. This is a **datalink/mosaic overlay** (with external-service latency/coverage), not an onboard antenna sweep.

**Updated feasibility conclusion:** FlightGear already provides useful presentation and integration scaffolding: legacy WX indicator textures, a storm-object map layer, a timestamped RainViewer weather tile overlay, and a separate tactical radar scan implementation. What remains missing for a modern, flight-testable onboard weather radar is a trustworthy scan-ready reflectivity field plus a weather-specific antenna/beam sampling path. We should reuse the display/controller conventions where licensing and code compatibility allow, but keep weather radar and tactical target radar as separate subsystems.

## 3. Separate the two weather features

### A. Cloud immersion (visual-only)

Purpose: improve visual motion cues inside cloud without changing meteorology.

Proposed FlightGear design:
1. Read aircraft position, air-relative velocity, cloud occupancy/density, cloud-layer base/top, camera mode and ground elevation.
2. Maintain a bounded pool of world-positioned soft cloud elements in a deterministic volume ahead/around the aircraft.
3. Move elements through the camera frustum by integrating aircraft-relative motion; never teleport or move the aircraft to create the effect.
4. Constrain elements to actual cloud-layer bounds and fade them at layer exits.
5. Add a wing-adjacent wisps effect as a separate optional layer.
6. Enforce minimum AGL, low-speed and paused-state guards; suppress runway/fog effects.
7. Use an adaptive particle budget based on measured frame time, with a hard cap and an explicit Performance/Balanced/Quality setting.
8. Keep this renderer strictly visual: it must not alter cloud base/top, precipitation, visibility, turbulence or the FDM.

Do not copy CloudSurf code/assets under its NC-SA license. Independently author the effect and use the reference only to define desired behavior. Start with a small static prototype and measure fill-rate, draw calls, memory and frame-time cost on the ROCK 5B+ before adding wing wisps.

### B. Weather radar (meteorological display)

Purpose: simulate an airborne radar's directional scan of precipitation reflectivity.

A credible radar requires a georeferenced weather volume, not merely cloud density or the current scalar rain intensity. Proposed data contract for each cell:
- geodetic position or local ENU grid coordinates;
- altitude/elevation and cell size;
- reflectivity in dBZ (or a documented synthetic reflectivity value);
- precipitation/hydrometeor class;
- data time, source, quality and age;
- optional attenuation/icing/turbulence metadata when a source actually supports it.

Initial implementation should have two clearly labelled modes:
- **TRAINING / SYNTHETIC:** deterministic instructor-created storm cells with known truth fields and seeded scenario variation.
- **DATALINK / MOSAIC:** a gridded weather product with visible timestamp, age/latency, geographic coverage and source. This is not an instantaneous onboard radar scan and must not be drawn as one.

Antenna/radar model:
- sweep azimuth and selected tilt through a defined beam width;
- sample the volume by range gate;
- apply range-dependent attenuation and shadowing only when supported by the model;
- include terrain/ground-clutter returns as a distinct class;
- apply antenna stabilization relative to aircraft attitude;
- model gain, mode, range, tilt, scan rate, standby/test and display freeze;
- render the return in the selected PFD/MFD/radar page using a documented dBZ color scale.

Do not derive dBZ from `rain-norm` until the simulator supplies a calibrated precipitation-rate model. If synthetic data is used, label it as synthetic and use known storm-cell truth values.

## 3A. Implemented synthetic radar reference solver

A first standalone reference implementation now exists under `aircraft/weather/`:

- `radar.py` defines validated `StormCell` and `RadarConfig` inputs in a local east/north/up frame.
- `scan_azimuth()` calculates a heading-relative azimuth cut, finite horizontal/vertical beam footprint, range-gate overlap, and strongest-cell return.
- `sweep_volume()` creates repeatable ordered azimuth cuts for a plan-position indicator (PPI) or training scan.
- The solver integrates simple two-way attenuation through intersected precipitation cells and preserves hydrometeor/cell identity in each return.
- `test_radar.py` checks north/east geometry, off-axis rejection and beamwidth, tilt/vertical intersection, two-way attenuation, repeatability, hydrometeor labels and invalid input.

This is a **synthetic training reference solver only**. It is not connected to FlightGear, does not ingest live weather, is not calibrated to a radar manufacturer's transfer function, and is not validated for operational use. Its cells are idealized vertical cylinders with constant dBZ and attenuation; it omits terrain clutter, pulse/Doppler processing, side lobes, refractivity, antenna stabilization, polarization, hydrometeor microphysics and complete attenuation/shadowing physics. CI only checks the reference mathematics and invariants. The next task is to compare the generated gates against hand-calculated test vectors, then add deterministic scenario authoring and a FlightGear property adapter.

## 4. Garmin flight-deck reference mapping

The Garmin product families on the general-aviation display catalogue are different equipment profiles, not interchangeable versions of one gauge:

| Garmin family | Project reference/use |
|---|---|
| AXIS | Highly integrated display/GPS/NAV-COM/audio capability; useful reference for modular equipment packaging and compact piston cockpit layout |
| G3X Touch | Experimental/certificated single-engine piston touchscreen display profile |
| TXi | Higher-performance piston/turbine touchscreen display profile |
| G1000 NXi | Integrated PFD/MFD with optional/aircraft-dependent weather radar and datalink products |
| G2000 / G2000 PRIME | High-performance piston/electric integrated touchscreen flight-deck profile |
| G3000 PRIME | Turbine/advanced-air-mobility integrated flight-deck profile with multi-display window management, synoptics, smart checklists and higher-level automation |

The G1000 NXi can present both **onboard weather radar** (when a compatible GWX unit is installed) and **datalink weather** such as NEXRAD/FIS-B. These are different products and data paths:
- Onboard radar: directional antenna scan of nearby precipitation reflectivity.
- Datalink weather: received/mosaicked weather imagery, with source/latency and coverage limitations.

The FlightGear implementation should model those as separate layers and modes. Do not imply that a NEXRAD mosaic is an active onboard radar return.

## 5. Validation matrix

### Cloud immersion
- Clear air: no puffs.
- Thin/broken/overcast decks: density responds gradually and repeatably.
- Enter/exit cloud: no popping, no lingering cloud objects ahead after exit.
- Layer base/top: effect remains inside the layer and reacts correctly during climbs/descents.
- On ground/taxi: no cloud puffs or wing fade.
- Pause, replay, reset and teleport: no stale particle pool or detached effects.
- Camera mode and multi-monitor: stable depth, orientation and visibility.
- Performance profiles: bounded particles and frame-time budget; confirm on ROCK 5B+.

### Weather radar
- Clear air and cloud-without-precipitation: no precipitation return.
- Stratiform precipitation and convective cells: correct location, range and relative intensity.
- Tilt sweep: returns move/vanish according to sampled volume, not screen animation alone.
- Range and gain: correct range-gate behavior and color scaling.
- Terrain and ground clutter: distinguish ground returns from weather.
- Attenuation/shadowing: verify with known cells and known source data.
- Data age: show stale/missing data clearly; never present stale radar as live.
- Dual displays: independent SYS 1/SYS 2 routing and state.
- Power/bus: standby or test when the aircraft's electrical model says the radar is unpowered.
- Scenario replay: deterministic synthetic weather with repeatable truth.

## 6. Development sequence

1. Add a data-source abstraction for weather volumes. First implement a deterministic synthetic training volume with documented test vectors.
2. Create a simple 2D radar sweep visualization and validate coordinate/range/tilt math without connecting aircraft switches.
3. Add the 3D cell volume, beam sampling, attenuation and terrain clutter in separate tested increments.
4. Add the radar controller/interface and power/routing states for the Archer trainer first; do not claim a real aircraft carries a specific Garmin radar model without aircraft configuration evidence.
5. Prototype cloud immersion as a separate effect subsystem with a small particle budget. Do not reuse the legacy particle system at scale until the pinned build is verified.
6. Integrate the weather display into Panel Studio and the native FG1000 map/page architecture, preserving source, time, mode and synthetic/data-link status.
7. Add Sky4Sim-inspired EFB weather, map and document functions as a separate companion surface; it is not the onboard radar engine.

## References

- [CloudSurf FlightSim.to page](https://flightsim.to/addon/117893/cloudsurf-fly-through-clouds)
- [CloudSurf source](https://github.com/Whisperb0x/cloudsurf)
- [CloudSurf license](https://github.com/Whisperb0x/cloudsurf/blob/main/LICENSE.md)
- [A339X weather-radar compatibility mod](https://flightsim.to/addon/57937/a339x-weather-radar-for-headwind-simulations-a330)
- [FlightGear weather documentation](https://wiki.flightgear.org/Weather)
- [FlightGear particle-system limitations](https://wiki.flightgear.org/Particle_system)
- [FlightGear 2024.1.7 precipitation manager](https://github.com/FlightGear/flightgear/blob/7241807173248abd838e2ab11337fbc5b2ae20b0/src/Environment/precipitation_mgr.cxx)
- [FlightGear 2024.1.7 environment manager](https://github.com/FlightGear/flightgear/blob/7241807173248abd838e2ab11337fbc5b2ae20b0/src/Environment/environment_mgr.cxx)
- [Garmin AXIS announcement](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-unveils-axis-a-new-generation-of-highly-integrated-flight-displays/)
- [Garmin G1000 NXi feature overview](https://www.garmin.com/en-US/blog/aviation/announcement-garmin-introduces-g1000-nxi-next-generation-integrated-flight-deck/)
- [Garmin G2000 PRIME announcement](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-unveils-g2000-prime-integrated-flight-deck/)
