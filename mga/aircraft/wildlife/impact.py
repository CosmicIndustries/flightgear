"""Continuous collision detection and point-impact mechanics for wildlife.

This is a standalone reference solver. It is not yet connected to FlightGear,
JSBSim, the ambient-agent manager, or aircraft damage properties.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

Vec3 = tuple[float, float, float]


def _vec(name: str, value: Sequence[float]) -> Vec3:
    if len(value) != 3:
        raise ValueError(f"{name} must have exactly three components")
    out = tuple(float(x) for x in value)
    if not all(math.isfinite(x) for x in out):
        raise ValueError(f"{name} components must be finite")
    return out  # type: ignore[return-value]


def _nonnegative(name: str, value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return value


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _length(a: Vec3) -> float:
    return math.sqrt(_dot(a, a))


def _unit(name: str, value: Vec3) -> Vec3:
    mag = _length(value)
    if mag <= 1e-12:
        raise ValueError(f"{name} must not be a zero vector")
    return _scale(value, 1.0 / mag)


@dataclass(frozen=True)
class SweptContact:
    time_seconds: float
    normal_a_to_b: Vec3
    separation_at_contact_m: float


def swept_sphere_contact(
    position_a_m: Sequence[float],
    position_b_m: Sequence[float],
    velocity_a_mps: Sequence[float],
    velocity_b_mps: Sequence[float],
    radius_a_m: float,
    radius_b_m: float,
    step_seconds: float,
) -> SweptContact | None:
    """Find first sphere contact during a timestep using relative linear motion.

    The normal points from body A's centre toward body B's centre. The method
    prevents fast small agents from tunnelling through larger bodies between
    discrete simulation updates. Rotation and deformable geometry are outside
    this broad-phase sphere approximation.
    """
    pa = _vec("position_a_m", position_a_m)
    pb = _vec("position_b_m", position_b_m)
    va = _vec("velocity_a_mps", velocity_a_mps)
    vb = _vec("velocity_b_mps", velocity_b_mps)
    ra = _nonnegative("radius_a_m", radius_a_m)
    rb = _nonnegative("radius_b_m", radius_b_m)
    dt = _nonnegative("step_seconds", step_seconds)

    p = _sub(pb, pa)
    v = _sub(vb, va)
    radius = ra + rb
    c = _dot(p, p) - radius * radius
    if c <= 0.0:
        distance = _length(p)
        normal = _unit("contact normal", p) if distance > 1e-12 else (1.0, 0.0, 0.0)
        return SweptContact(0.0, normal, distance)

    aa = _dot(v, v)
    if aa <= 1e-18 or dt == 0.0:
        return None
    bb = 2.0 * _dot(p, v)
    discriminant = bb * bb - 4.0 * aa * c
    if discriminant < 0.0:
        return None

    root = math.sqrt(max(0.0, discriminant))
    t0 = (-bb - root) / (2.0 * aa)
    t1 = (-bb + root) / (2.0 * aa)
    candidates = [t for t in (t0, t1) if 0.0 <= t <= dt]
    if not candidates:
        return None

    t = min(candidates)
    separation = _add(p, _scale(v, t))
    return SweptContact(t, _unit("contact normal", separation), _length(separation))


@dataclass(frozen=True)
class PointImpactResult:
    impulse_on_a_ns: Vec3
    impulse_on_b_ns: Vec3
    velocity_a_after_mps: Vec3
    velocity_b_after_mps: Vec3
    normal_impulse_ns: float
    tangential_impulse_ns: float
    relative_kinetic_energy_j: float
    dissipated_energy_j: float
    average_contact_force_n: float
    average_normal_force_n: float
    contact_duration_s: float
    approaching: bool


def solve_point_impact(
    mass_a_kg: float,
    mass_b_kg: float,
    velocity_a_mps: Sequence[float],
    velocity_b_mps: Sequence[float],
    normal_a_to_b: Sequence[float],
    restitution: float = 0.0,
    friction_coefficient: float = 0.0,
    contact_duration_s: float = 0.01,
) -> PointImpactResult:
    """Solve a friction-limited point impact between two rigid-body centres.

    This translational solver conserves linear momentum. It uses a normal
    coefficient of restitution and Coulomb-limited tangential impulse. It
    deliberately omits rotational effective mass, structural flex, fluids,
    tissue deformation, fragmentation, and aircraft-specific damage logic.
    Those require a contact point, inertia tensors, geometry/material data,
    and validated component vulnerability models.
    """
    ma = _nonnegative("mass_a_kg", mass_a_kg)
    mb = _nonnegative("mass_b_kg", mass_b_kg)
    if ma <= 0.0 or mb <= 0.0:
        raise ValueError("both masses must be greater than zero")
    va = _vec("velocity_a_mps", velocity_a_mps)
    vb = _vec("velocity_b_mps", velocity_b_mps)
    n = _unit("normal_a_to_b", _vec("normal_a_to_b", normal_a_to_b))
    e = float(restitution)
    mu = _nonnegative("friction_coefficient", friction_coefficient)
    duration = _nonnegative("contact_duration_s", contact_duration_s)
    if not math.isfinite(e) or not 0.0 <= e <= 1.0:
        raise ValueError("restitution must be between 0 and 1")
    if duration <= 0.0:
        raise ValueError("contact_duration_s must be greater than zero")

    relative = _sub(vb, va)
    vn = _dot(relative, n)
    reduced_mass = (ma * mb) / (ma + mb)
    relative_energy = 0.5 * reduced_mass * _dot(relative, relative)

    if vn >= 0.0:
        zero = (0.0, 0.0, 0.0)
        return PointImpactResult(
            zero, zero, va, vb, 0.0, 0.0, relative_energy, 0.0,
            0.0, 0.0, duration, False
        )

    inv_mass_sum = (1.0 / ma) + (1.0 / mb)
    jn = -(1.0 + e) * vn / inv_mass_sum
    impulse_normal = _scale(n, jn)

    tangent_velocity = _sub(relative, _scale(n, vn))
    tangent_speed = _length(tangent_velocity)
    jt = 0.0
    impulse_tangent = (0.0, 0.0, 0.0)
    if tangent_speed > 1e-12 and mu > 0.0:
        jt_ideal = tangent_speed / inv_mass_sum
        jt = min(jt_ideal, mu * jn)
        impulse_tangent = _scale(tangent_velocity, -jt / tangent_speed)

    impulse_on_b = _add(impulse_normal, impulse_tangent)
    impulse_on_a = _scale(impulse_on_b, -1.0)
    va_after = _sub(va, _scale(impulse_on_b, 1.0 / ma))
    vb_after = _add(vb, _scale(impulse_on_b, 1.0 / mb))

    before = 0.5 * ma * _dot(va, va) + 0.5 * mb * _dot(vb, vb)
    after = 0.5 * ma * _dot(va_after, va_after) + 0.5 * mb * _dot(vb_after, vb_after)
    dissipated = max(0.0, before - after)
    total_impulse = _length(impulse_on_b)
    return PointImpactResult(
        impulse_on_a, impulse_on_b, va_after, vb_after, jn, jt,
        relative_energy, dissipated, total_impulse / duration,
        jn / duration, duration, True
    )
