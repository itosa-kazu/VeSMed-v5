"""What the guard names at one state: cells out of their domain, curve inputs out of theirs, reversed flows."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model, problems
from v8 import guard
from v8.rhs import Rhs


def found(m: Model, values: dict[str, float], absent_now: tuple[str, ...] = ()) -> list[str]:
    loaded = m.load()
    assert problems(loaded) == [], problems(loaded)
    c = loaded.compiled
    r = Rhs(c)
    for name in absent_now:
        r.present[c.cells.index(name)] = False
    y = np.array([values.get(name, 0.0) for name in c.cells])
    return [p.text() for p in guard.check(c, r.evaluate(2.5, y), y, r.present)]


class Cells(unittest.TestCase):
    def test_nonneg_and_fraction_cells_are_named_with_the_fluxes_pushing_them(self):
        m = (Model().cell("d.x").cell("d.f", category="fraction", mean=0.5)
             .cell("d.s", scale="signed", category="balance", mean=0.0)
             .mech("""\
  - {target: d.x, role: signed_rate, weight: -2.0}
  - {target: d.x, role: signed_rate, weight: -0.5}
  - {target: d.f, role: signed_rate, weight: 1.0}
""", ["d.x", "d.f"]))
        text = found(m, {"d.x": -0.001, "d.f": 1.0001, "d.s": -7.0})
        self.assertEqual(len(text), 2, text)
        self.assertIn("model/patient_schema/cells.yaml:3: d.x: t = 2.5 h: d.x = -0.001，出了不为负的范围；往那边推它的通路："
                      "model/mechanisms/m.yaml:6 fluxes[0]（signed_rate，-2/h）；model/mechanisms/m.yaml:7 fluxes[1]"
                      "（signed_rate，-0.5/h）", text)
        self.assertTrue(any("d.f = 1.0001，出了 0 到 1 的范围" in t and "fluxes[2]（signed_rate，1/h）" in t
                            for t in text), text)
        self.assertEqual(found(m, {"d.x": 0.0, "d.f": 1.0, "d.s": -7.0}), [])   # the edge itself is inside

    def test_not_finite(self):
        m = Model().cell("d.s", scale="signed", category="balance", mean=0.0).mech(
            "  - {target: d.s, role: signed_rate, weight: 1.0}\n", ["d.s"])
        self.assertTrue(any("d.s 成了 nan，不是有限数" in t for t in found(m, {"d.s": float("nan")})))


class Fluxes(unittest.TestCase):
    def test_curve_domain_reversal_tau_and_absent_transfer(self):
        m = (Model().cell("d.x").cell("d.s", scale="signed", category="balance", mean=0.0)
             .cell("d.l", scale="log", category="load", absent=True, extinction=-5.0)
             .cell("d.k", scale="log", category="load", mean=0.0)
             .mech("""\
  - {target: d.x, role: production, source: d.s, kernel: hill, K: 1.0, n: 2.0, weight: 1.0}
  - {target: d.x, role: production, source: d.s, kernel: linear, weight: 1.0}
  - {target: d.s, role: target_equilibrium, base: 0.0, tau_h: {base: 2.0, gates: [{var: d.s, transform: linear}]}}
  - {role: transfer, from: d.k, to: d.l, kernel: exp, scale: -1.0, weight: -1.0}
  - {target: d.s, role: signed_rate, weight: 1.0, gates: [{var: d.s, transform: ln, offset: 1.0}]}
""", ["d.x", "d.s", "d.k", "d.l"]))
        text = found(m, {"d.x": 1.0, "d.s": -1.5, "d.k": 0.0}, absent_now=("d.l",))
        joined = "\n".join(text)
        self.assertIn("m.yaml:8: fluxes[0]: t = 2.5 h: hill 要求输入 x ≥ 0，读到 -1.5（来自 d.s）", joined)
        self.assertIn("m.yaml:9: fluxes[1]: t = 2.5 h: production 的值 = -1.5/h 为负，方向反转了", joined)
        self.assertIn("m.yaml:10: fluxes[2]: t = 2.5 h: tau_eff = -3，要 > 0", joined)
        self.assertIn("m.yaml:11: fluxes[3]: t = 2.5 h: transfer 的通量为负（-1/h），要从不在（absent）的 d.l 往回搬："
                      "约定 1.3 说负的 transfer 通量流向 absent 的 to 端时程序停下报错", joined)
        self.assertIn("m.yaml:12: fluxes[4]: t = 2.5 h: ln 要求 x + offset > 0，读到 -1.5（来自 d.s）", joined)

    def test_absent_ends_and_base_from(self):
        """1.3: a transfer from an absent cell moves nothing (no problem); base_from reading an absent cell stops."""
        m = (Model().cell("d.x").cell("d.k", scale="log", category="load", mean=0.0)
             .cell("d.l", scale="log", category="load", absent=True, extinction=-5.0)
             .cell("d.e", scale="signed", category="balance", mean=0.0)
             .mech("""\
  - {role: transfer, from: d.l, to: d.x, source: d.k, kernel: exp, weight: 1.0}
  - {target: d.e, role: target_equilibrium, base_from: d.l, tau_h: 2.0}
""", ["d.x", "d.l", "d.e"]))
        joined = "\n".join(found(m, {"d.x": 1.0, "d.k": 0.0, "d.e": 0.0}, absent_now=("d.l",)))
        self.assertNotIn("fluxes[0]", joined)
        self.assertIn("m.yaml:8: fluxes[1]: t = 2.5 h: base_from 读的 d.l 现在不在（absent）：约定 1.3 说 base_from 不得指向 "
                      "absent 的 log 格，程序停下", joined)

    def test_physical_equilibrium_on_a_log_cell_needs_a_positive_target(self):
        # 约定 2.1 第 4 条 (t3): du/dt = (ln T_eq_phys - u) / tau_eff requires T_eq_phys > 0.
        m = (Model().cell("d.s", scale="signed", category="balance", mean=0.0)
             .cell("d.p", scale="log", category="concentration", mean=0.0)
             .mech("  - {target: d.p, role: target_equilibrium, base_from: d.s, tau_h: 2.0, space: physical}\n",
                   ["d.p"]))
        joined = "\n".join(found(m, {"d.s": -0.5, "d.p": 0.0}))
        self.assertIn("m.yaml:5: fluxes[0]: t = 2.5 h: space: physical 的平衡值 T_eq = -0.5，要 > 0 才能取 ln", joined)
        self.assertEqual(found(m, {"d.s": 0.5, "d.p": 0.0}), [])


if __name__ == "__main__":
    unittest.main()
