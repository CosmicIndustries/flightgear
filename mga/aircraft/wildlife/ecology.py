"""Small, testable game-theory primitives for the Cosmic Wildlife Fleet.

This module is an offline behavior-model component. It is not yet wired into
FlightGear's ambient-agent manager or a flyable species FDM.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Sequence


def _finite_nonnegative(name: str, value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return value


def _probability(name: str, value: float) -> float:
    value = float(value)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def volunteer_dilemma_probability(
    group_size: int, vigilance_cost: float, group_benefit: float
) -> float:
    """Symmetric mixed-strategy probability of volunteering as a sentinel.

    For n agents, a sentinel pays c and the group receives b if at least one
    member watches. When 0 <= c < b and n >= 2, indifference gives
    p = 1 - (c / b) ** (1 / (n - 1)). If the private cost is at least the
    shared benefit, this simple game predicts no volunteer equilibrium.
    """
    if isinstance(group_size, bool) or not isinstance(group_size, int) or group_size < 2:
        raise ValueError("group_size must be an integer >= 2")
    cost = _finite_nonnegative("vigilance_cost", vigilance_cost)
    benefit = _finite_nonnegative("group_benefit", group_benefit)
    if benefit == 0.0 or cost >= benefit:
        return 0.0
    if cost == 0.0:
        return 1.0
    return 1.0 - (cost / benefit) ** (1.0 / (group_size - 1))


def hawk_dove_hawk_frequency(resource_value: float, contest_cost: float) -> float:
    """Classic symmetric Hawk-Dove equilibrium frequency of Hawk.

    With injury/contest cost C greater than resource value V, the mixed
    equilibrium is V/C. When C <= V, Hawk is the pure-strategy equilibrium.
    """
    value = _finite_nonnegative("resource_value", resource_value)
    cost = _finite_nonnegative("contest_cost", contest_cost)
    if value == 0.0:
        return 0.0
    if cost <= 0.0 or cost <= value:
        return 1.0
    return value / cost


def hawk_dove_payoff(
    own_strategy: str,
    opponent_strategy: str,
    resource_value: float,
    contest_cost: float,
) -> float:
    """Return the classic two-player Hawk-Dove payoff for one contestant."""
    value = _finite_nonnegative("resource_value", resource_value)
    cost = _finite_nonnegative("contest_cost", contest_cost)
    own = own_strategy.strip().lower()
    other = opponent_strategy.strip().lower()
    if own not in {"hawk", "dove"} or other not in {"hawk", "dove"}:
        raise ValueError("strategies must be 'hawk' or 'dove'")
    if own == "hawk" and other == "hawk":
        return (value - cost) / 2.0
    if own == "hawk" and other == "dove":
        return value
    if own == "dove" and other == "hawk":
        return 0.0
    return value / 2.0


@dataclass(frozen=True)
class ForagingOption:
    """Expected payoff components for one feeding strategy.

    All values use a common energy-equivalent unit. resource_share is the
    expected fraction of the patch available to this agent; detection is the
    chance that the strategy finds/reaches the patch.
    """

    resource_value: float
    detection_probability: float
    resource_share: float
    search_cost: float = 0.0
    handling_cost: float = 0.0
    flight_energy_cost: float = 0.0
    predation_probability: float = 0.0
    predation_loss: float = 0.0

    def expected_utility(self) -> float:
        value = _finite_nonnegative("resource_value", self.resource_value)
        detection = _probability("detection_probability", self.detection_probability)
        share = _probability("resource_share", self.resource_share)
        risk = _probability("predation_probability", self.predation_probability)
        search = _finite_nonnegative("search_cost", self.search_cost)
        handling = _finite_nonnegative("handling_cost", self.handling_cost)
        flight = _finite_nonnegative("flight_energy_cost", self.flight_energy_cost)
        loss = _finite_nonnegative("predation_loss", self.predation_loss)
        expected_gain = value * detection * share
        expected_risk_loss = risk * loss
        return expected_gain - search - handling - flight - expected_risk_loss


def softmax_probabilities(utilities: Sequence[float], temperature: float) -> list[float]:
    """Convert expected utilities to stable action probabilities.

    temperature -> 0 selects the best action(s); higher values permit more
    exploration. Ties at zero temperature share probability equally.
    """
    if not utilities:
        raise ValueError("utilities must not be empty")
    values = [float(v) for v in utilities]
    if any(not math.isfinite(v) for v in values):
        raise ValueError("utilities must all be finite")
    temp = _finite_nonnegative("temperature", temperature)
    best = max(values)
    if temp == 0.0:
        winners = [i for i, v in enumerate(values) if v == best]
        return [1.0 / len(winners) if i in winners else 0.0 for i in range(len(values))]
    weights = [math.exp((v - best) / temp) for v in values]
    total = sum(weights)
    return [w / total for w in weights]


def choose_action(
    utilities: Sequence[float], temperature: float, rng: random.Random
) -> int:
    """Sample an action index using a caller-owned, seeded random generator."""
    if not isinstance(rng, random.Random):
        raise TypeError("rng must be random.Random; own the seed at the simulation layer")
    probabilities = softmax_probabilities(utilities, temperature)
    sample = rng.random()
    cumulative = 0.0
    for index, probability in enumerate(probabilities):
        cumulative += probability
        if sample < cumulative or index == len(probabilities) - 1:
            return index
    raise RuntimeError("unreachable action-selection state")


def pursuit_evasion_utility(
    capture_probability: float,
    prey_reward: float,
    flight_energy_cost: float,
    injury_probability: float,
    injury_cost: float,
    collision_probability: float = 0.0,
    collision_cost: float = 0.0,
) -> float:
    """Expected utility for an aerial pursuit or escape maneuver."""
    capture = _probability("capture_probability", capture_probability)
    injury = _probability("injury_probability", injury_probability)
    collision = _probability("collision_probability", collision_probability)
    reward = _finite_nonnegative("prey_reward", prey_reward)
    energy = _finite_nonnegative("flight_energy_cost", flight_energy_cost)
    injury_loss = _finite_nonnegative("injury_cost", injury_cost)
    collision_loss = _finite_nonnegative("collision_cost", collision_cost)
    return (
        capture * reward
        - energy
        - injury * injury_loss
        - collision * collision_loss
    )
