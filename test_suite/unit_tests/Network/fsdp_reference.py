"""Minimal, dependency-free Python reference codec for FSDP v1.

This module implements the stable packet/state/TLV wire framing only.
It intentionally does not implement authentication, QUIC, content transfer,
schema-specific authorization, or FlightGear property-tree integration.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
import struct
from typing import Iterable, Sequence

MAGIC = b"FGSD"
VERSION = 1
HEADER_SIZE = 32
MAX_DATAGRAM_SIZE = 1200
MAX_PAYLOAD_SIZE = MAX_DATAGRAM_SIZE - HEADER_SIZE
STATE_PREFIX_SIZE = 8
MAX_STATE_DATA_SIZE = MAX_PAYLOAD_SIZE - STATE_PREFIX_SIZE
CONTROL_MAGIC = b"FGSC"
CONTROL_VERSION = 1
CONTROL_HEADER_SIZE = 16
MAX_CONTROL_BODY_SIZE = 65536
MAX_CONTROL_FIELD_COUNT = 256
CONTENT_MAGIC = b"FGCT"
CONTENT_STREAM_VERSION = 1
CONTENT_STREAM_HEADER_SIZE = 56


class FSDPError(ValueError):
    """Raised when data cannot be represented as a conforming FSDP v1 value."""


class PacketType(IntEnum):
    STATE = 1
    ENTITY_LIFECYCLE_RESERVED = 2
    CONTROL_RESERVED = 3


class FieldType(IntEnum):
    UINT8 = 1
    UINT16 = 2
    UINT32 = 3
    UINT64 = 4
    INT32 = 5
    INT64 = 6
    FLOAT32 = 7
    FLOAT64 = 8
    BYTES = 9
    UTF8 = 10


_FIXED_LENGTHS = {
    FieldType.UINT8: 1,
    FieldType.UINT16: 2,
    FieldType.UINT32: 4,
    FieldType.UINT64: 8,
    FieldType.INT32: 4,
    FieldType.INT64: 8,
    FieldType.FLOAT32: 4,
    FieldType.FLOAT64: 8,
}


@dataclass(frozen=True)
class PacketHeader:
    packet_type: PacketType
    source_id: int
    entity_id: int
    sequence: int
    simulation_time_usec: int
    flags: int = 0


@dataclass(frozen=True)
class StatePayloadHeader:
    domain_id: int
    schema_version: int
    component_id: int
    flags: int = 0


@dataclass(frozen=True)
class Field:
    field_id: int
    field_type: FieldType
    value: bytes

@dataclass(frozen=True)
class ContentStreamHeader:
    object_hash: bytes
    byte_length: int
    content_type: int
    format_id: int
    format_version: int



def _uint(value: int, bits: int, label: str) -> int:
    if not isinstance(value, int) or not 0 <= value < (1 << bits):
        raise FSDPError(f"{label} must be an unsigned {bits}-bit integer")
    return value


def _pack_uint(value: int, bits: int) -> bytes:
    return value.to_bytes(bits // 8, "big", signed=False)


def encode_uint8(value: int) -> bytes:
    return _pack_uint(_uint(value, 8, "value"), 8)


def encode_uint16(value: int) -> bytes:
    return _pack_uint(_uint(value, 16, "value"), 16)


def encode_uint32(value: int) -> bytes:
    return _pack_uint(_uint(value, 32, "value"), 32)


def encode_uint64(value: int) -> bytes:
    return _pack_uint(_uint(value, 64, "value"), 64)


def encode_int32(value: int) -> bytes:
    if not isinstance(value, int) or not -(1 << 31) <= value < (1 << 31):
        raise FSDPError("value must be a signed 32-bit integer")
    return struct.pack(">i", value)


def encode_int64(value: int) -> bytes:
    if not isinstance(value, int) or not -(1 << 63) <= value < (1 << 63):
        raise FSDPError("value must be a signed 64-bit integer")
    return struct.pack(">q", value)


def encode_float32(value: float) -> bytes:
    return struct.pack(">f", value)


def encode_float64(value: float) -> bytes:
    return struct.pack(">d", value)


def encode_utf8(value: str) -> bytes:
    if not isinstance(value, str):
        raise FSDPError("UTF-8 value must be str")
    return value.encode("utf-8", errors="strict")


def encode_field(field_id: int, field_type: FieldType, value: bytes) -> bytes:
    """Encode one 8-byte TLV header followed by its value bytes."""
    _uint(field_id, 16, "field_id")
    if field_id == 0:
        raise FSDPError("field_id zero is reserved")
    try:
        kind = FieldType(field_type)
    except ValueError as exc:
        raise FSDPError("unknown field type") from exc
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise FSDPError("field value must be bytes-like")
    raw = bytes(value)
    if len(raw) > 0xFFFF:
        raise FSDPError("field value exceeds UInt16 length")
    fixed = _FIXED_LENGTHS.get(kind)
    if fixed is not None and len(raw) != fixed:
        raise FSDPError(f"{kind.name} requires exactly {fixed} bytes")
    if kind == FieldType.UTF8:
        raw.decode("utf-8", errors="strict")
    return struct.pack(">HBBHH", field_id, int(kind), 0, len(raw), 0) + raw


def encode_fields(fields: Iterable[Field]) -> bytes:
    """Encode a sequence of unique TLVs. Field order is preserved."""
    output = bytearray()
    seen: set[int] = set()
    for field in fields:
        if field.field_id in seen:
            raise FSDPError(f"duplicate field ID {field.field_id}")
        seen.add(field.field_id)
        output.extend(encode_field(field.field_id, field.field_type, field.value))
    return bytes(output)


def decode_fields(data: bytes, *, reject_duplicates: bool = True) -> list[Field]:
    """Decode all TLVs; reject truncation, unknown types, and reserved bits."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise FSDPError("field stream must be bytes-like")
    raw = bytes(data)
    offset = 0
    seen: set[int] = set()
    fields: list[Field] = []
    while offset < len(raw):
        if len(raw) - offset < 8:
            raise FSDPError("truncated TLV header")
        field_id, type_code, flags, value_length, reserved = struct.unpack_from(
            ">HBBHH", raw, offset
        )
        offset += 8
        if field_id == 0:
            raise FSDPError("field_id zero is reserved")
        if flags != 0 or reserved != 0:
            raise FSDPError("TLV reserved bits must be zero")
        try:
            kind = FieldType(type_code)
        except ValueError as exc:
            raise FSDPError(f"unknown field type {type_code}") from exc
        fixed = _FIXED_LENGTHS.get(kind)
        if fixed is not None and value_length != fixed:
            raise FSDPError(f"{kind.name} has incorrect fixed-width length")
        if value_length > len(raw) - offset:
            raise FSDPError("TLV value overruns field stream")
        if reject_duplicates and field_id in seen:
            raise FSDPError(f"duplicate field ID {field_id}")
        seen.add(field_id)
        value = raw[offset:offset + value_length]
        if kind == FieldType.UTF8:
            value.decode("utf-8", errors="strict")
        fields.append(Field(field_id, kind, value))
        offset += value_length
    return fields


