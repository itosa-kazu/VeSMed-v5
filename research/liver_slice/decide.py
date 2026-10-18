"""决策步：在同一个后验上做两件事——
1. 停药还是继续（治疗选择）：把后验里的（故事，空格）抽样出来，每个样本在两种"假如"下往前跑，配对比较。
2. 明天查哪一项（检查选择）：每个候选检查，算"查完之后故事后验平均能收紧多少"。

选动作的规则借自 new_clinical_framework 线：只有当结论不依赖于"到底是哪个故事"、
或者差距稳健时才选；否则带类型地弃权，并把弃权原因说出来。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .generator import NO_POLICY, predict, rollout, total_sigma
from .posterior import PosteriorResult, update_with
from .schema import Action, CheckResult, LabSpec, Observation, Patient, Policy, Story

STOP_DRUG = "stop_suspected_drug"
ULTRASOUND = "ultrasound_ducts"


def _sample_joint(post: PosteriorResult, n: int, rng: np.random.Generator) -> list[tuple[str, dict[str, float]]]:
    ids = list(post.story_post)
    probs = np.array([post.story_post[s] for s in ids])
    probs = probs / probs.sum()
    out = []
    for _ in range(n):
        sid = ids[rng.choice(len(ids), p=probs)]
        fit = post.fits[sid]
        g = rng.choice(len(fit.grid), p=np.exp(fit.log_post_grid) / np.exp(fit.log_post_grid).sum())
        out.append((sid, fit.grid[g]))
    return out


@dataclass
class TreatmentDecision:
    status: str                     # select_stop | select_continue | equivalent | abstain_split | abstain_expand_list | not_applicable
    chosen: str | None
    expected_days_to_normal: dict[str, float]
    p_stop_better: float
    mean_benefit_days: float
    benefit_by_story: dict[str, float]
    cost_of_stopping_days: float
    reason_cn: str
    n_draws: int = 0


def decide_treatment(stories: dict[str, Story], labs: dict[str, LabSpec], patient: Patient, post: PosteriorResult, horizon_days: float = 60.0, cost_of_stopping_days: float = 0.0, n_draws: int = 200, rng: np.random.Generator | None = None, normal_mult: float = 2.0) -> TreatmentDecision:
    rng = rng or np.random.default_rng(1)
    now = patient.now()
    active = [e for e in patient.exposures if e.stop_day is None or e.stop_day > now]
    if not active:
        return TreatmentDecision("not_applicable", None, {}, float("nan"), 0.0, {}, cost_of_stopping_days, "当前没有在用的可疑药物，停药这个动作不适用", 0)
    stop = Policy("stop_now", (Action(STOP_DRUG, now),))
    cont = NO_POLICY
    draws = _sample_joint(post, n_draws, rng)
    days = {"stop_now": [], "natural": []}
    benefit = []
    by_story: dict[str, list[float]] = {}
    for sid, free in draws:
        story = stories[sid]
        seed = int(rng.integers(0, 2**31 - 1))
        r_stop = rollout(story, labs, patient, free, stop, now, horizon_days, np.random.default_rng(seed))
        r_cont = rollout(story, labs, patient, free, cont, now, horizon_days, np.random.default_rng(seed))
        d_stop = r_stop.days_until_alt_below(normal_mult, now)
        d_cont = r_cont.days_until_alt_below(normal_mult, now)
        days["stop_now"].append(d_stop)
        days["natural"].append(d_cont)
        b = d_cont - d_stop
        benefit.append(b)
        by_story.setdefault(sid, []).append(b)
    benefit_arr = np.array(benefit)
    mean_b = float(benefit_arr.mean())
    p_better = float(np.mean(benefit_arr - cost_of_stopping_days > 0.5))
    p_same = float(np.mean(np.abs(benefit_arr) < 0.5))
    exp_days = {k: float(np.mean(v)) for k, v in days.items()}
    bbs = {k: float(np.mean(v)) for k, v in by_story.items()}
    if post.verdict == "expand_list":
        return TreatmentDecision("abstain_expand_list", None, exp_days, p_better, mean_b, bbs, cost_of_stopping_days, "名单里的故事都解释不了数据；在扩名单之前不对治疗下结论（下面的数字只是名单内的假设推演）", n_draws)
    if p_same >= 0.8:
        return TreatmentDecision("equivalent", None, exp_days, p_better, mean_b, bbs, cost_of_stopping_days, "在当前后验下停药与否对 ALT 恢复几乎没有差别", n_draws)
    if mean_b - cost_of_stopping_days > 0 and p_better >= 0.8:
        return TreatmentDecision("select_stop", STOP_DRUG, exp_days, p_better, mean_b, bbs, cost_of_stopping_days, f"停药平均提前 {mean_b:.1f} 天恢复，{p_better:.0%} 的后验样本里收益超过代价", n_draws)
    if mean_b - cost_of_stopping_days < 0 and (1 - p_better) >= 0.8:
        return TreatmentDecision("select_continue", "continue", exp_days, p_better, mean_b, bbs, cost_of_stopping_days, "停药的预期收益抵不过声明的代价", n_draws)
    signs = {k: (v > 0.5) for k, v in bbs.items()}
    if len(set(signs.values())) > 1:
        return TreatmentDecision("abstain_split", None, exp_days, p_better, mean_b, bbs, cost_of_stopping_days, "停不停药的答案取决于到底是哪个故事，而后验还没分清；先做能区分故事的检查", n_draws)
    return TreatmentDecision("abstain_split", None, exp_days, p_better, mean_b, bbs, cost_of_stopping_days, "收益与代价接近，且不稳健", n_draws)


@dataclass
class TestValue:
    check_id: str
    entropy_now: float
    expected_entropy_after: float
    voi_nats: float
    detail_cn: str = ""


def _entropy(post: dict[str, float]) -> float:
    return float(-sum(p * math.log(p) for p in post.values() if p > 0))


def rank_next_tests(stories: dict[str, Story], labs: dict[str, LabSpec], patient: Patient, post: PosteriorResult, n_pred: int = 48, rng: np.random.Generator | None = None, checks: tuple[str, ...] = (ULTRASOUND, "repeat_alt", "repeat_alp", "repeat_bili", "repeat_all")) -> list[TestValue]:
    rng = rng or np.random.default_rng(2)
    now = patient.now()
    H0 = post.entropy()
    out: list[TestValue] = []
    for check in checks:
        if check == ULTRASOUND:
            if any(c.check_id == ULTRASOUND for c in patient.checks):
                continue
            p_pos = sum(post.story_post[s] * stories[s].check_likelihoods[ULTRASOUND].mid() for s in stories)
            H_after = 0.0
            for res, pr in ((True, p_pos), (False, 1 - p_pos)):
                if pr <= 0:
                    continue
                upd = update_with(stories, labs, patient, extra_checks=(CheckResult(ULTRASOUND, now, res),))
                H_after += pr * upd.entropy()
            out.append(TestValue(check, H0, H_after, H0 - H_after, f"阳性概率 {p_pos:.2f}"))
            continue
        if check.startswith("repeat_"):
            which = ("alt", "alp", "bili") if check == "repeat_all" else (check[len("repeat_") :],)
            day = now + 1.0
            draws = _sample_joint(post, n_pred, rng)
            Hs = []
            for sid, free in draws:
                story = stories[sid]
                extra = []
                for lab in which:
                    z = float(predict(story, labs, patient, free, lab, np.array([day]))[0])
                    sigma = total_sigma(story, labs, lab)
                    val = labs[lab].uln * math.exp(z + sigma * rng.standard_normal())
                    extra.append(Observation(lab, day, val))
                upd = update_with(stories, labs, patient, extra_obs=tuple(extra))
                Hs.append(upd.entropy())
            H_after = float(np.mean(Hs))
            out.append(TestValue(check, H0, H_after, H0 - H_after, f"明天复查 {'+'.join(which)}"))
    out.sort(key=lambda tv: -tv.voi_nats)
    return out
