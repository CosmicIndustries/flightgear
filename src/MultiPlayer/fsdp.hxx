// SPDX-FileName: fsdp.hxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Flight State Datagram Protocol (FSDP), experimental connectionless state
// envelope. This is an application-layer format carried by an unreliable
// datagram transport; it does not provide authentication or encryption.

#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace flightgear {
namespace multiplayer {
namespace fsdp {

constexpr std::uint32_t Magic = 0x46475344; // "FGSD"
constexpr std::uint8_t Version = 1;
constexpr std::size_t HeaderSize = 32;
constexpr std::size_t MaxDatagramSize = 1200;
constexpr std::size_t MaxPayloadSize = MaxDatagramSize - HeaderSize;


constexpr std::size_t StatePayloadHeaderSize = 8;
constexpr std::size_t MaxStateDataSize = MaxPayloadSize - StatePayloadHeaderSize;

// Stable wire identifiers. New values may be added without changing the
// FSDP envelope; unknown non-zero values are preserved for forward evolution.
enum class WorldDomain : std::uint16_t {
    Aircraft = 1,
    Rotorcraft = 2,
    ShipOrCarrier = 3,
    GroundVehicle = 4,
    DynamicScenery = 5,
    WeatherAtmosphere = 6,
    Celestial = 7,
    TransientPhenomenon = 8,
    OceanSurface = 9,
    WorldSession = 10,
    WorldContent = 11,
    AmbientLife = 12
};

enum class ComponentKind : std::uint16_t {
    Pose = 1,
    Motion = 2,
    Controls = 3,
    Appearance = 4,
    Animation = 5,
    Lighting = 6,
    WeatherField = 7,
    EphemerisOverride = 8,
    EffectVolume = 9,
    SurfaceField = 10,
    DeckOperations = 11,
    CloudLayer = 12,
    ContentManifest = 13,
    Behavior = 14,
    PopulationField = 15,
    Custom = 0xffff
};

constexpr std::size_t FieldHeaderSize = 8;
constexpr std::size_t MaxStateFieldCount = MaxStateDataSize / FieldHeaderSize;

enum class FieldType : std::uint8_t {
    UInt8 = 1,
    UInt16 = 2,
    UInt32 = 3,
    UInt64 = 4,
    Int32 = 5,
    Int64 = 6,
    Float32 = 7,
    Float64 = 8,
    Bytes = 9,
    Utf8 = 10
};

struct FieldView {
    std::uint16_t fieldId = 0;
    FieldType type = FieldType::Bytes;
    const std::uint8_t* value = nullptr;
    std::uint16_t valueLength = 0;
};

enum class FieldDecodeResult {
    Ok,
    End,
    NullInput,
    OffsetOutOfRange,
    TooShort,
    InvalidFieldId,
    InvalidType,
    InvalidValueLength,
    ReservedBitsSet,
    LengthMismatch
};

// Append one TLV field. Numeric values supplied to this API must already be
// in network byte order; this function frames bytes and never casts values.
bool encodeField(std::uint16_t fieldId,
                 FieldType type,
                 const std::uint8_t* value,
                 std::size_t valueLength,
                 std::uint8_t* output,
                 std::size_t outputCapacity,
                 std::size_t& bytesWritten) noexcept;

// Decode one field at offset and advance offset only on success. Field values
// point into the caller-owned input buffer.
FieldDecodeResult decodeNextField(const std::uint8_t* input,
                                  std::size_t inputLength,
                                  std::size_t& offset,
                                  FieldView& field) noexcept;

// Field IDs are scoped by (domain ID, component ID, schema version).
// Numeric values are big-endian; Float32/Float64 use IEEE-754. Each schema
// declares the field width, units, ranges, and coordinate semantics.
enum class CoordinateFrame : std::uint16_t {
    EarthCenteredEarthFixed = 1,
    Wgs84Geodetic = 2,
    LocalNorthEastDown = 3,
    EntityLocal = 4
};

enum class VolumeGeometry : std::uint16_t {
    Sphere = 1,
    Cylinder = 2,
    AxisAlignedBox = 3,
    OrientedBox = 4
};

enum class EffectGeometry : std::uint16_t {
    Ellipsoid = 1,
    Cylinder = 2,
    AxisAlignedBox = 3,
    OrientedBox = 4,
    Polyline = 5
};

enum class EffectKind : std::uint16_t {
    Aurora = 1,
    Lightning = 2,
    Contrail = 3,
    Smoke = 4,
    Dust = 5,
    VolcanicAsh = 6,
    Spray = 7,
    Steam = 8,
    Fire = 9,
    Other = 10
};

enum class CelestialBodyId : std::uint16_t {
    Sun = 1,
    Moon = 2,
    Mercury = 3,
    Venus = 4,
    Mars = 5,
    Jupiter = 6,
    Saturn = 7,
    Uranus = 8,
    Neptune = 9,
    Pluto = 10
};

enum class CloudType : std::uint16_t {
    Cirrus = 1,
    Cirrostratus = 2,
    Cirrocumulus = 3,
    Altostratus = 4,
    Altocumulus = 5,
    Nimbostratus = 6,
    Stratocumulus = 7,
    Stratus = 8,
    Cumulus = 9,
    Cumulonimbus = 10
};

namespace schema_fields {

enum class Pose : std::uint16_t {
    CoordinateFrame = 1,
    ReferenceEntity = 2,
    PositionX = 3,
    PositionY = 4,
    PositionZ = 5,
    QuaternionW = 6,
    QuaternionX = 7,
    QuaternionY = 8,
    QuaternionZ = 9
};

enum class Motion : std::uint16_t {
    CoordinateFrame = 1,
    VelocityX = 2,
    VelocityY = 3,
    VelocityZ = 4,
    AngularRateX = 5,
    AngularRateY = 6,
    AngularRateZ = 7,
    AccelerationX = 8,
    AccelerationY = 9,
    AccelerationZ = 10,
    ReferenceEntity = 11
};

enum class WeatherVolume : std::uint16_t {
    Geometry = 1,
    CenterLatitude = 2,
    CenterLongitude = 3,
    BaseAltitudeM = 4,
    TopAltitudeM = 5,
    RadiusM = 6,
    WindNorthMps = 7,
    WindEastMps = 8,
    WindDownMps = 9,
    PressurePa = 10,
    TemperatureK = 11,
    VisibilityM = 12,
    RelativeHumidity = 13,
    PrecipitationRate = 14,
    ValidFromUsec = 15,
    ExpiresAtUsec = 16
};

enum class CloudLayer : std::uint16_t {
    BaseAltitudeM = 1,
    TopAltitudeM = 2,
    CoverageFraction = 3,
    CloudType = 4,
    LiquidWaterContent = 5,
    IceWaterContent = 6,
    ValidFromUsec = 7,
    ExpiresAtUsec = 8,
    CloudProfileHash = 9,
    WeatherVolumeEntityId = 10
};

enum class CelestialOverride : std::uint16_t {
    BodyId = 1,
    RightAscensionRad = 2,
    DeclinationRad = 3,
    AzimuthRad = 4,
    ElevationRad = 5,
    AngularRadiusRad = 6,
    IlluminationFraction = 7,
    ValidAtUsec = 8
};

enum class EffectVolume : std::uint16_t {
    Geometry = 1,
    CoordinateFrame = 2,
    CenterX = 3,
    CenterY = 4,
    CenterZ = 5,
    ExtentX = 6,
    ExtentY = 7,
    ExtentZ = 8,
    Intensity = 9,
    Color = 10,
    StartUsec = 11,
    ExpiresAtUsec = 12,
    EffectTypeId = 13,
    EffectProfileHash = 14,
    ReferenceEntity = 15,
    PolylinePoints = 16
};

enum class DeckOperations : std::uint16_t {
    DeckState = 1,
    CatapultStateMask = 2,
    ArrestingWireStateMask = 3,
    ElevatorStateMask = 4,
    DeckRelativeWindMps = 5,
    AircraftAttachmentCount = 6,
    DeckProfileHash = 7
};

enum class SurfaceField : std::uint16_t {
    WaveHeightM = 1,
    WavePeriodS = 2,
    WaveDirectionRad = 3,
    CurrentEastMps = 4,
    CurrentNorthMps = 5,
    IceFraction = 6,
    ValidFromUsec = 7,
    ExpiresAtUsec = 8,
    CenterLatitude = 9,
    CenterLongitude = 10,
    ExtentEastM = 11,
    ExtentNorthM = 12
};

enum class Behavior : std::uint16_t {
    BehaviorProfileHash = 1,
    BehaviorStateId = 2,
    GroupId = 3,
    BehaviorFlags = 4,
    ValidFromUsec = 5,
    ExpiresAtUsec = 6,
    BehaviorChannels = 7
};

enum class PopulationField : std::uint16_t {
    SpeciesProfileHash = 1,
    Count = 2,
    DistributionGeometry = 3,
    CenterLatitude = 4,
    CenterLongitude = 5,
    BaseAltitudeM = 6,
    TopAltitudeM = 7,
    RadiusM = 8,
    DensityPerKm3 = 9,
    DeterministicSeed = 10,
    ValidFromUsec = 11,
    ExpiresAtUsec = 12
};

enum class Controls : std::uint16_t {
    ControlProfileId = 1,
    ControlChannels = 2
};

enum class Appearance : std::uint16_t {
    ModelContentHash = 1,
    LiveryContentHash = 2,
    VariantId = 3,
    Callsign = 4
};

enum class Animation : std::uint16_t {
    AnimationProfileHash = 1,
    AnimationChannels = 2
};

enum class Lighting : std::uint16_t {
    LightingProfileHash = 1,
    LightChannels = 2
};

} // namespace schema_fields

struct StatePayloadHeader {
    std::uint16_t domainId = 0;
    std::uint16_t schemaVersion = 1;
    std::uint16_t componentId = 0;
    std::uint16_t flags = 0;
};

// State payload prefix: domain ID, schema version, component ID, flags.
// The remaining bytes are opaque schema-defined data. Unknown non-zero
// domain/component IDs are allowed so older receivers can safely skip them.
bool encodeStatePayload(const StatePayloadHeader& header,
                        const std::uint8_t* data,
                        std::size_t dataLength,
                        std::uint8_t* output,
                        std::size_t outputCapacity,
                        std::size_t& bytesWritten) noexcept;

bool decodeStatePayload(const std::uint8_t* input,
                        std::size_t inputLength,
                        StatePayloadHeader& header,
                        const std::uint8_t*& data,
                        std::size_t& dataLength) noexcept;

enum class StateValidationResult {
    Valid,
    InvalidPayload,
    EmptySchemaData,
    MalformedField,
    DuplicateFieldId,
    TooManyFields
};

// Structural validation only: checks the state prefix and all TLV boundaries,
// rejects duplicate field IDs, and performs no allocation. Domain-specific
// semantic validation (required fields, units, ranges, coordinate frames)
// must still run before applying data to simulation state.
StateValidationResult validateStatePayload(const std::uint8_t* input,
                                            std::size_t inputLength,
                                            StatePayloadHeader& header) noexcept;

enum class ComponentValidationResult {
    Valid,
    InvalidPayload,
    UnsupportedComponent,
    UnsupportedSchema,
    MissingRequiredField,
    UnknownField,
    InvalidFieldType,
    InvalidFieldLength,
    InvalidFieldValue
};

// Semantic structure checks for the profile-bound v1 components (Controls,
// Appearance, Animation, Lighting). This function validates field sets,
// primitive types, packed-record framing, finite/ranged values, and UTF-8
// Callsign syntax. It does not resolve the referenced profile hashes/IDs;
// profile-specific ranges and model bindings must be validated by the caller.
ComponentValidationResult validateProfileBoundComponent(
    const std::uint8_t* input,
    std::size_t inputLength,
    StatePayloadHeader& header) noexcept;

// Validate all published schema-v1 components whose field layouts are
// represented by this registry. Profile-dependent channel meanings/ranges,
// content-hash resolution, authority, and entity/domain policy remain caller
// responsibilities and must be checked before applying the state.
ComponentValidationResult validateComponentSemantic(
    const std::uint8_t* input,
    std::size_t inputLength,
    StatePayloadHeader& header) noexcept;

enum class PacketType : std::uint8_t {
    State = 1,
    EntityLifecycle = 2,
    Control = 3
};

struct PacketHeader {
    PacketType type = PacketType::State;
    std::uint16_t flags = 0;
    std::uint32_t sourceId = 0;
    std::uint32_t entityId = 0;
    std::uint32_t sequence = 0;
    std::uint64_t simulationTimeUsec = 0;
    std::uint16_t payloadLength = 0;
};

enum class DecodeResult {
    Ok,
    NullInput,
    TooShort,
    TooLarge,
    BadMagic,
    UnsupportedVersion,
    InvalidType,
    InvalidSourceId,
    ReservedBitsSet,
    LengthMismatch
};

// Encode one complete FSDP datagram. The payload is copied verbatim and is
// deliberately opaque to this transport-independent envelope layer.
bool encodePacket(const PacketHeader& header,
                  const std::uint8_t* payload,
                  std::size_t payloadLength,
                  std::uint8_t* output,
                  std::size_t outputCapacity,
                  std::size_t& bytesWritten) noexcept;

// Decode and validate one complete FSDP datagram. The returned payload points
// into the caller-owned input buffer and remains valid only as long as it does.
DecodeResult decodePacket(const std::uint8_t* input,
                          std::size_t inputLength,
                          PacketHeader& header,
                          const std::uint8_t*& payload) noexcept;

// Single-stream freshness state. Keep one instance per authenticated
// (sourceId, entityId, componentId) stream, or use SequenceTable below.
class SequenceWindow
{
public:
    bool accept(std::uint32_t candidate) noexcept;
    void reset() noexcept;
    bool initialized() const noexcept { return _initialized; }
    std::uint32_t latest() const noexcept { return _latest; }

private:
    std::uint32_t _latest = 0;
    bool _initialized = false;
};

// Fixed-capacity sequence registry. Instantiate with explicit global and
// per-source limits; a full table rejects new streams rather than evicting
// freshness state and accidentally accepting replayed/stale data. Callers
// must authenticate sourceId before consulting this table and remove entries
// on authenticated source/entity lifecycle teardown.
template<std::size_t Capacity, std::size_t PerSourceCapacity>
class SequenceTable
{
    static_assert(Capacity > 0, "SequenceTable capacity must be non-zero");
    static_assert(PerSourceCapacity > 0,
                  "SequenceTable per-source capacity must be non-zero");
    static_assert(PerSourceCapacity <= Capacity,
                  "SequenceTable per-source capacity cannot exceed total capacity");

public:
    bool accept(std::uint32_t sourceId,
                std::uint32_t entityId,
                std::uint16_t componentId,
                std::uint32_t sequence) noexcept
    {
        if (sourceId == 0 || componentId == 0)
            return false;

        Entry* freeEntry = nullptr;
        std::size_t sourceCount = 0;
        for (auto& entry : _entries) {
            if (!entry.occupied) {
                if (!freeEntry)
                    freeEntry = &entry;
                continue;
            }

            if (entry.sourceId == sourceId) {
                ++sourceCount;
                if (entry.entityId == entityId &&
                    entry.componentId == componentId)
                    return entry.window.accept(sequence);
            }
        }

        if (!freeEntry || sourceCount >= PerSourceCapacity)
            return false;

        freeEntry->sourceId = sourceId;
        freeEntry->entityId = entityId;
        freeEntry->componentId = componentId;
        freeEntry->window.reset();
        freeEntry->occupied = true;
        ++_size;
        return freeEntry->window.accept(sequence);
    }

