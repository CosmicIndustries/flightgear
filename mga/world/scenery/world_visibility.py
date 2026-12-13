"""Curvature-aware distance utilities for high-altitude world scenery."""
from __future__ import annotations

import math

MEAN_EARTH_RADIUS_M = 6_371_008.8
KNOT_TO_MPS = 0.5144444444444445


def _finite_nonnegative(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return result


def _finite_positive(name: str, value: float) -> float:
    result = _finite_nonnegative(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be greater than zero")
    return result


def geometric_horizon_m(
    observer_height_agl_m: float,
    target_height_agl_m: float = 0.0,
    *,
    effective_radius_factor: float = 1.0,
) -> float:
    """Observer-to-target line-of-sight limit over a spherical Earth.

    Heights are AGL above a local reference sphere. A factor of 1.0 is pure
    geometry. 4/3 is an optional approximate refraction model; real optical
    visibility depends on weather, wavelength, aerosols and vertical profiles.
    Terrain relief and intervening obstructions are not modelled here.
    """
    observer = _finite_nonnegative("observer_height_agl_m", observer_height_agl_m)
    target = _finite_nonnegative("target_height_agl_m", target_height_agl_m)
    factor = _finite_positive("effective_radius_factor", effective_radius_factor)
    radius = MEAN_EARTH_RADIUS_M * factor

    def tangent(height: float) -> float:
        return math.sqrt(height * (2.0 * radius + height))

    return tangent(observer) + tangent(target)


def forward_lookahead_s(distance_m: float, groundspeed_kt: float) -> float:
    """Time for a given forward range to pass the aircraft at constant groundspeed."""
    distance = _finite_nonnegative("distance_m", distance_m)
    speed = _finite_positive("groundspeed_kt", groundspeed_kt)
    return distance / (speed * KNOT_TO_MPS)


def usable_world_range_m(
    *,
    geometric_horizon_m_value: float,
    atmospheric_visibility_m: float,
    streamed_world_range_m: float,
) -> float:
    """Conservative usable range: geometry, weather and loaded-world range intersect."""
    geometry = _finite_positive("geometric_horizon_m_value", geometric_horizon_m_value)
    atmosphere = _finite_positive("atmospheric_visibility_m", atmospheric_visibility_m)
    streamed = _finite_positive("streamed_world_range_m", streamed_world_range_m)
    return min(geometry, atmosphere, streamed)


if __name__ == "__main__":
    height_m = 100_000.0 * 0.3048
    horizon = geometric_horizon_m(height_m)
    print(f"100,000 ft AGL geometric sea-level horizon: {horizon / 1000:.1f} km")
    print(
        "Time to geometric horizon at 1,000 kt: "
        f"{forward_lookahead_s(horizon, 1000.0) / 60:.1f} min"
    )
