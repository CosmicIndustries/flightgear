# Flight State Datagram Protocol (FSDP)

**Status:** Experimental v1 packet codec implemented; not yet connected to live multiplayer transport.  
**Document revision:** Draft 0.8 — 2026-12-13.  
**Transport:** UDP datagrams initially; a secure DTLS or QUIC DATAGRAM carrier is a separate integration layer.  
**Primary use:** Simulator-wide, replaceable, time-sensitive world state  
**Compatibility:** Separate from the existing FGFS 1.1 / multiplayer property protocol

## Document map and conformance status

- **This document** defines the FSDP packet envelope, packet type rules, transport behavior, security boundary, and implementation architecture.
- [FSDP_SCHEMA_REGISTRY.md](FSDP_SCHEMA_REGISTRY.md) defines the world-domain/component/field identifiers, primitive types, units, ranges, channel profiles, and schema evolution rules.
- [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md) defines the QUIC secure-session binding, capability negotiation, identity, authority, lifecycle, baselines, and recovery.
- [FSDP_CONTENT_DISTRIBUTION.md](FSDP_CONTENT_DISTRIBUTION.md) defines content hashes, canonical world/locale manifests, immutable profile/assets, and reliable asset transfer.
- [FSDP_CONFORMANCE_VECTORS.json](FSDP_CONFORMANCE_VECTORS.json) provides 14 byte-exact StatePayload fixtures, one for each published schema-v1 component.
- [FSDP_RELIABLE_CONFORMANCE_VECTORS.json](FSDP_RELIABLE_CONFORMANCE_VECTORS.json) provides byte-exact FGSC control-frame and FGCT content-stream-header vectors.
- [FSDP_IMPLEMENTATION_GUIDE.md](FSDP_IMPLEMENTATION_GUIDE.md) describes independent implementation, receive processing, sequence lifecycle, and reproducible tests.
- [FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md](FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md) maps the MGA wildlife/scenery project onto AmbientLife, PopulationField, and reliable content distribution; it does not claim a live multiplayer adapter.
- [FSDP_IMPLEMENTATION_GUIDE.md](FSDP_IMPLEMENTATION_GUIDE.md) describes independent implementation, receive processing, sequence lifecycle, and reproducible tests.
- The dependency-free Python reference codec is at `../test_suite/unit_tests/Network/fsdp_reference.py` and is tested against the same vectors.
- The C++ codec and CppUnit tests are implementation references, not substitutes for the wire specification.

FSDP is an experimental project protocol, not an IETF RFC or an established Internet standard. Its normative language applies only to the experimental v1 project specification. The repository includes outer-packet, Pose, and Controls golden vectors, 14 schema-v1 StatePayload fixtures, a C++17 CppUnit codec suite, and a separate Python reference codec that round-trips every StatePayload fixture. Cross-language field-level agreement is therefore inspectable for the published fixtures; full interoperability across real client/server implementations is not yet established.

### Implementation/conformance matrix

| Area | Specification state | C++ foundation | Live simulator/server integration |
|---|---|---|---|
| 32-byte packet envelope | Defined; golden vector published | Implemented | Not integrated |
| State prefix and TLV framing | Defined; canonical Pose vector published | Implemented | Not integrated |
| Structural payload validation | Defined | Implemented | Must be called before semantic validation/application |
| Component semantic validation | Defined for the published schema-v1 component layouts | Implemented with positive/negative cases for all published layout families | Profile resolution, cross-component references, authority, and property mapping remain integration responsibilities |
| Domain/component registries | Initial registry published, including AmbientLife and aggregate populations | IDs, field enums, schema-v1 semantic gate and domain/component matrix implemented | Profile-aware checks and FlightGear property mapping incomplete |
| Per-component sequence freshness | Defined | Bounded fixed-capacity table implemented | Authenticated admission and lifecycle cleanup not integrated |
| EntityLifecycle and Control packet types | Reserved; no v1 message schema | Type framing only | MUST NOT be used as interoperable v1 messages |
| Authentication/security | DTLS 1.3 candidate and requirements documented | No secure-session code | Not integrated |
| Congestion control/pacing | Requirements documented | Not implemented | Not integrated |
| Capability negotiation/session setup | Requirements documented; no v1 handshake | Not implemented | Not integrated |
| Session/control/authority plane | Defined in FSDP_SESSION_CONTROL.md | Fixed 16-byte control-frame codec implemented | QUIC streams, TLS authentication, message handlers, and server authority not integrated |
| Content/locale distribution | Defined in FSDP_CONTENT_DISTRIBUTION.md | Design only | Manifest, asset transfer, and cache not implemented |
| FGMS interoperability | Server-side requirements documented | No FGMS code in this repository | Requires writable FGMS fork/maintainer branch |

