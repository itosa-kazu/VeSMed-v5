"""Treatment files (写法约定 t5c §8): the treatments section read into objects, one test per kind of problem, and the
fluxes compiled into the same right-hand side and analytic Jacobian (checked entry by entry against differences)."""
from __future__ import annotations

import unittest

import numpy as np

from _model import Model
from test_jacobian import central
from v8 import domain_warn, integrate, report_treatment
from v8.jacobian import AnalyticJacobian
from v8.rhs import Inputs, Rhs

TREATMENTS = """\
module_id: tx_test
treatments:
  - treatment_id: drug_a
    name_ja: 薬A
    name_en: Drug A
    mode: continuous
    default_route: iv
    dose_unit: mg
    standard_dose:
      default: 40.0
      prior: {distribution: lognormal, median: 40.0, log_sd: 0.3}
  - treatment_id: proc_b
    name_ja: 処置B
    name_en: Procedure B
    mode: pulse_and_hold
    default_route: procedure
    pulse_duration_h: 2.0
  - {treatment_id: proc_c, name_ja: 処置C, name_en: Procedure C, mode: continuous, default_route: procedure}
variables_written: [rx.a, rx.b, rx.c, d.x]
fluxes:
  - {target: rx.a, role: production, source: input.drug_a, kernel: linear, weight: 0.5}
  - target: rx.a
    role: clearance
    source: rx.a
    kernel: linear
    weight: 0.25
    gates: [{vars: [{var: d.g, transform: ratio_to_ref, ref: 100.0, weight: 0.7}, {var: rx.c, weight: 0.8}],
             transform: linear, bias: 0.3}]
  - {target: rx.b, role: production, source: input.proc_b, kernel: linear, weight: 4.0,
     gates: [{var: rx.b, transform: one_minus}]}
  - {target: rx.c, role: production, source: input.proc_c, kernel: linear, weight: 6.0,
     gates: [{var: rx.c, transform: one_minus}]}
  - {target: rx.c, role: clearance, source: rx.c, kernel: linear, weight: 0.6}
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 0.3,
     gates: [{var: rx.a, transform: hill, K: 0.5, n: 1.5}, {var: rx.b, transform: one_minus}]}
"""


def model(text: str = TREATMENTS, file: str = "treatments/01_tx.yaml") -> Model:
    m = Model().cell("d.x", mean=2.0).cell("d.g", mean=90.0).cell("d.l", scale="log", category="load", mean=0.5)
    for name, cat in (("rx.a", "concentration"), ("rx.b", "fraction"), ("rx.c", "fraction")):
        m.cell(name, category=cat, absent=True)
    m.mech("  - {target: d.x, role: production, weight: 0.6}\n", ["d.x"])
    m.files[file] = text
    return m


def problem_texts(text: str, file: str = "treatments/01_tx.yaml") -> list[str]:
    return [p.text() for p in model(text, file).load_all().problems]


