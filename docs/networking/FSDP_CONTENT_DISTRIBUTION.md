# FSDP v1 Content Manifest and Distribution Protocol

**Status:** Experimental design specification; fixed 56-byte FGCT content-stream header codec implemented and tested; manifest/transfer/cache handlers not implemented.  
**Document revision:** Draft 0.4 — 2026-12-13.  
**Transport:** Authenticated FSDP-over-QUIC session and reliable unidirectional streams  
**Scope:** World/locale manifests, terrain/scenery/model assets, textures/liveries, and control/animation/lighting profiles

This document defines immutable content identity, manifests, dependency resolution, authorization, transfer framing, cache rules, and safe validation. It supplements [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md), [FSDP_SCHEMA_REGISTRY.md](FSDP_SCHEMA_REGISTRY.md), and [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md).

This is an experimental project specification, not an IETF RFC. It does not claim that content transfer, an asset cache, or safe asset loaders are implemented in FlightGear by this branch.

## 1. Goals and non-goals

Content distribution supplies immutable assets required to interpret or render world-state records. It is separate from high-rate FSDP state datagrams.

It covers:
- world and locale manifests;
- terrain tiles, airport/scenery packages, and dynamic-object model definitions;
- model geometry, textures, and liveries;
- control, animation, lighting, cloud, effect, and attachment profiles;
- deterministic ephemeris/catalogue data where a deployment requires it.

It does not transmit per-frame state, executable scripts, plugins, binaries, arbitrary URLs, or mutable filesystem paths. State changes remain FSDP datagrams or reliable session/control events.

A content object is immutable. A changed byte sequence creates a new object hash and therefore a new content identity. Updates to an asset never overwrite an existing hash-addressed object.

## 2. Content object identity

Every content object is identified by the SHA-256 digest of its exact transmitted byte sequence:

`ObjectHash = SHA-256(ContentBytes)`

The digest is 32 raw bytes in binary protocol messages and lower-case 64-character hexadecimal in canonical JSON manifests.

The object hash is not a publisher identity or authorization decision. The manifest containing it must be received over an authenticated server session and authorized for the selected world. The receiver MUST verify the digest after transfer and before parsing, caching, or using the object.

No filename or external URL is part of the object identity. A human-readable label MAY appear in a manifest for UI purposes, but MUST NOT be interpreted as a path or fetched as a URL.

## 3. Canonical manifest format

### 3.1 Encoding and hashing

Manifest documents use UTF-8 JSON constrained to I-JSON and canonicalized using the JSON Canonicalization Scheme (JCS), RFC 8785. The manifest hash is SHA-256 over the exact canonical UTF-8 bytes. Producers MUST emit canonical bytes; consumers MUST reject non-canonical encodings, duplicate JSON member names, invalid UTF-8, non-I-JSON values, or invalid schema. Do not hash a reserialized implementation-specific representation.

Because JCS uses IEEE-754 binary64 JSON numbers, all byte lengths and other integers larger than 2^53-1 MUST be represented as decimal strings. The schema below uses decimal strings for byte lengths. Floating-point values in content profiles MUST be finite.

### 3.2 World manifest

A World Manifest is a canonical JSON object with these required members:

| Member | Type | Rule |
|---|---|---|
| `manifestType` | string | Exact value `fg-fsdp-world` |
| `manifestVersion` | integer | `1` |
| `worldId` | string | UUID identifying the world |
| `worldEpoch` | decimal string | Unsigned 64-bit world incarnation |
| `objects` | array | Object descriptors sorted by `sha256`, unique |
| `locales` | array | Locale manifest hashes sorted ascending, unique |

A World Manifest identifies the immutable content set and the locale manifests available in that world epoch. It MUST NOT contain absolute paths, local filesystem paths, URLs, credentials, or executable code.

### 3.3 Locale manifest

A Locale Manifest is a canonical JSON object with these required members:

