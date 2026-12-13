# FSDP v1 World-State Schema Registry

**Status:** Experimental registry for the FSDP v1 codec foundation.  
**Document revision:** Draft 0.8 — 2026-12-13.  
**Normative scope:** The common state prefix, TLV framing, and the initial field-ID allocations below.  
**Not yet standardized:** Every FlightGear property mapping, fully profile-aware validation, and a frozen production compatibility profile. Session/control and content distribution are specified separately but not implemented.

This document supplements [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md), [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md), and [FSDP_CONTENT_DISTRIBUTION.md](FSDP_CONTENT_DISTRIBUTION.md). The protocol document defines packet framing; the session specification defines authority and lifecycle; the content specification defines immutable profile/asset identity and transfer. This document defines the application-state vocabulary. It is written so independent implementations can agree on the same bytes without depending on FlightGear's C++ object layouts.

The registry is experimental. Do not treat it as a published Internet standard or assume wire compatibility with unrelated implementations. A future stable release must freeze the registry and publish conformance vectors before claiming interoperability.

## 1. Normative language and compatibility

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHOULD**, **SHOULD NOT**, and **MAY** are to be interpreted as normative requirements.

A state schema is identified by the tuple:

`(WorldDomain, ComponentKind, schemaVersion)`

A field is identified within that schema by its 16-bit field ID. Field IDs are not globally unique across components. Once a field ID is published for a schema version, its meaning and primitive type MUST NOT be changed in that version. A changed interpretation requires a new schema version or a new field ID.

Unknown non-zero domain IDs, component IDs, and field IDs are extension points. A receiver that does not understand a domain/component MUST NOT apply it to simulation state. It MAY skip the complete state record after structural validation. A receiver that understands the component but not a field ID MAY skip that field using its TLV length, provided the component schema does not mark it as critical/required. FSDP v1 currently has no critical-field flag, so a component implementation MUST reject a record when it cannot safely ignore an unknown field.

Unknown primitive type codes are not skippable in v1 and MUST be rejected because the value's framing semantics are unknown.

## 2. World-domain and component identifiers

The following values match the experimental C++ registry. Values are UInt16. These IDs are stable within the current experimental registry and MUST NOT be recycled.

### 2.1 WorldDomain

| Value | Identifier | Scope |
|---:|---|---|
| 1 | Aircraft | Fixed-wing aircraft and aircraft-specific world state |
| 2 | Rotorcraft | Helicopters and rotorcraft-specific world state |
| 3 | ShipOrCarrier | Ships, aircraft carriers, and deck equipment |
| 4 | GroundVehicle | Trains, trucks, airport vehicles, and other ground vehicles |
| 5 | DynamicScenery | Moving scenery objects and facilities |
| 6 | WeatherAtmosphere | Spatial weather and atmospheric fields |
| 7 | Celestial | Sun, moon, planets, and authoritative celestial overrides |
| 8 | TransientPhenomenon | Aurora, lightning, smoke, dust, contrails, and other transient effects |
| 9 | OceanSurface | Waves, currents, sea state, and ice |
| 10 | WorldSession | Shared scenario and world/session state |
| 11 | WorldContent | Terrain, scenery, airports, locale packages, and content-manifest identity; transfers remain on the reliable content plane |
| 12 | AmbientLife | Individual animals and deterministic ambient populations such as birds, insects, fish, and wildlife groups |

### 2.2 ComponentKind

| Value | Identifier | Scope |
|---:|---|---|
| 1 | Pose | Position and orientation |
| 2 | Motion | Velocity, angular rate, and acceleration |
| 3 | Controls | Profile-bound control channel values |
| 4 | Appearance | Content-addressed model/livery selection and callsign |
| 5 | Animation | Profile-bound animation channel values |
| 6 | Lighting | Profile-bound light channel values |
| 7 | WeatherField | Weather-volume state |
| 8 | EphemerisOverride | Authoritative celestial override |
| 9 | EffectVolume | Parameterized transient/environmental effect |
| 10 | SurfaceField | Ocean or other surface field |
| 11 | DeckOperations | Carrier deck state; semantics partly reserved |
| 12 | CloudLayer | Cloud-layer descriptor |
| 13 | ContentManifest | Reliable content metadata; MUST NOT be emitted as a v1 State datagram |
| 14 | Behavior | Profile-bound behavior state and behavior channels |
| 15 | PopulationField | Deterministic spatial population/flock/swarm descriptor |
| 65535 | Custom | Private/experimental extension namespace; not interoperable without agreement |

The numeric component identifier is independent of the numeric field IDs. For example, field ID 3 means PositionX only inside the Pose schema; it has a different meaning inside other components.

### 2.3 Initial domain/component compatibility

The schema-v1 validator enforces these initial pairings. Additional pairings require a registry revision and a new conformance profile.

| Domain | Allowed initial components |
|---|---|
| Aircraft | Pose, Motion, Controls, Appearance, Animation, Lighting, Behavior |
| Rotorcraft | Pose, Motion, Controls, Appearance, Animation, Lighting, Behavior |
| ShipOrCarrier | Pose, Motion, Controls, Appearance, Animation, Lighting, DeckOperations, Behavior |
| GroundVehicle | Pose, Motion, Controls, Appearance, Animation, Lighting, Behavior |
| DynamicScenery | Pose, Motion, Appearance, Animation, Lighting, Behavior |
| AmbientLife | Pose, Motion, Controls, Appearance, Animation, Lighting, Behavior, PopulationField |
| WeatherAtmosphere | WeatherField, CloudLayer |
| Celestial | EphemerisOverride |
| TransientPhenomenon | EffectVolume |
| OceanSurface | SurfaceField |
| WorldSession / WorldContent | No v1 State datagram components |

