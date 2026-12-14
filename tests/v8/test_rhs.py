"""The right-hand side against rates worked out by hand (约定 1.1, 1.3, 2.1; 答问 5)."""
from __future__ import annotations

import math
import unittest

import numpy as np

from _model import Model, problems
from v8.rhs import Inputs, Rhs


def compiled(m: Model, inputs=None):
    loaded = m.load(inputs)
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def rate(c, values: dict[str, float], present: dict[str, bool] | None = None, inputs=None, t: float = 0.0):
    r = Rhs(c)
    y = np.array([values.get(name, 0.0) for name in c.cells])
    for name, on in (present or {}).items():
        r.present[c.cells.index(name)] = on
    if inputs:
        r.inputs = Inputs(np.array([inputs[n][0] for n in c.inputs]), np.array([inputs[n][1] for n in c.inputs]), 0.0)
    ev = r.evaluate(t, y)
    return {name: ev.dy[i] for i, name in enumerate(c.cells)}, ev


class Scales(unittest.TestCase):
    def test_log_native_and_physical(self):
        c = compiled(Model().cell("d.p", scale="log", category="concentration", mean=0.0)
                     .cell("d.q", scale="log_capacity", category="capacity", mean=0.0)
                     .mech("""\
  - {target: d.p, role: clearance, weight: 0.3}
  - {target: d.p, role: production, weight: 2.0, space: physical}
  - {target: d.q, role: signed_rate, weight: 0.5, space: physical}
  - {target: d.q, role: signed_rate, weight: 0.7, rate_unit: per_year}
""", ["d.p", "d.q"]))
        u, eta = math.log(5.0), 0.4
        dy, _ = rate(c, {"d.p": u, "d.q": eta})
        self.assertAlmostEqual(dy["d.p"], -0.3 + 2.0 / 5.0, places=14)          # d lnC/dt = -k + (dC/dt)/C
        self.assertAlmostEqual(dy["d.q"], 0.5 * math.exp(-eta) + 0.7 / 8766.0, places=14)

    def test_target_equilibrium_both_spaces_and_gated_tau(self):
        c = compiled(Model().cell("d.p", scale="log", category="concentration", mean=0.0)
                     .cell("d.x", mean=1.0).cell("d.s", scale="signed", category="balance", mean=0.0)
                     .mech("""\
  - {target: d.p, role: target_equilibrium, base: 20.0, tau_h: 4.0, space: physical,
     gates: [{var: d.x, transform: ratio_to_ref, ref: 2.0}]}
  - target: d.s
    role: target_equilibrium
    base_from: d.x
    tau_h: {base: 3.0, gates: [{var: d.x, transform: inv_ratio_to_ref, ref: 4.0}]}
    add_terms:
      - {var: d.p, transform: exp, weight: 0.1}
      - {var: d.x, gates: [{var: d.x, transform: ratio_to_ref, ref: 4.0}]}
""", ["d.p", "d.s"]))
        u, x, s = math.log(6.0), 3.0, -0.5
        dy, ev = rate(c, {"d.p": u, "d.x": x, "d.s": s})
        target_p = 20.0 * x / 2.0
        self.assertAlmostEqual(dy["d.p"], (math.log(target_p) - u) / 4.0, places=14)   # 2.1.4: du/dt = (ln T - u)/tau
        self.assertAlmostEqual(ev.target[0], target_p, places=12)
        tau_s = 3.0 * 4.0 / x
        add = 0.1 * 6.0 + 1.0 * x * (x / 4.0)          # weight * transform * prod(gates); defaults linear, 1.0
        self.assertAlmostEqual(dy["d.s"], (x * 1.0 + add - s) / tau_s, places=14)
        self.assertAlmostEqual(ev.tau[1], tau_s, places=14)

    def test_inputs_are_affine_in_time(self):
        c = compiled(Model().cell("d.s", scale="signed", category="balance", mean=0.0)
                     .mech("  - {target: d.s, role: signed_rate, source: bg.age_years, kernel: linear, weight: 2.0}\n",
                           ["d.s"]))
        dy, _ = rate(c, {}, inputs={"bg.age_years": (20.0, 1.0 / 8766.0)}, t=8766.0)
        self.assertAlmostEqual(dy["d.s"], 2.0 * 21.0, places=12)


class Transfer(unittest.TestCase):
    def test_from_loses_what_to_gains_times_stoichiometry(self):
        c = compiled(Model().cell("d.a", mean=4.0).cell("d.b", mean=0.0).cell("d.g", mean=2.0)
                     .mech("""\
  - role: transfer
    from: d.a
    to: d.b
    kernel: linear
    weight: 0.25
    stoichiometry: 3.0
    gates: [{var: d.g, transform: hill, K: 1.0, n: 1.0}]
""", ["d.a", "d.b"]))
        dy, ev = rate(c, {"d.a": 4.0, "d.b": 0.0, "d.g": 2.0})
        f = 0.25 * 4.0 * (2.0 / 3.0)
        self.assertAlmostEqual(dy["d.a"], -f, places=14)
        self.assertAlmostEqual(dy["d.b"], 3.0 * f, places=14)
        self.assertEqual(dy["d.b"], -3.0 * dy["d.a"])


class Absent(unittest.TestCase):
    def test_absent_reads(self):
        c = compiled(Model().cell("d.l", scale="log", category="load", absent=True, extinction=-5.0)
                     .cell("d.a", mean=1.0).cell("d.b", mean=1.0).cell("d.c", mean=1.0)
                     .mech("""\
  - {target: d.l, role: signed_rate, weight: 0.5}
  - {target: d.a, role: production, source: d.l, kernel: exp, weight: 1.0}
  - {target: d.b, role: production, weight: 1.0, gates: [{var: d.l, transform: inv_hill, K: 1.0, n: 1.0}]}
  - {target: d.c, role: production, weight: 1.0, gates: [{var: d.l, transform: linear, when_absent: 0.3}]}
""", ["d.l", "d.a", "d.b", "d.c"]))
        dy, _ = rate(c, {"d.l": 7.0}, present={"d.l": False})
        self.assertEqual((dy["d.l"], dy["d.a"], dy["d.b"], dy["d.c"]), (0.0, 0.0, 1.0, 0.3))
        dy, _ = rate(c, {"d.l": math.log(2.0)})
        self.assertAlmostEqual(dy["d.l"], 0.5)
        self.assertAlmostEqual(dy["d.a"], 2.0)
        self.assertAlmostEqual(dy["d.b"], 1.0 / (1.0 + math.log(2.0)))   # inv_hill reads ln C as written
        self.assertAlmostEqual(dy["d.c"], math.log(2.0))


if __name__ == "__main__":
    unittest.main()
