"""Derived quantities and small networks wired into compile, right-hand side and the walk."""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

import _algebra_model as fx
from _model import Model, problems
from v8 import absent, integrate
from v8.rhs import Rhs

REPO = Path(__file__).resolve().parents[2]


def compiled(m: Model):
    loaded = m.load()
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def start(c, values):
    y, present, found = absent.initial_state(c, values)
    assert found == [], found
    return y, present


class Wired(unittest.TestCase):
    def test_slots_order_and_rates_by_hand(self):
        c = compiled(fx.model())
        self.assertEqual(c.derived, ("b.h", "b.s", "b.t", "nn.d"))
        self.assertEqual([n.name for n in c.algebra.nodes], ["b.h", "b.s", "nn_k", "b.t"])
        y, present = start(c, fx.START)
        rhs = Rhs(c)
        rhs.present = present
        ev = rhs.evaluate(0.0, y)
        values, rates = fx.by_hand(fx.START)
        first = c.n + len(c.inputs)
        for k, name in enumerate(c.derived):
            self.assertAlmostEqual(ev.algebra.v[first + k], values[name], places=13, msg=name)
        for name, rate in rates.items():
            self.assertAlmostEqual(ev.dy[c.cells.index(name)], rate, places=13, msg=name)

    def test_inputs_read_by_derived_quantities_become_inputs(self):
        m = Model().cell("a.x")
        m.files["mechanisms/d.yaml"] = ("derived:\n  - {name: b.age, name_ja: 年, name_en: Age, unit: y, "
                                        "expr: \"bg.age_years * 2\"}\n")
        m.mech("  - {target: a.x, role: production, source: b.age, kernel: linear, weight: 1.0}\n", ["a.x"])
        c = compiled(m)
        self.assertEqual(c.inputs, ("bg.age_years",))
        y, present = start(c, {"a.x": 0.0})
        r = integrate.run(c, y, present, 0.0, 2.0, inputs0={"bg.age_years": 30.0}, t_out=[2.0], rtol=1e-10, atol=1e-12)
        self.assertAlmostEqual(r.y[0, 0], 120.0, places=8)

    def test_sparsity_covers_every_dependency(self):
        c = compiled(fx.model())
        y, present = start(c, fx.START)
        rhs = Rhs(c)
        rhs.present = present
        f0 = rhs(0.0, y)
        pattern = set(zip(c.jac_rows.tolist(), c.jac_cols.tolist()))
        for j in range(c.n):
            y1 = y.copy()
            y1[j] += 1e-6
            for i in np.flatnonzero(rhs(0.0, y1) != f0).tolist():
                self.assertIn((i, j), pattern, (c.cells[i], c.cells[j]))

    def test_a_cycle_through_a_block_is_named(self):
        m = fx.model()
        m.files["mechanisms/00_derived.yaml"] = fx.DERIVED.replace('product:\n      - {var: a.x,',
                                                                   'product:\n      - {var: b.t,')
        found = problems(m.load())
        self.assertEqual(len(found), 1, found)
        self.assertIn("代数量成环（约定 4 要无环），环上的名字：b.h（", found[0])
        self.assertIn("b.h 读 b.t；b.t 读 小网络 nn_k；小网络 nn_k 读 b.h", found[0])

    def test_a_block_output_named_like_a_derived_entry(self):
        m = fx.model()
        m.files["mechanisms/01_mech.yaml"] = fx.MECH.replace("var: nn.d, as: derived", "var: b.s, as: derived")
        found = problems(m.load())
        self.assertTrue(any("名字 b.s 重复（另一处在 model/mechanisms/00_derived.yaml:3）" in f for f in found), found)