| Member | Type | Rule |
|---|---|---|
| `manifestType` | string | Exact value `fg-fsdp-locale` |
| `manifestVersion` | integer | `1` |
| `localeId` | string | Stable locale identifier; 1–128 UTF-8 bytes |
| `worldId` | string | UUID matching the active world |
| `coverage` | object | Geographic bounds and/or tile-index coverage according to the locale profile |
| `objects` | array | Object descriptors sorted by `sha256`, unique |

Locale manifests describe content identity and dependencies, not runtime object positions. A locale's terrain/scenery may be tiled, but the tile addressing scheme MUST be defined by its declared locale profile; clients MUST NOT infer tile identity from an arbitrary filename.

### 3.4 Object descriptor

Each `objects[]` entry contains:

| Member | Type | Required | Rule |
|---|---|---|---|
| `sha256` | string | Yes | Lower-case 64-character SHA-256 hex |
| `contentType` | integer | Yes | ContentType registry value |
| `formatId` | integer | Yes | ContentFormat registry value |
| `formatVersion` | integer | Yes | Non-zero format version |
| `byteLength` | decimal string | Yes | Unsigned byte count; bounded by local policy |
| `dependencies` | array | Yes | Sorted unique array of SHA-256 hashes; empty when none |
| `required` | boolean | Yes | Whether the selected world profile requires the object |
| `label` | string | No | Human-readable label only; never a path or URL |

Dependency graphs MUST be acyclic. Every dependency hash MUST resolve to an object in the same authorized manifest set or to a previously approved object in the local content cache. A manifest MUST NOT silently substitute one hash for another. A receiver MUST reject a manifest with duplicate object hashes, missing required dependencies, cycles, unsupported required formats, or configured resource limits exceeded.

## 4. Content type registry

ContentType values are UInt16:

| Value | Name | Meaning |
|---:|---|---|
| 1 | WorldManifest | Root world content manifest |
| 2 | LocaleManifest | Geographic locale manifest |
| 3 | TerrainTile | Immutable terrain tile |
| 4 | SceneryPackage | Static or dynamic scenery definitions and geometry |
| 5 | ModelGeometry | Model geometry for an entity |
| 6 | Texture | Texture/image resource |
| 7 | Livery | Model appearance/livery package |
| 8 | ControlProfile | Control channel definitions |
| 9 | AnimationProfile | Animation channel definitions |
| 10 | LightingProfile | Light channel definitions |
| 11 | CloudProfile | Cloud rendering/physical profile |
| 12 | EffectProfile | Transient effect profile |
| 13 | AttachmentProfile | Attachment points and allowed relationships |
| 14 | EphemerisCatalogue | Deterministic celestial catalogue/parameters |
| 15 | MaterialProfile | Material and surface properties |
| 16 | DeckOperationsProfile | Carrier deck equipment/state/mask semantics |
| 17 | BehaviorProfile | Profile-bound agent behavior states and channels |
| 18 | SpeciesProfile | Ambient animal morphology, locomotion and deterministic population rules |

Unknown content types MUST be rejected unless explicitly registered by a negotiated extension.

## 5. Content format registry

FormatId values are UInt16. Initial portable formats:

| Value | Name | Allowed use |
|---:|---|---|
| 1 | FSDP-JCS-Profile-v1 | Canonical JCS JSON for control, animation, lighting, cloud, effect, attachment, deck-operations, behavior, species, and material profiles |
| 2 | FSDP-JCS-Manifest-v1 | Canonical JCS JSON for world and locale manifests |
| 3 | glTF-2.0-GLB-Safe | Single-file GLB model geometry; only allowlisted non-executable core features/extensions |
| 4 | PNG | Raster texture |
| 5 | JPEG | Raster texture |
| 6 | KTX2 | GPU texture/container; decoder limits and supported supercompression modes negotiated |

FlightGear-native scenery/terrain formats that do not yet have a documented portable parser profile MUST use an explicitly negotiated extension format ID. Implementations MUST NOT assume that two clients interpret an opaque binary identically just because both accept its content hash.

Unknown required format IDs cause the world content selection to fail. Optional unsupported objects MAY be omitted only when no required object depends on them.

