"""The disease report runs end to end on a toy model (``toy.*``, arbitrary numbers) and prints hand-checkable values."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from test_disease import TOY_A, toy_model
from v8 import integrate, report_disease

BG = ("background_inputs:\n  - {name: bg.toy_flag, name_ja: 旗, name_en: Flag, unit: '1', kind: binary, "
      "prior: {link: constant, probability: 0.5}}\n")
SCENARIOS = [{"title": "旗あり", "source": "(test)", "age_years": 21.0,
              "with": {"bg.toy_flag": {"present": True}}, "without": {"bg.toy_flag": {"present": False}}}]


def run(m, *extra) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root, sc, out = Path(tmp) / "model", Path(tmp) / "sc.json", Path(tmp) / "out.txt"
        m.write(root)
        sc.write_text(json.dumps(SCENARIOS, ensure_ascii=False), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            code = report_disease.main([str(root), "--disease", "toy_a", "--scenarios", str(sc), "--out", str(out),
                                        "--people", "2", "--hours", "0,6", "--quantiles", "0.5", *extra])
        return code, out.read_text(encoding="utf-8")


def model():
    m = toy_model()
    m.bg(BG)
    m.mech("  - {target: toy.x, role: production, source: bg.toy_flag, kernel: linear, weight: 0.001}\n", ["toy.x"],
           file="mechanisms/flag.yaml")
    m.files["diseases/a.yaml"] = TOY_A
    return m


class Report(unittest.TestCase):
    def test_runs_with_hand_values(self):
        code, text = run(model())
        self.assertEqual(code, 0, text)
        self.assertIn("# 病：toy_a（玩具A / Toy A；model/diseases/a.yaml:1）", text)
        # without the flag toy.x stays 1: λ = exp(-3 + 0.5); with it toy.x = 1 + 0.001 * 8766 after one year
        self.assertIn("| 0.08208 | 0.08208 – 0.08208\n", text)
        self.assertIn("| 6.573 | 6.573 – 6.573\n", text)
        # ξ at the median (0): on_onset adds 2, then clearance 0.1 per hour
        self.assertIn("### 强度 ξ = 0（分位点 0.5）", text)
        self.assertIn("\ntoy.load | セル | u | 0 | 2 | 1.098\n", text)
        self.assertIn("加治疗后的病程", text)
        self.assertIn(f"解法 {integrate.SOLVER}，Jacobian analytic。", text)
        self.assertIn("舍入贴边（", text)

    def test_refuses_an_unknown_disease_or_a_model_with_problems(self):
        m = model()
        m.files["diseases/a.yaml"] = TOY_A.replace("toy_a", "toy_b")
        code, text = run(m)
        self.assertEqual(code, 1)
        self.assertIn("没有病 toy_a", text)
        m.files["diseases/a.yaml"] = TOY_A.replace("weight: 0.5}", "wieght: 0.5}")
        code, text = run(m)
        self.assertEqual(code, 1)
        self.assertIn("认不出的字段 'wieght'", text)


if __name__ == "__main__":
    unittest.main()
