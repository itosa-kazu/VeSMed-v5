"""读取器 r2 的改动（工头 2026-11-09 深夜裁定）：新诊断键、JSTAGE 编号、入院时严重度两个字段、发病后 ≥ 4 个时刻。

格式见 corpus/SCHEMA_ADDENDUM.md。用的都是格式测试字典，不是病例。
"""
import copy
import json

import pytest

from greybox import fixture, forward
from greybox.errors import FixtureError
from test_skeleton import make_case

JSTAGE_ID = "CRP_BACTERIAL_PNEUMONIA_JSTAGE1012345678"
JSTAGE_DOI = "10.12345/fmt.67.8"


def _write(tmp_path, d, name=None):
    p = tmp_path / (name or (d["case_id"] + ".json"))
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return str(p)


def _jstage():
    d = make_case()
    d["case_id"] = JSTAGE_ID
    d["source_pmcid"] = None
    d["source_doi"] = JSTAGE_DOI
    return d


def _series(times):
    return [{"hours_since_onset": h, "hours_precision": 24, "raw_value": 1.0, "raw_unit": "mg/dL", "mg_per_L": 10.0,
             "location": "format test", "figure_read": False} for h in times]


# ---------------------------------------------------------------- (a) 新诊断键


def test_diagnosis_keys_defined_once_and_include_other_bacterial_infection():
    assert "other_bacterial_infection" in fixture.DIAGNOSIS_KEYS
    assert len(set(fixture.DIAGNOSIS_KEYS)) == len(fixture.DIAGNOSIS_KEYS) == 7


def test_other_bacterial_infection_loads(tmp_path):
    d = make_case()
    d["case_id"] = "CRP_OTHER_BACTERIAL_INFECTION_PMC1234567"
    d["diagnosis"]["key"] = "other_bacterial_infection"
    c = fixture.load_case(_write(tmp_path, d))
    assert c.diagnosis_key == "other_bacterial_infection"


# ---------------------------------------------------------------- (a) JSTAGE 编号


def test_jstage_case_loads_and_split_key_is_case_id(tmp_path):
    c = fixture.load_case(_write(tmp_path, _jstage()))
    assert c.source_pmcid is None and c.source_doi == JSTAGE_DOI
    assert c.split_key == JSTAGE_ID
    assert "source_doi" not in c.extra


def test_pmc_case_split_key_is_pmcid(tmp_path):
    c = fixture.load_case(_write(tmp_path, make_case()))
    assert c.split_key == "PMC1234567" and c.source_doi is None


@pytest.mark.parametrize("mutate", [
    lambda d: d.__setitem__("source_doi", "10.12345/fmt.67.9"),  # DOI 数字与文件名对不上
    lambda d: d.pop("source_doi"),  # JSTAGE 例必须有 DOI
    lambda d: d.__setitem__("source_pmcid", "PMC1234567"),  # JSTAGE 例 source_pmcid 必须是 null
    lambda d: d.__setitem__("source_doi", 101234567),  # DOI 必须是字符串
])
def test_jstage_rejects_inconsistent_ids(tmp_path, mutate):
    d = _jstage()
    mutate(d)
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d, JSTAGE_ID + ".json"))


def test_pmc_case_still_needs_pmcid(tmp_path):
    d = make_case()
    d["source_pmcid"] = None
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d))


# ---------------------------------------------------------------- (b) 两个严重度字段


def test_admission_severity_read_and_model_input_stays_course_max(tmp_path):
    d = make_case()
    d["severity_at_admission"] = 0.35
    d["severity_at_admission_evidence"] = "I1: format test"
    c = fixture.load_case(_write(tmp_path, d))
    assert c.severity == 0.5 and c.severity_at_admission == 0.35
    assert c.severity_at_admission_evidence == "I1: format test"
    assert "severity_at_admission" not in c.extra
    assert forward.scenario_from_case(c).severity == 0.5  # 模型输入仍是全程最大值


def test_admission_severity_optional(tmp_path):
    c = fixture.load_case(_write(tmp_path, make_case()))
    assert c.severity_at_admission is None and c.severity_at_admission_evidence is None


@pytest.mark.parametrize("fields", [
    {"severity_at_admission": 0.35},  # 只有分没有证据
    {"severity_at_admission_evidence": "I1: format test"},  # 只有证据没有分
    {"severity_at_admission": 1.2, "severity_at_admission_evidence": "I1: format test"},
    {"severity_at_admission": "0.35", "severity_at_admission_evidence": "I1: format test"},
    {"severity_at_admission": 0.35, "severity_at_admission_evidence": ""},
])
def test_admission_severity_rejects_bad(tmp_path, fields):
    d = make_case()
    d.update(fields)
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d))


# ---------------------------------------------------------------- 发病后 ≥ 4 个时刻


@pytest.mark.parametrize("times, ok", [
    ((24, 48, 72, 120), True),
    ((-24, 0, 24, 48, 72), True),  # 发病前的点照收，0 h 算发病后
    ((-48, -24, 24, 48, 72), False),  # 5 条，但发病后只有 3 个时刻
    ((-24, 24, 48, 72), False),  # 4 条，发病后 3 个时刻（r1 thin 里能加载的那种）
    ((0, 0, 24, 48, 72), True),  # 同一时刻两个值算一个时刻：0, 24, 48, 72
    ((0, 0, 24, 48), False),  # 4 条，3 个不同时刻
])
def test_post_onset_time_count(tmp_path, times, ok):
    d = make_case()
    d["crp_series"] = _series(times)
    p = _write(tmp_path, d)
    if ok:
        assert fixture.n_post_onset_times(fixture.load_case(p).crp) >= fixture.MIN_POST_ONSET_TIMES == 4
    else:
        with pytest.raises(FixtureError, match="post-onset"):
            fixture.load_case(p)
