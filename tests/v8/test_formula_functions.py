"""The §4 built-ins of a derived ``expr`` (exp, ln, log10, sqrt, abs): stops outside their domain, static
warnings, and the analytic Jacobian of a model using them against central differences."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model, problems
from test_jacobian import central
from v8 import absent, domain_warn, integrate
from v8.jacobian import AnalyticJacobian
from v8.rhs import Rhs


def model(formula: str, s_mean: float = 2.0) -> Model:
    m = (Model().cell("a.x", mean=1.0).cell("a.s", scale="signed", category="balance", mean=s_mean)
         .cell("a.k", scale="log_capacity", category="capacity", mean=0.5))
    m.files["mechanisms/00_derived.yaml"] = (
        f"derived:\n  - {{name: b.v, name_ja: 量, name_en: V, unit: u, expr: \"{formula}\"}}\n")
    return m.mech("  - {target: a.x, role: production, source: b.v, kernel: softplus, weight: 1.0}\n"
                  "  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 0.5}\n"
                  "  - {target: a.s, role: signed_rate, source: a.x, kernel: linear, weight: -0.1}\n"
                  "  - {target: a.k, role: signed_rate, source: a.s, kernel: tanh, weight: 0.01}\n",
                  ["a.x", "a.s", "a.k"])


def START(s_mean: float = 2.0) -> dict:
    return {"a.x": 1.0, "a.s": s_mean, "a.k": 0.5}


def compiled(m: Model):
    loaded = m.load()
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


class Stops(unittest.TestCase):
    def check(self, formula: str, words: str):
        c = compiled(model(formula, s_mean=-1.0))
        y, present, found = absent.initial_state(c, START(s_mean=-1.0))
        self.assertEqual(found, [])
        r = integrate.run(c, y, present, 0.0, 1.0)
        text = "\n".join(p.text() for p in r.stopped)
        self.assertIn(f"00_derived.yaml:2: derived[0]: t = 0 h: b.v: {words}，读到 -1（来自 式子里）", text)

    def test_log10_of_a_negative_stops_by_name(self):
        self.check("log10(a.s)", "log10 要求 x > 0")

    def test_sqrt_of_a_negative_stops_by_name(self):
        self.check("sqrt(a.s) + 1", "sqrt 要求 x ≥ 0")

    def test_ln_of_a_negative_stops_by_name(self):
        self.check("ln(a.s)", "ln 要求 x + offset > 0")

    def test_abs_has_no_domain(self):
        c = compiled(model("abs(a.s) + sqrt(abs(a.s))", s_mean=-1.0))
        y, present, _ = absent.initial_state(c, START(s_mean=-1.0))
        self.assertEqual(integrate.run(c, y, present, 0.0, 1.0).stopped, [])


class Warned(unittest.TestCase):
    def test_log10_and_sqrt_reading_a_value_that_can_be_negative(self):
        loaded = model("sqrt(a.s) + log10(a.k) + abs(a.s) + sqrt(exp(a.k)) + log10(a.x)").load()
        self.assertEqual(problems(loaded), [])
        got = sorted(p.text() for p in domain_warn.warnings(loaded))
        self.assertEqual(len(got), 2, got)
        self.assertIn("derived[0].expr: 按写法看可能出定义域：log10 直接读 a.k 的存储值（scale: log_capacity，"
                      "category: capacity），这个值可以取负；log10 要求 x > 0（约定 4）", got[0])
        self.assertIn("sqrt 直接读 a.s", got[1])


class Jacobian(unittest.TestCase):
    def test_built_ins_against_central_differences(self):
        c = compiled(model("sqrt(a.x * exp(a.k)) - log10(a.x + 2) * abs(a.s - 1) + exp(-a.s) + ln(a.x)"))
        y0, present, _ = absent.initial_state(c, START())
        rng = np.random.default_rng(4)
        rhs = Rhs(c)
        rhs.present = present
        jac = AnalyticJacobian(c, rhs)
        for _ in range(6):
            y = y0 + rng.uniform(-0.4, 0.4, c.n)
            got = jac(0.0, y).toarray()
            want = central(rhs, 0.0, y, present)
            np.testing.assert_allclose(got, want, rtol=1e-6, atol=1e-8 * max(1.0, float(np.abs(want).max())))


if __name__ == "__main__":
    unittest.main()
