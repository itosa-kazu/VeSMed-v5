"""The start check: N people at the reference age, one right-hand side each, who stops where (same bytes twice)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _model import Model
from v8 import report_start

FLUXES = """\
  - {target: d.x, role: production, weight: 1.0, gates: [{var: d.l, transform: hill, K: 1.0, n: 2.0}]}
  - {target: d.x, role: clearance, source: d.x, kernel: linear, weight: 1.0}
"""


def model(spread: bool) -> Model:
    m = Model().cell("d.l", scale="log", category="load", mean=0.5).cell("d.x").mech(FLUXES, ["d.x"])
    if spread:   # ln C drawn around 0.5 with sd 1: some people start with ln C < 0
        m.pops[0] = m.pops[0].replace("sd: 0.0", "sd: 1.0")
    return m


def run(m: Model, *extra: str) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "model", Path(tmp) / "start.txt"
        m.write(root)
        code = report_start.main([str(root), "--age", "40", "--out", str(out), "--tag", "试", *extra])
        return code, out.read_text(encoding="utf-8")


class StartCheck(unittest.TestCase):
    def test_who_stops_where(self):
        code, text = run(model(True), "--people", "16", "--seed", "3")
        self.assertEqual(code, 0)
        self.assertIn("人数 16，种子 3；就诊年龄 40 岁", text)
        stopped = int(text.split("停下的 ")[1].split(" 人")[0])
        self.assertTrue(0 < stopped < 16, text)
        self.assertIn(f"model/mechanisms/m.yaml:5: fluxes[0]: hill 要求输入 x ≥ 0（来自 d.l） —— {stopped} 人（第 ", text)
        self.assertIn("逐人逐条（原话）", text)
        self.assertEqual(text, run(model(True), "--people", "16", "--seed", "3")[1])

    def test_nobody_stops(self):
        code, text = run(model(False))
        self.assertEqual(code, 0)
        self.assertIn("人数 64，种子 0", text)
        self.assertIn("没有人在起点停下。", text)
        self.assertTrue(text.rstrip().endswith("：0 次。"), text[-200:])     # the rounding tally, even when empty


if __name__ == "__main__":
    unittest.main()
