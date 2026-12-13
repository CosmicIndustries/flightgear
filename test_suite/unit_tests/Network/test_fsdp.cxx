// SPDX-FileName: test_fsdp.cxx
// SPDX-FileCopyrightText: Copyright (C) 2026 CosmicIndustries
// SPDX-License-Identifier: GPL-2.0-or-later

#include "test_fsdp.hxx"

#include <MultiPlayer/fsdp.hxx>
#include <MultiPlayer/fsdp_control.hxx>

#include <array>
#include <cstdint>
#include <cstring>
#include <initializer_list>

using flightgear::multiplayer::fsdp::DecodeResult;
using flightgear::multiplayer::fsdp::PacketHeader;
using flightgear::multiplayer::fsdp::PacketType;

namespace {

struct TestFieldInput {
    std::uint16_t id;
    flightgear::multiplayer::fsdp::FieldType type;
    const std::uint8_t* value;
    std::size_t valueLength;
};

bool buildTestStatePayload(
    std::uint16_t domainId,
    std::uint16_t componentId,
    std::initializer_list<TestFieldInput> fields,
    std::array<std::uint8_t,
               flightgear::multiplayer::fsdp::MaxPayloadSize>& output,
    std::size_t& outputLength)
{
    using namespace flightgear::multiplayer::fsdp;

    std::array<std::uint8_t, MaxStateDataSize> schemaData{};
    std::size_t schemaLength = 0;
    for (const auto& field : fields) {
        std::size_t written = 0;
        if (!encodeField(field.id, field.type, field.value,
                         field.valueLength,
                         schemaData.data() + schemaLength,
                         schemaData.size() - schemaLength, written))
            return false;
        schemaLength += written;
    }

    StatePayloadHeader header;
    header.domainId = domainId;
    header.schemaVersion = 1;
    header.componentId = componentId;
    return encodeStatePayload(header, schemaData.data(), schemaLength,
                               output.data(), output.size(), outputLength);
}

} // namespace

void FSDPTests::testRoundTrip()
{
    const std::uint8_t payload[] = {0x10, 0x20, 0x30, 0x40};
    std::array<std::uint8_t, flightgear::multiplayer::fsdp::MaxDatagramSize> wire{};
    std::size_t written = 0;

    PacketHeader sent;
    sent.type = PacketType::State;
    sent.sourceId = 0x10203040;
    sent.entityId = 0x50607080;
    sent.sequence = 0xfffffffeu;
    sent.simulationTimeUsec = 0x0102030405060708ULL;

    CPPUNIT_ASSERT(flightgear::multiplayer::fsdp::encodePacket(
        sent, payload, sizeof(payload), wire.data(), wire.size(), written));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(36), written);

    PacketHeader received;
    const std::uint8_t* decodedPayload = nullptr;
    CPPUNIT_ASSERT(flightgear::multiplayer::fsdp::decodePacket(
        wire.data(), written, received, decodedPayload) == DecodeResult::Ok);

    CPPUNIT_ASSERT(received.type == sent.type);
    CPPUNIT_ASSERT_EQUAL(sent.sourceId, received.sourceId);
    CPPUNIT_ASSERT_EQUAL(sent.entityId, received.entityId);
    CPPUNIT_ASSERT_EQUAL(sent.sequence, received.sequence);
    CPPUNIT_ASSERT_EQUAL(sent.simulationTimeUsec, received.simulationTimeUsec);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(sizeof(payload)),
                         received.payloadLength);
    CPPUNIT_ASSERT(std::memcmp(decodedPayload, payload, sizeof(payload)) == 0);
}

void FSDPTests::testGoldenWireVector()
{
    // Fixed cross-language interoperability vector. All integers are
    // big-endian; timestamp is 1,700,000,000,000,000 simulation microseconds.
    const std::uint8_t expected[] = {
        0x46, 0x47, 0x53, 0x44, 0x01, 0x01, 0x00, 0x00,
        0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08,
        0x00, 0x00, 0x00, 0x2a, 0x00, 0x06, 0x0a, 0x24,
        0x18, 0x1e, 0x40, 0x00, 0x00, 0x02, 0x00, 0x00,
        0x46, 0x47
    };
    const std::uint8_t payload[] = {'F', 'G'};
    std::array<std::uint8_t, sizeof(expected)> wire{};
    std::size_t written = 0;

    PacketHeader header;
    header.type = PacketType::State;
    header.sourceId = 0x01020304;
    header.entityId = 0x05060708;
    header.sequence = 42;
    header.simulationTimeUsec = 1700000000000000ULL;

    CPPUNIT_ASSERT(flightgear::multiplayer::fsdp::encodePacket(
        header, payload, sizeof(payload), wire.data(), wire.size(), written));
    CPPUNIT_ASSERT_EQUAL(sizeof(expected), written);
    CPPUNIT_ASSERT(std::memcmp(wire.data(), expected, sizeof(expected)) == 0);
}
 
void FSDPTests::testDeterministicRoundTripSweep()
{
    using flightgear::multiplayer::fsdp::MaxDatagramSize;
    using flightgear::multiplayer::fsdp::MaxPayloadSize;
    using flightgear::multiplayer::fsdp::decodePacket;
    using flightgear::multiplayer::fsdp::encodePacket;

    std::array<std::uint8_t, MaxDatagramSize> wire{};
    std::array<std::uint8_t, MaxPayloadSize> payload{};
    std::uint32_t randomState = 0x6d2b79f5u;

    for (std::uint32_t i = 0; i < 512; ++i) {
        randomState ^= randomState << 13;
        randomState ^= randomState >> 17;
        randomState ^= randomState << 5;
        const std::size_t payloadLength =
            randomState % (MaxPayloadSize + 1);

        for (std::size_t j = 0; j < payloadLength; ++j) {
            randomState ^= randomState << 13;
            randomState ^= randomState >> 17;
            randomState ^= randomState << 5;
            payload[j] = static_cast<std::uint8_t>(randomState);
        }

        PacketHeader sent;
        sent.type = static_cast<PacketType>((i % 3) + 1);
        sent.sourceId = randomState;
        sent.entityId = i * 7919u;
        sent.sequence = 0xfffffe00u + i;
        sent.simulationTimeUsec =
            1700000000000000ULL + static_cast<std::uint64_t>(i) * 16667u;

        std::size_t written = 0;
        CPPUNIT_ASSERT(encodePacket(sent, payload.data(), payloadLength,
                                    wire.data(), wire.size(), written));

        PacketHeader received;
        const std::uint8_t* decodedPayload = nullptr;
        CPPUNIT_ASSERT(decodePacket(wire.data(), written, received,
                                     decodedPayload) == DecodeResult::Ok);
        CPPUNIT_ASSERT(received.type == sent.type);
        CPPUNIT_ASSERT_EQUAL(sent.sourceId, received.sourceId);
        CPPUNIT_ASSERT_EQUAL(sent.entityId, received.entityId);
        CPPUNIT_ASSERT_EQUAL(sent.sequence, received.sequence);
        CPPUNIT_ASSERT_EQUAL(sent.simulationTimeUsec,
                             received.simulationTimeUsec);
        CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(payloadLength),
                             received.payloadLength);
        CPPUNIT_ASSERT(std::memcmp(decodedPayload, payload.data(),
                                   payloadLength) == 0);
    }
}

void FSDPTests::testRejectsMalformedPackets()
{
    using flightgear::multiplayer::fsdp::decodePacket;
    using flightgear::multiplayer::fsdp::HeaderSize;
    using flightgear::multiplayer::fsdp::MaxDatagramSize;

    PacketHeader header;
    const std::uint8_t* payload = nullptr;
    std::array<std::uint8_t, HeaderSize + 1> wire{};

    CPPUNIT_ASSERT(decodePacket(nullptr, wire.size(), header, payload)
                   == DecodeResult::NullInput);
    CPPUNIT_ASSERT(decodePacket(wire.data(), HeaderSize - 1, header, payload)
                   == DecodeResult::TooShort);
    std::array<std::uint8_t, MaxDatagramSize + 1> oversized{};
    CPPUNIT_ASSERT(decodePacket(oversized.data(), oversized.size(), header, payload)
                   == DecodeResult::TooLarge);

    // A correctly encoded empty packet is the baseline for corruption tests.
    std::size_t written = 0;
    PacketHeader sent;
    sent.sourceId = 1;
    const std::uint8_t oneByte = 0x5a;
    CPPUNIT_ASSERT(flightgear::multiplayer::fsdp::encodePacket(
        sent, &oneByte, 1, wire.data(), wire.size(), written));
    wire[0] ^= 0xff;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::BadMagic);
    wire[0] ^= 0xff;

    wire[4] = 0xff;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::UnsupportedVersion);
    wire[4] = flightgear::multiplayer::fsdp::Version;

    wire[5] = 0xff;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::InvalidType);
    wire[5] = static_cast<std::uint8_t>(PacketType::State);

    wire[8] = 0;
    wire[9] = 0;
    wire[10] = 0;
    wire[11] = 0;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::InvalidSourceId);
    wire[11] = 1;

    wire[6] = 0;
    wire[7] = 1;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::ReservedBitsSet);
    wire[7] = 0;

    wire[30] = 0;
    wire[31] = 1;
    CPPUNIT_ASSERT(decodePacket(wire.data(), written, header, payload)
                   == DecodeResult::ReservedBitsSet);
    wire[31] = 0;

    CPPUNIT_ASSERT(decodePacket(wire.data(), written - 1, header, payload)
                   == DecodeResult::LengthMismatch);
}

