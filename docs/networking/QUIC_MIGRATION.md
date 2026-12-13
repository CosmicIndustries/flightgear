# FlightGear QUIC Transport Modernization

**Status:** Repository reconnaissance and architecture documented; experimental FSDP v1 world-state codec foundation implemented  
**Target branch:** `next`  
**Working branch:** `feature/quic-transport-foundation`  
**Scope:** Replace direct application-level UDP coupling in FlightGear multiplayer with a transport abstraction whose first modern backend is QUIC, while preserving the existing UDP protocol for interoperability.

## 1. Goals and non-goals

### Goals

- Decouple multiplayer simulation semantics from the socket implementation.
- Retain the existing multiplayer wire protocol and UDP behavior as a compatibility backend.
- Add QUIC v1 with TLS 1.3 and RFC 9221 QUIC DATAGRAM support.
- Use unreliable datagrams for replaceable, time-sensitive state across the entire simulated world: aircraft, carriers/vessels, vehicles, dynamic scenery, weather/atmosphere, ocean state, and transient environmental effects.
- Use reliable content/control paths for static scenery and terrain manifests/assets, session state, object lifecycle, and ownership transitions.
- Derive deterministic celestial state locally from shared simulation time/location where possible; replicate only authoritative overrides or non-derivable effects.
- Use independent reliable streams for ordered control/configuration/event traffic where the application protocol requires it.
- Keep simulation time, physics, interpolation, and entity ownership independent of transport timing.
- Measure the new path against the existing implementation before changing defaults.

### Non-goals for the first increment

- Do not remove UDP.
- Do not change the existing MP protocol versions or XDR message layout.
- Do not move aircraft physics or interpolation into the network layer.
- Do not replace or bypass the existing HLA/RTI architecture.
- Do not assume QUIC is automatically lower latency than raw UDP.
- Do not add an unreviewed third-party dependency to the main build.

## 2. Repository reconnaissance

The current repository is a FlightGear source tree. The default branch is `next`. The multiplayer implementation is in `src/MultiPlayer`.

### Simulator-wide replication boundary

The transport modernization must not be scoped to aircraft alone. FSDP is intended as a shared world-state envelope with independently versioned payload schemas and common source/object identity, sequence, timestamp, coordinate-reference, and expiry semantics. Its schema registry must cover aircraft and rotorcraft, ships/carriers (including Nimitz-class moving decks), ground vehicles, dynamic scenery, weather volumes/fields, celestial overrides (sun/moon/stars), aurora and other transient phenomena, and ocean/surface state.

Static terrain, scenery, locale packages, meshes, and textures are content-distribution concerns: use versioned manifests, content hashes, reliable transfer, and caching rather than per-frame datagrams. Weather and other environmental fields require spatial bounds, altitude bands, validity intervals, and interpolation rules. Celestial bodies should normally be derived locally from shared time/location and agreed ephemeris data.

The packet header carries one sequence value per datagram; the state prefix identifies the component, and the sender/receiver maintain independent sequence namespaces per authenticated source/entity/component. The bounded SequenceTable primitive is implemented, but authenticated runtime admission, configured limits, and lifecycle cleanup are not yet integrated. See [`FSDP_PROTOCOL.md`](FSDP_PROTOCOL.md) and [`FSDP_SCHEMA_REGISTRY.md`](FSDP_SCHEMA_REGISTRY.md) for the wire and schema rules.

### FSDP state schema foundation

The normative experimental specification set is split by responsibility: [FSDP_PROTOCOL.md](FSDP_PROTOCOL.md) defines packet framing and state semantics; [FSDP_SCHEMA_REGISTRY.md](FSDP_SCHEMA_REGISTRY.md) defines portable state fields; [FSDP_SESSION_CONTROL.md](FSDP_SESSION_CONTROL.md) defines authenticated session, capability, identity, lifecycle, and authority; [FSDP_CONTENT_DISTRIBUTION.md](FSDP_CONTENT_DISTRIBUTION.md) defines manifests, immutable profiles/assets, and locale/scenery transfer; [FSDP_CONFORMANCE_VECTORS.json](FSDP_CONFORMANCE_VECTORS.json) publishes language-neutral byte fixtures; and [FSDP_IMPLEMENTATION_GUIDE.md](FSDP_IMPLEMENTATION_GUIDE.md) gives independent implementers a receive pipeline and reproducible checks. Each document marks design-only and incomplete areas explicitly.

