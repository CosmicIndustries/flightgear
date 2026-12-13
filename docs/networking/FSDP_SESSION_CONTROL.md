# FSDP v1 Session, Control, and Authority Protocol

**Status:** Experimental design specification; 16-byte control-frame codec implemented and tested; QUIC session/message handlers not implemented.  
**Profile:** FSDP-over-QUIC reference profile  
**Transport:** QUIC v1, TLS 1.3, reliable QUIC streams, RFC 9221 DATAGRAM frames  
**Scope:** Authenticated sessions, capability negotiation, source/entity identity, lifecycle, authority, baseline state, clock identity, and recovery

This document defines the reliable session/control plane that the FSDP datagram envelope intentionally does not provide. It supplements [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md) and [FSDP_SCHEMA_REGISTRY.md](FSDP_SCHEMA_REGISTRY.md).

This is an experimental project specification, not an IETF RFC. It does not claim that a server, QUIC adapter, or application authentication provider exists in the repository.

## 1. Design goals and boundaries

The FSDP application data model has two delivery classes:

| Plane | Delivery | Typical data |
|---|---|---|
| State plane | Replaceable, unreliable, freshness-ordered | Pose, motion, controls, animation, lighting, weather, clouds, effects, surfaces |
| Session/control/content plane | Reliable, ordered, authorization-checked | Session setup, capabilities, identity, entity lifecycle, ownership, attachment, baselines, manifests, asset transfer, resync, shutdown |

The control plane MUST NOT be used as a high-rate substitute for state datagrams. The state plane MUST NOT be used for durable events, authentication, ownership changes, content transfer, or lifecycle.

The reference topology for the initial profile is **server-authoritative and relayed**:

1. Clients establish an authenticated secure connection to the world server.
2. The server assigns each client a non-zero FSDP source ID.
3. Clients send FSDP state only for entities they are currently authorized to own.
4. The server validates ownership, rate limits and forwards authorized state.
5. Clients accept relayed state only from their authenticated server connection and only for source/entity/component combinations authorized by the server.

Direct peer-to-peer, multicast, mesh authority, and serverless operation are outside this profile. A future profile may define them without changing the FSDP packet envelope.

The reliable control plane is the authority for session membership, entity existence, ownership, attachment relationships, and content authorization. Client-supplied FSDP header values are never proof of identity or ownership.

## 2. Normative language

The terms **MUST**, **MUST NOT**, **REQUIRED**, **SHOULD**, **SHOULD NOT**, and **MAY** are normative requirements for this experimental profile.

## 3. FSDP-over-QUIC transport binding

### 3.1 Connection profile

The initial secure reference profile uses:

- QUIC version 1.
- TLS 1.3 as specified for QUIC.
- ALPN identifier `fg-fsdp/1`.
- QUIC reliable streams for session/control and content metadata.
- QUIC DATAGRAM frames for FSDP State packets.
- FSDP packet version 1 inside every FSDP DATAGRAM payload.

The client MUST authenticate the server certificate and service identity according to the deployment trust policy. The server MUST authenticate the client through a configured identity provider before the session becomes active. The client authentication method (account credential, signed guest ticket, managed identity, or other provider) is deployment-specific; it MUST NOT be replaced by trusting a client-supplied source ID.

The QUIC connection provides the encryption and integrity protection for both reliable streams and DATAGRAM frames. The application MUST NOT add an ad hoc encryption or key-exchange scheme around FSDP. If a future raw-UDP/DTLS profile is introduced, it must define its separate secure-control association and identity binding explicitly; it is not interchangeable with this QUIC profile.

### 3.2 Datagram support and size

Both endpoints MUST advertise a non-zero QUIC `max_datagram_frame_size` transport parameter to indicate receive support. An endpoint MUST NOT send DATAGRAM frames until it has received a non-zero value from its peer during the handshake, and MUST NOT send a DATAGRAM frame larger than the peer's advertised value. The parameter limits the entire DATAGRAM frame, including its frame type, optional length field, and payload; it is not a limit on FSDP payload bytes alone. The application MUST respect the peer's advertised limit.

The FSDP codec's 1,200-byte maximum is an inner packet ceiling, not a promise that 1,200 bytes fit inside a QUIC DATAGRAM. RFC 9221 defines `max_datagram_frame_size` as the maximum size of a DATAGRAM frame including its frame type, optional length field, and payload. The effective FSDP packet limit is the minimum of:

- FSDP v1 maximum (1,200 bytes);
- the peer's DATAGRAM-frame allowance after frame overhead;
- the current QUIC packet and path-MTU budget after QUIC and UDP/IP overhead;
- the application's negotiated per-direction FSDP limit.

The negotiated FSDP limit MUST be measured/derived from transport limits and path behavior. It MUST NOT be inferred from the QUIC transport parameter alone. DATAGRAM frames cannot be fragmented; packets exceeding the effective limit MUST be rejected or dropped before send, never fragmented by the application.

### 3.3 Reliable stream allocation

The client MUST open the first client-initiated bidirectional QUIC stream (stream ID 0) as the **Session Control Stream**. Both endpoints use this stream for all v1 session/control messages. A second control stream MUST NOT be opened in the v1 profile, because a single ordered stream makes control-plane event ordering unambiguous. The Session Control Stream is client-initiated bidirectional (stream ID low bits `0b00`); stream ID 0 is the first such stream.

The server MAY open server-initiated unidirectional QUIC streams for content object transfer as specified by the content distribution profile. QUIC stream IDs are 62-bit values; their two least significant bits identify stream type. Server-initiated unidirectional stream IDs have low bits `0b11`. A stream MUST NOT be repurposed for unrelated content after its transfer completes.

### 3.4 Early data

The initial profile MUST NOT send FSDP state, entity lifecycle, ownership, or content authorization messages as QUIC 0-RTT early data. Such data can be replayed across resumed connections. Application data begins only after the QUIC handshake is complete, the peer identity is authenticated, and the session reaches READY.

A future 0-RTT profile requires a separate replay analysis and explicit message idempotency rules; it is not enabled by this specification.

## 4. Reliable control-frame encoding

### 4.1 Frame header

The Session Control Stream consists of concatenated control frames. Each frame begins with a fixed 16-byte header:

| Offset | Size | Field | Rule |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII `FGSC` (`0x46475343`) |
| 4 | 2 | Control version | `1` |
| 6 | 2 | Message type | Message registry in Section 5 |
| 8 | 4 | Body length | Number of bytes following the header |
| 12 | 4 | Request ID | Correlates request/response; zero for unsolicited server events |

All multibyte integers are unsigned big-endian. The body is a sequence of the same 8-byte TLV field headers defined by FSDP v1. Field IDs and meanings are scoped to the control message type and control version. Duplicate field IDs MUST be rejected.

The maximum body length is 65,536 bytes and the maximum field count is 256 per frame. A message body MUST contain at least one TLV field; zero-length bodies are invalid. Each field value is further limited by its message schema and server policy. A receiver MUST reject a frame with an unsupported version, unknown message type, malformed TLV, duplicate field, invalid fixed-width length, non-zero reserved field bits, more than 256 fields, or a body length that exceeds the configured bound. The receiver MUST parse incrementally and MUST NOT allocate memory based solely on an untrusted body length before checking the configured limit.

Control messages MUST be fully consumed according to BodyLength before parsing the next frame. An incomplete frame at stream closure is a truncated protocol message and MUST cause the session to fail.

### 4.2 Request IDs and idempotency

Client-initiated requests MUST use a non-zero Request ID. Request IDs MUST be unique for the lifetime of the QUIC connection and MUST NOT wrap; a client approaching exhaustion MUST establish a new session. Server responses copy the request ID. Unsolicited server notifications use request ID zero.

Operations that may be retried MUST be idempotent within a session. The server MUST cache the result for recent request IDs or use an explicit object/revision idempotency key. Repeating an accepted request MUST NOT create a duplicate entity, attachment, content installation, or authority transfer.

### 4.3 Control TLV rules

The generic field types and fixed-width lengths are those in FSDP_PROTOCOL.md. For control messages:

- Required fields MUST be present exactly once.
- Optional fields MAY be absent, but if present MUST meet the stated type and constraints.
- Unknown fields MUST be rejected in control version 1 unless the specific message definition explicitly marks an extension point.
- Unknown primitive types MUST be rejected.
- UTF-8 fields MUST be valid UTF-8 and MUST obey their per-field byte limits.
- Floating-point values MUST be finite and obey their declared ranges.
- A message MUST be rejected atomically; partially applying its fields is prohibited.