class Reads(unittest.TestCase):
    def test_treatments_read_and_fluxes_compiled(self):
        m = model().load_all()
        self.assertEqual([p.text() for p in m.problems], [])
        tx = m.treatments.treatments
        self.assertEqual(sorted(tx), ["drug_a", "proc_b", "proc_c"])
        a, b, c = tx["drug_a"], tx["proc_b"], tx["proc_c"]
        self.assertEqual((a.input, a.mode, a.default_route, a.dose_unit, a.standard_dose, a.pulse_duration_h),
                         ("input.drug_a", "continuous", "iv", "mg", 40.0, None))
        self.assertEqual((a.prior.family, a.prior.a, a.prior.b), ("lognormal", 40.0, 0.3))
        self.assertEqual((b.mode, b.dose_unit, b.standard_dose, b.prior, b.pulse_duration_h),
                         ("pulse_and_hold", None, None, None, 2.0))
        self.assertEqual((c.name_ja, c.name_en, c.default_route), ("処置C", "Procedure C", "procedure"))
        self.assertEqual((a.place.text(), a.place.where), ("model/treatments/01_tx.yaml:3", "treatments[0]"))
        comp = m.compiled
        self.assertEqual(comp.inputs, ("input.drug_a", "input.proc_b", "input.proc_c"))
        tx_fluxes = [x for x in m.loaded.fluxes.fluxes if x.place.file.endswith("01_tx.yaml")]
        self.assertEqual(len(tx_fluxes), 6)
        self.assertEqual(m.not_checked, [])                    # nothing of the treatments file is left unchecked

    def test_right_hand_side_by_hand_and_jacobian_against_differences(self):
        m = model().load_all()
        c = m.compiled
        i = c.index()
        rhs = Rhs(c)
        rhs.present = np.ones(c.n, dtype=bool)
        rhs.inputs = Inputs(np.array([1.25, 1.0, 1.0]), np.zeros(3), 0.0)
        y = np.zeros(c.n)
        y[[i["d.x"], i["d.g"], i["d.l"], i["rx.a"], i["rx.b"], i["rx.c"]]] = [2.0, 90.0, 0.5, 0.8, 0.3, 0.6]
        dy = rhs(0.0, y)
        gate = 0.7 * 90.0 / 100.0 + 0.8 * 0.6 + 0.3
        self.assertAlmostEqual(dy[i["rx.a"]], 0.5 * 1.25 - 0.25 * 0.8 * gate, places=13)
        self.assertAlmostEqual(dy[i["rx.b"]], 4.0 * 0.7, places=13)                  # one_minus gate
        self.assertAlmostEqual(dy[i["rx.c"]], 6.0 * 0.4 - 0.6 * 0.6, places=13)
        hill = 0.8 ** 1.5 / (0.5 ** 1.5 + 0.8 ** 1.5)
        self.assertAlmostEqual(dy[i["d.x"]], 0.6 - 0.3 * 2.0 * hill * 0.7, places=13)
        J = AnalyticJacobian(c, rhs)(0.0, y).toarray()
        np.testing.assert_allclose(J, central(rhs, 0.0, y, rhs.present), rtol=1e-6, atol=1e-8)

    def test_a_course_with_the_input_on_then_off(self):
        """rx.c with clearance falls back after its input stops; rx.b without clearance holds (约定 8 第 3 条)."""
        m = model().load_all()
        c = m.compiled
        i = c.index()
        y = np.zeros(c.n)
        y[[i["d.x"], i["d.g"], i["d.l"]]] = [2.0, 90.0, 0.5]
        on = {"input.drug_a": 0.0, "input.proc_b": 1.0, "input.proc_c": 1.0}
        off = integrate.Change(2.0, inputs={"input.proc_b": 0.0, "input.proc_c": 0.0})
        r = integrate.run(c, y, np.ones(c.n, dtype=bool), 0.0, 30.0, inputs0=on, changes=(off,), t_out=(2.0, 30.0),
                          rtol=1e-9, atol=1e-12, jacobian="analytic")
        self.assertEqual(r.stopped, [])
        b2 = 1.0 - np.exp(-4.0 * 2.0)
        self.assertAlmostEqual(r.y[0, i["rx.b"]], b2, places=7)
        self.assertAlmostEqual(r.y[1, i["rx.b"]], b2, places=7)                       # holds after the pulse
        k = 6.0 + 0.6
        c2 = 6.0 / k * (1.0 - np.exp(-k * 2.0))
        self.assertAlmostEqual(r.y[0, i["rx.c"]], c2, places=7)
        self.assertAlmostEqual(r.y[1, i["rx.c"]], c2 * np.exp(-0.6 * 28.0), places=7)  # falls back

    def test_domain_warning_reaches_treatment_fluxes(self):
        text = TREATMENTS.replace("{var: rx.a, transform: hill, K: 0.5, n: 1.5}", "{var: d.l, transform: hill, K: 0.5, n: 1.5}")
        loaded = model(text).load_all().loaded
        found = [p.text() for p in domain_warn.warnings(loaded)]
        self.assertEqual(len(found), 1)
        self.assertIn("model/treatments/01_tx.yaml:", found[0])
        self.assertIn("hill 直接读 d.l 的存储值（scale: log", found[0])


class Readcheck(unittest.TestCase):
    def test_report_lines(self):
        m = model().load_all()
        text = report_treatment.readcheck(m, "test")
        self.assertIn("这里列 treatments/ 的文件和 treatments 段的问题 0 条", text)
        self.assertIn("治疗 3 种（continuous 2、pulse_and_hold 1；有剂量概念 1 种）", text)
        self.assertIn("通路 6 条（其中读代数量的 0 条）；读 input.* 的 3 条", text)
        self.assertIn("| proc_b | 処置B | Procedure B | pulse_and_hold | procedure | — | — | — | 2 | 1：rx.b | "
                      "rx.b 没有 clearance（脉冲后保持）", text)
        self.assertIn("| drug_a | 薬A | Drug A | continuous | iv | mg | 40 | lognormal(40, 0.3) | — | 1：rx.a | —", text)
        bad = model(TREATMENTS.replace("route: iv", "route: oral")).load_all()
        text = report_treatment.readcheck(bad, "test")
        self.assertIn("treatments 段的问题 1 条", text)
        self.assertIn("model/treatments/01_tx.yaml:7: treatments[0].default_route: 要写 iv", text)


