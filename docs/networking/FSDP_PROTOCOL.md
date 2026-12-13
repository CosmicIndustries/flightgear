# Flight State Datagram Protocol (FSDP)

**Status:** Experimental v1 packet codec implemented; not yet connected to live multiplayer transport.  
**Transport:** UDP datagrams  
**Primary use:** Simulator-wide, replaceable, time-sensitive world state  
**Compatibility:** Separate from the existing FGFS 1.1 / multiplayer property protocol

## 1. Design intent

FSDP is a connectionless application-layer envelope for simulator-wide world state. It is not aircraft-specific: the same envelope and identity/freshness model applies to vehicles, vessels, carriers, ground objects, dynamic scenery, environmental volumes, weather fields, celestial overrides, and other replicated simulation objects. It has no transport handshake, does not require per-datagram acknowledgements, and does not retransmit lost state updates. A newer state supersedes an older state for the same source/entity/component stream.

This is deliberately not a general reliable transport. Entity lifecycle, ownership, authentication, configuration, world-content manifests, and other durable events belong to a separate reliable control/session plane. Static scenery and terrain assets should normally be distributed/cached as content, not repeatedly streamed as state datagrams.

The initial implementation is a bounded packet codec, wrap-safe sequence arithmetic helper, and per-entity freshness window. It does not open sockets, authenticate peers, encrypt traffic, perform congestion control, or interoperate with FGMS yet.

## 2. Wire format

All integer fields are unsigned and encoded in network byte order (big-endian). The fixed header is 32 bytes.

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII FGSD (`0x46475344`) |
| 4 | 1 | Version | FSDP version, currently `1` |
| 5 | 1 | Type | `1` state, `2` entity lifecycle, `3` control |
| 6 | 2 | Flags | Reserved; must be zero in v1 |
| 8 | 4 | Source ID | Logical transmitting participant |
| 12 | 4 | Entity ID | Entity represented by this packet |
| 16 | 4 | Sequence | Per-source/per-entity 32-bit sequence |
| 20 | 8 | Simulation timestamp | Microseconds in the sender's simulation clock domain |
| 28 | 2 | Payload length | Number of bytes following the header |
| 30 | 2 | Reserved | Must be zero |

The total datagram size is limited to 1,200 bytes, preserving the current FlightGear/FGMS conservative datagram ceiling. Therefore, the maximum FSDP payload in v1 is 1,168 bytes. The codec rejects oversize datagrams and any packet whose declared payload length does not exactly match its received length.

## 3. Golden interoperability vector

The unit test `testGoldenWireVector` fixes this packet as a cross-language reference. A conforming implementation must produce these exact 34 bytes:

```text
46 47 53 44 01 01 00 00
01 02 03 04 05 06 07 08
00 00 00 2a 00 06 0a 24
18 1e 40 00 00 02 00 00
46 47
```

Decoded values:

- Magic: `FGSD`
- Version/type: `1 / State`
- Flags: `0`
- Source/entity IDs: `0x01020304 / 0x05060708`
- Sequence: `42`
- Simulation timestamp: `1,700,000,000,000,000` microseconds
- Payload: ASCII `FG`

```text
46 47 53 44 01 01 00 00 01 02 03 04 05 06 07 08
00 00 00 2a 00 06 0a 24 18 1e 40 00 00 02 00 00 46 47
```

## 4. Packet semantics

- `State` is replaceable and unreliable. Receivers retain only newer state for a given source/entity pair.
- `EntityLifecycle` and `Control` are reserved message classes. They must not be treated as reliable merely because of their type value; reliable delivery is a property of the future session/control plane.
- Sequence comparison uses 32-bit serial arithmetic. A candidate is newer when the unsigned difference is non-zero and less than half the sequence space (`2^31`). A difference of exactly `2^31` is ambiguous and rejected.
- `SequenceWindow` accepts the first sequence, then only strictly newer values; duplicates and stale/reordered values are rejected. Reset it when the authenticated source/entity binding is torn down.
- The simulation timestamp is not a wall-clock timestamp and must not be compared across unsynchronized simulation clock domains without an explicit synchronization model.
- The codec does not define the state payload schema. That schema must be versioned independently and must not serialize native C++ structs directly.