## 5. Message type registry

| Value | Message | Direction | Purpose |
|---:|---|---|---|
| 1 | CLIENT_HELLO | Client → server | Begin application session negotiation |
| 2 | SERVER_HELLO | Server → client | Select protocol/world and assign source/session identity |
| 3 | CLIENT_CAPABILITIES | Client → server | Advertise supported domain/component schemas |
| 4 | SERVER_CAPABILITIES | Server → client | Publish negotiated schemas, permissions, and limits |
| 5 | SESSION_READY | Server → client | Complete session activation |
| 6 | TIME_SYNC_REQUEST | Client → server | Request a world-clock timing sample |
| 7 | TIME_SYNC_RESPONSE | Server → client | Return server receive/send simulation timestamps |
| 8 | ENTITY_CREATE | Server → client | Create an authorized world entity |
| 9 | ENTITY_BASELINE_STATE | Server → client | Deliver one initial component state packet reliably |
| 10 | ENTITY_BASELINE_COMPLETE | Server → client | Mark the entity's initial component set complete |
| 11 | ENTITY_DESTROY | Server → client | Remove an entity from the active world |
| 12 | ENTITY_AUTHORITY_TRANSFER | Server → client | Transfer entity update authority |
| 13 | ENTITY_ATTACH | Server → client | Attach one entity to another (for example, aircraft to carrier deck) |
| 14 | ENTITY_DETACH | Server → client | Remove an entity attachment |
| 15 | ENTITY_RESYNC_REQUEST | Client → server | Request an authoritative baseline after local state loss |
| 16 | CONTENT_MANIFEST | Server → client | Advertise immutable content objects and dependencies |
| 17 | CONTENT_REQUEST | Client → server | Request an authorized content object |
| 18 | CONTENT_ACCEPT | Server → client | Authorize a content transfer and describe its stream |
| 19 | CONTENT_COMPLETE | Client → server | Report verified content receipt |
| 20 | SESSION_HEARTBEAT | Client ↔ server | Session liveness and bounded diagnostics |
| 21 | SESSION_GOODBYE | Client ↔ server | Graceful session shutdown |
| 22 | ERROR | Client ↔ server | Structured protocol/application error |

A message type is not reliable merely because it has an assigned number. These messages are defined to be carried on the reliable Session Control Stream. FSDP packet types EntityLifecycle and Control remain reserved in FSDP v1 and MUST NOT be used as substitutes.

## 6. Handshake and session activation

The state plane MUST remain disabled until all activation steps succeed.

1. The client opens QUIC to the configured server, validates the server identity, negotiates ALPN `fg-fsdp/1`, and confirms a non-zero DATAGRAM capability.
2. The client opens bidirectional stream 0 and sends CLIENT_HELLO.
3. The server authenticates the client through its configured identity provider, using the TLS client-certificate principal or CLIENT_HELLO authentication profile/credential. Failed authentication terminates the session; no anonymous source ID is allocated unless the deployment explicitly authorizes an anonymous guest principal. The base protocol does not define a universal account, password, OAuth, or guest-token scheme: deployments MUST register and document their authentication profile, credential lifetime, replay policy, and revocation behavior.
4. The server selects the world/session, allocates a unique non-zero source ID for the client and a non-zero server-authority source ID for server-owned objects, generates a random session ID, and sends SERVER_HELLO.
5. The client sends CLIENT_CAPABILITIES.
6. The server computes the intersection of client, server, world, and authorization capabilities and sends SERVER_CAPABILITIES. Unsupported schema combinations are not silently downgraded.
7. The client validates the selected profile and sends no state until it receives SESSION_READY.
8. The server sends SESSION_READY with the world epoch and initial world-clock sample. The state plane becomes active only after the client validates this message.

Any failure in steps 1–8 closes the session. The client MUST NOT retry by falling back to plaintext FSDP.