This matrix is normative about current implementation claims: readers MUST NOT infer that a documented requirement is implemented merely because a data structure or identifier exists.

## 1. Design intent

FSDP v1 is a connectionless application-layer datagram format for simulator-wide world state. It is not aircraft-specific: the same envelope and identity/freshness model applies to vehicles, vessels, carriers, ground objects, dynamic scenery, environmental volumes, weather fields, celestial overrides, and other replicated simulation objects. The FSDP packet format itself has no handshake, does not require per-datagram acknowledgements, and does not retransmit lost state updates. A separate secure session layer (for example DTLS) may perform a handshake; that handshake is not part of FSDP. A newer state supersedes an older state for the same source/entity/component stream.

This is deliberately not a general reliable transport. Entity lifecycle, ownership, authentication, configuration, world-content manifests, and other durable events belong to a separate reliable control/session plane. Static scenery and terrain assets should normally be distributed/cached as content, not repeatedly streamed as state datagrams.

The current implementation is a bounded packet codec, versioned world-state payload prefix, TLV field framer, structural payload validator, wrap-safe sequence arithmetic helper, and fixed-capacity component sequence table. It does not open sockets, authenticate peers, encrypt traffic, perform congestion control, negotiate capabilities, or interoperate with FGMS yet.

## 2. Wire format

All fixed-header integer fields are unsigned and encoded in network byte order (big-endian). The fixed header is 32 bytes.

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII FGSD (`0x46475344`) |
| 4 | 1 | Version | FSDP version, currently `1` |
| 5 | 1 | Type | `1` state, `2` entity lifecycle, `3` control |
| 6 | 2 | Flags | Reserved; must be zero in v1 |
| 8 | 4 | Source ID | Non-zero logical transmitting participant; zero is reserved |
| 12 | 4 | Entity ID | Entity represented by this packet; zero only for a singleton world-global component stream |
| 16 | 4 | Sequence | Per-source/entity/component 32-bit sequence; wrap-safe serial arithmetic |
| 20 | 8 | Simulation timestamp | Microseconds in the sender's simulation clock domain |
| 28 | 2 | Payload length | Number of bytes following the header |
| 30 | 2 | Reserved | Must be zero |

The total datagram size is limited to 1,200 bytes, preserving the current FlightGear/FGMS conservative datagram ceiling. Therefore, the maximum FSDP packet payload is 1,168 bytes. A State payload begins with an additional 8-byte schema prefix, leaving up to 1,160 bytes for schema data. The codec rejects oversize datagrams and any packet whose declared payload length does not exactly match its received length.

## 3. Golden interoperability vector

The unit test `testGoldenWireVector` fixes this packet as a cross-language reference. A conforming packet-envelope implementation MUST produce these exact 34 bytes. This vector tests only the outer packet framing: its two-byte payload is deliberately not a valid v1 State payload and MUST NOT be used as a simulation-state example.

```text
46 47 53 44 01 01 00 00
01 02 03 04 05 06 07 08
00 00 00 2a 00 06 0a 24
18 1e 40 00 00 02 00 00
46 47
```

