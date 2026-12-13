# Flight State Datagram Protocol (FSDP)

**Status:** Experimental v1 packet codec implemented; not yet connected to live multiplayer transport.  
**Transport:** UDP datagrams  
**Primary use:** Replaceable, time-sensitive simulation state  
**Compatibility:** Separate from the existing FGFS 1.1 / multiplayer property protocol

## 1. Design intent

FSDP is a connectionless application-layer envelope for simulation state. It has no transport handshake, does not require per-datagram acknowledgements, and does not retransmit lost state updates. A newer state supersedes an older state for the same entity.

This is deliberately not a general reliable transport. Entity lifecycle, ownership, authentication, configuration, and other durable events belong to a separate reliable control/session plane.

The initial implementation is a bounded packet codec, wrap-safe sequence arithmetic helper, and per-entity freshness window. It does not open sockets, authenticate peers, encrypt traffic, perform congestion control, or interoperate with FGMS yet.

## 2. Wire format

All integer fields are unsigned and encoded in network byte order (big-endian). The fixed header is 32 bytes.

| Offset | Size | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII FGSD (`0x46475344`) |
| 4 | 1 | Version | FSDP version, currently `1` |
| 5 | 1 | Type | `1` state, `2` entity lifecycle, `3` control |
| 6 | 2 | Flags | Reserved; must be zero in v1 |
| 8 | 4 | Source ID | Logical transmitting participant |
| 12 | 4 | Entity ID | Entity represented by this packet |
| 16 | 4 | Sequence | Per-source/per-entity 32-bit sequence |
| 20 | 8 | Simulation timestamp | Microseconds in the sender's simulation clock domain |
| 28 | 2 | Payload length | Number of bytes following the header |
| 30 | 2 | Reserved | Must be zero |

The total datagram size is limited to 1,200 bytes, preserving the current FlightGear/FGMS conservative datagram ceiling. Therefore, the maximum FSDP payload in v1 is 1,168 bytes. The codec rejects oversize datagrams and any packet whose declared payload length does not exactly match its received length.

## 3. Golden interoperability vector

The unit test `testGoldenWireVector` fixes this packet as a cross-language reference. A conforming implementation must produce these exact 34 bytes:

```text
46 47 53 44 01 01 00 00
01 02 03 04 05 06 07 08
00 00 00 2a 00 06 0a 24
18 1e 40 00 00 02 00 00
46 47
```

Decoded values:

- Magic: `FGSD`
- Version/type: `1 / State`
- Flags: `0`
- Source/entity IDs: `0x01020304 / 0x05060708`
- Sequence: `42`
- Simulation timestamp: `1,700,000,000,000,000` microseconds
- Payload: ASCII `FG`

```text
46 47 53 44 01 01 00 00 01 02 03 04 05 06 07 08
00 00 00 2a 00 06 0a 24 18 1e 40 00 00 02 00 00 46 47
```

## 4. Packet semantics

- `State` is replaceable and unreliable. Receivers retain only newer state for a given source/entity pair.
- `EntityLifecycle` and `Control` are reserved message classes. They must not be treated as reliable merely because of their type value; reliable delivery is a property of the future session/control plane.
- Sequence comparison uses 32-bit serial arithmetic. A candidate is newer when the unsigned difference is non-zero and less than half the sequence space (`2^31`). A difference of exactly `2^31` is ambiguous and rejected.
- `SequenceWindow` accepts the first sequence, then only strictly newer values; duplicates and stale/reordered values are rejected. Reset it when the authenticated source/entity binding is torn down.
- The simulation timestamp is not a wall-clock timestamp and must not be compared across unsynchronized simulation clock domains without an explicit synchronization model.
- The codec does not define the state payload schema. That schema must be versioned independently and must not serialize native C++ structs directly.

## 5. ACK and handshake behavior

FSDP itself has neither a handshake nor per-packet ACKs. A sender emits each update independently. Loss is detected statistically, if needed, through periodic aggregate receiver feedback; an individual state update is never retransmitted.

A production UDP backend still needs congestion-aware pacing, bounded queues, rate adaptation, peer limits, and abuse controls. ACK-less must not mean unbounded transmission.

## 6. Security boundary

The FSDP header is not authentication. `sourceId`, `entityId`, and sequence numbers are untrusted input until bound to an authenticated participant by a secure session or datagram security layer. The codec provides no confidentiality, integrity, replay protection, or authorization.

DTLS 1.3 (RFC 9147) is the first standards-based security candidate to evaluate for FSDP. DTLS preserves datagram loss and reordering semantics for application data; its handshake still has acknowledgement and retransmission machinery. Thus it can protect state datagrams without introducing per-state delivery ACKs, but it is not handshake-free. Replay detection must be enabled and configured, and the DTLS association lifecycle must be managed separately from per-entity simulation freshness.

Do not enable FSDP on public multiplayer sockets until the secure identity/session design and FGMS server path are implemented and reviewed. In particular, never accept a source ID as proof of aircraft ownership.

## 7. Implementation

- `src/MultiPlayer/fsdp.hxx`: public packet types, limits, codec API, and sequence comparison.
- `src/MultiPlayer/fsdp.cxx`: allocation-free big-endian encoder/decoder, strict validation, and a per-entity sequence freshness window.
- `test_suite/unit_tests/Network/test_fsdp.hxx/.cxx`: round-trip, golden-vector, 512-case deterministic payload sweep, malformed-packet, wraparound, freshness-window, and size-boundary tests.
- `src/MultiPlayer/CMakeLists.txt`: registers the codec in the multiplayer component.
- `test_suite/unit_tests/Network/CMakeLists.txt` and `TestSuite.cxx`: register the unit tests.
- `test_suite/CMakeLists.txt`: exposes the focused `FSDPUnitTests` CTest entry.

## 8. Remaining integration gates

1. Run `ctest --output-on-failure -R FSDPUnitTests` after configuring/building FlightGear; then compile across supported toolchains.
2. Define the simulation-state payload schema and stable source/entity identity lifecycle.
3. Implement per-entity freshness tracking in the receive path.
4. Evaluate DTLS 1.3 as the standard security wrapper (or a reviewed QUIC-exporter keying design) and add congestion-aware UDP pacing.
5. Implement the matching FGMS endpoint or a gateway that preserves distinct peer identity.
6. Add localhost/LAN/WAN loss, reorder, jitter, spoofing, replay, and multi-peer tests.
7. Keep legacy UDP as the default until mixed-network qualification passes.

## 9. Standards references

- [RFC 9147 — DTLS 1.3](https://www.rfc-editor.org/rfc/rfc9147.html): secure datagram application data retains loss/reordering semantics; handshake ACKs and retransmissions remain.
- [RFC 3550 — RTP](https://www.rfc-editor.org/rfc/rfc3550.html): sequence/timestamp and monitoring design precedent.
- [RFC 9221 — QUIC DATAGRAM](https://www.rfc-editor.org/rfc/rfc9221.html): unreliable datagrams over an established QUIC connection; DATAGRAM frames remain ACK-eliciting and congestion-controlled.
