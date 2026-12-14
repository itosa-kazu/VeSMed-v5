"""Probes (single pushes) and the mechanism report: reading, walking, the drift table, the curve table."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from _model import Model, problems
from v8 import absent, integrate, report_mechanism
from v8.integrate import Change
from v8.probes import drift, read_probes, walk

TIGHT = dict(rtol=1e-10, atol=1e-12)


def model() -> Model:
    m = Model().cell("a.x", mean=1.0).cell("a.s", scale="signed", category="balance", mean=0.0)
    m.cell("a.b", scale="log", category="load", absent=True, extinction=-5.0)
    m.files["mechanisms/00_d.yaml"] = ("derived:\n  - {name: d.v, name_ja: 和の量, name_en: Sum, unit: mg, "
                                       "expr: \"a.x + exp(a.s)\"}\n")
    return m.mech("""\
  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 0.5}
  - {target: a.x, role: production, weight: 1.0, gates: [{var: bg.dose, transform: linear}]}
  - {target: a.b, role: clearance, weight: 0.5}
  - {target: a.s, role: target_equilibrium, base: 0.0, tau_h: 2.0}
  - {target: a.s, role: production, weight: 1.0,
     gates: [{vars: [{var: a.b, transform: exp}], transform: hill, K: 1.0, n: 2.0}]}
""", ["a.x", "a.b", "a.s"])


PROBES = """\
probes:
  - probe_id: seed_b
    name_ja: 負荷を入れる
    duration_h: 10.0
    times_h: [0.0, 2.0, 10.0]
    push: {op: seed_log, var: a.b, value: 1.0, at_h: 1.0}
    show: [a.s, d.v]
  - probe_id: add_x
    duration_h: 6.0
    times_h: [0.0, 3.0, 6.0]
    push: {op: add, var: a.x, value: 2.0, at_h: 3.0}
  - probe_id: dose_on
    duration_h: 8.0
    times_h: [8.0, 4.0]
    push: {op: set_input, var: bg.dose, value: 3.0, at_h: 0.0, stop_h: 4.0}
"""

BAD = """\
probes:
  - probe_id: bad1
    duration_h: 5.0
    times_h: [0.0, 9.0]
    push: {op: seed_log, var: a.x, value: 1.0, at_h: 1.0}
    color: red
  - probe_id: bad2
    duration_h: 5.0
    times_h: [1.0]
    push: {op: add, var: a.bb, value: 1.0, at_h: 6.0, stop_h: 7.0}
    show: [a.q]
  - probe_id: bad3
    duration_h: 5.0
    times_h: [1.0]
    push: {op: multiply, var: bg.dosee, value: x, at_h: 1.0}