def encode_state_payload(header: StatePayloadHeader, fields: Iterable[Field]) -> bytes:
    if header.domain_id == 0 or header.schema_version == 0 or header.component_id == 0:
        raise FSDPError("domain, schema, and component IDs must be non-zero")
    if header.flags != 0:
        raise FSDPError("StatePayload flags are reserved and must be zero")
    body = encode_fields(fields)
    if not body:
        raise FSDPError("StatePayload must contain at least one TLV field")
    if len(body) > MAX_STATE_DATA_SIZE:
        raise FSDPError("StatePayload schema data exceeds v1 size limit")
    return struct.pack(">HHHH", header.domain_id, header.schema_version,
                       header.component_id, 0) + body


def decode_state_payload(data: bytes) -> tuple[StatePayloadHeader, list[Field]]:
    raw = bytes(data)
    if not STATE_PREFIX_SIZE <= len(raw) <= MAX_PAYLOAD_SIZE:
        raise FSDPError("StatePayload length outside v1 bounds")
    domain, schema, component, flags = struct.unpack_from(">HHHH", raw, 0)
    if domain == 0 or schema == 0 or component == 0 or flags != 0:
        raise FSDPError("invalid StatePayload prefix")
    fields = decode_fields(raw[STATE_PREFIX_SIZE:])
    if not fields:
        raise FSDPError("StatePayload must contain at least one TLV field")
    return StatePayloadHeader(domain, schema, component, flags), fields


