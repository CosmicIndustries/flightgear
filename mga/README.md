# MGA FlightGear integration

The MGA project is maintained in the pinned submodule `mga/fgfs-mga`:

- Repository: https://github.com/CosmicIndustries/fgfs-mga
- Pinned source commit: `603ec5fbcdea5e834be0c950fbd1092bdac0198d`
- Submodule branch for deliberate updates: `main`

This keeps the complete board-oriented project and its history intact instead of copying its 30 MB aircraft asset set, launcher, board tooling, FFB driver, weather/wildlife models, and world/scenery experiments into FlightGear's core source tree. The FlightGear `next` branch remains the authoritative home for core C++ and FSDP.

## Checkout

From a FlightGear clone:

```sh
git submodule update --init --recursive
```

For a fresh clone, use:

```sh
git clone --branch next --recurse-submodules https://github.com/CosmicIndustries/flightgear.git
```

The submodule is pinned to a specific commit by the gitlink. Updating it is a deliberate source change: fetch the desired `fgfs-mga` commit, update the gitlink, review the resulting submodule diff, and run the MGA integration workflow.

## Project layout

Inside `mga/fgfs-mga/`:

- `aircraft/fleet-round/` and `aircraft/next-gen/`: aircraft, fleet tooling, cockpit catalogues, flight tests, and validation standards.
- `aircraft/wildlife/`: ambient-agent models/behavior, flight research, species profiles, and model assets.
- `aircraft/weather/`: FlightGear telemetry adapter and weather/radar training tools.
- `world/scenery/`: elevation fusion, OSM forest interpretation, forest LOD, horizon calculations, and bounded tile-request planning.
- `launcher/`, `ffb-driver/`, `aeonwave/`, and related directories: the ROCK 5B+ launcher, board profiles, input/FFB and sound tooling.

The historical `flightgear-2024.1.7/` patch/build directory remains in the submodule as provenance for the pinned 2024.1.7 board build. Those patches are not blindly applied to this newer `next` source tree.

## FSDP relationship

FSDP itself remains in FlightGear core:

- packet and StatePayload codecs: `src/MultiPlayer/fsdp.{cxx,hxx}`
- reliable control/content framing: `src/MultiPlayer/fsdp_control.{cxx,hxx}`
- normative wire/schema/session/content documents: `docs/networking/`
- cross-language vectors and C++/Python conformance tests: `test_suite/unit_tests/Network/`

The MGA wildlife model maps to FSDP `WorldDomain::AmbientLife = 12`. Deterministic flock/insect/school aggregates map to `ComponentKind::PopulationField = 15`; individual replicated animals use the existing Pose/Motion/Behavior and profile-bound Appearance/Animation/Lighting schemas. Species models and immutable behavior/species profiles belong on the reliable content plane, not inside high-rate State datagrams.

See [FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md](../docs/networking/FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md) for the full mapping and the current implementation boundary.

**Important:** this repository integration does not claim that FSDP is connected to live FlightGear multiplayer transport. The current FSDP packet/schema codecs and semantic validators are implemented and tested, while runtime transport, authority/session plumbing, content resolution, and property-tree application remain separate work items.
