# FSDP v1 Implementer Guide

**Status:** Experimental implementation guide.  
**Audience:** Independent client, server, tooling, and test implementers.  
**Normative references:** [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md), [FSDP_SCHEMA_REGISTRY.md](FSDP_SCHEMA_REGISTRY.md), [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md), and [FSDP_CONTENT_DISTRIBUTION.md](FSDP_CONTENT_DISTRIBUTION.md).

This guide describes how to implement the FSDP v1 packet/schema contract and validate an independent implementation. It is not evidence that the FlightGear runtime, QUIC session layer, content transfer, or FGMS server is integrated.

## 1. Choose the correct layer

FSDP is the replaceable, unreliable world-state datagram format. Do not implement authentication, entity lifecycle, reliable commands, file distribution, or ownership transfer inside the State packet.

| Layer | Responsibility | Current repository status |
|---|---|---|
| FSDP packet codec | 32-byte envelope, limits, packet type and source/sequence/timestamp metadata | Implemented in C++ and reference Python |
| State payload codec | 8-byte domain/schema/component prefix and TLV fields | Implemented in C++ and reference Python |
| Component validation | Required fields, types, numeric constraints, coordinate/geometry checks | Implemented for published initial schema-v1 layouts |
| Profile and content resolution | Resolve hashes, verify profile type/model binding, channel meaning/ranges, asset availability | Specified; runtime resolver not implemented |
| Reliable control framing | 16-byte FGSC control header and TLV body boundary/duplicate checks | Implemented in C++ |
| Content stream framing | 56-byte FGCT immutable-object header | Implemented in C++ |
| Session and authority | TLS/QUIC identity, assigned source/entity IDs, capabilities, entity baselines/attachments/lifecycle | Specified; QUIC/session runtime not implemented |
| Content distribution | Canonical manifests, immutable asset transfer, cache and locale/scenery loading | Specified; runtime not implemented |
| FlightGear/FGMS integration | Property mapping, socket/QUIC lifecycle, server relay, peer interoperability | Not implemented |

An implementation MAY use the packet and schema codecs without implementing the future QUIC profile, but it MUST NOT expose an unauthenticated codec directly on public multiplayer sockets.

## 2. Wire format at a glance

### 2.1 Complete datagram

The FSDP v1 fixed header is exactly 32 bytes, big-endian:

| Offset | Bytes | Field |
|---:|---:|---|
| 0 | 4 | Magic FGSD |
| 4 | 1 | Version 1 |
| 5 | 1 | Packet type: State=1, EntityLifecycle=2 reserved, Control=3 reserved |
| 6 | 2 | Flags, zero in v1 |
| 8 | 4 | Source ID, non-zero |
| 12 | 4 | Entity ID, zero only for a singleton world-global stream |
| 16 | 4 | Component-scoped serial sequence |
| 20 | 8 | Simulation timestamp, microseconds |
| 28 | 2 | Payload length |
| 30 | 2 | Reserved, zero |

The complete packet is 32-byte header followed by payload. The codec rejects datagrams shorter than 32 bytes, larger than 1,200 bytes, bad magic, unsupported versions/types, source ID zero, non-zero reserved bits, and payload-length mismatch. The 1,200-byte limit is an inner packet ceiling. A secure transport adapter MUST subtract its own overhead and path-MTU budget before sending.

### 2.2 State payload

A State payload is an 8-byte prefix followed by a TLV field stream. The prefix is four UInt16 values in order: WorldDomain ID (non-zero), schema version (non-zero), ComponentKind ID (non-zero), and flags (zero in v1).

Each TLV has Field ID UInt16 (non-zero), Field type UInt8, Flags UInt8 (zero), Value length UInt16, Reserved UInt16 (zero), and then the value bytes. Primitive type codes and widths are in FSDP_SCHEMA_REGISTRY.md. Integer and floating-point values are big-endian; Float32/Float64 use IEEE-754 bit encodings. Do not serialize native structs, compiler padding, pointers, or host-endian memory images.

## 3. Minimal Python reference example

The repository includes C++ FGSC/FGCT framing codecs in src/MultiPlayer/fsdp_control.hxx/.cxx and a dependency-free Python StatePayload/datagram reference codec at:

test_suite/unit_tests/Network/fsdp_reference.py