The experimental FSDP codec now includes an 8-byte state-payload prefix:
- 16-bit world-domain ID;
- 16-bit schema version;
- 16-bit component ID;
- 16-bit reserved flags (zero in v1).

Initial domain IDs cover aircraft, rotorcraft, ships/carriers, ground vehicles, dynamic scenery, weather/atmosphere, celestial state, transient phenomena, ocean/surface state, world/session state, world content, and ambient life. Component IDs cover pose, motion, controls, appearance, animation, lighting, weather fields, ephemeris overrides, effect volumes (including polyline paths), surface fields, deck operations, cloud layers, behavior, population fields, content manifests, and custom extensions. Unknown non-zero identifiers are preserved to support forward-compatible schema registries.

The prefix makes component identity explicit so sequence freshness can be scoped independently per authenticated source/entity/component. A fixed-capacity templated SequenceTable now supports independent windows, explicit global/per-source limits, reject-on-capacity behavior without eviction, and source/entity cleanup. The generic TLV framer provides typed field boundaries and fixed-width primitive-length checks without allocation; numeric value bytes are supplied in big-endian order. A structural state validator rejects malformed TLV sequences and duplicate field IDs before application-level semantic validation. Initial field-ID registries now cover pose, motion, weather volumes, cloud layers linked to their parent weather volume, celestial overrides, effect volumes with typed geometry/anchors/polyline paths, carrier deck operations bound to a DeckOperationsProfile, georeferenced surface patches, controls, appearance, animation, lighting, ambient behavior, and aggregate populations. Controls, animation, lighting, deck operations, behavior, and population use content-addressed profiles; appearance uses content-addressed model/livery references. The registry includes common coordinate-frame and geometry enumerations. A canonical Pose payload vector is included in FSDP_SCHEMA_REGISTRY.md and tested against the encoder. The C++17 codec-focused CI compiles `fsdp.cxx` and `fsdp_control.cxx` plus the FSDP CppUnit suite with strict warnings and runs the tests. The C++ framing layer now includes both the unreliable FGSD packet/state codec and the reliable FGSC control/FGCT content-header codecs. It also checks the 14 published StatePayload fixtures and runs the independent Python reference codec against those same fixtures and the C++ packet golden vector. The unified C++ semantic validator covers the published initial schema layouts, including domain/component pairing and ambient-life population framing. Profile hash resolution, profile-specific channel ranges, complete FlightGear property mappings, authenticated identity binding, QUIC session/control implementation, capability negotiation, manifest transfer, and asset caching remain unimplemented. The 8-byte prefix leaves 1,160 bytes for schema data under the current 1,200-byte total datagram ceiling.

### Current multiplayer transport boundary

The current `FGMultiplayMgr` owns a single `std::unique_ptr<simgear::Socket>` in `src/MultiPlayer/multiplaymgr.hxx`. That header directly includes `<simgear/io/raw_socket.hxx>`.

In `src/MultiPlayer/multiplaymgr.cxx`:

- `FGMultiplayMgr::init()` resolves the configured multiplayer destination, creates a `simgear::Socket`, opens it, sets it non-blocking, optionally enables broadcast, and binds the configured receive address/port.
- `FGMultiplayMgr::SendMyPosition()` sends the encoded multiplayer position/property datagram with `mSocket->sendto(..., &mServer)`.
- `FGMultiplayMgr::SendTextMessage()` sends chat messages through the same socket using `sendto`.
- `FGMultiplayMgr::GetMsgNetwork()` receives datagrams with `recvfrom` and decodes the existing message header.
- `FGMultiplayMgr::update(double dt)` schedules transmission from the multiplayer protocol clock and drains received messages during the subsystem update.
- The manager also owns peer/entity mapping and message processing. Those responsibilities must remain above the transport adapter.

The current header declares multiplayer protocol versions 1 and 2. Message serialization and property encoding are implemented in `multiplaymgr.cxx`, `mpmessages.hxx`, and `tiny_xdr.hxx/.cxx`. This is an application protocol, not a QUIC transport protocol; it should initially remain unchanged.