## 6. Profile document schemas

Profiles are immutable FSDP-JCS-Profile-v1 content objects. Every profile has these top-level members:
- `profileType`: exact profile type string;
- `profileVersion`: integer `1`;
- `profileId`: non-zero UInt32 represented as an integer.

Channel-bearing profile types additionally define a `channels` array sorted by numeric `id`, with no duplicates. Each profile type defines its own remaining required members. Profile documents MUST be canonical JCS bytes. Names/labels are informational; numeric IDs are authoritative. A profile is applied only when its SHA-256 digest matches the hash referenced by the component state and its type matches the component. A profile's numeric ProfileId is scoped to profile type plus model/species/variant in an authorized world manifest; the hash is the immutable content identity.

### 6.1 Control profile

`profileType` is `fg-control-profile`. Each channel entry contains:
- `id`: non-zero UInt16;
- `semantic`: stable profile-specific token string;
- `unit`: unit token (for example `normalized`, `deg`, `rad`, `percent`, `rpm`);
- `minimum`, `maximum`, `neutral`: finite numbers with minimum < maximum and neutral within the interval;
- `deadband`: finite non-negative number not exceeding half the interval;
- `direction`: `positive` or `negative` relative to the profile's declared semantic;
- `kind`: `continuous` or `discrete`;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

A profile MUST NOT reuse one channel ID for different meanings. Channel semantics, coordinate axes, engine associations, discrete values, and sign conventions are profile-defined. For a given model/variant scope, ProfileId MUST be unique among authorized profile objects in the active world manifest. The manifest MUST NOT map one ProfileId to multiple control-profile hashes in the same scope. The manifest may identify the specific aircraft/rotorcraft/vehicle model and compatible variant hashes.

### 6.2 Animation profile

`profileType` is `fg-animation-profile`. Each channel entry contains:
- `id`: non-zero UInt16;
- `semantic`: profile-specific animation token;
- `unit`: unit token;
- `minimum`, `maximum`: finite numbers with minimum < maximum;
- `interpolation`: `step`, `linear`, or `angle-wrap`;
- `updatePolicy`: `state-driven` or `locally-derived`;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

Profiles map channel IDs to model-defined animation mechanisms. Model asset bindings and animation targets MUST be validated during asset loading. An animation profile MUST NOT contain script source, code, dynamic library references, or arbitrary command strings.

### 6.3 Lighting profile

`profileType` is `fg-lighting-profile`. Each channel entry contains:
- `id`: non-zero UInt16;
- `semantic`: profile-specific light token;
- `position`: model-local 3-vector in metres;
- `direction`: optional normalized model-local 3-vector;
- `maximumIntensity`: finite non-negative number;
- `behavior`: `steady`, `strobe`, `beacon`, or `navigation`;
- `periodUsec`: positive integer for periodic behavior, absent for steady;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

A lighting profile MUST NOT carry executable shaders or arbitrary shader source. Rendering shaders remain client-installed resources. Flash timing MUST derive from shared world simulation time and the profile period/phase, not from a high-rate per-frame toggle stream.

### 6.4 Cloud profile

`profileType` is `fg-cloud-profile`. It defines model-independent rendering and optional physical parameter defaults for CloudLayer records. Required members:
- `profileId`: non-zero UInt32;
- `supportedCloudTypes`: sorted unique array of CloudType values 1–10;
- `renderingModel`: registered token such as `layered-volume-v1`;
- `maximumLayerDepthM`: finite positive limit;
- `maximumCoverageFraction`: finite value in [0, 1];
- `description`: optional informational string, maximum 128 UTF-8 bytes.

The CloudProfile object hash MUST equal the CloudProfileHash field in the CloudLayer component. A profile MUST NOT override the component's transmitted base/top altitude, coverage, validity interval, or explicit water-content fields. It may define local rendering/material parameters and default behavior only when the schema permits defaults. Unsupported renderingModel tokens make a required profile unsupported.

### 6.5 Effect profile

