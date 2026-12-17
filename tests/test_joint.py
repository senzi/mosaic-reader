import itertools
import unittest
import numpy as np
from mosaic_reader.joint import solve, pair_cost


class TestJoint(unittest.TestCase):
    def test_min_marginals(self):
        rng = np.random.default_rng(32)
        unary = [rng.random(n) for n in (3, 4, 2)]
        edges = [rng.random((3, 4)), rng.random((4, 2))]
        path, scores = solve(unary, edges)
        costs = {
            p: sum(u[h] for u, h in zip(unary, p)) + edges[0][p[:2]] + edges[1][p[1:]]
            for p in itertools.product(range(3), range(4), range(2))
        }
        self.assertEqual(tuple(path), min(costs, key=costs.get))
        for j, row in enumerate(scores):
            for k, v in enumerate(row):
                self.assertAlmostEqual(v, min(c for p, c in costs.items() if p[j] == k))

    def test_shared_tile(self):
        a = np.ones((2, 1, 36), dtype="uint16")
        b = 2 * np.ones((3, 1, 36), dtype="uint16")
        kernel = np.array([[0.0, 0.0, 0.0, 0.8]])
        np.testing.assert_allclose(pair_cost(a, b, kernel), -np.log(0.8005))
