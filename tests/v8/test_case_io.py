"""A structured result -> CaseInput (case_io): parsing, units, times, censored readings, negative findings, names
that match nothing, and entries refused by name.  The inputs are a few hand-written entries; only reading and the
shape check are tested, no case is scored."""
from __future__ import annotations

import copy
import dataclasses
import math
import unittest

import numpy as np

from test_case_names import names
from v8 import background, case_io, laplace_glue, likelihood, treatment

N = names()


def finding(oid="crea", time=None, value=1.2, unit="mg/dL", source="s", **more):
    e = {"observation_id": oid, "time": {"day": 0} if time is None else time, "value": value, "unit": unit,
         "source": source}
    e.update(more)
    return e


def case(findings=(), bg=(), tx=(), unmatched=(), **top):
    raw = {"t0_text": "来院時", "age_years": 64, "age_source": "64 歳", "findings": list(findings),
           "background": list(bg), "treatments": list(tx), "unmatched": list(unmatched)}
    raw.update(top)
    return case_io.read(raw, N)


def why(ci) -> list[str]:
    return [f"{r.section}[{r.index}] {r.name}: " + "；".join(r.why) for r in ci.refused]


class Parse(unittest.TestCase):
    def test_a_clean_result(self):
        ci = case([finding(), finding("culture", value=True, unit=None), finding("dipstick", value="trace", unit=None)],
                  [{"name": "bg.sex_female", "present": False, "source": "男性"}],
                  [{"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose": 40.0, "dose_unit": "mg",
                    "source": "s"}],
                  [{"what": "x", "text": "原文", "reason": "表里没有"}])
        self.assertEqual(why(ci), [])
        self.assertEqual((ci.age_years, ci.t0_text), (64.0, "来院時"))
        self.assertEqual(ci.counts(), {"findings": 3, "background": 1, "treatments": 1, "refused_findings": 0,
                                       "refused_background": 0, "refused_treatments": 0, "refused_other": 0,
                                       "unmatched": 1})
        readings = ci.readings(N.observations.entries)
        self.assertEqual([(o.id, t, raw, u) for o, t, raw, u in readings],
                         [("crea", 0.0, 1.2, "mg/dL"), ("culture", 0.0, True, None), ("dipstick", 0.0, "trace", None)])
        f = laplace_glue.Findings(N.model.compiled, readings, weight_mode=laplace_glue.WEIGHT_MODE_OLD)          # what Likelihood is built from
        self.assertEqual([r.kind for _, _, r in f.items], ["value", "yes", "level"])
        self.assertEqual(background.check_reported(N.model.background, ci.reported()), [])
        plan, found = treatment.read(N.model.treatments, ci.treatment_entries())
        self.assertEqual(found, [])
        self.assertEqual(plan.value("input.drug_a", 1.0), 1.0)

    def test_unknown_top_field_and_section_not_a_list(self):
        ci = case_io.read({"extra": 1, "findings": {"a": 1}}, N)
        self.assertEqual(why(ci), ["top[None] extra: 认不出的字段（能写：t0_text, age_years, age_source, findings, "
                                   "background, treatments, unmatched）", "top[None] findings: 要是一个列表"])


class Units(unittest.TestCase):
    def test_other_unit_kept_and_converted_by_the_checkup_module(self):
        ci = case([finding(value=106.0, unit="umol/L", unit_text="µmol/L")])
        f = ci.findings[0]
        self.assertEqual((f.value, f.unit, f.unit_text), (106.0, "umol/L", "µmol/L"))      # not converted here
        r = likelihood.reading(N.observations.entries["crea"], f.value, f.unit)
        self.assertAlmostEqual(r.value, 106.0 * 0.01131)

    def test_unknown_unit_refused_by_name(self):
        ci = case([finding(unit="mmol/L")])
        self.assertEqual(why(ci), ["findings[0] crea: 单位 'mmol/L' 认不得（crea 认 mg/dL / umol/L；程序不换别的单位）"])
        self.assertEqual(ci.findings, [])

    def test_unit_not_written_is_kept_as_none(self):
        ci = case([finding(unit=None)])
        self.assertEqual((why(ci), ci.findings[0].unit), ([], None))

    def test_binary_with_a_unit_refused(self):
        self.assertEqual(why(case([finding("culture", value=True, unit="mg")])),
                         ["findings[0] culture: culture 是有无检查，不带单位，写的是 'mg'"])