`profileType` is `fg-effect-profile`. Required members:
- `profileId`: non-zero UInt32;
- `effectKind`: EffectKind value 1–10 and MUST equal the EffectTypeId in the component;
- `allowedGeometry`: sorted unique array of EffectGeometry values currently supported by this profile;
- `renderingModel`: registered non-executable token such as `aurora-curtain-v1`, `lightning-flash-v1`, or `volumetric-smoke-v1`;
- `maximumIntensity`: finite value in [0, 1];
- `maximumLifetimeUsec`: positive unsigned integer represented as a decimal string;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

The EffectProfile object hash MUST equal the EffectProfileHash field in the EffectVolume component. When EffectTypeId is Other, EffectProfileHash is REQUIRED. For common effect kinds, the profile MAY be omitted when a compatible built-in rendering model is available. A profile MUST NOT contain script source, executable code, arbitrary shader source, external URLs, or filesystem paths. The receiver MUST reject geometry, intensity, or lifetime values outside the profile's declared limits.

### 6.6 Deck operations profile

`profileType` is `fg-deck-operations-profile`. Required members:
- `profileId`: non-zero UInt32;
- `compatibleModelHashes`: sorted unique list of authorized carrier-model SHA-256 hashes;
- `deckStates`: sorted unique array of state descriptors, each with a non-zero UInt16 `id`, stable `semantic` token, and allowed-transition list;
- `catapults`, `arrestingWires`, `elevators`: equipment arrays, each item containing non-zero `equipmentId`, unique mask bit index 0–31 within that equipment class, stable `semantic`, and a state catalogue;
- `windConvention`: exact token `relative-toward-deck`;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

Each 32-bit equipment mask uses bit 0 as the least significant bit. A set bit means the equipment is in the state named by that mask's profile-specific active-state convention; the profile MUST define that convention for every equipment item. Unassigned mask bits MUST be zero. Equipment IDs and mask-bit indices MUST be unique within each equipment class. DeckState values, transitions, catapult/wire/elevator states, and whether equipment is operational are profile-defined, not globally assumed. The DeckProfileHash in DeckOperations MUST match this object's hash. The receiver MUST reject a model mismatch, an undefined state ID, or a mask bit not assigned in the profile.

### 6.7 Behavior profile

`profileType` is `fg-behavior-profile`. Required members:
- `profileId`: non-zero UInt32;
- `states`: sorted unique state descriptors with non-zero UInt16 `id`, stable `semantic` token, and a sorted allowed-transition list;
- `channels`: sorted unique channel descriptors with non-zero UInt16 `id`, `semantic`, `unit`, finite `minimum`/`maximum` where minimum < maximum, and `updatePolicy` (`authoritative`, `deterministic-local`, or `visual-local`);
- `transitionModel`: registered non-executable token describing transition interpretation;
- `determinismVersion`: non-zero UInt16 identifying the deterministic behavior algorithm contract;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

The behavior profile MUST define all state IDs and channel IDs accepted by Behavior component records. Numeric channels are data, never script expressions or commands. A receiver MUST reject unknown states/channels, invalid transitions, non-finite values, or values outside profile ranges. A behavior profile MUST NOT contain executable code, script source, plugin names, dynamic-library paths, or external URLs.

### 6.8 Species profile

`profileType` is `fg-species-profile`. Required members:
- `profileId`: non-zero UInt32;
- `speciesId`: stable 1–64 UTF-8 byte species token;
- `modelContentHash`: SHA-256 of an authorized immutable model/geometry object;
- `animationProfileHash`: SHA-256 of a compatible AnimationProfile;
- `behaviorProfileHash`: SHA-256 of a compatible BehaviorProfile;
- `locomotionModes`: sorted unique subset of `fly`, `walk`, `swim`, `glide`, `hover`;
- `bodyDimensionsM`: positive finite length/width/height;
- `massKg`: positive finite mass;
- `collisionModel`: registered non-executable token and positive finite collision bounds;
- `maximumPopulationCount`: integer 1–10,000,000;
- `populationAlgorithm`: exact registered deterministic initialization token;
- `populationAlgorithmVersion`: non-zero UInt16;
- `maximumSpeedMps` and `maximumAccelerationMps2`: finite positive limits;
- `description`: optional informational string, maximum 128 UTF-8 bytes.

