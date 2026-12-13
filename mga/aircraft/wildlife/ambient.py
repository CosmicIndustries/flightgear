"""Bounded ambient-wildlife flock steering with air-relative envelope limits.

This is an ambient-agent behavior/kinematics layer, not a rigid-body FDM.
It computes bounded accelerations from local flock interactions, integrates
position from velocity, and keeps cruise/max airspeed and turn-rate limits
separate from the behavioral goal. A future FlightGear subsystem can consume
these states while flyable species remain on full JSBSim six-DOF models.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import Iterable, Mapping, Sequence

Vec3 = tuple[float, float, float]


def _vec(name: str, value: Sequence[float]) -> Vec3:
    if len(value) != 3:
        raise ValueError(f"{name} must contain exactly three coordinates")
    result = tuple(float(component) for component in value)
    if not all(math.isfinite(component) for component in result):
        raise ValueError(f"{name} coordinates must be finite")
    return result  # type: ignore[return-value]


def _add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a: Vec3, factor: float) -> Vec3:
    return (a[0] * factor, a[1] * factor, a[2] * factor)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(value: Vec3) -> float:
    return math.sqrt(_dot(value, value))


def _unit(value: Vec3) -> Vec3:
    magnitude = _norm(value)
    if magnitude <= 1e-12:
        return (0.0, 0.0, 0.0)
    return _scale(value, 1.0 / magnitude)


def _clamp_vector(value: Vec3, maximum: float) -> Vec3:
    magnitude = _norm(value)
    if magnitude <= maximum or magnitude <= 1e-12:
        return value
    return _scale(value, maximum / magnitude)


def _positive(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and greater than zero")
    return result


def _nonnegative(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    result = float(value)
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return result


@dataclass(frozen=True)
class AmbientAgent:
    agent_id: str
    species_id: str
    position_m: Vec3
    velocity_mps: Vec3
    mass_kg: float
    energy_j: float
    active: bool = True
    energy_state: str = "powered"

    def __post_init__(self) -> None:
        if not isinstance(self.agent_id, str) or not self.agent_id.strip():
            raise ValueError("agent_id must be a non-empty string")
        if not isinstance(self.species_id, str) or not self.species_id.strip():
            raise ValueError("species_id must be a non-empty string")
        object.__setattr__(self, "position_m", _vec("position_m", self.position_m))
        object.__setattr__(self, "velocity_mps", _vec("velocity_mps", self.velocity_mps))
        object.__setattr__(self, "mass_kg", _positive("mass_kg", self.mass_kg))
        energy = _nonnegative("energy_j", self.energy_j)
        object.__setattr__(self, "energy_j", energy)
        if not isinstance(self.active, bool):
            raise ValueError("active must be a boolean")
        if self.energy_state not in {"powered", "depleted", "inactive"}:
            raise ValueError("energy_state must be powered, depleted or inactive")
        if energy <= 0.0 and self.energy_state == "powered":
            object.__setattr__(self, "energy_state", "depleted")
            object.__setattr__(self, "active", False)
            object.__setattr__(self, "velocity_mps", (0.0, 0.0, 0.0))
        elif self.energy_state == "depleted":
            object.__setattr__(self, "active", False)
            object.__setattr__(self, "velocity_mps", (0.0, 0.0, 0.0))


@dataclass(frozen=True)
class SpeciesMotionLimits:
    """Flight-envelope values supplied by a species data profile.

    These are deliberately not guessed by this module. Their source and
    calibration status belong in the species parameter registry.
    """

    max_airspeed_mps: float
    max_acceleration_mps2: float
    max_turn_rate_deg_s: float
    cruise_power_w_per_kg: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_airspeed_mps", _positive("max_airspeed_mps", self.max_airspeed_mps))
        object.__setattr__(self, "max_acceleration_mps2", _positive("max_acceleration_mps2", self.max_acceleration_mps2))
        object.__setattr__(self, "max_turn_rate_deg_s", _positive("max_turn_rate_deg_s", self.max_turn_rate_deg_s))
        object.__setattr__(self, "cruise_power_w_per_kg", _nonnegative("cruise_power_w_per_kg", self.cruise_power_w_per_kg))


@dataclass(frozen=True)
class FlockConfig:
    neighbor_radius_m: float = 18.0
    separation_radius_m: float = 3.0
    separation_weight: float = 1.6
    alignment_weight: float = 0.8
    cohesion_weight: float = 0.45

    def __post_init__(self) -> None:
        object.__setattr__(self, "neighbor_radius_m", _positive("neighbor_radius_m", self.neighbor_radius_m))
        object.__setattr__(self, "separation_radius_m", _positive("separation_radius_m", self.separation_radius_m))
        if self.separation_radius_m > self.neighbor_radius_m:
            raise ValueError("separation_radius_m cannot exceed neighbor_radius_m")
        object.__setattr__(self, "separation_weight", _nonnegative("separation_weight", self.separation_weight))
        object.__setattr__(self, "alignment_weight", _nonnegative("alignment_weight", self.alignment_weight))
        object.__setattr__(self, "cohesion_weight", _nonnegative("cohesion_weight", self.cohesion_weight))


class PopulationBudgetExceeded(RuntimeError):
    """Raised before a population update exceeds its explicit work budget."""


@dataclass(frozen=True)
class PopulationBudget:
    """Hard per-frame resource bounds; provisional until target hardware profiling.

    These are safety ceilings, not a claim that the ROCK 5B+ meets a particular
    frame-time target. A caller may tune them after repeatable target-board tests.
    """

    max_agents: int = 512
    max_grid_cells: int = 512
    max_cells_per_query: int = 27
    max_candidate_visits_per_query: int = 96

    def __post_init__(self) -> None:
        for name in (
            "max_agents", "max_grid_cells", "max_cells_per_query",
            "max_candidate_visits_per_query",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")


class SpatialHash:
    """Deterministic 3D neighbour grid with optional hard query-work ceilings."""

    def __init__(self, cell_size_m: float) -> None:
        self.cell_size_m = _positive("cell_size_m", cell_size_m)
        self._cells: dict[tuple[int, int, int], list[AmbientAgent]] = {}

    def _key(self, position: Vec3) -> tuple[int, int, int]:
        size = self.cell_size_m
        return tuple(math.floor(coordinate / size) for coordinate in position)  # type: ignore[return-value]

    def rebuild(self, agents: Iterable[AmbientAgent]) -> None:
        cells: dict[tuple[int, int, int], list[AmbientAgent]] = {}
        seen: set[str] = set()
        for agent in agents:
            if not agent.active:
                continue
            if agent.agent_id in seen:
                raise ValueError(f"duplicate agent_id: {agent.agent_id}")
            seen.add(agent.agent_id)
            cells.setdefault(self._key(agent.position_m), []).append(agent)
        for bucket in cells.values():
            bucket.sort(key=lambda agent: agent.agent_id)
        self._cells = cells

    def query(
        self,
        position_m: Sequence[float],
        radius_m: float,
        *,
        max_cells_visited: int | None = None,
        max_candidate_visits: int | None = None,
    ) -> list[AmbientAgent]:
        position = _vec("position_m", position_m)
        radius = _positive("radius_m", radius_m)
        low = self._key(tuple(p - radius for p in position))
        high = self._key(tuple(p + radius for p in position))
        cell_count = (
            (high[0] - low[0] + 1)
            * (high[1] - low[1] + 1)
            * (high[2] - low[2] + 1)
        )
        if max_cells_visited is not None and cell_count > max_cells_visited:
            raise PopulationBudgetExceeded(
                f"query needs {cell_count} grid cells; budget is {max_cells_visited}"
            )
        radius_sq = radius * radius
        found = []
        candidate_visits = 0
        for ix in range(low[0], high[0] + 1):
            for iy in range(low[1], high[1] + 1):
                for iz in range(low[2], high[2] + 1):
                    for agent in self._cells.get((ix, iy, iz), ()):
                        candidate_visits += 1
                        if (
                            max_candidate_visits is not None
                            and candidate_visits > max_candidate_visits
                        ):
                            raise PopulationBudgetExceeded(
                                "neighbor query exceeded candidate-visit budget "
                                f"({max_candidate_visits})"
                            )
                        delta = _sub(agent.position_m, position)
                        if _dot(delta, delta) <= radius_sq:
                            found.append(agent)
        found.sort(key=lambda agent: agent.agent_id)
        return found


def flock_acceleration(
    agent: AmbientAgent,
    neighbors: Sequence[AmbientAgent],
    wind_mps: Sequence[float],
    limits: SpeciesMotionLimits,
    config: FlockConfig = FlockConfig(),
) -> Vec3:
    """Return a bounded requested acceleration in world coordinates.

    Alignment is calculated in air-relative velocity (ground velocity minus
    the local wind); cohesion and separation use world-relative positions.
    """
    wind = _vec("wind_mps", wind_mps)
    neighbor_ids = [other.agent_id for other in neighbors]
    if len(neighbor_ids) != len(set(neighbor_ids)):
        raise ValueError("neighbor agent_id values must be unique")
    radius_sq = config.neighbor_radius_m * config.neighbor_radius_m
    candidates = []
    for other in neighbors:
        if (
            not other.active
            or other.agent_id == agent.agent_id
            or other.species_id != agent.species_id
        ):
            continue
        offset = _sub(other.position_m, agent.position_m)
        if _dot(offset, offset) <= radius_sq:
            candidates.append(other)
    if not candidates:
        return (0.0, 0.0, 0.0)

    separation = (0.0, 0.0, 0.0)
    alignment_sum = (0.0, 0.0, 0.0)
    position_sum = (0.0, 0.0, 0.0)
    aligned_count = 0
    separated_count = 0

    for other in sorted(candidates, key=lambda item: item.agent_id):
        offset = _sub(agent.position_m, other.position_m)
        distance = _norm(offset)
        if distance <= 1e-9:
            # Stable tie-break for co-located agents; never divide by zero.
            sign = 1.0 if agent.agent_id > other.agent_id else -1.0
            separation = _add(separation, (sign, 0.0, 0.0))
        elif distance < config.separation_radius_m:
            away = _scale(offset, 1.0 / distance)
            strength = (config.separation_radius_m - distance) / config.separation_radius_m
            separation = _add(separation, _scale(away, strength / max(distance, 0.25)))
            separated_count += 1

        alignment_sum = _add(
            alignment_sum, _sub(other.velocity_mps, wind)
        )
        position_sum = _add(position_sum, other.position_m)
        aligned_count += 1

    alignment = (0.0, 0.0, 0.0)
    cohesion = (0.0, 0.0, 0.0)
    if aligned_count:
        mean_air_velocity = _scale(alignment_sum, 1.0 / aligned_count)
        own_air_velocity = _sub(agent.velocity_mps, wind)
        alignment = _sub(mean_air_velocity, own_air_velocity)
        centroid = _scale(position_sum, 1.0 / aligned_count)
        cohesion = _sub(centroid, agent.position_m)

    # Normalize geometric terms so their tuning is independent of flock size.
    if separated_count:
        separation = _scale(separation, 1.0 / separated_count)
    cohesion = _unit(cohesion)
    separation = _unit(separation)
    alignment = _clamp_vector(alignment, limits.max_airspeed_mps)

    requested = (
        config.separation_weight * limits.max_acceleration_mps2 * separation[0]
        + config.alignment_weight * limits.max_acceleration_mps2
          * alignment[0] / max(limits.max_airspeed_mps, 1e-9)
        + config.cohesion_weight * limits.max_acceleration_mps2 * cohesion[0],
        config.separation_weight * limits.max_acceleration_mps2 * separation[1]
        + config.alignment_weight * limits.max_acceleration_mps2
          * alignment[1] / max(limits.max_airspeed_mps, 1e-9)
        + config.cohesion_weight * limits.max_acceleration_mps2 * cohesion[1],
        config.separation_weight * limits.max_acceleration_mps2 * separation[2]
        + config.alignment_weight * limits.max_acceleration_mps2
          * alignment[2] / max(limits.max_airspeed_mps, 1e-9)
        + config.cohesion_weight * limits.max_acceleration_mps2 * cohesion[2],
    )
    return _clamp_vector(requested, limits.max_acceleration_mps2)


def _rotate_toward(current: Vec3, target: Vec3, max_angle_rad: float) -> Vec3:
    current_speed = _norm(current)
    target_speed = _norm(target)
    if target_speed <= 1e-12:
        return (0.0, 0.0, 0.0)
    if current_speed <= 1e-12:
        return target

    a = _unit(current)
    b = _unit(target)
    cosine = max(-1.0, min(1.0, _dot(a, b)))
    angle = math.acos(cosine)
    if angle <= max_angle_rad or angle <= 1e-12:
        return target
    axis = _unit(_cross(a, b))
    if _norm(axis) <= 1e-12:
        # Antiparallel vectors: deterministic perpendicular axis.
        axis = _unit(_cross(a, (0.0, 0.0, 1.0)))
        if _norm(axis) <= 1e-12:
            axis = (0.0, 1.0, 0.0)
    c = math.cos(max_angle_rad)
    s = math.sin(max_angle_rad)
    rotated = _add(
        _add(_scale(a, c), _scale(_cross(axis, a), s)),
        _scale(axis, _dot(axis, a) * (1.0 - c)),
    )
    return _scale(rotated, target_speed)


def step_agent(
    agent: AmbientAgent,
    neighbors: Sequence[AmbientAgent],
    *,
    dt_seconds: float,
    wind_mps: Sequence[float],
    limits: SpeciesMotionLimits,
    config: FlockConfig = FlockConfig(),
) -> AmbientAgent:
    """Advance an ambient agent with bounded acceleration and air-relative turn rate."""
    dt = _positive("dt_seconds", dt_seconds)
    if dt > 0.25:
        raise ValueError("dt_seconds must not exceed 0.25 s; substep large frames")
    if not agent.active:
        return agent
    if agent.energy_j <= 0.0 or agent.energy_state == "depleted":
        # The depleted agent leaves the active simulation population instead
        # of remaining visible and frozen in mid-air.
        return replace(
            agent,
            active=False,
            energy_state="depleted",
            velocity_mps=(0.0, 0.0, 0.0),
        )

    wind = _vec("wind_mps", wind_mps)
    requested_accel = flock_acceleration(agent, neighbors, wind, limits, config)
    current_air = _sub(agent.velocity_mps, wind)
    proposed_air = _add(current_air, _scale(requested_accel, dt))
    proposed_air = _clamp_vector(proposed_air, limits.max_airspeed_mps)
    max_turn = math.radians(limits.max_turn_rate_deg_s) * dt
    new_air = _rotate_toward(current_air, proposed_air, max_turn)
    new_ground = _add(new_air, wind)

    # Semi-implicit Euler: velocity is integrated first; position follows that
    # velocity. There is no target-position assignment, path snapping or teleport.
    new_position = _add(agent.position_m, _scale(new_ground, dt))
    energy_used = limits.cruise_power_w_per_kg * agent.mass_kg * dt
    new_energy = max(0.0, agent.energy_j - energy_used)
    depleted = new_energy <= 0.0
    return replace(
        agent,
        position_m=new_position,
        velocity_mps=(0.0, 0.0, 0.0) if depleted else new_ground,
        energy_j=new_energy,
        active=False if depleted else agent.active,
        energy_state="depleted" if depleted else agent.energy_state,
    )


def advance_population(
    agents: Sequence[AmbientAgent],
    *,
    dt_seconds: float,
    wind_mps: Sequence[float],
    limits_by_species: Mapping[str, SpeciesMotionLimits],
    config_by_species: Mapping[str, FlockConfig] | None = None,
    budget: PopulationBudget = PopulationBudget(),
) -> tuple[AmbientAgent, ...]:
    """Advance deterministically, failing closed when explicit work budgets are exceeded."""
    dt = _positive("dt_seconds", dt_seconds)
    if dt > 0.25:
        raise ValueError("dt_seconds must not exceed 0.25 s; substep large frames")
    if len(agents) > budget.max_agents:
        raise PopulationBudgetExceeded(
            f"population has {len(agents)} agents; hard limit is {budget.max_agents}"
        )
    if len({agent.agent_id for agent in agents}) != len(agents):
        raise ValueError("agent_id values must be unique")
    active_species = {agent.species_id for agent in agents if agent.active}
    missing = active_species - set(limits_by_species)
    if missing:
        raise KeyError("missing species motion limits: " + ", ".join(sorted(missing)))

    max_radius = max(
        (config_by_species or {}).get(species, FlockConfig()).neighbor_radius_m
        for species in active_species
    ) if active_species else 1.0
    grid = SpatialHash(max_radius)
    grid.rebuild(agents)
    if len(grid._cells) > budget.max_grid_cells:
        raise PopulationBudgetExceeded(
            f"grid has {len(grid._cells)} occupied cells; hard limit is {budget.max_grid_cells}"
        )
    next_agents = []
    for agent in agents:
        if not agent.active:
            next_agents.append(agent)
            continue
        config = (config_by_species or {}).get(agent.species_id, FlockConfig())
        neighbors = grid.query(
            agent.position_m,
            config.neighbor_radius_m,
            max_cells_visited=budget.max_cells_per_query,
            max_candidate_visits=budget.max_candidate_visits_per_query,
        )
        next_agents.append(
            step_agent(
                agent,
                neighbors,
                dt_seconds=dt_seconds,
                wind_mps=wind_mps,
                limits=limits_by_species[agent.species_id],
                config=config,
            )
        )
    return tuple(next_agents)