class Times(unittest.TestCase):
    def test_day_is_24_hours_and_hour_as_written(self):
        ci = case([finding(time={"day": 2, "text": "第 3 病日"}), finding(time={"hour": -6}), finding(time={"day": -1.5})])
        self.assertEqual([(f.t_h, f.time_text) for f in ci.findings], [(48.0, "第 3 病日"), (-6.0, None), (-36.0, None)])

    def test_unreadable_times_refused(self):
        ci = case([finding(time={"day": 1, "hour": 3}), finding(time={}), finding(time={"day": "二"}),
                   finding(time="day 2"), finding(time={"days": 2})])
        self.assertEqual(len(ci.refused), 5)
        self.assertIn("day 和 hour 要写且只写一个", ci.refused[0].why[0])
        self.assertIn("day 和 hour 要写且只写一个", ci.refused[1].why[0])
        self.assertIn("time.day 要一个有限的数", ci.refused[2].why[0])
        self.assertIn("要写成 {\"day\": d} 或 {\"hour\": h}", ci.refused[3].why[0])
        self.assertIn("认不出的字段 'days'", ci.refused[4].why[0])


class Censored(unittest.TestCase):
    def test_below_with_a_number_and_alone(self):
        ci = case([finding(value="<0.3"), finding(value="<"), finding(value="> 5", unit="umol/L")])
        self.assertEqual(why(ci), [])
        o = N.observations.entries["crea"]
        got = [likelihood.reading(o, f.value, f.unit) for f in ci.findings]
        self.assertEqual([(r.kind, r.value) for r in got[:2]], [("below", 0.3), ("below", 0.1)])   # 0.1: the file's lower
        self.assertEqual(got[2].kind, "above")
        self.assertAlmostEqual(got[2].value, 5 * 0.01131)

    def test_alone_without_a_detection_limit_and_other_signs_refused(self):
        ci = case([finding("load", value="<", unit="%"), finding(value="≤0.3"), finding(value="<abc"),
                   finding(value="1.2")])
        self.assertEqual(len(ci.refused), 4)
        self.assertIn("没写数，文件里也没有 detection_limit 的 lower", ci.refused[0].why[0])
        self.assertIn("value 要一个数，或 \"<x\" / \">x\"", ci.refused[1].why[0])
        self.assertIn("could not convert", ci.refused[2].why[0])
        self.assertIn("value 要一个数", ci.refused[3].why[0])   # a number written as text is not a number


class Negative(unittest.TestCase):
    def test_false_is_a_negative_finding(self):
        ci = case([finding("culture", value=False, unit=None)])
        self.assertEqual(likelihood.reading(N.observations.entries["culture"], ci.findings[0].value).kind, "no")

    def test_binary_and_ordinal_value_types(self):
        ci = case([finding("culture", value=1, unit=None), finding("culture", value="有", unit=None),
                   finding("dipstick", value="2+", unit=None)])
        self.assertEqual(why(ci), [
            "findings[0] culture: culture 是有无检查：value 要 true / false，写的是 1",
            "findings[1] culture: culture 是有无检查：value 要 true / false，写的是 '有'",
            'findings[2] dipstick: dipstick 是等级检查：value 要是 ["negative", "trace", "1+"] 之一，写的是 \'2+\''])


class Unmatched(unittest.TestCase):
    def test_kept_as_written(self):
        u = [{"what": "痰グラム染色", "text": "Sputum Gram stain showed ...", "reason": "表里没有"},
             {"what": "y", "text": "第二句"}]
        ci = case(unmatched=u)
        self.assertEqual(ci.unmatched, [u[0], {"what": "y", "text": "第二句", "reason": None}])

    def test_without_text_refused(self):
        ci = case(unmatched=[{"what": "y"}, "plain"])
        self.assertEqual([(r.section, r.index) for r in ci.refused], [("unmatched", 0), ("unmatched", 1)])


class RefusedByName(unittest.TestCase):
    def test_every_reason_listed_and_the_entry_unchanged(self):
        e = finding("cre", value="high", source="")
        before = copy.deepcopy(e)
        ci = case([e])
        r = ci.refused[0]
        self.assertEqual((r.section, r.index, r.name), ("findings", 0, "cre"))
        self.assertEqual(r.why, ("检查表里没有 observation_id 'cre'", "没写出处（source：原文那一句）"))
        self.assertEqual(r.entry, before)
        self.assertIs(r.entry, e)

    def test_unknown_field_and_no_value(self):
        e = finding()
        del e["value"]
        e["note"] = 1
        self.assertEqual(why(case([e])), ["findings[0] crea: 认不出的字段 'note'（能写：observation_id, time, value, "
                                          "unit, unit_text, source）；没写 value"])