class Walk(unittest.TestCase):
    def test_walks_and_stops_by_name_on_a_derived_quantity(self):
        c = compiled(fx.model())
        y, present = start(c, fx.START)
        r = integrate.run(c, y, present, 0.0, 200.0, t_out=[50.0, 200.0])
        self.assertEqual(r.stopped, [])
        self.assertTrue(np.all(np.isfinite(r.y_end)))
        m = fx.model()
        m.files["mechanisms/00_derived.yaml"] = fx.DERIVED.replace("category: balance", "category: concentration")
        c = compiled(m)
        y, present = start(c, dict(fx.START, **{"a.y": -10.0, "a.x": 0.5}))
        r = integrate.run(c, y, present, 0.0, 10.0)
        text = "\n".join(p.text() for p in r.stopped)
        self.assertIn("model/mechanisms/00_derived.yaml:3: b.s: t = 0 h: 代数量 b.s = -9", text)
        self.assertIn("出了不为负的范围", text)

    def test_reading_an_absent_cell_stops_by_name(self):
        m = Model().cell("a.x").cell("a.b", scale="log", category="load", absent=True)
        m.files["mechanisms/d.yaml"] = ("derived:\n  - {name: b.v, name_ja: 量, name_en: V, unit: u, "
                                        "expr: \"exp(a.b) + a.x\"}\n")
        m.mech("  - {target: a.x, role: production, source: b.v, kernel: linear, weight: 1.0}\n"
               "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.b"])
        c = compiled(m)
        y, present = start(c, {"a.x": 1.0})
        r = integrate.run(c, y, present, 0.0, 1.0)
        self.assertIn("b.v 读的 a.b 现在不在（absent）；约定 4：代数量输入读到 absent 的 log 格时停下报错",
                      "\n".join(p.text() for p in r.stopped))

    def product_model(self, when_absent: str) -> Model:
        m = Model().cell("a.x", mean=1.0).cell("a.b", scale="log", category="load", absent=True)
        m.files["mechanisms/d.yaml"] = (
            "derived:\n  - {name: b.v, name_ja: 量, name_en: V, unit: u, product: [{vars: [{var: a.b, transform: exp"
            + when_absent + "}, {var: a.x, weight: 2.0}], transform: linear}]}\n")
        m.mech("  - {target: a.x, role: production, source: b.v, kernel: linear, weight: 1.0}\n"
               "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.b"])
        return m

    def test_a_product_item_takes_no_when_absent(self):
        """约定 4 (t5c): product items do not take when_absent."""
        got = problems(self.product_model(", when_absent: 0.5").load())
        self.assertTrue(any("d.yaml:2: derived[0].product[0].vars[0].when_absent: product 的项不接受 when_absent" in p
                            for p in got), got)

    def test_a_product_item_with_one_absent_summand_stops(self):
        """约定 4 (t5c): a derived input reading an absent log cell stops, even when the other summands are there."""
        c = compiled(self.product_model(""))
        y, present = start(c, {"a.x": 1.0})
        r = integrate.run(c, y, present, 0.0, 1.0)
        self.assertIn("b.v 读的 a.b 现在不在（absent）；约定 4", "\n".join(p.text() for p in r.stopped))
        y[c.cells.index("a.b")], present2 = math.log(3.0), np.ones(c.n, dtype=bool)
        rhs = Rhs(c)
        rhs.present = present2
        self.assertAlmostEqual(rhs.evaluate(0.0, y).dy[c.cells.index("a.x")], 3.0 + 2.0, places=14)

    def block_model(self, first_input: str) -> Model:
        m = Model().cell("a.x", mean=1.0).cell("a.b", scale="log", category="load", absent=True)
        m.files["mechanisms/n.yaml"] = (
            "neural_blocks:\n  - block_id: nn_q\n    inputs:\n      - " + first_input + "\n"
            "      - {var: a.x}\n    outputs:\n      - {var: a.x, as: rate_per_h}\n"
            "    layers:\n      - {weights: [[0.5, 0.25]], bias: [0.0], activation: linear}\n")
        m.mech("  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.b"])
        m.files["mechanisms/n.yaml"] = "variables_written: [a.x]\n" + m.files["mechanisms/n.yaml"]
        return m

    def test_a_block_input_reading_an_absent_log_cell_stops_by_name(self):
        """约定 3 第 4 条 (t5c): a block input reading an absent log cell stops, named by file, block and cell; a
        weighted-sum input stops on any absent summand, not only when all are absent."""
        for first in ("{var: a.b, transform: exp}", "{vars: [{var: a.b, transform: exp}, {var: a.x, weight: 2.0}]}"):
            with self.subTest(first=first):
                c = compiled(self.block_model(first))
                y, present = start(c, {"a.x": 1.0})
                r = integrate.run(c, y, present, 0.0, 1.0)
                text = "\n".join(p.text() for p in r.stopped)
                self.assertIn("model/mechanisms/n.yaml:5: ", text)
                self.assertIn("小网络 nn_q 读的 a.b 现在不在（absent）；约定 3 第 4 条：小网络输入读到 absent 的 log 格时报错停下",
                              text)
                y[c.cells.index("a.b")], everyone = math.log(3.0), np.ones(c.n, dtype=bool)
                rhs = Rhs(c)
                rhs.present = everyone
                want = 0.5 * 3.0 + 0.25 * 1.0 if first.startswith("{var:") else 0.5 * (3.0 + 2.0) + 0.25 * 1.0
                self.assertAlmostEqual(rhs.evaluate(0.0, y).dy[c.cells.index("a.x")], want, places=14)

    def test_twice_and_under_every_hash_seed(self):
        digests = {walk_digest() for _ in range(2)}
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO), str(REPO / "tests" / "v8")]))
        code = "import test_algebra as t; print(t.walk_digest())"
        for seed in range(12):
            out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=dict(env, PYTHONHASHSEED=str(seed)),
                                 capture_output=True, text=True, check=True)
            digests.add(out.stdout.strip())
        self.assertEqual(len(digests), 1, digests)


def walk_digest() -> str:
    c = compiled(fx.model())
    y, present = start(c, fx.START)
    r = integrate.run(c, y, present, 0.0, 500.0, t_out=[10.0, 100.0, 500.0])
    assert r.stopped == [], r.stopped
    h = hashlib.sha256(c.digest().encode())
    h.update(r.y_end.tobytes() + r.y.tobytes())
    return h.hexdigest()


