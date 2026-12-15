"""A case's treatments -> input.* over time (写法约定 t5c §8 第 1–3 条, §6.3 第 4 条): open, stop, change of dose, two
treatments overlapping, the breakpoints the integrator restarts at, and treatments already on before presentation."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from test_treatment_schema import model
from v8 import background, ensemble, integrate
from v8 import treatment as T

M = model().load_all()
C, TX = M.compiled, M.treatments
INF = math.inf
COURSE = [
    {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 24.0, "dose": 40.0},          # standard dose: 1.0
    {"treatment_id": "drug_a", "start_h": 24.0, "stop_h": 48.0, "dose": 60.0, "route": "po"},   # changed: 1.5
    {"treatment_id": "proc_c", "start_h": 12.0, "stop_h": None},                       # no dose concept: 1.0
    {"treatment_id": "proc_b", "start_h": 6.0, "stop_h": None},                        # pulse [6, 8]
]


def plan(entries=COURSE):
    p, found = T.read(TX, entries)
    return p, [q.text() for q in found]


class Timetable(unittest.TestCase):
    def test_open_stop_change_and_overlap(self):
        p, found = plan()
        self.assertEqual(found, [])
        self.assertEqual(p.windows, {"input.drug_a": [(0.0, 24.0, 1.0), (24.0, 48.0, 1.5)],
                                     "input.proc_b": [(6.0, 8.0, 1.0)], "input.proc_c": [(12.0, INF, 1.0)]})
        self.assertEqual([g.route for g in p.given], ["iv", "po", "procedure", "procedure"])   # default_route
        at = lambda t: p.inputs_at(C, t)   # noqa: E731
        self.assertEqual(at(-1.0), {"input.drug_a": 0.0, "input.proc_b": 0.0, "input.proc_c": 0.0})
        self.assertEqual(at(0.0)["input.drug_a"], 1.0)
        self.assertEqual(at(24.0)["input.drug_a"], 1.5)                    # a switch at t has happened at t
        self.assertEqual(at(48.0)["input.drug_a"], 0.0)
        self.assertEqual((at(7.0)["input.proc_b"], at(8.0)["input.proc_b"]), (1.0, 0.0))
        self.assertEqual(at(30.0), {"input.drug_a": 1.5, "input.proc_b": 0.0, "input.proc_c": 1.0})   # overlapping
        self.assertEqual(at(1e6)["input.proc_c"], 1.0)                     # still on
        self.assertEqual([(ch.t, dict(ch.inputs)) for ch in p.changes(C, -10.0, 100.0)],
                         [(0.0, {"input.drug_a": 1.0}), (6.0, {"input.proc_b": 1.0}), (8.0, {"input.proc_b": 0.0}),
                          (12.0, {"input.proc_c": 1.0}), (24.0, {"input.drug_a": 1.5}), (48.0, {"input.drug_a": 0.0})])
        self.assertEqual([ch.t for ch in p.changes(C, 6.0, 24.0)], [8.0, 12.0])   # strictly inside
        self.assertEqual(plan([])[0].inputs_at(C, 0.0),
                         {"input.drug_a": 0.0, "input.proc_b": 0.0, "input.proc_c": 0.0})   # nothing declared: 0.0

    def test_problems_by_name(self):
        _, found = plan([{"treatment_id": "drug_x", "start_h": 0.0, "stop_h": None},
                         {"treatment_id": "drug_a", "start_h": 0.0},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 5.0, "interval_h": 8.0},
                         {"treatment_id": "proc_c", "start_h": 0.0, "stop_h": 5.0, "dose": 2.0},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 5.0, "dose": 1.0, "dose_unit": "g"},
                         {"treatment_id": "drug_a", "start_h": 5.0, "stop_h": 5.0},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 5.0, "dose": -1.0, "route": "oral"}])
        text = "\n".join(found)
        self.assertIn("treatments[0].treatment_id: 没有这种治疗 'drug_x'（最像：drug_a）", text)
        self.assertIn("treatments[1]: 缺 stop_h（约定 t6c 8 第 2 条；stop_h 写 null 表示持续至病例结束）", text)
        self.assertIn("treatments[2].interval_h: 认不出的字段 'interval_h'", text)
        self.assertIn("treatments[3].dose: proc_c 没有剂量概念", text)
        self.assertIn("treatments[4].dose_unit: 给的剂量单位是 'g'，drug_a 的 dose_unit 是 'mg'：约定没写这两个单位之间的换算", text)
        self.assertIn("treatments[5].stop_h: stop_h = 5.0 不在 start_h = 5.0 之后", text)
        self.assertIn("treatments[6].dose: dose 要一个不为负的有限数", text)
        self.assertIn("treatments[6].route: route 要写 iv / po / im / inhaled / sc / procedure 之一，给的是 'oral'", text)
        p, found = plan([{"treatment_id": "proc_b", "start_h": 1.0, "stop_h": 30.0, "dose_unit": None}])
        self.assertEqual((found, p.windows), ([], {"input.proc_b": [(1.0, 3.0, 1.0)]}))
        self.assertIn("pulse_and_hold 的开窗是 [start_h, start_h + pulse_duration_h] = [1, 3] h", p.notes[0])

    def test_overlap_is_summed_and_listed(self):
        """t6c §8 第 2 / 3 条: entries of one treatment_id may overlap; input is their sum; the spans are listed."""
        p, found = plan([{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 10.0},
                         {"treatment_id": "drug_a", "start_h": 5.0, "stop_h": 20.0, "dose": 60.0},
                         {"treatment_id": "proc_c", "start_h": 0.0, "stop_h": None}])
        self.assertEqual(found, [])
        self.assertEqual([p.value("input.drug_a", t) for t in (1.0, 5.0, 9.9, 10.0, 25.0)], [1.0, 2.5, 2.5, 1.5, 0.0])
        self.assertEqual(p.overlaps, ["input.drug_a: treatments[0] 和 treatments[1] 在 [5, 10) h 重叠，这段取两条之和 "
                                      "1 + 1.5（约定 t6c 8 第 2 / 3 条）"])
        self.assertEqual([(ch.t, dict(ch.inputs)) for ch in p.changes(C, -1.0, 30.0)],
                         [(0.0, {"input.drug_a": 1.0, "input.proc_c": 1.0}), (5.0, {"input.drug_a": 2.5}),
                          (10.0, {"input.drug_a": 1.5}), (20.0, {"input.drug_a": 0.0})])

    def test_relative_dose_raw_dose_note_and_stop_unreported(self):
        """t6c §8 第 2 / 3 条: relative_dose is the input; raw_dose_note and stop_unreported are not computed with."""
        p, found = plan([{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None, "relative_dose": 5.0,
                          "raw_dose_note": "mPSL 1 g", "stop_unreported": True},
                         {"treatment_id": "drug_a", "start_h": -48.0, "stop_h": -24.0, "raw_dose_note": "PSL 30 mg"}])
        self.assertEqual(found, [])
        self.assertEqual(p.windows, {"input.drug_a": [(-48.0, -24.0, 1.0), (0.0, INF, 5.0)]})
        self.assertEqual([g.relative_dose for g in p.given], [5.0, None])
        _, found = plan([{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None, "relative_dose": 2.0, "dose": 40.0},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None, "relative_dose": 0.0},
                         {"treatment_id": "proc_c", "start_h": 0.0, "stop_h": None, "relative_dose": 2.0},
                         {"treatment_id": "proc_b", "start_h": 0.0, "stop_h": None, "relative_dose": 2.0},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None, "dose_text": "40 mg"},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 5.0, "stop_unreported": True},
                         {"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None, "stop_unreported": "yes"}])
        text = "\n".join(found)
        self.assertIn("treatments[0].relative_dose: relative_dose 与 dose / dose_unit 互斥", text)
        self.assertIn("treatments[1].relative_dose: relative_dose 要一个 > 0 的有限数", text)
        self.assertIn("treatments[2].relative_dose: proc_c 没有剂量概念（开启时为 1.0），病例却给了 relative_dose", text)
        self.assertIn("treatments[3].relative_dose: proc_b 是 pulse_and_hold", text)
        self.assertIn("treatments[4].dose_text: 字段 'dose_text' 约定 t6c 8 第 2 条不再写，现在叫 raw_dose_note", text)
        self.assertIn("treatments[5].stop_unreported: stop_unreported: true（病历没写停药时刻）又写了 stop_h = 5.0", text)
        self.assertIn("treatments[6].stop_unreported: stop_unreported 要 true / false", text)

    def test_start_not_written(self):
        """t6c §8 第 2 条: continuous only; adult from max(ref, age_t0 - 1.0) years; below ref from t0 - 168 h."""
        e = {"treatment_id": "drug_a", "start_h": None, "stop_h": None}
        on = lambda age: T.read(TX, [e], age_t0=age, ref_age=20.0)[0].windows["input.drug_a"][0][0]   # noqa: E731
        self.assertEqual((on(64.0), on(20.5), on(20.0), on(15.0)), (-8766.0, -4383.0, -0.0, -168.0))
        p, found = T.read(TX, [e], age_t0=64.0, ref_age=20.0)
        self.assertEqual((found, p.given[0].start_h, p.value("input.drug_a", -8000.0)), ([], None, 1.0))
        _, found = T.read(TX, [{"treatment_id": "proc_b", "start_h": None, "stop_h": None}, e,
                               {"treatment_id": "drug_a", "start_h": None, "stop_h": -9000.0}], age_t0=64.0, ref_age=20.0)
        text = "\n".join(q.text() for q in found)
        self.assertIn("treatments[0].start_h: proc_b 是 pulse_and_hold：start_h: null 只许用于 mode: continuous", text)
        self.assertIn("treatments[2].stop_h: stop_h = -9000.0 不在 start_h: null 定下的起点 -8766 h", text)
        self.assertNotIn("treatments[1]", text)
        self.assertIn("start_h: null 的起点要就诊年龄和参考年龄才定得了", "\n".join(plan([e])[1]))

    def test_walk_restarts_at_every_switch(self):
        """rx.a = 0.5 u - 0.25 (0.7 d.g / 100 + 0.8 rx.c + 0.3) rx.a with u = 1.0 on [0, 24), 1.5 on [24, 48): by hand."""
        p, _ = plan(COURSE[:2])
        i = C.index()
        y = np.zeros(C.n)
        y[[i["d.x"], i["d.g"], i["d.l"]]] = [2.0, 90.0, 0.5]
        changes = p.changes(C, 0.0, 60.0)
        r = integrate.run(C, y, np.ones(C.n, dtype=bool), 0.0, 60.0, inputs0=p.inputs_at(C, 0.0), changes=changes,
                          t_out=(24.0, 48.0, 60.0), rtol=1e-10, atol=1e-13, jacobian="analytic")
        self.assertEqual(r.stopped, [])
        self.assertGreaterEqual(r.stats["solver_starts"], 1 + len(changes))
        k = 0.25 * (0.7 * 0.9 + 0.3)
        a24 = 0.5 / k * (1 - math.exp(-k * 24))
        a48 = 0.75 / k + (a24 - 0.75 / k) * math.exp(-k * 24)
        for row, want in zip(r.y[:, i["rx.a"]], (a24, a48, a48 * math.exp(-k * 12))):
            self.assertAlmostEqual(row, want, delta=1e-8 * want)


class BeforePresentation(unittest.TestCase):
    def schedule(self, age):
        items, _ = background.draw(M.background, 20.0, age, {}, 0, 0)
        sch, found = background.schedule(M.background, items, 20.0, age)
        self.assertEqual(found, [])
        return sch

    def test_windows_on_the_walk(self):
        age = 30.0
        sch = self.schedule(age)
        t0 = 10 * 8766.0
        p, _ = plan([{"treatment_id": "drug_a", "start_h": -5 * 8766.0, "stop_h": None, "dose": 20.0},   # chronic, on
                     {"treatment_id": "proc_c", "start_h": -20 * 8766.0, "stop_h": -100.0},              # began before 20
                     {"treatment_id": "proc_b", "start_h": 3.0, "stop_h": None}])                       # after t0
        T.into_schedule(sch, p, M.config)
        self.assertEqual(sch.windows["input.drug_a"], [(t0 - 5 * 8766.0, t0, 0.5)])
        self.assertEqual(sch.windows["input.proc_c"], [(0.0, t0 - 100.0, 1.0)])
        self.assertNotIn("input.proc_b", sch.windows)
        self.assertIn("input.proc_c 从就诊前 175320 h 起开；前推从就诊前 87660 h 起，之前那段不在前推里", sch.skipped)
        self.assertEqual(sch.inputs_at(C, t0)["input.drug_a"], 0.5)          # still on at presentation
        self.assertEqual([ch.t for ch in sch.changes(C, 0.0, t0)], [t0 - 5 * 8766.0, t0 - 100.0])
        bare = self.schedule(age)                                           # 6.3 第 4 条: nothing declared
        self.assertEqual({n: v for n, v in bare.inputs_at(C, t0).items() if n.startswith("input.")},
                         {"input.drug_a": 0.0, "input.proc_b": 0.0, "input.proc_c": 0.0})
        after = T.after_presentation(C, sch, p, 4.0)
        self.assertEqual((after["input.proc_b"], after["input.drug_a"]), (1.0, 0.5))

    def test_below_the_reference_age_the_short_window_takes_treatments_back_to_168_h(self):
        """约定 6.2 (a1 copy) / 6.3 第 4 条: presentation below 20, treatments on before it (start_h < 0) are in the
        short window, at most back to t0 - 168 h; with neither short items nor such treatments there is no walk."""
        age = 15.0
        sch = self.schedule(age)
        t0 = sch.t_end
        self.assertTrue(sch.young)
        self.assertEqual(sch.t_start, t0)                                   # nothing short: no walk yet
        p, _ = plan([{"treatment_id": "drug_a", "start_h": -500.0, "stop_h": None, "dose": 20.0},   # cut at -168
                     {"treatment_id": "proc_c", "start_h": -50.0, "stop_h": -10.0},
                     {"treatment_id": "proc_b", "start_h": 3.0, "stop_h": None}])                  # after t0
        T.into_schedule(sch, p, M.config)
        self.assertEqual(sch.t_start, t0 - 168.0)
        self.assertEqual(sch.windows["input.drug_a"], [(t0 - 168.0, t0, 0.5)])
        self.assertEqual(sch.windows["input.proc_c"], [(t0 - 50.0, t0 - 10.0, 1.0)])
        self.assertNotIn("input.proc_b", sch.windows)
        self.assertIn("input.drug_a 从就诊前 500 h 起开；就诊未满 20 岁，短期窗最多往前到就诊前 168 h（约定 6.2），"
                      "之前那段不在前推里", sch.skipped)
        none = self.schedule(age)
        T.into_schedule(none, plan([{"treatment_id": "proc_b", "start_h": 3.0, "stop_h": None}])[0], M.config)
        self.assertEqual(none.t_start, none.t_end)                          # only after t0: still no walk

    def test_group_walk_below_the_reference_age_with_a_treatment_on_before_presentation(self):
        """age 15, proc_c on 100 h before presentation: the short window runs it (was: no walk, rx.c = 0)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            model().write(root)
            g, found = ensemble.walk(root, 15.0, {}, 2, 0, rtol=1e-9,
                                     treatments=[{"treatment_id": "proc_c", "start_h": -100.0, "stop_h": None}])
        self.assertEqual((found, g.stopped), ([], {}))
        i = {name: k for k, name in enumerate(g.cells)}
        np.testing.assert_allclose(g.end[:, i["rx.c"]], 6.0 / 6.6 * (1 - math.exp(-660.0)), rtol=1e-7)

    def test_group_walk_with_a_treatment_on_before_presentation(self):
        """proc_c on 100 h before presentation, still on: rx.c = 6 / 6.6 (1 - e^(-6.6 * 100)) at presentation."""
        age = 20.0 + 200.0 / 8766.0
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            model().write(root)
            g, found = ensemble.walk(root, age, {}, 2, 0, rtol=1e-9,
                                     treatments=[{"treatment_id": "proc_c", "start_h": -100.0, "stop_h": None}])
            bare, _ = ensemble.walk(root, age, {}, 2, 0, rtol=1e-9)
            _, bad = ensemble.walk(root, age, {}, 2, 0, treatments=[{"treatment_id": "proc_x", "start_h": 0.0,
                                                                       "stop_h": None}])
        self.assertEqual((found, g.stopped, bare.stopped), ([], {}, {}))
        i = {name: k for k, name in enumerate(g.cells)}
        np.testing.assert_allclose(g.end[:, i["rx.c"]], 6.0 / 6.6 * (1 - math.exp(-660.0)), rtol=1e-7)
        np.testing.assert_array_equal(bare.end[:, i["rx.c"]], 0.0)
        self.assertNotEqual(g.key, bare.key)
        self.assertIn("没有这种治疗 'proc_x'", bad[0].text())


if __name__ == "__main__":
    unittest.main()
