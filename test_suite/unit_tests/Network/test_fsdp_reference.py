"""Cross-language FSDP v1 reference-codec tests using the published fixtures."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from fsdp_reference import (
    ContentStreamHeader,
    FSDPError,
    FieldType,
    PacketHeader,
    PacketType,
    SequenceWindow,
    decode_content_stream_header,
    decode_control_frame,
    decode_packet,
    decode_state_payload,
    encode_content_stream_header,
    encode_control_frame,
    encode_field,
    encode_packet,
    encode_state_payload,
    is_sequence_newer,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_PATH = REPO_ROOT / "docs" / "networking" / "FSDP_CONFORMANCE_VECTORS.json"
RELIABLE_FIXTURE_PATH = REPO_ROOT / "docs" / "networking" / "FSDP_RELIABLE_CONFORMANCE_VECTORS.json"


class FSDPReferenceCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        cls.reliable_fixtures = json.loads(RELIABLE_FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_cpp_golden_packet_vector(self) -> None:
        header = PacketHeader(
            packet_type=PacketType.STATE,
            source_id=0x01020304,
            entity_id=0x05060708,
            sequence=42,
            simulation_time_usec=1_700_000_000_000_000,
        )
        payload = b"FG"
        expected = bytes.fromhex(
            "46 47 53 44 01 01 00 00 "
            "01 02 03 04 05 06 07 08 "
            "00 00 00 2a 00 06 0a 24 "
            "18 1e 40 00 00 02 00 00 "
            "46 47"
        )
        encoded = encode_packet(header, payload)
        self.assertEqual(encoded, expected)
        decoded_header, decoded_payload = decode_packet(encoded)
        self.assertEqual(decoded_header, header)
        self.assertEqual(decoded_payload, payload)

    def test_every_published_state_payload_round_trips(self) -> None:
        vectors = self.fixtures["vectors"]
        self.assertEqual(len(vectors), 14)
        for vector in vectors:
            with self.subTest(vector=vector["name"]):
                wire = bytes.fromhex(vector["payloadHex"])
                self.assertEqual(len(wire), vector["payloadLength"])
                header, fields = decode_state_payload(wire)
                self.assertEqual(header.domain_id, vector["domainId"])
                self.assertEqual(header.schema_version, vector["schemaVersion"])
                self.assertEqual(header.component_id, vector["componentId"])
                self.assertEqual(encode_state_payload(header, fields), wire)

    def test_pose_state_plus_outer_packet_vector(self) -> None:
        pose = next(v for v in self.fixtures["vectors"] if v["name"] == "pose-aircraft")
        payload = bytes.fromhex(pose["payloadHex"])
        header = PacketHeader(
            packet_type=PacketType.STATE,
            source_id=1,
            entity_id=2,
            sequence=1,
            simulation_time_usec=42,
        )
        packet = encode_packet(header, payload)
        self.assertEqual(len(packet), 32 + len(payload))
        packet_header, packet_payload = decode_packet(packet)
        self.assertEqual(packet_header, header)
        self.assertEqual(packet_payload, payload)

    def test_malformed_packet_and_fields_are_rejected(self) -> None:
        with self.assertRaises(FSDPError):
            encode_packet(PacketHeader(PacketType.STATE, 0, 1, 0, 0), b"x")
        with self.assertRaises(FSDPError):
            decode_packet(b"FGSD")
        with self.assertRaises(FSDPError):
            decode_state_payload(bytes(8))
        with self.assertRaises(FSDPError):
            decode_state_payload(bytes(9))

    def test_control_frame_cpp_golden_vector(self) -> None:
        vector = self.reliable_fixtures["controlFrames"][0]
        body = bytes.fromhex(vector["bodyHex"])
        expected = bytes.fromhex(vector["frameHex"])
        self.assertEqual(len(body), vector["bodyLength"])
        self.assertEqual(len(expected), vector["frameLength"])
        encoded = encode_control_frame(
            vector["messageType"], vector["requestId"], body
        )
        self.assertEqual(encoded, expected)
        message_type, request_id, decoded_body = decode_control_frame(encoded)
        self.assertEqual(message_type, 1)
        self.assertEqual(request_id, 1)
        self.assertEqual(decoded_body, body)

    def test_content_stream_header_cpp_golden_vector(self) -> None:
        vector = self.reliable_fixtures["contentStreamHeaders"][0]
        header = ContentStreamHeader(
            object_hash=bytes.fromhex(vector["objectHashHex"]),
            byte_length=vector["byteLength"],
            content_type=vector["contentType"],
            format_id=vector["formatId"],
            format_version=vector["formatVersion"],
        )
        expected = bytes.fromhex(vector["headerHex"])
        self.assertEqual(len(expected), vector["headerLength"])
        encoded = encode_content_stream_header(header)
        self.assertEqual(encoded, expected)
        decoded = decode_content_stream_header(encoded + b"abc")
        self.assertEqual(decoded, header)

    def test_control_and_content_reject_malformed_headers(self) -> None:
        body = encode_field(1, FieldType.UINT16, bytes.fromhex("00 01"))
        valid = encode_control_frame(1, 1, body)
        with self.assertRaises(FSDPError):
            decode_control_frame(valid[:-1])
        with self.assertRaises(FSDPError):
            encode_control_frame(0, 1, body)

        invalid = ContentStreamHeader(bytes(32), 1, 1, 1, 1)
        with self.assertRaises(FSDPError):
            encode_content_stream_header(invalid)

    def test_sequence_serial_arithmetic(self) -> None:
        self.assertTrue(is_sequence_newer(0, 0xFFFFFFFF))
        self.assertFalse(is_sequence_newer(0xFFFFFFFF, 0))
        self.assertFalse(is_sequence_newer(7, 7))
        self.assertFalse(is_sequence_newer(0x80000000, 0))

        window = SequenceWindow()
        self.assertTrue(window.accept(0xFFFFFFFF))
        self.assertTrue(window.accept(0))
        self.assertFalse(window.accept(0xFFFFFFFF))
        window.reset()
        self.assertTrue(window.accept(3))


if __name__ == "__main__":
    unittest.main()