class Batched(unittest.TestCase):
    """Consecutive formulas evaluated as one numpy block (algebra_batch) give, bit for bit, what reading every
    tape step by step gives: values, absent marks, out-of-domain reports, absent reads and the Jacobian's entries
    (arbitrary numbers, no medical content)."""

    def model(self) -> Model:
        m = Model().cell("a.x").cell("a.y").cell("a.b", scale="log", category="load", absent=True)
        m.files["mechanisms/d.yaml"] = (
            "derived:\n"
            "  - {name: b.p, name_ja: 量, name_en: P, unit: u, expr: \"a.x^2 / (1 + abs(a.y)) - sqrt(a.x) * log10(a.x + 2)\"}\n"
            "  - {name: b.q, name_ja: 量, name_en: Q, unit: u, expr: \"hill(b.p, 2.0, 3.0) * exp(a.y) + ln(a.x + 1.5) - -b.p\"}\n"
            "  - {name: b.r, name_ja: 量, name_en: R, unit: u, expr: \"b.q * b.p + 2^-1 * a.x^a.y - b.p / b.q\"}\n"
            "  - {name: b.v, name_ja: 量, name_en: V, unit: u, expr: \"exp(a.b) + b.r\"}\n"
            "  - {name: b.w, name_ja: 量, name_en: W, unit: u, expr: \"b.v * b.v + sigmoid(a.y, 0.5, 2.0) * b.r\"}\n")
        m.mech("  - {target: a.x, role: production, source: b.w, kernel: linear, weight: 0.01}\n"
               "  - {target: a.y, role: production, source: b.r, kernel: linear, weight: 0.01}\n"
               "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.y", "a.b"])
        return m

    def test_block_equals_step_by_step(self):
        from v8 import algebra
        from v8.jacobian import AnalyticJacobian
        c = compiled(self.model())
        rng = np.random.default_rng(1)
        ix, iy, ib = (c.cells.index(n) for n in ("a.x", "a.y", "a.b"))
        seen_bad = seen_absent = 0
        for trial in range(40):
            y = np.zeros(c.n)
            y[ix], y[iy], y[ib] = rng.uniform(-1.0, 3.0), rng.uniform(-2.0, 2.0), rng.uniform(-1.0, 1.0)
            present = np.ones(c.n, dtype=bool)
            present[ib] = trial % 3 != 0
            v = np.concatenate([y, np.zeros(len(c.inputs))])
            absent_slot = np.concatenate([~present, np.zeros(len(c.inputs), dtype=bool)])
            got = algebra.Evaluator(c, batch=True).evaluate(v.copy(), absent_slot.copy())
            want = algebra.Evaluator(c, batch=False).evaluate(v.copy(), absent_slot.copy())
            np.testing.assert_array_equal(got.v, want.v)
            np.testing.assert_array_equal(got.absent, want.absent)
            self.assertEqual(repr(got.bad_curves), repr(want.bad_curves))   # repr: a nan input equals itself
            self.assertEqual(got.absent_reads, want.absent_reads)
            seen_bad += bool(want.bad_curves)
            seen_absent += bool(want.absent_reads)
            rhs_a, rhs_b = Rhs(c), Rhs(c)
            rhs_b.algebra = algebra.Evaluator(c, batch=False)
            rhs_a.present = rhs_b.present = present
            for x, w in zip(AnalyticJacobian(c, rhs_a).compute_entries(0.0, y),
                            AnalyticJacobian(c, rhs_b).compute_entries(0.0, y)):
                np.testing.assert_array_equal(x, w)
        self.assertTrue(seen_bad and seen_absent, (seen_bad, seen_absent))   # both report paths were exercised

    def test_rows_of_another_evaluators_values(self):
        """likelihood.State evaluates with an Evaluator of its own and asks the Jacobian for the rows: the rows follow
        the plan of the evaluator that gave the values, and equal the Jacobian's own."""
        import types
        from v8 import algebra
        from v8.jacobian import AnalyticJacobian
        c = compiled(self.model())
        y = np.zeros(c.n)
        for name, x in (("a.x", 1.3), ("a.y", -0.4), ("a.b", 0.2)):
            y[c.cells.index(name)] = x
        v = np.concatenate([y, np.zeros(len(c.inputs))])
        absent_slot = np.zeros(len(v), dtype=bool)
        jac = AnalyticJacobian(c, Rhs(c))
        for batch in (True, False):
            other = algebra.Evaluator(c, batch=batch).evaluate(v.copy(), absent_slot.copy())
            own = jac.rhs.algebra.evaluate(v.copy(), absent_slot.copy())
            got, _ = jac.derived_rows(types.SimpleNamespace(algebra=other))
            want, _ = jac.derived_rows(types.SimpleNamespace(algebra=own))
            self.assertEqual(sorted(got), sorted(want))
            for slot in want:
                np.testing.assert_array_equal(got[slot], want[slot])


if __name__ == "__main__":
    unittest.main()
