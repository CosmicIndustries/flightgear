#!/usr/bin/env python3
"""Unit tests for the standalone wildlife game-theory payoff primitives."""
import random
import unittest

from ecology import (
    ForagingOption,
    choose_action,
    hawk_dove_hawk_frequency,
    hawk_dove_payoff,
    pursuit_evasion_utility,
    softmax_probabilities,
    volunteer_dilemma_probability,
)


class WildlifeEcologyTests(unittest.TestCase):
    def test_volunteer_dilemma_equilibrium(self):
        p = volunteer_dilemma_probability(5, vigilance_cost=2, group_benefit=8)
        self.assertAlmostEqual(p, 1.0 - (0.25 ** 0.25))
        self.assertEqual(volunteer_dilemma_probability(5, 8, 8), 0.0)
        self.assertEqual(volunteer_dilemma_probability(5, 0, 8), 1.0)

    def test_hawk_dove_equilibrium_and_payoffs(self):
        self.assertAlmostEqual(hawk_dove_hawk_frequency(4, 12), 1.0 / 3.0)
        self.assertEqual(hawk_dove_hawk_frequency(8, 5), 1.0)
        self.assertEqual(hawk_dove_payoff("hawk", "dove", 10, 20), 10)
        self.assertEqual(hawk_dove_payoff("dove", "hawk", 10, 20), 0)
        self.assertEqual(hawk_dove_payoff("dove", "dove", 10, 20), 5)
        self.assertEqual(hawk_dove_payoff("hawk", "hawk", 10, 20), -5)

    def test_foraging_expected_utility_accounts_for_share_cost_and_risk(self):
        option = ForagingOption(
            resource_value=100,
            detection_probability=0.8,
            resource_share=0.5,
            search_cost=10,
            handling_cost=5,
            flight_energy_cost=8,
            predation_probability=0.1,
            predation_loss=30,
        )
        self.assertAlmostEqual(option.expected_utility(), 14.0)

    def test_softmax_is_normalized_and_prefers_high_utility(self):
        probs = softmax_probabilities([1, 2, 3], temperature=0.5)
        self.assertAlmostEqual(sum(probs), 1.0)
        self.assertGreater(probs[2], probs[1])
        self.assertGreater(probs[1], probs[0])

    def test_zero_temperature_splits_ties(self):
        self.assertEqual(softmax_probabilities([4, 1, 4, 2], 0), [0.5, 0, 0.5, 0])

    def test_action_selection_is_repeatable_with_seed(self):
        a = choose_action([1, 2, 3], 0.7, random.Random(42))
        b = choose_action([1, 2, 3], 0.7, random.Random(42))
        self.assertEqual(a, b)

    def test_pursuit_evasion_tradeoff(self):
        value = pursuit_evasion_utility(
            capture_probability=0.7,
            prey_reward=50,
            flight_energy_cost=10,
            injury_probability=0.1,
            injury_cost=40,
            collision_probability=0.05,
            collision_cost=100,
        )
        self.assertAlmostEqual(value, 16.0)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            volunteer_dilemma_probability(1, 1, 2)
        with self.assertRaises(ValueError):
            hawk_dove_hawk_frequency(2, -1)
        with self.assertRaises(ValueError):
            softmax_probabilities([1, float("nan")], 1)
        with self.assertRaises(ValueError):
            ForagingOption(10, 1.2, 0.5).expected_utility()
        with self.assertRaises(TypeError):
            choose_action([1, 2], 1, None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
