"""SVG PPI renderer for explicitly synthetic weather-radar sweeps.

This is a vector training visualization, not an operational weather display.
It uses relative azimuth (zero is aircraft nose) and the solver's range gates.
"""
from __future__ import annotations

from html import escape
import math
from typing import Sequence, Tuple

from radar import RadarGate

_PALETTE = (
    (20.0, "#55a86b"),
    (30.0, "#d6c84a"),
    (40.0, "#dc873f"),
    (float("inf"), "#c84d4d"),
)


def _number(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _echo_color(dbz: float) -> str:
    for upper, color in _PALETTE:
        if dbz < upper:
            return color
    return _PALETTE[-1][1]


def _polar_xy(
    center: float, radius_px: float, angle_deg: float, max_range_m: float, size_px: int
) -> Tuple[float, float]:
    radius = (radius_px / max_range_m) * (size_px * 0.43)
    angle = math.radians(angle_deg)
    return (
        center + math.sin(angle) * radius,
        center - math.cos(angle) * radius,
    )


def _sector_polygon(
    center: float,
    range_start_m: float,
    range_end_m: float,
    start_angle_deg: float,
    end_angle_deg: float,
    max_range_m: float,
    size_px: int,
) -> str:
    angular_span = end_angle_deg - start_angle_deg
    if angular_span <= 0.0 or angular_span > 180.0:
        raise ValueError("PPI azimuth sectors must be positive and no wider than 180 degrees")

    segments = max(1, math.ceil(angular_span / 2.0))
    points = []
    for i in range(segments + 1):
        angle = start_angle_deg + angular_span * i / segments
        points.append(_polar_xy(center, range_end_m, angle, max_range_m, size_px))
    for i in range(segments, -1, -1):
        angle = start_angle_deg + angular_span * i / segments
        points.append(_polar_xy(center, range_start_m, angle, max_range_m, size_px))
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def render_ppi_svg(
    sweep: Sequence[Tuple[float, Sequence[RadarGate]]],
    *,
    scenario_id: str,
    scenario_created_at_utc: str,
    heading_deg_true: float,
    own_altitude_m: float,
    max_range_m: float,
    aircraft_snapshot_at_utc: str = "",
    simulation_time_elapsed_s: float | None = None,
    simulation_time_advanced: bool | None = None,
    size_px: int = 900,
) -> str:
    """Render an ordered synthetic azimuth sweep to a standalone SVG document.

    Zero degrees is aircraft nose; positive azimuth rotates clockwise (right).
    Azimuth cuts must be sorted and strictly increasing. A full-circle sweep
    can use [-180, -175, ..., 175] or [0, 5, ..., 355].
    """
    if not isinstance(scenario_id, str) or not scenario_id.strip():
        raise ValueError("scenario_id must be a non-empty string")
    if not isinstance(scenario_created_at_utc, str) or not scenario_created_at_utc.strip():
        raise ValueError("scenario_created_at_utc must be a non-empty string")
    if not isinstance(aircraft_snapshot_at_utc, str):
        raise ValueError("aircraft_snapshot_at_utc must be a string")
    if simulation_time_elapsed_s is not None:
        simulation_time_elapsed_s = _number(
            "simulation_time_elapsed_s", simulation_time_elapsed_s
        )
        if simulation_time_elapsed_s < 0.0:
            raise ValueError("simulation_time_elapsed_s must be non-negative")
    if simulation_time_advanced not in (None, True, False):
        raise ValueError("simulation_time_advanced must be a boolean or None")
    heading = _number("heading_deg_true", heading_deg_true) % 360.0
    altitude = _number("own_altitude_m", own_altitude_m)
    max_range = _number("max_range_m", max_range_m)
    if max_range <= 0.0:
        raise ValueError("max_range_m must be greater than zero")
    if not isinstance(size_px, int) or isinstance(size_px, bool) or not 400 <= size_px <= 2400:
        raise ValueError("size_px must be an integer between 400 and 2400")
    if len(sweep) < 2:
        raise ValueError("at least two azimuth cuts are required")

    offsets = [_number("azimuth offset", item[0]) for item in sweep]
    if any(offsets[i] >= offsets[i + 1] for i in range(len(offsets) - 1)):
        raise ValueError("sweep azimuth offsets must be strictly increasing")
    gaps = [offsets[i + 1] - offsets[i] for i in range(len(offsets) - 1)]
    if any(gap > 180.0 for gap in gaps):
        raise ValueError("adjacent azimuth cuts must be no more than 180 degrees apart")

    center = size_px / 2.0
    plot_radius = size_px * 0.43
    if simulation_time_elapsed_s is None:
        clock_label = "Simulator clock: not provided"
    else:
        clock_status = (
            "ADVANCING" if simulation_time_advanced
            else "PAUSED / STATIC" if simulation_time_advanced is False
            else "NOT VERIFIED"
        )
        clock_label = (
            f"Simulator clock: {clock_status} · elapsed "
            f"{simulation_time_elapsed_s:.2f}s"
        )
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size_px}" height="{size_px}" '
        f'viewBox="0 0 {size_px} {size_px}" role="img" '
        f'aria-label="Synthetic weather radar training PPI">',
        f'<title>SYNTHETIC TRAINING ONLY — {escape(scenario_id)}</title>',
        '<rect width="100%" height="100%" fill="#101820"/>',
        f'<circle cx="{center:.2f}" cy="{center:.2f}" r="{plot_radius:.2f}" '
        'fill="#14232a" stroke="#7c9296" stroke-width="1.4"/>',
    ]

    # Range rings and labels are intentionally subdued so returns remain legible.
    for fraction in (0.25, 0.50, 0.75, 1.0):
        radius = plot_radius * fraction
        parts.append(
            f'<circle cx="{center:.2f}" cy="{center:.2f}" r="{radius:.2f}" '
            'fill="none" stroke="#476067" stroke-width="1" stroke-dasharray="3 5"/>'
        )
        label = f"{max_range * fraction / 1000.0:g} km"
        parts.append(
            f'<text x="{center + 5:.2f}" y="{center - radius + 14:.2f}" '
            'fill="#a8b9bb" font-size="12">'
            f'{escape(label)}</text>'
        )

    parts.extend([
        f'<line x1="{center:.2f}" y1="{center - plot_radius:.2f}" '
        f'x2="{center:.2f}" y2="{center + plot_radius:.2f}" '
        'stroke="#476067" stroke-width="1"/>',
        f'<line x1="{center - plot_radius:.2f}" y1="{center:.2f}" '
        f'x2="{center + plot_radius:.2f}" y2="{center:.2f}" '
        'stroke="#476067" stroke-width="1"/>',
    ])

    for index, (offset, gates) in enumerate(sweep):
        if index == 0:
            half = (offsets[1] - offsets[0]) / 2.0
            start_angle, end_angle = offset - half, (offset + offsets[1]) / 2.0
        elif index == len(sweep) - 1:
            start_angle = (offsets[index - 1] + offset) / 2.0
            end_angle = offset + (offset - offsets[index - 1]) / 2.0
        else:
            start_angle = (offsets[index - 1] + offset) / 2.0
            end_angle = (offset + offsets[index + 1]) / 2.0
        if end_angle - start_angle <= 0.0 or end_angle - start_angle > 180.0:
            raise ValueError("invalid azimuth sector bounds")

        for gate in gates:
            echo = gate.echo
            if echo is None:
                continue
            if gate.range_start_m < 0.0 or gate.range_end_m > max_range:
                raise ValueError("range gate exceeds configured maximum range")
            if gate.range_end_m <= gate.range_start_m:
                raise ValueError("range gate must have positive width")
            polygon = _sector_polygon(
                center,
                gate.range_start_m,
                gate.range_end_m,
                start_angle,
                end_angle,
                max_range,
                size_px,
            )
            color = _echo_color(_number(
                "received_reflectivity_dbz", echo.received_reflectivity_dbz
            ))
            cell_id = escape(str(echo.source_cell_id), quote=True)
            parts.append(
                f'<polygon class="echo" data-cell="{cell_id}" data-azimuth="{offset:.2f}" '
                f'points="{polygon}" fill="{color}" fill-opacity="0.88" '
                'stroke="none"><title>'
                f'{escape(str(echo.source_cell_id))}: '
                f'{echo.received_reflectivity_dbz:.1f} synthetic dBZ, '
                f'{escape(echo.hydrometeor)}</title></polygon>'
            )

    # Nose marker points up; bearing numbers are relative to the aircraft.
    parts.extend([
        f'<polygon points="{center:.2f},{center - 13:.2f} '
        f'{center - 7:.2f},{center + 8:.2f} {center + 7:.2f},{center + 8:.2f}" '
        'fill="#f3f5f6" stroke="#101820" stroke-width="1"/>',
        f'<text x="{center:.2f}" y="{center - plot_radius - 18:.2f}" '
        'fill="#e6eeee" font-size="16" text-anchor="middle">NOSE / 0°</text>',
        f'<text x="{center:.2f}" y="{size_px - 32}" fill="#e6eeee" '
        'font-size="13" text-anchor="middle">'
        f'HDG {heading:05.1f}° TRUE · ALT {altitude:.0f} m MSL</text>',
        '<text x="24" y="34" fill="#f3c66d" font-size="19" font-weight="bold">'
        'SYNTHETIC TRAINING ONLY</text>',
        '<text x="24" y="58" fill="#afc2c5" font-size="12">'
        f'Scenario authored: {escape(scenario_id)} · {escape(scenario_created_at_utc)}</text>',
        '<text x="24" y="78" fill="#afc2c5" font-size="11">'
        f'Aircraft snapshot: {escape(aircraft_snapshot_at_utc) or "not supplied"}</text>',
        f'<text x="24" y="98" fill="#afc2c5" font-size="11">{escape(clock_label)}</text>',
        '<text x="24" y="118" fill="#afc2c5" font-size="11">'
        'Illustrative category palette · not calibrated reflectivity display</text>',
        '</svg>',
    ])
    return "\n".join(parts)
