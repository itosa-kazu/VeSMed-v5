"""Static warnings "按写法看可能出定义域" (约定 2.3, 1.1): which reads are flagged and which are not."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _model import Model, problems
from v8 import domain_warn

FLUXES = """\
  - {target: d.x, role: production, weight: 1.0, gates: [{var: d.l, transform: hill, K: 1.0, n: 2.0}]}
  - {target: d.x, role: production, weight: 1.0, gates: [{vars: [{var: d.l, transform: exp}], transform: hill, K: 1.0, n: 2.0}]}
  - {target: d.x, role: production, source: d.s, kernel: ln, offset: 3.0, weight: 1.0}
  - target: d.x
    role: production
    weight: 1.0
    gates: [{vars: [{var: d.k, transform: inv_hill, K: 1.0, n: 1.0}, {var: d.x}], transform: linear}]
  - {target: d.x, role: production, weight: 1.0, gates: [{var: d.t, transform: power, exponent: 2.0}]}
  - {target: d.x, role: production, weight: 1.0, gates: [{var: d.x, transform: hill, K: 1.0, n: 2.0}]}
  - target: d.s
    role: target_equilibrium
    base: 0.0
    tau_h: 2.0
    add_terms: [{var: d.l, transform: hill, K: 1.0, n: 1.0}, {var: d.l}]
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}
"""


def model() -> Model:
    m = (Model().cell("d.l", scale="log", category="load", mean=0.0)
         .cell("d.k", scale="log_capacity", category="capacity", mean=0.0)
         .cell("d.s", scale="signed", category="balance", mean=0.0).cell("d.x")
         .cell("d.t", category="temperature", mean=37.0))
    m.files["mechanisms/00_derived.yaml"] = (
        "derived:\n  - {name: d.v, name_ja: 量, name_en: V, unit: u, expr: \"hill(d.l, 1, 2) + inv_hill(exp(d.l), 1, 2)\"}\n"
        "  - {name: d.w, name_ja: 量, name_en: W, unit: u, product: [{var: d.s, transform: inv_ratio_to_ref, ref: 1.0}]}\n")
    return m.mech(FLUXES, ["d.x", "d.s"])


class DomainWarn(unittest.TestCase):
    def test_which_reads_are_flagged(self):
        loaded = model().load()
        self.assertEqual(problems(loaded), [])
        got = [p.text() for p in domain_warn.warnings(loaded)]
        where = sorted((p.split(": ")[1], p.split("：")[1].split(" 直接读 ")[0]) for p in got)
        self.assertEqual(where, [
            ("derived[0].expr", "hill"), ("derived[1].product[0]", "inv_ratio_to_ref"),
            ("fluxes[0].gates[0]", "hill"), ("fluxes[2].kernel", "ln"), ("fluxes[3].gates[0].vars[0]", "inv_hill"),
            ("fluxes[4].gates[0]", "power"), ("fluxes[6].add_terms[0]", "hill")])
        self.assertIn("model/mechanisms/m.yaml:6: fluxes[0].gates[0]: 按写法看可能出定义域：hill 直接读 d.l 的存储值"
                      "（scale: log，category: load），这个值可以取负；hill 要求输入 x ≥ 0（约定 2.3）", got)
        self.assertTrue(any("d.t 的存储值（scale: linear，category: temperature）" in t for t in got), got)

    def test_the_mechanism_read_check_lists_them_apart(self):
        from v8 import report_mechanism
        text = report_mechanism.check_report(model().load(), "试")
        self.assertIn("问题 0 条", text)
        self.assertIn("告警：按写法看可能出定义域（7 处；不算错", text)
        self.assertIn("m.yaml:6: fluxes[0].gates[0]: 按写法看可能出定义域：hill 直接读 d.l", text)

    def test_report_file_counts_and_same_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, out = Path(tmp) / "model", Path(tmp) / "w.txt"
            model().write(root)
            self.assertEqual(domain_warn.main([str(root), "--out", str(out), "--tag", "试"]), 0)
            first = out.read_bytes()
            domain_warn.main([str(root), "--out", str(out), "--tag", "试"])
            self.assertEqual(out.read_bytes(), first)
        text = first.decode("utf-8")
        self.assertIn("共 7 处，涉及 4 格", text)
        self.assertIn("  d.l（セル，scale: log）: 3 处", text)


if __name__ == "__main__":
    unittest.main()