### 6.1 CLIENT_HELLO fields

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | MinimumControlVersion | UInt16 | Yes | Lowest supported control version |
| 2 | MaximumControlVersion | UInt16 | Yes | Highest supported control version; >= minimum |
| 3 | ClientInstanceId | Bytes (16) | Yes | Random installation/runtime instance identifier; not an authentication credential |
| 4 | ClientBuild | Utf8 | Yes | 1–64 UTF-8 bytes; informational only |
| 5 | RequestedWorldId | Bytes (16) | No | Opaque world UUID; absent means server default |
| 6 | AuthenticationProfileId | UInt32 | Conditional | Non-zero deployment-registered authentication profile; absent only when TLS client-certificate identity is sufficient |
| 7 | AuthenticationCredential | Bytes | Conditional | 1–4,096 bytes; opaque credential for the selected profile, protected by the QUIC TLS channel and never logged |

### 6.2 SERVER_HELLO fields

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | SelectedControlVersion | UInt16 | Yes | Must be supported by the client |
| 2 | SessionId | Bytes (16) | Yes | Server-generated cryptographically random session identifier |
| 3 | AssignedSourceId | UInt32 | Yes | Non-zero; allocated by server after authentication |
| 4 | WorldId | Bytes (16) | Yes | Opaque world UUID |
| 5 | WorldEpoch | UInt64 | Yes | Server-generated world incarnation; changes when the world is reset/recreated |
| 6 | WorldClockId | Bytes (16) | Yes | Identifies the simulation-time clock domain shared by this world |
| 7 | WorldSimulationTimeUsec | UInt64 | Yes | Current world simulation timestamp in microseconds |
| 8 | MaximumClientToServerFSDPPacketSize | UInt16 | Yes | Server receive limit for client-originated FSDP packets, including 32-byte header; 33–1,200 |
| 9 | HeartbeatIntervalMsec | UInt32 | Yes | Server-selected liveness interval; configured bounded range 1,000–60,000 ms |
| 10 | ServerAuthoritySourceId | UInt32 | Yes | Non-zero source ID for server-owned world objects; unique within WorldEpoch and distinct from client source IDs |

The server MUST NOT accept AssignedSourceId or ServerAuthoritySourceId from the client. Both source IDs MUST be non-zero, distinct, and unique within the WorldEpoch. A source ID MUST NOT be reused within a WorldEpoch; if the 32-bit namespace is exhausted, the server MUST rotate WorldEpoch rather than reuse an ID. The server-authority source ID is reserved for server-published state and MUST NOT be assigned to a client.

### 6.3 Capability exchange

CLIENT_CAPABILITIES field 1 is a packed array of supported schemas. It begins with UInt16 count followed by 8-byte records: DomainId UInt16, ComponentId UInt16, MinimumSchemaVersion UInt16, MaximumSchemaVersion UInt16. Records MUST be sorted by (DomainId, ComponentId), unique, non-zero, and have minimum <= maximum. Maximum count is 256. Field 2 is MaximumServerToClientFSDPPacketSize UInt16, the maximum complete FSDP packet the client can receive, including the 32-byte header; valid range 33–1,200.

SERVER_CAPABILITIES field 1 is a packed array of selected schemas. It begins with UInt16 count followed by 12-byte records: DomainId UInt16, ComponentId UInt16, SelectedSchemaVersion UInt16, Permissions UInt16, MaximumStateRateHz UInt32. Records MUST be sorted and unique. Permissions bits are: 0x0001 may-send, 0x0002 may-receive, 0x0004 server-authoritative-only. Other bits are reserved and MUST be zero. MaximumStateRateHz is a server-enforced ceiling; zero means no client-originated updates are allowed.

SERVER_CAPABILITIES field 2 is the selected MaximumClientToServerFSDPPacketSize UInt16 and MUST NOT exceed SERVER_HELLO field 8. Field 3 is MaximumServerToClientFSDPPacketSize UInt16 and MUST NOT exceed the client's advertised receive limit. Field 4 is a packed list of supported/required content format identifiers. Content formats are described by the content profile; unknown required formats cause negotiation failure.

The server MUST intersect capabilities with world policy and authenticated principal permissions. Negotiating a schema does not grant authority to create or update arbitrary entities.