class Problems(unittest.TestCase):
    def has(self, want: str, text: str, file: str = "treatments/01_tx.yaml") -> None:
        found = problem_texts(text, file)
        self.assertTrue(any(want in p for p in found), found)

    def test_sections(self):
        self.has("variables: treatments/ 的文件里认不出的顶层段 'variables'（约定 8：这类文件只写 module_id、treatments、"
                 "variables_written、fluxes）",
                 TREATMENTS + "variables:\n  - {name: rx.q, name_ja: q, name_en: q, unit: '1', scale: linear, "
                              "category: fraction, absent_by_default: true}\n")
        self.has("treatments: treatments 要写在 treatments/ 里（约定 0.1、8）", TREATMENTS, "mechanisms/tx.yaml")
        self.has("写到了 d.x，它不在本文件的 variables_written 里", TREATMENTS.replace(", d.x]", "]"))
        self.has("treatments: 要写成列表", TREATMENTS.replace("treatments:\n  - treatment_id: drug_a",
                                                         "treatments: {}\nx:\n  - treatment_id: drug_a"))

    def test_fields(self):
        self.has("mode: 要写 continuous / pulse_and_hold 之一，读到的是文字 'continous'（最像：continuous）",
                 TREATMENTS.replace("mode: continuous\n    default_route: iv", "mode: continous\n    default_route: iv"))
        self.has("default_route: 要写 iv / po / im / inhaled / sc / procedure 之一", TREATMENTS.replace("route: iv", "route: oral"))
        self.has("treatments[0]: 缺 name_ja", TREATMENTS.replace("    name_ja: 薬A\n", ""))
        self.has("treatments[0].dosage_unit: 认不出的字段 'dosage_unit'", TREATMENTS.replace("dose_unit: mg", "dosage_unit: mg"))
        self.has("treatment_id 'Drug-A' 不合约定 0.2", TREATMENTS.replace("treatment_id: drug_a", "treatment_id: Drug-A"))
        self.has("treatments[2].treatment_id: treatment_id drug_a 重复（另一处在 model/treatments/01_tx.yaml:3）",
                 TREATMENTS.replace("treatment_id: proc_c", "treatment_id: drug_a")
                 .replace("input.proc_c", "input.drug_a"))

    def test_dose_and_pulse(self):
        self.has("写了 dose_unit 却没写 standard_dose", TREATMENTS.replace(
            "    standard_dose:\n      default: 40.0\n      prior: {distribution: lognormal, median: 40.0, log_sd: 0.3}\n", ""))
        self.has("写了 standard_dose 却没写 dose_unit", TREATMENTS.replace("    dose_unit: mg\n", ""))
        self.has("standard_dose.default 要 > 0", TREATMENTS.replace("default: 40.0", "default: 0.0"))
        self.has("treatments[0].standard_dose: 缺 prior", TREATMENTS.replace(
            "      prior: {distribution: lognormal, median: 40.0, log_sd: 0.3}\n", ""))
        self.has("prior.distribution: 要写 normal / lognormal 之一", TREATMENTS.replace("distribution: lognormal", "distribution: gamma"))
        self.has("standard_dose.prior.log_sd: log_sd 要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0），读到的是 0.0", TREATMENTS.replace("log_sd: 0.3", "log_sd: 0.0"))
        self.has("mode: pulse_and_hold 要写 pulse_duration_h", TREATMENTS.replace("    pulse_duration_h: 2.0\n", ""))
        self.has("pulse_duration_h 是脉冲的时长，要 > 0", TREATMENTS.replace("pulse_duration_h: 2.0", "pulse_duration_h: 0.0"))
        self.has("pulse_duration_h 仅 mode: pulse_and_hold 时填写", TREATMENTS.replace(
            "mode: continuous, default_route: procedure}", "mode: continuous, default_route: procedure, pulse_duration_h: 1.0}"))


if __name__ == "__main__":
    unittest.main()
