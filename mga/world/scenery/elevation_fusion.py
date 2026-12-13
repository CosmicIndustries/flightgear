"""Datum-aware GNSS, LiDAR, GEDI and SAR elevation fusion primitives.

This module normalizes vertical reference systems and preserves measurement
semantics. It intentionally does not parse LAS/LAZ, HDF5, GeoTIFF or SAR scene
products; format-specific readers must supply validated SurfaceSample records.

Height convention:
  H = h - N
where h is ellipsoidal GNSS height, N is geoid separation, and H is orthometric
height in the selected vertical datum. Do not apply a geoid model to an
incompatible reference frame or treat radar backscatter as an elevation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math
from statistics import median
from typing import Literal, Sequence

Sensor = Literal["gnss", "lidar", "gedi", "sar", "insar", "other"]
Measurement = Literal[
    "gnss_control",
    "lidar_ground",
    "lidar_canopy_top",
    "lidar_canopy_height",
    "gedi_ground_elevation",
    "gedi_canopy_height",
    "sar_bare_earth_dem",
    "sar_surface_elevation",
    "sar_backscatter",
    "insar_surface_elevation",
]
HeightKind = Literal["ellipsoidal", "orthometric", "above_ground", "not_height"]


def _finite(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _positive(name: str, value: float) -> float:
    result = _finite(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be greater than zero")
    return result


@dataclass(frozen=True)
class VerticalReference:
    """Vertical reference metadata attached to every height observation."""

    kind: HeightKind
    datum: str
    reference_frame: str
    geoid_model: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("ellipsoidal", "orthometric", "above_ground", "not_height"):
            raise ValueError("unsupported height kind")
        if not self.datum.strip() or not self.reference_frame.strip():
            raise ValueError("vertical datum and reference frame are required")
        if self.kind == "ellipsoidal" and not self.reference_frame.strip():
            raise ValueError("ellipsoidal heights require a reference frame")


@dataclass(frozen=True)
class SurfaceSample:
    """One georeferenced vertical observation with sensor semantics and provenance."""

    sample_id: str
    x_m: float
    y_m: float
    height_m: float
    sensor: Sensor
    measurement: Measurement
    vertical_reference: VerticalReference
    uncertainty_m: float
    acquisition_date: str
    source_id: str
    geoid_separation_m: float | None = None
    quality_score: float = 1.0

    def __post_init__(self) -> None:
        if not self.sample_id.strip() or not self.source_id.strip():
            raise ValueError("sample_id and source_id are required")
        object.__setattr__(self, "x_m", _finite("x_m", self.x_m))
        object.__setattr__(self, "y_m", _finite("y_m", self.y_m))
        object.__setattr__(self, "height_m", _finite("height_m", self.height_m))
        object.__setattr__(self, "uncertainty_m", _positive("uncertainty_m", self.uncertainty_m))
        score = _finite("quality_score", self.quality_score)
        if not 0.0 <= score <= 1.0:
            raise ValueError("quality_score must be in [0, 1]")
        object.__setattr__(self, "quality_score", score)
        try:
            date.fromisoformat(self.acquisition_date)
        except ValueError as exc:
            raise ValueError("acquisition_date must be ISO YYYY-MM-DD") from exc
        if self.geoid_separation_m is not None:
            object.__setattr__(
                self, "geoid_separation_m",
                _finite("geoid_separation_m", self.geoid_separation_m),
            )
        if self.measurement == "gnss_control" and self.sensor != "gnss":
            raise ValueError("gnss_control observations must originate from GNSS")
        if self.measurement.startswith("lidar_") and self.sensor != "lidar":
            raise ValueError("lidar measurement labels require the LiDAR sensor")
        if self.measurement.startswith("gedi_") and self.sensor != "gedi":
            raise ValueError("GEDI measurement labels require the GEDI sensor")
        if self.measurement.startswith("sar_") and self.sensor != "sar":
            raise ValueError("SAR measurement labels require the SAR sensor")
        if self.measurement.startswith("insar_") and self.sensor != "insar":
            raise ValueError("InSAR measurement labels require the InSAR sensor")


@dataclass(frozen=True)
class NormalizedHeight:
    sample_id: str
    x_m: float
    y_m: float
    height_m: float
    target_vertical_datum: str
    uncertainty_m: float
    sensor: Sensor
    measurement: Measurement
    acquisition_date: str
    source_id: str
    quality_score: float


@dataclass(frozen=True)
class VerticalBiasCorrection:
    source_sensor: Sensor
    source_id: str
    target_vertical_datum: str
    bias_to_add_m: float
    robust_mad_m: float
    matched_control_count: int
    max_match_distance_m: float
    method: str = "median(gnss_control_height - source_ground_height)"

    def apply(self, height: NormalizedHeight) -> NormalizedHeight:
        if height.sensor != self.source_sensor or height.source_id != self.source_id:
            raise ValueError("bias correction can only be applied to its matching source")
        if height.target_vertical_datum != self.target_vertical_datum:
            raise ValueError("bias correction vertical datum does not match")
        return NormalizedHeight(
            sample_id=height.sample_id,
            x_m=height.x_m,
            y_m=height.y_m,
            height_m=height.height_m + self.bias_to_add_m,
            target_vertical_datum=height.target_vertical_datum,
            uncertainty_m=math.hypot(height.uncertainty_m, self.robust_mad_m),
            sensor=height.sensor,
            measurement=height.measurement,
            acquisition_date=height.acquisition_date,
            source_id=height.source_id,
            quality_score=height.quality_score,
        )


@dataclass(frozen=True)
class CanopyHeightEstimate:
    x_m: float
    y_m: float
    canopy_height_m: float
    uncertainty_m: float
    target_vertical_datum: str
    ground_sample_id: str
    canopy_sample_id: str
    source_summary: str


GROUND_MEASUREMENTS = {
    "lidar_ground",
    "gedi_ground_elevation",
    "sar_bare_earth_dem",
    "insar_surface_elevation",
}
CANOPY_HEIGHT_MEASUREMENTS = {
    "lidar_canopy_height",
    "gedi_canopy_height",
}
CANOPY_TOP_MEASUREMENTS = {"lidar_canopy_top"}
UNSAFE_AS_GROUND = {"sar_surface_elevation", "sar_backscatter"}


def normalize_height(
    sample: SurfaceSample,
    *,
    target_vertical_datum: str,
    target_reference_frame: str,
    required_geoid_model: str | None = None,
) -> NormalizedHeight:
    """Convert only when the reference transformation is explicitly known.

    Orthometric samples must already use the target vertical datum. Ellipsoidal
    samples can be converted only when a matching geoid separation and matching
    reference frame/model are supplied. We intentionally do not guess between
    NAVD88, NGVD29, EGM96, EGM2008, ITRF or generic WGS84.
    """
    ref = sample.vertical_reference
    value = sample.height_m
    if ref.kind == "not_height":
        raise ValueError("backscatter or non-height quantities cannot be normalized as elevation")
    if ref.kind == "above_ground":
        raise ValueError("above-ground heights are not orthometric terrain elevations")

    if ref.kind == "orthometric":
        if ref.datum != target_vertical_datum:
            raise ValueError(
                f"orthometric datum mismatch: {ref.datum} != {target_vertical_datum}; "
                "an explicit vertical-datum grid transformation is required"
            )
        return NormalizedHeight(
            sample.sample_id, sample.x_m, sample.y_m, value,
            target_vertical_datum, sample.uncertainty_m, sample.sensor,
            sample.measurement, sample.acquisition_date, sample.source_id,
            sample.quality_score,
        )

    if ref.kind == "ellipsoidal":
        if ref.reference_frame != target_reference_frame:
            raise ValueError(
                f"GNSS/reference-frame mismatch: {ref.reference_frame} != {target_reference_frame}"
            )
        if not required_geoid_model or ref.geoid_model != required_geoid_model:
            raise ValueError("matching geoid model must be explicitly declared")
        if sample.geoid_separation_m is None:
            raise ValueError("geoid separation N is required for ellipsoid-to-orthometric conversion")
        # H = h - N. Uncertainty of the geoid surface contributes to the final
        # vertical error budget; the caller must include it in uncertainty_m.
        value = value - sample.geoid_separation_m
        return NormalizedHeight(
            sample.sample_id, sample.x_m, sample.y_m, value,
            target_vertical_datum, sample.uncertainty_m, sample.sensor,
            sample.measurement, sample.acquisition_date, sample.source_id,
            sample.quality_score,
        )
    raise ValueError(f"unsupported vertical reference kind: {ref.kind}")


def require_ground_elevation(sample: SurfaceSample) -> None:
    """Fail closed when a surface return/backscatter is mistaken for bare earth."""
    if sample.measurement in UNSAFE_AS_GROUND:
        raise ValueError(
            f"{sample.measurement} is not a bare-earth ground measurement"
        )
    if sample.measurement not in GROUND_MEASUREMENTS and sample.measurement != "gnss_control":
        raise ValueError(f"{sample.measurement} is not an accepted ground-elevation class")


def estimate_ground_bias(
    *,
    gnss_controls: Sequence[NormalizedHeight],
    source_ground: Sequence[NormalizedHeight],
    source_sensor: Sensor,
    source_id: str,
    target_vertical_datum: str,
    max_match_distance_m: float = 3.0,
    minimum_controls: int = 3,
) -> VerticalBiasCorrection:
    """Estimate robust vertical bias using nearby GNSS controls.

    Each control matches at most one source point, and each source point is
    used once. Corrections are returned for explicit review; this function
    never modifies a DEM or automatically shifts samples.
    """
    max_distance = _positive("max_match_distance_m", max_match_distance_m)
    if minimum_controls < 3:
        raise ValueError("minimum_controls must be at least three")
    controls = [x for x in gnss_controls if x.measurement == "gnss_control"]
    sources = [
        x for x in source_ground
        if x.sensor == source_sensor and x.source_id == source_id
        and x.measurement in GROUND_MEASUREMENTS
    ]
    if any(x.target_vertical_datum != target_vertical_datum for x in controls + sources):
        raise ValueError("all controls and source points must be in the target vertical datum")

    used_source_ids: set[str] = set()
    residuals: list[float] = []
    for control in controls:
        candidates = []
        for source in sources:
            if source.sample_id in used_source_ids:
                continue
            distance = math.hypot(control.x_m - source.x_m, control.y_m - source.y_m)
            if distance <= max_distance:
                candidates.append((distance, source.sample_id, source))
        if not candidates:
            continue
        _, sample_id, matched = min(candidates, key=lambda item: (item[0], item[1]))
        used_source_ids.add(sample_id)
        residuals.append(control.height_m - matched.height_m)

    if len(residuals) < minimum_controls:
        raise ValueError(
            f"only {len(residuals)} unique GNSS/source matches; "
            f"at least {minimum_controls} required"
        )
    bias = median(residuals)
    mad = median(abs(value - bias) for value in residuals) * 1.4826
    return VerticalBiasCorrection(
        source_sensor=source_sensor,
        source_id=source_id,
        target_vertical_datum=target_vertical_datum,
        bias_to_add_m=bias,
        robust_mad_m=mad,
        matched_control_count=len(residuals),
        max_match_distance_m=max_distance,
    )


def derive_canopy_height(
    canopy_top: SurfaceSample,
    ground: SurfaceSample,
    *,
    target_vertical_datum: str,
    target_reference_frame: str,
    required_geoid_model: str | None = None,
    max_horizontal_separation_m: float = 2.0,
) -> CanopyHeightEstimate:
    """Derive canopy height from direct AGL products or canopy-top elevations.

    Direct LiDAR/GEDI height products must be explicitly tagged above_ground
    and are not datum-converted. A canopy-top elevation is normalized to the
    target vertical datum, then the co-located bare-earth sample is subtracted.
    """
    if canopy_top.measurement not in CANOPY_TOP_MEASUREMENTS | CANOPY_HEIGHT_MEASUREMENTS:
        raise ValueError("canopy_top sample must be a LiDAR canopy-top/height measurement")
    require_ground_elevation(ground)
    base = normalize_height(
        ground,
        target_vertical_datum=target_vertical_datum,
        target_reference_frame=target_reference_frame,
        required_geoid_model=required_geoid_model,
    )
    if canopy_top.measurement in CANOPY_HEIGHT_MEASUREMENTS:
        # LiDAR/GEDI canopy-height products are already above-ground
        # differences, not absolute elevations. Do not apply a geoid or
        # orthometric transformation to an AGL measurement.
        if canopy_top.vertical_reference.kind != "above_ground":
            raise ValueError(
                "direct canopy-height measurements must be tagged above_ground; "
                "do not mix them with orthometric canopy-top elevations"
            )
        top = NormalizedHeight(
            canopy_top.sample_id,
            canopy_top.x_m,
            canopy_top.y_m,
            canopy_top.height_m,
            target_vertical_datum,
            canopy_top.uncertainty_m,
            canopy_top.sensor,
            canopy_top.measurement,
            canopy_top.acquisition_date,
            canopy_top.source_id,
            canopy_top.quality_score,
        )
    else:
        top = normalize_height(
            canopy_top,
            target_vertical_datum=target_vertical_datum,
            target_reference_frame=target_reference_frame,
            required_geoid_model=required_geoid_model,
        )
    separation = math.hypot(top.x_m - base.x_m, top.y_m - base.y_m)
    if separation > _positive("max_horizontal_separation_m", max_horizontal_separation_m):
        raise ValueError(
            f"canopy and ground samples are {separation:.2f} m apart; "
            "do not subtract non-coincident surfaces"
        )
    if top.measurement == "lidar_canopy_height":
        height = top.height_m
        uncertainty = top.uncertainty_m
    else:
        height = top.height_m - base.height_m
        uncertainty = math.hypot(top.uncertainty_m, base.uncertainty_m)
    if height <= 0.0:
        raise ValueError("derived canopy height must be positive")
    return CanopyHeightEstimate(
        x_m=(top.x_m + base.x_m) / 2.0,
        y_m=(top.y_m + base.y_m) / 2.0,
        canopy_height_m=height,
        uncertainty_m=uncertainty,
        target_vertical_datum=target_vertical_datum,
        ground_sample_id=base.sample_id,
        canopy_sample_id=top.sample_id,
        source_summary=f"{top.sensor}:{top.measurement} minus {base.sensor}:{base.measurement}",
    )
