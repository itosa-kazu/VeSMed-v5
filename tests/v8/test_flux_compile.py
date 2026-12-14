"""Compiled index arrays: numbered by name, the same bytes for the same files, every field where it belongs."""
from __future__ import annotations

import re
import unittest

import numpy as np

from _model import Model, problems
from v8 import curves
from v8.flux_compile import HOURS_PER_YEAR, KIND_GATE, KIND_TAU_GATE

PRODUCTION = """\
  - {target: d.b, role: production, source: d.c, kernel: linear, weight: 0.5, space: physical, rate_unit: per_year}
"""
TRANSFER = """\
  - role: transfer
    from: d.c
    to: d.a
    kernel: linear
    weight: 0.2
    stoichiometry: 3.0
    gates:
      - {var: d.l, transform: inv_hill, K: 1.0, n: 2.0}
      - {var: d.l, transform: hill, K: 1.0, n: 2.0, when_absent: 0.25}
"""
EQUILIBRIUM = """\
  - target: d.a
    role: target_equilibrium
    base: 2.0
    tau_h: {base: 4.0, gates: [{var: input.k, transform: linear}]}
"""
FLUXES = PRODUCTION + TRANSFER + EQUILIBRIUM


def model(files: dict[str, str] | None = None) -> Model:
    m = (Model().cell("d.c").cell("d.a").cell("d.b", scale="log", category="load", mean=0.0)
         .cell("d.l", scale="log", category="load", absent=True, extinction=-3.0))
    for name, text in (files or {"mechanisms/m.yaml": FLUXES}).items():
        written = sorted(set(re.findall(r"(?:target|from|to): (d\.\w+)", text)))
        m.mech(text, written, file=name)
    return m


class Compile(unittest.TestCase):
    def test_arrays(self):
        loaded = model().load(["input.k"])
        self.assertEqual(problems(loaded), [])
        c = loaded.compiled
        self.assertEqual(c.cells, ("d.a", "d.b", "d.c", "d.l"))
        self.assertEqual(c.inputs, ("input.k",))
        self.assertEqual(c.absent_log.tolist(), [False, False, False, True])
        self.assertEqual(np.isnan(c.extinction).tolist(), [True, True, True, False])
        self.assertEqual(c.x_role.tolist(), [0, 4, 3])                       # file order: production, transfer, eq
        self.assertEqual(c.x_rate.tolist(), [1.0 / HOURS_PER_YEAR, 1.0, 1.0])
        self.assertEqual(list(zip(c.k_flux.tolist(), c.k_cell.tolist(), c.k_coef.tolist(), c.k_convert.tolist())),
                         [(0, 1, 1.0, True), (1, 2, -1.0, False), (1, 0, 3.0, False), (2, 0, 1.0, False)])
        gates = c.f_kind == KIND_GATE
        self.assertEqual(c.f_absent_value[gates].tolist(), [1.0, 0.25])       # inv_hill default 1.0; when_absent
        self.assertEqual(c.f_curve[c.f_kind == KIND_TAU_GATE].tolist(), [curves.CURVE_ID["linear"]])
        tau_part = np.flatnonzero(c.f_kind[c.p_factor] == KIND_TAU_GATE)
        self.assertEqual(c.p_slot[tau_part].tolist(), [c.n])                 # the input sits after the cells
        pairs = set(zip(c.jac_rows.tolist(), c.jac_cols.tolist()))
        self.assertTrue({(1, 2), (2, 3), (0, 3), (0, 2), (0, 0)} <= pairs)  # b<-c, c<-l, a<-l, a<-c, a<-a
        self.assertNotIn((1, 0), pairs)

    def test_same_bytes_whatever_the_file_order(self):
        one = model().load(["input.k"]).compiled.digest()
        again = model().load(["input.k"]).compiled.digest()
        split = {"mechanisms/z_first.yaml": PRODUCTION + EQUILIBRIUM, "mechanisms/a_second.yaml": TRANSFER}
        other = model(split).load(["input.k"]).compiled
        self.assertEqual(one, again)
        self.assertEqual(other.cells, ("d.a", "d.b", "d.c", "d.l"))
        self.assertEqual(other.x_role.tolist(), [4, 0, 3])                   # fluxes in (file, line) order

    def test_only_inputs_some_flux_reads(self):
        c = Model().cell("d.x").mech("  - {target: d.x, role: clearance, source: d.x, kernel: linear, "
                                     "weight: 1.0}\n", ["d.x"]).load().compiled
        self.assertEqual(c.inputs, ())

    def test_no_compile_while_anything_is_wrong(self):
        loaded = model().load()   # input.k is then unknown
        self.assertIsNone(loaded.compiled)
        self.assertTrue(any("名字 input.k 不存在" in p for p in problems(loaded)), problems(loaded))


if __name__ == "__main__":
    unittest.main()