### Build integration

- `src/MultiPlayer/CMakeLists.txt` registers the current multiplayer sources through `flightgear_component(MultiPlayer ...)`.
- The top-level build requires SimGear and has an `ENABLE_RTI` option, disabled by default.
- HLA has its own component in `src/Network/HLA/CMakeLists.txt`.
- `src/Network/HLA/hla.hxx` derives `FGHLA` from `FGProtocol`; `hla.cxx` uses SimGear HLA/RTI types and adapts multiplayer objects/properties.

The QUIC work must not conflate the legacy multiplayer datagram protocol, the generic `src/Network` protocols, and HLA federation transport. Their relationships need explicit review before implementation.

### Files in the first audit

| File | Responsibility / reason to inspect |
|---|---|
| `src/MultiPlayer/multiplaymgr.hxx` | Manager ownership and direct socket dependency |
| `src/MultiPlayer/multiplaymgr.cxx` | Socket lifecycle, send/receive loops, scheduling, message dispatch |
| `src/MultiPlayer/mpmessages.hxx` | Existing message structures |
| `src/MultiPlayer/tiny_xdr.hxx/.cxx` | Existing wire encoding |
| `src/MultiPlayer/CMakeLists.txt` | Multiplayer component registration |
| `src/AIModel/AIMultiplayer.cxx` | Motion interpolation/extrapolation; must remain simulation-side |
| `src/Network/HLA/hla.hxx/.cxx` | Existing HLA federation path and multiplayer object mapping |
| `src/Network/HLA/CMakeLists.txt` | HLA build component |
| Top-level `CMakeLists.txt` | SimGear and optional RTI build configuration |


### Confirmed protocol and related-service details

A second source pass confirmed the following details:

- `multiplaymgr.cxx` defines `MAX_PACKET_SIZE` as **1,200 bytes**. Its `MsgBuf` union holds a 1,200-byte message buffer plus an aligned header view. The first QUIC DATAGRAM implementation should preserve this conservative application payload ceiling until path-MTU and envelope overhead are measured.
- `mpmessages.hxx` defines the legacy packet magic (`FGFS`) and packet protocol constant `PROTO_VER = 1.1`. This packet-header version is distinct from `MIN_MP_PROTOCOL_VERSION` / `MAX_MP_PROTOCOL_VERSION` (1–2) in `multiplaymgr.hxx`, which select multiplayer property/protocol capabilities. The new QUIC session version/capability negotiation must not conflate these version spaces.
- The position/property datagram is sent from `SendMyPosition()`; chat is also sent through the same `mSocket` in `SendTextMessage()`.
- Multiplayer IRC is a separate TCP connection: `IRCConnection` derives from `SGSocket` and constructs it with transport `"tcp"` in `mpirc.cxx`. CPDLC uses the IRC connection/message path through `CPDLCManager`; it is not part of the 1,200-byte multiplayer position datagram path.
- The multiplayer server resolver configures the DNS SRV query protocol as `udp` by default. That is DNS service discovery and must not be mistaken for the multiplayer data socket.
- `FGMultiplayMgr::update()` schedules position transmission using the multiplayer protocol clock, then drains receive messages. A QUIC adapter must preserve this scheduling behavior while moving socket/library callbacks off the simulation update thread.

These findings reinforce the initial migration boundary: modernize the aircraft/property multiplayer data path first. Treat IRC/CPDLC and DNS discovery as separate workstreams unless later requirements justify a coordinated migration.


### SimGear socket implementation findings

The current FlightGear `next` branch uses the SimGear `raw_socket.hxx` API. The corresponding SimGear `next` implementation was inspected separately:

- `simgear::Socket::open(false)` creates an IPv4 datagram socket (`AF_INET` + `SOCK_DGRAM`); `open(true)` creates an IPv4 stream socket.
- `simgear::IPAddress` stores `sockaddr_in`, and host lookup in this implementation explicitly requests `AF_INET`. The existing multiplayer socket/address path is therefore IPv4-specific.
- `Socket::setBlocking(false)` configures the native socket as non-blocking.
- `Socket::setBroadcast(true)` enables `SO_BROADCAST`.
- `Socket::sendto` and `recvfrom` expose datagram send/receive with `IPAddress` endpoints.
- The raw socket API is a thin native-socket wrapper; it does not provide a QUIC session, TLS, stream multiplexing, congestion control, or a transport-independent peer abstraction.

