"""肝病小样测试。

两类：
- 合成自检：用故事自己生成带噪声的数据，检查能不能认回来、会不会乱加冕、停药判断对不对。
  这些不是"病例"（仓库规则：病例必须来自真实文献），只是机器的自检。
- 真实病例：
  * distillations/cases 里的甲肝病例——它不在 {DILI, 梗阻} 名单里，系统必须说"扩名单"；
    加上病毒性肝炎故事后，应当排第一。
  * research/liver_slice/cases 里的 DILI / 梗阻病例——正例。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from research.liver_slice import stories as S
from research.liver_slice.adapter import load_case
from research.liver_slice.decide import decide_treatment, rank_next_tests
from research.liver_slice.generator import free_grid, sample_observations
from research.liver_slice.posterior import posterior
from research.liver_slice.schema import ALLOWED_FREE_NAMES, MAX_FREE_PARAMS, SOURCE_KINDS, Exposure, Observation, Patient

LABS = S.LABS
ALL = S.ALL_STORIES
NO_VIRAL = S.NO_VIRAL
DAYS = np.array([0.0, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 14.0])
REPO = Path(__file__).resolve().parents[2]
HAV_CASE = REPO / "distillations" / "cases" / "v5_case_ACUTE_HEPATITIS_A_ACALCULOUS_CHOLECYSTITIS_PMC3784234.json"
CASES = REPO / "research" / "liver_slice" / "cases"
NITRO_CASE = CASES / "DILI_NITROFURANTOIN_PMC13290635.json"
CAPMATINIB_CASE = CASES / "DILI_CAPMATINIB_PMC11834120.json"
OBSTRUCTION_CASE = CASES / "BILIARY_OBSTRUCTION_IGG4SC_PMC13149432.json"
PPC_N = 150


def synth(story, free, exposures=(), seed=0, days=DAYS, now=None):
    now_day = float(days.max()) if now is None else float(now)
    p0 = Patient("synthetic_selfcheck", (), tuple(exposures), (), (), now_day=now_day)
    rng = np.random.default_rng(seed)
    vals = sample_observations(story, LABS, p0, free, {lab: days for lab in ("alt", "alp", "bili")}, rng)
    obs = tuple(Observation(lab, float(d), float(v)) for lab in vals for d, v in zip(days, vals[lab]))
    return Patient("synthetic_selfcheck", obs, tuple(exposures), (), (), now_day=now_day)


def dili_mass(post) -> float:
    return sum(post.story_post.get(s, 0.0) for s in S.DILI_IDS)


# ---------------------------------------------------------------- 结构规则


def test_every_story_obeys_identifiability_rule():
    for s in ALL.values():
        assert len(s.free_params) <= MAX_FREE_PARAMS
        for fp in s.free_params:
            assert fp.name in ALLOWED_FREE_NAMES
        assert set(s.responses) == {"alt", "alp", "bili"}
        assert len(free_grid(s)) == np.prod([len(fp.grid) for fp in s.free_params])


def test_every_number_carries_a_source_tag():
    for s in ALL.values():
        assert s.source.kind in SOURCE_KINDS
        for resp in s.responses.values():
            for p in (resp.peak_mult, resp.rise_days, resp.lag_days, resp.decay_scale, resp.adapt_half_life_days):
                if p is None:
                    continue
                assert p.source.kind in SOURCE_KINDS
                if p.source.kind == "llm_distilled":
                    assert p.source.ref.startswith("distillations/"), p.name
        for fp in s.free_params:
            assert fp.source.kind in SOURCE_KINDS
        for p in s.population.values():
            assert p.source.kind in SOURCE_KINDS


# ---------------------------------------------------------------- 合成自检：认得回来


def test_recovers_slow_dili_from_its_own_data():
    exp = (Exposure("drug_x", -60.0, 0.0),)
    pt = synth(S.DILI_SLOW, {"onset_lag_days": 21.0, "recovery_half_life_days": 5.0, "severity": 1.0}, exp, seed=1)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "dili_slow" and p > 0.8, post.story_post
    assert post.fits_ok["dili_slow"]


def test_recovers_acute_dili_from_its_own_data():
    exp = (Exposure("drug_x", 0.0, 1.0),)
    pt = synth(S.DILI_ACUTE, {"onset_lag_days": 0.5, "recovery_half_life_days": 2.0, "severity": 1.0}, exp, seed=11, days=np.array([0.0, 1.0, 2.0, 3.0, 4.0, 6.0]))
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "dili_acute" and p > 0.8, post.story_post
    assert post.fits_ok["dili_acute"]


def test_recovers_obstruction_from_its_own_data():
    pt = synth(S.OBSTRUCTION, {"onset_day": -3.0, "severity": 1.0}, seed=2)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "obstruction" and p > 0.8, post.story_post
    assert post.fits_ok["obstruction"]


def test_recovers_viral_from_its_own_data():
    pt = synth(S.VIRAL, {"onset_day": -7.0, "recovery_half_life_days": 8.0, "severity": 1.0}, seed=3)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    top, p = post.top()
    assert top == "viral" and p > 0.8, post.story_post
    assert post.fits_ok["viral"]


def test_posterior_sharpens_as_days_accumulate():
    exp = (Exposure("drug_x", -60.0, 0.0),)
    full = synth(S.DILI_SLOW, {"onset_lag_days": 21.0, "recovery_half_life_days": 5.0, "severity": 1.0}, exp, seed=4)
    early = posterior(ALL, LABS, full.upto(1.0), ppc_n=0)
    late = posterior(ALL, LABS, full.upto(14.0), ppc_n=0)
    assert late.story_post["dili_slow"] >= early.story_post["dili_slow"] - 1e-6
    assert late.entropy() <= early.entropy() + 1e-6
    assert late.story_post["dili_slow"] > 0.8


# ---------------------------------------------------------------- 合成自检：只划掉不加冕


def test_deleting_the_true_story_yields_expand_list_not_a_crown():
    pt = synth(S.VIRAL, {"onset_day": -7.0, "recovery_half_life_days": 8.0, "severity": 1.0}, seed=5)
    without = posterior(NO_VIRAL, LABS, pt, ppc_n=PPC_N)
    assert without.verdict == "expand_list", (without.verdict, without.story_post, {k: f.ppc_p for k, f in without.fits.items()})
    with_viral = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    assert with_viral.top()[0] == "viral"
    assert with_viral.verdict in ("identified", "split")


# ---------------------------------------------------------------- 合成自检：治疗选择


def test_stop_drug_is_selected_when_dili_is_running():
    exp = (Exposure("drug_x", -60.0, None),)  # 还在吃
    pt = synth(S.DILI_SLOW, {"onset_lag_days": 21.0, "recovery_half_life_days": 5.0, "severity": 1.0}, exp, seed=6, days=np.array([0.0, 1.0, 2.0, 3.0, 5.0, 7.0]))
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    dec = decide_treatment(ALL, LABS, pt, post, n_draws=120, rng=np.random.default_rng(6))
    assert dec.status == "select_stop", (dec.status, dec.reason_cn, dec.benefit_by_story)
    assert dec.mean_benefit_days > 0
    assert dec.benefit_by_story["dili_slow"] > 0


def test_stop_drug_is_irrelevant_when_obstruction_is_running():
    exp = (Exposure("drug_x", -30.0, None),)  # 恰好在吃一个无关的药
    pt = synth(S.OBSTRUCTION, {"onset_day": -3.0, "severity": 1.0}, exp, seed=7)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    dec = decide_treatment(ALL, LABS, pt, post, n_draws=120, rng=np.random.default_rng(7))
    assert abs(dec.benefit_by_story.get("obstruction", 0.0)) < 0.5
    assert dec.status in ("equivalent", "abstain_split"), (dec.status, dec.reason_cn)


def test_no_active_drug_means_stop_is_not_applicable():
    pt = synth(S.OBSTRUCTION, {"onset_day": -3.0, "severity": 1.0}, seed=8)
    post = posterior(ALL, LABS, pt, ppc_n=0)
    dec = decide_treatment(ALL, LABS, pt, post, n_draws=10)
    assert dec.status == "not_applicable"


# ---------------------------------------------------------------- 合成自检：下一项查什么


def test_ultrasound_is_worth_most_when_stories_are_split():
    # 只有就诊当天一组值 + 在吃药：DILI 和梗阻都还说得通
    exp = (Exposure("drug_x", -30.0, None),)
    obs = (Observation("alt", 0.0, 40 * 8.0), Observation("alp", 0.0, 120 * 2.2), Observation("bili", 0.0, 1.2 * 3.0))
    pt = Patient("synthetic_selfcheck", obs, exp, (), (), now_day=0.0)
    post = posterior(NO_VIRAL, LABS, pt, ppc_n=0)
    assert 0.1 < dili_mass(post) < 0.9, post.story_post
    tests = rank_next_tests(NO_VIRAL, LABS, pt, post, n_pred=32, rng=np.random.default_rng(9))
    by_id = {t.check_id: t for t in tests}
    assert by_id["ultrasound_ducts"].voi_nats > 0.05
    assert tests[0].check_id in ("ultrasound_ducts", "repeat_all")


def test_no_test_is_worth_much_once_identified():
    pt = synth(S.OBSTRUCTION, {"onset_day": -3.0, "severity": 1.0}, seed=10)
    post = posterior(ALL, LABS, pt, ppc_n=0)
    assert post.story_post["obstruction"] > 0.95
    tests = rank_next_tests(ALL, LABS, pt, post, n_pred=16, rng=np.random.default_rng(10))
    assert all(t.voi_nats < 0.05 for t in tests)


# ---------------------------------------------------------------- 真实病例：反例（甲肝不在 DILI/梗阻名单上）


@pytest.mark.skipif(not HAV_CASE.exists(), reason="case file not present")
def test_real_hav_case_is_not_crowned_without_viral_on_the_list():
    pt = load_case(HAV_CASE)
    post = posterior(NO_VIRAL, LABS, pt, ppc_n=PPC_N)
    assert post.verdict == "expand_list", (post.verdict, post.story_post, {k: f.ppc_p for k, f in post.fits.items()})


@pytest.mark.skipif(not HAV_CASE.exists(), reason="case file not present")
def test_real_hav_case_ranks_viral_first_once_it_is_on_the_list():
    pt = load_case(HAV_CASE)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    assert post.top()[0] == "viral", post.story_post


# ---------------------------------------------------------------- 真实病例：正例


@pytest.mark.skipif(not OBSTRUCTION_CASE.exists(), reason="case file not present")
def test_real_obstruction_case_is_identified_as_obstruction():
    pt = load_case(OBSTRUCTION_CASE)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    assert post.top()[0] == "obstruction", post.story_post
    assert post.fits_ok["obstruction"], post.fits["obstruction"].ppc_p


@pytest.mark.skipif(not NITRO_CASE.exists(), reason="case file not present")
def test_real_acute_dili_case_is_not_crowned_as_viral():
    """呋喃妥因：4 剂之内起病，但用药前 ALT 已 1.85×ULN（论文 RUCAM 仅为"可能"）。

    第一版单一 DILI 故事开不了驱动力（最短潜伏期 3 天 > 暴露 1 天），病毒性肝炎被假加冕（后验 1.00、判决 identified）——
    这是最坏的失败。拆出急性表型后，结果是 split：病毒 ~0.7 / 急性 DILI ~0.3，两者都通过拟合检验。
    只用三项化验分不清这两个故事是诚实的；这里断言的是"不加冕"，不是"认出 DILI"。
    """
    pt = load_case(NITRO_CASE)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    assert post.verdict == "split", (post.verdict, post.story_post)
    assert post.story_post["dili_acute"] > 0.2, post.story_post
    assert post.fits_ok["dili_acute"], post.fits["dili_acute"].ppc_p


@pytest.mark.skipif(not CAPMATINIB_CASE.exists(), reason="case file not present")
def test_real_slow_dili_case_ranks_dili_first():
    pt = load_case(CAPMATINIB_CASE)
    post = posterior(ALL, LABS, pt, ppc_n=PPC_N)
    assert post.top()[0] in S.DILI_IDS, post.story_post