Run it from that directory or add the directory to PYTHONPATH. A minimal ECEF Pose packet can be built as follows:

~~~python
from fsdp_reference import (
    Field, FieldType, PacketHeader, PacketType, StatePayloadHeader,
    encode_float64, encode_packet, encode_state_payload, encode_uint16,
)

pose_fields = [
    Field(1, FieldType.UINT16, encode_uint16(1)),  # ECEF
    Field(3, FieldType.FLOAT64, encode_float64(1.0)),
    Field(4, FieldType.FLOAT64, encode_float64(2.0)),
    Field(5, FieldType.FLOAT64, encode_float64(3.0)),
    Field(6, FieldType.FLOAT64, encode_float64(1.0)),  # quaternion W
    Field(7, FieldType.FLOAT64, encode_float64(0.0)),
    Field(8, FieldType.FLOAT64, encode_float64(0.0)),
    Field(9, FieldType.FLOAT64, encode_float64(0.0)),
]
state_payload = encode_state_payload(
    StatePayloadHeader(domain_id=1, schema_version=1, component_id=1),
    pose_fields,
)
datagram = encode_packet(
    PacketHeader(
        packet_type=PacketType.STATE,
        source_id=1,
        entity_id=2,
        sequence=1,
        simulation_time_usec=42,
    ),
    state_payload,
)
assert len(datagram) == 32 + 130
~~~

This example creates a syntactically valid Aircraft/Pose ECEF payload. A real sender still needs an authenticated session, server-assigned source/entity identities, an authorized entity owner, a negotiated schema, a clock domain, pacing, and path-MTU enforcement.

## 4. Receiver pipeline

The ordering below is REQUIRED for a secure implementation. Parse only enough untrusted bytes to identify/reject malformed datagrams before authorization; do not allocate peer/entity/sequence state until the authenticated session is established.

1. **Bound the datagram.** Reject lengths outside 32–1,200 bytes before copying or allocating.
2. **Decode the packet header.** Check magic, version, packet type, zero flags/reserved, source ID, and exact payload length.
3. **Bind transport identity.** Resolve the authenticated DTLS/QUIC session and require the header SourceId to equal the source ID assigned to that session (or a server-authorized relayed source). A numeric source ID is never authentication.
4. **Authorize the object.** Confirm the source may publish this EntityId and this domain/component under current entity ownership/revision and negotiated capabilities.
5. **Decode StatePayload.** Check prefix IDs/flags and parse all TLVs. Reject truncated, duplicate, unknown primitive types, fixed-width size mismatch, and invalid reserved bits.
6. **Validate the schema.** Call the matching schema-v1 semantic validator or equivalent. Reject unsupported domain/component pairs, missing fields, invalid ranges, non-finite floats, coordinate/anchor inconsistency, bad intervals, and geometry inconsistencies.
7. **Resolve referenced content.** Resolve profile/content hashes from an authorized manifest. Apply profile-specific value ranges, model/variant compatibility, entity references (cloud-to-weather, frame anchors), deck mask maps, species/behavior profiles, and asset availability.
8. **Apply freshness.** Maintain one serial-number window per (SourceId, EntityId, ComponentId). Accept only a strictly newer sequence.
9. **Enqueue an immutable state record.** Network callbacks MUST NOT mutate FlightGear's property tree or physics state directly.
10. **Apply atomically on the simulation owner thread.** Convert to simulator units/properties and update the full component as one validated state.

A receiver MUST NOT partially apply the fields from an invalid component. Unknown schemas must be rejected or ignored as a whole according to negotiated policy; do not guess how to interpret unknown values.

## 5. Sequence and lifecycle management

A sequence value is UInt32 and uses serial arithmetic. Candidate n is newer than current c when delta = (n - c) mod 2^32 and 0 < delta < 2^31. Equal values and differences of exactly 2^31 are not newer. Senders MUST NOT allow a sequence stream to advance by half the sequence space or more without a new source/session epoch.

The sequence key is (SourceId, EntityId, ComponentId), not merely source/entity. Updates to Pose must not suppress Motion, Weather, Lighting, DeckOperations, or another independent component.

