// SPDX-FileName: fsdp.cxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later

#include "fsdp.hxx"

#include <cmath>
#include <cstring>
#include <limits>

namespace flightgear {
namespace multiplayer {
namespace fsdp {
namespace {

static_assert(sizeof(float) == 4, "FSDP requires 32-bit float support");
static_assert(sizeof(double) == 8, "FSDP requires 64-bit double support");
static_assert(std::numeric_limits<float>::is_iec559,
              "FSDP requires IEEE-754 binary32 floats");
static_assert(std::numeric_limits<double>::is_iec559,
              "FSDP requires IEEE-754 binary64 doubles");

constexpr std::size_t MagicOffset = 0;
constexpr std::size_t VersionOffset = 4;
constexpr std::size_t TypeOffset = 5;
constexpr std::size_t FlagsOffset = 6;
constexpr std::size_t SourceIdOffset = 8;
constexpr std::size_t EntityIdOffset = 12;
constexpr std::size_t SequenceOffset = 16;
constexpr std::size_t TimestampOffset = 20;
constexpr std::size_t PayloadLengthOffset = 28;
constexpr std::size_t ReservedOffset = 30;

void write16(std::uint8_t* out, std::uint16_t value) noexcept
{
    out[0] = static_cast<std::uint8_t>(value >> 8);
    out[1] = static_cast<std::uint8_t>(value);
}

void write32(std::uint8_t* out, std::uint32_t value) noexcept
{
    out[0] = static_cast<std::uint8_t>(value >> 24);
    out[1] = static_cast<std::uint8_t>(value >> 16);
    out[2] = static_cast<std::uint8_t>(value >> 8);
    out[3] = static_cast<std::uint8_t>(value);
}

void write64(std::uint8_t* out, std::uint64_t value) noexcept
{
    write32(out, static_cast<std::uint32_t>(value >> 32));
    write32(out + 4, static_cast<std::uint32_t>(value));
}

std::uint16_t read16(const std::uint8_t* in) noexcept
{
    return static_cast<std::uint16_t>(
        (static_cast<std::uint16_t>(in[0]) << 8) |
        static_cast<std::uint16_t>(in[1]));
}

std::uint32_t read32(const std::uint8_t* in) noexcept
{
    return (static_cast<std::uint32_t>(in[0]) << 24) |
           (static_cast<std::uint32_t>(in[1]) << 16) |
           (static_cast<std::uint32_t>(in[2]) << 8) |
           static_cast<std::uint32_t>(in[3]);
}

std::uint64_t read64(const std::uint8_t* in) noexcept
{
    return (static_cast<std::uint64_t>(read32(in)) << 32) |
           static_cast<std::uint64_t>(read32(in + 4));
}

bool isKnownType(std::uint8_t value) noexcept
{
    return value >= static_cast<std::uint8_t>(PacketType::State) &&
           value <= static_cast<std::uint8_t>(PacketType::Control);
}

} // namespace

namespace {
bool isKnownFieldType(std::uint8_t value) noexcept
{
    return value >= static_cast<std::uint8_t>(FieldType::UInt8) &&
           value <= static_cast<std::uint8_t>(FieldType::Utf8);
}

std::size_t fixedFieldLength(std::uint8_t value) noexcept
{
    switch (static_cast<FieldType>(value)) {
    case FieldType::UInt8:
        return 1;
    case FieldType::UInt16:
        return 2;
    case FieldType::UInt32:
    case FieldType::Int32:
    case FieldType::Float32:
        return 4;
    case FieldType::UInt64:
    case FieldType::Int64:
    case FieldType::Float64:
        return 8;
    case FieldType::Bytes:
    case FieldType::Utf8:
        return 0;
    }
    return 0;
}

struct ComponentFieldSpec {
    std::uint16_t id;
    FieldType type;
    std::size_t exactLength;
    bool required;
};

ComponentValidationResult validateFieldSet(
    const std::uint8_t* data,
    std::size_t dataLength,
    const ComponentFieldSpec* specs,
    std::size_t specCount,
    FieldView* found) noexcept
{
    for (std::size_t i = 0; i < specCount; ++i)
        found[i] = FieldView{};

    std::size_t offset = 0;
    while (offset < dataLength) {
        FieldView field;
        if (decodeNextField(data, dataLength, offset, field) !=
            FieldDecodeResult::Ok)
            return ComponentValidationResult::InvalidPayload;

        std::size_t index = specCount;
        for (std::size_t i = 0; i < specCount; ++i) {
            if (specs[i].id == field.fieldId) {
                index = i;
                break;
            }
        }
        if (index == specCount)
            return ComponentValidationResult::UnknownField;
        if (found[index].fieldId != 0)
            return ComponentValidationResult::InvalidPayload;
        if (field.type != specs[index].type)
            return ComponentValidationResult::InvalidFieldType;
        if (specs[index].exactLength != 0 &&
            field.valueLength != specs[index].exactLength)
            return ComponentValidationResult::InvalidFieldLength;
        found[index] = field;
    }

    for (std::size_t i = 0; i < specCount; ++i) {
        if (specs[i].required && found[i].fieldId == 0)
            return ComponentValidationResult::MissingRequiredField;
    }
    return ComponentValidationResult::Valid;
}

float readFloat32(const std::uint8_t* input) noexcept
{
    const std::uint32_t bits = read32(input);
    float value = 0.0f;
    std::memcpy(&value, &bits, sizeof(value));
    return value;
}

double readFloat64(const std::uint8_t* input) noexcept
{
    const std::uint64_t bits = read64(input);
    double value = 0.0;
    std::memcpy(&value, &bits, sizeof(value));
    return value;
}

bool isFiniteFloat64(const FieldView& field) noexcept
{
    return field.type == FieldType::Float64 &&
           std::isfinite(readFloat64(field.value));
}

bool isFiniteFloat32(const FieldView& field) noexcept
{
    return field.type == FieldType::Float32 &&
           std::isfinite(readFloat32(field.value));
}

bool isValidCoordinateFrame(std::uint16_t value) noexcept
{
    return value >= static_cast<std::uint16_t>(
                        CoordinateFrame::EarthCenteredEarthFixed) &&
           value <= static_cast<std::uint16_t>(
                        CoordinateFrame::EntityLocal);
}

bool isAllowedDomainComponent(std::uint16_t domain,
                              std::uint16_t component) noexcept
{
    const auto isEntityComponent = [component]() noexcept {
        return component == static_cast<std::uint16_t>(ComponentKind::Pose) ||
               component == static_cast<std::uint16_t>(ComponentKind::Motion) ||
               component == static_cast<std::uint16_t>(ComponentKind::Appearance) ||
               component == static_cast<std::uint16_t>(ComponentKind::Animation) ||
               component == static_cast<std::uint16_t>(ComponentKind::Lighting) ||
               component == static_cast<std::uint16_t>(ComponentKind::Behavior);
    };
    switch (static_cast<WorldDomain>(domain)) {
    case WorldDomain::Aircraft:
    case WorldDomain::Rotorcraft:
    case WorldDomain::GroundVehicle:
        return isEntityComponent() ||
               component == static_cast<std::uint16_t>(ComponentKind::Controls);
    case WorldDomain::ShipOrCarrier:
        return isEntityComponent() ||
               component == static_cast<std::uint16_t>(ComponentKind::Controls) ||
               component == static_cast<std::uint16_t>(ComponentKind::DeckOperations);
    case WorldDomain::DynamicScenery:
        return isEntityComponent();
    case WorldDomain::AmbientLife:
        return isEntityComponent() ||
               component == static_cast<std::uint16_t>(ComponentKind::Controls) ||
               component == static_cast<std::uint16_t>(ComponentKind::PopulationField);
    case WorldDomain::WeatherAtmosphere:
        return component == static_cast<std::uint16_t>(ComponentKind::WeatherField) ||
               component == static_cast<std::uint16_t>(ComponentKind::CloudLayer);
    case WorldDomain::Celestial:
        return component == static_cast<std::uint16_t>(ComponentKind::EphemerisOverride);
    case WorldDomain::TransientPhenomenon:
        return component == static_cast<std::uint16_t>(ComponentKind::EffectVolume);
    case WorldDomain::OceanSurface:
        return component == static_cast<std::uint16_t>(ComponentKind::SurfaceField);
    case WorldDomain::WorldSession:
    case WorldDomain::WorldContent:
        return false;
    }
    return false;
}


bool isNonZeroHash(const FieldView& field) noexcept
{
    if (field.type != FieldType::Bytes || field.valueLength != 32)
        return false;
    std::uint8_t aggregate = 0;
    for (std::size_t i = 0; i < field.valueLength; ++i)
        aggregate |= field.value[i];
    return aggregate != 0;
}

bool isSafeUtf8Callsign(const FieldView& field) noexcept
{
    if (field.type != FieldType::Utf8 ||
        field.valueLength == 0 || field.valueLength > 16)
        return false;

    std::size_t offset = 0;
    while (offset < field.valueLength) {
        const std::uint8_t first = field.value[offset++];
        std::uint32_t codePoint = 0;
        std::size_t continuationCount = 0;

        if (first <= 0x7f) {
            codePoint = first;
        } else if (first >= 0xc2 && first <= 0xdf) {
            codePoint = first & 0x1fu;
            continuationCount = 1;
        } else if (first >= 0xe0 && first <= 0xef) {
            codePoint = first & 0x0fu;
            continuationCount = 2;
        } else if (first >= 0xf0 && first <= 0xf4) {
            codePoint = first & 0x07u;
            continuationCount = 3;
        } else {
            return false;
        }

        if (continuationCount > field.valueLength - offset)
            return false;

        for (std::size_t i = 0; i < continuationCount; ++i) {
            const std::uint8_t next = field.value[offset++];
            if ((next & 0xc0u) != 0x80u)
                return false;
            codePoint = (codePoint << 6) | (next & 0x3fu);
        }

        if ((continuationCount == 1 && codePoint < 0x80) ||
            (continuationCount == 2 && codePoint < 0x800) ||
            (continuationCount == 3 && codePoint < 0x10000) ||
            codePoint > 0x10ffff ||
            (codePoint >= 0xd800 && codePoint <= 0xdfff) ||
            codePoint == 0 ||
            codePoint < 0x20 ||
            (codePoint >= 0x7f && codePoint <= 0x9f))
            return false;
    }
    return true;
}

bool validatePackedFloatChannels(const FieldView& field,
                                 std::uint16_t minimumCount,
                                 std::uint16_t maximumCount,
                                 std::size_t recordSize,
                                 std::size_t firstFloatOffset,
                                 std::size_t floatCount,
                                 bool normalizedValues) noexcept
{
    if (field.type != FieldType::Bytes || field.valueLength < 2)
        return false;

    const std::uint16_t count = read16(field.value);
    if (count < minimumCount || count > maximumCount)
        return false;
    if (field.valueLength != 2u + static_cast<std::size_t>(count) * recordSize)
        return false;

    std::uint16_t previousChannelId = 0;
    for (std::uint16_t i = 0; i < count; ++i) {
        const std::uint8_t* record =
            field.value + 2u + static_cast<std::size_t>(i) * recordSize;
        const std::uint16_t channelId = read16(record);
        const std::uint16_t flags = read16(record + 2);
        if (channelId == 0 || channelId <= previousChannelId || flags != 0)
            return false;
        previousChannelId = channelId;

        for (std::size_t j = 0; j < floatCount; ++j) {
            const float value = readFloat32(record + firstFloatOffset + j * 4);
            if (!std::isfinite(value) ||
                (normalizedValues && (value < 0.0f || value > 1.0f)))
                return false;
        }
    }
    return true;
}
} // namespace

bool encodeField(std::uint16_t fieldId,
                 FieldType type,
                 const std::uint8_t* value,
                 std::size_t valueLength,
                 std::uint8_t* output,
                 std::size_t outputCapacity,
                 std::size_t& bytesWritten) noexcept
{
    bytesWritten = 0;
    const auto typeValue = static_cast<std::uint8_t>(type);
    if (!output || (valueLength != 0 && !value) ||
        fieldId == 0 || !isKnownFieldType(typeValue) ||
        valueLength > 0xffffu ||
        (fixedFieldLength(typeValue) != 0 &&
         valueLength != fixedFieldLength(typeValue)) ||
        outputCapacity < FieldHeaderSize + valueLength)
        return false;

    if (valueLength != 0)
        std::memmove(output + FieldHeaderSize, value, valueLength);

    write16(output, fieldId);
    output[2] = typeValue;
    output[3] = 0;
    write16(output + 4, static_cast<std::uint16_t>(valueLength));
    write16(output + 6, 0);
    bytesWritten = FieldHeaderSize + valueLength;
    return true;
}

FieldDecodeResult decodeNextField(const std::uint8_t* input,
                                  std::size_t inputLength,
                                  std::size_t& offset,
                                  FieldView& field) noexcept
{
    field = FieldView{};
    if (offset > inputLength)
        return FieldDecodeResult::OffsetOutOfRange;
    if (offset == inputLength)
        return FieldDecodeResult::End;
    if (!input)
        return FieldDecodeResult::NullInput;
    if (inputLength - offset < FieldHeaderSize)
        return FieldDecodeResult::TooShort;

    const std::uint16_t fieldId = read16(input + offset);
    const std::uint8_t type = input[offset + 2];
    const std::uint8_t flags = input[offset + 3];
    const std::uint16_t valueLength = read16(input + offset + 4);
    const std::uint16_t reserved = read16(input + offset + 6);

    if (fieldId == 0)
        return FieldDecodeResult::InvalidFieldId;
    if (!isKnownFieldType(type))
        return FieldDecodeResult::InvalidType;
    if (flags != 0 || reserved != 0)
        return FieldDecodeResult::ReservedBitsSet;
    if (fixedFieldLength(type) != 0 &&
        valueLength != fixedFieldLength(type))
        return FieldDecodeResult::InvalidValueLength;
    if (valueLength > inputLength - offset - FieldHeaderSize)
        return FieldDecodeResult::LengthMismatch;

    field.fieldId = fieldId;
    field.type = static_cast<FieldType>(type);
    field.value = input + offset + FieldHeaderSize;
    field.valueLength = valueLength;
    offset += FieldHeaderSize + valueLength;
    return FieldDecodeResult::Ok;
}

bool encodeStatePayload(const StatePayloadHeader& header,
                        const std::uint8_t* data,
                        std::size_t dataLength,
                        std::uint8_t* output,
                        std::size_t outputCapacity,
                        std::size_t& bytesWritten) noexcept
{
    bytesWritten = 0;
    if (!output || (dataLength != 0 && !data))
        return false;
    if (header.domainId == 0 || header.schemaVersion == 0 ||
        header.componentId == 0 || header.flags != 0 ||
        dataLength > MaxStateDataSize ||
        outputCapacity < StatePayloadHeaderSize + dataLength)
        return false;

    // Move the body before writing the prefix so in-place/overlapping input
    // and output buffers remain well-defined.
    if (dataLength != 0)
        std::memmove(output + StatePayloadHeaderSize, data, dataLength);
    write16(output, header.domainId);
    write16(output + 2, header.schemaVersion);
    write16(output + 4, header.componentId);
    write16(output + 6, header.flags);

    bytesWritten = StatePayloadHeaderSize + dataLength;
    return true;
}

bool decodeStatePayload(const std::uint8_t* input,
                        std::size_t inputLength,
                        StatePayloadHeader& header,
                        const std::uint8_t*& data,
                        std::size_t& dataLength) noexcept
{
    header = StatePayloadHeader{};
    data = nullptr;
    dataLength = 0;

    if (!input || inputLength < StatePayloadHeaderSize ||
        inputLength > MaxPayloadSize)
        return false;

    StatePayloadHeader decoded;
    decoded.domainId = read16(input);
    decoded.schemaVersion = read16(input + 2);
    decoded.componentId = read16(input + 4);
    decoded.flags = read16(input + 6);
    if (decoded.domainId == 0 || decoded.schemaVersion == 0 ||
        decoded.componentId == 0 || decoded.flags != 0)
        return false;

    header = decoded;
    data = input + StatePayloadHeaderSize;
    dataLength = inputLength - StatePayloadHeaderSize;
    return true;
}

StateValidationResult validateStatePayload(const std::uint8_t* input,
                                            std::size_t inputLength,
                                            StatePayloadHeader& header) noexcept
{
    const std::uint8_t* data = nullptr;
    std::size_t dataLength = 0;
    if (!decodeStatePayload(input, inputLength, header, data, dataLength))
        return StateValidationResult::InvalidPayload;
    if (dataLength == 0)
        return StateValidationResult::EmptySchemaData;

    std::array<std::uint16_t, MaxStateFieldCount> seenFieldIds{};
    std::size_t fieldCount = 0;
    std::size_t offset = 0;
    while (offset < dataLength) {
        FieldView field;
        if (decodeNextField(data, dataLength, offset, field) !=
            FieldDecodeResult::Ok)
            return StateValidationResult::MalformedField;

        for (std::size_t i = 0; i < fieldCount; ++i) {
            if (seenFieldIds[i] == field.fieldId)
                return StateValidationResult::DuplicateFieldId;
        }

        if (fieldCount >= seenFieldIds.size())
            return StateValidationResult::TooManyFields;
        seenFieldIds[fieldCount++] = field.fieldId;
    }

    return StateValidationResult::Valid;
}

ComponentValidationResult validateProfileBoundComponent(
    const std::uint8_t* input,
    std::size_t inputLength,
    StatePayloadHeader& header) noexcept
{
    const std::uint8_t* data = nullptr;
    std::size_t dataLength = 0;
    if (!decodeStatePayload(input, inputLength, header, data, dataLength) ||
        validateStatePayload(input, inputLength, header) !=
            StateValidationResult::Valid)
        return ComponentValidationResult::InvalidPayload;
    if (header.schemaVersion != 1)
        return ComponentValidationResult::UnsupportedSchema;

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Controls)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(
                 schema_fields::Controls::ControlProfileId),
             FieldType::UInt32, 4, true},
            {static_cast<std::uint16_t>(
                 schema_fields::Controls::ControlChannels),
             FieldType::Bytes, 0, true}
        };
        FieldView fields[2];
        const auto result = validateFieldSet(
            data, dataLength, specs, 2, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if (read32(fields[0].value) == 0 ||
            !validatePackedFloatChannels(fields[1], 1, 128, 8, 4, 1, false))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Appearance)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(
                 schema_fields::Appearance::ModelContentHash),
             FieldType::Bytes, 32, true},
            {static_cast<std::uint16_t>(
                 schema_fields::Appearance::LiveryContentHash),
             FieldType::Bytes, 32, false},
            {static_cast<std::uint16_t>(
                 schema_fields::Appearance::VariantId),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(
                 schema_fields::Appearance::Callsign),
             FieldType::Utf8, 0, false}
        };
        FieldView fields[4];
        const auto result = validateFieldSet(
            data, dataLength, specs, 4, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if (!isNonZeroHash(fields[0]) ||
            (fields[1].fieldId != 0 && !isNonZeroHash(fields[1])) ||
            (fields[2].fieldId != 0 && read32(fields[2].value) == 0) ||
            (fields[3].fieldId != 0 && !isSafeUtf8Callsign(fields[3])))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Animation)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(
                 schema_fields::Animation::AnimationProfileHash),
             FieldType::Bytes, 32, true},
            {static_cast<std::uint16_t>(
                 schema_fields::Animation::AnimationChannels),
             FieldType::Bytes, 0, true}
        };
        FieldView fields[2];
        const auto result = validateFieldSet(
            data, dataLength, specs, 2, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if (!isNonZeroHash(fields[0]) ||
            !validatePackedFloatChannels(fields[1], 0, 128, 8, 4, 1, false))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Lighting)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(
                 schema_fields::Lighting::LightingProfileHash),
             FieldType::Bytes, 32, true},
            {static_cast<std::uint16_t>(
                 schema_fields::Lighting::LightChannels),
             FieldType::Bytes, 0, true}
        };
        FieldView fields[2];
        const auto result = validateFieldSet(
            data, dataLength, specs, 2, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if (!isNonZeroHash(fields[0]) ||
            !validatePackedFloatChannels(fields[1], 0, 48, 24, 4, 5, true))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    return ComponentValidationResult::UnsupportedComponent;
}

