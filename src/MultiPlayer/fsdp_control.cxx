// SPDX-FileName: fsdp_control.cxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later

#include "fsdp_control.hxx"

#include "fsdp.hxx"

#include <cstring>

namespace flightgear {
namespace multiplayer {
namespace fsdp {
namespace control {
namespace {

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

bool validMessageType(std::uint16_t value) noexcept
{
    return value >= static_cast<std::uint16_t>(MessageType::ClientHello) &&
           value <= static_cast<std::uint16_t>(MessageType::Error);
}

FrameResult validateBody(const std::uint8_t* body,
                           std::size_t bodyLength) noexcept
{
    if (!body || bodyLength == 0)
        return FrameResult::EmptyBody;
    if (bodyLength > MaxControlBodySize)
        return FrameResult::TooLarge;

    std::array<std::uint16_t, MaxControlFieldCount> fieldIds{};
    std::size_t fieldCount = 0;
    std::size_t offset = 0;

    while (offset < bodyLength) {
        FieldView field;
        const auto result = fsdp::decodeNextField(
            body, bodyLength, offset, field);
        if (result != fsdp::FieldDecodeResult::Ok)
            return FrameResult::MalformedField;
        if (fieldCount >= MaxControlFieldCount)
            return FrameResult::TooManyFields;

        for (std::size_t i = 0; i < fieldCount; ++i) {
            if (fieldIds[i] == field.fieldId)
                return FrameResult::DuplicateFieldId;
        }
        fieldIds[fieldCount++] = field.fieldId;
    }

    return fieldCount == 0 ? FrameResult::EmptyBody : FrameResult::Ok;
}

bool nonZeroHash(const std::uint8_t* hash) noexcept
{
    std::uint8_t aggregate = 0;
    for (std::size_t i = 0; i < 32; ++i)
        aggregate |= hash[i];
    return aggregate != 0;
}

bool nonZeroBytes(const std::uint8_t* data, std::size_t length) noexcept
{
    std::uint8_t aggregate = 0;
    for (std::size_t i = 0; i < length; ++i)
        aggregate |= data[i];
    return aggregate != 0;
}

bool validUtf8(const std::uint8_t* data, std::size_t length,
               bool rejectControls) noexcept
{
    std::size_t i = 0;
    while (i < length) {
        const std::uint8_t first = data[i++];
        std::uint32_t codePoint = 0;
        std::size_t continuation = 0;
        if (first <= 0x7f) {
            codePoint = first;
        } else if (first >= 0xc2 && first <= 0xdf) {
            codePoint = first & 0x1fu;
            continuation = 1;
        } else if (first >= 0xe0 && first <= 0xef) {
            codePoint = first & 0x0fu;
            continuation = 2;
        } else if (first >= 0xf0 && first <= 0xf4) {
            codePoint = first & 0x07u;
            continuation = 3;
        } else {
            return false;
        }

        if (continuation > length - i)
            return false;
        for (std::size_t j = 0; j < continuation; ++j) {
            const std::uint8_t next = data[i++];
            if ((next & 0xc0u) != 0x80u)
                return false;
            if (j == 0) {
                if (first == 0xe0 && next < 0xa0)
                    return false;
                if (first == 0xed && next >= 0xa0)
                    return false;
                if (first == 0xf0 && next < 0x90)
                    return false;
                if (first == 0xf4 && next >= 0x90)
                    return false;
            }
            codePoint = (codePoint << 6) | (next & 0x3fu);
        }
        if (rejectControls &&
            (codePoint < 0x20u || (codePoint >= 0x7fu && codePoint <= 0x9fu)))
            return false;
    }
    return true;
}

struct MessageFieldSpec {
    std::uint16_t id;
    fsdp::FieldType type;
    std::uint16_t minimumLength;
    std::uint16_t maximumLength;
    bool required;
};

struct ParsedMessageFields {
    std::array<fsdp::FieldView, MaxControlFieldCount> fields{};
    std::size_t count = 0;
};

const fsdp::FieldView* findField(const ParsedMessageFields& parsed,
                                 std::uint16_t id) noexcept
{
    for (std::size_t i = 0; i < parsed.count; ++i) {
        if (parsed.fields[i].fieldId == id)
            return &parsed.fields[i];
    }
    return nullptr;
}

bool fieldIs(const fsdp::FieldView* field, fsdp::FieldType type,
             std::uint16_t length) noexcept
{
    return field && field->type == type && field->valueLength == length;
}

bool parseControlFields(const std::uint8_t* body, std::size_t bodyLength,
                        ParsedMessageFields& parsed) noexcept
{
    parsed = ParsedMessageFields{};
    std::size_t offset = 0;
    while (offset < bodyLength) {
        if (parsed.count >= parsed.fields.size())
            return false;
        fsdp::FieldView field;
        if (fsdp::decodeNextField(body, bodyLength, offset, field) !=
            fsdp::FieldDecodeResult::Ok)
            return false;
        parsed.fields[parsed.count++] = field;
    }
    return parsed.count != 0;
}

MessageValidationResult validateFieldSet(
    const ParsedMessageFields& parsed,
    const MessageFieldSpec* specs,
    std::size_t specCount) noexcept
{
    for (std::size_t i = 0; i < parsed.count; ++i) {
        const fsdp::FieldView& field = parsed.fields[i];
        const MessageFieldSpec* spec = nullptr;
        for (std::size_t j = 0; j < specCount; ++j) {
            if (specs[j].id == field.fieldId) {
                spec = &specs[j];
                break;
            }
        }
        if (!spec)
            return MessageValidationResult::UnknownField;
        if (field.type != spec->type)
            return MessageValidationResult::InvalidFieldType;
        if (field.valueLength < spec->minimumLength ||
            field.valueLength > spec->maximumLength)
            return MessageValidationResult::InvalidFieldLength;
    }

    for (std::size_t i = 0; i < specCount; ++i) {
        if (specs[i].required && !findField(parsed, specs[i].id))
            return MessageValidationResult::MissingRequiredField;
    }
    return MessageValidationResult::Valid;
}

bool isRegisteredDomain(std::uint16_t value) noexcept
{
    return value >= static_cast<std::uint16_t>(fsdp::WorldDomain::Aircraft) &&
           value <= static_cast<std::uint16_t>(fsdp::WorldDomain::AmbientLife);
}

bool nonZero16Field(const ParsedMessageFields& fields, std::uint16_t id) noexcept
{
    const auto* field = findField(fields, id);
    return field && read16(field->value) != 0;
}

bool nonZero32Field(const ParsedMessageFields& fields, std::uint16_t id) noexcept
{
    const auto* field = findField(fields, id);
    return field && read32(field->value) != 0;
}

bool nonZero64Field(const ParsedMessageFields& fields, std::uint16_t id) noexcept
{
    const auto* field = findField(fields, id);
    return field && read64(field->value) != 0;
}

bool validPackedClientCapabilities(const fsdp::FieldView& field) noexcept
{
    if (field.valueLength < 2)
        return false;
    const std::uint16_t count = read16(field.value);
    if (count > 256 || field.valueLength != 2u + 8u * count)
        return false;
    std::uint16_t previousDomain = 0;
    std::uint16_t previousComponent = 0;
    for (std::uint16_t i = 0; i < count; ++i) {
        const std::uint8_t* record = field.value + 2u + 8u * i;
        const std::uint16_t domain = read16(record);
        const std::uint16_t component = read16(record + 2);
        const std::uint16_t minimum = read16(record + 4);
        const std::uint16_t maximum = read16(record + 6);
        if (!isRegisteredDomain(domain) || component == 0 ||
            minimum == 0 || maximum < minimum ||
            (i != 0 && (domain < previousDomain ||
             (domain == previousDomain && component <= previousComponent))))
            return false;
        previousDomain = domain;
        previousComponent = component;
    }
    return true;
}

bool validPackedServerCapabilities(const fsdp::FieldView& field) noexcept
{
    if (field.valueLength < 2)
        return false;
    const std::uint16_t count = read16(field.value);
    if (count > 256 || field.valueLength != 2u + 12u * count)
        return false;
    std::uint16_t previousDomain = 0;
    std::uint16_t previousComponent = 0;
    for (std::uint16_t i = 0; i < count; ++i) {
        const std::uint8_t* record = field.value + 2u + 12u * i;
        const std::uint16_t domain = read16(record);
        const std::uint16_t component = read16(record + 2);
        const std::uint16_t version = read16(record + 4);
        const std::uint16_t permissions = read16(record + 6);
        if (!isRegisteredDomain(domain) || component == 0 || version == 0 ||
            (permissions & ~0x0007u) != 0 ||
            (i != 0 && (domain < previousDomain ||
             (domain == previousDomain && component <= previousComponent))))
            return false;
        previousDomain = domain;
        previousComponent = component;
    }
    return true;
}

bool validPackedContentFormats(const fsdp::FieldView& field) noexcept
{
    if (field.valueLength < 2)
        return false;
    const std::uint16_t count = read16(field.value);
    if (count > 64 || field.valueLength != 2u + 8u * count)
        return false;
    std::uint16_t previousId = 0;
    for (std::uint16_t i = 0; i < count; ++i) {
        const std::uint8_t* record = field.value + 2u + 8u * i;
        const std::uint16_t formatId = read16(record);
        const std::uint16_t minimumVersion = read16(record + 2);
        const std::uint16_t maximumVersion = read16(record + 4);
        const std::uint16_t flags = read16(record + 6);
        if (formatId == 0 || minimumVersion == 0 ||
            maximumVersion < minimumVersion || (flags & ~0x0001u) != 0 ||
            (i != 0 && formatId <= previousId))
            return false;
        previousId = formatId;
    }
    return true;
}

MessageValidationResult validateNestedBaseline(const fsdp::FieldView& field) noexcept
{
    fsdp::PacketHeader packetHeader;
    const std::uint8_t* payload = nullptr;
    if (fsdp::decodePacket(field.value, field.valueLength,
                           packetHeader, payload) != fsdp::DecodeResult::Ok ||
        packetHeader.type != fsdp::PacketType::State ||
        packetHeader.entityId == 0)
        return MessageValidationResult::InvalidFieldValue;
    fsdp::StatePayloadHeader stateHeader;
    if (fsdp::validateStatePayload(payload, packetHeader.payloadLength,
                                   stateHeader) != fsdp::StateValidationResult::Valid)
        return MessageValidationResult::InvalidFieldValue;
    if (fsdp::validateComponentSemantic(payload, packetHeader.payloadLength,
                                        stateHeader) !=
        fsdp::ComponentValidationResult::Valid)
        return MessageValidationResult::InvalidFieldValue;
    return MessageValidationResult::Valid;
}

} // namespace

bool encodeFrame(const FrameHeader& header,
                 const std::uint8_t* body,
                 std::size_t bodyLength,
                 std::uint8_t* output,
                 std::size_t outputCapacity,
                 std::size_t& bytesWritten) noexcept
{
    bytesWritten = 0;
    const auto type = static_cast<std::uint16_t>(header.messageType);
    if (!output || !validMessageType(type) ||
        bodyLength == 0 || bodyLength > MaxControlBodySize ||
        validateBody(body, bodyLength) != FrameResult::Ok ||
        outputCapacity < ControlHeaderSize + bodyLength)
        return false;

    // Move the body first to allow safe in-place/overlapping frame encoding.
    std::memmove(output + ControlHeaderSize, body, bodyLength);
    write32(output, ControlMagic);
    write16(output + 4, ControlVersion);
    write16(output + 6, type);
    write32(output + 8, static_cast<std::uint32_t>(bodyLength));
    write32(output + 12, header.requestId);
    bytesWritten = ControlHeaderSize + bodyLength;
    return true;
}

FrameResult decodeFrame(const std::uint8_t* input,
                        std::size_t inputLength,
                        FrameHeader& header,
                        const std::uint8_t*& body) noexcept
{
    header = FrameHeader{};
    body = nullptr;
    if (!input)
        return FrameResult::NullInput;
    if (inputLength < ControlHeaderSize)
        return FrameResult::TooShort;

    if (read32(input) != ControlMagic)
        return FrameResult::BadMagic;
    if (read16(input + 4) != ControlVersion)
        return FrameResult::UnsupportedVersion;
    const std::uint16_t type = read16(input + 6);
    if (!validMessageType(type))
        return FrameResult::InvalidMessageType;

    const std::uint32_t bodyLength = read32(input + 8);
    if (bodyLength > MaxControlBodySize)
        return FrameResult::TooLarge;
    if (inputLength != ControlHeaderSize + bodyLength)
        return FrameResult::LengthMismatch;
    if (bodyLength == 0)
        return FrameResult::EmptyBody;

    body = input + ControlHeaderSize;
    const FrameResult bodyResult = validateBody(body, bodyLength);
    if (bodyResult != FrameResult::Ok) {
        body = nullptr;
        return bodyResult;
    }

    header.messageType = static_cast<MessageType>(type);
    header.requestId = read32(input + 12);
    header.bodyLength = bodyLength;
    return FrameResult::Ok;
}

MessageValidationResult validateMessageBody(
    MessageType messageType,
    const std::uint8_t* body,
    std::size_t bodyLength) noexcept
{
    if (!body || bodyLength == 0 || bodyLength > MaxControlBodySize)
        return MessageValidationResult::InvalidBody;

    ParsedMessageFields parsed;
    if (!parseControlFields(body, bodyLength, parsed))
        return MessageValidationResult::InvalidBody;

    using fsdp::FieldType;
    using fsdp::PacketHeader;
    using fsdp::PacketType;
    const MessageFieldSpec hello[] = {
        {1, FieldType::UInt16, 2, 2, true},
        {2, FieldType::UInt16, 2, 2, true},
        {3, FieldType::Bytes, 16, 16, true},
        {4, FieldType::Utf8, 1, 64, true},
        {5, FieldType::Bytes, 16, 16, false},
        {6, FieldType::UInt32, 4, 4, false},
        {7, FieldType::Bytes, 1, 4096, false}
    };
    const MessageFieldSpec serverHello[] = {
        {1, FieldType::UInt16, 2, 2, true},
        {2, FieldType::Bytes, 16, 16, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::Bytes, 16, 16, true},
        {5, FieldType::UInt64, 8, 8, true},
        {6, FieldType::Bytes, 16, 16, true},
        {7, FieldType::UInt64, 8, 8, true},
        {8, FieldType::UInt16, 2, 2, true},
        {9, FieldType::UInt32, 4, 4, true},
        {10, FieldType::UInt32, 4, 4, true}
    };
    const MessageFieldSpec clientCapabilities[] = {
        {1, FieldType::Bytes, 2, 2050, true},
        {2, FieldType::UInt16, 2, 2, true}
    };
    const MessageFieldSpec serverCapabilities[] = {
        {1, FieldType::Bytes, 2, 3074, true},
        {2, FieldType::UInt16, 2, 2, true},
        {3, FieldType::UInt16, 2, 2, true},
        {4, FieldType::Bytes, 2, 514, true}
    };
    const MessageFieldSpec sessionReady[] = {
        {1, FieldType::UInt64, 8, 8, true},
        {2, FieldType::Bytes, 16, 16, true},
        {3, FieldType::UInt64, 8, 8, true},
        {4, FieldType::Bytes, 32, 32, true},
        {5, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec timeRequest[] = {
        {1, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec timeResponse[] = {
        {1, FieldType::UInt64, 8, 8, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt64, 8, 8, true},
        {4, FieldType::Bytes, 16, 16, true}
    };
    const MessageFieldSpec entityCreate[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt16, 2, 2, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::UInt64, 8, 8, true},
        {5, FieldType::Bytes, 32, 32, false},
        {6, FieldType::UInt32, 4, 4, true},
        {7, FieldType::UInt32, 4, 4, false}
    };
    const MessageFieldSpec baselineState[] = {
        {1, FieldType::Bytes, fsdp::HeaderSize + fsdp::StatePayloadHeaderSize + 8,
         fsdp::MaxDatagramSize, true}
    };
    const MessageFieldSpec baselineComplete[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt16, 2, 2, true},
        {4, FieldType::Bytes, 32, 32, true}
    };
    const MessageFieldSpec entityDestroy[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt16, 2, 2, false},
        {4, FieldType::UInt8, 1, 1, false}
    };
    const MessageFieldSpec authorityTransfer[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::UInt32, 4, 4, true},
        {5, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec entityAttach[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt32, 4, 4, true},
        {3, FieldType::UInt64, 8, 8, true},
        {4, FieldType::Bytes, 32, 32, true},
        {5, FieldType::UInt32, 4, 4, true},
        {6, FieldType::Bytes, 9, fsdp::MaxPayloadSize, true}
    };
    const MessageFieldSpec entityDetach[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt32, 4, 4, true},
        {3, FieldType::UInt64, 8, 8, true},
        {4, FieldType::UInt64, 8, 8, true},
        {5, FieldType::Bytes, 9, fsdp::MaxPayloadSize - fsdp::StatePayloadHeaderSize, true}
    };
    const MessageFieldSpec resyncRequest[] = {
        {1, FieldType::UInt32, 4, 4, true},
        {2, FieldType::UInt16, 2, 2, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::UInt16, 2, 2, true},
        {5, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec contentManifest[] = {
        {1, FieldType::Bytes, 32, 32, true},
        {2, FieldType::UInt16, 2, 2, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::Bytes, 1, 49152, true},
        {5, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec contentRequest[] = {
        {1, FieldType::Bytes, 32, 32, true},
        {2, FieldType::UInt8, 1, 1, true},
        {3, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec contentAccept[] = {
        {1, FieldType::Bytes, 32, 32, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt64, 8, 8, true},
        {4, FieldType::UInt16, 2, 2, true},
        {5, FieldType::UInt16, 2, 2, true},
        {6, FieldType::UInt16, 2, 2, true},
        {7, FieldType::Bytes, 16, 16, true}
    };
    const MessageFieldSpec contentComplete[] = {
        {1, FieldType::Bytes, 32, 32, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt16, 2, 2, true},
        {4, FieldType::UInt64, 8, 8, true}
    };
    const MessageFieldSpec heartbeat[] = {
        {1, FieldType::UInt64, 8, 8, true},
        {2, FieldType::UInt64, 8, 8, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::UInt32, 4, 4, true},
        {5, FieldType::UInt32, 4, 4, true}
    };
    const MessageFieldSpec goodbye[] = {
        {1, FieldType::UInt16, 2, 2, false},
        {2, FieldType::UInt64, 8, 8, false}
    };
    const MessageFieldSpec error[] = {
        {1, FieldType::UInt16, 2, 2, true},
        {2, FieldType::UInt8, 1, 1, true},
        {3, FieldType::UInt32, 4, 4, true},
        {4, FieldType::Utf8, 1, 256, false}
    };

    const MessageFieldSpec* specs = nullptr;
    std::size_t specCount = 0;
    switch (messageType) {
    case MessageType::ClientHello: specs = hello; specCount = 7; break;
    case MessageType::ServerHello: specs = serverHello; specCount = 10; break;
    case MessageType::ClientCapabilities: specs = clientCapabilities; specCount = 2; break;
    case MessageType::ServerCapabilities: specs = serverCapabilities; specCount = 4; break;
    case MessageType::SessionReady: specs = sessionReady; specCount = 5; break;
    case MessageType::TimeSyncRequest: specs = timeRequest; specCount = 1; break;
    case MessageType::TimeSyncResponse: specs = timeResponse; specCount = 4; break;
    case MessageType::EntityCreate: specs = entityCreate; specCount = 7; break;
    case MessageType::EntityBaselineState: specs = baselineState; specCount = 1; break;
    case MessageType::EntityBaselineComplete: specs = baselineComplete; specCount = 4; break;
    case MessageType::EntityDestroy: specs = entityDestroy; specCount = 4; break;
    case MessageType::EntityAuthorityTransfer: specs = authorityTransfer; specCount = 5; break;
    case MessageType::EntityAttach: specs = entityAttach; specCount = 6; break;
    case MessageType::EntityDetach: specs = entityDetach; specCount = 5; break;
    case MessageType::EntityResyncRequest: specs = resyncRequest; specCount = 5; break;
    case MessageType::ContentManifest: specs = contentManifest; specCount = 5; break;
    case MessageType::ContentRequest: specs = contentRequest; specCount = 3; break;
    case MessageType::ContentAccept: specs = contentAccept; specCount = 7; break;
    case MessageType::ContentComplete: specs = contentComplete; specCount = 4; break;
    case MessageType::SessionHeartbeat: specs = heartbeat; specCount = 5; break;
    case MessageType::SessionGoodbye: specs = goodbye; specCount = 2; break;
    case MessageType::Error: specs = error; specCount = 4; break;
    default: return MessageValidationResult::UnsupportedMessageType;
    }

    const auto fieldResult = validateFieldSet(parsed, specs, specCount);
    if (fieldResult != MessageValidationResult::Valid)
        return fieldResult;

    const auto* f1 = findField(parsed, 1);
    const auto* f2 = findField(parsed, 2);
    const auto* f3 = findField(parsed, 3);
    const auto* f4 = findField(parsed, 4);
    const auto* f5 = findField(parsed, 5);
    const auto* f6 = findField(parsed, 6);
    const auto* f7 = findField(parsed, 7);

    switch (messageType) {
    case MessageType::ClientHello:
        if (read16(f2->value) < read16(f1->value) ||
            !nonZeroBytes(f3->value, f3->valueLength) ||
            !validUtf8(f4->value, f4->valueLength, true) ||
            ((f6 != nullptr) != (f7 != nullptr)) ||
            (f6 && read32(f6->value) == 0))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ServerHello:
        if (read16(f1->value) == 0 ||
            !nonZeroBytes(f2->value, 16) ||
            read32(f3->value) == 0 ||
            !nonZeroBytes(f4->value, 16) ||
            read64(f5->value) == 0 ||
            !nonZeroBytes(f6->value, 16) ||
            read16(f8->value) < 33 || read16(f8->value) > 1200 ||
            read32(f9->value) < 1000 || read32(f9->value) > 60000 ||
            read32(f10->value) == 0 ||
            read32(f10->value) == read32(f3->value))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ClientCapabilities:
        if (read16(f2->value) < 33 || read16(f2->value) > 1200 ||
            !validPackedClientCapabilities(*f1))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ServerCapabilities:
        if (read16(f2->value) < 33 || read16(f2->value) > 1200 ||
            read16(f3->value) < 33 || read16(f3->value) > 1200 ||
            !validPackedServerCapabilities(*f1) ||
            !validPackedContentFormats(*f4))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::SessionReady:
        if (read64(f1->value) == 0 || !nonZeroBytes(f2->value, 16) ||
            !nonZeroHash(f4->value))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::TimeSyncResponse:
        if (read64(f3->value) < read64(f2->value) ||
            !nonZeroBytes(f4->value, 16))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityCreate:
        if (read32(f1->value) == 0 || !isRegisteredDomain(read16(f2->value)) ||
            read32(f3->value) == 0 || read64(f4->value) == 0 ||
            (f5 && !nonZeroHash(f5->value)) ||
            (read32(f6->value) & ~0x00000003u) != 0 ||
            (f7 && read32(f7->value) == read32(f1->value)))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityBaselineState:
        if (validateNestedBaseline(*f1) != MessageValidationResult::Valid)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityBaselineComplete:
        if (read32(f1->value) == 0 || read64(f2->value) == 0 ||
            read16(f3->value) == 0 || !nonZeroHash(f4->value))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityDestroy:
        if (read32(f1->value) == 0 || read64(f2->value) == 0 ||
            (f4 && f4->value[0] > 1))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityAuthorityTransfer:
        if (read32(f1->value) == 0 || read64(f2->value) == 0 ||
            read32(f3->value) == 0 || read32(f4->value) == 0 ||
            read32(f3->value) == read32(f4->value))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityAttach:
        if (read32(f1->value) == 0 || read32(f2->value) == 0 ||
            read32(f1->value) == read32(f2->value) ||
            read64(f3->value) == 0 || !nonZeroHash(f4->value) ||
            read32(f5->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityDetach:
        if (read32(f1->value) == 0 || read32(f2->value) == 0 ||
            read32(f1->value) == read32(f2->value) ||
            read64(f3->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::EntityResyncRequest:
        if (read32(f1->value) == 0 || read16(f2->value) == 0 ||
            read16(f4->value) < 1 || read16(f4->value) > 4 ||
            read64(f5->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ContentManifest:
        if (!nonZeroHash(f1->value) ||
            (read16(f2->value) != 1 && read16(f2->value) != 2) ||
            read32(f3->value) == 0 || read32(f3->value) > 49152 ||
            read32(f3->value) != f4->valueLength ||
            read64(f5->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ContentRequest:
        if (!nonZeroHash(f1->value) || f2->value[0] > 2 ||
            read64(f3->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::ContentAccept: {
        const std::uint64_t streamId = read64(f2->value);
        const std::uint16_t contentType = read16(f4->value);
        const std::uint16_t formatId = read16(f5->value);
        if (!nonZeroHash(f1->value) || streamId >= (1ull << 62) ||
            (streamId & 0x03u) != 0x03u || read64(f3->value) == 0 ||
            contentType == 0 || contentType > 18 ||
            formatId == 0 || formatId > 6 || read16(f6->value) == 0 ||
            !nonZeroBytes(f7->value, 16))
            return MessageValidationResult::InvalidFieldValue;
        break;
    }
    case MessageType::ContentComplete: {
        const std::uint64_t streamId = read64(f2->value);
        if (!nonZeroHash(f1->value) || streamId >= (1ull << 62) ||
            (streamId & 0x03u) != 0x03u ||
            read16(f3->value) > 6)
            return MessageValidationResult::InvalidFieldValue;
        break;
    }
    case MessageType::SessionHeartbeat:
        if (read64(f1->value) == 0)
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::SessionGoodbye:
        break;
    case MessageType::Error:
        if (read16(f1->value) < 1 || read16(f1->value) > 12 ||
            (f2->value[0] != 1 && f2->value[0] != 2) ||
            (f4 && !validUtf8(f4->value, f4->valueLength, true)))
            return MessageValidationResult::InvalidFieldValue;
        break;
    case MessageType::TimeSyncRequest:
        break;
    default:
        return MessageValidationResult::UnsupportedMessageType;
    }

    return MessageValidationResult::Valid;
}

bool encodeContentStreamHeader(const ContentStreamHeader& header,
                               std::uint8_t* output,
                               std::size_t outputCapacity) noexcept
{
    if (!output || outputCapacity < ContentStreamHeaderSize ||
        header.byteLength == 0 || header.contentType == 0 ||
        header.formatId == 0 || header.formatVersion == 0 ||
        !nonZeroHash(header.objectHash.data()))
        return false;

    write32(output, ContentMagic);
    write16(output + 4, ContentStreamVersion);
    write16(output + 6, 0);
    std::memcpy(output + 8, header.objectHash.data(),
                header.objectHash.size());
    write64(output + 40, header.byteLength);
    write16(output + 48, header.contentType);
    write16(output + 50, header.formatId);
    write16(output + 52, header.formatVersion);
    write16(output + 54, 0);
    return true;
}

ContentHeaderResult decodeContentStreamHeader(
    const std::uint8_t* input,
    std::size_t inputLength,
    ContentStreamHeader& header) noexcept
{
    header = ContentStreamHeader{};
    if (!input)
        return ContentHeaderResult::NullInput;
    if (inputLength < ContentStreamHeaderSize)
        return ContentHeaderResult::TooShort;
    if (read32(input) != ContentMagic)
        return ContentHeaderResult::BadMagic;
    if (read16(input + 4) != ContentStreamVersion)
        return ContentHeaderResult::UnsupportedVersion;
    if (read16(input + 6) != 0 || read16(input + 54) != 0)
        return ContentHeaderResult::ReservedBitsSet;

    std::memcpy(header.objectHash.data(), input + 8,
                header.objectHash.size());
    header.byteLength = read64(input + 40);
    header.contentType = read16(input + 48);
    header.formatId = read16(input + 50);
    header.formatVersion = read16(input + 52);

    if (!nonZeroHash(header.objectHash.data()))
        return ContentHeaderResult::InvalidObjectHash;
    if (header.byteLength == 0)
        return ContentHeaderResult::InvalidByteLength;
    if (header.contentType == 0)
        return ContentHeaderResult::InvalidContentType;
    if (header.formatId == 0 || header.formatVersion == 0)
        return ContentHeaderResult::InvalidFormat;
    return ContentHeaderResult::Ok;
}

} // namespace control
} // namespace fsdp
} // namespace multiplayer
} // namespace flightgear