The C++ SequenceTable<Capacity, PerSourceCapacity> is a fixed-capacity implementation primitive:
- accept(sourceId, entityId, componentId, sequence) rejects zero source/component IDs, stale/duplicate sequences, and new streams after either capacity limit is reached;
- it does not silently evict a window;
- removeEntity(sourceId, entityId) removes all component windows for an entity;
- removeSource(sourceId) removes all windows for a retired authenticated source;
- clear() is required when the authoritative WorldEpoch changes.

The application MUST choose bounded capacities based on the world/entity budget and MUST invoke cleanup from authenticated lifecycle/session events. Never clear freshness state because an unauthenticated packet asks for a reset.

## 6. Delivery and transport rules

- State datagrams are replaceable and unreliable. Loss is normal; a newer state supersedes an older one.
- Do not retransmit an old state packet with the same sequence. Emit a fresh state with a newer sequence if the information remains current.
- No FSDP v1 fragmentation or reassembly exists. Keep the entire inner packet within the negotiated protected-datagram budget.
- Do not put durable lifecycle, authority, attachment, control commands, or content bytes in state datagrams.
- EntityLifecycle and Control FSDP packet types are reserved; their numeric values do not define reliable messages.
- Use the Session-Control profile's reliable QUIC stream for session, baselines, entity lifecycle, ownership, attachment, heartbeat, resync, and shutdown.
- Use the Content Distribution profile's reliable QUIC streams for manifests, models, scenery, textures, profiles, and locale/terrain objects.
- Do not send application state in QUIC 0-RTT.
- Congestion control, datagram pacing, per-source quotas, queue bounds, and drop accounting are mandatory for any live backend.

## 7. Time and coordinate contracts

Packet timestamps are simulation microseconds, not wall-clock timestamps. Only compare timestamps when both WorldEpoch and WorldClockId match. Sequence numbers determine freshness; timestamps are used for interpolation/expiry after clock validation.

Coordinate frames are explicit:
- ECEF is Earth-centred, Earth-fixed Cartesian metres.
- WGS-84 geodetic is latitude/longitude degrees plus WGS-84 ellipsoid altitude metres.
- Local NED is north/east/down metres relative to a non-zero authorized frame-anchor entity.
- EntityLocal is metres relative to a non-zero parent/reference entity.

A Pose quaternion is WXYZ, right-handed, body/local frame to reference frame, normalized within the registry tolerance. For Motion and Pose, frame anchor IDs MUST agree. Never infer coordinates from value magnitude.

## 8. Reproduce the conformance checks

From the repository root:

~~~bash
# Independent wire-fixture framing/prefix/type/length verification
python3 test_suite/unit_tests/Network/verify_fsdp_vectors.py \
  docs/networking/FSDP_CONFORMANCE_VECTORS.json

# Independent Python reference codec tests
python3 -m unittest discover \
  -s test_suite/unit_tests/Network -p 'test_fsdp_reference.py'

# Full FlightGear CMake/CTest target (after configuring and building FlightGear)
ctest --output-on-failure -R '^FSDPUnitTests$'
~~~

The GitHub Actions workflow .github/workflows/fsdp-codec.yml runs the standalone C++17 CppUnit suite with -Wall -Wextra -Wpedantic -Werror, validates the 14 language-neutral StatePayload fixtures, and runs the Python reference-codec tests. The full FlightGear CTest target still requires the normal FlightGear build and is not replaced by the standalone job.

## 9. What is safe to deploy today

The packet/schema codec can be built and tested independently. It is not a live multiplayer transport and MUST NOT be enabled on public sockets by itself.

Before production deployment, the implementation still requires:
- a reviewed secure session implementation (the experimental reference profile is QUIC v1 + TLS 1.3 + RFC 9221 DATAGRAM);
- server-assigned authenticated source/entity identity and authorization;
- QUIC stream and DATAGRAM lifecycle integration with bounded queues and pacing;
- runtime content hash/profile resolver and cache;
- complete cross-component reference/profile validation;
- FlightGear property-tree/AI/weather/celestial/scenery mappings;
- an FGMS-compatible server endpoint or identity-preserving gateway;
- full FlightGear build/CTest, multi-client interoperability, MTU/loss/reorder/replay/abuse/performance qualification.

Legacy FGFS multiplayer remains unchanged and is the production path until those gates are complete.