class Background(unittest.TestCase):
    def test_spans_in_the_fields_own_unit(self):
        ci = case(bg=[{"name": "bg.ckd", "present": True, "duration_years": {"value": 10, "unit": "year"}, "source": "s"},
                      {"name": "bg.preg", "present": True, "duration_h": {"value": 3, "unit": "week"}, "source": "s"},
                      {"name": "bg.allergen", "present": True,
                       "hours_before_presentation": {"value": 2, "unit": "day"}, "source": "s"}])
        self.assertEqual(why(ci), [])
        self.assertEqual(ci.reported(), {"bg.ckd": {"present": True, "duration_years": 10.0},
                                         "bg.preg": {"present": True, "duration_h": 504.0},
                                         "bg.allergen": {"present": True, "hours_before_presentation": 48.0}})
        self.assertEqual([b.span_text for b in ci.background], ["10 year", "3 week", "2 day"])

    def test_segments_passed_as_written(self):
        seg = [{"start_age_years": 20, "end_age_years": None, "intensity": 1.0}]
        ci = case(bg=[{"name": "bg.smoke", "present": True, "segments": seg, "source": "s"}])
        self.assertEqual(ci.reported(), {"bg.smoke": {"present": True, "segments": seg}})

    def test_xi_fixed_by_the_case_and_disease_intensity_never_read(self):
        """t6c 6.2: severity (intensity for recent_exposure) fixes the background's ξ; t6c 7.1: a disease's
        intensity is not read from a case."""
        ci = case(bg=[{"name": "bg.ckd", "present": True, "severity": 0.7, "source": "a"},
                      {"name": "bg.allergen", "present": True, "intensity": -0.2, "source": "b"},
                      {"name": "bg.old_mi", "present": True, "intensity": 1.0, "source": "c"},
                      {"name": "disease.intensity", "present": True, "source": "d"}],
                  findings=[finding("disease.intensity", value=1.0, unit=None)], **{"disease.intensity": 2.0})
        self.assertEqual(ci.reported(), {"bg.ckd": {"present": True, "severity": 0.7},
                                         "bg.allergen": {"present": True, "intensity": -0.2}})
        items, found = background.draw(N.model.background, 20.0, 64.0, ci.reported(), 0, 0)
        self.assertEqual((found, items["bg.ckd"].xi, items["bg.allergen"].xi), ([], 0.7, -0.2))
        d = "病的量不从病例读：disease.intensity 始终作为未观测潜变量沿先验推断（约定 t6c 7.1）"
        self.assertEqual(why(ci), [
            f"top[None] disease.intensity: {d}", f"findings[0] disease.intensity: {d}",
            "background[2] bg.old_mi: past_event 的 ξ 写在 severity（约定 t6c 6.2 写「severity（或 intensity）」，"
            "这一类先验里叫 severity），写的是 intensity", f"background[3] disease.intensity: {d}"])

    def test_time_course_own_fields_passed_as_written(self):
        """t6d 6.4 第 2 条 (q6 第 4 条): start_age_years / currently_active / quit_duration_years reach the background as
        written; with segments, or start_age_years above the presentation age, refused by name."""
        e = {"name": "bg.smoke", "present": True, "pack_years": 20, "start_age_years": 18, "quit_duration_years": 5,
             "source": "s"}
        ci = case(bg=[e])
        self.assertEqual(why(ci), [])
        self.assertEqual(ci.reported(), {"bg.smoke": {"present": True, "pack_years": 20, "start_age_years": 18,
                                                      "quit_duration_years": 5}})
        seg = [{"start_age_years": 20, "end_age_years": None, "intensity": 1}]
        bad = case(bg=[{"name": "bg.smoke", "present": True, "segments": seg, "currently_active": True, "source": "s"}])
        self.assertIn("currently_active 和 segments 同写", "".join(why(bad)))
        bad = case(bg=[dict(e, start_age_years=200)])
        self.assertIn("bg.smoke.start_age_years: 给的是 200", "".join(why(bad)))

    def test_pack_years_passed_as_written(self):
        """t6c 6.4 第 2 条: alone it is read (folded into the intensity); beside segments it is named as not read."""
        ci = case(bg=[{"name": "bg.smoke", "present": True, "pack_years": 20, "source": "20 pack-years"}])
        self.assertEqual(why(ci), [])
        self.assertEqual(ci.reported(), {"bg.smoke": {"present": True, "pack_years": 20}})
        self.assertEqual(background.not_used(N.model.background, ci.reported()), [])
        seg = [{"start_age_years": 20, "end_age_years": None, "intensity": 1}]
        ci = case(bg=[{"name": "bg.smoke", "present": True, "pack_years": 20, "segments": seg, "source": "s"}])
        self.assertIn("bg.smoke.pack_years = 20：给了 segments，以 segments 为准",
                      background.not_used(N.model.background, ci.reported(), ci.age_years)[0])
        bad = case(bg=[{"name": "bg.smoke", "present": True, "pack_years": "x", "source": "s"},
                       {"name": "bg.ckd", "present": True, "pack_years": 20, "source": "s"}])
        self.assertEqual(bad.background, [])
        self.assertEqual(why(bad), [
            "background[0] bg.smoke: bg.smoke.pack_years: 要一个有限的数，给的是 'x'",
            "background[1] bg.ckd: 认不出的字段 'pack_years'（能写：name, present, source, duration_years, severity）"])

    def test_refused_by_name(self):
        ci = case(bg=[{"name": "bg.ckd", "present": False, "duration_years": {"value": 1, "unit": "year"}, "source": "s"},
                      {"name": "bg.old_mi", "present": True, "years_ago": {"value": 6, "unit": "month"}, "source": "s"},
                      {"name": "bg.preg", "present": True, "severity": "high", "source": "s"},
                      {"name": "bg.nothing", "present": True, "source": "s"},
                      {"name": "bg.sex_female", "present": "no", "source": "s"},
                      {"name": "bg.smoke", "present": True, "segments": [{"start_age_years": 20}], "source": "s"}])
        self.assertEqual(ci.background, [])
        self.assertEqual(why(ci), [
            "background[0] bg.ckd: 写了没有（present: false），又给了它的数",
            "background[1] bg.old_mi: years_ago.unit 要是 hour / day / week / year 之一，写的是 'month'（别的单位约定没写换算）",
            "background[2] bg.preg: bg.preg.severity: 要一个有限的数，给的是 'high'",
            "background[3] bg.nothing: 背景表里没有 name 'bg.nothing'",
            "background[4] bg.sex_female: present 要 true / false，写的是 'no'",
            "background[5] bg.smoke: bg.smoke.segments[0]: 每段要写 start_age_years、end_age_years（至今写 null）、intensity 三个数"])

    def test_written_twice_both_refused(self):
        ci = case(bg=[{"name": "bg.sex_female", "present": True, "source": "a"},
                      {"name": "bg.sex_female", "present": False, "source": "b"}])
        self.assertEqual([r.index for r in ci.refused], [0, 1])
        self.assertIn("写了 2 遍", ci.refused[0].why[0])


