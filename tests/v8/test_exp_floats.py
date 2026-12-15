"""Exponentials and logarithms at points a fit's trial step or a superposition can reach, where the written formula
leaves the floating-point numbers (raises, or gives 0 / inf / NaN where the true number is an ordinary one, or
where it is itself past the floats and must come out as a value that stops by name rather than an exception).
Each case is checked against the same quantity in closed form; the ordinary range is checked to be the formula
as written, bit for bit.  Toy fixtures of test_disease_course / test_onset_system only (run9 12-15)."""
from __future__ import annotations

import math
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
from scipy import special

from test_disease_course import C0, DM, start
from test_onset_system import basis, hypothesis, inputs0
from v8 import audit_is, background, disease as D, integrate_sens as isens, laplace, likelihood as lk
from v8.integrate import Change

ACTS = DM.diseases["toy_d"].on_onset       # add exp / scale_exp add / approach_one exp / subtract / seed_log add / seed_log exp / add none
APPROACH = ACTS[2]                          # toy.frac approach_one value 0.5, scale_with_intensity exp
SEED_ADD = ACTS[4]                          # toy.germ seed_log value 0.5, scale_with_intensity add


class Truncated(unittest.TestCase):
    """laplace.truncated: log(½ erfcx(−u)) with erfcx(−u) past the floats (u > ~26.6) was +inf; the same number is
    u² + log Φ(√2 u)."""

    def test_one_dimension(self):
        g, a = np.array([60.0]), np.array([[1.0]])
        self.assertAlmostEqual(laplace.truncated(g, a), 1800.0 + float(special.log_ndtr(60.0)), delta=1e-9)
        g = np.array([1.0])                 # the ordinary range: the formula as written
        self.assertEqual(laplace.truncated(g, a), math.log(0.5 * float(special.erfcx(-1.0 / math.sqrt(2.0)))))

    def test_two_dimensions_uncoupled(self):
        """a diagonal: the two one-dimensional terms added (the second one's erfcx past the floats)."""
        g, a = np.array([1.0, 60.0]), np.eye(2)
        want = 0.5 + float(special.log_ndtr(1.0)) + 1800.0 + float(special.log_ndtr(60.0))
        got = laplace.truncated(g, a)
        self.assertTrue(got is not None and math.isfinite(got), got)
        self.assertAlmostEqual(got, want, delta=1e-6 * abs(want))


class Ordinal(unittest.TestCase):
    """likelihood.level_loglik, a middle level with η far below both cut points: p = σ(a) − σ(b) ≈ e^η (1 − e^(−1)),
    d ln p / dη ≈ 1.  σ(a)(1 − σ(a)) rounds to 0 once σ(a) rounds to 1 (slope 0), and exp(−ln p) leaves the floats
    (0 · inf, NaN)."""
    O = SimpleNamespace(cutpoints=[0.0, 1.0], levels=["lo", "mid", "hi"])

    def slope_by_hand(self, eta):
        a, b = 1.0 - eta, -eta
        lsa = float(special.log_expit(a) + special.log_expit(-a))
        lsb = float(special.log_expit(b) + special.log_expit(-b))
        lp = lk.level_loglik(self.O, eta, 1)[0]
        return math.exp(lsb - lp) - math.exp(lsa - lp)

    def test_far_below(self):
        for eta in (-50.0, -800.0):
            lp, d = lk.level_loglik(self.O, eta, 1)
            self.assertTrue(math.isfinite(lp), eta)
            self.assertAlmostEqual(d, 1.0, delta=1e-12, msg=f"eta {eta}")
            self.assertAlmostEqual(d, self.slope_by_hand(eta), delta=1e-12)

    def test_far_above(self):
        for eta in (50.0, 800.0):
            lp, d = lk.level_loglik(self.O, eta, 1)
            self.assertTrue(math.isfinite(lp) and math.isfinite(d), (eta, lp, d))
            self.assertAlmostEqual(d, -1.0, delta=1e-12, msg=f"eta {eta}")

    def test_ordinary_range_as_written(self):
        eta = 0.3
        a, b = 1.0 - eta, -eta
        la, lb = special.log_expit(a), special.log_expit(b)
        lp = float(la + np.log1p(-np.exp(lb - la)))
        sa, sb = float(special.expit(a)), float(special.expit(b))
        dp = -sa * (1.0 - sa) + sb * (1.0 - sb)
        self.assertEqual(lk.level_loglik(self.O, eta, 1), (lp, float(dp * np.exp(-lp))))


if __name__ == "__main__":
    unittest.main()
