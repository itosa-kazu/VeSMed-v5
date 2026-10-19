"""引擎自检：用一个迷你词表 + 两个合成故事，检查机器本身（不依赖真实词表草稿）。

- 认得回来：故事自己生成的数据能认回自己
- 只划掉不加冕：真故事不在名单上时判 expand_list
- 一条离谱观察只扣有限的分
- 二值项、截断观察、单位换算、答全卷规则
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from engine.adapter import load_case
from engine.decide import decide_treatment, rank_next_tests
from engine.generator import curves, free_grid, sample_observations
from engine.posterior import fit_story, posterior
from engine.schema import Action, Exposure, Observation, Patient, load_story
from vocab.vocab import load_vocab, validate

MINI_VOCAB = {
    "version": "test",
    "frozen_on": None,
    "items": [
        {"id": "serum_alt", "name_en": "ALT", "name_ja": "ALT", "category": "lab_liver", "kind": "continuous", "unit": "U/L", "log_scale": True, "healthy_range": [7, 56], "uln": 56, "lln": None, "aliases": ["alanine_aminotransferase"], "parent": None, "source": "test"},
        {"id": "serum_alkaline_phosphatase", "name_en": "ALP", "name_ja": "ALP", "category": "lab_liver", "kind": "continuous", "unit": "U/L", "log_scale": True, "healthy_range": [40, 130], "uln": 130, "lln": None, "aliases": ["alp"], "parent": None, "source": "test"},
        {"id": "serum_bilirubin_total", "name_en": "Total bilirubin", "name_ja": "総ビリルビン", "category": "lab_liver", "kind": "continuous", "unit": "mg/dL", "log_scale": True, "healthy_range": [0.3, 1.2], "uln": 1.2, "lln": None, "aliases": ["total_bilirubin"], "parent": None, "source": "test"},
        {"id": "serum_sodium", "name_en": "Sodium", "name_ja": "Na", "category": "lab_chem", "kind": "continuous", "unit": "mmol/L", "log_scale": False, "healthy_range": [135, 145], "uln": 145, "lln": 135, "aliases": [], "parent": None, "source": "test"},
        {"id": "platelet_count", "name_en": "Platelets", "name_ja": "血小板数", "category": "lab_cbc", "kind": "continuous", "unit": "10^9/L", "log_scale": False, "healthy_range": [150, 350], "uln": 350, "lln": 150, "aliases": [], "parent": None, "source": "test"},
        {"id": "fever_history", "name_en": "Fever", "name_ja": "発熱", "category": "symptom", "kind": "binary", "unit": None, "log_scale": False, "healthy_prevalence": 0.02, "aliases": ["fever_presence_reported"], "parent": None, "source": "test"},
        {"id": "biliary_duct_dilation", "name_en": "Biliary duct dilation", "name_ja": "胆管拡張", "category": "imaging", "kind": "binary", "unit": None, "log_scale": False, "healthy_prevalence": 0.03, "aliases": ["biliary_obstruction_activity"], "parent": None, "source": "test"},
    ],
    "derived_flags": [
        {"flag": "thrombocytopenia_presence", "from": "platelet_count", "rule": "below", "threshold": 150, "aliases": ["thrombocytopenia_activity"]},
    ],
    "unit_conversions": [
        {"item": "serum_bilirubin_total", "from_unit": "umol/L", "factor": 0.05848},
    ],
}

ALL_ITEMS = [i["id"] for i in MINI_VOCAB["items"]]


def _story(story_id, driver, readouts, **timing):
    unaffected = [i for i in ALL_ITEMS if i not in readouts]
    base = {"onset_lag_days": None, "onset_window_days": None, "rise_days": [0.5, 2], "recovery_half_life_days": [2, 8], "carryover_after_stop_days": None, "plateau_days": None}
    base.update(timing)
    return {
        "story_id": story_id, "name_en": story_id, "name_ja": story_id, "vocab_version": "test",
        "driver": driver,
        "timing": {k: v for k, v in base.items() if v is not None},
        "relieving_actions": ["stop_suspected_drug"] if driver == "exposure" else (["ercp_biliary_drainage"] if driver == "persistent_lesion" else []),
        "readouts": readouts,
        "unaffected": unaffected,
    }


DILI = _story(
    "dili", "exposure",
    {
        "serum_alt": {"effect": "up", "peak_value_range": [280, 2800]},
        "serum_alkaline_phosphatase": {"effect": "up", "peak_value_range": [130, 325], "lag_days": [0, 1], "decay_scale": 2.0},
        "serum_bilirubin_total": {"effect": "up", "peak_value_range": [1.2, 12], "lag_days": [0, 1], "decay_scale": 1.5},
        "fever_history": {"effect": "present", "p_present": 0.3},
        "biliary_duct_dilation": {"effect": "present", "p_present": 0.05},
    },
    onset_lag_days=[0.5, 14], carryover_after_stop_days=[0.5, 2],
)
OBSTRUCTION = _story(
    "obstruction", "persistent_lesion",
    {
        "serum_alt": {"effect": "up", "peak_value_range": [80, 600], "adapt_half_life_days": [2, 7]},
        "serum_alkaline_phosphatase": {"effect": "up", "peak_value_range": [200, 800], "lag_days": [1, 4], "decay_scale": 3.0},
        "serum_bilirubin_total": {"effect": "up", "peak_value_range": [2, 15], "lag_days": [0, 3], "decay_scale": 1.5},
        "biliary_duct_dilation": {"effect": "present", "p_present": 0.85},
        "fever_history": {"effect": "present", "p_present": 0.4},
    },
    onset_window_days=[-14, 0],
)
VIRAL = _story(
    "viral", "self_limited",
    {
        "serum_alt": {"effect": "up", "peak_value_range": [300, 6000]},
        "serum_alkaline_phosphatase": {"effect": "up", "peak_value_range": [100, 480], "lag_days": [2, 6], "decay_scale": 3.0},
        "serum_bilirubin_total": {"effect": "up", "peak_value_range": [1.8, 30], "lag_days": [3, 8], "decay_scale": 2.0},
        "fever_history": {"effect": "present", "p_present": 0.6},
        "platelet_count": {"effect": "down", "peak_value_range": [90, 150], "fraction_affected": 0.3},
    },
    onset_window_days=[-21, -1], plateau_days=[3, 10],
)
DAYS = np.array([0.0, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 14.0])
PPC_N = 120


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    d = tmp_path_factory.mktemp("mini")
    vp = d / "vocab.json"
    vp.write_text(json.dumps(MINI_VOCAB), encoding="utf-8")
    vocab = load_vocab(vp)
    assert validate(vocab) == []
    stories = {}
    for s in (DILI, OBSTRUCTION, VIRAL):
        p = d / f"{s['story_id']}.json"
        p.write_text(json.dumps(s), encoding="utf-8")
        stories[s["story_id"]] = load_story(p, vocab)
    return vocab, stories, d


def synth(vocab, story, free, exposures=(), seed=0, days=DAYS, items=("serum_alt", "serum_alkaline_phosphatase", "serum_bilirubin_total")):
    now = float(days.max())
    p0 = Patient("synthetic", (), tuple(exposures), (), now_day=now)
    rng = np.random.default_rng(seed)
    obs = sample_observations(story, vocab, p0, free, {i: days for i in items}, rng)
    return Patient("synthetic", obs, tuple(exposures), (), now_day=now)


# ---------------------------------------------------------------- 结构规则


def test_story_must_answer_every_vocab_item(env):
    vocab, stories, d = env
    bad = dict(DILI)
    bad["unaffected"] = bad["unaffected"][:-1]
    p = d / "bad.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="答全卷"):
        load_story(p, vocab)


def test_free_grid_has_three_blanks(env):
    vocab, stories, _ = env
    for s in stories.values():
        g = free_grid(s)
        names = {s.onset_name(), "recovery_half_life_days", "severity"}
        n = len(s.onset_grid()) * len(s.recovery_grid()) * len(s.severity_grid)
        if s.driver == "self_limited":  # 自限型多一个空格：自限持续期
            names.add("plateau_days")
            n *= len(s.plateau_grid())
        assert set(g[0]) == names
        assert len(g) == n


# ---------------------------------------------------------------- 认得回来


def test_recovers_dili(env):
    vocab, stories, _ = env
    exp = (Exposure("drug_x", -30.0, 0.0),)
    pt = synth(vocab, stories["dili"], {"onset_lag_days": 7.0, "recovery_half_life_days": 3.0, "severity": 1.0}, exp, seed=1)
    post = posterior(stories, vocab, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "dili" and p > 0.8, post.story_post
    assert post.fits_ok["dili"]


def test_recovers_obstruction(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["obstruction"], {"onset_day": -3.0, "recovery_half_life_days": 4.0, "severity": 1.0}, seed=2)
    post = posterior(stories, vocab, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "obstruction" and p > 0.8, post.story_post


def test_recovers_viral(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["viral"], {"onset_day": -7.0, "recovery_half_life_days": 6.0, "severity": 1.0}, seed=3)
    post = posterior(stories, vocab, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "viral" and p > 0.8, post.story_post
    assert post.fits_ok["viral"]


# ---------------------------------------------------------------- 只划掉不加冕


def test_deleting_true_story_gives_expand_list(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["viral"], {"onset_day": -7.0, "recovery_half_life_days": 6.0, "severity": 1.0}, seed=5)
    without = {k: v for k, v in stories.items() if k != "viral"}
    post = posterior(without, vocab, pt, ppc_n=PPC_N)
    assert post.verdict == "expand_list", (post.verdict, post.story_post, {k: f.ppc_p for k, f in post.fits.items()})


# ---------------------------------------------------------------- 一条离谱观察只扣有限的分


def test_one_wild_observation_costs_bounded_amount(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["obstruction"], {"onset_day": -3.0, "recovery_half_life_days": 4.0, "severity": 1.0}, seed=6)
    base = fit_story(stories["obstruction"], vocab, pt, ppc_n=0).map_log_lik
    wild = pt.with_observations((Observation("serum_sodium", 0.0, 95.0),))  # 故事说 Na 不动；观察离谱
    after = fit_story(stories["obstruction"], vocab, wild, ppc_n=0).map_log_lik
    cost = base - after
    assert 0 < cost < 12, cost


def test_binary_findings_score_both_ways(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["obstruction"], {"onset_day": -3.0, "recovery_half_life_days": 4.0, "severity": 1.0}, seed=7)
    pos = pt.with_observations((Observation("biliary_duct_dilation", 0.0, 1.0),))
    neg = pt.with_observations((Observation("biliary_duct_dilation", 0.0, 0.0),))
    f_pos = fit_story(stories["obstruction"], vocab, pos, ppc_n=0).map_log_lik
    f_neg = fit_story(stories["obstruction"], vocab, neg, ppc_n=0).map_log_lik
    assert f_pos > f_neg
    d_pos = fit_story(stories["dili"], vocab, pos, ppc_n=0).map_log_lik
    d_neg = fit_story(stories["dili"], vocab, neg, ppc_n=0).map_log_lik
    assert d_neg > d_pos
    # 单条二值观察的代价有上限（概率夹在 [0.05, 0.95]）
    assert (f_neg - f_pos) < 4.0


def test_censored_observation_uses_interval(env):
    vocab, stories, _ = env
    pt = synth(vocab, stories["viral"], {"onset_day": -7.0, "recovery_half_life_days": 6.0, "severity": 1.0}, seed=8)
    low = pt.with_observations((Observation("platelet_count", 0.0, None, censor=("below", 150.0)),))
    f_v = fit_story(stories["viral"], vocab, low, ppc_n=0).map_log_lik
    f_o = fit_story(stories["obstruction"], vocab, low, ppc_n=0).map_log_lik
    base_v = fit_story(stories["viral"], vocab, pt, ppc_n=0).map_log_lik
    base_o = fit_story(stories["obstruction"], vocab, pt, ppc_n=0).map_log_lik
    # 病毒故事说有 30% 的人血小板会降，梗阻故事说不动：截断观察应更利于病毒故事
    assert (f_v - base_v) > (f_o - base_o)


# ---------------------------------------------------------------- 治疗 / 下一项检查


def test_stop_drug_selected_when_dili_running(env):
    vocab, stories, _ = env
    exp = (Exposure("drug_x", -30.0, None),)
    pt = synth(vocab, stories["dili"], {"onset_lag_days": 7.0, "recovery_half_life_days": 3.0, "severity": 1.0}, exp, seed=9, days=np.array([0.0, 1.0, 2.0, 3.0, 5.0, 7.0]))
    post = posterior(stories, vocab, pt, ppc_n=PPC_N)
    dec = decide_treatment(stories, vocab, pt, post, n_draws=100, rng=np.random.default_rng(9))
    assert dec.status == "select_stop", (dec.status, dec.reason_cn, dec.benefit_by_story)


def test_ultrasound_ranks_high_when_split(env):
    vocab, stories, _ = env
    exp = (Exposure("drug_x", -30.0, None),)
    # 就诊当天一组值 + 在吃药：ALT 5×、ALP 2.3×、胆红素 3×，DILI 和梗阻都还说得通
    obs = (Observation("serum_alt", 0.0, 280.0), Observation("serum_alkaline_phosphatase", 0.0, 300.0), Observation("serum_bilirubin_total", 0.0, 3.6))
    pt = Patient("synthetic", obs, exp, (), now_day=0.0)
    sub = {k: v for k, v in stories.items() if k != "viral"}
    post = posterior(sub, vocab, pt, ppc_n=0)
    assert 0.1 < post.story_post["dili"] < 0.9, post.story_post
    tests = rank_next_tests(sub, vocab, pt, post, n_pred=24, rng=np.random.default_rng(10))
    ids = [t.test_id for t in tests]
    assert "biliary_duct_dilation" in ids
    assert tests[0].voi_nats > 0.02


# ---------------------------------------------------------------- 病例加载


def test_adapter_maps_aliases_units_flags_and_unmapped(env, tmp_path):
    vocab, stories, _ = env
    case = {
        "case_id": "adapter_test",
        "snapshot_day": 0,
        "lab_trajectories": [
            {"axis_id": "alanine_aminotransferase", "unit": "U/L", "observations": [{"day": 0, "value": 500}, {"day": 2, "value": 250}]},
            {"axis_id": "total_bilirubin", "unit": "umol/L", "observations": [{"day": 0, "value": 34.2}]},
        ],
        "observations": [
            {"axis_id": "fever_presence_reported", "value": 1, "unit": "present_absent_0_1"},
            {"axis_id": "thrombocytopenia_activity", "value": 1.0, "unit": "severity_score_0_1"},
            {"axis_id": "serum_alt", "value": 999, "unit": "U/L"},
            {"axis_id": "some_unknown_axis_presence", "value": 1},
            {"axis_id": "serum_sodium", "value": "normal"},
        ],
        "imaging": [{"day": 1, "biliary_duct_dilation": False}],
        "exposures": [{"drug": "x", "start_day": -10, "stop_day": None}],
        "actions": [],
    }
    p = tmp_path / "case.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    pt = load_case(p, vocab)
    by = {(o.item, o.day): o for o in pt.observations}
    assert by[("serum_alt", 0.0)].value == 500  # lab_trajectories 优先于 observations 的同日重复
    assert abs(by[("serum_bilirubin_total", 0.0)].value - 2.0) < 0.01  # umol/L → mg/dL
    assert by[("fever_history", 0.0)].value == 1.0
    assert by[("platelet_count", 0.0)].censor == ("below", 150.0)
    assert by[("biliary_duct_dilation", 1.0)].value == 0.0
    assert pt.unmapped == ("some_unknown_axis_presence",)
    assert pt.exposures[0].stop_day is None


def test_adapter_censored_strings_and_qualitative_low(env, tmp_path):
    """">300" / "<0.5" 按阈值一侧的截断计分；连续项的 "decreased" 是低于 LLN，不是高于 ULN；没有 LLN 的项跳过。"""
    vocab, stories, _ = env
    case = {
        "case_id": "adapter_censor_test",
        "snapshot_day": 0,
        "observations": [
            {"axis_id": "serum_alt", "value": ">300", "unit": "U/L", "day": 0},
            {"axis_id": "total_bilirubin", "value": "<0.5", "unit": "umol/L", "day": 1},
            {"axis_id": "serum_sodium", "value": "low", "day": 2},
            {"axis_id": "platelet_count", "value": "decreased", "day": 3},
            {"axis_id": "serum_alt", "value": "decreased", "day": 4},
            {"axis_id": "serum_alt", "value": "elevated", "day": 5},
        ],
    }
    p = tmp_path / "case.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    pt = load_case(p, vocab)
    by = {(o.item, o.day): o for o in pt.observations}
    assert by[("serum_alt", 0.0)].censor == ("above", 300.0)
    assert by[("serum_bilirubin_total", 1.0)].censor[0] == "below" and abs(by[("serum_bilirubin_total", 1.0)].censor[1] - 0.5 * 0.05848) < 1e-6
    assert by[("serum_sodium", 2.0)].censor == ("below", 135.0)
    assert by[("platelet_count", 3.0)].censor == ("below", 150.0)
    assert ("serum_alt", 4.0) not in by  # ALT 无 LLN："低"没有意义，跳过并告警
    assert by[("serum_alt", 5.0)].censor == ("above", 56.0)
    assert any("无 LLN" in w for w in pt.__dict__["_warnings"])


# ---------------------------------------------------------------- 树：叶层 split、父层 identified


def test_sibling_leaves_split_but_parent_identified(env, tmp_path):
    vocab, stories, _ = env
    sibs = {}
    for sid in ("dili_a", "dili_b"):
        raw = dict(DILI)
        raw["story_id"] = sid
        raw["parent"] = "dili_group"
        p = tmp_path / f"{sid}.json"
        p.write_text(json.dumps(raw), encoding="utf-8")
        sibs[sid] = load_story(p, vocab)
    exp = (Exposure("drug_x", -30.0, 0.0),)
    pt = synth(vocab, stories["dili"], {"onset_lag_days": 7.0, "recovery_half_life_days": 3.0, "severity": 1.0}, exp, seed=1)
    lst = {**sibs, "obstruction": stories["obstruction"], "viral": stories["viral"]}
    post = posterior(lst, vocab, pt, ppc_n=PPC_N)
    assert post.verdict == "split", (post.verdict, post.story_post)
    assert post.verdict_group == "identified", (post.verdict_group, post.group_post, post.fits_ok)
    assert post.top_group()[0] == "dili_group"
    assert abs(post.story_post["dili_a"] - post.story_post["dili_b"]) < 1e-6
    # 两叶的解除动作一样：停药决定在父层就能下
    dec = decide_treatment(lst, vocab, pt, post, n_draws=60, rng=np.random.default_rng(11))
    assert dec.status in ("select_stop", "equivalent", "not_applicable"), (dec.status, dec.reason_cn)


def test_unknown_relieving_action_rejected(env, tmp_path):
    vocab, _, _ = env
    raw = dict(DILI)
    raw["story_id"] = "bad_action"
    raw["relieving_actions"] = ["wave_hands"]
    p = tmp_path / "bad_action.json"
    p.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="KNOWN_ACTIONS"):
        load_story(p, vocab)


def test_partial_action_damps_the_driver(env, tmp_path):
    vocab, stories, _ = env
    raw = dict(OBSTRUCTION)
    raw["story_id"] = "obstruction_partial"
    raw["partial_actions"] = {"start_antibiotics": 0.4}
    p = tmp_path / "obstruction_partial.json"
    p.write_text(json.dumps(raw), encoding="utf-8")
    s = load_story(p, vocab)
    free = {"onset_day": -3.0, "recovery_half_life_days": 4.0, "severity": 1.0}
    base = Patient("x", (), (), (), now_day=10.0)
    treated = Patient("x", (), (), (Action("start_antibiotics", 0.0),), now_day=10.0)
    day = np.array([8.0])
    z0 = float(curves(s, vocab, base, free, t1=10.0).at_z("serum_alkaline_phosphatase", day)[0])
    z1 = float(curves(s, vocab, treated, free, t1=10.0).at_z("serum_alkaline_phosphatase", day)[0])
    assert 0 < z1 < z0, (z0, z1)
    # 完全解除（ERCP）比部分解除压得更低
    relieved = Patient("x", (), (), (Action("ercp_biliary_drainage", 0.0),), now_day=10.0)
    z2 = float(curves(s, vocab, relieved, free, t1=10.0).at_z("serum_alkaline_phosphatase", day)[0])
    assert z2 < z1
