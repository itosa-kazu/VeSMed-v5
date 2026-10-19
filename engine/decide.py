"""决策：在同一个后验上做两件事——
1. 停药还是继续：从后验抽（故事，空格），每个样本在两种"假如"下往前跑，配对比较。
2. 下一项查什么：每个候选项，算"查完之后故事后验平均能收紧多少"。

选动作的规则：只有当结论不依赖于"到底是哪个故事"、或者差距稳健时才选；否则带类型地弃权。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from vocab.vocab import Vocab

from .generator import NO_POLICY, curves, rollout, total_sigma_story
from .posterior import P_CLAMP, PosteriorResult, update_with
from .schema import KNOWN_ACTIONS, STOP_DRUG, Action, Observation, Patient, Policy, Story


def _sample_joint(post: PosteriorResult, n: int, rng: np.random.Generator) -> list[tuple[str, dict[str, float]]]:
    ids = list(post.story_post)
    probs = np.array([post.story_post[s] for s in ids])
    probs = probs / probs.sum()
    out = []
    for _ in range(n):
        sid = ids[rng.choice(len(ids), p=probs)]
        fit = post.fits[sid]
        w = np.exp(fit.log_post_grid)
        g = rng.choice(len(fit.grid), p=w / w.sum())
        out.append((sid, fit.grid[g]))
    return out


@dataclass
class TreatmentDecision:
    status: str  # select_stop | select_continue | equivalent | abstain_split | abstain_expand_list | not_applicable
    chosen: str | None
    expected_days_to_normal: dict[str, float]
    p_stop_better: float
    mean_benefit_days: float
    benefit_by_story: dict[str, float]
    cost_of_stopping_days: float
    reason_cn: str
    outcome_item: str = ""
    n_draws: int = 0
    action_id: str = STOP_DRUG


def decide_treatment(stories: dict[str, Story], vocab: Vocab, patient: Patient, post: PosteriorResult, outcome_item: str = "serum_alt", normal_value: float | None = None, horizon_days: float = 60.0, cost_of_stopping_days: float = 0.0, n_draws: int = 200, rng: np.random.Generator | None = None, action_id: str = STOP_DRUG) -> TreatmentDecision:
    """"现在做动作 action_id" 与 "不做" 的配对比较。动作只对把它列为 relieving_action 的故事起作用；
    对其他故事两条路一样，所以后验里那部分会自然拉低收益——这就是"答案取决于是哪个故事"的来源。"""
    rng = rng or np.random.default_rng(1)
    now = patient.now()
    it = vocab.items[outcome_item]
    if action_id not in KNOWN_ACTIONS:
        raise KeyError(f"unknown action {action_id!r}; known: {sorted(KNOWN_ACTIONS)}")
    if normal_value is None:
        normal_value = 2.0 * float(it.uln) if it.uln else float(it.healthy_range[1])
    base0 = dict(expected_days_to_normal={}, p_stop_better=float("nan"), mean_benefit_days=0.0, benefit_by_story={}, cost_of_stopping_days=cost_of_stopping_days, outcome_item=outcome_item, n_draws=0, action_id=action_id)
    if action_id == STOP_DRUG:
        active = [e for e in patient.exposures if e.stop_day is None or e.stop_day > now]
        if not active:
            return TreatmentDecision("not_applicable", None, reason_cn="当前没有在用的可疑药物，停药这个动作不适用", **base0)
    elif any(a.action_id == action_id for a in patient.actions):
        return TreatmentDecision("not_applicable", None, reason_cn=f"动作 {action_id} 已经做过", **base0)
    elif not any(action_id in s.relieving_actions for s in stories.values()):
        return TreatmentDecision("not_applicable", None, reason_cn=f"名单里没有故事把 {action_id} 列为解除动作", **base0)
    stop = Policy("stop_now", (Action(action_id, now),))
    draws = _sample_joint(post, n_draws, rng)
    days = {"stop_now": [], "natural": []}
    benefit = []
    by_story: dict[str, list[float]] = {}
    for sid, free in draws:
        story = stories[sid]
        seed = int(rng.integers(0, 2**31 - 1))
        r_stop = rollout(story, vocab, patient, free, stop, now, horizon_days, np.random.default_rng(seed), (outcome_item,))
        r_cont = rollout(story, vocab, patient, free, NO_POLICY, now, horizon_days, np.random.default_rng(seed), (outcome_item,))
        d_stop = r_stop.days_until_below(vocab, outcome_item, normal_value, now)
        d_cont = r_cont.days_until_below(vocab, outcome_item, normal_value, now)
        days["stop_now"].append(d_stop)
        days["natural"].append(d_cont)
        b = d_cont - d_stop
        benefit.append(b)
        by_story.setdefault(sid, []).append(b)
    arr = np.array(benefit)
    mean_b = float(arr.mean())
    p_better = float(np.mean(arr - cost_of_stopping_days > 0.5))
    p_same = float(np.mean(np.abs(arr) < 0.5))
    exp_days = {k: float(np.mean(v)) for k, v in days.items()}
    bbs = {k: float(np.mean(v)) for k, v in by_story.items()}
    base = dict(expected_days_to_normal=exp_days, p_stop_better=p_better, mean_benefit_days=mean_b, benefit_by_story=bbs, cost_of_stopping_days=cost_of_stopping_days, outcome_item=outcome_item, n_draws=n_draws, action_id=action_id)
    verb = "停药" if action_id == STOP_DRUG else f"做 {action_id}"
    if post.verdict == "expand_list":
        return TreatmentDecision("abstain_expand_list", None, reason_cn="名单里的故事都解释不了数据；在扩名单之前不对治疗下结论（数字只是名单内的假设推演）", **base)
    if p_same >= 0.8:
        return TreatmentDecision("equivalent", None, reason_cn=f"在当前后验下{verb}与否对 {outcome_item} 恢复几乎没有差别", **base)
    if mean_b - cost_of_stopping_days > 0 and p_better >= 0.8:
        return TreatmentDecision("select_stop", action_id, reason_cn=f"{verb}平均提前 {mean_b:.1f} 天恢复，{p_better:.0%} 的后验样本里收益超过代价", **base)
    if mean_b - cost_of_stopping_days < 0 and (1 - p_better) >= 0.8:
        return TreatmentDecision("select_continue", "continue", reason_cn=f"{verb}的预期收益抵不过声明的代价", **base)
    signs = {k: (v > 0.5) for k, v in bbs.items()}
    if len(set(signs.values())) > 1:
        return TreatmentDecision("abstain_split", None, reason_cn=f"{verb}不{verb[0]}的答案取决于到底是哪个故事，而后验还没分清；先做能区分故事的检查", **base)
    return TreatmentDecision("abstain_split", None, reason_cn="收益与代价接近，且不稳健", **base)


# ---------------------------------------------------------------- 下一项查什么


@dataclass
class TestValue:
    test_id: str
    entropy_now: float
    expected_entropy_after: float
    voi_nats: float
    detail_cn: str = ""


def _entropy(post: dict[str, float]) -> float:
    return float(-sum(p * math.log(p) for p in post.values() if p > 0))


def candidate_tests(stories: dict[str, Story], vocab: Vocab, patient: Patient, post: PosteriorResult, max_new: int = 10) -> list[str]:
    """候选 = 已观察过的 continuous 项的复查 + 没观察过、故事之间预测分歧最大的前 max_new 项。"""
    observed = patient.items_observed()
    day = np.array([patient.now() + 1.0])
    ids = list(stories)
    weights = np.array([post.story_post[s] for s in ids])
    scores: dict[str, float] = {}
    for item_id, it in vocab.items.items():
        if item_id in observed:
            continue
        preds = []
        for sid in ids:
            fit = post.fits[sid]
            c = curves(stories[sid], vocab, patient, fit.map_free, t1=patient.now() + 2.0)
            if it.kind == "binary":
                preds.append(float(np.clip(c.at_p(item_id, day)[0], *P_CLAMP)))
            else:
                preds.append(float(c.at_z(item_id, day)[0]) / total_sigma_story(it, stories[sid].readout(item_id)))
        preds = np.array(preds)
        if np.allclose(preds, preds[0]):
            continue
        m = float(np.sum(weights * preds))
        scores[item_id] = float(np.sqrt(np.sum(weights * (preds - m) ** 2)))
    new = sorted(scores, key=lambda k: -scores[k])[:max_new]
    repeats = [f"repeat:{i}" for i in sorted(observed) if vocab.items[i].kind != "binary"]
    return new + repeats


def rank_next_tests(stories: dict[str, Story], vocab: Vocab, patient: Patient, post: PosteriorResult, tests: list[str] | None = None, n_pred: int = 48, rng: np.random.Generator | None = None) -> list[TestValue]:
    rng = rng or np.random.default_rng(2)
    now = patient.now()
    H0 = post.entropy()
    tests = tests if tests is not None else candidate_tests(stories, vocab, patient, post)
    out: list[TestValue] = []
    for test in tests:
        item_id = test[len("repeat:") :] if test.startswith("repeat:") else test
        it = vocab.items[item_id]
        day = now + 1.0 if test.startswith("repeat:") else now
        if it.kind == "binary" and not test.startswith("repeat:"):
            p_pos = 0.0
            for sid, s in stories.items():
                c = curves(s, vocab, patient, post.fits[sid].map_free, t1=now + 2.0)
                p_pos += post.story_post[sid] * float(np.clip(c.at_p(item_id, np.array([day]))[0], *P_CLAMP))
            H_after = 0.0
            for res, pr in ((1.0, p_pos), (0.0, 1 - p_pos)):
                if pr <= 0:
                    continue
                upd = update_with(stories, vocab, patient, extra_obs=(Observation(item_id, day, res),))
                H_after += pr * upd.entropy()
            out.append(TestValue(test, H0, H_after, H0 - H_after, f"{it.name_ja} 阳性概率 {p_pos:.2f}"))
            continue
        draws = _sample_joint(post, n_pred, rng)
        Hs = []
        for sid, free in draws:
            s = stories[sid]
            c = curves(s, vocab, patient, free, t1=day + 1.0)
            if it.kind == "binary":
                pp = float(np.clip(c.at_p(item_id, np.array([day]))[0], *P_CLAMP))
                val = float(rng.random() < pp)
            else:
                z = float(c.at_z(item_id, np.array([day]))[0]) + total_sigma_story(it, s.readout(item_id)) * rng.standard_normal()
                val = math.exp(z) if it.log_scale else z
            upd = update_with(stories, vocab, patient, extra_obs=(Observation(item_id, day, val),))
            Hs.append(upd.entropy())
        H_after = float(np.mean(Hs))
        label = f"明天复查 {it.name_ja}" if test.startswith("repeat:") else f"查 {it.name_ja}"
        out.append(TestValue(test, H0, H_after, H0 - H_after, label))
    out.sort(key=lambda tv: -tv.voi_nats)
    return out
