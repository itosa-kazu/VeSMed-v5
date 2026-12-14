"""The 体检 table (report_observe): head with people, seed, age and background; one row per observation in the
file's names and unit; the same input gives the same bytes; the walked path runs on a small model."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_likelihood import model
from v8 import report_observe


def run(*extra: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        root, out = Path(tmp) / "model", Path(tmp) / "out.txt"
        model().write(root)
        assert report_observe.main([str(root), "--age", "20.5", "--out", str(out), "--people", "5", "--seed", "3",
                                    "--tag", "试", *extra]) == 0
        return out.read_text(encoding="utf-8")


class Table(unittest.TestCase):
    def test_at_start(self):
        text = run("--at-start")
        self.assertIn("体检表（试）：参考年龄起点（不往前走）", text)
        self.assertIn("人数 5，种子 3，就诊年龄 20.5 岁，背景：全按先验抽。", text)
        self.assertIn("检查 6 项", text)
        self.assertIn("\nt_log | 甲 | A | continuous | u | 1.5 | 1.5 〜 1.5 | 5/5 | \n", text)
        self.assertIn("\nbin | 所見 | Finding | binary | p | ", text)
        self.assertIn("\nord | 等級 | Grade | ordinal | 潜在分 | ", text)
        self.assertIn("none ", text)
        self.assertIn("有人算不出来的检查（0 项", text)
        self.assertEqual(text, run("--at-start"))

    def test_walked_to_the_presentation_age(self):
        text = run()
        self.assertIn("体检表（试）：走到就诊年龄 20.5 岁的末态", text)
        self.assertIn("\nt_log | 甲 | A | continuous | u | ", text)
        self.assertNotIn("\nt_log | 甲 | A | continuous | u | 1.5 | 1.5 〜 1.5", text)   # a.x has decayed


if __name__ == "__main__":
    unittest.main()
