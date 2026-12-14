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
                [{"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "raw_dose_note": "2 g", "source": "薬A 開始"}],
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
                      "没报告的背景 5 项", "薬A / Drug A [drug_a]：0 h 起，持续中（原文没说停）；没给剂量，按标准剂量（约定 t6c 8 第 3 条）；剂量原文「2 g」",
                      "1. 核不过的 1 条", "findings[3] cre：检查表里没有 observation_id 'cre'", "← 「bad id」",
                      "2. 对不上名字的原文 1 条", "痰グラム染色：「Gram stain: diplococci」（表里没有）"):
            self.assertIn(piece, t)
        self.assertIn("3. 收下了、前推没读的数 0 条", t)
        self.assertLess(t.index("-6 h"), t.index("0 h（第 0 天）"))
        self.assertLess(t.index("0 h（第 0 天）"), t.index("24 h（第 1 天）"))

    def test_pack_years_shown_and_named_as_not_used(self):
        ci = case(bg=[{"name": "bg.smoke", "present": True, "pack_years": 20, "source": "20 pack-years"}])
        t = report_case.text(ci, N)
        self.assertIn("[bg.smoke]：有，pack_years = 20  ← 「20 pack-years」", t)
        self.assertIn("3. 收下了、前推没读的数 0 条", t)                 # alone it is read (t6c 6.4 第 2 条)
        seg = [{"start_age_years": 24, "end_age_years": None, "intensity": 0.5}]
        t = report_case.text(case(bg=[{"name": "bg.smoke", "present": True, "pack_years": 20, "segments": seg,
                                       "source": "s"}]), N)
        self.assertIn("3. 收下了、前推没读的数 1 条", t)
        self.assertIn("    - bg.smoke.pack_years = 20：给了 segments，以 segments 为准；pack_years 只作元信息、不重复叠加"
                      "（约定 t6c 6.4 第 2 条）；segments 积分 = 20", t)


if __name__ == "__main__":
    unittest.main()