A domain/component pair is not sufficient authorization by itself. The session authority must still authorize the source/entity pair, and the entity's profile/content dependencies must be available and verified.


## 3. Primitive types

All multibyte scalar values are big-endian. Floating-point values use IEEE-754 binary32 or binary64. Signed integers use two's-complement representation.

| Code | Type | Length | Wire representation |
|---:|---|---:|---|
| 1 | UInt8 | 1 | Unsigned integer |
| 2 | UInt16 | 2 | Unsigned big-endian integer |
| 3 | UInt32 | 4 | Unsigned big-endian integer |
| 4 | UInt64 | 8 | Unsigned big-endian integer |
| 5 | Int32 | 4 | Signed two's-complement big-endian integer |
| 6 | Int64 | 8 | Signed two's-complement big-endian integer |
| 7 | Float32 | 4 | IEEE-754 binary32, big-endian bit pattern |
| 8 | Float64 | 8 | IEEE-754 binary64, big-endian bit pattern |
| 9 | Bytes | Variable | Opaque bytes defined by the field |
| 10 | Utf8 | Variable | UTF-8 byte sequence |

Fixed-width types MUST have exactly the listed length. The codec enforces this rule. Bytes and Utf8 MAY have zero length at the TLV framing layer, but a field schema can require a non-empty value.

Unless a field explicitly says otherwise, floating-point values MUST be finite. NaN and positive/negative infinity MUST be rejected by semantic validation. The current generic TLV framer does not perform this semantic check.

Utf8 values MUST be valid UTF-8. The generic framer does not validate UTF-8; component validators are responsible.

## 4. Common enumerations

These values are represented as UInt16 unless the field table states otherwise.

### 4.1 CoordinateFrame

| Value | Name | Meaning |
|---:|---|---|
| 1 | EarthCenteredEarthFixed | Earth-centred, Earth-fixed Cartesian frame |
| 2 | Wgs84Geodetic | WGS-84 geodetic latitude, longitude, ellipsoid altitude |
| 3 | LocalNorthEastDown | Local tangent-plane north/east/down frame |
| 4 | EntityLocal | Coordinates relative to the declared reference entity |

### 4.2 VolumeGeometry

| Value | Name | Meaning |
|---:|---|---|
| 1 | Sphere | Spherical volume |
| 2 | Cylinder | Vertical cylinder around its declared centre |
| 3 | AxisAlignedBox | Box aligned to the declared local frame |
| 4 | OrientedBox | Box rotated relative to the declared local frame |

### 4.3 EffectKind

| Value | Name | Intended use |
|---:|---|---|
| 1 | Aurora | Aurora curtains and auroral volumes |
| 2 | Lightning | Lightning flashes/regions |
| 3 | Contrail | Aircraft/vessel contrail effects |
| 4 | Smoke | Smoke volumes and plumes |
| 5 | Dust | Dust and sand effects |
| 6 | VolcanicAsh | Volcanic ash clouds/volumes |
| 7 | Spray | Ocean spray and deck/wave spray |
| 8 | Steam | Steam plumes |
| 9 | Fire | Fire and combustion effects |
| 10 | Other | Extension-defined effect kind; requires a negotiated effect profile |

EffectKind is represented as UInt16. Values 1–9 have the common meanings above. Value 10 requires a content-addressed EffectProfile that defines the effect. New shared effect kinds are append-only.

### 4.4 EffectGeometry

| Value | Name | Meaning |
|---:|---|---|
| 1 | Ellipsoid | Ellipsoidal effect volume |
| 2 | Cylinder | Cylindrical effect volume |
| 3 | AxisAlignedBox | Axis-aligned box |
| 4 | OrientedBox | Rotated box |
| 5 | Polyline | Ordered sequence of points, for line-like effects |

### 4.5 CelestialBodyId

| Value | Name |
|---:|---|
| 1 | Sun |
| 2 | Moon |
| 3 | Mercury |
| 4 | Venus |
| 5 | Mars |
| 6 | Jupiter |
| 7 | Saturn |
| 8 | Uranus |
| 9 | Neptune |
| 10 | Pluto |

This list is not a star catalogue. Stars and constellations SHOULD be derived locally from a shared catalogue and simulation time. A future star-catalogue distribution mechanism belongs to the reliable content plane.

### 4.6 CloudType

| Value | Name |
|---:|---|
| 1 | Cirrus |
| 2 | Cirrostratus |
| 3 | Cirrocumulus |
| 4 | Altostratus |
| 5 | Altocumulus |
| 6 | Nimbostratus |
| 7 | Stratocumulus |
| 8 | Stratus |
| 9 | Cumulus |
| 10 | Cumulonimbus |

### 4.7 Registry values that are intentionally not yet defined

Deck-state values, catapult/wire/elevator mask bit meanings, world-session control messages, generic aircraft control channels, damage models, animation parameter identifiers, and locale/content manifest records are not fully assigned by this initial registry. Implementations MUST NOT invent shared meanings for those fields. They require a later schema version or a separately versioned extension.

## 5. Pose component

**Component ID:** `ComponentKind::Pose = 1`  
**Field namespace:** `schema_fields::Pose`  
**Default schema version:** 1

