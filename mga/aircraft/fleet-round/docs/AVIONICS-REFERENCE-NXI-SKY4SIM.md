# Avionics reference: G1000 NXi, Black Square, and Sky4Sim

**Scope:** FlightGear/MGA fleet project in `CosmicIndustries/fgfs-mga`. This note separates reusable FlightGear work from Microsoft Flight Simulator (MSFS)-only products and code.

## Findings

### 1. Existing FlightGear implementation

The current PA-28 glass-panel work uses FlightGear's native **FG1000** implementation as a display engine. It is not a native Garmin G1000 NXi.

Relevant project files:

- `aircraft/fleet-round/built/PA28/Models/Cosmic-G500/g1000.xml` — Archer GDU 1040 PFD bezel/model, scaled to 85%.
- `aircraft/fleet-round/built/PA28/Models/Cosmic-G500/g1000-t.xml` — Archer trainer PFD bezel/model, scaled to 78%.
- `aircraft/fleet-round/built/PA28/Models/Cosmic-G500/g500.xml` — G500 stand-in using the FG1000 display model.
- `aircraft/fleet-round/built/PA28/Models/Cosmic-G500/glass.nas` — creates 1024x768 canvases with mipmapping; loads FG1000 and GenericInterfaceController; attaches PFD device 1 and optional MFD device 2; contains the G5 paused-update workaround and Archer transponder automation.
- `aircraft/fleet-round/tools/round3/g1000_view_test.sh` — visual/runtime inspection harness for the Archer display and canvas textures.
- `aircraft/fleet-round/README.md` — round-3 panel history and known fidelity limitations.

The Arrow and Seminole G500 are currently a single FG1000 PFD display stand-in; their engine instruments remain separate panel gauges. The Archer gets PFD + MFD, and the trainer adds a compact mechanical six-pack.

### 2. FlightGear's native FG1000 source and integration guidance

The FlightGear FG1000 is already a Canvas/Nasal avionics system. Its existing architecture includes MFD page groups, controllers, map layers, softkeys, and an Emesary messaging boundary between the avionics and simulator state. The generic interface adapts route manager, GPS, navigation, NAV/COM and single-piston-engine data. Multi-engine aircraft need an aircraft-specific EIS publisher/interface adapter.