void FSDPTests::testSequenceWraparound()
{
    using flightgear::multiplayer::fsdp::isSequenceNewer;

    CPPUNIT_ASSERT(isSequenceNewer(11, 10));
    CPPUNIT_ASSERT(!isSequenceNewer(10, 10));
    CPPUNIT_ASSERT(!isSequenceNewer(9, 10));
    CPPUNIT_ASSERT(isSequenceNewer(0, 0xffffffffu));
    CPPUNIT_ASSERT(!isSequenceNewer(0xffffffffu, 0));
    CPPUNIT_ASSERT(!isSequenceNewer(0x80000000u, 0));
}

void FSDPTests::testSequenceWindow()
{
    flightgear::multiplayer::fsdp::SequenceWindow window;

    CPPUNIT_ASSERT(!window.initialized());
    CPPUNIT_ASSERT(window.accept(0xfffffffeu));
    CPPUNIT_ASSERT(window.initialized());
    CPPUNIT_ASSERT_EQUAL(0xfffffffeu, window.latest());

    CPPUNIT_ASSERT(window.accept(0xffffffffu));
    CPPUNIT_ASSERT(window.accept(0u)); // wraparound
    CPPUNIT_ASSERT(!window.accept(0xffffffffu)); // stale
    CPPUNIT_ASSERT(!window.accept(0u)); // duplicate
    CPPUNIT_ASSERT(window.accept(1u));
    CPPUNIT_ASSERT_EQUAL(1u, window.latest());

    window.reset();
    CPPUNIT_ASSERT(!window.initialized());
    CPPUNIT_ASSERT(window.accept(7u));
}

void FSDPTests::testPayloadLimit()
{
    using flightgear::multiplayer::fsdp::MaxDatagramSize;
    using flightgear::multiplayer::fsdp::MaxPayloadSize;
    using flightgear::multiplayer::fsdp::encodePacket;

    std::array<std::uint8_t, MaxDatagramSize> wire{};
    std::array<std::uint8_t, MaxPayloadSize> payload{};
    PacketHeader header;
    header.sourceId = 1;
    std::size_t written = 0;

    CPPUNIT_ASSERT(encodePacket(header, payload.data(), payload.size(),
                                wire.data(), wire.size(), written));
    CPPUNIT_ASSERT_EQUAL(MaxDatagramSize, written);

    CPPUNIT_ASSERT(!encodePacket(header, payload.data(), payload.size(),
                                 wire.data(), wire.size() - 1, written));
    CPPUNIT_ASSERT(!encodePacket(header, payload.data(), payload.size() + 1,
                                 wire.data(), wire.size(), written));

    header.sourceId = 0;
    CPPUNIT_ASSERT(!encodePacket(header, payload.data(), 1,
                                 wire.data(), wire.size(), written));
    header.sourceId = 1;
    header.flags = 1;
    CPPUNIT_ASSERT(!encodePacket(header, payload.data(), 1,
                                 wire.data(), wire.size(), written));
    header.flags = 0;
    header.type = static_cast<PacketType>(0xff);
    CPPUNIT_ASSERT(!encodePacket(header, payload.data(), 1,
                                 wire.data(), wire.size(), written));
}


void FSDPTests::testStatePayloadEnvelope()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t body[] = {0x11, 0x22, 0x33, 0x44};
    std::array<std::uint8_t, MaxPayloadSize> wire{};
    std::size_t written = 0;

    StatePayloadHeader sent;
    sent.domainId = static_cast<std::uint16_t>(WorldDomain::ShipOrCarrier);
    sent.schemaVersion = 3;
    sent.componentId = static_cast<std::uint16_t>(ComponentKind::Pose);

    CPPUNIT_ASSERT(encodeStatePayload(sent, body, sizeof(body),
                                      wire.data(), wire.size(), written));
    CPPUNIT_ASSERT_EQUAL(StatePayloadHeaderSize + sizeof(body), written);

    StatePayloadHeader received;
    const std::uint8_t* decodedBody = nullptr;
    std::size_t decodedLength = 0;
    CPPUNIT_ASSERT(decodeStatePayload(wire.data(), written, received,
                                       decodedBody, decodedLength));
    CPPUNIT_ASSERT_EQUAL(sent.domainId, received.domainId);
    CPPUNIT_ASSERT_EQUAL(sent.schemaVersion, received.schemaVersion);
    CPPUNIT_ASSERT_EQUAL(sent.componentId, received.componentId);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(sizeof(body)), decodedLength);
    CPPUNIT_ASSERT(std::memcmp(decodedBody, body, sizeof(body)) == 0);

    // Unknown non-zero IDs are retained for forward-compatible extensions.
    sent.domainId = 0x7ffe;
    sent.componentId = 0x7ffd;
    CPPUNIT_ASSERT(encodeStatePayload(sent, nullptr, 0, wire.data(),
                                      wire.size(), written));
    CPPUNIT_ASSERT(decodeStatePayload(wire.data(), written, received,
                                       decodedBody, decodedLength));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(0x7ffe), received.domainId);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(0x7ffd), received.componentId);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0), decodedLength);
}

void FSDPTests::testRejectsInvalidStatePayload()
{
    using namespace flightgear::multiplayer::fsdp;

    std::array<std::uint8_t, MaxPayloadSize> wire{};
    std::size_t written = 0;
    StatePayloadHeader header;
    const std::uint8_t* data = nullptr;
    std::size_t dataLength = 0;

    CPPUNIT_ASSERT(!decodeStatePayload(nullptr, StatePayloadHeaderSize,
                                       header, data, dataLength));
    CPPUNIT_ASSERT(!decodeStatePayload(wire.data(), StatePayloadHeaderSize - 1,
                                       header, data, dataLength));

    StatePayloadHeader invalid;
    invalid.domainId = 0;
    invalid.componentId = 1;
    CPPUNIT_ASSERT(!encodeStatePayload(invalid, nullptr, 0, wire.data(),
                                       wire.size(), written));
    invalid.domainId = 1;
    invalid.schemaVersion = 0;
    CPPUNIT_ASSERT(!encodeStatePayload(invalid, nullptr, 0, wire.data(),
                                       wire.size(), written));
    invalid.schemaVersion = 1;
    invalid.componentId = 0;
    CPPUNIT_ASSERT(!encodeStatePayload(invalid, nullptr, 0, wire.data(),
                                       wire.size(), written));
    invalid.componentId = 1;
    invalid.flags = 1;
    CPPUNIT_ASSERT(!encodeStatePayload(invalid, nullptr, 0, wire.data(),
                                       wire.size(), written));

    invalid.flags = 0;
    const std::uint8_t byte = 0x42;
    CPPUNIT_ASSERT(!encodeStatePayload(invalid, &byte, MaxStateDataSize + 1,
                                       wire.data(), wire.size(), written));

    CPPUNIT_ASSERT(encodeStatePayload(invalid, nullptr, 0, wire.data(),
                                      wire.size(), written));
    wire[7] = 1; // reserved payload flags
    CPPUNIT_ASSERT(!decodeStatePayload(wire.data(), written, header,
                                       data, dataLength));
}

