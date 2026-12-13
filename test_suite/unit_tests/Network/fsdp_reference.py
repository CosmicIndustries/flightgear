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
