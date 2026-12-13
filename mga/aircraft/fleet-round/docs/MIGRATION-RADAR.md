# Cosmic Industries / FlightGear Migration Radar

**Project:** CosmicIndustries/fgfs-mga  
**Audit branch:** audit/fix-carrier-demo-ci  
**Primary runtime target:** ROCK 5B+, FlightGear 2024.1.7  
**Last consolidated update:** 2026-12-13

This is the cross-workstream index for the ongoing FlightGear audit, avionics, fleet, board reliability, and wildlife work. Keep it updated whenever a major implementation, migration, test gate, or newly discovered blocker changes state.

## Status legend

- **GREEN — source/CI gate passed:** repository/static/automated checks passed. This does not imply simulator, board, or hardware validation.
- **AMBER — in progress:** design, code, or source-level fix exists; integration or relevant verification remains.
- **RED — confirmed blocker/regression:** a specific failure needs resolution before the track can advance.
- **GREY — research/backlog:** scoped and documented, but implementation has not begun.

## Current radar

| Workstream | Status | What is now in the branch | Next gate / dependency |
|---|---|---|---|
| FlightGear 2024.1.7 + SimGear patch stack | **AMBER** | Upstream pins documented; launcher and sound patches audited; launcher network requests now have timeouts and streaming body caps; map tiles validate image data and check atomic cache writes; unified-diff hunk integrity validator added. | Apply both patches cleanly to the pinned source trees; build FlightGear/SimGear for the ROCK board; verify network behavior on Qt version shipped there; run runtime regression and sound tests. |
| Launcher, QML, preflight and map | **GREEN / AMBER** | Latest confirmed green CI includes generated installer consistency, shell syntax, launcher/control/FFB/Qt checks. METAR, satellite and map-tile transfers were changed from progress-only limits to incremental readyRead draining into capped buffers. | Re-run CI after the latest streaming-cap patch; compile Qt/C++; test timeout, redirect, bad image, oversize response, stale cache and cancellation on board. |
| Board test/install safety | **GREEN / AMBER** | Shared flock/noclobber mismatch addressed with exact owner tokens; runtime test wrappers and aircraft installers now coordinate a shared lock; child/batch helpers pass the exact token; CI static check rejects global pkill fgfs and checks lock lifecycle. | Run the complete test queue on ROCK 5B+; test SIGINT/SIGTERM and power interruption; verify restore paths for Nasal/autosave; inspect lock cleanup after forced termination. |
| Next-gen JSBSim fleet | **AMBER** | Eleven standalone JSBSim result logs exist; second-pass review found false-green criteria: top-speed is a one-sided minimum despite 'about' targets, top() records peak Mach rather than a steady-state envelope, takeoff PASS only gates structural strike, trim() does not confirm convergence, and the carrier arrestor test injects wire capture at touchdown. Details: [Second-pass realism audit](SECOND-PASS-REALISM-AUDIT.md). | Correct acceptance semantics with sourced tolerances; require steady-state Mach/altitude/fuel checks; separate takeoff clearance from performance; verify trim convergence; label scripted arrestor capture as post-capture mechanics until hook/wire geometry is tested. |
| Existing MGA fleet (Archer, Arrow, Seminole, Decathlon, Citabria, AT series) | **AMBER** | Existing JSBSim/YASim aircraft and cockpit packages audited. Archer/Arrow/Seminole POH deltas and ground-roll differences are documented; several aircraft were started in FG, not all fully flown against book performance. | Re-run full fleet round on the board, including climb/cruise/stall/approach/landing, engine-out and failure cases; investigate PA-28 ground-roll excess and FG crash/core reports. |
| G1000 / FG1000 / Archer EIS | **AMBER** | Existing panel confirmed as native FG1000-based, not true NXi. PA-28-specific publisher adds the missing CHTDegF mapping; source and built copies are checked in CI; installer copy lists updated. | Validate live CHT against JSBSim in FlightGear; trace all EIS data, power gating and startup/reload behavior; review interface startup order and EIS controller defaults. |
| Seminole dual-engine EIS | **GREY** | The stock FG1000 generic publisher and EIS controller are single-engine. The current Seminole remains PFD-only/G500 stand-in; this limitation is documented. | Design a two-engine publisher plus a controller/page that consumes separate left/right engine records; verify each value independently before enabling MFD. |
| G1000 NXi / Black Square / TDS / Sky4Sim references | **GREY** | MSFS-specific sources and integrations identified; source/license boundaries documented. Sky4Sim is treated as an EFB UX reference, not a FlightGear plug-in. | Implement FlightGear-native EFB and avionics features; do not port MSFS-restricted source or rely on SimConnect/TDS SDK. |
| Garmin AXIS / G2000 PRIME / G3000 PRIME | **GREY** | Garmin product families separated into different aircraft/UX capability profiles; AXIS onboard weather-radar limitation documented. | Translate modular display, synoptic, smart checklist, window management and route-what-if concepts into Panel Studio configuration profiles. |
| Cloud immersion / weather radar | **AMBER** | CloudSurf/A339X reviewed with portability/license boundaries; native FG WX/RDR-160/Primus display assets, thunderstorm-object WXR layer and RainViewer tile overlay catalogued; radar2 confirmed tactical/RWR. A synthetic beam/range/attenuation solver, WGS-84-to-ENU scenario adapter, four-property FlightGear Generic Protocol UDP XML feed + loopback receiver, vector SVG PPI renderer and one-shot PPI CLI now exist. The UDP receiver binds only to IPv4 loopback, validates sender and payload, and the end-to-end path joins UDP snapshot → geographic scenario → synthetic scan → SVG. XML, payload, CLI and PPI tests pass in hosted CI; no scalar rain/snow-to-dBZ conversion is used. | Validate XML protocol against a live FlightGear instance and measure packet rate/age on ROCK 5B+; integrate a native radar controller/display and validate scenario truth. Keep Telnet diagnostic-only because its listener is wildcard-bound unless firewall-restricted. Separately runtime-test legacy WXR assets and prototype independent OSG cloud immersion with strict particle/frame budgets. No live weather feed or native cockpit radar display is implemented. |
| Wildlife fleet — ambient + flyable birds/insects | **AMBER** | Deterministic spatial-hash ambient steering; source-backed sparrow and Aeshna juncea profiles; sex-separated morphology loader; Eq. (6) translation and Eq. (7) pitch-flip composed into one four-wing frame; one-cycle JSON export; explicit density-based scaling of Wang–Sun mean CFD coefficients on the paper's reference-area basis, with symmetry caveat and no guessed multiplier. This is not a time-resolved force model or whole-animal load validation. Aeshna cyanea >10 m/s remains a non-transferable comparator; A. juncea empirical speed limits remain unset. | Verify force-scale tests; reconcile symmetry/whole-animal force accounting and validate unsteady force/moment/hinge dynamics; obtain species-specific measured envelopes; build flyable JSBSim prototypes only after validation; connect ambient rendering/LOD and twilight food-web scenarios on ROCK 5B+. |
| Wildlife game theory | **GREEN / AMBER** | Python primitives for vigilance volunteer's dilemma, Hawk-Dove contest, foraging expected utility, seeded softmax action choice, pursuit/evasion risk; unit tests run in CI. | Calibrate payoff functions with species/ecology references; connect behavior selection to live agent goals without overriding flight dynamics. |
| Wildlife collision / impact physics | **AMBER** | Standalone swept-sphere time-of-impact and translational point-impact solver with restitution, Coulomb friction, momentum conservation, energy loss and average force; unit tests added. | Confirm latest CI; add contact-point rotational impulses, mesh/component collision, species injury and aircraft-specific damage adapters; model propeller strike and engine ingestion separately; runtime test. |
| Audio DSP / watchdog | **AMBER** | CamillaDSP direction standardized; watchdog can detect/recover certain stuck states in a fake ALSA test harness. Physical HDMI freeze cause and real-device recovery remain unknown. | Reproduce on board with kernel/PipeWire logs; verify ALSA pointer behavior, recovery and surround routing on the actual HDMI device. |
| Saitek Cyborg Evo Force / FFB driver | **AMBER** | Temporary driver loader and installer/rollback checks exist; no permanent boot changes are intended by the temporary test path. | Compile/load against the actual ROCK kernel, verify HID binding and real force output at minimum gain, then test disconnect/reconnect and unload rollback. |
| Panel Studio / Flight Asset Foundry / Panel Trainer | **AMBER** | Prior design requirements captured: design-first QML, 2D/3D panel transforms, SVG instruments, lazy thumbnails, aircraft catalog and interactive system training. | Reconcile current working tree and build state; verify every aircraft panel loads; add transform persistence and live property-bound instrument previews. |
| Multi-monitor FlightGear startup | **AMBER** | Startup requirements recorded: disable fullscreen initially, set both displays explicitly, stretch window over combined display area and launch automatically. | Test actual monitor geometry, DPI/scaling, window manager restore and startup order on ROCK/Mint configuration. |