### 6.4 SESSION_READY fields

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | WorldEpoch | UInt64 | Yes | Must match SERVER_HELLO |
| 2 | WorldClockId | Bytes (16) | Yes | Must match SERVER_HELLO |
| 3 | WorldSimulationTimeUsec | UInt64 | Yes | Initial authoritative world simulation timestamp |
| 4 | InitialWorldManifestHash | Bytes (32) | Yes | Hash of the canonical world manifest sent/available for this session |
| 5 | ServerEntityRevision | UInt64 | Yes | Initial world entity-revision watermark |

SESSION_READY is unsolicited and therefore has RequestId zero. The server MUST send the manifest identified by InitialWorldManifestHash before SESSION_READY. The client MUST validate that manifest before enabling content-dependent entities. If it cannot validate the manifest, it MUST reject readiness and close or renegotiate the session.

## 7. World clock and timestamp semantics

All participants in one WorldEpoch share one WorldClockId and one authoritative simulation-time domain. FSDP header timestamps are microseconds in this world clock, not wall-clock time. A server restart or world reset that changes the time epoch MUST create a new WorldEpoch and WorldClockId.

TIME_SYNC_REQUEST fields:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | ClientMonotonicUsec | UInt64 | Yes | Client-local monotonic microseconds; not a wall-clock timestamp |

TIME_SYNC_RESPONSE fields:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EchoedClientMonotonicUsec | UInt64 | Yes | Exact echo of request field 1 |
| 2 | ServerReceiveWorldTimeUsec | UInt64 | Yes | Server world simulation time when request was received |
| 3 | ServerSendWorldTimeUsec | UInt64 | Yes | Server world simulation time when response was sent; >= field 2 |
| 4 | WorldClockId | Bytes (16) | Yes | Must match active WorldClockId |

Implementations MAY use repeated samples to estimate transport delay and simulation-time offset. They MUST NOT use wall-clock timestamps to order FSDP state streams or compare simulation times across WorldClockIds. Sequence numbers, not timestamps, decide per-stream freshness. A receiver MAY use timestamps for interpolation and expiry only after validating the WorldClockId.

## 8. Entity identity, creation, and baselines

### 8.1 Entity identifiers

Entity IDs MUST be allocated by the authoritative world server. An entity ID MUST be non-zero, unique within the WorldEpoch, and MUST NOT be reused until that WorldEpoch ends. This rule prevents delayed datagrams or stale references from attaching to a new entity that reused an old number.

The source ID identifies the authorized state publisher; the entity ID identifies the world object. They are distinct namespaces. All entity IDs are server-assigned and unique within WorldEpoch; source IDs are server-assigned and unique within WorldEpoch. When authority changes, the source ID changes while the entity ID remains stable. A client MUST NOT create its own entity ID or claim ownership by placing an arbitrary entity ID in an FSDP header.

### 8.2 ENTITY_CREATE fields

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EntityId | UInt32 | Yes | Non-zero, server-assigned |
| 2 | DomainId | UInt16 | Yes | Registered WorldDomain |
| 3 | OwnerSourceId | UInt32 | Yes | Non-zero; use ServerAuthoritySourceId for server-owned objects |
| 4 | EntityRevision | UInt64 | Yes | Monotonically increasing per entity |
| 5 | ModelContentHash | Bytes (32) | No | SHA-256 of the referenced immutable model package |
| 6 | EntityFlags | UInt32 | Yes | Defined bits: 0x1 static, 0x2 server-authoritative; all others reserved |
| 7 | ParentEntityId | UInt32 | No | Must be supplied only for initial attachment relationships; normal attachments use ENTITY_ATTACH |

An entity is not ACTIVE for simulation purposes until the client has received ENTITY_CREATE, all required ENTITY_BASELINE_STATE messages, and ENTITY_BASELINE_COMPLETE.

### 8.3 ENTITY_BASELINE_STATE

Field 1 is the complete encoded FSDP State packet as Bytes, including the 32-byte FSDP header. Its FSDP entity ID MUST match the entity being created; its domain/component/schema must have been negotiated; its source ID MUST equal the OwnerSourceId assigned by the server (including ServerAuthoritySourceId for server-owned entities); and its payload MUST pass structural and semantic validation.

Baseline packets are carried reliably on the Session Control Stream but retain the exact FSDP packet representation. The receiver initializes per-component sequence freshness from each baseline packet. Subsequent DATAGRAM updates for that stream MUST be strictly newer. A baseline MUST NOT be accepted if its source/entity/component authorization is invalid.