void FSDPTests::testOverlappingEncodeBuffers()
{
    using namespace flightgear::multiplayer::fsdp;

    std::array<std::uint8_t, MaxDatagramSize> buffer{};
    const std::uint8_t expected[] = {0x91, 0x82, 0x73, 0x64};
    std::memcpy(buffer.data(), expected, sizeof(expected));

    PacketHeader packet;
    packet.sourceId = 1;
    std::size_t written = 0;
    CPPUNIT_ASSERT(encodePacket(packet, buffer.data(), sizeof(expected),
                                buffer.data(), buffer.size(), written));
    PacketHeader decodedPacket;
    const std::uint8_t* packetBody = nullptr;
    CPPUNIT_ASSERT(decodePacket(buffer.data(), written, decodedPacket,
                                 packetBody) == DecodeResult::Ok);
    CPPUNIT_ASSERT(std::memcmp(packetBody, expected, sizeof(expected)) == 0);

    std::memcpy(buffer.data(), expected, sizeof(expected));
    StatePayloadHeader state;
    state.domainId = static_cast<std::uint16_t>(WorldDomain::ShipOrCarrier);
    state.componentId = static_cast<std::uint16_t>(ComponentKind::Pose);
    CPPUNIT_ASSERT(encodeStatePayload(state, buffer.data(), sizeof(expected),
                                      buffer.data(), buffer.size(), written));
    StatePayloadHeader decodedState;
    const std::uint8_t* stateBody = nullptr;
    std::size_t stateLength = 0;
    CPPUNIT_ASSERT(decodeStatePayload(buffer.data(), written, decodedState,
                                      stateBody, stateLength));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(sizeof(expected)), stateLength);
    CPPUNIT_ASSERT(std::memcmp(stateBody, expected, sizeof(expected)) == 0);
}

void FSDPTests::testBoundedSequenceTable()
{
    using flightgear::multiplayer::fsdp::SequenceTable;

    SequenceTable<4, 2> table;
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0), table.size());

    // Components on one object have independent sequence windows.
    CPPUNIT_ASSERT(table.accept(1, 10, 1, 7));
    CPPUNIT_ASSERT(table.accept(1, 10, 2, 2));
    CPPUNIT_ASSERT(!table.accept(1, 10, 1, 7));
    CPPUNIT_ASSERT(!table.accept(1, 10, 2, 1));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(2), table.size());

    // Enforce the per-source limit without evicting existing freshness state.
    CPPUNIT_ASSERT(!table.accept(1, 11, 1, 1));
    CPPUNIT_ASSERT(table.accept(2, 20, 1, 1));
    CPPUNIT_ASSERT(table.accept(3, 30, 1, 1));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(4), table.size());
    CPPUNIT_ASSERT(!table.accept(4, 40, 1, 1));
    CPPUNIT_ASSERT(!table.accept(5, 50, 1, 1));

    // Lifecycle cleanup frees the exact streams and does not affect others.
    table.removeEntity(1, 10);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(2), table.size());
    CPPUNIT_ASSERT(table.accept(1, 11, 1, 1));
    table.removeSource(2);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(2), table.size());
    CPPUNIT_ASSERT(table.accept(4, 40, 1, 1));

    table.clear();
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(0), table.size());
    CPPUNIT_ASSERT(!table.accept(0, 60, 1, 1));
    CPPUNIT_ASSERT(!table.accept(6, 60, 0, 1));
}

void FSDPTests::testTlvFields()
{
    using namespace flightgear::multiplayer::fsdp;

    std::array<std::uint8_t, 64> payload{};
    const std::uint8_t sequenceValue[] = {0x00, 0x00, 0x00, 0x2a};
    const std::uint8_t callsign[] = {'N', '1', 'M', 'I', 'T', 'Z'};
    std::size_t firstLength = 0;
    std::size_t secondLength = 0;

    CPPUNIT_ASSERT(encodeField(1, FieldType::UInt32, sequenceValue,
                               sizeof(sequenceValue), payload.data(),
                               payload.size(), firstLength));
    CPPUNIT_ASSERT(encodeField(2, FieldType::Utf8, callsign,
                               sizeof(callsign), payload.data() + firstLength,
                               payload.size() - firstLength, secondLength));

    std::size_t offset = 0;
    FieldView field;
    CPPUNIT_ASSERT(decodeNextField(payload.data(), firstLength + secondLength,
                                   offset, field) == FieldDecodeResult::Ok);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1), field.fieldId);
    CPPUNIT_ASSERT(field.type == FieldType::UInt32);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(4), field.valueLength);
    CPPUNIT_ASSERT(std::memcmp(field.value, sequenceValue,
                               sizeof(sequenceValue)) == 0);

    CPPUNIT_ASSERT(decodeNextField(payload.data(), firstLength + secondLength,
                                   offset, field) == FieldDecodeResult::Ok);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(2), field.fieldId);
    CPPUNIT_ASSERT(field.type == FieldType::Utf8);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(sizeof(callsign)),
                         field.valueLength);
    CPPUNIT_ASSERT(std::memcmp(field.value, callsign, sizeof(callsign)) == 0);
    CPPUNIT_ASSERT(decodeNextField(payload.data(), firstLength + secondLength,
                                   offset, field) == FieldDecodeResult::End);
    CPPUNIT_ASSERT_EQUAL(firstLength + secondLength, offset);
}

void FSDPTests::testRejectsMalformedTlvFields()
{
    using namespace flightgear::multiplayer::fsdp;

    std::array<std::uint8_t, 32> wire{};
    const std::uint8_t byte = 0x7f;
    std::size_t written = 0;
    std::size_t offset = 0;
    FieldView field;

    CPPUNIT_ASSERT(!encodeField(0, FieldType::Bytes, &byte, 1,
                                wire.data(), wire.size(), written));
    CPPUNIT_ASSERT(!encodeField(1, static_cast<FieldType>(0xff), &byte, 1,
                                wire.data(), wire.size(), written));
    CPPUNIT_ASSERT(!encodeField(1, FieldType::Bytes, nullptr, 1,
                                wire.data(), wire.size(), written));
    CPPUNIT_ASSERT(!encodeField(1, FieldType::UInt32, &byte, 1,
                                wire.data(), wire.size(), written));
    CPPUNIT_ASSERT(encodeField(1, FieldType::Bytes, &byte, 1,
                               wire.data(), wire.size(), written));

    CPPUNIT_ASSERT(decodeNextField(nullptr, 0, offset, field)
                   == FieldDecodeResult::End);
    offset = wire.size() + 1;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), wire.size(), offset, field)
                   == FieldDecodeResult::OffsetOutOfRange);
    offset = 0;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), FieldHeaderSize - 1,
                                   offset, field) == FieldDecodeResult::TooShort);

    wire[0] = 0;
    wire[1] = 0;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::InvalidFieldId);
    wire[1] = 1;

    wire[2] = 0xff;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::InvalidType);
    wire[2] = static_cast<std::uint8_t>(FieldType::Bytes);

    wire[2] = static_cast<std::uint8_t>(FieldType::UInt32);
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::InvalidValueLength);
    wire[2] = static_cast<std::uint8_t>(FieldType::Bytes);

    wire[3] = 1;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::ReservedBitsSet);
    wire[3] = 0;

    wire[6] = 0;
    wire[7] = 1;
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::ReservedBitsSet);
    wire[7] = 0;

    wire[4] = 0;
    wire[5] = 2; // declares two value bytes, but only one is present
    CPPUNIT_ASSERT(decodeNextField(wire.data(), written, offset, field)
                   == FieldDecodeResult::LengthMismatch);
}

