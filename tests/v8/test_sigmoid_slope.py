"""The logistic slope σ'(x) inside the likelihood, at given x where σ(x) has not rounded to 1 yet but 1 − σ(x) keeps
only a few digits (x from about 18 to 37).  Written as σ(x)(1 − σ(x)) the slope loses those digits silently (about
1e-16·e^x relative: x = 30 about 1e-3, x = 35 about 20 %); written as exp(ln σ(x) + ln σ(−x)) it keeps them.  The
reference is the same quantity in 60-digit decimal arithmetic.  Given numbers only, not a patient (s12 card 1 step 0,
12-15)."""
from __future__ import annotations

import math
import unittest
from decimal import Decimal, getcontext
from types import SimpleNamespace
from unittest import mock

import numpy as np

from v8 import likelihood as lk

getcontext().prec = 60
XS = (20.0, 30.0, 35.0, 36.5)
TOL = 1e-13                      # a few hundred ulps: ln σ(−x) ≈ −x carries x·ε absolute, the quotient a bit more


def _sig(x: Decimal) -> Decimal:
    return 1 / (1 + (-x).exp())


def _dsig(x: Decimal) -> Decimal:
    e = (-x).exp()
    return e / (1 + e) ** 2


def _rel(got: float, want: Decimal) -> float:
    return float(abs((Decimal(got) - want) / want))


class OrdinalMiddleLevel(unittest.TestCase):
    """cut points 0 and 1, a middle level with η = −x: b = c₀ − η = x, a = c₁ − η = x + 1; d ln p / dη = (σ'(b) −
    σ'(a)) / (σ(a) − σ(b)), close to 1 here."""
    O = SimpleNamespace(cutpoints=[0.0, 1.0], levels=["lo", "mid", "hi"])

    def want(self, eta: float) -> Decimal:
        e = Decimal(eta)
        a, b = Decimal(1) - e, -e
        return (_dsig(b) - _dsig(a)) / (_sig(a) - _sig(b))

    def test_below_the_cut_points(self):
        for x in XS:
            with self.subTest(x=x):
                d = lk.level_loglik(self.O, -x, 1)[1]
                self.assertLess(_rel(d, self.want(-x)), TOL, f"x {x}: slope {d!r}, want {self.want(-x):.20}")

    def test_above_and_between(self):
        for eta in XS + (0.3, -0.3, 1.7):
            with self.subTest(eta=eta):
                d = lk.level_loglik(self.O, eta, 1)[1]
                self.assertLess(_rel(d, self.want(eta)), TOL)

    def test_log_probability_unchanged(self):
        """ln p itself was right before; only the slope changes."""
        for x in XS:
            e = Decimal(-x)
            want = (_sig(Decimal(1) - e) - _sig(-e)).ln()
            self.assertLess(_rel(lk.level_loglik(self.O, -x, 1)[0], want), 1e-15)


class BinarySlope(unittest.TestCase):
    """p = p_min + (p_max − p_min) σ(η); dp/dη = (p_max − p_min) σ'(η) (the stored-cell factor taken as 1)."""
    O = SimpleNamespace(kind="binary", id="t.binary", p_min=0.02, p_max=0.97)

    def test_slope(self):
        span = Decimal(self.O.p_max) - Decimal(self.O.p_min)
        for x in XS + tuple(-x for x in XS):
            with self.subTest(eta=x):
                with mock.patch.object(lk, "score", lambda o, st, slopes, _x=x: (_x, np.array([1.0]))):
                    pred = lk.predict(self.O, None, True)
                want = span * _dsig(Decimal(x))
                self.assertLess(_rel(float(pred.slope[0]), want), TOL)


if __name__ == "__main__":
    unittest.main()