Fields are TLVs in any order. Each field ID MUST occur at most once in one component record.

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | CoordinateFrame | UInt16 | Yes | One of CoordinateFrame values 1–4 |
| 2 | ReferenceEntity | UInt32 | Conditional | Required for LocalNorthEastDown and EntityLocal; MUST be absent for ECEF and WGS-84 geodetic. Non-zero authorized frame-anchor/entity ID |
| 3 | PositionX | Float64 | Yes | ECEF X (m), geodetic latitude (degrees), NED north (m), or entity-local X (m), according to frame |
| 4 | PositionY | Float64 | Yes | ECEF Y (m), geodetic longitude (degrees), NED east (m), or entity-local Y (m) |
| 5 | PositionZ | Float64 | Yes | ECEF Z (m), ellipsoid altitude (m), NED down (m), or entity-local Z (m) |
| 6 | QuaternionW | Float64 | Yes | Orientation quaternion scalar component |
| 7 | QuaternionX | Float64 | Yes | Orientation quaternion X component |
| 8 | QuaternionY | Float64 | Yes | Orientation quaternion Y component |
| 9 | QuaternionZ | Float64 | Yes | Orientation quaternion Z component |

Quaternion convention: WXYZ order; right-handed rotation; body/local object frame to the declared reference frame. The quaternion MUST have finite components and a Euclidean norm within 1e-3 of 1.0. A receiver MAY renormalize a quaternion within that tolerance before use, but MUST reject a zero quaternion or a value outside the tolerance. For LocalNorthEastDown, ReferenceEntity identifies the georeferenced NED origin entity whose local tangent frame defines north/east/down zero. For EntityLocal, it identifies the parent/reference entity whose local axes define the pose. Both frames require a non-zero ReferenceEntity. It MUST be absent for ECEF and WGS-84 geodetic. Position and quaternion are one atomic component update.

For Wgs84Geodetic, PositionX is latitude in [-90, 90] degrees, PositionY is longitude in [-180, 180] degrees, and PositionZ is WGS-84 ellipsoid altitude in metres. Longitude normalization MUST be consistent across the session. For LocalNorthEastDown, positive Z points down; the anchor's geodetic origin and orientation define the local tangent axes. Implementations MUST NOT infer the frame from magnitude or location.

### 5.1 Canonical Pose state-payload vector

This 130-byte state payload represents an Aircraft/Pose record at schema version 1, using ECEF coordinates (1 m, 2 m, 3 m) and the identity quaternion (W=1, X=0, Y=0, Z=0). It includes the state prefix followed by the eight required Pose fields. The numeric values are big-endian.

```text
00 01 00 01 00 01 00 00
00 01 02 00 00 02 00 00 00 01
00 03 08 00 00 08 00 00 3f f0 00 00 00 00 00 00
00 04 08 00 00 08 00 00 40 00 00 00 00 00 00 00
00 05 08 00 00 08 00 00 40 08 00 00 00 00 00 00
00 06 08 00 00 08 00 00 3f f0 00 00 00 00 00 00
00 07 08 00 00 08 00 00 00 00 00 00 00 00 00 00
00 08 08 00 00 08 00 00 00 00 00 00 00 00 00 00
00 09 08 00 00 08 00 00 00 00 00 00 00 00 00 00
```

The repository test `testGoldenPoseStatePayload` compares the encoder output against this exact byte sequence and runs the structural validator. This vector tests the state prefix and TLV encoding; the outer packet header is covered by `testGoldenWireVector` in FSDP_PROTOCOL.md.

### 5.2 Complete Pose packet header

To place the canonical payload from Section 5.1 into a complete FSDP datagram, prepend this 32-byte State packet header:

```text
46 47 53 44 01 01 00 00
00 00 00 01 00 00 00 02
00 00 00 01 00 00 00 00
00 00 00 2a 00 82 00 00
```

Decoded header values: source ID 1, entity ID 2, sequence 1, simulation timestamp 42 microseconds, payload length 130 bytes. Concatenate these 32 bytes with the exact 130-byte state payload in Section 5.1 to obtain the complete 162-byte datagram. The CppUnit test `testGoldenPoseStatePayload` validates both parts and their combined length.

## 6. Motion component

**Component ID:** `ComponentKind::Motion = 2`  
**Field namespace:** `schema_fields::Motion`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | CoordinateFrame | UInt16 | Yes | CoordinateFrame value; MUST match the associated pose frame or an explicitly declared transform |
| 2 | VelocityX | Float64 | Yes | Linear velocity X, m/s |
| 3 | VelocityY | Float64 | Yes | Linear velocity Y, m/s |
| 4 | VelocityZ | Float64 | Yes | Linear velocity Z, m/s |
| 5 | AngularRateX | Float64 | Yes | Angular velocity X, rad/s |
| 6 | AngularRateY | Float64 | Yes | Angular velocity Y, rad/s |
| 7 | AngularRateZ | Float64 | Yes | Angular velocity Z, rad/s |
| 8 | AccelerationX | Float64 | No | Linear acceleration X, m/s² |
| 9 | AccelerationY | Float64 | No | Linear acceleration Y, m/s² |
| 10 | AccelerationZ | Float64 | No | Linear acceleration Z, m/s² |
| 11 | ReferenceEntity | UInt32 | Conditional | Required and non-zero for LocalNorthEastDown or EntityLocal; MUST be absent for ECEF/WGS-84 |
| 11 | ReferenceEntity | UInt32 | Conditional | Required and non-zero for LocalNorthEastDown or EntityLocal; identifies the frame anchor. MUST be absent for ECEF or WGS-84 geodetic |

All vector axes follow the declared coordinate frame and use the same sign conventions as Pose. The reference anchor MUST match the associated Pose component's frame anchor. AccelerationX, AccelerationY, and AccelerationZ MUST either all be present or all be absent. Missing acceleration fields mean “not supplied,” not zero.

## 7. WeatherVolume component