def encode_packet(header: PacketHeader, payload: bytes) -> bytes:
    try:
        packet_type = PacketType(header.packet_type)
    except ValueError as exc:
        raise FSDPError("unknown packet type") from exc
    values = (
        _uint(header.source_id, 32, "source_id"),
        _uint(header.entity_id, 32, "entity_id"),
        _uint(header.sequence, 32, "sequence"),
        _uint(header.simulation_time_usec, 64, "simulation_time_usec"),
    )
    source_id, entity_id, sequence, timestamp = values
    if source_id == 0:
        raise FSDPError("source_id zero is reserved")
    if header.flags != 0:
        raise FSDPError("packet flags are reserved and must be zero")
    body = bytes(payload)
    if len(body) > MAX_PAYLOAD_SIZE:
        raise FSDPError("FSDP payload exceeds v1 datagram limit")
    fixed = struct.pack(">4sBBHIIIQHH", MAGIC, VERSION, int(packet_type),
                        0, source_id, entity_id, sequence, timestamp,
                        len(body), 0)
    return fixed + body


def decode_packet(datagram: bytes) -> tuple[PacketHeader, bytes]:
    raw = bytes(datagram)
    if len(raw) < HEADER_SIZE:
        raise FSDPError("datagram shorter than 32-byte header")
    if len(raw) > MAX_DATAGRAM_SIZE:
        raise FSDPError("datagram exceeds 1200-byte FSDP limit")
    (magic, version, packet_type, flags, source_id, entity_id, sequence,
     timestamp, payload_length, reserved) = struct.unpack_from(
        ">4sBBHIIIQHH", raw, 0
    )
    if magic != MAGIC:
        raise FSDPError("bad FSDP magic")
    if version != VERSION:
        raise FSDPError(f"unsupported FSDP version {version}")
    try:
        kind = PacketType(packet_type)
    except ValueError as exc:
        raise FSDPError(f"invalid packet type {packet_type}") from exc
    if source_id == 0:
        raise FSDPError("source_id zero is reserved")
    if flags != 0 or reserved != 0:
        raise FSDPError("packet reserved bits must be zero")
    if len(raw) != HEADER_SIZE + payload_length:
        raise FSDPError("packet payload length mismatch")
    return PacketHeader(kind, source_id, entity_id, sequence, timestamp, flags), raw[HEADER_SIZE:]


def is_sequence_newer(candidate: int, current: int) -> bool:
    """RFC-1982-style serial comparison for the FSDP UInt32 sequence field."""
    candidate = _uint(candidate, 32, "candidate")
    current = _uint(current, 32, "current")
    delta = (candidate - current) & 0xFFFFFFFF
    return delta != 0 and delta < 0x80000000


class SequenceWindow:
    """Single-stream freshness window; reset it at authenticated stream teardown."""

    def __init__(self) -> None:
        self.latest: int | None = None

    def accept(self, candidate: int) -> bool:
        candidate = _uint(candidate, 32, "candidate")
        if self.latest is None or is_sequence_newer(candidate, self.latest):
            self.latest = candidate
            return True
        return False

    def reset(self) -> None:
        self.latest = None


