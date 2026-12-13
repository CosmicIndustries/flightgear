# FSDP integration mapping for the MGA wildlife and world stack

**Status:** source pin and schema integration reference; experimental.  
**FSDP baseline:** the existing v1 codecs, schema registry, PopulationField conformance vector, and C++ semantic validator on FlightGear `next`.  
**MGA source:** `mga/fgfs-mga`, pinned at `603ec5fbcdea5e834be0c950fbd1092bdac0198d`.

## 1. Scope and boundary

The MGA project is attached to FlightGear through a Git submodule so its board tooling, aircraft assets, weather adapter, wildlife simulation, and world/scenery research remain versioned together. This document defines how its wildlife/world state relates to the already-existing FSDP v1 schema.

It does **not** claim a completed live multiplayer integration. FSDP's packet/state codecs and schema semantic validation are implemented. The FlightGear/FGMS socket transport, secure QUIC session runtime, authenticated identity/authority resolution, immutable content resolver, and simulation-thread property application are still outside the implemented codec boundary. The existing FSDP implementation guide remains authoritative for those limitations.

## 2. Ambient-life mapping

The normative registry already defines:

- `WorldDomain::AmbientLife = 12`
- `ComponentKind::Pose = 1`
- `ComponentKind::Motion = 2`
- `ComponentKind::Appearance = 4`
- `ComponentKind::Animation = 5`
- `ComponentKind::Lighting = 6`
- `ComponentKind::Behavior = 14`
- `ComponentKind::PopulationField = 15`

| MGA source concept | FSDP representation | Replication intent |
|---|---|---|
| Ambient flock, insect cloud, school, or herd | AmbientLife / PopulationField | Aggregate descriptor; clients deterministically derive member placement and local motion from the same profile and seed |
| Individual bird/insect that must be independently tracked | AmbientLife / Pose + Motion + Behavior | Separate entity with source/entity authority and component-scoped freshness |
| Individually flyable or controllable animal | Above plus Controls when explicitly authorized | Never infer control authority from the species or entity profile |
| Animal model/texture and animation profile | Appearance + Animation + Lighting | Profile-bound local rendering references; immutable bytes travel through the reliable content plane |
| Species and behavior profile | Immutable content object resolved by hash | The datagram carries hashes/IDs, not the full profile or model asset |

For large ambient populations, PopulationField is the preferred representation. Do not send every sparrow or insect as an independent high-rate network entity. Individual entities are reserved for animals that are independently observable, flyable, controllable, or otherwise require their own authority/freshness state.

## 3. PopulationField field contract

The PopulationField schema-v1 component is the existing 12-field descriptor:

| Field ID | Name | Wire type | MGA mapping / rule |
|---:|---|---|---|
| 1 | SpeciesProfileHash | Bytes[32] | SHA-256 of the immutable species profile object resolved from an authorized content manifest |
| 2 | Count | UInt32 | Aggregate population count; further limited by the selected local simulation budget |
| 3 | DistributionGeometry | UInt16 | Sphere (1) or Cylinder (2) |
| 4 | CenterLatitude | Float64 | WGS-84 geodetic latitude in degrees |
| 5 | CenterLongitude | Float64 | WGS-84 geodetic longitude in degrees |
| 6 | BaseAltitudeM | Float64 | WGS-84 ellipsoid altitude in metres |
| 7 | TopAltitudeM | Float64 | Upper altitude bound in metres; strictly greater than base |
| 8 | RadiusM | Float64 | Positive horizontal radius in metres |
| 9 | DensityPerKm3 | Float32 | Finite positive density |
| 10 | DeterministicSeed | UInt64 | Shared seed for deterministic member placement/initialization |
| 11 | ValidFromUsec | UInt64 | Simulation-time validity start |
| 12 | ExpiresAtUsec | UInt64 | Simulation-time expiry; strictly greater than start |

The `ambient-population` StatePayload fixture in `FSDP_CONFORMANCE_VECTORS.json` already exercises this complete domain/component/field layout. Its non-zero profile hash is a deterministic test value; it does not resolve to a real asset or prove session authorization.

## 4. Mapping from the MGA wildlife model