**Component ID:** `ComponentKind::WeatherField = 7`  
**Field namespace:** `schema_fields::WeatherVolume`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | Geometry | UInt16 | Yes | VolumeGeometry value |
| 2 | CenterLatitude | Float64 | Yes | WGS-84 geodetic latitude, degrees [-90, 90] |
| 3 | CenterLongitude | Float64 | Yes | WGS-84 geodetic longitude, degrees [-180, 180] |
| 4 | BaseAltitudeM | Float64 | Yes | Lower altitude bound, WGS-84 ellipsoid metres |
| 5 | TopAltitudeM | Float64 | Yes | Upper altitude bound; MUST be > base altitude |
| 6 | RadiusM | Float64 | Conditional | Positive radius for Sphere or Cylinder |
| 7 | WindNorthMps | Float64 | No | Wind vector north component, m/s |
| 8 | WindEastMps | Float64 | No | Wind vector east component, m/s |
| 9 | WindDownMps | Float64 | No | Wind vector down component, m/s |
| 10 | PressurePa | Float64 | No | Static pressure, pascals |
| 11 | TemperatureK | Float64 | No | Absolute temperature, kelvin; > 0 |
| 12 | VisibilityM | Float64 | No | Meteorological visibility, metres; >= 0 |
| 13 | RelativeHumidity | Float32 | No | Fraction [0, 1] |
| 14 | PrecipitationRate | Float32 | No | Liquid-water-equivalent precipitation flux, kg/m²/s; >= 0 |
| 15 | ValidFromUsec | UInt64 | Yes | Start of validity in the agreed simulation clock domain |
| 16 | ExpiresAtUsec | UInt64 | Yes | Expiry in same clock domain; MUST be > ValidFromUsec; interval is half-open [ValidFromUsec, ExpiresAtUsec) |

For Geometry=Sphere or Cylinder, RadiusM is required and positive. For Sphere, the vertical centre is the midpoint of BaseAltitudeM and TopAltitudeM, and the altitude span MUST equal 2 × RadiusM within 1 cm. For Cylinder, BaseAltitudeM and TopAltitudeM define the vertical interval and RadiusM defines the horizontal radius. PressurePa, when present, MUST be > 0; TemperatureK MUST be > 0; VisibilityM MUST be >= 0; RelativeHumidity and PrecipitationRate MUST be finite, with humidity in [0, 1] and precipitation >= 0. For box geometries, the current field allocation lacks complete extent/orientation data; those geometries are reserved and MUST NOT be emitted in schema version 1 until the required fields are added by a later registry update. A receiver MUST reject an unsupported geometry value rather than guess its shape.

Wind components are meteorological air velocity in the local north/east/down basis. A producer MUST document whether the vector represents air motion toward or from; v1 defines it as the velocity vector toward which the air moves. Updates are snapshots/deltas for a bounded volume, not per-particle weather rendering.

## 8. CloudLayer component

**Component ID:** `ComponentKind::CloudLayer = 12`  
**Field namespace:** `schema_fields::CloudLayer`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | BaseAltitudeM | Float64 | Yes | Layer base, WGS-84 ellipsoid metres |
| 2 | TopAltitudeM | Float64 | Yes | Layer top; MUST be > base |
| 3 | CoverageFraction | Float32 | Yes | Fraction [0, 1] |
| 4 | CloudType | UInt16 | Yes | CloudType value 1–10 |
| 5 | LiquidWaterContent | Float32 | No | Liquid water content, kg/m³; >= 0 |
| 6 | IceWaterContent | Float32 | No | Ice water content, kg/m³; >= 0 |
| 7 | ValidFromUsec | UInt64 | Yes | Simulation-time validity start |
| 8 | ExpiresAtUsec | UInt64 | Yes | Simulation-time expiry; MUST be > start |
| 9 | CloudProfileHash | Bytes (32) | No | SHA-256 of an immutable CloudProfile content object; when present, MUST be non-zero and resolve through the authorized world manifest |
| 10 | WeatherVolumeEntityId | UInt32 | Yes | Non-zero entity ID of the WeatherVolume that defines this layer's geographic footprint; MUST belong to the same authorized WorldEpoch |

This is a layer descriptor, not a representation of rendered cloud particles. Its geographic footprint is inherited from the referenced WeatherVolume entity; the layer's base/top altitude and validity interval apply to the layer itself. The referenced volume MUST exist and be in the same world epoch. A receiver MUST reject an orphan CloudLayer or one whose altitude/validity is inconsistent with its parent volume.

## 9. CelestialOverride component

**Component ID:** `ComponentKind::EphemerisOverride = 8`  
**Field namespace:** `schema_fields::CelestialOverride`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | BodyId | UInt16 | Yes | CelestialBodyId value |
| 2 | RightAscensionRad | Float64 | Conditional | Right ascension, radians |
| 3 | DeclinationRad | Float64 | Conditional | Declination, radians |
| 4 | AzimuthRad | Float64 | Conditional | Azimuth, radians clockwise from true north |
| 5 | ElevationRad | Float64 | Conditional | Elevation, radians above local horizon |
| 6 | AngularRadiusRad | Float64 | Yes | Apparent angular radius, radians; >= 0 |
| 7 | IlluminationFraction | Float32 | No | Fraction [0, 1] |
| 8 | ValidAtUsec | UInt64 | Yes | Simulation time at which override applies |

A record MUST provide exactly one complete direction pair: (RightAscensionRad, DeclinationRad) or (AzimuthRad, ElevationRad). It MUST NOT provide both pairs in one record. Validity fields throughout the registry use half-open intervals [start, expiry): a record is valid at the start and invalid at expiry. RightAscensionRad MUST be in [0, 2π); DeclinationRad MUST be in [-π/2, π/2]; AzimuthRad MUST be in [0, 2π); ElevationRad MUST be in [-π/2, π/2]; AngularRadiusRad MUST be in [0, π]; and IlluminationFraction MUST be in [0, 1]. All values MUST be finite. The celestial body is normally derived locally from shared time/location/ephemeris; this component is an authoritative override, not a replacement star catalogue.