The species profile MUST bind the referenced model, animation, and behavior profiles by hash and MUST validate that those profiles are authorized and mutually compatible. PopulationField Count MUST NOT exceed maximumPopulationCount. The population algorithm defines deterministic initial placement and animation phase from the PopulationField DeterministicSeed; it MUST use a specified algorithm/version and integer-defined random stream so initial layouts do not depend on platform floating-point RNG behavior. Subsequent local flock/swarm motion may be visual/local unless synchronized Behavior state is explicitly published. Clients MUST NOT treat local procedural motion as authoritative flight dynamics.

Individual animals that users can pilot/control are represented as separate AmbientLife entities and follow normal source/entity authority rules. PopulationField is an aggregate rendering/simulation descriptor; it does not allocate one network entity or one sequence stream per animal.

### 6.9 Attachment profile

`profileType` is `fg-attachment-profile`. It declares allowed parent/child domain pairs and named attachment points. Each attachment point has a non-zero UInt32 id, a stable name, a model-local transform, an allowed child-domain list, and a maximum simultaneous child count. The server enforces the profile before issuing ENTITY_ATTACH. Cyclic attachment graphs remain forbidden.

## 7. CONTENT_MANIFEST control message

The reliable control-plane CONTENT_MANIFEST message carries one canonical manifest per frame. Fields:

| ID | Field | Type | Required | Rule |
|---:|---|---|---|---|
| 1 | ManifestHash | Bytes (32) | Yes | SHA-256 of exact canonical JSON bytes |
| 2 | ManifestKind | UInt16 | Yes | 1 WorldManifest, 2 LocaleManifest |
| 3 | ManifestByteLength | UInt32 | Yes | 1–49,152 bytes |
| 4 | ManifestBytes | Bytes | Yes | Exact canonical JCS UTF-8 bytes |
| 5 | WorldEpoch | UInt64 | Yes | Must match active session world epoch |

The control frame body limit is 65,536 bytes. Because TLV framing overhead is present, ManifestByteLength MUST NOT exceed 49,152. The client verifies the digest, canonical JSON encoding, manifest schema, world ID/epoch, dependency graph, and local limits before accepting the manifest. The client MUST NOT accept a manifest from another source participant; only the authenticated server can publish authoritative world content.

## 8. Content request and authorization

CONTENT_REQUEST fields:
- field 1 ObjectHash: Bytes (32), required;
- field 2 Priority: UInt8, required; 0 background, 1 normal, 2 urgent;
- field 3 MaximumAcceptedBytes: UInt64, required; client quota ceiling.

The server MUST verify that the hash appears in a currently authorized manifest, that the client is entitled to the object, that the format is supported, and that the requested size does not exceed policy. Requests MUST be rate-limited by principal and session. A client MUST NOT request an object solely by supplying a hash that was never authorized by a manifest.

CONTENT_ACCEPT fields:
- field 1 ObjectHash: Bytes (32), required;
- field 2 StreamId: UInt64, required; server-initiated unidirectional QUIC stream ID;
- field 3 ByteLength: UInt64, required; exact expected content length;
- field 4 ContentType: UInt16, required;
- field 5 FormatId: UInt16, required;
- field 6 FormatVersion: UInt16, required;
- field 7 TransferId: Bytes (16), required; random transfer instance ID.

If unavailable or rejected, the server sends ERROR with an appropriate code rather than opening a stream. One accepted request authorizes exactly one object transfer. A transfer ID MUST NOT be reused within a session.

## 9. Content stream framing

Each accepted object is delivered over one server-initiated unidirectional QUIC stream. The stream begins with a fixed 56-byte header. Its canonical bytes are published in [FSDP_RELIABLE_CONFORMANCE_VECTORS.json](FSDP_RELIABLE_CONFORMANCE_VECTORS.json):

