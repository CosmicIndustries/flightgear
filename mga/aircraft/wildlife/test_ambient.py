#!/usr/bin/env python3
"""Tests for ambient wildlife spatial hashing and bounded flock steering."""
import math
import unittest

from ambient import (
    AmbientAgent,
    FlockConfig,
    PopulationBudget,
    PopulationBudgetExceeded,
    SpeciesMotionLimits,
    SpatialHash,
    advance_population,
    flock_acceleration,
    step_agent,
)


LIMITS = SpeciesMotionLimits(
    max_airspeed_mps=12.0,
    max_acceleration_mps2=4.0,
    max_turn_rate_deg_s=90.0,
    cruise_power_w_per_kg=25.0,
)
CONFIG = FlockConfig(
    neighbor_radius_m=20.0,
    separation_radius_m=4.0,
    separation_weight=1.0,
    alignment_weight=0.5,
    cohesion_weight=0.4,
)


def agent(name, x, y=0.0, z=0.0, vx=5.0, vy=0.0, energy=100.0):
    return AmbientAgent(
        agent_id=name,
        species_id="test-bird",
        position_m=(x, y, z),
        velocity_mps=(vx, vy, 0.0),
        mass_kg=0.025,
        energy_j=energy,
    )


class AmbientWildlifeTests(unittest.TestCase):
    def test_spatial_hash_returns_only_agents_inside_radius(self):
        agents = [agent("a", 0), agent("b", 2), agent("c", 40), agent("d", 0, 0, 2)]
        grid = SpatialHash(10.0)
        grid.rebuild(agents)
        found = grid.query((0, 0, 0), 3.0)
        self.assertEqual([item.agent_id for item in found], ["a", "b", "d"])

    def test_duplicate_agent_ids_are_rejected(self):
        grid = SpatialHash(5.0)
        with self.assertRaises(ValueError):
            grid.rebuild([agent("same", 0), agent("same", 1)])

    def test_separation_requests_acceleration_away_from_close_neighbor(self):
        own = agent("b", 0.0)
        other = agent("a", 1.0, vx=5.0)
        acceleration = flock_acceleration(own, [own, other], (0, 0, 0), LIMITS, CONFIG)
        self.assertLess(acceleration[0], 0.0)
        self.assertLessEqual(math.sqrt(sum(x*x for x in acceleration)), LIMITS.max_acceleration_mps2)

    def test_direct_steering_call_ignores_neighbors_outside_radius(self):
        own = agent("own", 0.0, vx=5.0)
        far = agent("far", 100.0, vx=11.0)
        acceleration = flock_acceleration(own, [far], (0, 0, 0), LIMITS, CONFIG)
        self.assertEqual(acceleration, (0.0, 0.0, 0.0))

    def test_alignment_uses_air_relative_velocity(self):
        own = agent("own", 0.0, vx=4.0)
        other = agent("other", 10.0, vx=8.0)
        # With a shared 2 m/s wind, the differential stays 4 m/s.
        acceleration = flock_acceleration(own, [other], (2.0, 0.0, 0.0), LIMITS, CONFIG)
        self.assertGreater(acceleration[0], 0.0)
        self.assertLessEqual(acceleration[0], LIMITS.max_acceleration_mps2)

    def test_step_integrates_position_from_velocity_and_drains_energy(self):
        own = agent("own", 0.0, vx=5.0, energy=100.0)
        other = agent("other", 12.0, vx=5.0)
        updated = step_agent(
            own, [other], dt_seconds=0.1, wind_mps=(1.0, 0.0, 0.0),
            limits=LIMITS, config=CONFIG,
        )
        self.assertGreater(updated.position_m[0], own.position_m[0])
        self.assertLess(updated.energy_j, own.energy_j)
        self.assertAlmostEqual(updated.energy_j, 100.0 - 25.0 * 0.025 * 0.1)

    def test_turn_rate_and_airspeed_are_bounded(self):
        own = agent("own", 0.0, vx=11.9, vy=0.0)
        neighbors = [agent("north", 0.0, 10.0, vx=0.0, vy=11.0)]
        updated = step_agent(
            own, neighbors, dt_seconds=0.1, wind_mps=(0, 0, 0),
            limits=LIMITS, config=CONFIG,
        )
        speed = math.sqrt(sum(v*v for v in updated.velocity_mps))
        self.assertLessEqual(speed, LIMITS.max_airspeed_mps + 1e-9)
        old_angle = math.atan2(own.velocity_mps[1], own.velocity_mps[0])
        new_angle = math.atan2(updated.velocity_mps[1], updated.velocity_mps[0])
        delta = abs((new_angle - old_angle + math.pi) % (2 * math.pi) - math.pi)
        self.assertLessEqual(delta, math.radians(LIMITS.max_turn_rate_deg_s * 0.1) + 1e-9)

    def test_energy_depletion_transitions_agent_out_of_active_population(self):
        own = agent("own", 0.0, energy=0.0)
        self.assertFalse(own.active)
        self.assertEqual(own.energy_state, "depleted")
        self.assertEqual(own.velocity_mps, (0.0, 0.0, 0.0))
        updated = step_agent(
            own, [], dt_seconds=0.1, wind_mps=(0, 0, 0), limits=LIMITS,
            config=CONFIG,
        )
        self.assertEqual(updated, own)

    def test_energy_depleting_during_a_step_transitions_immediately(self):
        own = agent("own", 0.0, energy=0.01)
        updated = step_agent(
            own, [], dt_seconds=0.1, wind_mps=(0, 0, 0), limits=LIMITS,
            config=CONFIG,
        )
        self.assertEqual(updated.energy_j, 0.0)
        self.assertFalse(updated.active)
        self.assertEqual(updated.energy_state, "depleted")
        self.assertEqual(updated.velocity_mps, (0.0, 0.0, 0.0))

    def test_large_timestep_requires_substepping(self):
        own = agent("own", 0.0)
        with self.assertRaises(ValueError):
            step_agent(
                own, [], dt_seconds=0.5, wind_mps=(0, 0, 0), limits=LIMITS,
            )

    def test_population_update_is_order_deterministic_and_species_scoped(self):
        birds = [agent("b", 0), agent("a", 1)]
        run1 = advance_population(
            birds, dt_seconds=0.05, wind_mps=(1, 0, 0),
            limits_by_species={"test-bird": LIMITS}, config_by_species={"test-bird": CONFIG},
        )
        run2 = advance_population(
            list(reversed(birds)), dt_seconds=0.05, wind_mps=(1, 0, 0),
            limits_by_species={"test-bird": LIMITS}, config_by_species={"test-bird": CONFIG},
        )
        state1 = {item.agent_id: item for item in run1}
        state2 = {item.agent_id: item for item in run2}
        self.assertEqual(state1, state2)

    def test_population_hard_limit_rejects_before_spatial_hash_build(self):
        birds = [agent("a", 0), agent("b", 1), agent("c", 2)]
        with self.assertRaises(PopulationBudgetExceeded):
            advance_population(
                birds, dt_seconds=0.05, wind_mps=(0, 0, 0),
                limits_by_species={"test-bird": LIMITS},
                budget=PopulationBudget(max_agents=2),
            )

    def test_grid_cell_budget_rejects_sparse_unbounded_population(self):
        birds = [agent("a", 0), agent("b", 100)]
        with self.assertRaisesRegex(PopulationBudgetExceeded, "occupied cells"):
            advance_population(
                birds, dt_seconds=0.05, wind_mps=(0, 0, 0),
                limits_by_species={"test-bird": LIMITS},
                budget=PopulationBudget(max_grid_cells=1),
            )

    def test_dense_neighbor_budget_fails_closed(self):
        birds = [agent(f"bird-{i:02d}", float(i)) for i in range(8)]
        with self.assertRaisesRegex(PopulationBudgetExceeded, "candidate-visit"):
            advance_population(
                birds, dt_seconds=0.05, wind_mps=(0, 0, 0),
                limits_by_species={"test-bird": LIMITS},
                config_by_species={"test-bird": CONFIG},
                budget=PopulationBudget(max_candidate_visits_per_query=3),
            )

    def test_cell_visit_budget_fails_closed(self):
        grid = SpatialHash(1.0)
        grid.rebuild([agent("a", 0)])
        with self.assertRaisesRegex(PopulationBudgetExceeded, "grid cells"):
            grid.query((0, 0, 0), 5.0, max_cells_visited=27)

    def test_species_isolation_and_unknown_species_limits(self):
        own = agent("own", 0)
        insect = AmbientAgent("insect", "dragonfly", (1, 0, 0), (2, 0, 0), 0.001, 100)
        self.assertEqual(
            flock_acceleration(own, [insect], (0, 0, 0), LIMITS, CONFIG),
            (0.0, 0.0, 0.0),
        )
        with self.assertRaises(KeyError):
            advance_population(
                [own, insect], dt_seconds=0.05, wind_mps=(0, 0, 0),
                limits_by_species={"test-bird": LIMITS},
            )

    def test_direct_steering_rejects_duplicate_neighbor_ids(self):
        own = agent("own", 0.0)
        other = agent("other", 2.0)
        with self.assertRaisesRegex(ValueError, "neighbor agent_id"):
            flock_acceleration(own, [other, other], (0, 0, 0), LIMITS, CONFIG)

    def test_numeric_envelopes_are_normalized_and_booleans_rejected(self):
        limits = SpeciesMotionLimits("12", "4", "90", "25")
        self.assertEqual(limits.max_airspeed_mps, 12.0)
        config = FlockConfig("20", "4", "1", "0.5", "0.4")
        self.assertEqual(config.neighbor_radius_m, 20.0)
        with self.assertRaises(ValueError):
            SpeciesMotionLimits(True, 4, 90, 25)
        with self.assertRaises(ValueError):
            FlockConfig(20, 4, True, 0.5, 0.4)

    def test_invalid_inputs_and_vectors_are_rejected(self):
        with self.assertRaises(ValueError):
            agent("bad", 0, energy=-1)
        with self.assertRaises(ValueError):
            SpeciesMotionLimits(0, 1, 90, 10)
        with self.assertRaises(ValueError):
            FlockConfig(neighbor_radius_m=2, separation_radius_m=3)
        with self.assertRaises(ValueError):
            SpatialHash(0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
