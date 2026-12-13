"""Deterministic reference model for a simple airborne weather-radar sweep.

This module is deliberately independent of FlightGear and uses a local ENU
coordinate frame centred on the aircraft: east/north in metres and altitude
in metres MSL. It samples explicit storm-cell volumes; cloud layers and
FlightGear's scalar rain-norm property are not treated as radar reflectivity.

The solver is a training/reference model, not a calibrated or certified radar.
It omits terrain clutter, refractivity, antenna stabilization, polarization,
hydrometeor microphysics, side lobes and a full pulse/Doppler model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Optional, Tuple


@dataclass(frozen=True)
class StormCell:
    """Synthetic precipitation cell in the aircraft-centred local ENU frame."""

    east_m: float
    north_m: float
    radius_m: float
    base_altitude_m: float
    top_altitude_m: float
    reflectivity_dbz: float
    attenuation_db_per_km: float = 0.0
    hydrometeor: str = "rain"
    cell_id: str = "cell"

    def __post_init__(self) -> None:
        numeric = (
            self.east_m, self.north_m, self.radius_m, self.base_altitude_m,
            self.top_altitude_m, self.reflectivity_dbz,
            self.attenuation_db_per_km,
        )
        if not all(math.isfinite(float(value)) for value in numeric):
            raise ValueError("storm-cell numeric fields must be finite")
        if self.radius_m <= 0:
            raise ValueError("storm-cell radius must be greater than zero")
        if self.top_altitude_m <= self.base_altitude_m:
            raise ValueError("storm-cell top must be above its base")
        if not -20.0 <= self.reflectivity_dbz <= 80.0:
            raise ValueError("reflectivity_dbz must be between -20 and 80")
        if self.attenuation_db_per_km < 0:
            raise ValueError("attenuation_db_per_km must be non-negative")
        if self.hydrometeor not in {"rain", "snow", "hail", "mixed"}:
            raise ValueError("unsupported hydrometeor class")
        if not self.cell_id:
            raise ValueError("cell_id must not be empty")


@dataclass(frozen=True)
class RadarConfig:
    """Aircraft and antenna settings for one azimuth cut."""

    own_altitude_m: float
    heading_deg_true: float
    azimuth_offset_deg: float
    tilt_deg: float
    max_range_m: float
    gate_size_m: float = 500.0
    horizontal_beamwidth_deg: float = 3.0
    vertical_beamwidth_deg: float = 3.0

    def __post_init__(self) -> None:
        values = (
            self.own_altitude_m, self.heading_deg_true, self.azimuth_offset_deg,
            self.tilt_deg, self.max_range_m, self.gate_size_m,
            self.horizontal_beamwidth_deg, self.vertical_beamwidth_deg,
        )
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError("radar settings must be finite")
        if self.max_range_m <= 0 or self.gate_size_m <= 0:
            raise ValueError("range and gate size must be greater than zero")
        if not 0.0 < self.horizontal_beamwidth_deg < 30.0:
            raise ValueError("horizontal beamwidth must be between 0 and 30 degrees")
        if not 0.0 < self.vertical_beamwidth_deg < 30.0:
            raise ValueError("vertical beamwidth must be between 0 and 30 degrees")
        if not -30.0 <= self.tilt_deg <= 30.0:
            raise ValueError("tilt must be between -30 and 30 degrees")


@dataclass(frozen=True)
class RadarReturn:
    """Strongest precipitation return in one range gate."""

    gate_index: int
    range_start_m: float
    range_end_m: float
    range_center_m: float
    received_reflectivity_dbz: float
    hydrometeor: str
    source_cell_id: str
    two_way_attenuation_db: float

    @property
    def category(self) -> str:
        value = self.received_reflectivity_dbz
        if value < 20.0:
            return "weak"
        if value < 30.0:
            return "light"
        if value < 40.0:
            return "moderate"
        return "strong"


@dataclass(frozen=True)
class RadarGate:
    gate_index: int
    range_start_m: float
    range_end_m: float
    range_center_m: float
    echo: Optional[RadarReturn]


def _beam_geometry(config: RadarConfig) -> Tuple[float, float, float, float]:
    """Return beam unit (east,north), horizontal half-width tangent, vertical."""
    azimuth = math.radians(
        (config.heading_deg_true + config.azimuth_offset_deg) % 360.0
    )
    return (
        math.sin(azimuth),
        math.cos(azimuth),
        math.tan(math.radians(config.horizontal_beamwidth_deg / 2.0)),
        math.tan(math.radians(config.vertical_beamwidth_deg / 2.0)),
    )


def _cell_chord(
    cell: StormCell,
    unit_east: float,
    unit_north: float,
    margin_m: float = 0.0,
) -> Optional[Tuple[float, float, float]]:
    """Return along-beam entry, exit and cross-track offset for a circular cell.

    margin_m expands the cell by the beam's cross-range footprint for echo
    detection. Attenuation uses the unexpanded cell so off-axis beam width does
    not falsely lengthen the path through precipitation.
    """
    cross = cell.east_m * unit_north - cell.north_m * unit_east
    effective_radius = cell.radius_m + margin_m
    if abs(cross) >= effective_radius:
        return None
    along = cell.east_m * unit_east + cell.north_m * unit_north
    half_chord = math.sqrt(max(0.0, effective_radius**2 - cross**2))
    entry = along - half_chord
    exit_ = along + half_chord
    if exit_ <= 0.0:
        return None
    return max(0.0, entry), exit_, cross


def _vertical_intersects(
    cell: StormCell, sample_range_m: float, config: RadarConfig, vertical_tan: float
) -> bool:
    beam_center = config.own_altitude_m + sample_range_m * math.tan(
        math.radians(config.tilt_deg)
    )
    half_height = max(1.0, sample_range_m * vertical_tan)
    return (
        beam_center + half_height >= cell.base_altitude_m
        and beam_center - half_height <= cell.top_altitude_m
    )


def _path_length_before(
    cell: StormCell,
    range_m: float,
    unit_east: float,
    unit_north: float,
    config: RadarConfig,
    vertical_tan: float,
) -> float:
    chord = _cell_chord(cell, unit_east, unit_north)
    if chord is None:
        return 0.0
    entry, exit_, _cross = chord
    start = max(0.0, entry)
    end = min(range_m, exit_)
    if end <= start:
        return 0.0
    midpoint = (start + end) * 0.5
    if not _vertical_intersects(cell, midpoint, config, vertical_tan):
        return 0.0
    return end - start


def scan_azimuth(
    cells: Iterable[StormCell], config: RadarConfig
) -> Tuple[RadarGate, ...]:
    """Sample one deterministic azimuth cut through explicit storm volumes.

    The antenna uses heading plus relative azimuth. Each range gate tests for
    overlap between the beam footprint and each cylindrical cell. The strongest
    received dBZ wins. Attenuation is integrated through every intersected cell
    before the return gate and applied twice (outbound and return path).

    This is a deliberately bounded training approximation; it does not model
    terrain or ground clutter and must be labelled synthetic when fed synthetic
    cells.
    """
    volume = tuple(cells)
    unit_east, unit_north, horizontal_tan, vertical_tan = _beam_geometry(config)
    gate_count = math.ceil(config.max_range_m / config.gate_size_m)
    gates = []

    for index in range(gate_count):
        start = index * config.gate_size_m
        end = min(config.max_range_m, start + config.gate_size_m)
        center = (start + end) * 0.5
        beam_radius = max(1.0, center * horizontal_tan)
        candidates = []

        for cell in volume:
            chord = _cell_chord(cell, unit_east, unit_north, beam_radius)
            if chord is None:
                continue
            entry, exit_, cross = chord
            if exit_ < start or entry > end:
                continue
            if max(0.0, abs(cross) - cell.radius_m) > beam_radius:
                continue
            sample_range = min(max(center, entry), exit_)
            if not _vertical_intersects(cell, sample_range, config, vertical_tan):
                continue

            attenuation = 0.0
            for path_cell in volume:
                path_m = _path_length_before(
                    path_cell, center, unit_east, unit_north, config, vertical_tan
                )
                attenuation += (
                    2.0 * path_cell.attenuation_db_per_km * path_m / 1000.0
                )
            received = cell.reflectivity_dbz - attenuation
            candidates.append((received, cell, attenuation))

        echo = None
        if candidates:
            received, cell, attenuation = max(candidates, key=lambda item: item[0])
            if received > 0.0:
                echo = RadarReturn(
                    gate_index=index,
                    range_start_m=start,
                    range_end_m=end,
                    range_center_m=center,
                    received_reflectivity_dbz=received,
                    hydrometeor=cell.hydrometeor,
                    source_cell_id=cell.cell_id,
                    two_way_attenuation_db=attenuation,
                )
        gates.append(RadarGate(index, start, end, center, echo))

    return tuple(gates)


def sweep_volume(
    cells: Iterable[StormCell],
    config: RadarConfig,
    azimuth_offsets_deg: Iterable[float],
) -> Tuple[Tuple[float, Tuple[RadarGate, ...]], ...]:
    """Scan a set of relative azimuth cuts, returning stable ordered results."""
    volume = tuple(cells)
    results = []
    for offset in azimuth_offsets_deg:
        if not math.isfinite(float(offset)):
            raise ValueError("azimuth offsets must be finite")
        cut = RadarConfig(
            own_altitude_m=config.own_altitude_m,
            heading_deg_true=config.heading_deg_true,
            azimuth_offset_deg=float(offset),
            tilt_deg=config.tilt_deg,
            max_range_m=config.max_range_m,
            gate_size_m=config.gate_size_m,
            horizontal_beamwidth_deg=config.horizontal_beamwidth_deg,
            vertical_beamwidth_deg=config.vertical_beamwidth_deg,
        )
        results.append((float(offset), scan_azimuth(volume, cut)))
    return tuple(results)