| Offset | Size | Field | Rule |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII `FGCT` |
| 4 | 2 | Version | `1` |
| 6 | 2 | Flags | Reserved; zero |
| 8 | 32 | ObjectHash | Exact SHA-256 from manifest/CONTENT_ACCEPT |
| 40 | 8 | ByteLength | Exact content byte count, big-endian UInt64 |
| 48 | 2 | ContentType | Must match the accepted manifest |
| 50 | 2 | FormatId | Must match the accepted manifest |
| 52 | 2 | FormatVersion | Must match the accepted manifest |
| 54 | 2 | Reserved | Zero |

The stream ID is a QUIC 62-bit integer: `StreamId & 0x03` MUST equal `0x03`, indicating a server-initiated unidirectional stream. The QUIC stack allocates and opens the stream; applications MUST NOT manufacture or reuse IDs. The stream then carries exactly ByteLength raw object bytes and MUST terminate with QUIC FIN. The receiver MUST reject a stream whose ID was not authorized by CONTENT_ACCEPT, whose ID is not server-initiated unidirectional (`StreamId & 0x03 != 0x03`), whose header disagrees with the accepted descriptor, whose body is shorter or longer than ByteLength, or whose stream resets before completion. There is no application-level chunk framing in v1; QUIC stream offsets and reliable delivery provide ordering and retransmission.

V1 does not define partial resume. After interrupted transfer, the client MUST request the entire object again. A future ranged-transfer extension may add resumable chunks without changing object identity.

## 10. Verification, installation, and cache

The receiver processing order is:

1. Validate stream ID and header against CONTENT_ACCEPT.
2. Enforce per-object, per-session, per-principal, and global byte quotas before writing data.
3. Stream bytes to a bounded temporary object store; do not load an unbounded object fully into memory.
4. Require exact declared length and normal stream FIN.
5. Compute SHA-256 over the exact received bytes and compare with ObjectHash.
6. Parse using the declared content-type/format-specific validator in a sandboxed or resource-limited context.
7. Validate all declared dependencies and profile references.
8. Atomically promote the object into the content-addressed cache only after every check succeeds.
9. Send CONTENT_COMPLETE with the transfer result.

CONTENT_COMPLETE fields:
- field 1 ObjectHash: Bytes (32), required;
- field 2 StreamId: UInt64, required;
- field 3 Result: UInt16, required (0 verified/installed, 1 aborted, 2 unsupported format, 3 digest mismatch, 4 quota exceeded, 5 invalid content, 6 missing dependency);
- field 4 ActualByteLength: UInt64, required.

A failed object MUST NOT enter the trusted cache. A digest mismatch or malformed content SHOULD be logged against the authenticated server transfer and MAY terminate the session under deployment policy.

The cache key is ObjectHash. Objects are immutable and may be shared by different worlds only after independent authorization checks. Cache eviction MAY use LRU or another policy but MUST NOT remove an object currently referenced by an active entity, active locale, or in-progress transfer. Deleting content from the cache MUST NOT alter any world manifest.

## 11. Locale, scenery, and terrain behavior

World and locale manifests are the distribution roots. A locale is a dependency graph of immutable content objects: terrain tiles, airport packages, static scenery, models, textures, materials, and profile documents. Clients load only the requested/visible locale subset, subject to manifest authorization and memory/disk budgets.

Static scenery and terrain MUST NOT be streamed as high-rate FSDP State packets. Dynamic objects associated with scenery (moving bridges, cranes, doors, airport equipment, dynamic lights) use WorldDomain::DynamicScenery and the appropriate state components after their model/profile content is available.

A terrain tile addressing profile MUST define:
- coordinate reference system and datum;
- tile index and level/LOD convention;
- geographic coverage and edge adjacency;
- elevation units and vertical datum;
- mesh/texture coordinate conventions;
- seam and neighbor consistency rules;
- format version and supported compression;
- maximum tile dimensions, vertex counts, texture dimensions, and decoded memory.