class Treatments(unittest.TestCase):
    def test_times_dose_and_pulse_note(self):
        ci = case(tx=[{"treatment_id": "drug_a", "start": {"day": -1}, "stop": {"hour": 12}, "dose": 60.0,
                       "dose_unit": "mg", "route": "po", "raw_dose_note": "60 mg", "source": "s"},
                      {"treatment_id": "proc_b", "start": {"hour": 6}, "stop": {"hour": 9}, "source": "s"}])
        self.assertEqual(why(ci), [])
        self.assertEqual(ci.treatment_entries(), [
            {"treatment_id": "drug_a", "start_h": -24.0, "stop_h": 12.0, "dose": 60.0, "dose_unit": "mg",
             "raw_dose_note": "60 mg", "route": "po"},
            {"treatment_id": "proc_b", "start_h": 6.0, "stop_h": 9.0}])
        self.assertEqual(len(ci.notes), 1)
        self.assertIn("pulse_and_hold 的开窗是 [start_h, start_h + pulse_duration_h] = [6, 8] h", ci.notes[0])

    def test_refused_by_name(self):
        ci = case(tx=[{"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose": 0.04, "dose_unit": "g",
                       "source": "s"},
                      {"treatment_id": "drug_a", "start": {"day": 0}, "source": "s"},
                      {"treatment_id": "drug_z", "start": {"day": 0}, "stop": None, "source": "s"},
                      {"treatment_id": "proc_c", "start": {"day": 0}, "stop": None, "dose": 1.0, "source": "s"}])
        self.assertEqual(ci.treatments, [])
        self.assertEqual(len(ci.refused), 4)
        self.assertIn("给的剂量单位是 'g'，drug_a 的 dose_unit 是 'mg'", ci.refused[0].why[0])
        self.assertIn("没写 stop", ci.refused[1].why[0])
        self.assertIn("没有这种治疗 'drug_z'", ci.refused[2].why[0])
        self.assertIn("proc_c 没有剂量概念", ci.refused[3].why[0])

    def test_two_overlapping_spans_both_taken_and_listed(self):
        """t6c §8 第 2 / 3 条: overlap allowed, summed, listed."""
        ci = case(tx=[{"treatment_id": "drug_a", "start": {"day": 0}, "stop": {"day": 2}, "source": "a"},
                      {"treatment_id": "drug_a", "start": {"day": 1}, "stop": None, "source": "b"},
                      {"treatment_id": "proc_c", "start": {"day": 0}, "stop": None, "source": "c"}])
        self.assertEqual((why(ci), [t.entry["treatment_id"] for t in ci.treatments]), ([], ["drug_a", "drug_a", "proc_c"]))
        self.assertEqual([n for n in ci.notes if n.startswith("治疗重叠")],
                         ["治疗重叠：input.drug_a: treatments[0] 和 treatments[1] 在 [24, 48) h 重叠，这段取两条之和 1 + 1"
                          "（约定 t6c 8 第 2 / 3 条）"])

    def test_t6c_fields(self):
        """t6c §8 第 2 条: start null (continuous, age needed), relative_dose, stop_unreported; dose_text by its new name."""
        ci = case(tx=[{"treatment_id": "drug_a", "start": None, "stop": None, "relative_dose": 2.0,
                       "raw_dose_note": "PSL 10 mg", "stop_unreported": True, "source": "a"},
                      {"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "dose_text": "40 mg", "source": "b"},
                      {"treatment_id": "proc_b", "start": None, "stop": None, "source": "c"},
                      {"treatment_id": "drug_a", "stop": None, "source": "d"}])
        self.assertEqual(ci.treatment_entries(), [{"treatment_id": "drug_a", "start_h": None, "stop_h": None,
                                                   "relative_dose": 2.0, "raw_dose_note": "PSL 10 mg",
                                                   "stop_unreported": True}])
        self.assertEqual(ci.treatments[0].raw_dose_note, "PSL 10 mg")
        self.assertEqual(why(ci), [
            "treatments[1] drug_a: 字段 'dose_text' 约定 t6c 8 第 2 条不再写，现在叫 raw_dose_note",
            "treatments[2] proc_b: proc_b 是 pulse_and_hold：start_h: null 只许用于 mode: continuous（约定 t6c 8 第 2 条）",
            "treatments[3] drug_a: 没写 start（原文没写起始时刻的常用薬写 null：约定 t6c 8 第 2 条）"])
        plan, found = treatment.read(N.model.treatments, ci.treatment_entries(), 64.0, case_io.reference_age(N))
        self.assertEqual((found, plan.windows["input.drug_a"][0][0]), ([], -8766.0))
        no_age = case(tx=[{"treatment_id": "drug_a", "start": None, "stop": None, "source": "a"}], age_years=None)
        self.assertIn("start_h: null 的起点要就诊年龄和参考年龄才定得了", why(no_age)[0])


class Age(unittest.TestCase):
    def test_age_not_a_number_refused_and_null_kept(self):
        self.assertEqual(why(case(age_years="64")), ["top[None] age_years: 要一个有限的数或 null，写的是 '64'"])
        self.assertIsNone(case(age_years=None).age_years)


class UnknownFindingTimes(unittest.TestCase):
    """写法约定 t6r 第 9 节细则 5 第 2 款（828 行，卡 2a）：
    - 带时刻的病例读出来和改前逐位同；
    - 所见的 time 认 {"unknown": true, "text": "<原文>"}，与带时刻所见可分清，不变成任何数（0 / 就诊当天 / NaN）；
    - unknown 的各种写错（false、1、"true"、null、与 day/hour 同写、缺 text、空串 text、多余键）各按 CASE_FINDING_REFUSED 拒；
    - 治疗 start/stop 与背景写 unknown 各按 CASE_RX_REFUSED / CASE_BACKGROUND_REFUSED 拒；
    - 时刻不明所见走到 CaseInput.readings / Findings 按名停。"""

    def test_timed_case_reads_bit_for_bit_identical_to_before(self):
        seg = [{"start_age_years": 20, "end_age_years": None, "intensity": 1.0}]
        ci = case(
            findings=[
                finding("crea", time={"day": 0}, value=1.2, unit="mg/dL", source="s0"),
                finding("crea", time={"day": 2, "text": "第 3 病日"}, value=106.0, unit="umol/L", unit_text="µmol/L", source="s1"),
                finding("culture", time={"hour": -6}, value=False, unit=None, source="s2"),
                finding("dipstick", time={"day": -1.5}, value="trace", unit=None, source="s3"),
            ],
            bg=[
                {"name": "bg.sex_female", "present": False, "source": "b0"},
                {"name": "bg.ckd", "present": True, "duration_years": {"value": 10, "unit": "year"}, "severity": 0.5, "source": "b1"},
                {"name": "bg.smoke", "present": True, "segments": seg, "pack_years": 44, "source": "b2"},
            ],
            tx=[
                {"treatment_id": "drug_a", "start": {"day": -1, "text": "前日"}, "stop": {"hour": 12, "text": "12h"},
                 "dose": 40.0, "dose_unit": "mg", "route": "iv", "raw_dose_note": "40 mg", "source": "t0"},
            ],
            unmatched=[{"what": "w", "text": "txt", "reason": "r"}],
        )
        want = case_io.CaseInput(
            t0_text="来院時",
            age_years=64.0,
            age_source="64 歳",
            findings=[
                case_io.Finding(0, "crea", 0.0, 1.2, "mg/dL", None, None, "s0"),
                case_io.Finding(1, "crea", 48.0, 106.0, "umol/L", "µmol/L", "第 3 病日", "s1"),
                case_io.Finding(2, "culture", -6.0, False, None, None, None, "s2"),
                case_io.Finding(3, "dipstick", -36.0, "trace", None, None, None, "s3"),
            ],
            background=[
                case_io.BgItem(0, "bg.sex_female", {"present": False}, None, "b0"),
                case_io.BgItem(1, "bg.ckd", {"present": True, "duration_years": 10.0, "severity": 0.5}, "10 year", "b1"),
                case_io.BgItem(2, "bg.smoke", {"present": True, "segments": seg, "pack_years": 44}, None, "b2"),
            ],
            treatments=[
                case_io.TxItem(
                    0,
                    {"treatment_id": "drug_a", "start_h": -24.0, "stop_h": 12.0, "dose": 40.0, "dose_unit": "mg",
                     "raw_dose_note": "40 mg", "route": "iv"},
                    "前日",
                    "12h",
                    "40 mg",
                    "t0",
                ),
            ],
            unmatched=[{"what": "w", "text": "txt", "reason": "r"}],
            refused=[],
            notes=[],
        )
        self.assertEqual(ci, want)
        self.assertIs(type(ci.age_years), float)
        for got_f, want_f in zip(ci.findings, want.findings):
            self.assertEqual(dataclasses.astuple(got_f), dataclasses.astuple(want_f))
            self.assertIs(type(got_f.t_h), float)
            self.assertEqual(math.copysign(1.0, got_f.t_h), math.copysign(1.0, want_f.t_h))
            self.assertFalse(got_f.time_unknown)
        self.assertEqual(
            [(o.id, t, raw, u) for o, t, raw, u in ci.readings(N.observations.entries)],
            [
                ("crea", 0.0, 1.2, "mg/dL"),
                ("crea", 48.0, 106.0, "umol/L"),
                ("culture", -6.0, False, None),
                ("dipstick", -36.0, "trace", None),
            ],
        )

    def test_valid_unknown_time_finding_is_distinct_from_timed_and_never_becomes_a_number(self):
        ci = case([
            finding("crea", time={"day": 0}, value=1.1, unit="mg/dL", source="来院時 Cr 1.1"),
            finding("crea", time={"unknown": True, "text": "前医にて"}, value=1.8, unit="mg/dL", source="前医にて Cr 1.8"),
            finding("culture", time={"unknown": True, "text": "時期不明"}, value=True, unit=None, source="血液培養陽性"),
        ])
        self.assertEqual(ci.refused, [])
        self.assertIsNone(case_io.case_stop(ci))
        self.assertEqual(ci.counts()["findings"], 3)

        f_timed, f_unk1, f_unk2 = ci.findings
        self.assertFalse(f_timed.time_unknown)
        self.assertEqual(f_timed.t_h, 0.0)
        self.assertIsInstance(f_timed.t_h, float)

        for f_u, want_oid, want_txt in ((f_unk1, "crea", "前医にて"), (f_unk2, "culture", "時期不明")):
            self.assertTrue(f_u.time_unknown)
            self.assertIsNone(f_u.t_h)
            self.assertNotIsInstance(f_u.t_h, (int, float))
            self.assertNotEqual(f_u.t_h, 0)
            self.assertNotEqual(f_u.t_h, 0.0)
            self.assertEqual(f_u.observation_id, want_oid)
            self.assertEqual(f_u.time_text, want_txt)

        # CaseInput.readings preserves None for unknown-time findings (never turns None into a number)
        readings = ci.readings(N.observations.entries)
        self.assertEqual(
            [(o.id, t, raw, u) for o, t, raw, u in readings],
            [
                ("crea", 0.0, 1.1, "mg/dL"),
                ("crea", None, 1.8, "mg/dL"),
                ("culture", None, True, None),
            ],
        )
        self.assertIsNone(readings[1][1])
        self.assertIsNone(readings[2][1])

        # Old path (weight_mode=WEIGHT_MODE_OLD) still stops by name on unknown-time findings
        with self.assertRaises(laplace_glue.UnknownFindingTimeNotBuilt) as cm:
            laplace_glue.Findings(N.model.compiled, readings, weight_mode=laplace_glue.WEIGHT_MODE_OLD)
        exc = cm.exception
        self.assertEqual(exc.stop_name, laplace_glue.FINDING_TIME_UNKNOWN_NOT_BUILT)
        self.assertEqual(exc.items, ((1, "crea"), (2, "culture")))
        self.assertIn("findings[1]", str(exc))
        self.assertIn("crea", str(exc))
        self.assertIn("findings[2]", str(exc))
        self.assertIn("culture", str(exc))
        self.assertIn("旧路", str(exc))

        # New path (weight_mode=WEIGHT_MODE_S12) builds Findings with T = (0.0,)
        c_n = N.model.compiled
        f_s12 = laplace_glue.Findings(
            c_n,
            readings,
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=N.model.config,
            at_t0=(np.ones(c_n.n, dtype=float), np.ones(c_n.n, dtype=bool)),
        )
        self.assertEqual(f_s12.T, (0.0,))
        self.assertEqual([ts for _, ts, _ in f_s12.items], [0.0, None, None])

    def test_malformed_unknown_time_variants_each_refused_by_name(self):
        bad_times = [
            ("unknown_false", {"unknown": False, "text": "某日"}, "unknown 只认 true"),
            ("unknown_int_1", {"unknown": 1, "text": "某日"}, "unknown 只认 true"),
            ("unknown_str_true", {"unknown": "true", "text": "某日"}, "unknown 只认 true"),
            ("unknown_null", {"unknown": None, "text": "某日"}, "unknown 只认 true"),
            ("unknown_with_day", {"unknown": True, "day": 0, "text": "来院時"}, "不能和 day 同写"),
            ("unknown_with_hour", {"unknown": True, "hour": -2, "text": "2時間前"}, "不能和 hour 同写"),
            ("unknown_with_day_and_hour", {"unknown": True, "day": 0, "hour": 1, "text": "某刻"}, "不能和 day / hour 同写"),
            ("unknown_missing_text", {"unknown": True}, "缺 text"),
            ("unknown_empty_text", {"unknown": True, "text": ""}, "非空原文字符串"),
            ("unknown_blank_text", {"unknown": True, "text": "   "}, "非空原文字符串"),
            ("unknown_null_text", {"unknown": True, "text": None}, "非空原文字符串"),
            ("unknown_int_text", {"unknown": True, "text": 123}, "非空原文字符串"),
            ("unknown_extra_key", {"unknown": True, "text": "某日", "note": "x"}, "认不出的字段 'note'"),
        ]
        for tag, bad_t, expected_phrase in bad_times:
            with self.subTest(tag=tag):
                ci = case([finding("crea", time=bad_t, value=1.2, unit="mg/dL", source="秘密原文_f")])
                self.assertEqual(ci.findings, [])
                self.assertEqual(len(ci.refused), 1)
                self.assertIn(expected_phrase, "；".join(ci.refused[0].why))
                cs = case_io.case_stop(ci)
                self.assertIsNotNone(cs)
                assert cs is not None
                self.assertEqual(cs.stop_names, (case_io.CASE_FINDING_REFUSED,))
                self.assertEqual(cs.items[0]["stop_name"], case_io.CASE_FINDING_REFUSED)
                self.assertEqual(cs.items[0]["name"], "crea")
                self.assertIn("time", cs.items[0]["fields"])
                self.assertNotIn("秘密原文_f", cs.words)
                self.assertEqual(case_io.EXIT_CASE_REFUSED, 6)

    def test_treatment_and_background_with_unknown_refused_by_name(self):
        tx_cases = [
            (
                "tx_start_unknown",
                {"treatment_id": "drug_a", "start": {"unknown": True, "text": "以前から"}, "stop": None, "source": "秘密_tx"},
                "start",
            ),
            (
                "tx_stop_unknown",
                {"treatment_id": "drug_a", "start": {"day": 0}, "stop": {"unknown": True, "text": "退院前"}, "source": "秘密_tx"},
                "stop",
            ),
            (
                "tx_start_unknown_false",
                {"treatment_id": "drug_a", "start": {"unknown": False, "text": "以前"}, "stop": None, "source": "秘密_tx"},
                "start",
            ),
            (
                "tx_top_unknown",
                {"treatment_id": "drug_a", "start": {"day": 0}, "stop": None, "unknown": True, "source": "秘密_tx"},
                "unknown",
            ),
        ]
        for tag, tx_entry, want_field in tx_cases:
            with self.subTest(tag=tag):
                ci = case(tx=[tx_entry])
                self.assertEqual(ci.treatments, [])
                self.assertEqual(len(ci.refused), 1)
                cs = case_io.case_stop(ci)
                self.assertIsNotNone(cs)
                assert cs is not None
                self.assertEqual(cs.stop_names, (case_io.CASE_RX_REFUSED,))
                self.assertIn(want_field, cs.items[0]["fields"])
                self.assertNotIn("秘密_tx", cs.words)

        bg_cases = [
            (
                "bg_allergen_when_unknown",
                {"name": "bg.allergen", "present": True,
                 "hours_before_presentation": {"unknown": True, "text": "数日前"}, "source": "秘密_bg"},
                "hours_before_presentation",
            ),
            (
                "bg_old_mi_when_unknown",
                {"name": "bg.old_mi", "present": True, "years_ago": {"unknown": True, "text": "昔"}, "source": "秘密_bg"},
                "years_ago",
            ),
            (
                "bg_ckd_when_unknown",
                {"name": "bg.ckd", "present": True, "duration_years": {"unknown": True, "text": "長年"}, "source": "秘密_bg"},
                "duration_years",
            ),
            (
                "bg_preg_when_unknown",
                {"name": "bg.preg", "present": True, "duration_h": {"unknown": True, "text": "不明"}, "source": "秘密_bg"},
                "duration_h",
            ),
            (
                "bg_time_key_unknown",
                {"name": "bg.old_mi", "present": True, "time": {"unknown": True, "text": "昔"}, "source": "秘密_bg"},
                "time",
            ),
            (
                "bg_smoke_start_age_unknown",
                {"name": "bg.smoke", "present": True, "start_age_years": {"unknown": True, "text": "若い頃"}, "source": "秘密_bg"},
                "start_age_years",
            ),
            (
                "bg_smoke_segments_dict_unknown",
                {"name": "bg.smoke", "present": True, "segments": {"unknown": True, "text": "不明"}, "source": "秘密_bg"},
                "segments",
            ),
            (
                "bg_smoke_segment_item_unknown",
                {"name": "bg.smoke", "present": True,
                 "segments": [{"start_age_years": {"unknown": True, "text": "不明"}, "end_age_years": None, "intensity": 1.0}],
                 "source": "秘密_bg"},
                "segments",
            ),
        ]
        for tag, bg_entry, want_field in bg_cases:
            with self.subTest(tag=tag):
                ci = case(bg=[bg_entry])
                self.assertEqual(ci.background, [])
                self.assertEqual(len(ci.refused), 1)
                cs = case_io.case_stop(ci)
                self.assertIsNotNone(cs)
                assert cs is not None
                self.assertEqual(cs.stop_names, (case_io.CASE_BACKGROUND_REFUSED,))
                self.assertIn(want_field, cs.items[0]["fields"])
                self.assertNotIn("秘密_bg", cs.words)


if __name__ == "__main__":
    unittest.main()
