// SPDX-FileName: fsdp.hxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Flight State Datagram Protocol (FSDP), experimental connectionless state
// envelope. This is an application-layer format carried by an unreliable
// datagram transport; it does not provide authentication or encryption.

#pragma once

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

// Per-entity freshness state. Keep one instance for each authenticated
// (sourceId, entityId) pair; bound the owning peer/entity table separately.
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

// RFC-1982-style serial number comparison for 32-bit per-entity sequences.
// Equal values and values exactly half a sequence space apart are not newer.
bool isSequenceNewer(std::uint32_t candidate,
                     std::uint32_t current) noexcept;

} // namespace fsdp
} // namespace multiplayer
} // namespace flightgear
