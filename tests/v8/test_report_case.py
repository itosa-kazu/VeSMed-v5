"""「读到了什么、没用上什么」(report_case): the model files' names, the reading rules, what was refused and why,
and the unmatched sentences as listed.  Hand-written entries only."""
from __future__ import annotations

import unittest

from test_case_io import N, case, finding
from v8 import report_case


def sample():
    return case([finding(time={"day": 1}, value=106.0, unit="umol/L", unit_text="µmol/L", source="Cr 106 µmol/L"),
                 finding("culture", time={"hour": -6}, value=False, unit=None, source="培養陰性"),
                 finding("crea", value=1.0, unit=None, source="Cr 1.0"),
                 finding("cre", source="bad id")],
                [{"name": "bg.ckd", "present": True, "duration_years": {"value": 10, "unit": "year"}, "source": "CKD 10 年"}],
                [{"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose_text": "2 g", "source": "薬A 開始"}],
                [{"what": "痰グラム染色", "text": "Gram stain: diplococci", "reason": "表里没有"}])


class Text(unittest.TestCase):
    def test_sections_names_and_reasons(self):
        t = report_case.text(sample(), N)
        self.assertEqual(t, report_case.text(sample(), N))
        for piece in ("写「第 d 天」的按 d × 24 h", "就诊那一刻（原文）：「来院時」",
                      "一、所见 3 条（按时刻）",
                      "-6 h  培養陽性 / Culture positivity [culture]  没有（阴性所见）",
                      "24 h（第 1 天）  血清クレアチニン / Serum creatinine [crea]  106.0 umol/L；原文单位 µmol/L",
                      "1.0 （原文没写单位，按 mg/dL 读）", "没写单位、按主单位读的 1 条：crea",
                      "就诊年龄：64 岁  ← 「64 歳」",
                      "慢性腎臓病 / CKD [bg.ckd]：有，duration_years = 10（原文：10 year）",
                      "没报告的背景 5 项", "薬A / Drug A [drug_a]：0 h 起，持续中（原文没说停）；没给剂量（约定 8 第 3 条）；剂量原文「2 g」",
                      "1. 核不过的 1 条", "findings[3] cre：检查表里没有 observation_id 'cre'", "← 「bad id」",
                      "2. 对不上名字的原文 1 条", "痰グラム染色：「Gram stain: diplococci」（表里没有）"):
            self.assertIn(piece, t)
        self.assertLess(t.index("-6 h"), t.index("0 h（第 0 天）"))
        self.assertLess(t.index("0 h（第 0 天）"), t.index("24 h（第 1 天）"))


if __name__ == "__main__":
    unittest.main()