## Cross-track dependency graph

    Pinned FlightGear + SimGear source
               |
               +--> launcher/QML/network build and runtime checks
               |
               +--> base simulator + FGData package verification
                           |
                           +--> FG1000 / aircraft-specific EIS
                           |         +--> Archer live CHT verification
                           |         +--> Seminole dual-engine EIS
                           |
                           +--> JSBSim wildlife FDM prototypes
                           |         +--> ambient reduced-order dynamics
                           |         +--> collision/impact subsystem
                           |
                           +--> weather truth / cloud layers
                                     +--> cloud-immersion renderer
                                     +--> spatial reflectivity field
                                                 +--> weather radar

## Immediate priority order

1. **Apply and build the pinned patch stack.** The current branch's hosted source/static CI is green; apply both FlightGear and SimGear patches to the pinned source trees, then run the Qt/C++ build and networking checks on the ROCK board.
2. **Board-safe test pass.** Run the revised lock protocol on the ROCK board with interruption and restore tests before any long fleet runtime queue.
3. **Archer EIS validation.** Confirm live CHT and trace the remaining EIS fields; then decide whether the FG1000 startup-order difference needs a fix.
4. **Finish the existing aircraft baseline.** Rerun the JSBSim suites and complete the in-simulator performance/handling matrix before extending the aircraft fleet.
5. **Wildlife vertical slice.** Ambient steering, sex-separated Aeshna juncea morphology, typed SI loader, Eq. (6) translation, Eq. (7) pitch-flip, a one-clock four-wing rig and cycle JSON exporter now exist. Do not transfer the congener's >10 m/s value to A. juncea. Next establish reference-area/density/symmetry conventions and couple the prescribed kinematics to a validated unsteady aerodynamic force/moment model, then add wing/hinge dynamics and species-specific measured performance envelopes before packaging a flyable six-DOF JSBSim bird/insect.
6. **Weather vertical slice.** The synthetic training PPI now has an outbound Generic Protocol UDP position feed; verify its XML/feed against live FlightGear, then keep it visibly synthetic until a spatial, physically grounded weather truth source exists.