## 10. EffectVolume component

**Component ID:** `ComponentKind::EffectVolume = 9`  
**Field namespace:** `schema_fields::EffectVolume`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | Geometry | UInt16 | Yes | EffectGeometry value |
| 2 | CoordinateFrame | UInt16 | Yes | CoordinateFrame value |
| 3 | CenterX | Float64 | Yes | Centre X in declared frame, metres |
| 4 | CenterY | Float64 | Yes | Centre Y in declared frame, metres |
| 5 | CenterZ | Float64 | Yes | Centre Z in declared frame, metres |
| 6 | ExtentX | Float64 | Conditional | Positive X semi-axis/half-extent, metres |
| 7 | ExtentY | Float64 | Conditional | Positive Y semi-axis/half-extent, metres |
| 8 | ExtentZ | Float64 | Conditional | Positive Z semi-axis/half-extent, metres |
| 9 | Intensity | Float32 | Yes | Normalized effect intensity [0, 1] |
| 10 | Color | Bytes (16) | No | Four IEEE-754 Float32 linear RGBA channels, each [0, 1], big-endian |
| 11 | StartUsec | UInt64 | Yes | Simulation-time effect start |
| 12 | ExpiresAtUsec | UInt64 | Yes | Simulation-time expiry; MUST be > start |
| 13 | EffectTypeId | UInt16 | Yes | EffectKind value 1–10 |
| 14 | EffectProfileHash | Bytes (32) | No | SHA-256 of an immutable EffectProfile; required for EffectKind=Other and otherwise optional; when present MUST be non-zero and resolve through the authorized world manifest |
| 15 | ReferenceEntity | UInt32 | Conditional | Required and non-zero for LocalNorthEastDown or EntityLocal; identifies the frame anchor. MUST be absent for ECEF or WGS-84 geodetic |
| 16 | PolylinePoints | Bytes | Conditional | Required only for Geometry=Polyline; UInt16 count (2–256) followed by count × three Float64 coordinates (X/Y/Z) in the declared coordinate frame; finite values, geodetic latitude/longitude ranges enforced |

Geometry=Polyline is supported in schema v1 using PolylinePoints; Geometry=OrientedBox remains reserved until orientation fields are assigned and MUST be rejected. For Ellipsoid, Cylinder, and AxisAlignedBox, all three extents are required and PolylinePoints MUST be absent. For Polyline, PolylinePoints is required and all three extent fields MUST be absent. For Ellipsoid, ExtentX/Y/Z are the three positive radii. For Cylinder, ExtentX and ExtentY MUST be equal positive radii and ExtentZ is the positive half-height. For AxisAlignedBox, ExtentX/Y/Z are positive half-extents. Extents are expressed in metres: along ECEF axes for EarthCenteredEarthFixed, local east/north/up axes at the centre for Wgs84Geodetic, NED axes for LocalNorthEastDown, or entity axes for EntityLocal. For Wgs84Geodetic, CenterX/Y/Z mean latitude degrees, longitude degrees, and ellipsoid altitude metres; otherwise they follow CoordinateFrame.

EffectTypeId distinguishes aurora curtains, lightning regions, contrail segments, smoke/dust volumes, volcanic ash, spray, steam, and fire. Polyline is suitable for contrails, elongated lightning, and aurora traces. It transmits an ordered path, not a stream of rendered particles. Polyline is intended for contrails, elongated lightning, aurora curtain traces, and other line-like phenomena. Its point list is an ordered sequence, not a rendered particle stream. EffectKind=Other MUST include EffectProfileHash. An EffectProfile MAY further define appearance, temporal behavior, local rendering parameters, and permitted geometry for any effect kind. Clients render particles locally. The network sends effect parameters; each client renders particles locally.

## 11. DeckOperations component

**Component ID:** `ComponentKind::DeckOperations = 11`  
**Field namespace:** `schema_fields::DeckOperations`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning |
|---:|---|---|---|---|
| 1 | DeckState | UInt16 | Yes | Carrier-model-defined deck operational state |
| 2 | CatapultStateMask | UInt32 | No | Per-catapult state bitmask |
| 3 | ArrestingWireStateMask | UInt32 | No | Per-wire state bitmask |
| 4 | ElevatorStateMask | UInt32 | No | Per-elevator state bitmask |
| 5 | DeckRelativeWindMps | Float32 | No | Relative wind speed, m/s |
| 6 | AircraftAttachmentCount | UInt16 | No | Count of aircraft currently attached to the deck |
| 7 | DeckProfileHash | Bytes (32) | Yes | Non-zero SHA-256 of a DeckOperationsProfile defining deck state values and mask semantics |
| 7 | DeckProfileHash | Bytes (32) | Yes | SHA-256 of the immutable DeckOperationsProfile defining state values and equipment-mask semantics |

The bit positions and state values are model-specific and MUST be defined by the referenced DeckOperationsProfile. A receiver MUST resolve the hash from the authorized manifest, verify that the profile matches the carrier model/variant, and reject unknown state values or mask bits. The profile defines equipment indexing, bit meanings, state transitions, wind convention, and attachment semantics. Without the profile, the component MUST NOT be applied.

## 12. SurfaceField component

