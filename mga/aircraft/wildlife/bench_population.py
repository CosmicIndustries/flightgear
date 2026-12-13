#!/usr/bin/env python3
"""Reproducible ambient-population benchmark for constrained and expanded hosts.

Run from the repository root:
  python3 aircraft/wildlife/bench_population.py --output /tmp/wildlife-bench.json

This measures the Python ambient kernel only. It does not measure FlightGear
rendering, JSBSim, GPU use, weather, cockpit displays or full-board frame time.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import resource
import statistics
import sys
import time
from pathlib import Path

from ambient import (
    AmbientAgent,
    FlockConfig,
    PopulationBudget,
    PopulationBudgetExceeded,
    SpeciesMotionLimits,
    SpatialHash,
    advance_population,
)

SPECIES = "benchmark-bird"
LIMITS = SpeciesMotionLimits(
    max_airspeed_mps=12.0,
    max_acceleration_mps2=4.0,
    max_turn_rate_deg_s=90.0,
    cruise_power_w_per_kg=25.0,
)
CONFIG = FlockConfig(
    neighbor_radius_m=20.0,
    separation_radius_m=4.0,
    separation_weight=1.0,
    alignment_weight=0.5,
    cohesion_weight=0.4,
)


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return math.nan
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    low = int(math.floor(position))
    high = int(math.ceil(position))
    if low == high:
        return ordered[low]
    weight = position - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def cpu_model() -> str | None:
    path = Path("/proc/cpuinfo")
    if not path.exists():
        return None
    try:
        for line in path.read_text(errors="replace").splitlines():
            if line.lower().startswith(("model name", "hardware", "processor")) and ":" in line:
                return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def hardware_metadata() -> dict:
    device_model = None
    device_path = Path("/proc/device-tree/model")
    if device_path.exists():
        try:
            device_model = device_path.read_bytes().rstrip(b"\x00").decode("utf-8", errors="replace")
        except OSError:
            pass
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "hostname": platform.node(),
        "device_tree_model": device_model,
        "cpu_model": cpu_model(),
        "cpu_count": os.cpu_count(),
        "architecture": platform.machine(),
        "system": platform.platform(),
        "python_version": sys.version,
        "max_rss_raw": usage.ru_maxrss,
        "max_rss_units": "platform-dependent resource.getrusage units",
    }


def population(count: int, pattern: str, seed: int) -> tuple[AmbientAgent, ...]:
    rng = random.Random(seed)
    if pattern == "clustered":
        extent = 4.0
    elif pattern == "uniform":
        extent = max(40.0, count ** (1.0 / 3.0) * 35.0)
    elif pattern == "sparse":
        extent = max(100.0, count ** (1.0 / 3.0) * 100.0)
    else:
        raise ValueError(f"unknown distribution: {pattern}")

    agents = []
    for index in range(count):
        if pattern == "sparse":
            # Deliberately spread agents across many cells to expose cell-count
            # and memory costs, rather than allowing a dense cluster.
            x = index * 30.0 + rng.uniform(-1.0, 1.0)
            y = rng.uniform(-extent, extent)
            z = rng.uniform(-extent, extent)
        else:
            x = rng.uniform(-extent, extent)
            y = rng.uniform(-extent, extent)
            z = rng.uniform(-extent, extent)
        heading = rng.uniform(-math.pi, math.pi)
        speed = rng.uniform(4.0, 8.0)
        agents.append(AmbientAgent(
            agent_id=f"agent-{index:06d}",
            species_id=SPECIES,
            position_m=(x, y, z),
            velocity_mps=(speed * math.cos(heading), speed * math.sin(heading), rng.uniform(-0.5, 0.5)),
            mass_kg=0.025,
            energy_j=10000.0,
        ))
    return tuple(agents)


def benchmark_case(
    count: int,
    pattern: str,
    *,
    seed: int,
    repeats: int,
    warmup: int,
    dt: float,
    budget: PopulationBudget,
) -> dict:
    agents = population(count, pattern, seed)
    grid = SpatialHash(CONFIG.neighbor_radius_m)
    grid.rebuild(agents)
    occupied_cells = len(grid._cells)  # diagnostic count for this benchmark report
    timings_ms: list[float] = []
    error = None
    current = agents
    limits = {SPECIES: LIMITS}
    configs = {SPECIES: CONFIG}

    try:
        for _ in range(warmup):
            current = advance_population(
                current, dt_seconds=dt, wind_mps=(1.0, 0.0, 0.0),
                limits_by_species=limits, config_by_species=configs, budget=budget,
            )
        for _ in range(repeats):
            started = time.perf_counter()
            current = advance_population(
                current, dt_seconds=dt, wind_mps=(1.0, 0.0, 0.0),
                limits_by_species=limits, config_by_species=configs, budget=budget,
            )
            timings_ms.append((time.perf_counter() - started) * 1000.0)
    except PopulationBudgetExceeded as exc:
        error = f"budget_exceeded: {exc}"
    except Exception as exc:  # preserve a diagnostic, never turn it into a pass
        error = f"error: {type(exc).__name__}: {exc}"

    return {
        "agents_requested": count,
        "distribution": pattern,
        "occupied_cells_initial": occupied_cells,
        "active_agents_final": sum(1 for agent in current if agent.active),
        "repeats_requested": repeats,
        "samples_recorded": len(timings_ms),
        "mean_ms": statistics.fmean(timings_ms) if timings_ms else None,
        "p50_ms": percentile(timings_ms, 0.50) if timings_ms else None,
        "p95_ms": percentile(timings_ms, 0.95) if timings_ms else None,
        "max_ms": max(timings_ms) if timings_ms else None,
        "error": error,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", default="16,32,64,128,256,512")
    parser.add_argument("--patterns", default="uniform,clustered,sparse")
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--dt", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--output", required=True)
    parser.add_argument("--max-agents", type=int, default=512)
    parser.add_argument("--max-grid-cells", type=int, default=512)
    parser.add_argument("--max-query-cells", type=int, default=27)
    parser.add_argument("--max-candidate-visits", type=int, default=96)
    args = parser.parse_args()

    try:
        counts = [int(value.strip()) for value in args.counts.split(",")]
        patterns = [value.strip() for value in args.patterns.split(",")]
        if not counts or any(value < 1 for value in counts):
            raise ValueError("counts must be positive integers")
        if args.repeats < 1 or args.warmup < 0:
            raise ValueError("repeats must be >= 1 and warmup >= 0")
        if not math.isfinite(args.dt) or not 0.0 < args.dt <= 0.25:
            raise ValueError("dt must be in (0, 0.25]")
        budget = PopulationBudget(
            max_agents=args.max_agents,
            max_grid_cells=args.max_grid_cells,
            max_cells_per_query=args.max_query_cells,
            max_candidate_visits_per_query=args.max_candidate_visits,
        )
    except (TypeError, ValueError) as exc:
        parser.error(str(exc))

    cases = []
    for count in counts:
        for pattern in patterns:
            cases.append(benchmark_case(
                count,
                pattern,
                seed=args.seed + count,
                repeats=args.repeats,
                warmup=args.warmup,
                dt=args.dt,
                budget=budget,
            ))

    result = {
        "schema_version": "1.0.0",
        "benchmark": "cosmic-wildlife-ambient-kernel",
        "evidence_class": "host-measured-python-kernel-only",
        "warning": (
            "Not a FlightGear whole-simulator benchmark. Does not measure graphics, "
            "JSBSim, GPU, cockpit, weather, sound or thermal throttling."
        ),
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": hardware_metadata(),
        "parameters": {
            "seed": args.seed,
            "dt_seconds": args.dt,
            "warmup_frames": args.warmup,
            "measured_frames": args.repeats,
            "population_budget": {
                "max_agents": budget.max_agents,
                "max_grid_cells": budget.max_grid_cells,
                "max_cells_per_query": budget.max_cells_per_query,
                "max_candidate_visits_per_query": budget.max_candidate_visits_per_query,
            },
        },
        "cases": cases,
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    temp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(output)
    print(json.dumps({
        "output": str(output),
        "cases": len(cases),
        "budget_exceeded": sum(1 for case in cases if case["error"] and case["error"].startswith("budget_exceeded:")),
        "errors": sum(1 for case in cases if case["error"] and not case["error"].startswith("budget_exceeded:")),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
