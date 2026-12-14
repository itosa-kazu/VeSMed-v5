"""Absent cells (约定 1.3, 答问 7): starting state, seeding, which cells may go absent."""
from __future__ import annotations

import math
import unittest

import numpy as np

from _model import Model, problems
from v8 import absent


def compiled():
    m = (Model().cell("d.x", mean=2.0).cell("d.v", category="volume", absent=True)
         .cell("d.l", scale="log", category="load", absent=True, extinction=-4.0)
         .cell("d.m", scale="log", category="load", absent=True)
         .mech("  - {target: d.l, role: clearance, weight: 1.0}\n  - {target: d.m, role: clearance, weight: 1.0}\n",
               ["d.l", "d.m"]))
    loaded = m.load()
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


class Start(unittest.TestCase):
    def test_initial_state(self):
        c = compiled()
        y, present, found = absent.initial_state(c, {"d.x": 2.0})
        self.assertEqual(found, [])
        self.assertEqual(c.cells, ("d.l", "d.m", "d.v", "d.x"))
        self.assertEqual(present.tolist(), [False, False, True, True])
        self.assertEqual(y[2:].tolist(), [0.0, 2.0])     # linear + absent starts at exactly 0.0

    def test_initial_state_problems(self):
        c = compiled()
        _, _, found = absent.initial_state(c, {"d.v": 1.0, "d.q": 1.0})
        text = [p.text() for p in found]
        self.assertTrue(any("d.v: 这格标了 absent_by_default" in t for t in text), text)
        self.assertTrue(any("d.q: 起点里给了一个不存在的格" in t for t in text), text)
        self.assertTrue(any("d.x: 起点里没有这一格的值" in t for t in text), text)


class Seed(unittest.TestCase):
    def test_seed_and_its_problems(self):
        c = compiled()
        y, present, _ = absent.initial_state(c, {"d.x": 2.0})
        self.assertIsNone(absent.seed(c, y, present, "d.l", 3.5))
        self.assertEqual((y[0], present[0]), (3.5, True))
        self.assertIsNone(absent.seed(c, y, present, "d.l", 1.0))     # already there: physical amounts add (1.3)
        self.assertAlmostEqual(y[0], math.log(math.exp(3.5) + math.exp(1.0)), places=14)
        self.assertIn("seed_log 只用于 scale: log 的格", absent.seed(c, y, present, "d.v", 1.0).message)
        self.assertIn("播入值要是有限数", absent.seed(c, y, present, "d.m", float("nan")).message)

    def test_below_needs_an_extinction_log(self):
        c = compiled()
        y = np.array([-5.0, -50.0, 0.0, 2.0])
        present = np.array([True, True, True, True])
        self.assertEqual(absent.below(c, present, y).tolist(), [0])     # d.m has no extinction_log

    def test_crossing_time(self):
        line = lambda t: np.array([1.0 - t])   # noqa: E731
        self.assertAlmostEqual(absent.crossing_time(line, 0, -2.0, 0.0, 5.0, 1.0), 3.0, places=10)
        self.assertEqual(absent.crossing_time(line, 0, -2.0, 4.0, 5.0, -3.0), 4.0)


if __name__ == "__main__":
    unittest.main()
