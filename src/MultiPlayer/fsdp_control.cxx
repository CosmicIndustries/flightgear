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
