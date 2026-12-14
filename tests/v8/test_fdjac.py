"""Grouped forward differences: groups never share a row; the matrix matches the hand derivative."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model, problems
from v8.fdjac import GroupedDifference, groups
from v8.rhs import Rhs


class Groups(unittest.TestCase):
    def test_columns_in_one_group_share_no_row(self):
        rng = np.random.default_rng(0)
        rows, cols = rng.integers(0, 40, 200), rng.integers(0, 40, 200)
        g = groups(rows, cols, 40)
        for k in range(g.max() + 1):
            hit = rows[np.isin(cols, np.flatnonzero(g == k))]
            seen = {}
            for r, c in zip(hit.tolist(), cols[np.isin(cols, np.flatnonzero(g == k))].tolist()):
                self.assertEqual(seen.setdefault(r, c), c)
        self.assertEqual(groups(rows, cols, 40).tolist(), g.tolist())


class Matrix(unittest.TestCase):
    def test_matches_hand_derivative_and_steps_inward(self):
        loaded = (Model().cell("d.x", mean=1.0).cell("d.f", category="fraction", mean=0.9)
                  .mech("""\
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 2.0}
  - {target: d.f, role: production, weight: 1.0, gates: [{var: d.f, transform: one_minus},
                                                          {var: d.x, transform: hill, K: 1.0, n: 2.0}]}
""", ["d.x", "d.f"]).load())
        self.assertEqual(problems(loaded), [])
        c = loaded.compiled
        jac = GroupedDifference(c, Rhs(c))
        i_f, i_x = c.cells.index("d.f"), c.cells.index("d.x")
        y = np.zeros(2)
        y[i_x], y[i_f] = 0.0, 0.95          # x exactly at its lower edge, f above one half
        J = jac(0.0, y).toarray()
        self.assertEqual(J[i_x, i_x], -2.0)
        self.assertAlmostEqual(J[i_f, i_f], 0.0)                     # hill(0) = 0 times d(1 - f)
        self.assertTrue(np.all(np.isfinite(J)))                      # never probed below 0
        y[i_x] = 1.0
        J = jac(0.0, y).toarray()
        self.assertAlmostEqual(J[i_f, i_x], (1 - 0.95) * 2 * 1.0 / (1 + 1.0) ** 2, places=6)
        self.assertAlmostEqual(J[i_f, i_f], -0.5, places=6)


if __name__ == "__main__":
    unittest.main()