Decoded envelope values:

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

### 4.1 Packet type registry

| Value | Type | FSDP v1 status | Payload rule |
|---:|---|---|---|
| 1 | State | Defined | MUST contain the 8-byte state payload prefix and a structurally valid, non-empty TLV sequence |
| 2 | EntityLifecycle | Reserved | MUST NOT be emitted or applied in v1; lifecycle delivery belongs to the reliable control plane |
| 3 | Control | Reserved | MUST NOT be emitted or applied in v1; control delivery belongs to the reliable control plane |

The decoder accepts packet type values 1–3 so the fixed header has a stable type registry, but type values 2 and 3 do not define interoperable messages. A receiver MUST reject their application unless it has negotiated a separate extension that defines their payload and delivery semantics.

### 4.2 Header and receive validation

A conforming receiver MUST, in order:
1. Reject a null input, a datagram shorter than 32 bytes, or a datagram larger than 1,200 bytes.
2. Validate the magic, exact supported packet version, and known packet type.
3. Reject source ID zero. Entity ID zero is reserved for explicitly defined world-global records; it MUST NOT be used for a normal entity.
4. Reject non-zero header flags or reserved bits.
5. Require PayloadLength to equal the received datagram length minus 32 exactly. Trailing bytes and truncation are invalid.
6. For State, decode the state prefix, reject zero domain/component/schema identifiers and non-zero state flags, then structurally validate the complete TLV sequence.
7. Authenticate and authorize the source/entity/domain before allocating per-peer state or changing simulation state. (Authentication is performed by the security/session layer, not by this codec.)

The codec does not define a UDP port, DNS service name, multicast group, peer discovery method, or server assignment procedure. These are deployment/session configuration and MUST be supplied out of band until a session protocol is standardized.


### 4.3 State and freshness semantics

- `State` is replaceable and unreliable. Receivers retain only newer state for a given source/entity/component stream.
- `EntityLifecycle` and `Control` are reserved message classes in v1. The packet codec can structurally encode/decode their type values, but this document defines no message body or delivery semantics for them. Senders MUST NOT emit them until a negotiated extension defines their schemas and reliability. A type value alone never implies reliable delivery.
- Sequence comparison uses 32-bit serial arithmetic. A candidate is newer when the unsigned difference is non-zero and less than half the sequence space (`2^31`). A difference of exactly `2^31` is ambiguous and rejected. A sender MUST NOT allow the gap between accepted sequence values on one stream to reach or exceed half the sequence space; reconnect/session reset MUST establish a fresh source identity and freshness state.
- `SequenceWindow` accepts the first sequence, then only strictly newer values; duplicates, stale values, and reordered values are rejected. Maintain one window per authenticated (source ID, entity ID, component ID) stream. `SequenceTable` provides bounded storage and explicit source/entity teardown; callers MUST invoke cleanup on authenticated lifecycle teardown.
- The simulation timestamp is not a wall-clock timestamp. It is an unsigned microsecond counter in the sender's declared simulation-clock epoch. Without an authenticated session binding, receivers MUST treat the clock domain as opaque. Under the FSDP-over-QUIC Session-Control profile, all sources in one WorldEpoch share the same WorldClockId; timestamps are comparable only when both WorldEpoch and WorldClockId match. Receivers MUST NOT infer wall-clock age from simulation timestamps.
- The packet codec does not define application property mappings. State schemas are independently versioned by (domain ID, component ID, schema version) and MUST NOT serialize native C++ structs, compiler padding, host-endian values, or pointer values directly.

### State payload schema prefix

Every FSDP State payload starts with this fixed 8-byte prefix, followed by schema-defined bytes:

| Offset in payload | Size | Field | Rule |
|---:|---:|---|---|
| 0 | 2 | Domain ID | Non-zero; stable registry value |
| 2 | 2 | Schema version | Non-zero; version of this domain/component payload |
| 4 | 2 | Component ID | Non-zero; identifies an independent update stream |
| 6 | 2 | Flags | Reserved; must be zero in v1 |
| 8 | variable | Schema data | Opaque to the common envelope; max 1,160 bytes |

Initial domain identifiers are aircraft (1), rotorcraft (2), ship/carrier (3), ground vehicle (4), dynamic scenery (5), weather/atmosphere (6), celestial (7), transient phenomenon (8), ocean/surface (9), world/session (10), world content (11), and ambient life (12). Component identifiers include pose, motion, controls, appearance, animation, lighting, weather field, ephemeris override, effect volume, surface field, deck operations, cloud layer, content manifest, behavior, population field, and custom extension. See the schema registry for exact numeric allocations. Unknown non-zero domain/component IDs are preserved by the codec so later registries can extend without changing the outer packet version.

### Typed field encoding

Schema data can be encoded as a sequence of 8-byte TLV field headers followed by opaque values:

| Offset | Size | Field | Rule |
|---:|---:|---|---|
| 0 | 2 | Field ID | Non-zero; meaning is defined by the domain/component schema |
| 2 | 1 | Value type | 1 UInt8, 2 UInt16, 3 UInt32, 4 UInt64, 5 Int32, 6 Int64, 7 Float32, 8 Float64, 9 Bytes, 10 UTF-8 |
| 3 | 1 | Flags | Reserved; must be zero |
| 4 | 2 | Value length | Byte count |
| 6 | 2 | Reserved | Must be zero |
| 8 | variable | Value | Raw value bytes |

Numeric values must already be encoded in big-endian network byte order. Floating-point values use IEEE-754 bit representations. UTF-8 validity, numeric range, units, coordinate frames, duplicate field policy, and required/optional fields are validated by the domain/component schema—not by the generic TLV framer. Unknown field IDs can be skipped using the encoded length. The parser returns views into the input buffer and performs no allocation.

### Initial component field registry

The header now publishes stable field identifiers for the first common components. Field IDs are scoped by domain, component, and schema version; they are not globally unique.

| Component | Field families | Units / interpretation |
|---|---|---|
| Pose | Coordinate frame, conditional reference entity, XYZ position, WXYZ quaternion | ECEF XYZ in metres; WGS-84 geodetic latitude/longitude in degrees and ellipsoid altitude in metres; local NED anchored to a georeferenced entity; entity-local relative to a parent/reference entity. Quaternion is normalized, right-handed, body-to-reference-frame. |
| Motion | Coordinate frame, conditional frame-anchor entity, XYZ velocity, XYZ angular rate, optional complete XYZ acceleration | m/s, rad/s, m/s² in the declared frame; anchor MUST match Pose |
| Weather volume | Geometry, centre, altitude bounds/radius, wind, pressure, temperature, visibility, humidity, precipitation, validity interval | Degrees, metres, m/s, Pa, K, humidity fraction [0,1], precipitation kg/m²/s, simulation microseconds |
| Cloud layer | Base/top altitude, coverage, cloud type, liquid/ice water content, validity interval, WeatherVolume entity reference, optional CloudProfile hash | Metres, coverage fraction [0,1], schema-defined cloud type, kg/m³, simulation microseconds |
| Deck operations | Carrier deck state, catapult/wire/elevator masks, deck wind, attachment count, DeckOperationsProfile hash | Profile-defined masks/states; wind in m/s |
| Surface field | Wave/current/ice values, geographic centre, east/north extents, validity interval | Metres, seconds, radians, m/s, ice fraction [0,1] |
| Behavior / PopulationField | Profile-bound behavior state/channels; deterministic aggregate fauna population descriptors | Profile-defined channels; geodetic bounds, count, density, simulation microseconds |
| Celestial override | Body ID, right ascension/declination or azimuth/elevation, angular radius, illumination, valid time | Radians and illumination fraction [0,1]; local ephemeris remains authoritative unless an override is present |
| Effect volume | Geometry, coordinate frame, centre, extents, intensity, color, start/expiry | Metres, normalized intensity, linear RGBA, simulation microseconds; clients render particles locally |
| Carrier deck operations | Deck state, catapult/wire/elevator state masks, deck-relative wind, attached-aircraft count | Enumerated state/bit masks, m/s, count |
| Surface field | Wave height/period/direction, east/north current, ice fraction, validity interval | Metres, seconds, radians, m/s, ice fraction [0,1], simulation microseconds |

