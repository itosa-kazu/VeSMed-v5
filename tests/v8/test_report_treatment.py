"""The treatment curve report (report_treatment): one treatment given alone, only the cells it moves are listed."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_treatment_schema import model
from v8 import integrate, report_treatment


def run(*args: str) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "model", Path(tmp) / "out" / "c.txt"
        model().write(root)
        code = report_treatment.main([str(root), *args, "--out", str(out)])
        return code, out.read_text(encoding="utf-8")


class Curves(unittest.TestCase):
    def test_at_start_lists_only_what_the_treatment_moves(self):
        code, text = run("--treatment", "drug_a", "--dose", "60", "--for-hours", "24", "--hours", "48", "--at-start",
                         "--people", "3", "--times", "0,24,48")
        self.assertEqual(code, 0)
        self.assertIn("# 治疗曲线：薬A / Drug A（drug_a）", text)
        self.assertIn("剂量 60 mg；input.drug_a 开时 = 1.5；开窗 [0, 24] h", text)
        self.assertIn("印的时刻：0, 24, 48 h", text)
        self.assertIn("20 岁（参考年龄）那一团", text)
        self.assertIn(f"3 人，随机种子 0；解法 {integrate.SOLVER}，Jacobian analytic", text)
        self.assertIn("动了的格：2 个（共 6 格）", text)                  # rx.a, and d.x through its clearance gate
        rows = [line for line in text.splitlines() if line.startswith(("rx.", "d."))]
        self.assertEqual(sorted(r.split(" | ")[0] for r in rows), ["d.x", "rx.a"])
        self.assertIn("检查的曲线：等检查那一批（observe）并进来再印。", text)
        self.assertTrue(text.rstrip("\n").endswith("接着走，不拒步；出界的量大于 atol 的照旧按名停）：0 次。"), text[-200:])   # rounding section, 0 placements

    def test_a_pulse_from_a_walked_group(self):
        code, text = run("--treatment", "proc_b", "--hours", "6", "--age", "20.01", "--people", "2")
        self.assertEqual(code, 0)
        self.assertIn("开窗 [0, 2] h（pulse_and_hold 的开窗是 [start_h, start_h + pulse_duration_h]", text)
        self.assertIn("走到 20.01 岁的一团", text)
        rows = [line.split(" | ") for line in text.splitlines() if line.startswith("rx.")]
        self.assertEqual([r[0] for r in rows], ["rx.b"])               # rx.a is 0 here: the one_minus gate moves nothing
        self.assertEqual(rows[0][3], "0")                               # t = 0
        self.assertAlmostEqual(float(rows[0][-3].split(" – ")[0]), 1.0 - 2.718281828 ** -8.0, places=3)   # held
        self.assertIn("舍入贴边（", text)

    def test_every_walk_takes_the_group_default_or_the_chosen_solver(self):
        seen, real = [], integrate.run

        def spy(*a, **kw):
            seen.append((kw.get("solver"), kw.get("jacobian")))
            return real(*a, **kw)

        with mock.patch.object(integrate, "run", spy):
            run("--treatment", "proc_b", "--hours", "6", "--age", "20.01", "--people", "2")
            default = set(seen)
            seen.clear()
            _, text = run("--treatment", "proc_b", "--hours", "6", "--age", "20.01", "--people", "2",
                          "--solver", "lu", "--jacobian", "difference")
        self.assertEqual(default, {(integrate.SOLVER, integrate.JACOBIAN)})            # the walk to the age and both curve walks
        self.assertEqual(set(seen), {("lu", "difference")})
        self.assertIn("解法 lu，Jacobian difference", text)

    def test_bad_treatment_stops_by_name(self):
        code, text = run("--treatment", "proc_c", "--dose", "3", "--hours", "6", "--at-start")
        self.assertEqual(code, 1)
        self.assertIn("proc_c 没有剂量概念", text)


if __name__ == "__main__":
    unittest.main()