The source `aircraft/wildlife/ambient.py` implements bounded local agent behavior and integration. Its `PopulationBudget` and candidate-visit ceilings are local resource controls, not protocol maxima or measured ROCK 5B+ frame-time guarantees.

Rules for a future runtime adapter:

1. Select aggregate populations from the local species/behavior profile and the region-of-interest budget.
2. Resolve the exact immutable species profile bytes and calculate/verify their SHA-256 content identity. Never substitute a display name or an unverified profile hash.
3. Convert the aggregate center to WGS-84 geodetic latitude/longitude and WGS-84 ellipsoid altitude. The local `AmbientAgent.position_m` tuple is not self-describing; it MUST NOT be copied directly into geodetic Pose fields. A local NED/entity-local state requires an explicit reference anchor and transform.
4. Choose Sphere or Cylinder consistently with the schema's geometry constraints. For a Sphere, the top-minus-base altitude span must equal two times the radius within 1 cm. For a Cylinder, the altitude interval and horizontal radius are independent.
5. Use a deterministic seed and simulation-time validity interval shared by participating peers. Do not use wall-clock timestamps for expiry.
6. Enforce the local species profile's maximum population/work budget before serialization. The schema's broad Count bound is not permission to allocate or simulate that many agents on constrained hardware.
7. Authenticate and authorize the source/entity/session before accepting the update; apply validated state through a bounded handoff to the simulation thread, not directly from a network callback.

The current MGA population defaults are conservative ceilings intended for resource budgeting. Target-hardware profiling is still required before describing those values as a verified ROCK 5B+ performance envelope.

## 5. Individual flyable wildlife

When an animal must be individually replicated, use an AmbientLife entity with:

- Pose in WGS-84 geodetic, ECEF, or a declared local NED/entity-local frame with its required anchor.
- Motion for translational velocity, angular rate, and acceleration using the registry's complete field layout.
- Behavior for an immutable behavior-profile hash, behavior-state ID, optional group ID, channels, and simulation-time validity.
- Appearance/Animation/Lighting for immutable model/livery/profile hashes and locally interpreted channels.
- Controls only when a participant has explicit authority to control that entity.

The current MGA source contains flyable/ambient model assets and local behavior/aerodynamic research. This source pin does not by itself bind those assets to a running FlightGear multiplayer entity, nor does it convert research-only aerodynamic coefficients into validated JSBSim flight models. The individual-agent property/animation adapters remain a separate implementation task.

## 6. World scenery and content distribution

The MGA `world/scenery/world_tile_streaming.py` planner produces bounded, curvature-aware global/AOI tile requests; it does not download, page, or render terrain. Its geographic keys and AOI priorities are planning metadata. A future scenery adapter must map them to the selected FlightGear scenery/terrain paging and immutable content stores.

The world/locale/scenery and wildlife model/profile assets belong to the FSDP reliable content-distribution plane (WorldContent and content manifests), not to high-rate State datagrams. The receiver must verify hashes, format/profile identifiers, dependencies, and authorization before making those assets available to Pose/Appearance/Behavior state.

## 7. Conformance and validation

The integration workflow checks out the pinned submodule and runs its wildlife and world/scenery unit suites. The existing FSDP codec workflow validates the C++17 codec, C++ semantic tests, Python reference codec, and language-neutral fixtures. These checks establish source integrity and schema-level conformance; they do not establish live peer interoperability, real-time transport behavior, FlightGear property mapping, or target-board performance.

## 8. Implementation status

| Item | Status |
|---|---|
| FSDP packet and StatePayload codec | Implemented; experimental |
| AmbientLife / PopulationField schema and semantic validation | Implemented |
| Language-neutral PopulationField fixture | Implemented |
| MGA aircraft/weather/wildlife/world source pin | Implemented by this integration |
| Wildlife/world Python tests in FlightGear CI | Added by this integration |
| Species/profile hash resolution against authenticated content manifests | Specified; runtime resolver not implemented |
| Adapter from MGA ambient simulation to FSDP payloads | Not implemented |
| Live QUIC/UDP multiplayer transport and FGMS relay | Not implemented |
| Network-to-simulation-thread application and authority enforcement | Specified; runtime integration not implemented |
| ROCK 5B+ end-to-end performance validation | Not run by hosted CI; target board benchmark required |
