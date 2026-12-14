"""The walk's start bounds the onset times (stack-2 乙3): an onset before it stops the forward by name; a fit whose
maximum sits on the start stops by name (laplace.PEAK_AT_WALK_START) within a few trials, without a Laplace
evidence, instead of climbing the damping a hundred steps; ``walk(..., sens=False)`` gives the same values without
columns.  Toy fixtures of _hyp_toy (4-cell linear system, Gaussian readings of every cell)."""
from __future__ import annotations

import unittest

import numpy as np

from _hyp_toy import Gaussian, ToyHyp, walk_onset
from test_integrate import compiled, linear_system, start
from v8 import laplace as lp

MU, COV, MASS = {"ta": np.array([1.0, 0.0])}, {"ta": np.diag([1.0, 1.0])}, {"ta": 0.0}
TIMES = (1.0, 2.0, 3.0)


def toy():
    _, m = linear_system()
    c = compiled(m)
    y0, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
    return c, y0, present, ToyHyp(("ta",), MU, COV, MASS, walk_onset)


class WalkStart(unittest.TestCase):
    def test_an_onset_before_the_start_stops_by_name(self):
        c, y0, present, hyp = toy()
        f = lp.walk(c, y0, np.zeros((c.n, 0)), present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9)
        self.assertEqual(f.t0, 0.0)
        course = f(np.array([-0.5, 0.3]))
        self.assertTrue(course.stopped and course.stopped[0].startswith(lp.PEAK_AT_WALK_START), course.stopped)

    def test_a_maximum_on_the_start_stops_by_name(self):
        c, y0, present, _ = toy()
        hyp = ToyHyp(("tb",), {"tb": MU["ta"]}, {"tb": COV["ta"]}, {"tb": 0.0}, walk_onset)     # kicks the slow cell
        # the readings come from an onset before the walk's start (walked from -6 h): the fit pushes t onto 0
        clean = lp.walk(c, y0, np.zeros((c.n, 0)), present, -6.0, TIMES, hyp, rtol=1e-8, atol=1e-10)(np.array([-2.0, 0.3]))
        self.assertEqual(clean.stopped, [])
        lik = Gaussian(TIMES, range(4), clean.ys, 0.05)
        f = lp.walk(c, y0, np.zeros((c.n, 0)), present, 0.0, TIMES, hyp, rtol=1e-6, atol=1e-8)
        prior = lp.joint(lambda th: (0.0, np.zeros(0), np.zeros((0, 0))), 0, hyp)
        pk = lp.fit(np.array([1.0, 0.0]), f, lik, prior, lp.names_of(0, hyp))
        self.assertTrue(pk.message.startswith(lp.PEAK_AT_WALK_START), pk.message)
        self.assertFalse(pk.converged)
        self.assertIsNone(pk.log_evidence)
        self.assertLess(pk.iterations, 20)
        self.assertEqual(pk.theta[0], 0.0)
        z, distinct, notes = lp.combine([pk])
        self.assertIsNone(z)
        self.assertTrue(notes and lp.PEAK_AT_WALK_START in notes[0], notes)

    def test_values_only(self):
        c, y0, present, hyp = toy()
        basis = np.array([[0.3], [0.0], [0.2], [0.1]])
        th = np.array([0.1, 0.5, 0.3])
        a = lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9)(th)
        b = lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, rtol=1e-7, atol=1e-9, sens=False)(th)
        self.assertEqual(b.stopped, [])
        self.assertEqual(b.S.shape, (len(TIMES), c.n, 0))
        np.testing.assert_array_equal(a.ys, b.ys)
        self.assertFalse(hasattr(lp.walk(c, y0, basis, present, 0.0, TIMES, hyp, sens=False), "final"))


if __name__ == "__main__":
    unittest.main()