## 5. Simulator-wide data model and coverage

FSDP is a shared envelope, not a collection of aircraft-only packet formats. Payloads use independently versioned schemas. Each state record identifies an object/domain kind and component/property family; the outer header continues to supply source, object identity, sequence, and simulation time. Do not serialize native C++ object layouts.

The initial schema registry must cover these domains:

| Domain | Example replicated objects/data | Preferred behavior |
|---|---|---|
| Aircraft and rotorcraft | Position, attitude, velocity, controls, animation, damage/state | High-rate replaceable datagrams; lifecycle/ownership reliable |
| Ships and carriers | Nimitz-class carrier pose, heading, speed, deck state, moving parts, lights, arresting gear, elevators | Pose/state datagrams; spawn/configuration and ownership reliable |
| Ground vehicles and vessels | Trains, trucks, boats, airport service vehicles | Replaceable state datagrams; lifecycle reliable |
| Dynamic scenery and facilities | Moving bridges, cranes, airport equipment, dynamic lights, doors | State datagrams; definitions and lifecycle reliable |
| Static scenery and terrain | Terrain tiles, buildings, meshes, textures, airport/locale packages | Versioned manifests and content transfer/cache; not per-frame datagrams |
| Weather and atmosphere | Wind fields, gusts, turbulence, pressure, temperature, visibility, cloud layers, precipitation, fronts | Region/time-bounded snapshots and deltas; reliable initial configuration, replaceable updates |
| Celestial environment | Sun, moon, planets, star catalog/visibility, eclipse or ephemeris overrides | Prefer deterministic local derivation from shared simulation time/location; replicate only non-derivable overrides or authoritative ephemeris |
| Aurora and other transient phenomena | Aurora curtains/volumes, lightning, contrails, volcanic ash, smoke, dust | Time-bounded effect parameters/volumes; replaceable updates and expiry |
| Ocean and surface environment | Waves, swell, currents, sea state, ice, surface effects | Region-bounded field snapshots/deltas |
| World/session state | Scenario, time scale, environment profile, origin/coordinate frame, object ownership | Reliable ordered control plane with explicit versioning |

### Object and component identity

The schema must distinguish:
- **Object kind:** aircraft, carrier, vessel, terrain feature, weather volume, celestial body, transient effect, etc.
- **Object identity:** stable within an authenticated session/world namespace; never trust a sender-provided numeric ID without authorization.
- **Component/property family:** pose, motion, appearance, weather field, celestial parameters, lighting, animation, or domain-specific extension.
- **Coordinate reference:** world/geodetic/local frame and units, declared by schema rather than inferred.
- **Time semantics:** simulation timestamp, validity interval/expiry, and clock domain.
- **Schema version:** independently negotiated per payload family so one subsystem can evolve without changing the FSDP envelope.

The current v1 header has one entity ID and one sequence number. The payload schema must therefore carry component identity (or the receiver must maintain a documented sequence namespace per object/component). Before production use, choose one rule and test it; do not let independent component streams incorrectly suppress one another as duplicates.

### Environment-specific rules

- A carrier such as the Nimitz is a world object with its own pose and component state. Aircraft-on-deck relationships, deck-relative coordinate frames, and moving deck equipment need explicit references and reliable lifecycle/ownership transitions.
- Weather is spatial and temporal, not a single global scalar. Define bounded regions/volumes, altitude bands, validity intervals, interpolation rules, and update cadence.
- Sun, moon, and stars should usually be calculated locally from a shared simulation clock, observer location, and agreed ephemeris/catalog data. Network replication is reserved for authoritative overrides or non-deterministic effects.
- Aurora and similar phenomena should be described as time-bounded volumes/curtains or parameterized effects, not as a stream of rendered particles. Each client renders locally.
- Locale/terrain/scenery should use stable world/tile identifiers, versioned manifests, and content hashes. Transfer assets through a reliable content path and cache them; use FSDP only for dynamic state associated with those objects.