**Component ID:** `ComponentKind::SurfaceField = 10`  
**Field namespace:** `schema_fields::SurfaceField`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | WaveHeightM | Float32 | No | Significant wave height, metres; >= 0 |
| 2 | WavePeriodS | Float32 | No | Dominant wave period, seconds; > 0 |
| 3 | WaveDirectionRad | Float32 | No | Direction of wave propagation, radians clockwise from true north |
| 4 | CurrentEastMps | Float32 | No | Surface current east component, m/s |
| 5 | CurrentNorthMps | Float32 | No | Surface current north component, m/s |
| 6 | IceFraction | Float32 | No | Surface ice coverage fraction [0, 1] |
| 7 | ValidFromUsec | UInt64 | Yes | Simulation-time validity start |
| 8 | ExpiresAtUsec | UInt64 | Yes | Simulation-time expiry; MUST be > start |
| 9 | CenterLatitude | Float64 | Yes | WGS-84 geodetic latitude, degrees [-90, 90] |
| 10 | CenterLongitude | Float64 | Yes | WGS-84 geodetic longitude, degrees [-180, 180] |
| 11 | ExtentEastM | Float32 | Yes | Positive east/west half-extent, metres |
| 12 | ExtentNorthM | Float32 | Yes | Positive north/south half-extent, metres |

Each SurfaceField entity represents a bounded local ocean/surface patch centred at CenterLatitude/CenterLongitude with the stated east/north extents. Its entity ID identifies the patch across updates. WaveDirectionRad MUST be finite and in [0, 2π); current vectors are finite local east/north velocities. Do not infer global ocean coverage from one patch.

## 13. Controls component

**Component ID:** `ComponentKind::Controls = 3`  
**Field namespace:** `schema_fields::Controls`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | ControlProfileId | UInt32 | Yes | Non-zero profile identifier resolved through negotiated content/session metadata |
| 2 | ControlChannels | Bytes | Yes | Packed channel vector described below |

`ControlChannels` is a packed byte sequence. It starts with an unsigned big-endian UInt16 count, followed by that many 8-byte records. Each record is: ChannelId UInt16, Flags UInt16, Value Float32. Channel IDs MUST be non-zero, unique, and sorted ascending. Flags MUST be zero in v1. Count MUST be 1–128. The byte length MUST equal `2 + 8 × count`. Values MUST be finite.

The control profile defines each channel's semantic identity, units, legal minimum/maximum, neutral value, deadband, direction convention, and whether it is continuous or discrete. The receiver MUST reject the entire component if the profile is unknown, a channel is not declared by the profile, or a value violates the profile's range. A channel value is a commanded/replicated control position; it is not an assertion that the aircraft has physically achieved that state. Flight dynamics and actuator simulation remain local.

This profile-bound design covers fixed-wing controls, rotorcraft cyclic/collective/tail-rotor channels, engine controls, and ground-vehicle controls without assigning misleading universal meanings to channel numbers.

### 13.1 Canonical Controls state-payload vector

The following 38-byte payload is an Aircraft/Controls record at schema version 1. It references control profile `0x10203040` and carries one channel (channel ID 1, normalized value 0.5). It is a byte-level example only; a receiver still needs the referenced negotiated control profile to interpret or authorize channel 1.

```text
00 01 00 01 00 03 00 00
00 01 03 00 00 04 00 00 10 20 30 40
00 02 09 00 00 0a 00 00 00 01 00 01
00 00 3f 00 00 00
```

The repository test `testGoldenControlsPayload` verifies that the generic field and state-payload encoders produce these exact bytes and that the payload passes structural validation.

## 14. Behavior component

**Component ID:** `ComponentKind::Behavior = 14`  
**Field namespace:** `schema_fields::Behavior`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | BehaviorProfileHash | Bytes (32) | Yes | Non-zero SHA-256 of the immutable BehaviorProfile |
| 2 | BehaviorStateId | UInt16 | Yes | Non-zero state identifier declared by the profile |
| 3 | GroupId | UInt32 | No | Non-zero flock/herd/swarm/group identity within the world epoch |
| 4 | BehaviorFlags | UInt16 | Yes | Reserved; MUST be zero in schema v1 |
| 5 | ValidFromUsec | UInt64 | Yes | Simulation-time validity start |
| 6 | ExpiresAtUsec | UInt64 | Yes | Simulation-time expiry; MUST be > start |
| 7 | BehaviorChannels | Bytes | No | Optional packed channel vector: UInt16 count followed by count × 8-byte records (ChannelId UInt16, Flags UInt16, Value Float32); count 0–128, IDs sorted/unique/non-zero, flags zero, finite values |

The BehaviorProfile defines legal state IDs, channel meanings, permitted transitions, timing, and whether an agent is deterministic, locally derived, or server-authoritative. The receiver MUST resolve the profile hash from the authorized manifest and reject unknown state/channel IDs or values outside profile ranges. Behavior data does not authorize ownership or control of the entity; session authority remains the source of truth.

## 15. PopulationField component

**Component ID:** `ComponentKind::PopulationField = 15`  
**Field namespace:** `schema_fields::PopulationField`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | SpeciesProfileHash | Bytes (32) | Yes | Non-zero SHA-256 of the immutable SpeciesProfile |
| 2 | Count | UInt32 | Yes | Population count 1–10,000,000 |
| 3 | DistributionGeometry | UInt16 | Yes | Sphere (1) or Cylinder (2); other geometries reserved |
| 4 | CenterLatitude | Float64 | Yes | WGS-84 latitude, degrees [-90, 90] |
| 5 | CenterLongitude | Float64 | Yes | WGS-84 longitude, degrees [-180, 180] |
| 6 | BaseAltitudeM | Float64 | Yes | WGS-84 ellipsoid altitude, metres |
| 7 | TopAltitudeM | Float64 | Yes | Altitude bound; MUST be > base |
| 8 | RadiusM | Float64 | Yes | Positive horizontal radius in metres |
| 9 | DensityPerKm3 | Float32 | Yes | Finite positive population density |
| 10 | DeterministicSeed | UInt64 | Yes | Shared seed for deterministic placement/initialization; zero is permitted |
| 11 | ValidFromUsec | UInt64 | Yes | Simulation-time validity start |
| 12 | ExpiresAtUsec | UInt64 | Yes | Simulation-time expiry; MUST be > start |