For pose frames, the coordinate-frame field uses: 1 = ECEF, 2 = WGS-84 geodetic, 3 = local NED, 4 = entity-local. Weather/effect geometry values are schema-defined enumerations and must be capability-negotiated. Stable enums now define the coordinate-frame, volume-geometry, effect-geometry, celestial-body, and cloud-type identifiers used by these field families. The current registry is a first schema contract, not yet a complete implementation of every domain's validation rules or all FlightGear property mappings. See FSDP_SCHEMA_REGISTRY.md for the normative initial field registry, primitive types, required/optional status, and value constraints.

The field encoder/decoder validates framing, reserved bits, known primitive types, and fixed-width numeric lengths; it does not claim that a payload is semantically valid. The structural state validator parses the state prefix and every TLV without allocation, rejects malformed/truncated fields and duplicate field IDs, and bounds the number of fields by the maximum payload size. It is still only a structural gate: domain-specific required-field, range, coordinate-frame, unit, and cross-field consistency checks MUST run before applying state. Production receivers MUST validate each field against the negotiated schema before applying it to simulation state.

The sender increments sequence independently for each (authenticated source, entity, component) stream. Receivers must keep separate freshness windows for those streams. SequenceTable is a fixed-capacity template with explicit global and per-source limits; when full it rejects new streams rather than evicting freshness state. Callers must authenticate sources before admission and remove entries on authenticated entity/source teardown.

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

The v1 header has one entity ID and one sequence number per packet. The 8-byte state prefix carries component identity, so independent sequence namespaces are defined per source/entity/component stream. In the FSDP-over-QUIC Session-Control profile, source IDs and entity IDs are server-assigned and never reused within a WorldEpoch; ownership changes preserve EntityId and change the authoritative SourceId. The implementation provides a fixed-capacity `SequenceTable`; it rejects new streams when global or per-source capacity is exhausted and does not evict freshness state. It has no timer-based expiry: runtime integration MUST choose and document capacity limits, authenticate before admission, and call `removeEntity`, `removeSource`, or `clear` on authoritative lifecycle/session teardown. Failure to clean up eventually exhausts the bounded table; silent eviction is intentionally avoided because it would reopen replay windows. Runtime MUST create a new source ID or reset the authenticated session epoch on reconnect.

### Environment-specific rules

- A carrier such as the Nimitz is a world object with its own pose and component state. Aircraft-on-deck relationships, deck-relative coordinate frames, and moving deck equipment need explicit references and reliable lifecycle/ownership transitions.
- Weather is spatial and temporal, not a single global scalar. Define bounded regions/volumes, altitude bands, validity intervals, interpolation rules, and update cadence.
- Sun, moon, and stars should usually be calculated locally from a shared simulation clock, observer location, and agreed ephemeris/catalog data. Network replication is reserved for authoritative overrides or non-deterministic effects.
- Aurora and similar phenomena should be described as time-bounded volumes/curtains or parameterized effects, not as a stream of rendered particles. Each client renders locally.
- Locale/terrain/scenery should use stable world/tile identifiers, versioned manifests, and content hashes. Transfer assets through a reliable content path and cache them; use FSDP only for dynamic state associated with those objects.

The protocol MUST support new domains through registered schema IDs and capability negotiation, not by adding a new transport implementation for every simulator subsystem.