The protocol should support new domains through registered schema IDs and capability negotiation, not by adding a new transport implementation for every simulator subsystem.

## 6. ACK and handshake behavior

FSDP itself has neither a handshake nor per-packet ACKs. A sender emits each update independently. Loss is detected statistically, if needed, through periodic aggregate receiver feedback; an individual state update is never retransmitted.

A production UDP backend still needs congestion-aware pacing, bounded queues, rate adaptation, peer limits, and abuse controls. ACK-less must not mean unbounded transmission.

## 7. Security boundary

The FSDP header is not authentication. `sourceId`, `entityId`, and sequence numbers are untrusted input until bound to an authenticated participant by a secure session or datagram security layer. The codec provides no confidentiality, integrity, replay protection, or authorization.

DTLS 1.3 (RFC 9147) is the first standards-based security candidate to evaluate for FSDP. DTLS preserves datagram loss and reordering semantics for application data; its handshake still has acknowledgement and retransmission machinery. Thus it can protect state datagrams without introducing per-state delivery ACKs, but it is not handshake-free. Replay detection must be enabled and configured, and the DTLS association lifecycle must be managed separately from per-entity simulation freshness.

Do not enable FSDP on public multiplayer sockets until the secure identity/session design and FGMS server path are implemented and reviewed. In particular, never accept a source ID as proof of aircraft ownership.

## 8. Implementation

- `src/MultiPlayer/fsdp.hxx`: public packet types, limits, codec API, and sequence comparison.
- `src/MultiPlayer/fsdp.cxx`: allocation-free big-endian encoder/decoder, strict validation, and a per-entity sequence freshness window.
- `test_suite/unit_tests/Network/test_fsdp.hxx/.cxx`: round-trip, golden-vector, 512-case deterministic payload sweep, malformed-packet, wraparound, freshness-window, and size-boundary tests.
- `src/MultiPlayer/CMakeLists.txt`: registers the codec in the multiplayer component.
- `test_suite/unit_tests/Network/CMakeLists.txt` and `TestSuite.cxx`: register the unit tests.
- `test_suite/CMakeLists.txt`: exposes the focused `FSDPUnitTests` CTest entry.

## 9. Remaining integration gates

1. Run `ctest --output-on-failure -R FSDPUnitTests` after configuring/building FlightGear; then compile across supported toolchains.
2. Define the versioned world-object/component schema registry, coordinate/time semantics, and stable authenticated source/object identity lifecycle.
3. Define independent sequence namespaces for object components so unrelated updates cannot suppress one another.
4. Implement per-object/component freshness tracking in the receive path.
5. Evaluate DTLS 1.3 as the standard security wrapper (or a reviewed QUIC-exporter keying design) and add congestion-aware UDP pacing.
6. Implement the matching FGMS endpoint or a gateway that preserves distinct peer identity.
7. Add localhost/LAN/WAN loss, reorder, jitter, spoofing, replay, and multi-peer tests.
8. Keep legacy UDP as the default until mixed-network qualification passes.

## 10. Standards references

- [RFC 9147 — DTLS 1.3](https://www.rfc-editor.org/rfc/rfc9147.html): secure datagram application data retains loss/reordering semantics; handshake ACKs and retransmissions remain.
- [RFC 3550 — RTP](https://www.rfc-editor.org/rfc/rfc3550.html): sequence/timestamp and monitoring design precedent.
- [RFC 9221 — QUIC DATAGRAM](https://www.rfc-editor.org/rfc/rfc9221.html): unreliable datagrams over an established QUIC connection; DATAGRAM frames remain ACK-eliciting and congestion-controlled.
