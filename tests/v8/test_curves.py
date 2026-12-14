"""Each of the twelve curves of 约定 2.3 against its formula written out by hand."""
from __future__ import annotations

import math
import unittest

import numpy as np

from v8 import curves

X = np.array([0.0, 0.3, 1.0, 2.5, 7.0])


def row(name, **given):
    out = []
    for p, default in curves.CURVES[name].params:
        out.append(given.get(p, default))
    out += [0.0] * (curves.WIDTH - len(out))
    return np.tile(np.array(out, dtype=float), (len(X), 1))


def run(name, x=X, **given):
    return curves.apply(name, x, row(name, **given)[: len(x)])


class Formulas(unittest.TestCase):
    def close(self, got, want):
        np.testing.assert_allclose(got, want, rtol=1e-14, atol=1e-300)

    def test_linear(self):
        self.close(run("linear"), X)
        self.close(run("linear", center=1.5, scale=-2.0, bias=0.25), -2.0 * (X - 1.5) + 0.25)

    def test_softplus_divides_by_slope(self):
        want = [math.log1p(math.exp(3.0 * (x - 1.0))) / 3.0 for x in X]
        self.close(run("softplus", threshold=1.0, slope=3.0), want)
        far = run("softplus", np.array([50.0, 51.0]), threshold=1.0, slope=3.0)
        self.assertAlmostEqual(far[1] - far[0], 1.0, places=12)   # slope 1 above the threshold

    def test_sigmoid_and_floor_ceil(self):
        self.close(run("sigmoid", midpoint=1.0, slope=2.0), [1 / (1 + math.exp(-2.0 * (x - 1.0))) for x in X])
        self.close(run("sigmoid", midpoint=1.0, slope=-2.0, floor=0.35, ceil=1.0),
                   [0.35 + 0.65 / (1 + math.exp(2.0 * (x - 1.0))) for x in X])

    def test_hill_and_inv_hill(self):
        K, n = 1.7, 2.5
        self.close(run("hill", K=K, n=n), [x ** n / (K ** n + x ** n) for x in X])
        self.close(run("inv_hill", K=K, n=n), [K ** n / (K ** n + x ** n) for x in X])
        self.assertEqual(run("hill", np.array([0.0]), K=K, n=n)[0], 0.0)
        self.assertEqual(run("inv_hill", np.array([0.0]), K=K, n=n)[0], 1.0)
        self.close(run("hill", K=K, n=n, floor=0.2, ceil=0.9), [0.2 + 0.7 * x ** n / (K ** n + x ** n) for x in X])
        tiny = run("hill", np.array([1e-6]), K=1.0, n=4.0)[0]
        self.assertAlmostEqual(tiny / 1e-24, 1.0, places=12)   # no cancellation far below K

    def test_ratios(self):
        self.close(run("ratio_to_ref", ref=100.0), X / 100.0)
        self.close(run("inv_ratio_to_ref", ref=100.0, offset=0.5), 100.0 / (X + 0.5))

    def test_exp_ln_power(self):
        for name in ("exp", "exp_log_cap"):
            self.close(run(name), np.exp(X))
            self.close(run(name, scale=-1.0, center=0.5), np.exp(-(X - 0.5)))
        self.close(run("ln", X[1:]), np.log(X[1:]))
        self.close(run("ln", ref=2.0, offset=1.0), np.log((X + 1.0) / 2.0))
        self.close(run("power", exponent=4.0, ref=2.0), (X / 2.0) ** 4)

    def test_tanh_and_one_minus(self):
        self.close(run("tanh"), np.tanh(X))
        small = run("tanh", np.array([1e-20]))[0]
        self.assertEqual(small, 1e-20)   # defaults are tanh itself, digit for digit
        self.close(run("tanh", center=1.0, scale=0.5, floor=0.0, ceil=2.0), 1.0 + np.tanh(0.5 * (X - 1.0)))
        self.close(run("one_minus"), 1.0 - X)

    def test_twelve_names_and_their_defaults(self):
        self.assertEqual(len(curves.NAMES), 13)   # 12 rows; exp and exp_log_cap share one
        self.assertEqual(curves.CURVES["sigmoid"].params[0], ("midpoint", None))
        self.assertEqual(dict(curves.CURVES["tanh"].params)["floor"], -1.0)


class Domains(unittest.TestCase):
    def test_domain_edges(self):
        x = np.array([-1e-12, 0.0, 1.0])
        self.assertEqual(curves.domain_bad("hill", x, row("hill", K=1.0, n=1.0)[:3]).tolist(), [True, False, False])
        self.assertEqual(curves.domain_bad("ln", x, row("ln", offset=0.0)[:3]).tolist(), [True, True, False])
        self.assertEqual(curves.domain_bad("power", x, row("power", exponent=-1.0)[:3]).tolist(), [True, True, False])
        self.assertEqual(curves.domain_bad("power", x, row("power", exponent=2.0)[:3]).tolist(), [True, False, False])
        self.assertFalse(curves.domain_bad("linear", x, row("linear")[:3]).any())


if __name__ == "__main__":
    unittest.main()
