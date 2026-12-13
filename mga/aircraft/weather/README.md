# Weather-radar training reference

## Scope

radar.py contains a deterministic synthetic beam/range-gate solver.
flightgear_adapter.py maps a FlightGear position/orientation snapshot and an
instructor-authored geographic scenario into the solver's local ENU frame.

This is a **synthetic training path**, not a live weather feed, certified
weather radar, or calibrated radar equation. FlightGear's scalar
/environment/rain-norm and /environment/snow-norm values are deliberately
not interpreted as dBZ or converted into spatial echoes.

## Scenario contract

A scenario is a UTF-8 JSON object with schema version 1:

```json
{
  "schema_version": 1,
  "source": "synthetic",
  "scenario_id": "training-line-01",
  "created_at_utc": "2026-12-13T00:00:00Z",
  "description": "Instructor-authored eastbound practice cell",
  "cells": [
    {
      "cell_id": "cell-east-01",
      "latitude_deg": 0.0,
      "longitude_deg": 0.045,
      "radius_m": 500.0,
      "base_altitude_m": 500.0,
      "top_altitude_m": 2500.0,
      "reflectivity_dbz": 42.0,
      "attenuation_db_per_km": 4.0,
      "hydrometeor": "rain"
    }
  ]
}
```

Cell latitude/longitude are WGS-84. Base/top are metres MSL. Radius is a
horizontal ground-plane radius; the reference solver treats each cell as a
vertical cylinder. reflectivity_dbz is an instructor-assigned synthetic
value, not an observation. source must be exactly synthetic; unknown fields
are rejected so an environmental scalar cannot silently become radar truth.
A zero-cell scenario represents a known-clear training volume.

## FlightGear state and property transport

The adapter consumes one sample of these four properties:

- /position/latitude-deg
- /position/longitude-deg
- /position/altitude-ft (converted to metres MSL)
- /orientation/heading-deg (true heading)

The recommended live source is FlightGear Generic Protocol outbound UDP.
It sends all four selected values in one packet to 127.0.0.1, at a rate you
choose (for example, 20 Hz). The Python receiver binds only to IPv4 loopback
and rejects non-loopback senders. Unlike the Telnet property service, this
does not require opening a privileged inbound command port on FlightGear.

The included `cosmic_weather_radar.xml` must be installed in
`$FG_ROOT/Protocol/cosmic_weather_radar.xml`. Launch FlightGear with:

```bash
fgfs --generic=socket,out,20,127.0.0.1,5511,udp,cosmic_weather_radar
```

If a different FG_ROOT is in use, copy the protocol file into that
installation's `Protocol/` directory. The Python receiver is configured for
UDP port 5511 by default. Generic Protocol is outbound: the simulator sends
one record to the local receiver; the receiver does not listen on a LAN
interface and does not send commands back to FlightGear.

For a static or independently captured sample, pass the mapping to
`FlightGearState.from_properties()`. WGS-84 ECEF-to-ENU conversion handles
antimeridian wrapping and localizes the scenario cells relative to the aircraft.

## Example

```python
from flightgear_adapter import (
    FlightGearState, load_synthetic_scenario, prepare_scan_inputs
)
from radar import scan_azimuth

scenario = load_synthetic_scenario("training-line-01.json")
aircraft = FlightGearState.from_properties(property_snapshot)
cells, config = prepare_scan_inputs(
    scenario, aircraft, azimuth_offset_deg=0, tilt_deg=0,
    max_range_m=40000, gate_size_m=500,
)
gates = scan_azimuth(cells, config)

# Keep scenario.scenario_id, source and created_at_utc with the rendered frame.
# Display the mode as SYNTHETIC; never label these returns as live weather.
```

## Validation

Run from this directory:

```bash
python3 test_radar.py
python3 test_flightgear_adapter.py
python3 test_flightgear_udp.py
python3 test_flightgear_telnet.py
python3 test_render_ppi.py
python3 test_run_training_ppi.py
```

Tests cover WGS-84 local axes, antimeridian wrapping, feet-to-metres
conversion, strict scenario provenance, Generic Protocol XML field ordering,
loopback UDP sender filtering and payload validation, the optional Telnet
diagnostic reader, PPI sector geometry, safe SVG escaping, and the one-shot
runner pipeline.

## Synthetic PPI display and one-shot runner