### 8.4 ENTITY_BASELINE_COMPLETE

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EntityId | UInt32 | Yes | Entity under construction |
| 2 | EntityRevision | UInt64 | Yes | Must match ENTITY_CREATE |
| 3 | ComponentCount | UInt16 | Yes | Number of baseline component packets delivered |
| 4 | BaselineDigest | Bytes (32) | Yes | SHA-256 over the concatenation of sorted complete baseline FSDP packet bytes |

Baseline packets MUST be sorted by (DomainId, ComponentId) ascending, with no duplicate pair. The digest is SHA-256 over the exact concatenated packet bytes in that order, without additional separators or length prefixes. The receiver MUST verify the count and digest before activating the entity. If verification fails, it MUST discard the partial entity state and request a fresh baseline. A receiver MUST NOT expose a half-created entity to physics or the property tree.

## 9. Entity lifecycle and authority

All lifecycle and ownership changes are server-authoritative, reliable, ordered, and revisioned. EntityRevision increments for every accepted lifecycle/attachment/ownership change. Replayed or stale revisions MUST be rejected.

### 9.1 ENTITY_DESTROY

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EntityId | UInt32 | Yes | Non-zero entity ID |
| 2 | EntityRevision | UInt64 | Yes | Must be strictly greater than the entity's current revision |
| 3 | ReasonCode | UInt16 | No | Deployment-defined reason code; zero means unspecified |
| 4 | RetainContentCache | UInt8 | No | Boolean 0 or 1; controls cache retention only, not entity state |

A destroy event invalidates all freshness entries for that entity and removes attachments. Content cache entries are independent and MAY remain until normal cache eviction.

### 9.2 ENTITY_AUTHORITY_TRANSFER

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EntityId | UInt32 | Yes | Non-zero entity ID |
| 2 | EntityRevision | UInt64 | Yes | Strictly greater than current revision |
| 3 | PreviousOwnerSourceId | UInt32 | Yes | Current authoritative source ID |
| 4 | NewOwnerSourceId | UInt32 | Yes | Non-zero authenticated source ID or ServerAuthoritySourceId |
| 5 | EffectiveWorldTimeUsec | UInt64 | Yes | Effective timestamp in active WorldClockId |

The server MUST stop accepting updates from the previous owner at the effective revision/time boundary and MUST reject further datagrams from that source for the transferred entity. The new owner begins a fresh sequence stream under its own source ID. EntityId remains stable; source/entity/component freshness state is distinct because the source ID changes.

### 9.3 ENTITY_ATTACH and ENTITY_DETACH

ENTITY_ATTACH fields:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | ParentEntityId | UInt32 | Yes | Non-zero parent entity ID |
| 2 | ChildEntityId | UInt32 | Yes | Non-zero child entity ID; MUST differ from parent |
| 3 | EntityRevision | UInt64 | Yes | New child entity revision |
| 4 | AttachmentProfileHash | Bytes (32) | Yes | Non-zero SHA-256 of authorized AttachmentProfile |
| 5 | AttachmentPointId | UInt32 | Yes | Non-zero ID declared by the profile for this parent model |
| 6 | RelativePose | Bytes | Yes | Complete Pose StatePayload for child-relative-to-parent pose |

RelativePose is the complete StatePayload (8-byte state prefix plus TLV data, but not the outer 32-byte FSDP packet header) for the Pose component, using the child's domain, schema version 1, CoordinateFrame=EntityLocal, and ReferenceEntity=ParentEntityId. AttachmentProfileHash resolves a validated profile defining permitted attachment points and behavior.

ENTITY_DETACH fields:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | ParentEntityId | UInt32 | Yes | Current non-zero parent entity ID |
| 2 | ChildEntityId | UInt32 | Yes | Current non-zero child entity ID |
| 3 | EntityRevision | UInt64 | Yes | New child entity revision |
| 4 | DetachWorldTimeUsec | UInt64 | Yes | Effective detach time in active WorldClockId |
| 5 | ResultingWorldPose | Bytes | Yes | Complete Pose StatePayload in ECEF or WGS-84 geodetic frame |

