// SPDX-FileName: fsdp_control.hxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Reliable control-frame and immutable content-stream framing for FSDP v1.
// These codecs do not provide QUIC, TLS, authentication, or stream lifecycle.

#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace flightgear {
namespace multiplayer {
namespace fsdp {
namespace control {

constexpr std::uint32_t ControlMagic = 0x46475343; // "FGSC"
constexpr std::uint16_t ControlVersion = 1;
constexpr std::size_t ControlHeaderSize = 16;
constexpr std::size_t MaxControlBodySize = 65536;
constexpr std::size_t MaxControlFieldCount = 256;

constexpr std::uint32_t ContentMagic = 0x46474354; // "FGCT"
constexpr std::uint16_t ContentStreamVersion = 1;
constexpr std::size_t ContentStreamHeaderSize = 56;

enum class MessageType : std::uint16_t {
    ClientHello = 1,
    ServerHello = 2,
    ClientCapabilities = 3,
    ServerCapabilities = 4,
    SessionReady = 5,
    TimeSyncRequest = 6,
    TimeSyncResponse = 7,
    EntityCreate = 8,
    EntityBaselineState = 9,
    EntityBaselineComplete = 10,
    EntityDestroy = 11,
    EntityAuthorityTransfer = 12,
    EntityAttach = 13,
    EntityDetach = 14,
    EntityResyncRequest = 15,
    ContentManifest = 16,
    ContentRequest = 17,
    ContentAccept = 18,
    ContentComplete = 19,
    SessionHeartbeat = 20,
    SessionGoodbye = 21,
    Error = 22
};

struct FrameHeader {
    MessageType messageType = MessageType::ClientHello;
    std::uint32_t requestId = 0;
    std::uint32_t bodyLength = 0;
};

enum class FrameResult {
    Ok,
    NullInput,
    TooShort,
    TooLarge,
    BadMagic,
    UnsupportedVersion,
    InvalidMessageType,
    ReservedBitsSet,
    LengthMismatch,
    EmptyBody,
    TooManyFields,
    MalformedField,
    DuplicateFieldId
};

enum class MessageValidationResult {
    Valid,
    UnsupportedMessageType,
    InvalidBody,
    MissingRequiredField,
    UnknownField,
    InvalidFieldType,
    InvalidFieldLength,
    InvalidFieldValue
};

// The body is an existing FSDP TLV field stream. It is validated but copied
// verbatim; field meaning/direction/requiredness are message-schema concerns.
bool encodeFrame(const FrameHeader& header,
                 const std::uint8_t* body,
                 std::size_t bodyLength,
                 std::uint8_t* output,
                 std::size_t outputCapacity,
                 std::size_t& bytesWritten) noexcept;

FrameResult decodeFrame(const std::uint8_t* input,
                        std::size_t inputLength,
                        FrameHeader& header,
                        const std::uint8_t*& body) noexcept;

// Validate the field IDs, types, lengths, requiredness and common cross-field
// constraints for one registered control message. Direction, session state,
// authorization, request correlation, profile resolution, and side effects
// remain the responsibility of the authenticated session state machine.
MessageValidationResult validateMessageBody(
    MessageType messageType,
    const std::uint8_t* body,
    std::size_t bodyLength) noexcept;

struct ContentStreamHeader {
    std::array<std::uint8_t, 32> objectHash{};
    std::uint64_t byteLength = 0;
    std::uint16_t contentType = 0;
    std::uint16_t formatId = 0;
    std::uint16_t formatVersion = 0;
};

enum class ContentHeaderResult {
    Ok,
    NullInput,
    TooShort,
    BadMagic,
    UnsupportedVersion,
    ReservedBitsSet,
    InvalidObjectHash,
    InvalidByteLength,
    InvalidContentType,
    InvalidFormat
};

// The QUIC stream ID is supplied by the QUIC stack and is not part of this
// header. The session/content layer validates its initiator/direction bits.
bool encodeContentStreamHeader(const ContentStreamHeader& header,
                               std::uint8_t* output,
                               std::size_t outputCapacity) noexcept;

ContentHeaderResult decodeContentStreamHeader(
    const std::uint8_t* input,
    std::size_t inputLength,
    ContentStreamHeader& header) noexcept;

} // namespace control
} // namespace fsdp
} // namespace multiplayer
} // namespace flightgear