"""


def compiled():
    loaded = model().load(["bg.dose"])
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def probes_from(text: str, c):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "probes"
        root.mkdir()
        (root / "p.yaml").write_bytes(text.encode("utf-8"))
        return read_probes(root, c)


class Reading(unittest.TestCase):
    def test_good_probes_are_read(self):
        got, found = probes_from(PROBES, compiled())
        self.assertEqual(found, [])
        self.assertEqual([p.probe_id for p in got], ["seed_b", "add_x", "dose_on"])
        self.assertEqual(got[2].times_h, (4.0, 8.0))
        self.assertEqual((got[2].push.op, got[2].push.stop_h), ("set_input", 4.0))
        self.assertEqual(got[0].show, ("a.s", "d.v"))

    def test_every_problem_by_name_and_line(self):
        _, found = probes_from(BAD, compiled())
        f = "probes/p.yaml"
        self.assertEqual(sorted(p.text() for p in found), sorted([
            f"{f}:4: probes[0].times_h[1]: 要一个 0 到 duration_h 之间的数，读到的是数 9.0",
            f"{f}:5: probes[0].push.var: seed_log 只播 absent_by_default 的 log 格（约定 1.3 / 7.2），a.x 不是",
            f"{f}:6: probes[0].color: 认不出的字段 'color'",
            f"{f}:10: probes[1].push.var: 要写格的名字，读到的是文字 'a.bb'（最像：a.b）",
            f"{f}:10: probes[1].push.at_h: 要在 0 到 duration_h（5）之间，读到 6",
            f"{f}:10: probes[1].push.stop_h: 要在 0 到 duration_h（5）之间，读到 7",
            f"{f}:10: probes[1].push.stop_h: stop_h 只跟 op: set_input 写",
            f"{f}:11: probes[1].show[0]: 要写格或代数量的名字，读到的是文字 'a.q'（最像：a.x）",
            f"{f}:15: probes[2].push.op: 要写 seed_log / add / subtract / set_input 之一，读到的是文字 'multiply'",
            f"{f}:15: probes[2].push.var: 要写格的名字，读到的是文字 'bg.dosee'",
            f"{f}:15: probes[2].push.value: 要一个有限的数，读到的是文字 'x'",
        ]))


class Walking(unittest.TestCase):
    def setUp(self):
        self.c = compiled()
        self.probes = {p.probe_id: p for p in probes_from(PROBES, self.c)[0]}
        self.y0, self.p0, found = absent.initial_state(self.c, {"a.x": 1.0, "a.s": 0.0})
        self.assertEqual(found, [])

    def test_seed_log_is_the_seeding_change(self):
        w = walk(self.c, self.y0, self.p0, {"bg.dose": 0.5}, self.probes["seed_b"], **TIGHT)
        r = integrate.run(self.c, self.y0, self.p0, 0.0, 10.0, inputs0={"bg.dose": 0.5},
                          changes=(Change(1.0, seeds={"a.b": 1.0}),), t_out=[0.0, 2.0, 10.0],
                          solver=integrate.SOLVER, jacobian=integrate.JACOBIAN, **TIGHT)   # the probes' default
        np.testing.assert_array_equal(w.y, r.y)
        b = self.c.cells.index("a.b")
        self.assertEqual(w.present[:, b].tolist(), [False, True, True])
        self.assertAlmostEqual(w.y[1, b], 0.5, places=8)                         # 1 - 0.5 * (2 - 1)
        x, s = w.y[2, self.c.cells.index("a.x")], w.y[2, self.c.cells.index("a.s")]
        self.assertAlmostEqual(w.derived[2, 0], x + math.exp(s), places=12)

    def test_add_moves_the_cell_at_its_time(self):
        w = walk(self.c, self.y0, self.p0, {"bg.dose": 0.5}, self.probes["add_x"], **TIGHT)
        x = w.y[:, self.c.cells.index("a.x")]
        self.assertEqual(w.t.tolist(), [0.0, 3.0, 6.0])
        self.assertAlmostEqual(x[1], 1.0, places=8)                              # 2d + (x0 - 2d) e^{-t/2}, d = 0.5
        self.assertAlmostEqual(x[2], 1.0 + 2.0 * math.exp(-1.5), places=8)        # just before the add at 3 h is 1.0
        self.assertAlmostEqual(w.derived[2, 0], x[2] + 1.0, places=8)

    def test_subtract_out_of_domain_is_reported_not_clipped(self):
        p = self.probes["add_x"]
        p = p.__class__(p.probe_id, None, None, p.duration_h, p.times_h,
                        p.push.__class__("subtract", "a.x", 5.0, 3.0, None), (), p.place)
        w = walk(self.c, self.y0, self.p0, {"bg.dose": 0.5}, p, **TIGHT)
        self.assertIn("a.x: t = 3 h: subtract 5 后成了 -4，出了这一格的定义域；程序不夹断", w.stopped[0].text())

    def test_set_input_and_its_stop(self):
        w = walk(self.c, self.y0, self.p0, {"bg.dose": 0.5}, self.probes["dose_on"], **TIGHT)
        x = w.y[:, self.c.cells.index("a.x")]
        at4 = 6.0 + (1.0 - 6.0) * math.exp(-2.0)
        self.assertAlmostEqual(x[0], at4, places=7)
        self.assertAlmostEqual(x[1], 1.0 + (at4 - 1.0) * math.exp(-2.0), places=7)

    def test_drift_walks_n_days(self):
        w = drift(self.c, self.y0, self.p0, {"bg.dose": 0.25}, 2.0, **TIGHT)
        self.assertEqual(w.t.tolist(), [0.0, 48.0])
        self.assertAlmostEqual(w.y[1, self.c.cells.index("a.x")], 0.5 + 0.5 * math.exp(-24.0), places=9)


class Report(unittest.TestCase):
    def test_command_line_prints_n_names_units_and_curves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            m = model()
            m.files["probes/p.yaml"] = PROBES
            m.files["background_mechanisms/00_inputs.yaml"] = (
                "background_inputs:\n  - {name: bg.dose, name_ja: 量, name_en: Dose}\n")
            m.write(root)
            out = Path(tmp) / "report.txt"
            report_mechanism.main([str(root), "--out", str(out), "--tag", "夹具", "--days", "3", "--people", "2",
                                   "--seed", "5", "--input", "bg.dose=0.5"])
            text = out.read_text(encoding="utf-8")
        self.assertIn("读核结果（机制，夹具）", text)
        self.assertIn("没有问题。", text)
        self.assertNotIn("probes", text.split("漂移表")[0].split("这一批没核")[1])
        self.assertIn("每人不加任何推力走 N = 3 天（72 小时）；人从人群起点抽（种子 5，2 人）。", text)
        self.assertIn("外给输入：bg.dose = 0.5", text)
        self.assertIn("## 第 2 人（种子 5）", text)
        self.assertIn("d.v | 和の量 | mg | 代数量 | ", text)
        self.assertIn("a.b | セル | u | log | 不在 | 不在 |", text)
        self.assertIn("## seed_b　負荷を入れる", text)
        self.assertIn("推力：op seed_log，a.b 1，在 1 h；走 10 h。", text)
        self.assertIn("名字 | 日本語 | 单位 | 0 h | 2 h | 10 h", text)
        self.assertIn("### model/mechanisms/00_d.yaml", text)
        seed_section = text.split("## seed_b")[1].split("## add_x")[0]
        self.assertNotIn("a.x |", seed_section)                       # show: only a.s and d.v
        self.assertIn("舍入贴边", text.split("## seed_b")[0])                # the drift table ends with the tally
        self.assertIn("舍入贴边", seed_section)                              # and so does every probe table
        self.assertIn("到 4 h 回到起点值", text)


class Defaults(unittest.TestCase):
    def test_walks_default_to_the_analytic_jacobian_with_gmres(self):
        # batch 23n: group walks, probes, drift and reports use analytic + GMRES unless told otherwise.
        from unittest import mock
        from v8 import ensemble, probes
        c = Model().cell("d.x", mean=1.0).mech(
            "  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}\n", ["d.x"]).load().compiled
        y0, p0, _ = absent.initial_state(c, {"d.x": 1.0})
        seen = []
        real = integrate.run

        def spy(*a, **k):
            seen.append((k["solver"], k["jacobian"]))
            return real(*a, **k)
        with mock.patch.object(probes.integrate, "run", spy):
            probes.drift(c, y0, p0, {}, 1.0)
            probes.drift(c, y0, p0, {}, 1.0, solver="lu", jacobian="difference")
        self.assertEqual(seen, [(integrate.SOLVER, integrate.JACOBIAN), ("lu", "difference")])
        w = ensemble.Walker(mock.Mock(compiled=c), 20.0, 75.0, {}, 1, 0)
        self.assertEqual((w.solver, w.jacobian), (integrate.SOLVER, integrate.JACOBIAN))
        key = lambda j: ensemble.group_key({"model_combined": "m", "code_combined": "c"}, 75.0, {}, 1, 0,  # noqa: E731
                                           integrate.RTOL, "gmres", j)
        self.assertNotEqual(key("analytic"), key("difference"))


if __name__ == "__main__":
    unittest.main()
