#!/usr/bin/env python3
"""Generate a one-shot synthetic FlightGear weather-radar PPI SVG.

FlightGear supplies aircraft position/orientation only. Weather returns come
from the explicitly synthetic instructor scenario JSON passed on the command
line. FlightGear sends one selected-property record per UDP datagram to loopback.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import sys

from flightgear_adapter import load_synthetic_scenario, prepare_scan_inputs
from flightgear_udp import FlightGearUdpClient
from radar import sweep_volume
from render_ppi import render_ppi_svg


def _positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if not math.isfinite(number) or number <= 0.0:
        raise argparse.ArgumentTypeError("must be finite and greater than zero")
    return number


def _port(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("must be between 1 and 65535")
    return number


def _azimuth_step(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer number of degrees") from exc
    if number < 2 or number > 30 or 360 % number:
        raise argparse.ArgumentTypeError(
            "must be 2–30 degrees and divide evenly into 360"
        )
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Render a one-shot SYNTHETIC weather-radar PPI. "
            "FlightGear provides aircraft state only; weather cells come from "
            "an instructor-authored scenario JSON file."
        )
    )
    parser.add_argument("scenario", type=Path, help="synthetic weather scenario JSON")
    parser.add_argument(
        "--output", type=Path, default=Path("weather-radar-training.svg"),
        help="output SVG path (default: weather-radar-training.svg)",
    )
    parser.add_argument("--udp-port", type=_port, default=5511, help="local Generic Protocol UDP port")
    parser.add_argument("--range-km", type=_positive_float, default=40.0)
    parser.add_argument("--gate-m", type=_positive_float, default=500.0)
    parser.add_argument("--tilt-deg", type=float, default=0.0)
    parser.add_argument("--azimuth-step-deg", type=_azimuth_step, default=5)
    parser.add_argument("--udp-timeout-s", type=_positive_float, default=5.0)
    parser.add_argument(
        "--allow-paused-snapshot",
        action="store_true",
        help="allow one static packet when the simulator clock is paused; output is labelled PAUSED / STATIC",
    )
    parser.add_argument("--size-px", type=int, choices=range(400, 2401), default=900)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if not math.isfinite(args.tilt_deg) or not -30.0 <= args.tilt_deg <= 30.0:
        build_parser().error("--tilt-deg must be finite and between -30 and 30")

    try:
        scenario = load_synthetic_scenario(args.scenario)
        with FlightGearUdpClient(port=args.udp_port, timeout_seconds=args.udp_timeout_s) as client:
            snapshot = client.read_snapshot(
                timeout_seconds=args.udp_timeout_s,
                require_advancing_sim_time=not args.allow_paused_snapshot,
            )

        max_range_m = args.range_km * 1000.0
        cells, config = prepare_scan_inputs(
            scenario,
            snapshot.state,
            tilt_deg=args.tilt_deg,
            max_range_m=max_range_m,
            gate_size_m=args.gate_m,
        )
        azimuths = range(-180, 180, args.azimuth_step_deg)
        sweep = sweep_volume(cells, config, azimuths)
        svg = render_ppi_svg(
            sweep,
            scenario_id=scenario.scenario_id,
            scenario_created_at_utc=scenario.created_at_utc,
            heading_deg_true=snapshot.state.heading_deg_true,
            own_altitude_m=snapshot.state.altitude_m,
            max_range_m=max_range_m,
            aircraft_snapshot_at_utc=snapshot.received_at_utc,
            simulation_time_elapsed_s=snapshot.state.sim_time_elapsed_s,
            simulation_time_advanced=snapshot.sim_time_advanced,
            size_px=args.size_px,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding="utf-8")
    except (OSError, ValueError, KeyError, RuntimeError, TimeoutError) as exc:
        print(f"weather PPI generation failed: {exc}", file=sys.stderr)
        return 2

    echo_count = sum(
        1 for _offset, gates in sweep for gate in gates if gate.echo is not None
    )
    print("SYNTHETIC TRAINING ONLY")
    print(f"Scenario: {scenario.scenario_id}")
    print(f"Source: {scenario.source} ({len(cells)} instructor-defined cells)")
    print(f"Aircraft snapshot received: {snapshot.received_at_utc}")
    print(f"Simulator elapsed time: {snapshot.state.sim_time_elapsed_s:.3f}s")
    print("Simulator clock advancing: " + ("yes" if snapshot.sim_time_advanced else "no (explicit paused snapshot)"))
    print(f"Loopback UDP receive wait: {snapshot.receive_wait_seconds:.3f}s")
    print(f"Sweep: {len(sweep)} cuts at {args.azimuth_step_deg}° spacing")
    print(f"Echo gates: {echo_count}")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