`render_ppi.py` converts a completed azimuth sweep into a self-contained
scalable SVG. It draws range gates, relative azimuth sectors, range rings and
the aircraft nose marker. Every frame carries a visible
**SYNTHETIC TRAINING ONLY** label, the scenario-authored timestamp, the
aircraft-snapshot timestamp, heading, altitude and an illustrative
(non-calibrated) category palette.

To generate a one-shot PPI from a live FlightGear state sample and an
instructor-authored scenario:

1. Install `cosmic_weather_radar.xml` in
   `$FG_ROOT/Protocol/cosmic_weather_radar.xml`.
2. Start FlightGear with the outbound loopback Generic Protocol:

   ```bash
   fgfs --generic=socket,out,20,127.0.0.1,5511,udp,cosmic_weather_radar
   ```

3. Create a JSON scenario using the contract above and place its cells around
   the simulated aircraft's route.
4. From this directory, run:

   ```bash
   python3 run_training_ppi.py training-line-01.json \
     --udp-port 5511 --range-km 40 --tilt-deg 0 \
     --azimuth-step-deg 5 --output /tmp/weather-radar-training.svg
   ```

The runner waits for one valid UDP datagram, computes a deterministic
synthetic 360-degree sweep and writes the SVG. Re-run manually to refresh it;
this is not yet a continuous cockpit instrument or an automatic FlightGear
display. The output can be opened in a browser or inspected by a panel
renderer as a scalable source asset.

## Not implemented

There is no FlightGear plugin/Nasal bridge, continuous cockpit display,
live weather-volume ingestion, real-world reflectivity source, native radar
controller, cockpit renderer, terrain/clutter model, Doppler processing,
antenna stabilization, calibrated attenuation, or operational weather
depiction. The Generic Protocol feed supplies aircraft state only; all radar
returns come from instructor-authored synthetic cells. The optional Telnet
client is diagnostic only and should not be enabled on a network-exposed
machine without firewall restrictions.


## Optional Telnet diagnostics

The older FlightGear Telnet reader remains available for isolated diagnostics,
but Generic Protocol UDP is the recommended live-data route.

The wrapper sends only four allowlisted `get` commands and defaults to
127.0.0.1:5501:

```python
from flightgear_telnet import FlightGearTelnetClient

with FlightGearTelnetClient() as client:
    snapshot = client.read_snapshot(max_capture_duration_seconds=2.0)
    print(snapshot.state, snapshot.capture_duration_seconds)
```

The reads are sequential and use FlightGear's low-rate command channel; they
are not guaranteed to represent one simulator frame. More importantly, the
pinned FlightGear listener calls `bind("", port)`, not an explicit loopback
bind. Its service accepts property writes and built-in commands. The client's
loopback destination does not restrict the server's listening interfaces.
Do not enable `--telnet` on a network-exposed host unless the host firewall
blocks all non-loopback inbound access to the configured TCP port. Inspect
with `ss -ltnp 'sport = :5501'`.

References:
- FlightGear manual, network options: https://flightgear.gitlab.io/getstart/release-2024.1/en/getstart-en.pdf
- FlightGear Telnet usage: https://wiki.flightgear.org/Telnet_usage
- FlightGear property protocol source (pinned 2024.1.7 commit):
  https://github.com/FlightGear/flightgear/blob/7241807173248abd838e2ab11337fbc5b2ae20b0/src/Network/propsProtocol.cxx


## Simulator-time freshness check (Dec 13 2026)

The Generic Protocol record now exports `/sim/time/elapsed-sec` as a fifth field alongside latitude, longitude, altitude and true heading. The UDP receiver requires two valid records with increasing simulator elapsed time before treating a sample as a **live/advancing** input. Repeated timestamps (for example, a paused/frozen simulator still emitting UDP packets) are not accepted as live data. Long gaps are discarded and the receiver re-baselines before accepting another normal interval.

For intentional static familiarization only, the CLI exposes `--allow-paused-snapshot`. That opt-in marks the PPI as **PAUSED / STATIC**; it cannot be confused with an advancing live sample. The rendered SVG now reports simulator elapsed time and whether it advanced, separately from the wall-clock packet receive timestamp. This is a freshness/liveness gate, not a guarantee of bounded wall-clock latency or a measured 20 Hz delivery rate; those require runtime measurements on the target FlightGear build.