## Latest branch and CI checkpoint

- Pull request: [#14 — FlightGear audit: launcher, fleet safety, avionics, weather and wildlife](https://github.com/CosmicIndustries/fgfs-mga/pull/14)
- Branch: `audit/fix-carrier-demo-ci`
- Latest code head: `a1d7072ca916efbb76aa73eb3a65c4ac5b218ba7`.
- Comparison with `main`: 303 commits ahead, 0 behind; 90 changed files.
- The one-cycle four-wing kinematics exporter is covered by CI. Its first run exposed one omitted JSON field (`translation_phase_deg` in the nested pitch record); this has been added so consumers can compare the pitch and translation phases per wing.
- The latest force-scaling change adds `dragonfly_force_scale.py`: callers supply `air_density_kg_m3`; the helper applies (0.5\rho U^2(S_f+S_h)) using the Wang–Sun reference (U=2.5\,\mathrm{m/s}) and (S_f+S_h=9.07\times10^{-4}\,\mathrm{m^2}), unless an explicitly sourced area override is provided.
- The force helper returns per-wing/total mean vertical and thrust forces, body-drag proxy, target support force and residuals. It applies no extra symmetry multiplier; the source's right-side computation/central mirroring treatment is attached to each result. This is coefficient dimensionalization only, not a time-resolved aerodynamic force model or proof of whole-animal load accounting.
- The initial force-scale CI failure was a string assertion that did not match the exact source symmetry note; the assertion now checks the exact stored note. Latest Launcher push/PR and PR FFB checks are running on this head.
- The combined four-wing rig at `73a052` previously passed push/PR Launcher and PR FFB, including the 180° hover and 90° forward-flight phase cases.
- A. juncea still has no directly measured cruise/max-speed envelope. Wang–Sun's 0–3.08 m/s values are CFD incoming-flow cases; Aeshna cyanea's >10 m/s value remains a non-transferable congener comparator.
- The 24-row Wang–Sun CFD lookup retains per-wing/total coefficients, the *Sympetrum sanguineum* drag proxy and force residual diagnostics: 23/24 within the vertical iteration goal; 17/24 within the approximate body-drag goal.
- SonarCloud remains unverified on the current head; the last known New Code Reliability/Security ratings were C on an older PR revision. The ROCK 5B+ runtime remains pending; no live simulator or board checks have been performed.

## Evidence discipline

For every row, preserve four separate evidence levels:
1. **Documented:** source/research or architecture note exists.
2. **Static:** source, XML, patch, or shell invariants pass.
3. **Automated:** CI/unit/FDM test passes under its stated environment.
4. **Runtime/hardware:** actual FlightGear build and ROCK 5B+ hardware test passes.

Never promote an item to runtime/hardware complete because its static or hosted CI check passed. Update this radar when evidence changes, not simply when code is committed.