ResultingWorldPose is the complete Pose StatePayload (8-byte state prefix plus TLV data, without the outer packet header) in a world coordinate frame. Both attach and detach MUST be authorized by the server and applied atomically. Cyclic attachment graphs MUST be rejected. An entity MUST NOT be attached to more than one parent unless its profile explicitly defines multi-parent constraints.

These messages cover aircraft parking/launch/attachment to carrier decks, vehicles attached to carriers or trailers, and other explicit simulation relationships. They do not define catapult or arresting-wire physics; those remain component/profile behavior.

## 10. Recovery and resynchronization

Loss of one or more state datagrams is expected. A sequence gap alone MUST NOT trigger a resync request, because ordinary datagram loss is handled by newer updates.

A client SHOULD request resynchronization only when a component remains stale beyond its profile-defined timeout, a baseline is incomplete/invalid, a required entity reference is missing, or local state becomes unusable.

ENTITY_RESYNC_REQUEST fields:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | EntityId | UInt32 | Yes | Non-zero entity ID |
| 2 | ComponentId | UInt16 | Yes | Non-zero component identifier |
| 3 | LastAcceptedSequence | UInt32 | Yes | Most recent sequence accepted for the component, or zero if none |
| 4 | ReasonCode | UInt16 | Yes | 1 stale timeout, 2 invalid baseline, 3 missing reference, 4 local state loss |
| 5 | LastKnownEntityRevision | UInt64 | Yes | Most recent authoritative entity revision known to requester |

The server MUST authorize the request and rate-limit responses. It responds with a new reliable baseline or an ERROR. The client MUST treat the new baseline as a controlled stream reset; sequence freshness must be reinitialized only after the authenticated server authorizes that reset.

## 11. Content-control integration

CONTENT_MANIFEST advertises metadata and dependency hashes. CONTENT_REQUEST identifies a desired hash. CONTENT_ACCEPT authorizes a transfer on a separate server-initiated unidirectional QUIC stream. CONTENT_COMPLETE reports verified receipt. The exact manifest and stream byte layout are defined in [FSDP_CONTENT_DISTRIBUTION.md](FSDP_CONTENT_DISTRIBUTION.md).

The client MUST NOT fetch arbitrary external URLs supplied by another participant. Content requests MUST be scoped to server-authorized manifests and content formats.

## 12. Heartbeat, errors, and shutdown

### 12.1 SESSION_HEARTBEAT

The heartbeat is not a substitute for QUIC transport keepalive or path validation. It carries bounded application diagnostics:

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | WorldEpoch | UInt64 | Yes | Must match active WorldEpoch |
| 2 | WorldSimulationTimeUsec | UInt64 | Yes | Timestamp in active WorldClockId |
| 3 | ActiveEntityCount | UInt32 | Yes | Bounded count, advisory only |
| 4 | ReceiveQueueDropCount | UInt32 | Yes | Counter since session start; may saturate |
| 5 | ClientStateDatagramRate | UInt32 | Yes | Current client-originated state packets per second; advisory only |

The server MAY return an ERROR or terminate a session whose epoch, rate, or count contradicts server state. Counters are advisory and MUST NOT grant authority.

### 12.2 ERROR

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | ErrorCode | UInt16 | Yes | 1 unsupported version, 2 unsupported schema, 3 authentication failure, 4 authorization failure, 5 malformed message, 6 entity not found, 7 stale revision, 8 content unavailable, 9 rate limited, 10 MTU mismatch, 11 server capacity, 12 internal failure |
| 2 | Severity | UInt8 | Yes | 1 recoverable request error, 2 session-fatal |
| 3 | RelatedRequestId | UInt32 | Yes | Request ID being answered; zero for unsolicited error |
| 4 | Message | Utf8 | No | Valid UTF-8, maximum 256 bytes, no control characters |

Implementations MUST NOT expose secrets, credentials, private filesystem paths, or internal stack traces in error text.

### 12.3 SESSION_GOODBYE

| ID | Field | Type | Required | Constraints |
|---:|---|---|---|---|
| 1 | ReasonCode | UInt16 | No | Deployment-defined close reason; zero means unspecified |
| 2 | FinalWorldSimulationTimeUsec | UInt64 | No | Final client/server world timestamp in active WorldClockId |

