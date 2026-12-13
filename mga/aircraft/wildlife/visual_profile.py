"""Optional per-user visual calibration for cockpit POV and wildlife LOD.

No diagnosis is stored or inferred. Values are user-entered or obtained from a
simulator calibration procedure. Display geometry determines physical FOV;
visual-function calibration only modifies the renderer's detail-retention policy.
Sprites are gated to a far-field band and a tiny projected pixel size.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal, Sequence

Illumination = Literal["photopic", "mesopic", "scotopic"]
LOD = Literal["full_mesh", "simplified_mesh", "lowpoly_mesh", "far_sprite", "culled"]


def _finite(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _positive(name: str, value: float) -> float:
    result = _finite(name, value)
    if result <= 0.0:
        raise ValueError(f"{name} must be greater than zero")
    return result


def _vec3(name: str, value: Sequence[float]) -> tuple[float, float, float]:
    if len(value) != 3:
        raise ValueError(f"{name} must have exactly three components")
    return tuple(_finite(name, part) for part in value)  # type: ignore[return-value]


def _screen_fov_deg(size_mm: float, eye_distance_mm: float) -> float:
    return math.degrees(2.0 * math.atan2(size_mm, 2.0 * eye_distance_mm))


@dataclass(frozen=True)
class DisplayGeometry:
    width_mm: float
    height_mm: float
    resolution_x_px: int
    resolution_y_px: int
    eye_distance_mm: float
    horizontal_fov_override_deg: float | None = None
    vertical_fov_override_deg: float | None = None

    def __post_init__(self) -> None:
        for name in ("width_mm", "height_mm", "eye_distance_mm"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        for name in ("resolution_x_px", "resolution_y_px"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        for name in ("horizontal_fov_override_deg", "vertical_fov_override_deg"):
            value = getattr(self, name)
            if value is not None:
                parsed = _positive(name, value)
                if parsed >= 179.0:
                    raise ValueError(f"{name} must be below 179 degrees")
                object.__setattr__(self, name, parsed)

    @property
    def horizontal_fov_deg(self) -> float:
        return self.horizontal_fov_override_deg or _screen_fov_deg(
            self.width_mm, self.eye_distance_mm
        )

    @property
    def vertical_fov_deg(self) -> float:
        return self.vertical_fov_override_deg or _screen_fov_deg(
            self.height_mm, self.eye_distance_mm
        )

    @property
    def pixels_per_degree_horizontal(self) -> float:
        return self.resolution_x_px / self.horizontal_fov_deg

    @property
    def pixels_per_degree_vertical(self) -> float:
        return self.resolution_y_px / self.vertical_fov_deg


@dataclass(frozen=True)
class OcularProfile:
    """User-owned visual calibration values; no medical diagnosis is inferred."""

    profile_id: str
    photopic_acuity_decimal: float = 1.0
    mesopic_acuity_decimal: float | None = None
    scotopic_acuity_decimal: float | None = None
    contrast_sensitivity_gain: float = 1.0
    mesopic_contrast_gain: float | None = None
    scotopic_contrast_gain: float | None = None
    peripheral_acuity_floor: float = 0.20
    interpupillary_distance_mm: float = 63.0
    glare_sensitivity: float = 0.5
    eye_point_offset_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    source: str = "user_configured"
    notes: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id.strip():
            raise ValueError("profile_id must be a non-empty string")
        for name in ("photopic_acuity_decimal", "contrast_sensitivity_gain",
                     "interpupillary_distance_mm"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        for name in ("mesopic_acuity_decimal", "scotopic_acuity_decimal",
                     "mesopic_contrast_gain", "scotopic_contrast_gain"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _positive(name, value))
        floor = _positive("peripheral_acuity_floor", self.peripheral_acuity_floor)
        if floor > 1.0:
            raise ValueError("peripheral_acuity_floor must be in (0, 1]")
        object.__setattr__(self, "peripheral_acuity_floor", floor)
        glare = _finite("glare_sensitivity", self.glare_sensitivity)
        if not 0.0 <= glare <= 1.0:
            raise ValueError("glare_sensitivity must be in [0, 1]")
        object.__setattr__(self, "glare_sensitivity", glare)
        object.__setattr__(self, "eye_point_offset_m",
                           _vec3("eye_point_offset_m", self.eye_point_offset_m))
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source must be a non-empty string")
        if not isinstance(self.notes, str):
            raise ValueError("notes must be a string")

    def acuity_for(self, illumination: Illumination) -> float:
        if illumination == "photopic":
            return self.photopic_acuity_decimal
        if illumination == "mesopic":
            return self.mesopic_acuity_decimal or self.photopic_acuity_decimal
        if illumination == "scotopic":
            return self.scotopic_acuity_decimal or self.photopic_acuity_decimal
        raise ValueError(f"unknown illumination mode: {illumination}")

    def contrast_gain_for(self, illumination: Illumination) -> float:
        if illumination == "photopic":
            return self.contrast_sensitivity_gain
        if illumination == "mesopic":
            return self.mesopic_contrast_gain or self.contrast_sensitivity_gain
        if illumination == "scotopic":
            return self.scotopic_contrast_gain or self.contrast_sensitivity_gain
        raise ValueError(f"unknown illumination mode: {illumination}")


@dataclass(frozen=True)
class VisualLodThresholds:
    full_mesh_min_px: float = 18.0
    simplified_mesh_min_px: float = 6.0
    lowpoly_mesh_min_px: float = 1.0
    cull_below_px: float = 0.45
    far_sprite_min_distance_m: float = 750.0
    far_sprite_max_px: float = 1.5
    far_sprites_enabled: bool = True

    def __post_init__(self) -> None:
        for name in ("full_mesh_min_px", "simplified_mesh_min_px",
                     "lowpoly_mesh_min_px", "cull_below_px",
                     "far_sprite_min_distance_m", "far_sprite_max_px"):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        if not (self.full_mesh_min_px > self.simplified_mesh_min_px
                > self.lowpoly_mesh_min_px > self.cull_below_px):
            raise ValueError("LOD pixel thresholds must be strictly descending")
        if not isinstance(self.far_sprites_enabled, bool):
            raise ValueError("far_sprites_enabled must be a boolean")


@dataclass(frozen=True)
class ViewResolution:
    horizontal_fov_deg: float
    vertical_fov_deg: float
    pixels_per_degree_horizontal: float
    pixels_per_degree_vertical: float
    stereo_separation_m: float
    eye_point_offset_m: tuple[float, float, float]
    glare_reduction_gain: float


@dataclass(frozen=True)
class LodDecision:
    lod: LOD
    projected_width_px: float
    eccentricity_deg: float
    effective_acuity_decimal: float
    full_mesh_threshold_px: float
    simplified_mesh_threshold_px: float
    sprite_eligible: bool
    reason: str


def resolve_view(ocular: OcularProfile, display: DisplayGeometry,
                 *, stereo_enabled: bool = True) -> ViewResolution:
    if not isinstance(stereo_enabled, bool):
        raise ValueError("stereo_enabled must be a boolean")
    return ViewResolution(
        horizontal_fov_deg=display.horizontal_fov_deg,
        vertical_fov_deg=display.vertical_fov_deg,
        pixels_per_degree_horizontal=display.pixels_per_degree_horizontal,
        pixels_per_degree_vertical=display.pixels_per_degree_vertical,
        stereo_separation_m=ocular.interpupillary_distance_mm / 1000.0 if stereo_enabled else 0.0,
        eye_point_offset_m=ocular.eye_point_offset_m,
        glare_reduction_gain=1.0 - 0.75 * ocular.glare_sensitivity,
    )


def resolve_lod(*, range_m: float, angular_diameter_deg: float,
                eccentricity_deg: float, illumination: Illumination,
                ocular: OcularProfile, display: DisplayGeometry,
                thresholds: VisualLodThresholds = VisualLodThresholds()) -> LodDecision:
    distance = _positive("range_m", range_m)
    angular = _positive("angular_diameter_deg", angular_diameter_deg)
    eccentricity = _finite("eccentricity_deg", eccentricity_deg)
    if not 0.0 <= eccentricity <= 180.0:
        raise ValueError("eccentricity_deg must be in [0, 180]")

    projected_px = angular * display.pixels_per_degree_horizontal
    peripheral_factor = max(
        ocular.peripheral_acuity_floor,
        1.0 - (1.0 - ocular.peripheral_acuity_floor) * min(eccentricity / 90.0, 1.0),
    )
    effective_acuity = (ocular.acuity_for(illumination)
                        * ocular.contrast_gain_for(illumination) * peripheral_factor)
    acuity_scale = max(0.25, min(effective_acuity, 4.0))
    # Better acuity lowers the pixel threshold for retaining mesh detail.
    full_threshold = max(
        thresholds.simplified_mesh_min_px,
        thresholds.full_mesh_min_px / acuity_scale,
    )
    simplified_threshold = max(
        thresholds.lowpoly_mesh_min_px,
        thresholds.simplified_mesh_min_px / acuity_scale,
    )
    sprite_eligible = (
        thresholds.far_sprites_enabled
        and distance >= thresholds.far_sprite_min_distance_m
        and projected_px <= thresholds.far_sprite_max_px
        and projected_px >= thresholds.cull_below_px
    )

    if projected_px < thresholds.cull_below_px:
        lod: LOD = "culled"
        reason = "below configured sub-pixel visibility threshold"
    elif projected_px >= full_threshold:
        lod = "full_mesh"
        reason = "full articulated 3D mesh retained at calibrated visual threshold"
    elif projected_px >= simplified_threshold:
        lod = "simplified_mesh"
        reason = "simplified 3D mesh retained"
    elif projected_px >= thresholds.lowpoly_mesh_min_px:
        lod = "lowpoly_mesh"
        reason = "low-polygon 3D mesh retained"
    elif sprite_eligible:
        lod = "far_sprite"
        reason = "both far-distance and tiny projected-size sprite gates met"
    else:
        lod = "lowpoly_mesh"
        reason = "not eligible for far-field sprite; keep 3D mesh"
    return LodDecision(
        lod, projected_px, eccentricity, effective_acuity,
        full_threshold, simplified_threshold, sprite_eligible, reason,
    )
