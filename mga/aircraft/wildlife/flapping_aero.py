"""Quasi-steady blade-element coupling for prescribed biological wing kinematics.

This module converts a supplied wing pose/rate and spanwise section profile into
instantaneous force and moment estimates. It is a first coupled baseline, not a
validated dragonfly force model: it omits LEV dynamics, wake capture, added mass,
wing-wing interference, passive hinge dynamics and flexible-wing deformation.
All section geometry and coefficients are explicit inputs; no species defaults
are invented.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

Vec3 = tuple[float, float, float]


def _vec(name: str, value: Sequence[float]) -> Vec3:
    if len(value) != 3:
        raise ValueError(f"{name} must have exactly three components")
    result = tuple(float(x) for x in value)
    if not all(math.isfinite(x) for x in result):
        raise ValueError(f"{name} must be finite")
    return result  # type: ignore[return-value]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0]+b[0], a[1]+b[1], a[2]+b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0]-b[0], a[1]-b[1], a[2]-b[2])


def _scale(a: Vec3, k: float) -> Vec3:
    return (a[0]*k, a[1]*k, a[2]*k)


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1]*b[2]-a[2]*b[1],
            a[2]*b[0]-a[0]*b[2],
            a[0]*b[1]-a[1]*b[0])


def _norm(a: Vec3) -> float:
    return math.sqrt(_dot(a, a))


def _unit(name: str, a: Vec3) -> Vec3:
    length = _norm(a)
    if length <= 1e-12:
        raise ValueError(f"{name} must have non-zero length")
    return _scale(a, 1.0 / length)


def _finite_positive(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and greater than zero")
    return result


def _finite_nonnegative(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    result = float(value)
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return result


def _rotate(vector: Vec3, axis: Vec3, angle_rad: float) -> Vec3:
    """Rodrigues rotation about a normalized axis."""
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    return _add(
        _add(_scale(vector, c), _scale(_cross(axis, vector), s)),
        _scale(axis, _dot(axis, vector) * (1.0 - c)),
    )


@dataclass(frozen=True)
class WingSection:
    """One spanwise blade element; coefficients are explicit model inputs."""

    radius_m: float
    chord_m: float
    span_width_m: float
    cl_alpha_per_rad: float
    cl_max: float
    cd0: float
    induced_drag_factor: float
    cm_ac: float = 0.0
    pitch_axis_fraction: float = 0.25

    def __post_init__(self) -> None:
        for name in ("radius_m", "chord_m", "span_width_m", "cl_alpha_per_rad", "cl_max"):
            object.__setattr__(self, name, _finite_positive(name, getattr(self, name)))
        for name in ("cd0", "induced_drag_factor"):
            object.__setattr__(self, name, _finite_nonnegative(name, getattr(self, name)))
        cm = float(self.cm_ac)
        if not math.isfinite(cm):
            raise ValueError("cm_ac must be finite")
        object.__setattr__(self, "cm_ac", cm)
        axis_fraction = float(self.pitch_axis_fraction)
        if not math.isfinite(axis_fraction) or not 0.0 <= axis_fraction <= 1.0:
            raise ValueError("pitch_axis_fraction must be in [0, 1]")
        object.__setattr__(self, "pitch_axis_fraction", axis_fraction)


@dataclass(frozen=True)
class KinematicWingInput:
    """Instantaneous wing pose/rates in body axes, as supplied by a kinematic rig."""

    wing_id: str
    hinge_position_body_m: Vec3
    span_axis_body: Vec3
    stroke_axis_body: Vec3
    chord_axis_body: Vec3
    normal_axis_body: Vec3
    stroke_angle_deg: float
    stroke_rate_deg_s: float
    pitch_angle_deg: float
    pitch_rate_deg_s: float
    sections: tuple[WingSection, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.wing_id, str) or not self.wing_id.strip():
            raise ValueError("wing_id must be a non-empty string")
        for field in ("hinge_position_body_m", "span_axis_body", "stroke_axis_body",
                      "chord_axis_body", "normal_axis_body"):
            object.__setattr__(self, field, _vec(field, getattr(self, field)))
        for field in ("span_axis_body", "stroke_axis_body", "chord_axis_body", "normal_axis_body"):
            object.__setattr__(self, field, _unit(field, getattr(self, field)))
        # The stroke axis is independent of the local wing basis and may
        # align with the chord axis (e.g. body-longitudinal wing sweep axis).
        # Only span/chord/normal must form an orthogonal section frame.
        section_axes = (
            self.span_axis_body, self.chord_axis_body, self.normal_axis_body
        )
        for i, left in enumerate(section_axes):
            for right in section_axes[i+1:]:
                if abs(_dot(left, right)) > 0.05:
                    raise ValueError("wing section reference axes must be near-orthogonal")
        for field in ("stroke_angle_deg", "stroke_rate_deg_s",
                      "pitch_angle_deg", "pitch_rate_deg_s"):
            value = float(getattr(self, field))
            if not math.isfinite(value):
                raise ValueError(f"{field} must be finite")
            object.__setattr__(self, field, value)
        if not self.sections:
            raise ValueError("at least one wing section is required")
        radii = [section.radius_m for section in self.sections]
        if radii != sorted(radii) or len(set(radii)) != len(radii):
            raise ValueError("wing sections must be ordered by unique increasing radius")


@dataclass(frozen=True)
class SectionLoad:
    wing_id: str
    radius_m: float
    angle_of_attack_deg: float
    relative_speed_mps: float
    dynamic_pressure_pa: float
    lift_coefficient: float
    drag_coefficient: float
    force_body_n: Vec3
    moment_body_nm: Vec3


@dataclass(frozen=True)
class WingLoad:
    wing_id: str
    force_body_n: Vec3
    moment_body_nm: Vec3
    aerodynamic_power_w: float
    sections: tuple[SectionLoad, ...]


@dataclass(frozen=True)
class FlappingAeroResult:
    force_body_n: Vec3
    moment_body_nm: Vec3
    aerodynamic_power_w: float
    wings: tuple[WingLoad, ...]
    air_density_kg_m3: float
    model_class: str = "quasi_steady_blade_element_engineering_baseline"
    limitations: tuple[str, ...] = (
        "No leading-edge-vortex or wake-capture model.",
        "No added-mass or rotational-circulation correction.",
        "No forewing/hindwing flow interference.",
        "No passive hinge, structural flexibility or fluid-structure coupling.",
        "Section coefficients are supplied inputs, not validated Aeshna juncea data.",
    )


def wing_input_from_kinematic_state(
    *,
    wing_id: str,
    hinge_position_body_m: Sequence[float],
    span_axis_body: Sequence[float],
    stroke_axis_body: Sequence[float],
    chord_axis_body: Sequence[float],
    normal_axis_body: Sequence[float],
    translation_pose,
    pitch_state,
    sections: tuple[WingSection, ...],
) -> KinematicWingInput:
    """Adapt DragonflyWingState translation/pitch samples into force-model input."""
    return KinematicWingInput(
        wing_id=wing_id,
        hinge_position_body_m=_vec("hinge_position_body_m", hinge_position_body_m),
        span_axis_body=_vec("span_axis_body", span_axis_body),
        stroke_axis_body=_vec("stroke_axis_body", stroke_axis_body),
        chord_axis_body=_vec("chord_axis_body", chord_axis_body),
        normal_axis_body=_vec("normal_axis_body", normal_axis_body),
        stroke_angle_deg=float(translation_pose.stroke_angle_deg),
        stroke_rate_deg_s=float(translation_pose.stroke_rate_deg_s),
        pitch_angle_deg=float(pitch_state.physical_pitch_deg),
        pitch_rate_deg_s=float(pitch_state.pitch_rate_deg_s),
        sections=sections,
    )


class QuasiSteadyFlappingAero:
    """Instantaneous blade-element loads from explicit geometry and kinematic inputs."""

    def __init__(self, *, air_density_kg_m3: float) -> None:
        self.air_density = _finite_positive("air_density_kg_m3", air_density_kg_m3)

    def evaluate(
        self,
        wings: Sequence[KinematicWingInput],
        *,
        body_velocity_body_mps: Sequence[float],
        body_angular_velocity_body_rad_s: Sequence[float] = (0.0, 0.0, 0.0),
        wind_body_mps: Sequence[float] = (0.0, 0.0, 0.0),
    ) -> FlappingAeroResult:
        if not wings:
            raise ValueError("at least one wing is required")
        ids = [wing.wing_id for wing in wings]
        if len(ids) != len(set(ids)):
            raise ValueError("wing_id values must be unique")
        body_velocity = _vec("body_velocity_body_mps", body_velocity_body_mps)
        body_omega = _vec("body_angular_velocity_body_rad_s", body_angular_velocity_body_rad_s)
        wind = _vec("wind_body_mps", wind_body_mps)

        total_force: Vec3 = (0.0, 0.0, 0.0)
        total_moment: Vec3 = (0.0, 0.0, 0.0)
        total_power = 0.0
        wing_results = []

        for wing in wings:
            stroke_axis = _unit("stroke_axis_body", wing.stroke_axis_body)
            base_span = _unit("span_axis_body", wing.span_axis_body)
            stroke_rad = math.radians(wing.stroke_angle_deg)
            stroke_rate = math.radians(wing.stroke_rate_deg_s)
            pitch_rad = math.radians(wing.pitch_angle_deg)
            pitch_rate = math.radians(wing.pitch_rate_deg_s)

            span = _unit("rotated span", _rotate(base_span, stroke_axis, stroke_rad))
            chord_at_stroke = _unit(
                "rotated chord", _rotate(wing.chord_axis_body, stroke_axis, stroke_rad)
            )
            normal_at_stroke = _unit(
                "rotated normal", _rotate(wing.normal_axis_body, stroke_axis, stroke_rad)
            )
            chord = _unit("pitched chord", _rotate(chord_at_stroke, span, -pitch_rad))
            normal = _unit("pitched normal", _rotate(normal_at_stroke, span, -pitch_rad))
            omega_stroke = _scale(stroke_axis, stroke_rate)
            omega_pitch = _scale(span, -pitch_rate)

            wing_force: Vec3 = (0.0, 0.0, 0.0)
            wing_moment: Vec3 = (0.0, 0.0, 0.0)
            wing_power = 0.0
            section_loads = []

            for section in wing.sections:
                area = section.chord_m * section.span_width_m
                quarter_chord_offset = _scale(chord, section.chord_m * section.pitch_axis_fraction)
                section_center_offset = _add(
                    _scale(span, section.radius_m),
                    _scale(chord, section.chord_m * 0.5),
                )
                pitch_axis_offset = _add(
                    _scale(span, section.radius_m),
                    quarter_chord_offset,
                )
                wing_point = _add(wing.hinge_position_body_m, section_center_offset)
                stroke_velocity = _cross(omega_stroke, section_center_offset)
                pitch_velocity = _cross(
                    omega_pitch,
                    _sub(section_center_offset, pitch_axis_offset),
                )
                body_rotation_velocity = _cross(body_omega, wing_point)
                local_velocity = _sub(
                    _add(_add(body_velocity, body_rotation_velocity),
                         _add(stroke_velocity, pitch_velocity)),
                    wind,
                )
                speed = _norm(local_velocity)
                if speed <= 1e-9:
                    section_loads.append(SectionLoad(
                        wing.wing_id, section.radius_m, 0.0, 0.0, 0.0,
                        0.0, 0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0),
                    ))
                    continue

                flow_direction = _scale(local_velocity, 1.0 / speed)
                alpha = -math.atan2(_dot(flow_direction, normal),
                                    _dot(flow_direction, chord))
                cl = max(-section.cl_max, min(section.cl_max,
                                               section.cl_alpha_per_rad * alpha))
                cd = section.cd0 + section.induced_drag_factor * cl * cl
                q = 0.5 * self.air_density * speed * speed
                lift_direction = _unit("lift direction", _cross(flow_direction, span))
                if _dot(lift_direction, normal) < 0.0:
                    lift_direction = _scale(lift_direction, -1.0)
                lift = q * area * cl
                drag = q * area * cd
                force = _add(_scale(lift_direction, lift),
                             _scale(flow_direction, -drag))
                section_moment = _scale(span, q * area * section.chord_m * section.cm_ac)
                moment_arm = _sub(wing_point, (0.0, 0.0, 0.0))
                moment = _add(_cross(moment_arm, force), section_moment)

                wing_force = _add(wing_force, force)
                wing_moment = _add(wing_moment, moment)
                # Positive when the wing must supply power against the
                # aerodynamic force at the local section-center velocity.
                wing_power += -_dot(force, _add(stroke_velocity, pitch_velocity))
                section_loads.append(SectionLoad(
                    wing.wing_id, section.radius_m, math.degrees(alpha), speed, q,
                    cl, cd, force, moment,
                ))

            total_force = _add(total_force, wing_force)
            total_moment = _add(total_moment, wing_moment)
            total_power += wing_power
            wing_results.append(WingLoad(
                wing.wing_id, wing_force, wing_moment, wing_power,
                tuple(section_loads),
            ))

        return FlappingAeroResult(
            total_force, total_moment, total_power, tuple(wing_results), self.air_density
        )