This creates an explicit design requirement: the legacy UDP adapter must preserve the current IPv4/bind/broadcast/non-blocking semantics, while the QUIC adapter must own its QUIC library's connection and path lifecycle. Do not force QUIC into the raw `sendto/recvfrom` API shape. Any IPv6 support should be an explicit capability and migration decision, not an accidental behavior change.


### Server-side dependency: FGMS is a separate project

The official FlightGear Multiplayer Server is maintained separately in [FlightGear/fgms](https://github.com/FlightGear/fgms). Its current `master` source was inspected because a QUIC client alone cannot interoperate with the existing public multiplayer network.

Confirmed FGMS behavior:

- `src/server/fg_server.cxx` creates a non-blocking UDP data socket with `netSocket::open(false)`, binds the configured listen address/port, and receives client datagrams.
- `src/server/fg_server.hxx` defines `MAX_PACKET_SIZE = 1200`, explicitly matching the FlightGear client buffer.
- FGMS validates the legacy `MSG_MAGIC` and `PROTO_VER` header and tracks clients using their observed `netAddress`.
- The server relays packets to other clients using stored client addresses (`SendToRelays`) and crossfeed endpoints (`SendToCrossfeed`).
- The server's `netSocket` is also an IPv4 thin wrapper over native sockets.

This is an end-to-end migration dependency, not a later optimization. A QUIC-enabled client needs a QUIC-capable server endpoint or a carefully designed gateway. A naive gateway using one shared UDP source socket would cause FGMS to observe multiple QUIC users as one UDP endpoint, breaking its address-based client identity/relay model. A viable gateway would need per-session source identity (for example, a separately bound UDP socket per QUIC session) or an FGMS-side session-aware extension.

**Revised rollout boundary:**

1. Continue client-side reconnaissance and design in this repository.
2. Audit the FGMS protocol and relay lifecycle as a paired workstream.
3. Select direct FGMS QUIC support versus a per-session QUIC↔UDP gateway only after measuring operational and identity implications.
4. Do not claim public multiplayer compatibility until client and server paths pass mixed-session relay tests.

The first client-side PR does not modify FGMS and cannot, by itself, enable QUIC access to existing public multiplayer servers.

## 3. Architectural direction

Introduce a narrow transport boundary below multiplayer message construction and above socket/library APIs.

The transport must not know about aircraft properties, callsigns, FDM state, interpolation, or AI model ownership.

Initial conceptual interface:

```cpp
struct TransportEndpoint;
struct ReceivedDatagram;

class IMultiplayerTransport {
public:
    virtual ~IMultiplayerTransport() = default;

    virtual bool open(const TransportEndpoint& local,
                      const TransportEndpoint& remote) = 0;
    virtual void close() noexcept = 0;

    virtual bool sendDatagram(const std::uint8_t* data,
                              std::size_t size) = 0;

    virtual bool sendReliable(const std::uint8_t* data,
                              std::size_t size,
                              std::uint64_t channel) = 0;

    virtual bool tryReceiveDatagram(ReceivedDatagram& out) = 0;
};
```

This is a design sketch, not a committed public API. The actual API must reflect FlightGear's threading model, SimGear conventions, error handling, and ownership patterns discovered during implementation.

Expected implementations:

1. **Legacy UDP adapter:** wraps the current `simgear::Socket` behavior without changing the wire format.
2. **QUIC adapter:** owns a QUIC connection/session, DATAGRAM support, stream lifecycle, TLS configuration, and asynchronous completion handling.
3. **Factory/configuration:** selects the backend explicitly; UDP remains the default until qualification is complete.

The first transport abstraction should be introduced without moving message serialization or altering the receive loop's semantics.

## 4. Delivery semantics

| Traffic class | Initial delivery model | Notes |
|---|---|---|
| Aircraft pose and replaceable motion state | Unreliable datagram | Latest valid sequence wins; discard stale state |
| Frequently changing animation/property snapshots | Unreliable datagram | Coalesce updates; bounded queues |
| Entity create/delete and ownership transitions | Reliable stream | Idempotent event IDs and explicit ordering |
| Session negotiation and configuration | Reliable stream | Validate protocol and capability versions |
| Chat / text | Reliable stream candidate | Confirm existing compatibility expectations before migration |
| CPDLC | Separate audit required | Do not silently move it with aircraft-state traffic |
| Telemetry recording | Buffered/reliable or local recorder | Must not back-pressure simulation updates |

QUIC DATAGRAM frames are unreliable and are not retransmitted. QUIC still applies congestion control and pacing. DATAGRAM frames cannot be fragmented by QUIC; application payload sizing and path-MTU behavior must be handled deliberately. The implementation must not rely on datagram delivery order.

A reliable stream must not carry high-rate pose updates if head-of-line blocking could delay newer state. Separate streams by traffic class only where that separation is justified by measurements and protocol requirements.

## 5. Required state metadata

The existing MP message header and XDR payload remain unchanged on the UDP compatibility path.

A new QUIC-native envelope may be introduced only after compatibility and version negotiation are specified. At minimum, state records need:

- protocol/envelope version;
- entity identity;
- per-source/entity/component sequence number;
- simulation timestamp and clock domain;
- message type;
- payload length;
- capability/extension handling.

Sequence comparison must be wrap-safe. Timestamp interpretation must not assume synchronized wall clocks. Simulation time remains authoritative for simulation/interpolation; transport timestamps are diagnostic only.

## 6. QUIC implementation evaluation

Evaluate at least MsQuic and ngtcp2; quiche may be included if its current C++ integration and platform support are suitable.

Selection criteria:

- Linux ARM64 and x86-64 support;
- Windows and macOS portability expectations;
- QUIC v1 interoperability;
- RFC 9221 DATAGRAM support;
- TLS 1.3 integration and certificate lifecycle;
- asynchronous API fit with FlightGear's update/thread model;
- cancellation, shutdown, and callback lifetime safety;
- packaging and reproducible dependency management;
- license compatibility;
- maintainership and release cadence;
- measurable CPU, memory, latency, jitter, and throughput.

Do not choose a library solely from a synthetic throughput result. The selected implementation must be exercised with FlightGear-like datagram cadence and packet sizes.

## 7. Migration sequence and gates

### Gate 0 — Baseline and complete dependency map

- Record the current branch/commit and build configuration.
- Inventory all socket operations in the multiplayer manager and related subsystems.
- Confirm exact maximum message buffer size and all message IDs.
- Inspect SimGear `raw_socket.hxx` implementation and its platform semantics.
- Trace CPDLC and IRC connections separately.
- Trace HLA ownership and whether HLA uses the same data path.
- Identify existing multiplayer tests and add baseline captures where practical.

**Exit:** documented socket ownership, packet/message paths, timing, and test plan.

### Gate 1 — UDP adapter parity

- Introduce the transport interface.
- Wrap the existing SimGear socket implementation.
- Preserve existing bind, broadcast, non-blocking, send, receive, and error behavior.
- Keep the existing wire format byte-for-byte identical.
- Run regression tests and compare captured packets.

**Exit:** UDP backend behaves like the current code.

### Gate 2 — Standalone QUIC prototype

- Build client/server outside the simulation update loop.
- Negotiate QUIC v1, TLS 1.3, and DATAGRAM capability.
- Exercise one reliable bidirectional stream and one DATAGRAM path.
- Test graceful close, timeout, reconnect, path migration, loss, reordering, and MTU constraints.
- Record latency distributions, CPU, memory, and queue depth.

**Exit:** interoperable prototype with repeatable test results.

### Gate 3 — Protocol and session design

- Define capability negotiation and version policy.
- Define datagram sequencing, stale-state rejection, and entity lifecycle events.
- Define stream allocation and priority/scheduling policy.
- Define authentication, trust model, and certificate provisioning.
- Define downgrade and legacy UDP fallback behavior.

**Exit:** reviewed protocol specification and threat model.

### Gate 4 — FlightGear integration

- Add the QUIC backend behind the transport interface.
- Keep serialization and simulation ownership unchanged.
- Bridge QUIC completions into a bounded, thread-safe receive queue.
- Ensure no blocking I/O or unbounded work occurs in `FGMultiplayMgr::update()`.
- Add metrics and a diagnostic mode.

**Exit:** opt-in QUIC client/server path without regressions to UDP.

### Gate 5 — Mixed transport and qualification

- Implement a protocol-aware gateway only if actual interoperability requirements justify it.
- Test mixed-version peers and duplicate suppression.
- Compare UDP and QUIC under localhost, LAN, WAN, loss, jitter, congestion, and interface changes.
- Validate p50/p95/p99/max latency, jitter, loss, stale-state rate, CPU, memory, and simulation frame time.

**Exit:** acceptance thresholds met and reviewed.

### Gate 6 — Controlled rollout

- Keep UDP available.
- Enable QUIC only through explicit configuration until field-tested.
- Document deployment, certificates, ports, diagnostics, and rollback.
- Change defaults only after compatibility and performance evidence.

## 8. Performance and correctness invariants

- Network callbacks must never mutate FDM state directly.
- No blocking network operation on the simulation update thread.
- All queues must be bounded and have explicit overflow/coalescing behavior.
- Newer state must never be overwritten by older state.
- Reliable control/event messages must be authenticated, validated, and idempotent where retries are possible.
- Simulation clock and transport clock remain distinct.
- QUIC congestion control must be measured under multi-peer load.
- UDP compatibility must remain independently testable.
- A QUIC failure must not corrupt or disable the legacy UDP backend.

## 9. Initial test matrix

| Scenario | Measure / assertion |
|---|---|
| Loopback | Encoding parity, latency baseline, lifecycle |
| LAN | p50/p95/p99 latency and jitter |
| WAN | RTT sensitivity and connection stability |
| Loss and reordering | State freshness; no stale-state rollback |
| Congestion | QUIC pacing and bounded queues |
| Small path MTU | No assumed fragmentation; safe payload handling |
| Peer reconnect | Session recovery and entity resynchronization |
| Network interface change | Connection migration behavior |
| Many peers | CPU, memory, bandwidth, scheduling fairness |
| Mixed UDP/QUIC | Correct protocol selection and no duplicate entities |
| Simulation pause/time warp | Multiplayer protocol clock behavior unchanged |

## 10. Open questions before production code

1. What exact SimGear version/revision is used by the build, and what are the platform semantics of `simgear::Socket`?
2. What is the actual `MsgBuf` capacity and maximum encoded message size?
3. Are any MP message types expected to be broadcast or received from multiple senders?
4. Is chat expected to remain interoperable with existing public multiplayer servers?
5. Which CPDLC path is active in the current build, and does it share transport state?
6. Is HLA intended as an alternative federation backend, a parallel path, or a future integration point?
7. Which certificate and identity provisioning model is acceptable for public multiplayer?

## 11. Standards references

- [RFC 9000 — QUIC: A UDP-Based Multiplexed and Secure Transport](https://www.rfc-editor.org/rfc/rfc9000)
- [RFC 9001 — Using TLS to Secure QUIC](https://www.rfc-editor.org/rfc/rfc9001)
- [RFC 9221 — An Unreliable Datagram Extension to QUIC](https://www.rfc-editor.org/rfc/rfc9221)
- [MsQuic](https://github.com/microsoft/msquic)
- [ngtcp2](https://github.com/ngtcp2/ngtcp2)
- [FlightGear multiplayer protocol documentation](https://wiki.flightgear.org/Multiplayer_protocol)

---

**Current implementation state:** the branch contains the experimental FSDP v1 packet/state codec, schema-v1 semantic validation, bounded component sequence registry, generic reliable control-frame and content-stream header codecs, CppUnit coverage, CTest registration, standalone C++17 codec CI, a dependency-free Python packet/state reference codec, 14 language-neutral payload vectors, and separate packet/schema/session/content/implementation specifications. QUIC/TLS session handling, message handlers, manifest/content transfer, and runtime property mappings remain unimplemented. The existing multiplayer runtime and wire format remain unchanged. FSDP is not yet a live transport, and QUIC/FGMS integration remains pending.
