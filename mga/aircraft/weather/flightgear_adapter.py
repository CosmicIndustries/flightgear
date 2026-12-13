"""Geographic adapter for instructor-authored synthetic FlightGear radar scenarios.

FlightGear's stock weather properties do not expose a spatial dBZ volume.
This adapter accepts only explicitly labelled synthetic scenarios, converts
geodetic storm cells to aircraft-centred ENU coordinates, and builds the
reference radar scan from a FlightGear property snapshot. It never treats
rain-norm or snow-norm as radar reflectivity.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
from typing import Any, Mapping, Tuple

from radar import RadarConfig, StormCell

_WGS84_A_M = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_E2 = _WGS84_F * (2.0 - _WGS84_F)
_FEET_TO_METERS = 0.3048

_FLIGHTGEAR_PROPERTIES = {
    "latitude_deg": "/position/latitude-deg",
    "longitude_deg": "/position/longitude-deg",
    "altitude_ft": "/position/altitude-ft",
    "heading_deg_true": "/orientation/heading-deg",
}


def _finite_number(name: str, value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, not a boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True)
class FlightGearState:
    """One coherent FlightGear position/orientation property snapshot."""

    latitude_deg: float
    longitude_deg: float
    altitude_m: float
    heading_deg_true: float
    sim_time_elapsed_s: float | None = None

    def __post_init__(self) -> None:
        lat = _finite_number("latitude_deg", self.latitude_deg)
        lon = _finite_number("longitude_deg", self.longitude_deg)
        _finite_number("altitude_m", self.altitude_m)
        _finite_number("heading_deg_true", self.heading_deg_true)
        if self.sim_time_elapsed_s is not None:
            sim_time = _finite_number("sim_time_elapsed_s", self.sim_time_elapsed_s)
            if sim_time < 0.0:
                raise ValueError("sim_time_elapsed_s must be non-negative")
            object.__setattr__(self, "sim_time_elapsed_s", sim_time)
        if not -90.0 <= lat <= 90.0:
            raise ValueError("latitude_deg must be between -90 and 90")
        if not -180.0 <= lon <= 180.0:
            raise ValueError("longitude_deg must be between -180 and 180")
        object.__setattr__(self, "latitude_deg", lat)
        object.__setattr__(self, "longitude_deg", lon)
        object.__setattr__(self, "altitude_m", _finite_number("altitude_m", self.altitude_m))
        object.__setattr__(
            self, "heading_deg_true",
            _finite_number("heading_deg_true", self.heading_deg_true),
        )

    @classmethod
    def from_properties(cls, properties: Mapping[str, Any]) -> "FlightGearState":
        """Build from one property-tree snapshot; FlightGear altitude is feet MSL."""
        missing = [
            path for path in _FLIGHTGEAR_PROPERTIES.values()
            if path not in properties
        ]
        if missing:
            raise KeyError("missing FlightGear properties: " + ", ".join(missing))
        sim_time = properties.get("/sim/time/elapsed-sec")
        return cls(
            latitude_deg=_finite_number(
                "latitude_deg", properties[_FLIGHTGEAR_PROPERTIES["latitude_deg"]]
            ),
            longitude_deg=_finite_number(
                "longitude_deg", properties[_FLIGHTGEAR_PROPERTIES["longitude_deg"]]
            ),
            altitude_m=_finite_number(
                "altitude_ft", properties[_FLIGHTGEAR_PROPERTIES["altitude_ft"]]
            ) * _FEET_TO_METERS,
            heading_deg_true=_finite_number(
                "heading_deg_true",
                properties[_FLIGHTGEAR_PROPERTIES["heading_deg_true"]],
            ),
            sim_time_elapsed_s=(
                _finite_number("sim_time_elapsed_s", sim_time)
                if sim_time is not None else None
            ),
        )


@dataclass(frozen=True)
class GeographicStormCell:
    """Synthetic WGS-84 cell; altitudes are metres MSL and radius is horizontal."""

    latitude_deg: float
    longitude_deg: float
    radius_m: float
    base_altitude_m: float
    top_altitude_m: float
    reflectivity_dbz: float
    attenuation_db_per_km: float = 0.0
    hydrometeor: str = "rain"
    cell_id: str = "cell"

    def __post_init__(self) -> None:
        lat = _finite_number("latitude_deg", self.latitude_deg)
        lon = _finite_number("longitude_deg", self.longitude_deg)
        radius = _finite_number("radius_m", self.radius_m)
        base = _finite_number("base_altitude_m", self.base_altitude_m)
        top = _finite_number("top_altitude_m", self.top_altitude_m)
        reflectivity = _finite_number("reflectivity_dbz", self.reflectivity_dbz)
        attenuation = _finite_number(
            "attenuation_db_per_km", self.attenuation_db_per_km
        )
        if not -90.0 <= lat <= 90.0:
            raise ValueError("storm latitude must be between -90 and 90")
        if not -180.0 <= lon <= 180.0:
            raise ValueError("storm longitude must be between -180 and 180")
        if radius <= 0.0:
            raise ValueError("storm radius must be greater than zero")
        if top <= base:
            raise ValueError("storm top must be above its base")
        if not -20.0 <= reflectivity <= 80.0:
            raise ValueError("reflectivity_dbz must be between -20 and 80")
        if attenuation < 0.0:
            raise ValueError("attenuation must be non-negative")
        if not isinstance(self.hydrometeor, str) or self.hydrometeor not in {"rain", "snow", "hail", "mixed"}:
            raise ValueError("unsupported hydrometeor class")
        if not isinstance(self.cell_id, str) or not self.cell_id.strip():
            raise ValueError("cell_id must be a non-empty string")
        for name, value in (
            ("latitude_deg", lat), ("longitude_deg", lon), ("radius_m", radius),
            ("base_altitude_m", base), ("top_altitude_m", top),
            ("reflectivity_dbz", reflectivity),
            ("attenuation_db_per_km", attenuation),
        ):
            object.__setattr__(self, name, value)


@dataclass(frozen=True)
class SyntheticWeatherScenario:
    """Versioned and timestamped training volume, never an observed weather feed."""

    scenario_id: str
    created_at_utc: str
    cells: Tuple[GeographicStormCell, ...]
    description: str = ""
    source: str = "synthetic"
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.scenario_id, str) or not self.scenario_id.strip():
            raise ValueError("scenario_id must be a non-empty string")
        if self.source != "synthetic":
            raise ValueError("only source='synthetic' scenarios are accepted")
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version != 1
        ):
            raise ValueError("unsupported weather scenario schema_version")
        if not isinstance(self.description, str):
            raise ValueError("description must be a string")
        if not isinstance(self.cells, tuple) or any(
            not isinstance(cell, GeographicStormCell) for cell in self.cells
        ):
            raise ValueError("cells must be a tuple of GeographicStormCell values")
        try:
            parsed = datetime.fromisoformat(self.created_at_utc.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise ValueError("created_at_utc must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
            raise ValueError("created_at_utc must include a UTC timezone")

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> "SyntheticWeatherScenario":
        if not isinstance(payload, Mapping):
            raise ValueError("scenario JSON root must be an object")
        allowed = {
            "schema_version", "source", "scenario_id", "created_at_utc",
            "description", "cells",
        }
        unknown = set(payload) - allowed
        if unknown:
            raise ValueError("unknown scenario fields: " + ", ".join(sorted(unknown)))
        required = {"schema_version", "source", "scenario_id", "created_at_utc", "cells"}
        missing = required - set(payload)
        if missing:
            raise ValueError("missing scenario fields: " + ", ".join(sorted(missing)))
        raw_cells = payload["cells"]
        if not isinstance(raw_cells, list):
            raise ValueError("cells must be a JSON array")

        allowed_cell = {
            "latitude_deg", "longitude_deg", "radius_m", "base_altitude_m",
            "top_altitude_m", "reflectivity_dbz", "attenuation_db_per_km",
            "hydrometeor", "cell_id",
        }
        required_cell = {
            "latitude_deg", "longitude_deg", "radius_m", "base_altitude_m",
            "top_altitude_m", "reflectivity_dbz",
        }
        cells = []
        for index, raw in enumerate(raw_cells):
            if not isinstance(raw, Mapping):
                raise ValueError(f"cells[{index}] must be an object")
            extra = set(raw) - allowed_cell
            missing_cell = required_cell - set(raw)
            if extra:
                raise ValueError(
                    f"unknown cells[{index}] fields: " + ", ".join(sorted(extra))
                )
            if missing_cell:
                raise ValueError(
                    f"missing cells[{index}] fields: " + ", ".join(sorted(missing_cell))
                )
            cells.append(GeographicStormCell(**raw))

        return cls(
            scenario_id=payload["scenario_id"],
            created_at_utc=payload["created_at_utc"],
            cells=tuple(cells),
            description=payload.get("description", ""),
            source=payload["source"],
            schema_version=payload["schema_version"],
        )


def load_synthetic_scenario(path: str | Path) -> SyntheticWeatherScenario:
    """Load a strict UTF-8 JSON training scenario from disk."""
    with Path(path).open("r", encoding="utf-8") as stream:
        payload = json.load(stream)
    return SyntheticWeatherScenario.from_mapping(payload)


def _ecef_at_sea_level(latitude_deg: float, longitude_deg: float) -> Tuple[float, float, float]:
    lat = math.radians(latitude_deg)
    lon = math.radians(longitude_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    radius = _WGS84_A_M / math.sqrt(1.0 - _WGS84_E2 * sin_lat * sin_lat)
    return (
        radius * cos_lat * math.cos(lon),
        radius * cos_lat * math.sin(lon),
        radius * (1.0 - _WGS84_E2) * sin_lat,
    )


def geographic_to_local_enu(
    origin_latitude_deg: float,
    origin_longitude_deg: float,
    point_latitude_deg: float,
    point_longitude_deg: float,
) -> Tuple[float, float]:
    """Convert a WGS-84 point to local east/north metres at the aircraft.

    ECEF deltas handle longitude wrap at the antimeridian. Vertical cell and
    aircraft altitudes remain separate metres-MSL values in the radar solver.
    """
    origin_latitude_deg = _finite_number("origin latitude", origin_latitude_deg)
    origin_longitude_deg = _finite_number("origin longitude", origin_longitude_deg)
    point_latitude_deg = _finite_number("point latitude", point_latitude_deg)
    point_longitude_deg = _finite_number("point longitude", point_longitude_deg)
    for name, latitude in (
        ("origin", origin_latitude_deg), ("point", point_latitude_deg)
    ):
        if not -90.0 <= latitude <= 90.0:
            raise ValueError(f"{name} latitude must be between -90 and 90")
    for name, longitude in (
        ("origin", origin_longitude_deg), ("point", point_longitude_deg)
    ):
        if not -180.0 <= longitude <= 180.0:
            raise ValueError(f"{name} longitude must be between -180 and 180")
    origin = _ecef_at_sea_level(origin_latitude_deg, origin_longitude_deg)
    point = _ecef_at_sea_level(point_latitude_deg, point_longitude_deg)
    dx, dy, dz = (point[i] - origin[i] for i in range(3))
    lat0 = math.radians(origin_latitude_deg)
    lon0 = math.radians(origin_longitude_deg)
    east = -math.sin(lon0) * dx + math.cos(lon0) * dy
    north = (
        -math.sin(lat0) * math.cos(lon0) * dx
        - math.sin(lat0) * math.sin(lon0) * dy
        + math.cos(lat0) * dz
    )
    return east, north


def localize_scenario(
    scenario: SyntheticWeatherScenario, aircraft: FlightGearState
) -> Tuple[StormCell, ...]:
    """Transform geographic scenario cells into the radar solver's local ENU frame."""
    localized = []
    for cell in scenario.cells:
        east, north = geographic_to_local_enu(
            aircraft.latitude_deg, aircraft.longitude_deg,
            cell.latitude_deg, cell.longitude_deg,
        )
        localized.append(
            StormCell(
                east_m=east,
                north_m=north,
                radius_m=cell.radius_m,
                base_altitude_m=cell.base_altitude_m,
                top_altitude_m=cell.top_altitude_m,
                reflectivity_dbz=cell.reflectivity_dbz,
                attenuation_db_per_km=cell.attenuation_db_per_km,
                hydrometeor=cell.hydrometeor,
                cell_id=cell.cell_id,
            )
        )
    return tuple(localized)


def prepare_scan_inputs(
    scenario: SyntheticWeatherScenario,
    aircraft: FlightGearState,
    *,
    azimuth_offset_deg: float = 0.0,
    tilt_deg: float = 0.0,
    max_range_m: float = 40000.0,
    gate_size_m: float = 500.0,
    horizontal_beamwidth_deg: float = 3.0,
    vertical_beamwidth_deg: float = 3.0,
) -> Tuple[Tuple[StormCell, ...], RadarConfig]:
    """Return localized synthetic cells and scan settings for one FlightGear frame.

    Keep scenario_id, source and created_at_utc attached to each rendered frame
    so the display can label its mode as SYNTHETIC and show the scenario time.
    """
    cells = localize_scenario(scenario, aircraft)
    config = RadarConfig(
        own_altitude_m=aircraft.altitude_m,
        heading_deg_true=aircraft.heading_deg_true,
        azimuth_offset_deg=azimuth_offset_deg,
        tilt_deg=tilt_deg,
        max_range_m=max_range_m,
        gate_size_m=gate_size_m,
        horizontal_beamwidth_deg=horizontal_beamwidth_deg,
        vertical_beamwidth_deg=vertical_beamwidth_deg,
    )
    return cells, config