void FSDPTests::testWorldSchemaIdentifiers()
{
    using namespace flightgear::multiplayer::fsdp;

    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(WorldDomain::Aircraft));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(3),
                         static_cast<std::uint16_t>(WorldDomain::ShipOrCarrier));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(6),
                         static_cast<std::uint16_t>(WorldDomain::WeatherAtmosphere));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(7),
                         static_cast<std::uint16_t>(WorldDomain::Celestial));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(8),
                         static_cast<std::uint16_t>(WorldDomain::TransientPhenomenon));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(11),
                         static_cast<std::uint16_t>(WorldDomain::WorldContent));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(12),
                         static_cast<std::uint16_t>(WorldDomain::AmbientLife));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(14),
                         static_cast<std::uint16_t>(ComponentKind::Behavior));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(15),
                         static_cast<std::uint16_t>(ComponentKind::PopulationField));

    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(3),
                         static_cast<std::uint16_t>(ComponentKind::Controls));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(4),
                         static_cast<std::uint16_t>(ComponentKind::Appearance));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(5),
                         static_cast<std::uint16_t>(ComponentKind::Animation));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(6),
                         static_cast<std::uint16_t>(ComponentKind::Lighting));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(13),
                         static_cast<std::uint16_t>(ComponentKind::ContentManifest));

    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(CoordinateFrame::EarthCenteredEarthFixed));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(2),
                         static_cast<std::uint16_t>(CoordinateFrame::Wgs84Geodetic));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(3),
                         static_cast<std::uint16_t>(CoordinateFrame::LocalNorthEastDown));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(4),
                         static_cast<std::uint16_t>(CoordinateFrame::EntityLocal));

    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(schema_fields::Pose::CoordinateFrame));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(16),
                         static_cast<std::uint16_t>(schema_fields::WeatherVolume::ExpiresAtUsec));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(8),
                         static_cast<std::uint16_t>(schema_fields::CelestialOverride::ValidAtUsec));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(6),
                         static_cast<std::uint16_t>(schema_fields::DeckOperations::AircraftAttachmentCount));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(7),
                         static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckProfileHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(10),
                         static_cast<std::uint16_t>(schema_fields::CloudLayer::WeatherVolumeEntityId));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(9),
                         static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLatitude));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(12),
                         static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentNorthM));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(15),
                         static_cast<std::uint16_t>(schema_fields::EffectVolume::ReferenceEntity));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(16),
                         static_cast<std::uint16_t>(schema_fields::EffectVolume::PolylinePoints));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(9),
                         static_cast<std::uint16_t>(schema_fields::CloudLayer::CloudProfileHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(13),
                         static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(14),
                         static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectProfileHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(EffectKind::Aurora));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(10),
                         static_cast<std::uint16_t>(EffectKind::Other));

    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(schema_fields::Controls::ControlProfileId));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(2),
                         static_cast<std::uint16_t>(schema_fields::Controls::ControlChannels));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(schema_fields::Appearance::ModelContentHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(4),
                         static_cast<std::uint16_t>(schema_fields::Appearance::Callsign));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(schema_fields::Animation::AnimationProfileHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(2),
                         static_cast<std::uint16_t>(schema_fields::Animation::AnimationChannels));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(1),
                         static_cast<std::uint16_t>(schema_fields::Lighting::LightingProfileHash));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint16_t>(2),
                         static_cast<std::uint16_t>(schema_fields::Lighting::LightChannels));
}

void FSDPTests::testValidateStatePayload()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t position[] = {0x40, 0x59, 0x00, 0x00};
    std::array<std::uint8_t, MaxStateDataSize> fields{};
    std::array<std::uint8_t, MaxPayloadSize> payload{};
    std::size_t fieldLength = 0;
    std::size_t payloadLength = 0;

    CPPUNIT_ASSERT(encodeField(
        static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
        FieldType::Float64, position, sizeof(position), fields.data(),
        fields.size(), fieldLength) == false); // Float64 requires eight bytes.

    const std::uint8_t position64[] = {
        0x40, 0x59, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    CPPUNIT_ASSERT(encodeField(
        static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
        FieldType::Float64, position64, sizeof(position64), fields.data(),
        fields.size(), fieldLength));
    CPPUNIT_ASSERT(encodeField(
        static_cast<std::uint16_t>(schema_fields::Pose::PositionY),
        FieldType::Float64, position64, sizeof(position64),
        fields.data() + fieldLength, fields.size() - fieldLength,
        payloadLength));
    fieldLength += payloadLength;

    StatePayloadHeader sent;
    sent.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
    sent.componentId = static_cast<std::uint16_t>(ComponentKind::Pose);
    CPPUNIT_ASSERT(encodeStatePayload(sent, fields.data(), fieldLength,
                                      payload.data(), payload.size(),
                                      payloadLength));

    StatePayloadHeader decoded;
    CPPUNIT_ASSERT(validateStatePayload(payload.data(), payloadLength,
                                        decoded) == StateValidationResult::Valid);
    CPPUNIT_ASSERT_EQUAL(sent.domainId, decoded.domainId);
    CPPUNIT_ASSERT_EQUAL(sent.componentId, decoded.componentId);

    // Duplicate field IDs are rejected to avoid ambiguous update semantics.
    CPPUNIT_ASSERT(encodeField(1, FieldType::UInt8, position, 1,
                               fields.data(), fields.size(), fieldLength));
    CPPUNIT_ASSERT(encodeField(1, FieldType::UInt8, position, 1,
                               fields.data() + fieldLength,
                               fields.size() - fieldLength, payloadLength));
    fieldLength += payloadLength;
    CPPUNIT_ASSERT(encodeStatePayload(sent, fields.data(), fieldLength,
                                      payload.data(), payload.size(),
                                      payloadLength));
    CPPUNIT_ASSERT(validateStatePayload(payload.data(), payloadLength,
                                        decoded) ==
                   StateValidationResult::DuplicateFieldId);

    // Truncated TLV values are rejected before schema data is consumed.
    CPPUNIT_ASSERT(encodeField(3, FieldType::UInt8, position, 1,
                               fields.data(), fields.size(), fieldLength));
    fields[5] = 2; // declares two bytes while only one value byte exists
    CPPUNIT_ASSERT(encodeStatePayload(sent, fields.data(), fieldLength,
                                      payload.data(), payload.size(),
                                      payloadLength));
    CPPUNIT_ASSERT(validateStatePayload(payload.data(), payloadLength,
                                        decoded) ==
                   StateValidationResult::MalformedField);

    CPPUNIT_ASSERT(encodeStatePayload(sent, nullptr, 0, payload.data(),
                                      payload.size(), payloadLength));
    CPPUNIT_ASSERT(validateStatePayload(payload.data(), payloadLength,
                                        decoded) ==
                   StateValidationResult::EmptySchemaData);
    CPPUNIT_ASSERT(validateStatePayload(nullptr, 0, decoded) ==
                   StateValidationResult::InvalidPayload);
}
void FSDPTests::testGoldenPoseStatePayload()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t expected[] = {
        0x00, 0x01, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
        0x00, 0x01, 0x02, 0x00, 0x00, 0x02, 0x00, 0x00,
        0x00, 0x01, 0x00, 0x03, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x3f, 0xf0, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x04, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x05, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x40, 0x08, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x06, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x3f, 0xf0, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x07, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x08, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x09, 0x08, 0x00, 0x00, 0x08,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00
    };

    const std::uint8_t frame[] = {0x00, 0x01};
    const std::uint8_t one[] = {
        0x3f, 0xf0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t two[] = {
        0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t three[] = {
        0x40, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t zero[] = {
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t* values[] = {
        frame, one, two, three, one, zero, zero, zero
    };
    const std::size_t lengths[] = {2, 8, 8, 8, 8, 8, 8, 8};
    const std::uint16_t fieldIds[] = {1, 3, 4, 5, 6, 7, 8, 9};
    const FieldType fieldTypes[] = {
        FieldType::UInt16, FieldType::Float64, FieldType::Float64,
        FieldType::Float64, FieldType::Float64, FieldType::Float64,
        FieldType::Float64, FieldType::Float64
    };

    std::array<std::uint8_t, MaxStateDataSize> schemaData{};
    std::size_t schemaLength = 0;
    for (std::size_t i = 0; i < 8; ++i) {
        std::size_t fieldLength = 0;
        CPPUNIT_ASSERT(encodeField(fieldIds[i], fieldTypes[i], values[i],
                                   lengths[i], schemaData.data() + schemaLength,
                                   schemaData.size() - schemaLength,
                                   fieldLength));
        schemaLength += fieldLength;
    }

    StatePayloadHeader header;
    header.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
    header.schemaVersion = 1;
    header.componentId = static_cast<std::uint16_t>(ComponentKind::Pose);
    std::array<std::uint8_t, MaxPayloadSize> encoded{};
    std::size_t encodedLength = 0;
    CPPUNIT_ASSERT(encodeStatePayload(header, schemaData.data(), schemaLength,
                                      encoded.data(), encoded.size(),
                                      encodedLength));
    CPPUNIT_ASSERT_EQUAL(sizeof(expected), encodedLength);
    CPPUNIT_ASSERT(std::memcmp(encoded.data(), expected, sizeof(expected)) == 0);

    StatePayloadHeader decoded;
    CPPUNIT_ASSERT(validateStatePayload(encoded.data(), encodedLength, decoded)
                   == StateValidationResult::Valid);
    CPPUNIT_ASSERT_EQUAL(header.domainId, decoded.domainId);
    CPPUNIT_ASSERT_EQUAL(header.componentId, decoded.componentId);

    const std::uint8_t expectedPacketHeader[] = {
        0x46, 0x47, 0x53, 0x44, 0x01, 0x01, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x02,
        0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x2a, 0x00, 0x82, 0x00, 0x00
    };
    PacketHeader packetHeader;
    packetHeader.sourceId = 1;
    packetHeader.entityId = 2;
    packetHeader.sequence = 1;
    packetHeader.simulationTimeUsec = 42;
    std::array<std::uint8_t, MaxDatagramSize> packet{};
    std::size_t packetLength = 0;
    CPPUNIT_ASSERT(encodePacket(packetHeader, encoded.data(), encodedLength,
                                packet.data(), packet.size(), packetLength));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(162), packetLength);
    CPPUNIT_ASSERT(std::memcmp(packet.data(), expectedPacketHeader,
                               sizeof(expectedPacketHeader)) == 0);
    CPPUNIT_ASSERT(std::memcmp(packet.data() + HeaderSize, expected,
                               sizeof(expected)) == 0);
}

void FSDPTests::testGoldenControlsPayload()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t profileId[] = {0x10, 0x20, 0x30, 0x40};
    const std::uint8_t channels[] = {
        0x00, 0x01,             // one channel
        0x00, 0x01,             // channel ID 1
        0x00, 0x00,             // reserved flags
        0x3f, 0x00, 0x00, 0x00  // value 0.5
    };
    const std::uint8_t expected[] = {
        0x00, 0x01, 0x00, 0x01, 0x00, 0x03, 0x00, 0x00,
        0x00, 0x01, 0x03, 0x00, 0x00, 0x04, 0x00, 0x00,
        0x10, 0x20, 0x30, 0x40,
        0x00, 0x02, 0x09, 0x00, 0x00, 0x0a, 0x00, 0x00,
        0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x3f, 0x00,
        0x00, 0x00
    };

    std::array<std::uint8_t, MaxStateDataSize> fields{};
    std::size_t offset = 0;
    std::size_t written = 0;
    CPPUNIT_ASSERT(encodeField(
        static_cast<std::uint16_t>(schema_fields::Controls::ControlProfileId),
        FieldType::UInt32, profileId, sizeof(profileId),
        fields.data() + offset, fields.size() - offset, written));
    offset += written;
    CPPUNIT_ASSERT(encodeField(
        static_cast<std::uint16_t>(schema_fields::Controls::ControlChannels),
        FieldType::Bytes, channels, sizeof(channels),
        fields.data() + offset, fields.size() - offset, written));
    offset += written;

    StatePayloadHeader header;
    header.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
    header.schemaVersion = 1;
    header.componentId = static_cast<std::uint16_t>(ComponentKind::Controls);
    std::array<std::uint8_t, MaxPayloadSize> payload{};
    std::size_t payloadLength = 0;
    CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                      payload.data(), payload.size(),
                                      payloadLength));
    CPPUNIT_ASSERT_EQUAL(sizeof(expected), payloadLength);
    CPPUNIT_ASSERT(std::memcmp(payload.data(), expected, sizeof(expected)) == 0);

    StatePayloadHeader decoded;
    CPPUNIT_ASSERT(validateStatePayload(payload.data(), payloadLength, decoded)
                   == StateValidationResult::Valid);
    CPPUNIT_ASSERT_EQUAL(header.domainId, decoded.domainId);
    CPPUNIT_ASSERT_EQUAL(header.componentId, decoded.componentId);
    CPPUNIT_ASSERT(validateComponentSemantic(payload.data(), payloadLength,
                                                 decoded) ==
                   ComponentValidationResult::Valid);
}