ComponentValidationResult validateComponentSemantic(
    const std::uint8_t* input,
    std::size_t inputLength,
    StatePayloadHeader& header) noexcept
{
    const std::uint8_t* data = nullptr;
    std::size_t dataLength = 0;
    if (!decodeStatePayload(input, inputLength, header, data, dataLength) ||
        validateStatePayload(input, inputLength, header) !=
            StateValidationResult::Valid)
        return ComponentValidationResult::InvalidPayload;
    if (header.schemaVersion != 1)
        return ComponentValidationResult::UnsupportedSchema;
    if (!isAllowedDomainComponent(header.domainId, header.componentId))
        return ComponentValidationResult::UnsupportedComponent;

    // These components require profile-independent framing checks first;
    // profile channel meanings/ranges are resolved by the profile owner.
    if (header.componentId ==
            static_cast<std::uint16_t>(ComponentKind::Controls) ||
        header.componentId ==
            static_cast<std::uint16_t>(ComponentKind::Appearance) ||
        header.componentId ==
            static_cast<std::uint16_t>(ComponentKind::Animation) ||
        header.componentId ==
            static_cast<std::uint16_t>(ComponentKind::Lighting))
        return validateProfileBoundComponent(input, inputLength, header);

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Pose)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::Pose::CoordinateFrame),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::ReferenceEntity),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::PositionY),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::PositionZ),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionW),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionX),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionY),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionZ),
             FieldType::Float64, 8, true}
        };
        FieldView fields[9];
        const auto result = validateFieldSet(data, dataLength, specs, 9, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        const std::uint16_t frame = read16(fields[0].value);
        if (!isValidCoordinateFrame(frame))
            return ComponentValidationResult::InvalidFieldValue;
        for (std::size_t i = 2; i < 9; ++i) {
            if (!isFiniteFloat64(fields[i]))
                return ComponentValidationResult::InvalidFieldValue;
        }

        const bool anchoredFrame =
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::LocalNorthEastDown) ||
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::EntityLocal);
        if (anchoredFrame) {
            if (fields[1].fieldId == 0 || read32(fields[1].value) == 0)
                return ComponentValidationResult::InvalidFieldValue;
        } else if (fields[1].fieldId != 0) {
            return ComponentValidationResult::InvalidFieldValue;
        }

        const double w = readFloat64(fields[5].value);
        const double x = readFloat64(fields[6].value);
        const double y = readFloat64(fields[7].value);
        const double z = readFloat64(fields[8].value);
        const double norm = std::sqrt(w * w + x * x + y * y + z * z);
        if (!std::isfinite(norm) || std::fabs(norm - 1.0) > 1.0e-3)
            return ComponentValidationResult::InvalidFieldValue;

        if (frame == static_cast<std::uint16_t>(
                         CoordinateFrame::Wgs84Geodetic)) {
            const double latitude = readFloat64(fields[2].value);
            const double longitude = readFloat64(fields[3].value);
            if (latitude < -90.0 || latitude > 90.0 ||
                longitude < -180.0 || longitude > 180.0)
                return ComponentValidationResult::InvalidFieldValue;
        }
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Motion)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::Motion::CoordinateFrame),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::VelocityX),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::VelocityY),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::VelocityZ),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateX),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateY),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateZ),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Motion::AccelerationX),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::Motion::AccelerationY),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::Motion::AccelerationZ),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::Motion::ReferenceEntity),
             FieldType::UInt32, 4, false}
        };
        FieldView fields[11];
        const auto result = validateFieldSet(data, dataLength, specs, 11, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        const std::uint16_t frame = read16(fields[0].value);
        if (!isValidCoordinateFrame(frame))
            return ComponentValidationResult::InvalidFieldValue;
        const bool anchoredFrame =
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::LocalNorthEastDown) ||
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::EntityLocal);
        if (anchoredFrame) {
            if (fields[10].fieldId == 0 || read32(fields[10].value) == 0)
                return ComponentValidationResult::InvalidFieldValue;
        } else if (fields[10].fieldId != 0) {
            return ComponentValidationResult::InvalidFieldValue;
        }

        for (std::size_t i = 1; i < 10; ++i) {
            if (fields[i].fieldId != 0 && !isFiniteFloat64(fields[i]))
                return ComponentValidationResult::InvalidFieldValue;
        }
        const unsigned accelerationFields =
            (fields[7].fieldId != 0 ? 1u : 0u) +
            (fields[8].fieldId != 0 ? 1u : 0u) +
            (fields[9].fieldId != 0 ? 1u : 0u);
        if (accelerationFields != 0 && accelerationFields != 3)
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::WeatherField)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::Geometry),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLatitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLongitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::BaseAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::TopAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RadiusM),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::WindNorthMps),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::WindEastMps),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::WindDownMps),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::PressurePa),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::TemperatureK),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::VisibilityM),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RelativeHumidity),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::PrecipitationRate),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ValidFromUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ExpiresAtUsec),
             FieldType::UInt64, 8, true}
        };
        FieldView fields[16];
        const auto result = validateFieldSet(data, dataLength, specs, 16, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        const std::uint16_t geometry = read16(fields[0].value);
        const double latitude = readFloat64(fields[1].value);
        const double longitude = readFloat64(fields[2].value);
        const double base = readFloat64(fields[3].value);
        const double top = readFloat64(fields[4].value);
        if ((geometry != static_cast<std::uint16_t>(VolumeGeometry::Sphere) &&
             geometry != static_cast<std::uint16_t>(VolumeGeometry::Cylinder)) ||
            !isFiniteFloat64(fields[1]) || !isFiniteFloat64(fields[2]) ||
            !isFiniteFloat64(fields[3]) || !isFiniteFloat64(fields[4]) ||
            latitude < -90.0 || latitude > 90.0 ||
            longitude < -180.0 || longitude > 180.0 || top <= base)
            return ComponentValidationResult::InvalidFieldValue;

        if (fields[5].fieldId == 0 || !isFiniteFloat64(fields[5]) ||
            readFloat64(fields[5].value) <= 0.0)
            return ComponentValidationResult::InvalidFieldValue;
        if (geometry == static_cast<std::uint16_t>(VolumeGeometry::Sphere) &&
            std::fabs((top - base) - 2.0 * readFloat64(fields[5].value)) >
                0.01)
            return ComponentValidationResult::InvalidFieldValue;

        for (std::size_t i = 6; i <= 11; ++i) {
            if (fields[i].fieldId != 0 && !isFiniteFloat64(fields[i]))
                return ComponentValidationResult::InvalidFieldValue;
        }
        if (fields[9].fieldId != 0 && readFloat64(fields[9].value) <= 0.0)
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[10].fieldId != 0 && readFloat64(fields[10].value) <= 0.0)
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[11].fieldId != 0 && readFloat64(fields[11].value) < 0.0)
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[12].fieldId != 0 &&
            (!isFiniteFloat32(fields[12]) ||
             readFloat32(fields[12].value) < 0.0f ||
             readFloat32(fields[12].value) > 1.0f))
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[13].fieldId != 0 &&
            (!isFiniteFloat32(fields[13]) ||
             readFloat32(fields[13].value) < 0.0f))
            return ComponentValidationResult::InvalidFieldValue;
        if (read64(fields[15].value) <= read64(fields[14].value))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::CloudLayer)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::BaseAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::TopAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::CoverageFraction),
             FieldType::Float32, 4, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::CloudType),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::LiquidWaterContent),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::IceWaterContent),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::ValidFromUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::ExpiresAtUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::CloudProfileHash),
             FieldType::Bytes, 32, false},
            {static_cast<std::uint16_t>(schema_fields::CloudLayer::WeatherVolumeEntityId),
             FieldType::UInt32, 4, true}
        };
        FieldView fields[10];
        const auto result = validateFieldSet(data, dataLength, specs, 10, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        if (!isFiniteFloat64(fields[0]) || !isFiniteFloat64(fields[1]) ||
            readFloat64(fields[1].value) <= readFloat64(fields[0].value) ||
            !isFiniteFloat32(fields[2]) || readFloat32(fields[2].value) < 0.0f ||
            readFloat32(fields[2].value) > 1.0f ||
            read16(fields[3].value) < 1 || read16(fields[3].value) > 10)
            return ComponentValidationResult::InvalidFieldValue;
        for (std::size_t i = 4; i <= 5; ++i) {
            if (fields[i].fieldId != 0 &&
                (!isFiniteFloat32(fields[i]) || readFloat32(fields[i].value) < 0.0f))
                return ComponentValidationResult::InvalidFieldValue;
        }
        if (read64(fields[7].value) <= read64(fields[6].value) ||
            (fields[8].fieldId != 0 && !isNonZeroHash(fields[8])) ||
            read32(fields[9].value) == 0)
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::EphemerisOverride)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::BodyId),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::RightAscensionRad),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::DeclinationRad),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::AzimuthRad),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::ElevationRad),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::AngularRadiusRad),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::IlluminationFraction),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::CelestialOverride::ValidAtUsec),
             FieldType::UInt64, 8, true}
        };
        FieldView fields[8];
        const auto result = validateFieldSet(data, dataLength, specs, 8, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        const bool hasRaDec =
            fields[1].fieldId != 0 && fields[2].fieldId != 0 &&
            fields[3].fieldId == 0 && fields[4].fieldId == 0;
        const bool hasAzEl =
            fields[1].fieldId == 0 && fields[2].fieldId == 0 &&
            fields[3].fieldId != 0 && fields[4].fieldId != 0;
        if (read16(fields[0].value) < 1 || read16(fields[0].value) > 10 ||
            (!hasRaDec && !hasAzEl) ||
            !isFiniteFloat64(fields[5]) ||
            readFloat64(fields[5].value) < 0.0 ||
            readFloat64(fields[5].value) > 3.14159265358979323846)
            return ComponentValidationResult::InvalidFieldValue;
        if (hasRaDec &&
            (!isFiniteFloat64(fields[1]) || !isFiniteFloat64(fields[2]) ||
             readFloat64(fields[1].value) < 0.0 ||
             readFloat64(fields[1].value) >= 6.28318530717958647692 ||
             readFloat64(fields[2].value) < -1.57079632679489661923 ||
             readFloat64(fields[2].value) > 1.57079632679489661923))
            return ComponentValidationResult::InvalidFieldValue;
        if (hasAzEl &&
            (!isFiniteFloat64(fields[3]) || !isFiniteFloat64(fields[4]) ||
             readFloat64(fields[3].value) < 0.0 ||
             readFloat64(fields[3].value) >= 6.28318530717958647692 ||
             readFloat64(fields[4].value) < -1.57079632679489661923 ||
             readFloat64(fields[4].value) > 1.57079632679489661923))
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[6].fieldId != 0 &&
            (!isFiniteFloat32(fields[6]) ||
             readFloat32(fields[6].value) < 0.0f ||
             readFloat32(fields[6].value) > 1.0f))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::EffectVolume)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::Geometry),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::CoordinateFrame),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterX),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterY),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterZ),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentX),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentY),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentZ),
             FieldType::Float64, 8, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::Intensity),
             FieldType::Float32, 4, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::Color),
             FieldType::Bytes, 16, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::StartUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExpiresAtUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectProfileHash),
             FieldType::Bytes, 32, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::ReferenceEntity),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::EffectVolume::PolylinePoints),
             FieldType::Bytes, 0, false}
        };
        FieldView fields[16];
        const auto result = validateFieldSet(data, dataLength, specs, 16, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        const std::uint16_t geometry = read16(fields[0].value);
        const std::uint16_t frame = read16(fields[1].value);
        if ((geometry != static_cast<std::uint16_t>(EffectGeometry::Ellipsoid) &&
             geometry != static_cast<std::uint16_t>(EffectGeometry::Cylinder) &&
             geometry != static_cast<std::uint16_t>(EffectGeometry::AxisAlignedBox) &&
             geometry != static_cast<std::uint16_t>(EffectGeometry::Polyline)) ||
            !isValidCoordinateFrame(frame))
            return ComponentValidationResult::InvalidFieldValue;

        const bool anchoredFrame =
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::LocalNorthEastDown) ||
            frame == static_cast<std::uint16_t>(
                         CoordinateFrame::EntityLocal);
        if (anchoredFrame) {
            if (fields[14].fieldId == 0 || read32(fields[14].value) == 0)
                return ComponentValidationResult::InvalidFieldValue;
        } else if (fields[14].fieldId != 0) {
            return ComponentValidationResult::InvalidFieldValue;
        }

        for (std::size_t i = 2; i <= 4; ++i) {
            if (!isFiniteFloat64(fields[i]))
                return ComponentValidationResult::InvalidFieldValue;
        }
        if (frame == static_cast<std::uint16_t>(CoordinateFrame::Wgs84Geodetic)) {
            const double latitude = readFloat64(fields[2].value);
            const double longitude = readFloat64(fields[3].value);
            if (latitude < -90.0 || latitude > 90.0 ||
                longitude < -180.0 || longitude > 180.0)
                return ComponentValidationResult::InvalidFieldValue;
        }

        const bool polyline =
            geometry == static_cast<std::uint16_t>(EffectGeometry::Polyline);
        for (std::size_t i = 5; i <= 7; ++i) {
            if (fields[i].fieldId != 0 &&
                (!isFiniteFloat64(fields[i]) ||
                 readFloat64(fields[i].value) <= 0.0))
                return ComponentValidationResult::InvalidFieldValue;
        }
        if (polyline) {
            if (fields[15].fieldId == 0 || fields[15].valueLength < 2)
                return ComponentValidationResult::InvalidFieldValue;
            const std::uint16_t pointCount = read16(fields[15].value);
            if (pointCount < 2 || pointCount > 256 ||
                fields[15].valueLength != 2u + 
                    static_cast<std::size_t>(pointCount) * 24u ||
                fields[5].fieldId != 0 || fields[6].fieldId != 0 ||
                fields[7].fieldId != 0)
                return ComponentValidationResult::InvalidFieldValue;
            for (std::uint16_t point = 0; point < pointCount; ++point) {
                const std::uint8_t* xyz =
                    fields[15].value + 2u + static_cast<std::size_t>(point) * 24u;
                const double x = readFloat64(xyz);
                const double y = readFloat64(xyz + 8);
                const double z = readFloat64(xyz + 16);
                if (!std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z))
                    return ComponentValidationResult::InvalidFieldValue;
                if (frame == static_cast<std::uint16_t>(
                                 CoordinateFrame::Wgs84Geodetic) &&
                    (x < -90.0 || x > 90.0 || y < -180.0 || y > 180.0))
                    return ComponentValidationResult::InvalidFieldValue;
            }
        } else {
            if (fields[15].fieldId != 0 ||
                fields[5].fieldId == 0 || fields[6].fieldId == 0 ||
                fields[7].fieldId == 0)
                return ComponentValidationResult::InvalidFieldValue;
            if (geometry == static_cast<std::uint16_t>(EffectGeometry::Cylinder) &&
                std::fabs(readFloat64(fields[5].value) -
                          readFloat64(fields[6].value)) > 0.001)
                return ComponentValidationResult::InvalidFieldValue;
        }

        if (!isFiniteFloat32(fields[8]) ||
            readFloat32(fields[8].value) < 0.0f ||
            readFloat32(fields[8].value) > 1.0f)
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[9].fieldId != 0) {
            for (std::size_t i = 0; i < 4; ++i) {
                const float channel = readFloat32(fields[9].value + i * 4);
                if (!std::isfinite(channel) || channel < 0.0f || channel > 1.0f)
                    return ComponentValidationResult::InvalidFieldValue;
            }
        }
        if (read64(fields[11].value) <= read64(fields[10].value) ||
            read16(fields[12].value) <
                static_cast<std::uint16_t>(EffectKind::Aurora) ||
            read16(fields[12].value) >
                static_cast<std::uint16_t>(EffectKind::Other) ||
            (read16(fields[12].value) ==
                 static_cast<std::uint16_t>(EffectKind::Other) &&
             fields[13].fieldId == 0) ||
            (fields[13].fieldId != 0 && !isNonZeroHash(fields[13])))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::DeckOperations)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckState),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::CatapultStateMask),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::ArrestingWireStateMask),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::ElevatorStateMask),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckRelativeWindMps),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::AircraftAttachmentCount),
             FieldType::UInt16, 2, false},
            {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckProfileHash),
             FieldType::Bytes, 32, true}
        };
        FieldView fields[7];
        const auto result = validateFieldSet(data, dataLength, specs, 7, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if ((fields[4].fieldId != 0 &&
             (!isFiniteFloat32(fields[4]) || readFloat32(fields[4].value) < 0.0f)) ||
            !isNonZeroHash(fields[6]))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::SurfaceField)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::WaveHeightM),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::WavePeriodS),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::WaveDirectionRad),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::CurrentEastMps),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::CurrentNorthMps),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::IceFraction),
             FieldType::Float32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::ValidFromUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExpiresAtUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLatitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLongitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentEastM),
             FieldType::Float32, 4, true},
            {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentNorthM),
             FieldType::Float32, 4, true}
        };
        FieldView fields[12];
        const auto result = validateFieldSet(data, dataLength, specs, 12, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        for (std::size_t i = 0; i < 6; ++i) {
            if (fields[i].fieldId == 0)
                continue;
            if (!isFiniteFloat32(fields[i]))
                return ComponentValidationResult::InvalidFieldValue;
            const float value = readFloat32(fields[i].value);
            if ((i == 0 && value < 0.0f) ||
                (i == 1 && value <= 0.0f) ||
                (i == 2 && (value < 0.0f || value >= 6.28318530717958647692f)) ||
                (i == 5 && (value < 0.0f || value > 1.0f)))
                return ComponentValidationResult::InvalidFieldValue;
        }
        const double latitude = readFloat64(fields[8].value);
        const double longitude = readFloat64(fields[9].value);
        if (!isFiniteFloat64(fields[8]) || !isFiniteFloat64(fields[9]) ||
            latitude < -90.0 || latitude > 90.0 ||
            longitude < -180.0 || longitude > 180.0 ||
            !isFiniteFloat32(fields[10]) || !isFiniteFloat32(fields[11]) ||
            readFloat32(fields[10].value) <= 0.0f ||
            readFloat32(fields[11].value) <= 0.0f ||
            read64(fields[7].value) <= read64(fields[6].value))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::Behavior)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorProfileHash),
             FieldType::Bytes, 32, true},
            {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorStateId),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::Behavior::GroupId),
             FieldType::UInt32, 4, false},
            {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorFlags),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::Behavior::ValidFromUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Behavior::ExpiresAtUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorChannels),
             FieldType::Bytes, 0, false}
        };
        FieldView fields[7];
        const auto result = validateFieldSet(data, dataLength, specs, 7, fields);
        if (result != ComponentValidationResult::Valid)
            return result;
        if (!isNonZeroHash(fields[0]) || read16(fields[1].value) == 0 ||
            (fields[2].fieldId != 0 && read32(fields[2].value) == 0) ||
            read16(fields[3].value) != 0 ||
            read64(fields[5].value) <= read64(fields[4].value))
            return ComponentValidationResult::InvalidFieldValue;
        if (fields[6].fieldId != 0 &&
            !validatePackedFloatChannels(fields[6], 0, 128, 8, 4, 1, false))
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    if (header.componentId ==
        static_cast<std::uint16_t>(ComponentKind::PopulationField)) {
        const ComponentFieldSpec specs[] = {
            {static_cast<std::uint16_t>(schema_fields::PopulationField::SpeciesProfileHash),
             FieldType::Bytes, 32, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::Count),
             FieldType::UInt32, 4, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::DistributionGeometry),
             FieldType::UInt16, 2, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::CenterLatitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::CenterLongitude),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::BaseAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::TopAltitudeM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::RadiusM),
             FieldType::Float64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::DensityPerKm3),
             FieldType::Float32, 4, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::DeterministicSeed),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::ValidFromUsec),
             FieldType::UInt64, 8, true},
            {static_cast<std::uint16_t>(schema_fields::PopulationField::ExpiresAtUsec),
             FieldType::UInt64, 8, true}
        };
        FieldView fields[12];
        const auto result = validateFieldSet(data, dataLength, specs, 12, fields);
        if (result != ComponentValidationResult::Valid)
            return result;

        const std::uint16_t geometry = read16(fields[2].value);
        const double latitude = readFloat64(fields[3].value);
        const double longitude = readFloat64(fields[4].value);
        const double base = readFloat64(fields[5].value);
        const double top = readFloat64(fields[6].value);
        const double radius = readFloat64(fields[7].value);
        const float density = readFloat32(fields[8].value);
        const std::uint32_t count = read32(fields[1].value);
        if (!isNonZeroHash(fields[0]) || count == 0 || count > 10000000u ||
            (geometry != static_cast<std::uint16_t>(VolumeGeometry::Sphere) &&
             geometry != static_cast<std::uint16_t>(VolumeGeometry::Cylinder)) ||
            !isFiniteFloat64(fields[3]) || !isFiniteFloat64(fields[4]) ||
            !isFiniteFloat64(fields[5]) || !isFiniteFloat64(fields[6]) ||
            !isFiniteFloat64(fields[7]) ||
            latitude < -90.0 || latitude > 90.0 ||
            longitude < -180.0 || longitude > 180.0 ||
            top <= base || radius <= 0.0 || !std::isfinite(density) ||
            density <= 0.0f ||
            read64(fields[11].value) <= read64(fields[10].value))
            return ComponentValidationResult::InvalidFieldValue;
        if (geometry == static_cast<std::uint16_t>(VolumeGeometry::Sphere) &&
            std::fabs((top - base) - 2.0 * radius) > 0.01)
            return ComponentValidationResult::InvalidFieldValue;
        return ComponentValidationResult::Valid;
    }

    return ComponentValidationResult::UnsupportedComponent;
}

