"""One shape for a reading's slope (stack-2 乙2): a check that reads a derived quantity which itself reads an outside
input gives Prediction.slope over the stored cells only, (n,), for a continuous ``reads``, an ``expr`` and a
binary term alike; the slope matches central differences of the predicted value over the cells; laplace_glue's
Findings takes it as it is (no cut there any more)."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model, problems
from v8 import absent, laplace_glue as G, likelihood as lk, observe

OBS = """\
module_id: obs
observations:
  - {observation_id: c_reads, name_ja: 甲, name_en: A, kind: continuous, reads: b.e, unit: u,
     noise: {family: normal, on: linear, scale: 0.5}}
  - {observation_id: c_expr, name_ja: 乙, name_en: B, kind: continuous, expr: "2 * b.e + a.y", unit: u,
     noise: {family: normal, on: linear, scale: 0.5}}
  - observation_id: bin
    name_ja: 所見
    name_en: Finding
    kind: binary
    probability:
      link: logistic
      p_min: 0.05
      p_max: 0.95
      intercept: -0.5
      terms:
        - {var: b.e, kernel: sigmoid, midpoint: 1.0, slope: 2.0, weight: 0.7}
"""


def setup():
    m = Model().cell("a.x", mean=1.5).cell("a.y", mean=0.8)
    m.mech("  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 1.0}\n"
           "  - {target: a.y, role: clearance, source: a.y, kernel: linear, weight: 1.0}\n", ["a.x", "a.y"])
    m.files["mechanisms/00_derived.yaml"] = (
        "derived:\n  - {name: b.e, name_ja: 量, name_en: E, unit: u, expr: \"a.x * a.y + input.k\"}\n")
    m.files["observations/o.yaml"] = OBS
    loaded = m.load(inputs=["input.k"])
    assert problems(loaded) == [], problems(loaded)
    os_ = observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes)
    assert os_.problems == [], os_.problems
    return loaded.compiled, os_.entries


class OneShape(unittest.TestCase):
    def setUp(self):
        self.c, self.ob = setup()
        self.assertIn("input.k", self.c.inputs)
        self.y, self.present, found = absent.initial_state(self.c, {"a.x": 1.5, "a.y": 0.8})
        self.assertEqual(found, [])
        self.inputs = G.input_vector(self.c, {"input.k": 0.3})

    def predict(self, oid, y):
        return lk.predict(self.ob[oid], lk.State(self.c, y, self.present, self.inputs))

    def test_slope_over_the_cells_and_against_differences(self):
        n = self.c.n
        for oid in ("c_reads", "c_expr", "bin"):
            p = self.predict(oid, self.y)
            self.assertTrue(p.ok, (oid, p.problem))
            self.assertEqual(np.shape(p.slope), (n,), oid)
            for i in range(n):
                h = 1e-6 * max(1.0, abs(self.y[i]))
                up, dn = self.y.copy(), self.y.copy()
                up[i] += h
                dn[i] -= h
                want = (self.predict(oid, up).value - self.predict(oid, dn).value) / (2 * h)
                self.assertAlmostEqual(p.slope[i], want, delta=1e-6 * max(1.0, abs(want)), msg=(oid, i))

    def test_findings_takes_the_slope_as_it_is(self):
        readings = [(self.ob["c_reads"], 0.0, 2.0, None), (self.ob["c_expr"], 0.0, 3.0, None),
                    (self.ob["bin"], 0.0, "有", None)]
        f = G.Findings(
            self.c,
            readings,
            inputs_at=lambda t: {"input.k": 0.3},
            weight_mode=G.WEIGHT_MODE_OLD,
        )
        rd = f(self.y[None, :], self.present[None, :])
        self.assertEqual(f.problems, [])
        self.assertTrue(np.isfinite(rd.logp))
        self.assertEqual(rd.grad.shape, (1, self.c.n))
        self.assertEqual(rd.info[0].shape, (3, self.c.n))


if __name__ == "__main__":
    unittest.main()