For Sphere, altitude span MUST equal 2 × RadiusM within 1 cm. For Cylinder, BaseAltitudeM and TopAltitudeM define the vertical interval and RadiusM defines the horizontal radius. All clients use the same SpeciesProfile and DeterministicSeed to derive population placement/initial states, while local rendering/agent simulation remains bounded by the profile. A population record represents an aggregate flock, school, herd, swarm, or insect cloud; it MUST NOT be interpreted as one independently networked entity per member. Individual animals that are flyable/controllable use separate AmbientLife entities with Pose/Motion/Controls and their normal ownership policy.

### Ambient-life replication model

WorldDomain::AmbientLife (12) supports individual birds, insects, and other wildlife plus aggregate populations. Individual agents use Pose and Motion, Controls when a participant is authorized to pilot/control them, Appearance for model/texture hashes, Animation/Lighting for local rendering channels, and Behavior for profile-bound AI state. PopulationField is used for large ambient groups where transmitting each insect/bird as an independent high-rate entity would be wasteful. The species profile defines body size, locomotion/flight envelope, collision proxy, animation bindings, deterministic group behavior, and resource ceilings. The MGA source-to-schema mapping and its current runtime boundary are documented in [FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md](FSDP_MGA_AMBIENT_LIFE_INTEGRATION.md).

## 16. Appearance component

**Component ID:** `ComponentKind::Appearance = 4`  
**Field namespace:** `schema_fields::Appearance`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | ModelContentHash | Bytes (32) | Yes | SHA-256 digest of the immutable model/package content |
| 2 | LiveryContentHash | Bytes (32) | No | SHA-256 digest of an immutable livery/texture package |
| 3 | VariantId | UInt32 | No | Non-zero model-manifest-defined variant identifier |
| 4 | Callsign | Utf8 | No | Display callsign, 1–16 UTF-8 bytes, no NUL or Unicode control characters |

Content hashes identify exact immutable bytes, not filenames or URLs. The reliable content plane distributes the corresponding manifests and assets. A receiver MUST NOT load a network-supplied path, URL, script, or executable model definition merely because it appears in an appearance component. The model manifest MUST constrain supported formats, dependencies, size, and asset signatures/hashes. Unknown model/livery hashes MUST be treated as unavailable assets; the receiver may use a local fallback model but MUST NOT reinterpret a different asset as the requested hash.

Appearance changes do not transfer or execute assets. They only select previously validated, locally available content.

## 17. Animation component

**Component ID:** `ComponentKind::Animation = 5`  
**Field namespace:** `schema_fields::Animation`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | AnimationProfileHash | Bytes (32) | Yes | SHA-256 digest of the immutable animation-channel profile |
| 2 | AnimationChannels | Bytes | Yes | Packed animation-channel vector described below |

`AnimationChannels` begins with an unsigned big-endian UInt16 count followed by 8-byte records: ChannelId UInt16, Flags UInt16, Value Float32. Channel IDs MUST be non-zero, unique, and sorted ascending. Flags MUST be zero in v1. Count MAY be zero and MUST NOT exceed 128. Length MUST equal `2 + 8 × count`. Values MUST be finite and within the declared profile range.

The animation profile maps channel IDs to model-specific mechanisms, units, value ranges, interpolation modes, and update rates. A receiver MUST reject a channel not declared by the profile or a value outside its range. Profiles are immutable content referenced by SHA-256 and delivered through the reliable content plane. Clients render animations locally; the sender does not transmit rendered transforms or particle streams unless a separate schema explicitly requires them.

Examples include control surfaces, landing gear, rotor phase, propeller pitch, arresting gear, carrier elevators, doors, and moving scenery mechanisms. Profile identifiers are content-specific, not global animation semantics.

## 18. Lighting component

**Component ID:** `ComponentKind::Lighting = 6`  
**Field namespace:** `schema_fields::Lighting`  
**Default schema version:** 1

| ID | Field | Type | Required | Meaning and constraints |
|---:|---|---|---|---|
| 1 | LightingProfileHash | Bytes (32) | Yes | SHA-256 digest of the immutable light-channel profile |
| 2 | LightChannels | Bytes | Yes | Packed light-channel vector described below |

`LightChannels` begins with an unsigned big-endian UInt16 count followed by 24-byte records: ChannelId UInt16, Flags UInt16, Intensity Float32, Red Float32, Green Float32, Blue Float32, Alpha Float32. Channel IDs MUST be non-zero, unique, and sorted ascending. Flags MUST be zero in v1. Count MAY be zero and MUST NOT exceed 48. Length MUST equal `2 + 24 × count`. All numeric values MUST be finite; intensity and RGBA values MUST each be in [0, 1].

RGB values use linear-light sRGB/Rec.709 primaries with D65 white point; Alpha is linear opacity/coverage. The lighting profile binds channel IDs to model-defined lamps, beacons, strobes, navigation lights, carrier deck lights, and dynamic scenery lights. It also defines spatial placement and supported behavior. A receiver MUST reject channels that are not declared by the profile. Flash timing/patterns SHOULD be deterministic from shared simulation time and profile parameters rather than sent as high-rate toggles.

Lighting state describes the commanded/emitted light state, not a stream of rendered photons or illumination samples. Clients perform local rendering.

## 19. Components without a complete v1 field schema

The following component identifiers exist in the C++ registry but do not yet have a complete portable field map in this document:

- ContentManifest (13): control/content-plane metadata only; it MUST NOT be emitted as an FSDP State datagram in v1
- Custom (65535)