bool encodePacket(const PacketHeader& header,
                  const std::uint8_t* payload,
                  std::size_t payloadLength,
                  std::uint8_t* output,
                  std::size_t outputCapacity,
                  std::size_t& bytesWritten) noexcept
{
    bytesWritten = 0;

    if (!output || (payloadLength != 0 && !payload))
        return false;

    const auto type = static_cast<std::uint8_t>(header.type);
    if (!isKnownType(type) || header.sourceId == 0 || header.flags != 0 ||
        payloadLength > MaxPayloadSize ||
        outputCapacity < HeaderSize + payloadLength)
        return false;

    // Move payload before writing the fixed header to support overlapping
    // input/output buffers without corrupting the source bytes.
    if (payloadLength != 0)
        std::memmove(output + HeaderSize, payload, payloadLength);

    write32(output + MagicOffset, Magic);
    output[VersionOffset] = Version;
    output[TypeOffset] = type;
    write16(output + FlagsOffset, header.flags);
    write32(output + SourceIdOffset, header.sourceId);
    write32(output + EntityIdOffset, header.entityId);
    write32(output + SequenceOffset, header.sequence);
    write64(output + TimestampOffset, header.simulationTimeUsec);
    write16(output + PayloadLengthOffset,
            static_cast<std::uint16_t>(payloadLength));
    write16(output + ReservedOffset, 0);

    bytesWritten = HeaderSize + payloadLength;
    return true;
}