void FSDPTests::testProfileBoundComponentValidation()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t nonZeroHash[32] = {
        0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };

    // Appearance: required non-zero model hash and a valid bounded callsign.
    {
        const std::uint8_t callsign[] = {'N', '1', '2', '3', 'A', 'B'};
        std::array<std::uint8_t, MaxStateDataSize> fields{};
        std::size_t offset = 0;
        std::size_t written = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Appearance::ModelContentHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Appearance::Callsign),
            FieldType::Utf8, callsign, sizeof(callsign),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;

        StatePayloadHeader header;
        header.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
        header.componentId = static_cast<std::uint16_t>(ComponentKind::Appearance);
        std::array<std::uint8_t, MaxPayloadSize> payload{};
        std::size_t payloadLength = 0;
        CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::Valid);

        const std::uint8_t invalidCallsign[] = {0xc0, 0x80}; // overlong UTF-8
        std::array<std::uint8_t, MaxStateDataSize> badFields{};
        offset = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Appearance::ModelContentHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            badFields.data(), badFields.size(), written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Appearance::Callsign),
            FieldType::Utf8, invalidCallsign, sizeof(invalidCallsign),
            badFields.data() + offset, badFields.size() - offset, written));
        offset += written;
        CPPUNIT_ASSERT(encodeStatePayload(header, badFields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::InvalidFieldValue);
    }

    // Animation: zero active channels is valid; a count/length mismatch is not.
    {
        const std::uint8_t emptyChannels[] = {0x00, 0x00};
        std::array<std::uint8_t, MaxStateDataSize> fields{};
        std::size_t offset = 0;
        std::size_t written = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Animation::AnimationProfileHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            fields.data(), fields.size(), written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Animation::AnimationChannels),
            FieldType::Bytes, emptyChannels, sizeof(emptyChannels),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;

        StatePayloadHeader header;
        header.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
        header.componentId = static_cast<std::uint16_t>(ComponentKind::Animation);
        std::array<std::uint8_t, MaxPayloadSize> payload{};
        std::size_t payloadLength = 0;
        CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::Valid);

        const std::uint8_t badChannels[] = {0x00, 0x01};
        offset = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Animation::AnimationProfileHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            fields.data(), fields.size(), written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Animation::AnimationChannels),
            FieldType::Bytes, badChannels, sizeof(badChannels),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;
        CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::InvalidFieldValue);
    }

    // Lighting: channels carry finite normalized intensity and linear RGBA.
    {
        const std::uint8_t lightChannels[] = {
            0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
            0x3f, 0x00, 0x00, 0x00, // intensity 0.5
            0x3f, 0x80, 0x00, 0x00, // red 1.0
            0x3f, 0x00, 0x00, 0x00, // green 0.5
            0x3e, 0x80, 0x00, 0x00, // blue 0.25
            0x3f, 0x80, 0x00, 0x00  // alpha 1.0
        };
        std::array<std::uint8_t, MaxStateDataSize> fields{};
        std::size_t offset = 0;
        std::size_t written = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Lighting::LightingProfileHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            fields.data(), fields.size(), written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Lighting::LightChannels),
            FieldType::Bytes, lightChannels, sizeof(lightChannels),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;

        StatePayloadHeader header;
        header.domainId = static_cast<std::uint16_t>(WorldDomain::DynamicScenery);
        header.componentId = static_cast<std::uint16_t>(ComponentKind::Lighting);
        std::array<std::uint8_t, MaxPayloadSize> payload{};
        std::size_t payloadLength = 0;
        CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::Valid);

        auto invalidLights = std::array<std::uint8_t, sizeof(lightChannels)>{};
        std::memcpy(invalidLights.data(), lightChannels, sizeof(lightChannels));
        invalidLights[10] = 0x40; // red becomes 2.0, outside [0,1]
        invalidLights[11] = 0x00;
        invalidLights[12] = 0x00;
        invalidLights[13] = 0x00;
        offset = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Lighting::LightingProfileHash),
            FieldType::Bytes, nonZeroHash, sizeof(nonZeroHash),
            fields.data(), fields.size(), written));
        offset += written;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(schema_fields::Lighting::LightChannels),
            FieldType::Bytes, invalidLights.data(), invalidLights.size(),
            fields.data() + offset, fields.size() - offset, written));
        offset += written;
        CPPUNIT_ASSERT(encodeStatePayload(header, fields.data(), offset,
                                          payload.data(), payload.size(),
                                          payloadLength));
        CPPUNIT_ASSERT(validateComponentSemantic(
            payload.data(), payloadLength, header) ==
            ComponentValidationResult::InvalidFieldValue);
    }

    // Controls: reject zero channel IDs, unsorted/duplicate IDs, and NaN values.
    {
        const std::uint8_t profileId[] = {0x00, 0x00, 0x00, 0x01};
        const auto expectInvalidControls = [&](const std::uint8_t* channels,
                                               std::size_t channelsLength) {
            std::array<std::uint8_t, MaxStateDataSize> fields{};
            std::size_t offset = 0;
            std::size_t written = 0;
            if (!encodeField(
                    static_cast<std::uint16_t>(
                        schema_fields::Controls::ControlProfileId),
                    FieldType::UInt32, profileId, sizeof(profileId),
                    fields.data() + offset, fields.size() - offset, written))
                return false;
            offset += written;
            if (!encodeField(
                    static_cast<std::uint16_t>(
                        schema_fields::Controls::ControlChannels),
                    FieldType::Bytes, channels, channelsLength,
                    fields.data() + offset, fields.size() - offset, written))
                return false;
            offset += written;

            StatePayloadHeader header;
            header.domainId = static_cast<std::uint16_t>(WorldDomain::Aircraft);
            header.componentId =
                static_cast<std::uint16_t>(ComponentKind::Controls);
            std::array<std::uint8_t, MaxPayloadSize> payload{};
            std::size_t payloadLength = 0;
            if (!encodeStatePayload(header, fields.data(), offset,
                                    payload.data(), payload.size(),
                                    payloadLength))
                return false;
            return validateComponentSemantic(
                payload.data(), payloadLength, header) ==
                ComponentValidationResult::InvalidFieldValue;
        };

        const std::uint8_t zeroChannelId[] = {
            0x00, 0x01, 0x00, 0x00, 0x00, 0x00,
            0x3f, 0x00, 0x00, 0x00
        };
        CPPUNIT_ASSERT(expectInvalidControls(
            zeroChannelId, sizeof(zeroChannelId)));

        const std::uint8_t duplicateChannelIds[] = {
            0x00, 0x02,
            0x00, 0x02, 0x00, 0x00, 0x3f, 0x00, 0x00, 0x00,
            0x00, 0x02, 0x00, 0x00, 0x3f, 0x00, 0x00, 0x00
        };
        CPPUNIT_ASSERT(expectInvalidControls(
            duplicateChannelIds, sizeof(duplicateChannelIds)));

        const std::uint8_t nanChannelValue[] = {
            0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
            0x7f, 0xc0, 0x00, 0x00
        };
        CPPUNIT_ASSERT(expectInvalidControls(
            nanChannelValue, sizeof(nanChannelValue)));
    }
}

