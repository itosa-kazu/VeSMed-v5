"""audit_is: agrees with the closed form on a linear-Gaussian toy, reports the gap on a deliberately non-Gaussian one."""
from __future__ import annotations

import math
import unittest

import numpy as np
from scipy.stats import norm

from _hyp_toy import Gaussian, LinearToy
from v8 import audit_is as au, hypotheses as hy, laplace as lp


class LinearGaussian(unittest.TestCase):
    def test_agrees_and_stops_once_its_error_bar_is_below_the_fit_tolerance(self):
        toy = LinearToy(seed=0, truth=("d1",))
        res = hy.search(toy, toy.names)
        a = au.audit_hypothesis(toy, res, ("d1",), budget=4096)
        self.assertEqual(a.verdict, "在误差条内", a)
        self.assertAlmostEqual(a.log_is, toy.analytic(("d1",))[0], places=6)
        self.assertLess(a.n, 64)                     # constant weights: the error bar collapses at once
        self.assertEqual((a.failed, a.seed), (0, au.SEED))


class NonGaussian(unittest.TestCase):
    """y = θ³ read near 0: the Gauss-Newton curvature at θ* = 0 is the prior's alone, the true posterior is far
    narrower; Laplace overstates the evidence by a lot, and the audit must say so."""

    def setup(self):
        sigma = 0.1

        def forward(theta):
            return lp.Course(np.array([[theta[0] ** 3]]), np.array([[[3 * theta[0] ** 2]]]), np.ones((1, 1), bool))
        like = Gaussian([0.0], [0], [[0.0]], sigma)
        prior = lp.gaussian(np.zeros(1), np.eye(1))
        logZ, peaks, problems = lp.laplace([np.array([0.0])], forward, like, prior, ["v0"])
        x = np.linspace(-6, 6, 1200001)
        exact = math.log(np.sum(norm.pdf(x ** 3, 0, sigma) * norm.pdf(x)) * (x[1] - x[0]))
        return forward, like, prior, logZ, peaks, exact

    def test_the_gap_is_reported_and_the_result_left_alone(self):
        forward, like, prior, logZ, peaks, exact = self.setup()
        self.assertGreater(logZ - exact, 0.5)                    # the fixture is as non-Gaussian as intended
        before = (logZ, peaks[0].theta.copy())
        a = au.audit(peaks, logZ, forward, like, prior, budget=20000)
        self.assertEqual(a.verdict, "对不上", a)
        self.assertGreater(a.gap, 0.0)
        self.assertLess(abs(a.log_is - exact), 4 * a.se + 1e-9)
        self.assertEqual((logZ, peaks[0].theta.tolist()), (before[0], before[1].tolist()))

    def test_batches_walked_elsewhere_give_the_same_audit(self):
        """``many``: each batch's samples drawn first and walked elsewhere (here backwards, to show the order of
        walking does not matter), the Audit the same number for number."""
        forward, like, prior, logZ, peaks, exact = self.setup()
        sizes = []

        def many(thetas):
            sizes.append(len(thetas))
            return [lp.log_joint(t, forward, like, prior) for t in thetas[::-1]][::-1]
        for budget in (64, 7):
            sizes.clear()
            a = au.audit(peaks, logZ, forward, like, prior, budget=budget)
            b = au.audit(peaks, logZ, forward, like, prior, budget=budget, many=many)
            self.assertEqual(repr(b), repr(a))
            self.assertEqual(sum(sizes), a.n)
            self.assertGreater(len(sizes), 1)

    def test_a_budget_too_small_says_it_cannot_tell(self):
        forward, like, prior, logZ, peaks, exact = self.setup()
        a = au.audit(peaks, logZ + 0.0, forward, like, prior, budget=2)
        self.assertIn(a.verdict, ("预算内分不清", "对不上"))
        self.assertEqual(a.n, 2)


if __name__ == "__main__":
    unittest.main()
