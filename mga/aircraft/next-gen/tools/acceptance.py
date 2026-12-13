"""Numerical acceptance helpers for strict steady-state performance tests.

These criteria characterize solver convergence and state stability. They do not
provide real-aircraft performance tolerances; those must be sourced per aircraft.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional


def _slope_per_minute(times: list[float], values: list[float]) -> float:
    mean_t = sum(times) / len(times)
    mean_v = sum(values) / len(values)
    denom = sum((t - mean_t) ** 2 for t in times)
    if denom <= 0.0:
        return math.inf
    slope_per_second = sum((t - mean_t) * (v - mean_v)
                           for t, v in zip(times, values)) / denom
    return slope_per_second * 60.0


def evaluate_steady_window(
    samples: Iterable[tuple[float, float, float, float]],
    *,
    duration_s: float = 60.0,
    max_sample_gap_s: float = 2.0,
    max_mach_span: float = 0.02,
    max_mach_drift_per_min: float = 0.005,
    max_altitude_span_ft: float = 500.0,
    max_altitude_drift_fpm: float = 100.0,
    max_qbar_relative_span: float = 0.025,
    minimum_samples: int = 50,
) -> Optional[dict[str, float]]:
    """Return a steady-window summary or None.

    Samples are (simulation_time_s, Mach, pressure_altitude_ft, qbar_psf).
    Every sample must be finite, correctly ordered, and sufficiently close in
    time. Mach, altitude and dynamic pressure must all settle simultaneously.
    """
    rows = list(samples)
    if len(rows) < minimum_samples:
        return None
    if any(len(row) != 4 or not all(math.isfinite(v) for v in row) for row in rows):
        return None
    if any(rows[i][0] <= rows[i - 1][0] for i in range(1, len(rows))):
        return None
    if any(rows[i][0] - rows[i - 1][0] > max_sample_gap_s for i in range(1, len(rows))):
        return None
    if rows[-1][0] - rows[0][0] < duration_s:
        return None

    # Evaluate complete trailing windows. Keep the highest qualifying mean Mach,
    # not a transient maximum. Each window must cover the required duration.
    candidates = []
    end_index = len(rows) - 1
    for end in range(minimum_samples - 1, end_index + 1):
        t_end = rows[end][0]
        start = end
        while start > 0 and rows[start - 1][0] >= t_end - duration_s:
            start -= 1
        window = rows[start:end + 1]
        if len(window) < minimum_samples or window[-1][0] - window[0][0] < duration_s * 0.98:
            continue

        times = [r[0] for r in window]
        mach = [r[1] for r in window]
        altitude = [r[2] for r in window]
        qbar = [r[3] for r in window]
        qbar_mean = sum(qbar) / len(qbar)
        qbar_span = (max(qbar) - min(qbar)) / max(abs(qbar_mean), 1.0)

        mach_drift = _slope_per_minute(times, mach)
        altitude_drift = _slope_per_minute(times, altitude)
        if max(mach) - min(mach) > max_mach_span:
            continue
        if abs(mach_drift) > max_mach_drift_per_min:
            continue
        if max(altitude) - min(altitude) > max_altitude_span_ft:
            continue
        if abs(altitude_drift) > max_altitude_drift_fpm:
            continue
        if qbar_span > max_qbar_relative_span:
            continue

        candidates.append({
            "start_time_s": times[0],
            "end_time_s": times[-1],
            "duration_s": times[-1] - times[0],
            "mean_mach": sum(mach) / len(mach),
            "mach_span": max(mach) - min(mach),
            "mach_drift_per_min": mach_drift,
            "mean_altitude_ft": sum(altitude) / len(altitude),
            "altitude_span_ft": max(altitude) - min(altitude),
            "altitude_drift_fpm": altitude_drift,
            "mean_qbar_psf": qbar_mean,
            "qbar_relative_span": qbar_span,
            "sample_count": float(len(window)),
        })

    if not candidates:
        return None
    return max(candidates, key=lambda item: item["mean_mach"])