The existence of an enum value is not permission to invent a wire representation. These components require a future registry addition with field IDs, primitive types, units, required/optional status, ranges, and test vectors. Static scenery, terrain, airports, and locale packages SHOULD use the reliable content plane and content hashes rather than high-rate datagrams.

## 20. Semantic validation requirements

Before applying a structurally valid component, a receiver MUST:

1. Authenticate the sender and authorize it to update the source/entity/domain in question.
2. Confirm that the domain, component, and schema version were negotiated or explicitly allowed.
3. Reject duplicate field IDs, unknown primitive types, invalid fixed-width lengths, malformed/truncated TLVs, and fields that violate the component's required/optional rules.
4. Validate finite numeric values, range constraints, enum values, coordinate frame consistency, units, and cross-field dependencies.
5. Validate simulation-time validity and expiry using the correct clock domain.
6. Apply the component atomically on the simulation thread or through a bounded, validated handoff queue; network callbacks MUST NOT mutate the simulation property tree directly.
7. Update the per-source/entity/component freshness sequence only according to the authenticated stream policy. Do not let one component's sequence suppress another component.

The C++ `validateStatePayload` function performs structural validation only. The additional `validateComponentSemantic` entry point performs schema-v1 field-set, domain/component compatibility, type, finite-value, coordinate, range, geometry, quaternion, effect-kind, polyline, population, and validity-interval checks for Pose, Motion, WeatherVolume, CloudLayer, CelestialOverride, EffectVolume, DeckOperations, SurfaceField, Behavior, and PopulationField. It also checks the profile-independent framing and value constraints for Controls, Appearance, Animation, and Lighting. It does not resolve profile hashes/IDs, apply profile-specific channel ranges, verify asset availability, authorize entity ownership, or map data to FlightGear properties. Receivers MUST complete those checks before applying data.

## 21. Schema evolution and capability negotiation

Schema versions are independent for each domain/component pair. A schema change that adds optional fields MAY use a new schema version if the receiver can negotiate both versions; otherwise use a version-specific extension. Removing or changing a field's meaning requires a new schema version.

A future session handshake MUST exchange:
- supported FSDP packet versions;
- supported domain IDs;
- supported component IDs per domain;
- supported schema versions per component;
- supported field IDs and primitive types;
- coordinate-frame and unit profile identifiers;
- maximum protected datagram size and path-MTU policy;
- security profile and key/session parameters;
- authority/ownership and clock-domain mapping.

The FSDP datagram format itself has no handshake. The experimental QUIC session/control profile in [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md) defines an initial capability exchange. Until that profile is implemented and negotiated, implementations MUST configure compatible profiles out of band and MUST reject unsupported schemas rather than guessing.

## 22. Conformance vectors and tests

The packet-level golden vector is documented in [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md). Additional cross-language vectors are required before v1 can be considered interoperable:

- the canonical Pose payload vector in Section 5.1;
- the canonical Controls payload vector in Section 13.1;
- the 14 language-neutral schema-v1 payload fixtures in [FSDP_CONFORMANCE_VECTORS.json](FSDP_CONFORMANCE_VECTORS.json);
- one state payload for each remaining complete component schema in this document;
- one multi-field payload with mixed primitive widths;
- unknown optional field ID skip behavior;
- each invalid required field, duplicate field, invalid enum, non-finite float, and out-of-range value;
- coordinate-frame conversion examples;
- validity/expiry and sequence-wrap examples.

The current repository CppUnit suite exercises packet framing, state prefixes, TLV framing, structural validation, bounded freshness, golden Pose/Controls vectors, and positive/negative schema-v1 semantic cases for the published component schemas. CI compiles and runs this codec-focused suite independently of the full FlightGear build. A Python fixture checker validates all 14 language-neutral payloads for byte lengths, header IDs, field order/uniqueness, primitive widths, reserved bits, and finite floating-point values. Pose and Controls additionally have byte-identity assertions against the C++ encoder; the remaining fixtures are structurally validated and semantically represented by CppUnit cases.

## 23. Change control

New field IDs and enumerations MUST be append-only within a registry version. Never recycle an assigned value. Changes to the meaning, units, required status, or primitive type of an existing field require a new schema version. Experimental implementations SHOULD keep a registry version and conformance-vector set with every released build. A future stable specification should include an explicit revision history and compatibility matrix.


## 24. Revision history

| Revision | Date | Change |
|---|---|---|
| Draft 0.8 | 2026-12-13 | Tightened weather-volume and cloud-layer altitude bounds to non-zero thickness, matching the semantic validator. |
| Draft 0.7 | 2026-12-13 | Published 14 language-neutral StatePayload vectors, automated fixture validation, strict half-open validity interval semantics, and updated session-control references. |
| Draft 0.6 | 2026-12-13 | Added AmbientLife, deterministic population/behavior schemas, NED anchors, polyline effects, deck/profile binding, cloud-volume linkage, and bounded ocean surface patches. |
| Draft 0.5 | 2026-12-13 | Added explicit effect-kind values and content-addressed cloud/effect profile references. |
| Draft 0.4 | 2026-12-13 | Added schema-v1 semantic validation coverage for all published component layouts, explicit acceleration vector completeness, and updated validator/code boundary. |
| Draft 0.3 | 2026-12-13 | Added profile-bound Controls, Appearance, Animation, and Lighting schemas; packed channel records; canonical Controls vector; and links to session/content specifications. |
| Draft 0.2 | 2026-12-13 | Added normative domain/component/field registries, explicit primitive types and constraints, incomplete/reserved-area declarations, and canonical Pose state-payload/packet vectors. |
| Draft 0.1 | 2026-12-13 | Initial experimental world-state registry derived from the FSDP codec foundation. |