DecodeResult decodePacket(const std::uint8_t* input,
                          std::size_t inputLength,
                          PacketHeader& header,
                          const std::uint8_t*& payload) noexcept
{
    payload = nullptr;
    header = PacketHeader{};

    if (!input)
        return DecodeResult::NullInput;
    if (inputLength < HeaderSize)
        return DecodeResult::TooShort;
    if (inputLength > MaxDatagramSize)
        return DecodeResult::TooLarge;
    if (read32(input + MagicOffset) != Magic)
        return DecodeResult::BadMagic;
    if (input[VersionOffset] != Version)
        return DecodeResult::UnsupportedVersion;
    if (!isKnownType(input[TypeOffset]))
        return DecodeResult::InvalidType;
    if (read32(input + SourceIdOffset) == 0)
        return DecodeResult::InvalidSourceId;
    if (read16(input + ReservedOffset) != 0)
        return DecodeResult::ReservedBitsSet;

    const std::uint16_t payloadLength = read16(input + PayloadLengthOffset);
    if (inputLength != HeaderSize + payloadLength)
        return DecodeResult::LengthMismatch;

    header.type = static_cast<PacketType>(input[TypeOffset]);
    header.flags = read16(input + FlagsOffset);
    if (header.flags != 0)
        return DecodeResult::ReservedBitsSet;
    header.sourceId = read32(input + SourceIdOffset);
    header.entityId = read32(input + EntityIdOffset);
    header.sequence = read32(input + SequenceOffset);
    header.simulationTimeUsec = read64(input + TimestampOffset);
    header.payloadLength = payloadLength;
    payload = input + HeaderSize;
    return DecodeResult::Ok;
}

bool isSequenceNewer(std::uint32_t candidate,
                     std::uint32_t current) noexcept
{
    const std::uint32_t delta = candidate - current;
    return delta != 0 && delta < 0x80000000u;
}

bool SequenceWindow::accept(std::uint32_t candidate) noexcept
{
    if (!_initialized) {
        _latest = candidate;
        _initialized = true;
        return true;
    }

    if (!isSequenceNewer(candidate, _latest))
        return false;

    _latest = candidate;
    return true;
}

void SequenceWindow::reset() noexcept
{
    _latest = 0;
    _initialized = false;
}

} // namespace fsdp
} // namespace multiplayer
} // namespace flightgear