Until a FlightGear-native terrain/scenery format profile is specified and tested, implementations MUST treat that format as a negotiated extension and MUST NOT claim cross-implementation terrain interoperability.

## 12. Resource and security requirements

Content is untrusted input even when received from an authenticated server. TLS authenticates the session endpoint; it does not make malformed model or image data safe.

Implementations MUST:
- reject unsupported required formats and malformed manifests before transfer;
- cap manifest size, dependency count, transfer concurrency, total bytes, object size, decoded dimensions, and decompressed size;
- defend against integer overflow, zip bombs, decompression bombs, archive path traversal, symbolic-link traversal, duplicate file names, and case-collision attacks;
- never extract an archive to an unrestricted filesystem path;
- validate geometry counts, index ranges, texture dimensions, profile channel limits, and dependency graph depth;
- prohibit script, plugin, executable, shader-source, or dynamic-library content in v1;
- parse complex formats in a sandbox/resource-limited worker where practical;
- use temporary files and atomic cache promotion;
- never load content by untrusted URL or supplied filename;
- preserve an auditable mapping from manifest hash to object hashes and validation result.

A content hash proves byte identity, not that the object is safe or authorized. Both manifest authorization and format validation are required.

## 13. Conformance tests

A conforming implementation MUST test:
1. JCS byte-for-byte manifest hash vectors, duplicate JSON keys, non-canonical encodings, invalid UTF-8, and unsafe integer handling.
2. World/locale manifest schema validation, sorted/duplicate object descriptors, dependency resolution, missing dependencies, cycles, and size ceilings.
3. Exact 56-byte content stream header vectors and all field mismatch cases.
4. Truncated, reset, overlong, wrong-stream, wrong-hash, wrong-format, and interrupted content streams.
5. SHA-256 success/failure, content type/format mismatch, invalid profile documents, and invalid asset data.
6. Quota enforcement, concurrent-transfer limits, partial writes, disk-full behavior, crash recovery, and atomic cache promotion.
7. Archive/path traversal, decompression bombs, oversized geometry/images, malicious profile values, and untrusted script/URL rejection.
8. Locale tile boundaries, neighbor consistency, LOD transitions, dynamic scenery references, and cache eviction while assets remain referenced.

The repository implements the fixed 56-byte FGCT content-stream header encoder/decoder and C++ golden/malformed header tests. It does not implement canonical manifest parsing/hashing, transfer authorization, QUIC stream lifecycle, object I/O, digest verification, sandboxed asset parsing, or content cache management. These are future conformance gates, not passing runtime tests.

## 14. Standards references

- [RFC 8785 — JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785.html)
- [RFC 8259 — The JSON Data Interchange Format](https://www.rfc-editor.org/rfc/rfc8259.html)
- [RFC 7493 — The I-JSON Message Format](https://www.rfc-editor.org/rfc/rfc7493.html)
- [RFC 9000 — QUIC](https://www.rfc-editor.org/rfc/rfc9000.html)
- [RFC 9001 — Using TLS to Secure QUIC](https://www.rfc-editor.org/rfc/rfc9001.html)

## 15. Revision history

| Revision | Date | Change |
|---|---|---|
| Draft 0.5 | 2026-12-13 | Implemented and tested the 56-byte FGCT content-stream header codec; clarified remaining transfer/manifest/cache scope. |
| Draft 0.4 | 2026-12-13 | Added deck-operations, behavior, and species profiles; documented AmbientLife and aggregate population content dependencies. |
| Draft 0.3 | 2026-12-13 | Added portable CloudProfile and EffectProfile contracts and their bindings to state components. |
| Draft 0.2 | 2026-12-13 | Clarified profile-ID/hash binding and server-initiated unidirectional QUIC stream-ID requirements. |
| Draft 0.1 | 2026-12-13 | Initial content identity, canonical manifests, profile document, QUIC stream transfer, cache, locale/scenery, and security requirements. |
