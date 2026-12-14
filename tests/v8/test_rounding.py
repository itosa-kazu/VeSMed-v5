"""Rounding-level crossings of a cell's physical range: placed on the bound and counted; past atol, stopped by name."""
from __future__ import annotations

import unittest
from unittest import mock

import numpy as np

from _model import Model, problems
from v8 import absent, integrate, rounding

ATOL = 1e-8


def model():
    m = Model().cell("d.z", mean=0.0).cell("d.f", category="fraction", mean=1.0).cell("d.x", mean=4.0)
    loaded = m.mech("  - {target: d.z, role: clearance, source: d.z, kernel: linear, weight: 1.0}\n"
                    "  - {target: d.f, role: clearance, source: d.f, kernel: linear, weight: 0.0}\n"
                    "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 0.5}\n",
                    ["d.z", "d.f", "d.x"]).load()
    assert problems(loaded) == [], problems(loaded)
    c = loaded.compiled
    y, present, found = absent.initial_state(c, {"d.z": 0.0, "d.f": 1.0, "d.x": 4.0})
    assert found == []
    return c, y, present


def pushed(cell: int, by: float, after: float, history: bool = True):
    """Solver.step that, once the walk is past ``after`` hours, moves ``cell`` by ``by`` in the solver's state
    (its value, and with ``history`` also the row its next prediction starts from)."""
    real = integrate.Solver.step

    def step(self):
        message = real(self)
        if self.status != "failed" and self.t > after:
            self.y[cell] += by
            if history:
                self.D[0, cell] += by
        return message
    return mock.patch.object(integrate.Solver, "step", step)


class Settle(unittest.TestCase):
    def test_only_cells_outside_by_at_most_atol_move_and_only_onto_the_bound(self):
        c, _, present = model()
        z, f, x = (c.cells.index(n) for n in ("d.z", "d.f", "d.x"))
        atol = np.full(c.n, ATOL)
        y = np.zeros(c.n)
        y[z], y[f], y[x] = -1e-25, 1.0 + 0.5 * ATOL, -2 * ATOL
        placed = rounding.settle(c, y, present, atol)
        self.assertEqual(sorted((c.cells[i], round(d / ATOL, 6)) for i, d in placed), [("d.f", 0.5), ("d.z", 0.0)])
        self.assertEqual((y[z], y[f], y[x]), (0.0, 1.0, -2 * ATOL))          # past atol: left as it is
        inside = np.array([1e-30, 1.0 - 1e-17, 3.0])
        before = inside.copy()
        self.assertEqual(rounding.settle(c, inside, present, atol), [])
        np.testing.assert_array_equal(inside, before)                        # nothing inside the range moves

    def test_tally_and_its_lines(self):
        tally: dict = {}
        c, _, _ = model()
        z = c.cells.index("d.z")
        rounding.note(tally, c, [(z, 1e-25), (z, 3e-25)], np.full(c.n, ATOL))
        rounding.merge(tally, {"d.z": [2, 2e-25, ATOL], "d.f": [1, 1e-9, ATOL]})
        self.assertEqual(tally, {"d.z": [4, 3e-25, ATOL], "d.f": [1, 1e-9, ATOL]})
        text = rounding.lines(tally, {"d.z": "ゼット"})
        self.assertIn("共 5 次，2 个格", text[0])
        self.assertEqual(text[1], "- d.z（ゼット）：4 次，最大出界量 3e-25（这一格的 atol = 1e-08）")
        self.assertEqual(rounding.lines({})[0][-5:], "：0 次。")


class Walk(unittest.TestCase):
    def test_minus_1e_25_on_an_exact_zero_is_placed_back_and_counted_not_rejected(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        with pushed(z, -1e-25, 1.0):
            r = integrate.run(c, y, present, 0.0, 10.0, t_out=[5.0, 10.0], atol=ATOL)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.stats["rejected"], 0)
        self.assertEqual(r.y[:, z].tolist(), [0.0, 0.0])
        self.assertEqual(r.y_end[z], 0.0)
        count, worst, atol = r.snapped["d.z"]
        self.assertGreater(count, 0)
        self.assertEqual((worst, atol), (1e-25, ATOL))
        self.assertEqual(list(r.snapped), ["d.z"])

    def test_ten_times_atol_stops_by_name_as_before(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        with pushed(z, -10 * ATOL, 1.0, history=False):
            r = integrate.run(c, y, present, 0.0, 10.0, atol=ATOL)
        self.assertTrue(r.stopped)
        text = "\n".join(p.text() for p in r.stopped)
        self.assertIn("model/patient_schema/cells.yaml:3: d.z: t = ", text)
        self.assertIn(f"d.z = {-10 * ATOL:.6g}，出了不为负的范围；往那边推它的通路：没有", text)
        self.assertEqual(r.snapped, {})
        self.assertLess(r.y_end[z], 0.0)                                     # reported as it is, not placed

    def test_at_a_breakpoint_too(self):
        c, y, present = model()
        z = c.cells.index("d.z")
        y[z] = -1e-25
        r = integrate.run(c, y, present, 0.0, 1.0, atol=ATOL)
        self.assertEqual(r.stopped, [])
        self.assertEqual(r.snapped, {"d.z": [1, 1e-25, ATOL]})
        y[z] = -10 * ATOL
        r = integrate.run(c, y, present, 0.0, 1.0, atol=ATOL)
        self.assertIn("出了不为负的范围", r.stopped[0].message)


if __name__ == "__main__":
    unittest.main()