void FSDPTests::testWorldComponentSemanticValidation()
{
    using namespace flightgear::multiplayer::fsdp;

    const std::uint8_t u16_1[] = {0x00, 0x01};
    const std::uint8_t u16_2[] = {0x00, 0x02};
    const std::uint8_t u16_9[] = {0x00, 0x09};
    const std::uint8_t u16_10[] = {0x00, 0x0a};
    const std::uint8_t u16_0[] = {0x00, 0x00};
    const std::uint8_t u16_3[] = {0x00, 0x03};
    const std::uint8_t u16_5[] = {0x00, 0x05};
    const std::uint8_t u32_1[] = {0x00, 0x00, 0x00, 0x01};
    const std::uint8_t u32_100[] = {0x00, 0x00, 0x00, 0x64};
    const std::uint8_t u64_10[] = {
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0a
    };
    const std::uint8_t u64_20[] = {
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x14
    };
    const std::uint8_t f32_05[] = {0x3f, 0x00, 0x00, 0x00};
    const std::uint8_t f32_1[] = {0x3f, 0x80, 0x00, 0x00};
    const std::uint8_t f32_15[] = {0x3f, 0xc0, 0x00, 0x00};
    const std::uint8_t f32_negative1[] = {0xbf, 0x80, 0x00, 0x00};
    const std::uint8_t f64_0[] = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_01[] = {0x3f, 0xb9, 0x99, 0x99, 0x99, 0x99, 0x99, 0x9a};
    const std::uint8_t f64_001[] = {0x3f, 0x84, 0x7a, 0xe1, 0x47, 0xae, 0x14, 0x7b};
    const std::uint8_t f64_05[] = {0x3f, 0xe0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_1[] = {0x3f, 0xf0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_2[] = {0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_3[] = {0x40, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_10[] = {0x40, 0x24, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_20[] = {0x40, 0x34, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_30[] = {0x40, 0x3e, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_negative10[] = {0xc0, 0x24, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t testContentHash[32] = {
        0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const std::uint8_t f64_1000[] = {0x40, 0x8f, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00};
    const std::uint8_t f64_2000[] = {0x40, 0x9f, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00};

    const auto validate = [&](WorldDomain domain, ComponentKind component,
                              std::initializer_list<TestFieldInput> fields) {
        std::array<std::uint8_t, MaxPayloadSize> payload{};
        std::size_t payloadLength = 0;
        if (!buildTestStatePayload(static_cast<std::uint16_t>(domain),
                                   static_cast<std::uint16_t>(component),
                                   fields, payload, payloadLength))
            return ComponentValidationResult::InvalidPayload;
        StatePayloadHeader decoded;
        return validateComponentSemantic(payload.data(), payloadLength, decoded);
    };

    // Pose: ECEF position and a normalized identity quaternion.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::Pose,
        {{static_cast<std::uint16_t>(schema_fields::Pose::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionY),
          FieldType::Float64, f64_2, sizeof(f64_2)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionZ),
          FieldType::Float64, f64_3, sizeof(f64_3)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionW),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionZ),
          FieldType::Float64, f64_0, sizeof(f64_0)}}) ==
        ComponentValidationResult::Valid);

    // Motion: a complete velocity/angular-rate set; acceleration omitted.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::Motion,
        {{static_cast<std::uint16_t>(schema_fields::Motion::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateZ),
          FieldType::Float64, f64_0, sizeof(f64_0)}}) ==
        ComponentValidationResult::Valid);

    // Weather: a spherical volume whose altitude span equals its diameter.
    CPPUNIT_ASSERT(validate(
        WorldDomain::WeatherAtmosphere, ComponentKind::WeatherField,
        {{static_cast<std::uint16_t>(schema_fields::WeatherVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::BaseAltitudeM),
          FieldType::Float64, f64_negative10, sizeof(f64_negative10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::TopAltitudeM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RadiusM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)}}) ==
        ComponentValidationResult::Valid);

    // Cloud: valid layer bounds, coverage, type, and validity.
    CPPUNIT_ASSERT(validate(
        WorldDomain::WeatherAtmosphere, ComponentKind::CloudLayer,
        {{static_cast<std::uint16_t>(schema_fields::CloudLayer::BaseAltitudeM),
          FieldType::Float64, f64_1000, sizeof(f64_1000)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::TopAltitudeM),
          FieldType::Float64, f64_2000, sizeof(f64_2000)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::CoverageFraction),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::CloudType),
          FieldType::UInt16, u16_9, sizeof(u16_9)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::WeatherVolumeEntityId),
          FieldType::UInt32, u32_1, sizeof(u32_1)}}) ==
        ComponentValidationResult::Valid);

    // Celestial: exactly one complete equatorial direction pair.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Celestial, ComponentKind::EphemerisOverride,
        {{static_cast<std::uint16_t>(schema_fields::CelestialOverride::BodyId),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::RightAscensionRad),
          FieldType::Float64, f64_05, sizeof(f64_05)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::DeclinationRad),
          FieldType::Float64, f64_01, sizeof(f64_01)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::AngularRadiusRad),
          FieldType::Float64, f64_001, sizeof(f64_001)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::ValidAtUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)}}) ==
        ComponentValidationResult::Valid);

    // Effect: a bounded ECEF ellipsoid, rendered locally by the receiver.
    CPPUNIT_ASSERT(validate(
        WorldDomain::TransientPhenomenon, ComponentKind::EffectVolume,
        {{static_cast<std::uint16_t>(schema_fields::EffectVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterX),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterY),
          FieldType::Float64, f64_2, sizeof(f64_2)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterZ),
          FieldType::Float64, f64_3, sizeof(f64_3)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentX),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentY),
          FieldType::Float64, f64_20, sizeof(f64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentZ),
          FieldType::Float64, f64_30, sizeof(f64_30)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::Intensity),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::StartUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId),
          FieldType::UInt16, u16_1, sizeof(u16_1)}}) ==
        ComponentValidationResult::Valid);

    // Deck operations: model-specific masks remain opaque until profile load.
    CPPUNIT_ASSERT(validate(
        WorldDomain::ShipOrCarrier, ComponentKind::DeckOperations,
        {{static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckState),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckProfileHash),
          FieldType::Bytes, testContentHash, sizeof(testContentHash)}}) ==
        ComponentValidationResult::Valid);

    // Surface: a bounded wave/current snapshot interval.
    CPPUNIT_ASSERT(validate(
        WorldDomain::OceanSurface, ComponentKind::SurfaceField,
        {{static_cast<std::uint16_t>(schema_fields::SurfaceField::WaveHeightM),
          FieldType::Float32, f32_1, sizeof(f32_1)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::WavePeriodS),
          FieldType::Float32, f32_1, sizeof(f32_1)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentEastM),
          FieldType::Float32, f32_1, sizeof(f32_1)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentNorthM),
          FieldType::Float32, f32_1, sizeof(f32_1)}}) ==
        ComponentValidationResult::Valid);

    // Reject representative semantic violations in each environmental schema.
    CPPUNIT_ASSERT(validate(
        WorldDomain::WeatherAtmosphere, ComponentKind::WeatherField,
        {{static_cast<std::uint16_t>(schema_fields::WeatherVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::BaseAltitudeM),
          FieldType::Float64, f64_negative10, sizeof(f64_negative10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::TopAltitudeM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RadiusM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RelativeHumidity),
          FieldType::Float32, f32_15, sizeof(f32_15)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    CPPUNIT_ASSERT(validate(
        WorldDomain::WeatherAtmosphere, ComponentKind::CloudLayer,
        {{static_cast<std::uint16_t>(schema_fields::CloudLayer::BaseAltitudeM),
          FieldType::Float64, f64_1000, sizeof(f64_1000)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::TopAltitudeM),
          FieldType::Float64, f64_2000, sizeof(f64_2000)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::CoverageFraction),
          FieldType::Float32, f32_15, sizeof(f32_15)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::CloudType),
          FieldType::UInt16, u16_9, sizeof(u16_9)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::CloudLayer::WeatherVolumeEntityId),
          FieldType::UInt32, u32_1, sizeof(u32_1)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    CPPUNIT_ASSERT(validate(
        WorldDomain::Celestial, ComponentKind::EphemerisOverride,
        {{static_cast<std::uint16_t>(schema_fields::CelestialOverride::BodyId),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::RightAscensionRad),
          FieldType::Float64, f64_05, sizeof(f64_05)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::AngularRadiusRad),
          FieldType::Float64, f64_001, sizeof(f64_001)},
         {static_cast<std::uint16_t>(schema_fields::CelestialOverride::ValidAtUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    CPPUNIT_ASSERT(validate(
        WorldDomain::TransientPhenomenon, ComponentKind::EffectVolume,
        {{static_cast<std::uint16_t>(schema_fields::EffectVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterX),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterY),
          FieldType::Float64, f64_2, sizeof(f64_2)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterZ),
          FieldType::Float64, f64_3, sizeof(f64_3)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentY),
          FieldType::Float64, f64_20, sizeof(f64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentZ),
          FieldType::Float64, f64_30, sizeof(f64_30)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::Intensity),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::StartUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId),
          FieldType::UInt16, u16_1, sizeof(u16_1)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    CPPUNIT_ASSERT(validate(
        WorldDomain::ShipOrCarrier, ComponentKind::DeckOperations,
        {{static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckState),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckRelativeWindMps),
          FieldType::Float32, f32_negative1, sizeof(f32_negative1)},
         {static_cast<std::uint16_t>(schema_fields::DeckOperations::DeckProfileHash),
          FieldType::Bytes, testContentHash, sizeof(testContentHash)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    CPPUNIT_ASSERT(validate(
        WorldDomain::OceanSurface, ComponentKind::SurfaceField,
        {{static_cast<std::uint16_t>(schema_fields::SurfaceField::WaveHeightM),
          FieldType::Float32, f32_negative1, sizeof(f32_negative1)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentEastM),
          FieldType::Float32, f32_1, sizeof(f32_1)},
         {static_cast<std::uint16_t>(schema_fields::SurfaceField::ExtentNorthM),
          FieldType::Float32, f32_1, sizeof(f32_1)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    // Extension-defined effects require an authorized EffectProfile hash.
    CPPUNIT_ASSERT(validate(
        WorldDomain::TransientPhenomenon, ComponentKind::EffectVolume,
        {{static_cast<std::uint16_t>(schema_fields::EffectVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterX),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterY),
          FieldType::Float64, f64_2, sizeof(f64_2)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterZ),
          FieldType::Float64, f64_3, sizeof(f64_3)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentX),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentY),
          FieldType::Float64, f64_20, sizeof(f64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExtentZ),
          FieldType::Float64, f64_30, sizeof(f64_30)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::Intensity),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::StartUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId),
          FieldType::UInt16, u16_10, sizeof(u16_10)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    // Pose geodetic coordinates outside the WGS-84 latitude range are invalid.
    const std::uint8_t latitude91[] = {
        0x40, 0x56, 0xc0, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::Pose,
        {{static_cast<std::uint16_t>(schema_fields::Pose::CoordinateFrame),
          FieldType::UInt16, u16_2, sizeof(u16_2)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
          FieldType::Float64, latitude91, sizeof(latitude91)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionW),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionZ),
          FieldType::Float64, f64_0, sizeof(f64_0)}}) ==
        ComponentValidationResult::InvalidFieldValue);

    // Motion acceleration is optional but must be supplied as a complete vector.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::Motion,
        {{static_cast<std::uint16_t>(schema_fields::Motion::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::VelocityZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AngularRateZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Motion::AccelerationX),
          FieldType::Float64, f64_0, sizeof(f64_0)}}) ==
        ComponentValidationResult::InvalidFieldValue);
    // NED and entity-local coordinates require a stable non-zero frame anchor.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::Pose,
        {{static_cast<std::uint16_t>(schema_fields::Pose::CoordinateFrame),
          FieldType::UInt16, u16_3, sizeof(u16_3)},
         {static_cast<std::uint16_t>(schema_fields::Pose::ReferenceEntity),
          FieldType::UInt32, u32_1, sizeof(u32_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::PositionZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionW),
          FieldType::Float64, f64_1, sizeof(f64_1)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::Pose::QuaternionZ),
          FieldType::Float64, f64_0, sizeof(f64_0)}}) ==
        ComponentValidationResult::Valid);

    // Polyline effect: two ECEF points and a Contrail effect kind.
    const std::uint8_t twoPointPolyline[] = {
        0x00, 0x02,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x3f, 0xf0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x40, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
    };
    const auto polylineResult = validate(
        WorldDomain::TransientPhenomenon, ComponentKind::EffectVolume,
        {{static_cast<std::uint16_t>(schema_fields::EffectVolume::Geometry),
          FieldType::UInt16, u16_5, sizeof(u16_5)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CoordinateFrame),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterX),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterY),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::CenterZ),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::Intensity),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::StartUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::EffectTypeId),
          FieldType::UInt16, u16_3, sizeof(u16_3)},
         {static_cast<std::uint16_t>(schema_fields::EffectVolume::PolylinePoints),
          FieldType::Bytes, twoPointPolyline, sizeof(twoPointPolyline)}});
    CPPUNIT_ASSERT_EQUAL(static_cast<int>(ComponentValidationResult::Valid),
                         static_cast<int>(polylineResult));

    // A deterministic insect/bird population is replicated as one bounded volume.
    CPPUNIT_ASSERT(validate(
        WorldDomain::AmbientLife, ComponentKind::PopulationField,
        {{static_cast<std::uint16_t>(schema_fields::PopulationField::SpeciesProfileHash),
          FieldType::Bytes, testContentHash, sizeof(testContentHash)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::Count),
          FieldType::UInt32, u32_100, sizeof(u32_100)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::DistributionGeometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::BaseAltitudeM),
          FieldType::Float64, f64_negative10, sizeof(f64_negative10)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::TopAltitudeM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::RadiusM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::DensityPerKm3),
          FieldType::Float32, f32_05, sizeof(f32_05)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::DeterministicSeed),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::PopulationField::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)}}) ==
        ComponentValidationResult::Valid);

    // Ambient-life behavior state is bound to a signed/authorized profile hash.
    CPPUNIT_ASSERT(validate(
        WorldDomain::AmbientLife, ComponentKind::Behavior,
        {{static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorProfileHash),
          FieldType::Bytes, testContentHash, sizeof(testContentHash)},
         {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorStateId),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::Behavior::GroupId),
          FieldType::UInt32, u32_1, sizeof(u32_1)},
         {static_cast<std::uint16_t>(schema_fields::Behavior::BehaviorFlags),
          FieldType::UInt16, u16_0, sizeof(u16_0)},
         {static_cast<std::uint16_t>(schema_fields::Behavior::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::Behavior::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)}}) ==
        ComponentValidationResult::Valid);

    // Weather cannot be sent as an aircraft component: pair authorization is explicit.
    CPPUNIT_ASSERT(validate(
        WorldDomain::Aircraft, ComponentKind::WeatherField,
        {{static_cast<std::uint16_t>(schema_fields::WeatherVolume::Geometry),
          FieldType::UInt16, u16_1, sizeof(u16_1)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLatitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::CenterLongitude),
          FieldType::Float64, f64_0, sizeof(f64_0)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::BaseAltitudeM),
          FieldType::Float64, f64_negative10, sizeof(f64_negative10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::TopAltitudeM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::RadiusM),
          FieldType::Float64, f64_10, sizeof(f64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ValidFromUsec),
          FieldType::UInt64, u64_10, sizeof(u64_10)},
         {static_cast<std::uint16_t>(schema_fields::WeatherVolume::ExpiresAtUsec),
          FieldType::UInt64, u64_20, sizeof(u64_20)}}) ==
        ComponentValidationResult::UnsupportedComponent);

}

