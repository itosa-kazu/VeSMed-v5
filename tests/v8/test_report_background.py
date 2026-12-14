"""The two background reports on a toy model: 「背景的人」 (each group beside its same-age control, every cell with
(median with − median without) ÷ tolerance, sorted, no threshold) and 「无病漂移」 (from presentation on, no disease and
no treatment, the cells that moved); run numbers go to the .log, not into the report; a model with problems is refused."""
from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

from test_background_schema import BLOCKS, model
from test_ensemble import toy
from v8 import report_background, report_drift

SCENARIOS = [{"title": "女性、喫煙", "source": "(test)", "age_years": 40.0,
              "with": {"bg.sex_female": {"present": True}, "bg.smoke": {"present": True}},
              "without": {"bg.sex_female": {"present": True}, "bg.smoke": {"present": False}}}]


def run(m, *extra, which=report_background) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root, sc, out = Path(tmp) / "model", Path(tmp) / "sc.json", Path(tmp) / "out.txt"
        m.write(root)
        sc.write_text(json.dumps(SCENARIOS, ensure_ascii=False), encoding="utf-8")
        code = which.main([str(root), "--scenarios", str(sc), "--out", str(out), "--people", "3", *extra])
        log = out.with_suffix(".log")
        return code, out.read_text(encoding="utf-8"), log.read_text(encoding="utf-8") if log.exists() else ""


def rows(text: str, cell: str) -> list[list[str]]:
    return [[x.strip() for x in line.split("|")] for line in text.splitlines() if line.startswith(cell + " |")]


class People(unittest.TestCase):
    def test_runs_and_says_what_it_is(self):
        code, text, log = run(toy())
        self.assertEqual(code, 0)
        self.assertNotIn("不是结论", text)
        self.assertNotIn("秒", text)                                   # run numbers only in the log
        self.assertIn("秒", log)
        self.assertIn("## 女性、喫煙", text)
        self.assertIn("带这些背景（报告的", text)
        self.assertIn("3 人里 3 人走完", text)
        self.assertIn("### d", text)                                    # blocks by the name's prefix
        self.assertIn("差/容差", text)
        self.assertIn("## 舍入贴边", text)
        cap = rows(text, "d.cap")
        self.assertEqual(len(cap), 1)
        self.assertTrue(cap[0][-1].startswith("−") or cap[0][-1].startswith("-"), cap)   # smoking lowers d.cap

    def test_sorted_by_the_ratio_within_a_block(self):
        _, text, _ = run(toy())
        got = []
        for line in text.splitlines():
            if line.startswith("d.") and " | " in line:
                v = line.rsplit("|", 1)[1].strip().replace("−", "-")
                got.append(-1.0 if v == "—" else math.inf if "∞" in v else abs(float(v)))
        self.assertGreater(len(got), 3)
        self.assertEqual(got, sorted(got, reverse=True))

    def test_ratio_by_hand(self):
        self.assertEqual(report_background.ratio(2.0, 1.0, 0.25, 0.25), 2.0)
        self.assertEqual(report_background.ratio(math.nan, 1.0, 1.0, 0.0), -math.inf)
        self.assertEqual(report_background.ratio(1.0, math.nan, 1.0, 0.0), math.inf)
        self.assertTrue(math.isnan(report_background.ratio(math.nan, math.nan, 1.0, 0.0)))

    def test_problems_stop_it_unless_asked(self):
        bad = model(blocks=BLOCKS.replace("{var: d.hb, op: subtract", "{var: d.hb, op: approach_one"))
        code, text, _ = run(bad)
        self.assertEqual(code, 1)
        self.assertIn("模型有问题，没有走", text)
        code, text, _ = run(bad, "--despite-problems")
        self.assertEqual(code, 0)
        self.assertIn("问题所在的段", text)
        self.assertIn("approach_one 专用于 0 到 1 的比例 / 占有率格", text)


class Drift(unittest.TestCase):
    def test_the_clock_cell_moves_and_a_cell_without_fluxes_does_not(self):
        code, text, log = run(toy(), "--days", "1,2", which=report_drift)
        self.assertEqual(code, 0)
        self.assertNotIn("秒", text)
        self.assertIn("秒", log)
        for piece in ("### 带（报告的", "### 对照（报告的", "#### 带：往后 1 天（24 h）", "#### 对照：往后 2 天（48 h）",
                      "从就诊往后走：3 人里 3 人走完", "## 舍入贴边（往后走）"):
            self.assertIn(piece, text)
        s = rows(text, "d.s")                                           # d/dt = age: the clock keeps going
        self.assertEqual(len(s), 4)                                     # two sides x two horizons
        self.assertTrue(all(float(r[-2].replace("+", "")) > 1.0 for r in s), s)
        self.assertEqual(rows(text, "d.hb"), [])                        # only events and shifts: no drift


if __name__ == "__main__":
    unittest.main()
