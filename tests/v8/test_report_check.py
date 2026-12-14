"""The read-check report over cells, fluxes and background: written, complete, the same bytes twice."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_background_schema import BLOCKS, model
from v8 import report_check


class ReportCheck(unittest.TestCase):
    def run_report(self, m) -> dict[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            root, out = Path(tmp) / "model", Path(tmp) / "out"
            m.write(root)
            self.assertEqual(report_check.main([str(root), "--out", str(out), "--tag", "试"]), 0)
            return {p.name: p.read_text(encoding="utf-8") for p in sorted(out.iterdir())}

    def test_three_files_with_problems_and_names(self):
        bad = model(blocks=BLOCKS.replace("{var: d.load, op: add", "{var: d.cap, op: add"))
        # a section no batch so far checks (neural_blocks are checked since batch 3 joined)
        bad.files["observations/o.yaml"] = "module_id: o\nobservations:\n  - {observation_id: a}\n  - {observation_id: b}\n"
        files = self.run_report(bad)
        self.assertEqual(sorted(files), ["名字表_试.txt", "读核结果_试.txt", "这一批没核的段.txt"])
        check = files["读核结果_试.txt"]
        self.assertIn("问题 1 条", check)   # d.load listed but not written (an add on a log_capacity cell is 7.2's)
        self.assertNotIn("events[1].actions[0].op", check)
        self.assertIn("告警：背景文件里按写法看可能出定义域（0 处", check)
        self.assertIn("bg.allergen | アレルゲン曝露 | Allergen | recent_exposure", files["名字表_试.txt"])
        self.assertNotIn("observations/o.yaml", files["这一批没核的段.txt"])   # checked by observe.py (batch 4)
        self.assertEqual(files, self.run_report(bad))


if __name__ == "__main__":
    unittest.main()