## 6. ACK and handshake behavior

FSDP v1 has no handshake, ACK packet, NACK packet, retransmission, or fragmentation mechanism. A sender emits each state update independently. An individual state update MUST NOT be retransmitted as the same sequence; a newer update supersedes it. V1 does not standardize receiver feedback or loss reports. Any future aggregate feedback belongs to a separately versioned session/control extension.

A production UDP backend MUST implement congestion-aware pacing, bounded queues, rate adaptation, peer limits, and abuse controls. ACK-less MUST NOT mean unbounded transmission. V1 has no fragmentation or reassembly: senders MUST keep each complete datagram within the negotiated outer path-MTU budget. Large or durable content MUST use a reliable content-transfer mechanism.

## 7. Security boundary

The FSDP header is not authentication. `sourceId`, `entityId`, and sequence numbers are untrusted input until bound to an authenticated participant by a secure session or datagram security layer. A receiver MUST authenticate and authorize a packet before allocating sequence-table state or applying any field to the simulation. The server must assign non-zero source IDs to authenticated participants and its own authority publisher; source IDs and entity IDs are unique and not reused within a WorldEpoch. Do not accept a client-selected source ID as identity. A source ID identifies an authority publisher for the WorldEpoch, not merely a network address or a transport connection. See FSDP_SESSION_CONTROL.md for the complete identity and lifecycle rules. Source ID zero is rejected by the codec. Entity ID zero is reserved for a singleton world-global component stream; any domain that can have multiple simultaneous records (for example, multiple weather volumes or effects) MUST use distinct non-zero entity IDs. The codec provides no confidentiality, integrity, replay protection, or authorization.

The primary experimental secure-session profile is FSDP-over-QUIC v1 with TLS 1.3, ALPN fg-fsdp/1, reliable QUIC streams for session/control, and RFC 9221 QUIC DATAGRAM frames for State packets. QUIC owns TLS authentication, packet protection, congestion control, loss recovery, path validation, and connection IDs; FSDP must not reimplement these. The complete profile and capability/identity rules are in FSDP_SESSION_CONTROL.md. A raw-UDP DTLS 1.3 profile (RFC 9147) is only an alternative for deployments that cannot use QUIC; it would need its own authenticated control association, identity binding, replay configuration, key/session lifecycle, congestion-aware pacing, and interoperability tests. Neither profile permits plaintext fallback.

The 1,200-byte codec ceiling applies to the FSDP packet before security wrapping. A QUIC DATAGRAM adapter must respect the peer's max_datagram_frame_size as well as the current QUIC packet/path-MTU budget; a raw-UDP DTLS adapter must subtract record overhead from the outer UDP payload budget. Do not wrap a maximum-sized 1,200-byte FSDP packet and assume the result fits. The actual protected payload limit must be established by path-MTU tests.

Do not enable FSDP on public multiplayer sockets until the secure identity/session design and FGMS server path are implemented and reviewed. In particular, never accept a source ID as proof of aircraft ownership.

## 8. Implementation

- `src/MultiPlayer/fsdp.hxx`: public packet types, limits, world-domain/component identifiers, initial component field identifiers, state payload prefix, typed TLV field views, structural and semantic validator APIs, and bounded sequence registry.
- `src/MultiPlayer/fsdp.cxx`: allocation-free big-endian packet, state-payload, and TLV field framing codecs plus structural and schema-v1 component semantic validation. `SequenceWindow` and fixed-capacity `SequenceTable` in the header supply per-component freshness and lifecycle cleanup primitives.
- `test_suite/unit_tests/Network/test_fsdp.hxx/.cxx`: round-trip, golden-vector, 512-case deterministic payload sweep, malformed-packet, wraparound, freshness-window, world-domain/component schema round-trip, TLV framing, fixed-width validation and malformed-input, structural state validation and duplicate-field rejection, schema-v1 component semantic validation (including positive/negative Pose, Motion, Weather, Cloud, Celestial, Effect, DeckOperations, SurfaceField, Controls, Appearance, Animation, and Lighting cases), stable world-schema identifiers, overlapping-buffer safety, bounded-table admission/cleanup, canonical Pose/Controls payload vectors, and size-boundary tests.
- `src/MultiPlayer/CMakeLists.txt`: registers the codec in the multiplayer component.
- `test_suite/unit_tests/Network/CMakeLists.txt` and `TestSuite.cxx`: register the unit tests.
- `test_suite/CMakeLists.txt`: exposes the focused `FSDPUnitTests` CTest entry.