def encode_control_frame(message_type: int, request_id: int, body: bytes) -> bytes:
    """Encode the 16-byte FGSC header and a structurally valid TLV body."""
    message_type = _uint(message_type, 16, "message_type")
    request_id = _uint(request_id, 32, "request_id")
    raw = bytes(body)
    if not 1 <= message_type <= 22:
        raise FSDPError("unknown control message type")
    if not raw or len(raw) > MAX_CONTROL_BODY_SIZE:
        raise FSDPError("control body length outside v1 bounds")
    fields = decode_fields(raw)
    if not 1 <= len(fields) <= MAX_CONTROL_FIELD_COUNT:
        raise FSDPError("control field count outside v1 bounds")
    return struct.pack(">4sHHII", CONTROL_MAGIC, CONTROL_VERSION,
                       message_type, len(raw), request_id) + raw


def decode_control_frame(frame: bytes) -> tuple[int, int, bytes]:
    """Decode FGSC framing and return message type, request ID, and TLV body."""
    raw = bytes(frame)
    if len(raw) < CONTROL_HEADER_SIZE:
        raise FSDPError("control frame shorter than 16-byte header")
    magic, version, message_type, body_length, request_id = struct.unpack_from(
        ">4sHHII", raw, 0
    )
    if magic != CONTROL_MAGIC:
        raise FSDPError("bad control-frame magic")
    if version != CONTROL_VERSION:
        raise FSDPError("unsupported control-frame version")
    if not 1 <= message_type <= 22:
        raise FSDPError("unknown control message type")
    if body_length == 0 or body_length > MAX_CONTROL_BODY_SIZE:
        raise FSDPError("control body length outside v1 bounds")
    if len(raw) != CONTROL_HEADER_SIZE + body_length:
        raise FSDPError("control-frame body length mismatch")
    body = raw[CONTROL_HEADER_SIZE:]
    fields = decode_fields(body)
    if len(fields) > MAX_CONTROL_FIELD_COUNT:
        raise FSDPError("control field count exceeds v1 bound")
    return message_type, request_id, body


def encode_content_stream_header(header: ContentStreamHeader) -> bytes:
    """Encode the fixed 56-byte FGCT immutable-content stream header."""
    object_hash = bytes(header.object_hash)
    if len(object_hash) != 32 or not any(object_hash):
        raise FSDPError("content object hash must be 32 non-zero bytes")
    byte_length = _uint(header.byte_length, 64, "byte_length")
    content_type = _uint(header.content_type, 16, "content_type")
    format_id = _uint(header.format_id, 16, "format_id")
    format_version = _uint(header.format_version, 16, "format_version")
    if byte_length == 0 or content_type == 0 or format_id == 0 or format_version == 0:
        raise FSDPError("content header length/type/format fields must be non-zero")
    return struct.pack(">4sHH32sQHHHH", CONTENT_MAGIC, CONTENT_STREAM_VERSION,
                       0, object_hash, byte_length, content_type,
                       format_id, format_version, 0)


def decode_content_stream_header(data: bytes) -> ContentStreamHeader:
    """Decode the 56-byte FGCT prefix; trailing bytes are content stream data."""
    raw = bytes(data)
    if len(raw) < CONTENT_STREAM_HEADER_SIZE:
        raise FSDPError("content stream shorter than 56-byte header")
    (magic, version, flags, object_hash, byte_length, content_type,
     format_id, format_version, reserved) = struct.unpack_from(
        ">4sHH32sQHHHH", raw, 0
    )
    if magic != CONTENT_MAGIC:
        raise FSDPError("bad content-stream magic")
    if version != CONTENT_STREAM_VERSION:
        raise FSDPError("unsupported content-stream version")
    if flags != 0 or reserved != 0:
        raise FSDPError("content-stream reserved bits must be zero")
    header = ContentStreamHeader(object_hash, byte_length, content_type,
                                 format_id, format_version)
    encode_content_stream_header(header)
    return header