The server MUST retire the source ID permanently for the remainder of WorldEpoch, remove or transfer ownership, and invalidate associated sequence-table entries when the session closes. All clients MUST clear the sequence table when WorldEpoch changes. Entity lifecycle policy determines whether owned entities are destroyed, transferred to server authority, or retained as inactive objects.

## 13. Security and abuse controls

Before processing any client-originated control message or state datagram, the server MUST bind it to the authenticated QUIC connection and assigned source ID. Client-originated source IDs MUST match the assigned source ID exactly. Clients MUST accept relayed state only from the authenticated world server and validate the server-authorized source/entity ownership table.

Implementations MUST enforce:
- bounded control frame size, TLV count, active entities, attachments, and concurrent content streams;
- authentication before source/entity/sequence-table allocation;
- per-source and per-entity datagram rates, byte rates, and burst budgets;
- independent rate limits for entity creation, destroy, ownership, resync, and content requests;
- strict domain/component/schema authorization before applying state;
- expiry and cleanup of sessions, entities, and sequence windows;
- no arbitrary remote code, scripts, plugins, executable assets, or untrusted URLs in content;
- no 0-RTT application data in the initial profile;
- no plaintext fallback on handshake or certificate failure.

The QUIC library MUST own TLS key management, packet protection, congestion control, loss recovery, connection IDs, and path validation. Application code MUST NOT reimplement these mechanisms.

Network callbacks MUST validate framing and enqueue bounded immutable messages; they MUST NOT mutate FlightGear's simulation property tree or physics state directly. Application of validated control/state messages occurs on the simulation update thread or another explicitly synchronized owner.

## 14. Conformance and test requirements

Before a server/client pair claims FSDP Session-Control v1 compatibility, tests MUST cover:

1. Exact frame-header and message-body golden vectors for CLIENT_HELLO, SERVER_HELLO, capability records, ENTITY_CREATE, ENTITY_BASELINE_STATE, and ENTITY_ATTACH.
2. Partial stream reads, concatenated frames, stream closure mid-header/body, over-limit body lengths, duplicate fields, invalid primitive types, and malformed UTF-8.
3. Protocol-version mismatch, authentication failure, wrong source ID, expired/reused source ID, and world-epoch reset.
4. Capability intersection, unsupported schema rejection, server permission filtering, and rate-limit enforcement.
5. Entity create/baseline/digest/activation atomicity; stale revision, duplicate request, destroy, authority transfer, attachment cycle, and detach tests.
6. Datagram size boundary tests using actual QUIC DATAGRAM frame and path-MTU overhead; no IP fragmentation assumption.
7. Reconnect, resync, server restart, source cleanup, entity cleanup, and bounded-memory tests.
8. Loss, reordering, jitter, malicious peers, malformed packet floods, and multi-client fan-out.

The repository implements the generic 16-byte FGSC control-frame encoder/decoder and validates TLV framing/duplicate IDs. It does not implement the QUIC connection, TLS authentication, handshake state machine, message-specific control-body codecs, server authority, or the message handlers listed above. This list is a future conformance gate, not a statement of passing runtime tests.

## 15. Standards references

- [RFC 9000 — QUIC: A UDP-Based Multiplexed and Secure Transport](https://www.rfc-editor.org/rfc/rfc9000.html)
- [RFC 9001 — Using TLS to Secure QUIC](https://www.rfc-editor.org/rfc/rfc9001.html)
- [RFC 9002 — QUIC Loss Detection and Congestion Control](https://www.rfc-editor.org/rfc/rfc9002.html)
- [RFC 9221 — An Unreliable Datagram Extension to QUIC](https://www.rfc-editor.org/rfc/rfc9221.html)
- [RFC 9114 — HTTP/3](https://www.rfc-editor.org/rfc/rfc9114.html) (informative only; FSDP does not require HTTP/3)

## 16. Revision history

| Revision | Date | Change |
|---|---|---|
| Draft 0.3 | 2026-12-13 | Corrected QUIC DATAGRAM negotiation/size semantics, stream-ID rules, control-body bounds, and SESSION_READY manifest gating. |
| Draft 0.2 | 2026-12-13 | Clarified authenticated source assignment, server-authority source identity, directional datagram limits, baseline ordering/digest, and attachment pose payload encoding. |
| Draft 0.1 | 2026-12-13 | Initial FSDP v1 QUIC session, control, authority, baseline, and recovery design. |
