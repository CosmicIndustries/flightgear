#!/usr/bin/env python3
"""Validate the published FSDP StatePayload interoperability fixture bundle."""

from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

FIXTURE_SET = "FSDP-STATE-PAYLOADS-v1"
STATE_HEADER_SIZE = 8
MAX_PACKET_SIZE = 1200
OUTER_HEADER_SIZE = 32

# FSDP FieldType code -> fixed byte width (None means variable width).
FIXED_WIDTHS: dict[int, int | None] = {
    1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8,
    7: 4, 8: 8, 9: None, 10: None,
}
FLOAT_FORMATS = {7: ">f", 8: ">d"}
EXPECTED_COMPONENT_IDS = set(range(1, 13)) | {14, 15}
ALLOWED_PAIRS = {
    1: {1, 2, 3, 4, 5, 6, 14},
    2: {1, 2, 3, 4, 5, 6, 14},
    3: {1, 2, 3, 4, 5, 6, 11, 14},
    4: {1, 2, 3, 4, 5, 6, 14},
    5: {1, 2, 3, 4, 5, 6, 14},
    6: {7, 12},
    7: {8},
    8: {9},
    9: {10},
    12: {1, 2, 3, 4, 5, 6, 14, 15},
}


class FixtureError(ValueError):
    """Raised when a conformance fixture is malformed."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise FixtureError(message)


def validate_vector(vector: dict[str, Any], index: int) -> tuple[int, int]:
    label = f"vectors[{index}]"
    require(isinstance(vector, dict), f"{label}: expected object")

    name = vector.get("name")
    require(isinstance(name, str) and name, f"{label}: invalid name")

    domain = vector.get("domainId")
    component = vector.get("componentId")
    schema = vector.get("schemaVersion")
    require(isinstance(domain, int) and 1 <= domain <= 12,
            f"{label}: invalid domainId")
    require(isinstance(component, int) and component in EXPECTED_COMPONENT_IDS,
            f"{label}: invalid componentId")
    require(schema == 1, f"{label}: schemaVersion must be 1")
    require(component in ALLOWED_PAIRS.get(domain, set()),
            f"{label}: domain/component pair {domain}/{component} is not registered")

    hex_text = vector.get("payloadHex")
    require(isinstance(hex_text, str), f"{label}: payloadHex must be a string")
    try:
        payload = bytes.fromhex(hex_text)
    except ValueError as exc:
        raise FixtureError(f"{label}: invalid hexadecimal payload: {exc}") from exc

    require(len(payload) == vector.get("payloadLength"),
            f"{label}: payloadLength does not match decoded byte count")
    require(STATE_HEADER_SIZE <= len(payload) <= MAX_PACKET_SIZE - OUTER_HEADER_SIZE,
            f"{label}: StatePayload length outside FSDP v1 bounds")
    require(int.from_bytes(payload[0:2], "big") == domain,
            f"{label}: domain prefix disagrees with domainId")
    require(int.from_bytes(payload[2:4], "big") == schema,
            f"{label}: schema prefix disagrees with schemaVersion")
    require(int.from_bytes(payload[4:6], "big") == component,
            f"{label}: component prefix disagrees with componentId")
    require(payload[6:8] == b"\\x00\\x00",
            f"{label}: StatePayload reserved flags must be zero")

    fields = vector.get("fields")
    require(isinstance(fields, list), f"{label}: fields must be an array")
    offset = STATE_HEADER_SIZE
    actual_ids: list[int] = []
    previous_id = 0

    while offset < len(payload):
        require(len(payload) - offset >= 8,
                f"{label}: truncated TLV header at offset {offset}")
        field_id = int.from_bytes(payload[offset:offset + 2], "big")
        field_type = payload[offset + 2]
        flags = payload[offset + 3]
        value_length = int.from_bytes(payload[offset + 4:offset + 6], "big")
        reserved = int.from_bytes(payload[offset + 6:offset + 8], "big")
        offset += 8

        require(field_id != 0, f"{label}: field ID zero is reserved")
        require(field_id > previous_id,
                f"{label}: fields must be sorted by ID and unique")
        previous_id = field_id
        require(field_type in FIXED_WIDTHS,
                f"{label}: unknown field type {field_type}")
        require(flags == 0 and reserved == 0,
                f"{label}: TLV reserved bits must be zero")

        width = FIXED_WIDTHS[field_type]
        if width is not None:
            require(value_length == width,
                    f"{label}: field {field_id} has incorrect fixed-width length")
        require(value_length <= len(payload) - offset,
                f"{label}: field {field_id} overruns payload")

        value = payload[offset:offset + value_length]
        if field_type in FLOAT_FORMATS:
            numeric = struct.unpack(FLOAT_FORMATS[field_type], value)[0]
            require(math.isfinite(numeric),
                    f"{label}: field {field_id} contains non-finite float")
        if field_type == 10:
            try:
                value.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                raise FixtureError(
                    f"{label}: field {field_id} is not valid UTF-8: {exc}"
                ) from exc

        actual_ids.append(field_id)
        offset += value_length

    declared = fields
    require(all(isinstance(item, dict) for item in declared),
            f"{label}: each declared field must be an object")
    declared_pairs = [(item.get("fieldId"), item.get("fieldType"),
                       item.get("valueLength")) for item in declared]
    actual_pairs: list[tuple[int, int, int]] = []
    offset = STATE_HEADER_SIZE
    while offset < len(payload):
        field_id = int.from_bytes(payload[offset:offset + 2], "big")
        field_type = payload[offset + 2]
        length = int.from_bytes(payload[offset + 4:offset + 6], "big")
        actual_pairs.append((field_id, field_type, length))
        offset += 8 + length

    require(declared_pairs == actual_pairs,
            f"{label}: declared fields do not match encoded TLVs")
    return domain, component


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_fsdp_vectors.py FSDP_CONFORMANCE_VECTORS.json",
              file=sys.stderr)
        return 2

    path = Path(sys.argv[1])
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        require(document.get("fixtureSet") == FIXTURE_SET,
                "unexpected fixtureSet identifier")
        require(document.get("status") == "experimental",
                "fixture bundle must be marked experimental")
        vectors = document.get("vectors")
        require(isinstance(vectors, list), "vectors must be an array")

        names: set[str] = set()
        components: set[int] = set()
        for index, vector in enumerate(vectors):
            domain, component = validate_vector(vector, index)
            name = vector["name"]
            require(name not in names, f"duplicate vector name: {name}")
            require(component not in components,
                    f"duplicate schema component vector: {component}")
            names.add(name)
            components.add(component)

        require(components == EXPECTED_COMPONENT_IDS,
                "fixture bundle must contain one vector for every published "
                "schema-v1 component (excluding ContentManifest and Custom)")
        print(f"validated {len(vectors)} FSDP v1 StatePayload vectors")
        return 0
    except (OSError, json.JSONDecodeError, FixtureError, TypeError) as exc:
        print(f"FSDP vector validation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