## 9. Remaining integration gates

1. Keep the standalone C++17 codec CI green, then run the complete FlightGear `FSDPUnitTests`/CppUnit build target and supported compiler matrix.
2. Complete profile-aware checks and remaining component/property mappings; bind cloud/terrain/surface extents and frame anchors to the runtime world model.
3. Integrate the fixed-capacity SequenceTable with authenticated peer admission, entity lifecycle, source teardown, and configured capacity limits.
4. Integrate per-source/entity/component freshness tracking in the receive path and bind it to authenticated session lifecycle.
5. Implement and qualify the specified QUIC v1/TLS 1.3 secure-session profile; evaluate DTLS 1.3 only as an explicitly separate alternative profile.
6. Implement the matching FGMS endpoint or a gateway that preserves distinct peer identity.
7. Add localhost/LAN/WAN loss, reorder, jitter, spoofing, replay, and multi-peer tests.
8. Keep legacy UDP as the default until mixed-network qualification passes.

## 10. Standards references

- [RFC 9147 — DTLS 1.3](https://www.rfc-editor.org/rfc/rfc9147.html): secure datagram application data retains loss/reordering semantics; handshake ACKs and retransmissions remain.
- [OpenSSL 4.1 release](https://mirror.openssl-library.org/post/2026-10-23-openssl-41-final-release/): adds DTLS 1.3 support; use a maintained patch release and test its nonblocking listener behavior before selecting it for production.
- [RFC 3550 — RTP](https://www.rfc-editor.org/rfc/rfc3550.html): sequence/timestamp and monitoring design precedent.
- [RFC 9221 — QUIC DATAGRAM](https://www.rfc-editor.org/rfc/rfc9221.html): unreliable datagrams over an established QUIC connection; DATAGRAM frames remain ACK-eliciting and congestion-controlled.


## 11. Revision history

| Revision | Date | Change |
|---|---|---|
| Draft 0.8 | 2026-12-13 | Aligned the security architecture on QUIC/TLS 1.3 as the primary profile and demoted DTLS to an alternate raw-UDP profile. |
| Draft 0.7 | 2026-12-13 | Added C++ control/content framing codecs, golden tests, and explicit implementation-status split for the reliable plane. |
| Draft 0.6 | 2026-12-13 | Added language-neutral vectors, Python reference codec and implementer guide; updated cross-language conformance claims. |
| Draft 0.5 | 2026-12-13 | Expanded domain/component coverage for AmbientLife, deterministic populations, polyline effects, anchored local frames, deck profiles, cloud-region references, and bounded surface patches. |
| Draft 0.4 | 2026-12-13 | Documented unified schema-v1 semantic validator coverage and clarified the profile/domain/authority boundary. |
| Draft 0.3 | 2026-12-13 | Added session/control and content distribution references; clarified shared world-clock and server-assigned identity semantics. |
| Draft 0.2 | 2026-12-13 | Clarified packet receive rules, reserved packet types, source/entity identity, freshness lifecycle, ACK/fragmentation behavior, security/MTU boundaries, and normative schema document map. |
| Draft 0.1 | 2026-12-13 | Initial experimental FSDP v1 packet envelope and simulator-wide design notes. |