void FSDPTests::testControlFrameCodec()
{
    using namespace flightgear::multiplayer::fsdp;
    using namespace flightgear::multiplayer::fsdp::control;

    const std::uint8_t value[] = {0x00, 0x01};
    std::array<std::uint8_t, 32> body{};
    std::size_t bodyLength = 0;
    CPPUNIT_ASSERT(encodeField(1, FieldType::UInt16, value, sizeof(value),
                               body.data(), body.size(), bodyLength));
    CPPUNIT_ASSERT_EQUAL(static_cast<std::size_t>(10), bodyLength);

    const std::uint8_t expected[] = {
        0x46, 0x47, 0x53, 0x43, 0x00, 0x01, 0x00, 0x01,
        0x00, 0x00, 0x00, 0x0a, 0x00, 0x00, 0x00, 0x01,
        0x00, 0x01, 0x02, 0x00, 0x00, 0x02, 0x00, 0x00,
        0x00, 0x01
    };
    FrameHeader sent;
    sent.messageType = MessageType::ClientHello;
    sent.requestId = 1;

    std::array<std::uint8_t, sizeof(expected)> wire{};
    std::size_t written = 0;
    CPPUNIT_ASSERT(encodeFrame(sent, body.data(), bodyLength,
                               wire.data(), wire.size(), written));
    CPPUNIT_ASSERT_EQUAL(sizeof(expected), written);
    CPPUNIT_ASSERT(std::memcmp(wire.data(), expected, sizeof(expected)) == 0);

    FrameHeader received;
    const std::uint8_t* decodedBody = nullptr;
    CPPUNIT_ASSERT(decodeFrame(wire.data(), written, received, decodedBody)
                   == FrameResult::Ok);
    CPPUNIT_ASSERT(received.messageType == sent.messageType);
    CPPUNIT_ASSERT_EQUAL(sent.requestId, received.requestId);
    CPPUNIT_ASSERT_EQUAL(static_cast<std::uint32_t>(bodyLength),
                         received.bodyLength);
    CPPUNIT_ASSERT(std::memcmp(decodedBody, body.data(), bodyLength) == 0);

    // Duplicate field identifiers are invalid in a control-message body.
    std::array<std::uint8_t, 20> duplicateBody{};
    std::memcpy(duplicateBody.data(), body.data(), bodyLength);
    std::memcpy(duplicateBody.data() + bodyLength, body.data(), bodyLength);
    CPPUNIT_ASSERT(!encodeFrame(sent, duplicateBody.data(),
                                duplicateBody.size(), wire.data(),
                                wire.size(), written));

    std::array<std::uint8_t, ControlHeaderSize + 20> duplicateFrame{};
    std::memcpy(duplicateFrame.data(), wire.data(), ControlHeaderSize);
    std::memcpy(duplicateFrame.data() + ControlHeaderSize,
                duplicateBody.data(), duplicateBody.size());
    duplicateFrame[8] = 0;
    duplicateFrame[9] = 0;
    duplicateFrame[10] = 0;
    duplicateFrame[11] = 20;
    CPPUNIT_ASSERT(decodeFrame(duplicateFrame.data(), duplicateFrame.size(),
                               received, decodedBody) ==
                   FrameResult::DuplicateFieldId);

    std::array<std::uint8_t, MaxControlFieldCount + 1> tooManyIds{};
    std::array<std::uint8_t, (MaxControlFieldCount + 1) * FieldHeaderSize>
        tooManyBody{};
    std::size_t tooManyLength = 0;
    for (std::size_t i = 0; i < tooManyIds.size(); ++i) {
        std::size_t fieldLength = 0;
        CPPUNIT_ASSERT(encodeField(
            static_cast<std::uint16_t>(i + 1), FieldType::Bytes, nullptr, 0,
            tooManyBody.data() + tooManyLength,
            tooManyBody.size() - tooManyLength, fieldLength));
        tooManyLength += fieldLength;
    }
    CPPUNIT_ASSERT_EQUAL(tooManyBody.size(), tooManyLength);
    CPPUNIT_ASSERT(!encodeFrame(sent, tooManyBody.data(), tooManyLength,
                                wire.data(), wire.size(), written));

    std::array<std::uint8_t,
               ControlHeaderSize + (MaxControlFieldCount + 1) * FieldHeaderSize>
        tooManyFrame{};
    std::memcpy(tooManyFrame.data(), wire.data(), ControlHeaderSize);
    std::memcpy(tooManyFrame.data() + ControlHeaderSize,
                tooManyBody.data(), tooManyLength);
    tooManyFrame[8] = 0;
    tooManyFrame[9] = 0;
    tooManyFrame[10] = static_cast<std::uint8_t>(tooManyLength >> 8);
    tooManyFrame[11] = static_cast<std::uint8_t>(tooManyLength);
    CPPUNIT_ASSERT(decodeFrame(tooManyFrame.data(), tooManyFrame.size(),
                               received, decodedBody) ==
                   FrameResult::TooManyFields);

    std::array<std::uint8_t, sizeof(expected)> corrupted{};
    std::memcpy(corrupted.data(), expected, sizeof(expected));
    corrupted[6] = 0x00;
    corrupted[7] = 0x00; // message type zero is invalid
    CPPUNIT_ASSERT(decodeFrame(corrupted.data(), corrupted.size(),
                               received, decodedBody) ==
                   FrameResult::InvalidMessageType);
}

