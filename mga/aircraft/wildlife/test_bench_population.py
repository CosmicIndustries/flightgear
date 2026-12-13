"""Small deterministic tests for the host-independent wildlife benchmark helpers."""
import unittest

from bench_population import percentile, population


class PopulationBenchmarkTests(unittest.TestCase):
    def test_percentile_interpolates_between_samples(self):
        self.assertAlmostEqual(percentile([1.0, 3.0], 0.5), 2.0)
        self.assertAlmostEqual(percentile([1.0, 2.0, 3.0, 4.0], 0.95), 3.85)

    def test_percentile_returns_nan_for_empty_sample(self):
        self.assertTrue(percentile([], 0.5) != percentile([], 0.5))

    def test_population_is_deterministic_for_fixed_seed(self):
        a = population(16, "clustered", 42)
        b = population(16, "clustered", 42)
        self.assertEqual(a, b)

    def test_population_distributions_are_named_and_distinct(self):
        uniform = population(16, "uniform", 42)
        clustered = population(16, "clustered", 42)
        sparse = population(16, "sparse", 42)
        self.assertEqual(len(uniform), 16)
        self.assertEqual(len(clustered), 16)
        self.assertEqual(len(sparse), 16)
        self.assertNotEqual(uniform, clustered)
        self.assertNotEqual(clustered, sparse)

    def test_population_agent_ids_are_unique(self):
        agents = population(64, "uniform", 99)
        ids = [agent.agent_id for agent in agents]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
