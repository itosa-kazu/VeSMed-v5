"""The background report: runs end to end on a toy model, says it is not a conclusion, refuses a model with problems."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from test_background_schema import BLOCKS, model
from test_ensemble import toy
from v8 import report_background

SCENARIOS = [{"title": "女性、喫煙", "source": "(test)", "age_years": 40.0,
              "with": {"bg.sex_female": {"present": True}, "bg.smoke": {"present": True}},
              "without": {"bg.sex_female": {"present": True}, "bg.smoke": {"present": False}}}]


def run(m, *extra) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root, sc, out = Path(tmp) / "model", Path(tmp) / "sc.json", Path(tmp) / "out.txt"
        m.write(root)
        sc.write_text(json.dumps(SCENARIOS, ensure_ascii=False), encoding="utf-8")
        code = report_background.main([str(root), "--scenarios", str(sc), "--out", str(out), "--people", "3", *extra])
        return code, out.read_text(encoding="utf-8")


class Report(unittest.TestCase):
    def test_runs_and_says_what_it_is(self):
        code, text = run(toy())
        self.assertEqual(code, 0)
        self.assertIn("不是结论", text)
        self.assertIn("## 女性、喫煙", text)
        self.assertIn("d.cap | ", text)
        self.assertIn("## 舍入贴边", text)
        self.assertIn("走到就诊的 3 人", text)

    def test_problems_stop_it_unless_asked(self):
        bad = model(blocks=BLOCKS.replace("{var: d.hb, op: subtract", "{var: d.hb, op: approach_one"))
        code, text = run(bad)
        self.assertEqual(code, 1)
        self.assertIn("模型有问题，没有走", text)
        code, text = run(bad, "--despite-problems")
        self.assertEqual(code, 0)
        self.assertIn("问题所在的段", text)
        self.assertIn("approach_one 专用于 0 到 1 的比例 / 占有率格", text)


if __name__ == "__main__":
    unittest.main()