    void removeSource(std::uint32_t sourceId) noexcept
    {
        for (auto& entry : _entries) {
            if (entry.occupied && entry.sourceId == sourceId) {
                entry.occupied = false;
                entry.window.reset();
                --_size;
            }
        }
    }

    void removeEntity(std::uint32_t sourceId,
                      std::uint32_t entityId) noexcept
    {
        for (auto& entry : _entries) {
            if (entry.occupied && entry.sourceId == sourceId &&
                entry.entityId == entityId) {
                entry.occupied = false;
                entry.window.reset();
                --_size;
            }
        }
    }

    void clear() noexcept
    {
        for (auto& entry : _entries) {
            entry.occupied = false;
            entry.window.reset();
        }
        _size = 0;
    }

    std::size_t size() const noexcept { return _size; }

private:
    struct Entry {
        std::uint32_t sourceId = 0;
        std::uint32_t entityId = 0;
        std::uint16_t componentId = 0;
        SequenceWindow window;
        bool occupied = false;
    };

    std::array<Entry, Capacity> _entries{};
    std::size_t _size = 0;
};

// RFC-1982-style serial number comparison for 32-bit per-entity sequences.
// Equal values and values exactly half a sequence space apart are not newer.
bool isSequenceNewer(std::uint32_t candidate,
                     std::uint32_t current) noexcept;

} // namespace fsdp
} // namespace multiplayer
} // namespace flightgear