void FSDPTests::testContentStreamHeaderCodec()
{
    using namespace flightgear::multiplayer::fsdp::control;

    ContentStreamHeader sent;
    sent.objectHash[0] = 0x01;
    sent.byteLength = 3;
    sent.contentType = 5;   // ModelGeometry
    sent.formatId = 3;      // GLB-safe
    sent.formatVersion = 2;

    const std::uint8_t expected[] = {
        0x46, 0x47, 0x43, 0x54, 0x00, 0x01, 0x00, 0x00,
        0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03,
        0x00, 0x05, 0x00, 0x03, 0x00, 0x02, 0x00, 0x00
    };

    std::array<std::uint8_t, ContentStreamHeaderSize> wire{};
    CPPUNIT_ASSERT(encodeContentStreamHeader(sent, wire.data(), wire.size()));
    CPPUNIT_ASSERT(std::memcmp(wire.data(), expected, sizeof(expected)) == 0);

    ContentStreamHeader received;
    CPPUNIT_ASSERT(decodeContentStreamHeader(wire.data(), wire.size(), received)
                   == ContentHeaderResult::Ok);
    CPPUNIT_ASSERT(received.objectHash == sent.objectHash);
    CPPUNIT_ASSERT_EQUAL(sent.byteLength, received.byteLength);
    CPPUNIT_ASSERT_EQUAL(sent.contentType, received.contentType);
    CPPUNIT_ASSERT_EQUAL(sent.formatId, received.formatId);
    CPPUNIT_ASSERT_EQUAL(sent.formatVersion, received.formatVersion);

    ContentStreamHeader invalid = sent;
    invalid.objectHash.fill(0);
    CPPUNIT_ASSERT(!encodeContentStreamHeader(
        invalid, wire.data(), wire.size()));

    wire[6] = 0x00;
    wire[7] = 0x01;
    CPPUNIT_ASSERT(decodeContentStreamHeader(
        wire.data(), wire.size(), received) ==
        ContentHeaderResult::ReservedBitsSet);
}