Reference:
- [FlightGear FG1000 architecture and integration notes](https://wiki.flightgear.org/FG1000)
- [FlightGear G1000 configuration guide](https://wiki.flightgear.org/G1000)

**Integration-order item to test:** the project currently calls `GenericInterfaceController.start()` before it creates the `FG1000` instance. FlightGear's guide says to instantiate/start the FG1000 first and start the interface afterward, because the interface publishes data the display needs during initialization. Do not reorder blindly: capture current property/log output, change order on a test branch, then compare PFD/MFD data and startup behavior.

### PA-28 EIS audit and CHT correction (2026-12-13)

The FGData source was inspected directly at [FGDATA mirror / FG1000](https://github.com/robwor/fgdata/tree/next/Aircraft/Instruments-3d/FG1000). The stock `FG1000.nas` loads the C182T EIS class and `EIS-C182T.svg` by default whenever a custom EIS class is not supplied. The stock `GenericEISPublisher.nas` is explicitly a **single-engine** publisher. Its property map sends RPM, manifold pressure, bus voltage/current, engine hours, fuel flow, oil pressure/temperature and normalized EGT, but it does not publish `CHTDegF`.

The C182T EIS page nevertheless draws a CHT pointer and cylinder marker from `engineData.CHTDegF`. The stock EIS controller sanitizes a missing `CHTDegF` field to `0`, so the Archer's default EIS can show a zero CHT indication even while JSBSim exposes the engine's `/engines/engine[0]/cht-degf` property. FlightGear's JSBSim bridge maps the piston CHT output to this standard property. This is a data-publisher omission, not an engine-model omission.

**Applied fix in the audit branch:**
- Added `tools/round3/g500/GenericEISPublisher-PA28.nas`, a PA-28-specific derivative of the stock GPL FG1000 publisher with a `CHTDegF` property map to `/engines/engine[0]/cht-degf`.
- Added the same file to the built Archer package at `built/PA28/Models/Cosmic-G500/GenericEISPublisher-PA28.nas`.
- Updated both source and built `glass.nas` to redirect only the `GenericEISPublisher` interface to that file when `/cosmic/glass/mfd` is true. The Archer TX enables this flag; the trainer inherits its Archer set file. The Arrow and Seminole G500 stand-ins do not enable the MFD and continue to use the stock interface.
- Added `test_eis_publisher.py` and a GitHub Actions step to verify source/built asset parity, publisher mapping, loader redirection order, and aircraft configuration.

**Remaining EIS limitations:**
- This fixes CHT source publication only. The Archer still uses the default C182T EIS class/SVG, and each displayed field still needs a live property trace and comparison against the Archer's electrical/engine packet.
- The stock generic publisher supplies a synthetic engine-hours fallback of 157.0 when engine hours are absent. Do not treat that as a real tach or airframe logbook value.
- The generic publisher maps both main and essential bus voltage to the same `/systems/electrical/volts` property and both battery current labels to the same `/systems/electrical/amps` property. Those are not independent bus measurements.
- The Seminole currently sets `/cosmic/glass/mfd=false` and uses only the single FG1000 PFD as a G500 stand-in. The native EIS controller assumes one engine, and its generic publisher sends one engine record. A true Seminole EIS needs a twin-engine publisher, a corresponding controller/page model that consumes both engine records, and independent left/right property validation. Do not simply turn on the MFD and reuse the Archer EIS.
- Runtime verification of the CHT correction is still pending on the ROCK 5B+ build. The static CI check confirms wiring and file parity, not correct rendering or live values.

References:
- [FG1000 default EIS and generic publisher sources](https://github.com/robwor/fgdata/tree/next/Aircraft/Instruments-3d/FG1000/Nasal)
- [FlightGear JSBSim engine property bridge, 2024.1.7](https://github.com/FlightGear/flightgear/blob/2024.1.7/src/FDM/JSBSim/JSBSim.cxx)
- [FlightGear engine properties reference](https://github.com/FlightGear/flightgear/blob/next/docs-mini/README.properties)

### 3. Microsoft G1000 NXi source mirror: reference only

Microsoft's [MSFS avionics source mirror](https://github.com/microsoft/msfs-avionics-mirror) contains the Working Title G1000 NXi implementation. Relevant source areas include:

- `src/workingtitle-instruments-g1000/html_ui/PFD/`
- `src/workingtitle-instruments-g1000/html_ui/MFD/`
- `src/workingtitle-instruments-g1000/html_ui/Common/`
- `src/garminsdk/` — shared Garmin avionics logic
- `src/sdk/` — MSFS avionics framework

**Critical licensing boundary:** the mirror's LICENSE includes an addendum that restricts the source and derivative works to use in Microsoft Flight Simulator. It must not be copied, ported, or compiled into FlightGear. Use the source only to understand high-level feature behavior and screen organization. Implement the FlightGear equivalent using FlightGear's own FG1000/Canvas/Nasal systems or independently authored code.

Reference: [Microsoft mirror LICENSE](https://github.com/microsoft/msfs-avionics-mirror/blob/main/LICENSE).

### 4. Black Square and TDS GTNXi are a separate MSFS integration path

TDS documents virtual-cockpit integration for MSFS add-on aircraft and lists **Black Square Commander 114** among supported aircraft. The Black Square Turbine Duke manual also documents selecting TDS GTN Xi 750/650 avionics through its tablet options. These are GTN Xi GPS integrations, not a G1000 NXi PFD/MFD replacement.

References:
- [TDS GTNXi virtual-cockpit compatibility](https://tdssim.com/gtnxivcintegration)
- [Black Square Turbine Duke manual](https://downloads.justflight.com/products/JFF003870/BKSQ_TurbineDukeManual.pdf)

Treat the Black Square/TDS path as MSFS-specific and independent from the FlightGear build. Do not assume the TDS integration SDK, aircraft modules, or GTNXi package can be loaded by FlightGear.

### 5. Sky4Sim is an MSFS EFB reference, not a FlightGear plug-in

Sky4Sim Pad NG is an in-simulator MSFS electronic flight bag. Its published feature set includes airport and navaid information, map filters, flight planning and navigation logs, simulator/live weather, PDF documents/charts, a pilot book/flight log, and flight-plan exchange with aircraft avionics. The documentation exposes an internal Sky4Sim server and SimConnect connection status. The FAQ explicitly says it is MSFS-exclusive and not compatible with X-Plane or DCS.

References:
- [Sky4Sim product overview](https://sky4sim.com/)
- [Sky4Sim Pad NG feature list](https://sky4sim.com/sky4sim-pad-free/)
- [Sky4Sim NG documentation](https://sky4sim.com/sky4sim-ng-documentation/)
- [Sky4Sim FAQ / compatibility](https://sky4sim.com/faq/)

Do not try to install Sky4Sim into FlightGear. Use it as a UX/functionality reference for a separately implemented **Cosmic EFB** in the FlightGear project.

### 6. Garmin G3000 PRIME: advanced flight-deck workflow reference

G3000 PRIME is a separate integrated flight deck from the G1000 NXi and the TDS GTN Xi. Garmin's public material describes a multi-display architecture (14-inch primary display units and 7-inch secondary display units in the original product announcement), multi-touch input, split/full-screen primary and multifunction windows, quick-access app bars, map-context radial menus, graphical flight-plan editing, and a window manager with display presets. The PC-12 PRO release material also describes interactive engine/electrical indications, system synoptics, CAS-linked smart checklists, status-aware checklist items, emergency-return setup, taxiway routing, and integrations with PlaneSync, Connext and Data Comm.

References:
- [Garmin G3000 PRIME product page](https://www.garmin.com/en-US/aviation/prime/)
- [Garmin G3000 PRIME press release](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-unveils-its-new-industry-leading-integrated-flight-deck-g3000-prime/)
- [Garmin G3000 PRIME for the PC-12 PRO](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-g3000-prime-unveiled-as-integrated-flight-deck-for-the-new-pilatus-pc-12-pro-aircraft/)

This is a **behavior and UX reference only**. The public sources found here describe features and supported aircraft configurations, not a public source-code SDK for reproducing the G3000 PRIME. Do not present an independent FlightGear implementation as actual Garmin G3000 PRIME avionics.

#### FlightGear feature mapping

| G3000 PRIME concept | FlightGear project implementation |
|---|---|
| Primary / multifunction / secondary display windows | Panel Studio multi-display layout manager; independent PFD, MFD and control-display canvases |
| Quick-access app bar and display presets | Persistent cockpit task bar; saved panel layouts by aircraft and phase of flight |
| Map radial menu | Click/touch map context menu for airport, airspace, weather, navaid and route actions |
| Interactive engine/electrical indications | Data-bound indications that open the relevant systems synoptic or control page |
| Synoptics and electronic system control | Read-only systems diagrams first; controllable switches only where the aircraft model actually exposes that system |
| CAS-linked smart checklists | Checklist rows keyed to alert state and live property predicates; show verified, incomplete or unavailable |
| Modified flight plan / what-if comparison | Separate draft route model with distance, time, fuel and performance deltas before committing to FlightGear route manager |
| Taxiway routing / 3D SafeTaxi | Airport surface map and route overlay using available airport geometry; label unavailable or incomplete surface data |
| PlaneSync / Connext-style exchange | Local EFB-to-sim route and log exchange; do not imply Garmin cloud connectivity |
| Autoland / ESP / emergency descent / emergency return | Training-only scenario modules, initially advisory or instructor-triggered; not coupled to real aircraft systems or represented as certified safety automation |

#### Development priority

1. Reuse the project's Qt Quick/QML direction for a separate **Flight Deck Workspace** that can host multiple instrument surfaces, control pads and EFB windows without tying the EFB UI to the aircraft 3D model.
2. Build the shared property/data adapter first. Each instrument reads typed simulator state; write actions go through validated command handlers with aircraft-specific availability checks.
3. Add system synoptics and checklist-state predicates before high-level automation. This gives the trainer immediate learning value while avoiding unsafe or fictitious system behavior.
4. Add map context actions and route draft/compare. Only commit a route when the pilot confirms it.
5. Treat safety automation as discrete training scenarios with conspicuous simulated status and instructor control. The ROCK 5B+ project is a simulator/training system, not a certified avionics product.

## FlightGear native source map (checked against the upstream FG1000 guide)

The authoritative path for this simulator is the **FGData FG1000**, not the MSFS avionics mirror:

- Upstream directory: [FGData / Aircraft / Instruments-3d / FG1000](https://gitlab.com/flightgear/fgdata/-/tree/next/Aircraft/Instruments-3d/FG1000)
- Main startup: `Nasal/FG1000.nas`
- MFD and page framework: `Nasal/MFD.nas`, `Nasal/PageGroupControllers.nas`, `Nasal/FG1000/`
- Aircraft data boundary: `Nasal/Interfaces/GenericInterfaceController.nas`
- Engine-data publishing: `Nasal/Interfaces/GenericEISPublisher.nas`
- Engine information page templates: `EIS/` and `MFDPages/`
- Display models: `GDU104X/`

The upstream guide describes the FG1000 as an emulation based on the Cessna NAVIII G1000 pilot guide. Existing pages/functionality include PFD instruments, active flight plan, Direct-To, nearest airports, airport/runway/frequency information, NAV/COM, navigation map, traffic map, and checklists. It is an extensible base, not a complete reproduction of the latest NXi product.

**Important source-order nuance:** the upstream FG1000 guide explicitly says to start the FG1000 before starting the generic interface (the interface publishes initialization data the displays consume), but one of its longer example snippets shows the interface being started before the FG1000 instance is created. The current Cosmic `glass.nas` starts `GenericInterfaceController` before calling `FG1000.getOrCreateInstance()`. Treat this as a testable integration-order discrepancy, not a guaranteed bug. Test both orders on a dedicated branch and compare startup status, emitted Emesary data, PFD fields, MFD pages, reload/reset, and paused launch before adopting a change.

### Aircraft-specific EIS work

- **Archer TX:** build a dedicated PA-28 EIS and data publisher using actual FlightGear engine, fuel, electrical, and air-data properties. Check every displayed value against the matching aircraft configuration. Avoid mixing calculated, static, and live values without identifying them.
- **Seminole:** implement a twin-engine EIS publisher that sends independent left/right values. The upstream generic EIS publisher is not sufficient as-is for multi-engine data. Include left/right RPM, manifold pressure, fuel flow/quantity, oil pressure/temperature, alternator/bus status and annunciations only where the aircraft system exposes real properties.
- **Arrow / G500 stand-in:** retain the current G500-style PFD stand-in, but avoid presenting the FG1000 PFD as a complete G500 NXi simulation.
- **Panel Studio:** make the PFD, MFD/EIS, standby instruments, avionics control pad, and EFB separate composable panel assets. Preserve per-aircraft property adapters and layout variants rather than forking display logic for every aircraft.

## Sky4Sim integration pattern

Sky4Sim documentation describes a local internal server, a SimConnect connection to MSFS, and the ability to open the pad in a normal browser on a second monitor. This is a useful architectural pattern for **Cosmic EFB**:

- Keep the EFB UI in a separate Qt Quick/QML or browser surface.
- Connect it to FlightGear through a local, typed adapter (property tree / documented local protocol), not through MSFS SimConnect.
- Expose simulator connection state, data freshness, and last update time visibly.
- Keep route editing in a draft model until the pilot confirms transfer to the simulator route manager.
- Allow offline airport, checklist, aircraft document and route access; mark network weather/charts as unavailable when offline.

References:
- [Sky4Sim Core UI: Start Server and SimConnect status](https://sky4sim.com/core-ui-general-tab/)
- [Sky4Sim NG documentation](https://sky4sim.com/sky4sim-ng-documentation/)

## Black Square / TDS integration behavior

Black Square aircraft provide a useful configuration-management reference: cockpit tablet options select primary/secondary avionics combinations, and supported aircraft can switch between PMS and TDS GTN Xi implementations. TDS publishes a virtual-cockpit integration page and SDK access path for MSFS add-on developers. This is an integration pattern, not portable FlightGear code.

References:
- [TDS GTNXi virtual-cockpit compatibility and developer SDK contact](https://tdssim.com/gtnxivcintegration)
- [Black Square Piston Duke manual: avionics selection and TDS GTNXi integration](https://downloads.justflight.com/support/manuals/BKSQ_PistonDukeManual_PrinterFriendly.pdf)

For Cosmic aircraft configuration, use the same *concept*—saved avionics profiles and modular primary/secondary equipment—but define FlightGear-native implementations and property adapters. Do not assume the TDS SDK, SimConnect, or the MSFS aircraft modules work in FlightGear.

## Cloud immersion, weather radar, and Garmin flight-deck families

### CloudSurf: visual IMC immersion reference

[CloudSurf on Flightsim.to](https://flightsim.to/addon/117893/cloudsurf-fly-through-clouds) is a Microsoft Flight Simulator 2024 add-on. The published description says it spawns soft visual cloud effects at fixed world positions around and ahead of the aircraft while it is in cloud; cloud count/density/brightness follow the simulator's cloud density; it builds the effect on entry, fades after exit, constrains particles to weather layer bounds when those are known, and offers an adaptive-FPS setting and performance presets. Its author states that MSFS reports the cloud the aircraft is currently in, not the future cloud volume ahead, so the effect can only infer the approach to a layer and can show puffs appearing in advance. It is a visual-immersion layer, not a cloud physics or weather-generation engine.

Source code: [Whisperb0x/cloudsurf](https://github.com/Whisperb0x/cloudsurf). **License is CC BY-NC-SA 4.0** for source, effects, materials, textures and docs; third-party textures carry separate terms. Do not copy, port or derive Cosmic commercial assets from this code or textures. We can study the public feature behavior and independently implement an original FlightGear effect system without copying its code, node graphs or assets.

**FlightGear design mapping:**
- Keep the simulator's weather engine authoritative. Read the current cloud state, coverage, density, layer base/top and flight path; do not modify the weather to make the effect appear.
- Build an optional visual-immersion module with its own procedural or independently authored cloud particle assets. Place effects in world coordinates so the aircraft moves through them; apply smooth entry/exit fades and hard ground clearance limits.
- Use separate settings for effect density, particle scale, entry ramp, fade-out, maximum alive particles, spawn distance and adaptive frame-time budget. Include an immediate off switch and diagnostics.
- Where the weather engine cannot expose cloud-volume samples ahead, do not pretend the effect knows the actual cloud edge. Label any anticipatory particles as an artistic preview; default them off or constrain their range.
- Ensure this feature does not replace the base cloud renderer, METAR/TAF data or any instrument weather display.

### A339X Weather Radar: aircraft integration reference

The [A339X weather-radar add-on](https://flightsim.to/addon/57937/a339x-weather-radar-for-headwind-simulations-a330) is described as adding the default Asobo A320neo weather-radar functionality to the Headwind A330-900 Development Version. Its instructions place a package in the MSFS Community folder and use a WX Radar SYS selector: SYS 1 for the captain display and SYS 2 for the first-officer display. The listing credits pazzini256 and points back to the original FBW A320 radar mod. This is an aircraft-specific adaptation/integration example, not a portable radar engine. The page is old and community reports include compatibility/functional issues; it should be treated as a historical implementation reference, not a guaranteed current MSFS 2024 component.

**FlightGear design mapping:**
1. Create a simulator-level weather-radar data service; individual aircraft screens should subscribe to it rather than each implement radar calculations.
2. Separate the display controller from the data source: captain and copilot displays can select independent display/range/tilt modes while sharing the underlying scan result, where the aircraft configuration supports that architecture.
3. Build a scan model with range, tilt, beam width, sweep timing, gain, precipitation classification, attenuation and shadowing. Keep the output deterministic and inspectable for training.
4. Never infer precipitation reflectivity from cloud coverage alone. Cloud layers and precipitation are distinct weather fields.
5. Display provenance and limitations: simulation-derived, scenario-generated, externally sourced, stale, or unavailable. Do not label basic METAR precipitation as a genuine airborne radar scan.

### FlightGear weather inputs and the radar feasibility boundary

The current FlightGear weather documentation describes two weather engines. Basic Weather defines cloud layers using coverage, base altitude and thickness and exposes precipitation conditions. Advanced Weather uses local weather tiles (documented as 40 × 40 km²) and can build spatially varying weather scenarios. In the FGData source, METAR interpolation writes rain intensity to `/environment/rain-norm` and snow intensity to `/environment/snow-norm`; cloud layer elevation, thickness and coverage are maintained separately under `/environment/clouds/layer[]`. The Advanced Weather package has detailed cloud definitions and tile parameters, but a scan-ready, spatially resolved radar-reflectivity volume was not established by this source audit.

**Implementation consequence:** a first FlightGear weather display can show precipitation state, cloud-layer context, and scenario-relative hazards with clear labels. A more convincing radar training mode requires an independent 3-D weather-cell/reflectivity model or a validated spatial field exposed by the weather engine. It must not turn a single global `rain-norm` value into a fake, localized radar image.

References:
- [FlightGear Weather](https://wiki.flightgear.org/Weather)
- [FlightGear Advanced Weather](https://wiki.flightgear.org/Advanced_weather)
- [FGData METAR interpolation source](https://github.com/robwor/fgdata/blob/next/Environment/metarinterpolator.xml)
- [FGData cloud-layer and cloud-type source](https://github.com/robwor/fgdata/blob/next/Environment/cloudlayers.xml)
- [A339X weather-radar add-on page](https://flightsim.to/addon/57937/a339x-weather-radar-for-headwind-simulations-a330)

### Garmin product-family map for Panel Studio

Garmin's flight-deck category is not one interchangeable system. Treat each family as a different design target and aircraft configuration profile:

| Garmin family | Aircraft / role reference | FlightGear / Panel Studio use |
|---|---|---|
| **AXIS** | Modular touchscreen displays for certified/experimental/LSA piston singles and twins; optional EIS; select 11.6-inch variants combine IFR GPS, NAV/COMM and audio-panel functions. | The closest reference for a configurable Archer/Arrow/Seminole piston cockpit and modular display/radio/audio equipment. Implement capabilities as aircraft configuration, not assumed universal hardware. |
| **G3X Touch** | Experimental and smaller-aircraft touchscreen PFD/MFD and engine-data ecosystem. | Small-aircraft layout and configurable instrument stack reference. |
| **TXi** | Retrofit PFD/MFD/EIS family for piston, turboprop and jet aircraft; multiple display sizes and orientations. | Retrofit-style modular panel and independent EIS display reference. |
| **G1000 NXi** | Integrated PFD/MFD flight deck with navigation, traffic/weather overlays, procedures, and optional onboard weather radar capability depending on installation. | Existing FlightGear FG1000 is the direct software base; our current implementation remains an approximation, not native NXi. |
| **G2000 PRIME** | New 2026 integrated flight deck for high-performance piston and electric aircraft; touch-first PDU/SDU architecture, window management, smart checklists, system synoptics and flight-plan what-if tools. | Advanced piston/electric cockpit interaction and multi-display workspace reference. |
| **G3000 PRIME** | Integrated flight deck for Part 23 turbine, defense and advanced-air-mobility aircraft. | Turbine/advanced-aircraft multi-display, synoptics, checklists and automation UX reference. |

**AXIS weather-radar nuance:** Garmin's current support answer says AXIS does not support onboard weather radar at this time; its dedicated weather app can display ADS-B weather, and Garmin recommends a GTN Xi when onboard radar capability is needed. The G1000 NXi, by contrast, has optional weather-radar capabilities on supported installations. Do not model AXIS as automatically having an onboard radar merely because it has a weather page.

References:
- [Garmin flight decks and displays](https://www.garmin.com/en-US/c/aviation/general/flight-decks-displays/)
- [Garmin AXIS announcement, 8 July 2026](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-unveils-axis-a-new-generation-of-highly-integrated-flight-displays/)
- [Garmin AXIS radar support](https://support.garmin.com/en-US/?faq=Qb3ya5a9SY35z2ZWiPRbuA)
- [Garmin AXIS weather display support](https://support.garmin.com/en-US/?faq=mk9kTkH8PK1xcAyiIXYug8)
- [Garmin G2000 PRIME announcement, 16 July 2026](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-unveils-g2000-prime-integrated-flight-deck/)
- [Garmin G3000 PRIME](https://www.garmin.com/en-US/aviation/prime/)
- [Garmin G1000 NXi features](https://www.garmin.com/en-US/blog/aviation/announcement-garmin-introduces-g1000-nxi-next-generation-integrated-flight-deck/)
- [Garmin TXi display family](https://www.garmin.com/en-US/newsroom/press-release/aviation/garmin-introduces-its-largest-txi-touchscreen-flight-display-yet/)

## Recommended FlightGear implementation sequence

1. **Stabilize existing FG1000 integration.** Verify startup ordering, PFD/MFD data population, canvas mipmapping, paused startup, reset behavior, and avionics power gating.
2. **Build an aircraft-specific data adapter.** Archer: engine/fuel/airdata and G1000 configuration. Seminole: dual-engine EIS publisher and independent engine values. Keep simulator system properties as the source of truth.
3. **Increase native FG1000 feature coverage.** Prioritize flight-plan page and edits, nearest airports/VOR/NDB, procedure/approach selection where supported by FlightGear navdata, map layers, timers, and checklists. Label any simulated/estimated behavior clearly.
4. **Build a separate Cosmic EFB.** Qt Quick/QML interface with a map, airport details, frequencies, route sheet, METAR/TAF, PDF/checklist viewer, and flight log. Connect to FlightGear through a documented local property-tree interface; keep EFB state separate from flight-model state.
5. **Keep NXi/GTNXi fidelity claims honest.** The project can provide an NXi-inspired training interface, but should not be described as a certified or fully accurate Garmin NXi simulation without feature-by-feature validation.

## Validation gates

- PFD and MFD start reliably on cold start, reload, reset, and paused launch.
- No silent fallback where a required data source is absent; expose a status property and log the missing adapter.
- Engine indications are independently driven for each engine on the Seminole.
- Flight-plan edits round-trip between the EFB and FlightGear route manager without duplicate or stale waypoints.
- METAR/TAF timestamps and source are visible; real-world weather is not silently substituted for simulator weather.
- Every feature is classified as native simulator data, derived value, static reference data, or training-only approximation.

## Panel Studio universal import and trainer contract

The FG1000 work is one source family, not the definition of Panel Studio. The universal catalog must also import the custom next-gen Canvas suite, HUD/HMD/XVS, nav/TSD, engine/system pages, standby/analog instruments and uncrewed operator stations. Each trainable component receives a matching trainer and deterministic data fixture.

See:
- [Panel Studio universal cockpit and trainer integration contract](PANEL-STUDIO-UNIVERSAL-COCKPIT-SPEC.md)
- [Strict flight-model and cockpit validation standard](STRICT-FLIGHT-TEST-AND-VALIDATION-STANDARD.md)

The Panel Studio application source is not present in this FlightGear repository, and the ROCK 5B+ device was offline during this audit. These documents define the import contract and inventory; they do not claim the separate Panel Studio UI has already been integrated.
