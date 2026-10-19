"""生成器：给定（故事，病人时间线，空格取值，假如策略），算出词表上任一项随时间的期望曲线；
需要时再加噪声往前跑。诊断（posterior.py）和治疗（decide.py）都只调用这里。

曲线定义（和肝病小样一致，推广到全部词表项）：
- 驱动力 a(t) ∈ {0,1} 由 driver 和病人时间线决定
- 每项指标按一阶跟随 + 半衰期回落响应驱动力，得到 r(t) ∈ [0,1]
- continuous：z(t) = 健康中点 + severity × r(t) × (峰值 − 健康中点)，在打分空间（对数项取 log）
- binary：p(t) = 健康患病率 + (p_present − 健康患病率) × r(t)
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from vocab.vocab import Item, Vocab

from .schema import Action, Exposure, Observation, Patient, Policy, Readout, Story, NO_POLICY, STOP_DRUG

import os

DT = 0.25
# 峰值范围宽度折成偏移尺度的除数：4 = 把范围当 95% 区间；2 = 当作约 70% 区间（LLM 给的"典型范围"更接近后者）。
RANGE_DIV = float(os.environ.get("VESMED_RANGE_DIV", "4"))
MODEL_SIGMA_FLOOR_LOG = 0.2 * (4.0 / RANGE_DIV)
OBS_SIGMA_LOG = float(os.environ.get("VESMED_OBS_SIGMA_LOG", "0.12"))
OBS_SIGMA_LIN_FRAC = 0.25  # 线性项测量噪声 = 健康尺度的这个倍数
DEV_FRAC = float(os.environ.get("VESMED_DEV_FRAC", "0.5"))  # 形状偏离尺度 = 持久偏移尺度 × 这个倍数


# ---------------------------------------------------------------- 空格


def free_grid(story: Story) -> list[dict[str, float]]:
    """空格：起病时间、恢复速度、幅度；自限型故事再加"自限持续期"（否则它固定取中点，范围给宽了也接不住真实病人）。"""
    names = [story.onset_name(), "recovery_half_life_days", "severity"]
    grids = [story.onset_grid(), story.recovery_grid(), story.severity_grid]
    if story.driver == "self_limited":
        names.append("plateau_days")
        grids.append(story.plateau_grid())
    return [dict(zip(names, combo)) for combo in itertools.product(*grids)]


# ---------------------------------------------------------------- 时间线


def apply_policy(patient: Patient, policy: Policy) -> Patient:
    if not policy.actions:
        return patient
    exposures = list(patient.exposures)
    actions = list(patient.actions)
    for act in policy.actions:
        actions.append(act)
        if act.action_id == STOP_DRUG:
            exposures = [
                Exposure(e.drug, e.start_day, act.day if (e.stop_day is None or e.stop_day > act.day) else e.stop_day, e.source_text)
                for e in exposures
            ]
    return Patient(patient.case_id, patient.observations, tuple(exposures), tuple(actions), patient.now_day, patient.unmapped)


def _relief_days(story: Story, patient: Patient) -> list[float]:
    return sorted(a.day for a in patient.actions if a.action_id in story.relieving_actions)


def _relief_day(story: Story, patient: Patient) -> float | None:
    days = _relief_days(story, patient)
    return days[0] if days else None


def _drive(story: Story, patient: Patient, free: dict[str, float], t: np.ndarray) -> np.ndarray:
    a = np.zeros_like(t)
    if story.driver == "exposure":
        lag = free["onset_lag_days"]
        carry = story.carryover()
        for e in patient.exposures:
            start = e.start_day + lag
            stop = math.inf if e.stop_day is None else e.stop_day + carry
            a[(t >= start) & (t < stop)] = 1.0
        relief = _relief_day(story, patient)
        if relief is not None:
            a[t >= relief + carry] = 0.0
    elif story.driver == "persistent_lesion":
        onset = free["onset_day"]
        reliefs = _relief_days(story, patient)
        if not reliefs:
            a[t >= onset] = 1.0
        else:
            # 第一次解除之前病灶在；之后每一次重复的解除动作说明病灶在上一次解除后复发了——
            # 复发时间不可知，取两次动作的中点（记录在案的假设，不是从病例学来的参数）。
            a[(t >= onset) & (t < reliefs[0])] = 1.0
            for prev, nxt in zip(reliefs[:-1], reliefs[1:]):
                a[(t >= 0.5 * (prev + nxt)) & (t < nxt)] = 1.0
    elif story.driver == "self_limited":
        onset = free["onset_day"]
        plateau = free.get("plateau_days", story.plateau())
        a[(t >= onset) & (t < onset + plateau)] = 1.0
    # 只压一部分的动作（抗菌薬 on 胆管炎、マクロライド on 非定型肺炎）：动作之后驱动力乘以剩余比例
    for act in patient.actions:
        f = story.partial_factor(act.action_id)
        if f is not None:
            a[t >= act.day] *= f
    return a


def _response(a: np.ndarray, rise_days: float, decay_hl: float, adapt_hl: float | None) -> np.ndarray:
    n = len(a)
    r = np.zeros(n)
    cur = 0.0
    since_on = -1.0
    decay_factor = 0.5 ** (DT / max(decay_hl, 1e-6))
    for k in range(n):
        if a[k] > 0:
            since_on = 0.0 if since_on < 0 else since_on + DT
            eff = a[k] * (0.5 ** (since_on / adapt_hl) if adapt_hl else 1.0)
        else:
            since_on = -1.0
            eff = 0.0
        if eff > cur:
            cur += (eff - cur) * min(1.0, DT / max(rise_days, DT))
        else:
            cur = eff + (cur - eff) * decay_factor
        r[k] = cur
    return r


# ---------------------------------------------------------------- 噪声尺度


def healthy_mu(item: Item) -> float:
    """健康中点（打分空间）。binary 项返回健康患病率。"""
    if item.kind == "binary":
        return float(item.healthy_prevalence)
    return item.healthy_mid_log()


def healthy_sigma(item: Item) -> float:
    return item.healthy_sigma()


def obs_sigma(item: Item) -> float:
    if item.log_scale:
        return OBS_SIGMA_LOG
    return OBS_SIGMA_LIN_FRAC * item.healthy_sigma()


def model_sigma(item: Item, ro: Readout | None) -> float:
    """模型噪声：峰值范围宽度的 1/4，不低于下限；'none' 用健康尺度。"""
    if ro is None or ro.effect in ("none", "present"):
        return item.healthy_sigma()
    lo, hi = ro.peak_value_range.low, ro.peak_value_range.high
    if item.log_scale:
        width = item.transform(hi) - item.transform(lo)
        return max(MODEL_SIGMA_FLOOR_LOG, width / RANGE_DIV)
    return max(item.healthy_sigma() * 0.5, (hi - lo) / RANGE_DIV)


def total_sigma_story(item: Item, ro: Readout | None) -> float:
    return math.hypot(obs_sigma(item), model_sigma(item, ro))


def total_sigma_healthy(item: Item) -> float:
    return math.hypot(obs_sigma(item), item.healthy_sigma())


# ---------------------------------------------------------------- 曲线


@dataclass
class Curves:
    story: Story
    vocab: Vocab
    t: np.ndarray
    drive: np.ndarray
    sev: float
    hl: float
    _cache: dict

    def activity(self, item: str) -> np.ndarray:
        """这项指标的响应 r(t) ∈ [0,1]（含该项自己的延迟/上升/回落/适应）。'none' 项恒 0。"""
        if item in self._cache:
            return self._cache[item]
        ro = self.story.readout(item)
        if ro is None or ro.effect == "none":
            r = np.zeros_like(self.t)
        else:
            shift = int(round(ro.lag_days.mid(log=False) / DT))
            a = np.concatenate([np.zeros(shift), self.drive[: len(self.drive) - shift]]) if shift > 0 else self.drive
            adapt = ro.adapt_half_life_days.mid() if ro.adapt_half_life_days else None
            r = _response(a, self.story.rise_days.mid() * ro.rise_scale, self.hl * ro.decay_scale, adapt)
        self._cache[item] = r
        return r

    def z(self, item: str) -> np.ndarray:
        """continuous 项在打分空间的期望曲线。"""
        it = self.vocab.items[item]
        ro = self.story.readout(item)
        b = healthy_mu(it)
        if ro is None or ro.effect in ("none", "present"):
            return np.full_like(self.t, b)
        pk = it.transform(ro.peak_value_range.mid(log=it.log_scale))
        return b + self.sev * self.activity(item) * (pk - b)

    def p(self, item: str) -> np.ndarray:
        """binary 项出现概率曲线（未夹紧）。"""
        it = self.vocab.items[item]
        ro = self.story.readout(item)
        prev = float(it.healthy_prevalence)
        if ro is None or ro.effect != "present":
            return np.full_like(self.t, prev)
        return prev + (ro.p_present - prev) * self.activity(item)

    def at_z(self, item: str, days: np.ndarray) -> np.ndarray:
        return np.interp(days, self.t, self.z(item))

    def at_p(self, item: str, days: np.ndarray) -> np.ndarray:
        return np.interp(days, self.t, self.p(item))

    def at_activity(self, item: str, days: np.ndarray) -> np.ndarray:
        return np.interp(days, self.t, self.activity(item))


_CACHE: dict[tuple, Curves] = {}


def _default_t0(story: Story, p: Patient) -> float:
    cands = [-30.0]
    if story.onset_window_days is not None:
        cands.append(story.onset_window_days.low - 1)
    for e in p.exposures:
        cands.append(e.start_day - 1)
    if p.observations:
        cands.append(min(o.day for o in p.observations) - 1)
    return min(cands)


def curves(story: Story, vocab: Vocab, patient: Patient, free: dict[str, float], policy: Policy = NO_POLICY, t0: float | None = None, t1: float | None = None) -> Curves:
    p = apply_policy(patient, policy)
    if t0 is None:
        t0 = _default_t0(story, p)
    if t1 is None:
        t1 = p.now() + 1.0
    t0 = math.floor(t0)
    t1 = math.ceil(t1)
    key = (story.story_id, story.path, tuple(sorted(free.items())), p.timeline_key(), t0, t1)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    t = np.arange(t0, t1 + DT / 2, DT)
    a = _drive(story, p, free, t)
    c = Curves(story, vocab, t, a, float(free.get("severity", 1.0)), float(free["recovery_half_life_days"]), {})
    if len(_CACHE) > 20000:
        _CACHE.clear()
    _CACHE[key] = c
    return c


def clear_cache() -> None:
    _CACHE.clear()


# ---------------------------------------------------------------- 带噪声往前跑


@dataclass(frozen=True)
class Rollout:
    t: np.ndarray
    z: dict[str, np.ndarray]  # continuous 项：打分空间路径

    def days_until_below(self, vocab: Vocab, item: str, value: float, from_day: float, sustain_days: float = 2.0) -> float:
        """从 from_day 起，item 第一次降到 value 以下并维持 sustain_days 的那天（相对 from_day）；没达到返回窗口长度。"""
        thr = vocab.items[item].transform(value)
        mask = self.t >= from_day
        t = self.t[mask]
        x = self.z[item][mask]
        need = int(round(sustain_days / DT))
        below = x < thr
        for k in range(len(t)):
            if below[k] and k + need <= len(t) and np.all(below[k : k + need]):
                return float(t[k] - from_day)
        return float(t[-1] - from_day) if len(t) else 0.0


def rollout(story: Story, vocab: Vocab, patient: Patient, free: dict[str, float], policy: Policy, from_day: float, horizon_days: float, rng: np.random.Generator, items: tuple[str, ...], process_sigma: float = 0.08, revert_rate: float = 0.5) -> Rollout:
    """曲线 + 围绕曲线的均值回归随机游走。同一 rng 状态用于不同策略 = 共同随机数。"""
    c = curves(story, vocab, patient, free, policy, t1=from_day + horizon_days + 1)
    mask = c.t >= from_day - 1e-9
    t = c.t[mask]
    n = len(t)
    eps = rng.standard_normal((len(items), n))
    out: dict[str, np.ndarray] = {}
    for j, item in enumerate(items):
        zc = c.z(item)[mask]
        sig = process_sigma if vocab.items[item].log_scale else process_sigma * vocab.items[item].healthy_sigma() / 0.25
        path = np.empty(n)
        path[0] = zc[0]
        for k in range(1, n):
            path[k] = path[k - 1] + revert_rate * (zc[k] - path[k - 1]) * DT + sig * math.sqrt(DT) * eps[j, k]
        out[item] = path
    return Rollout(t=t, z=out)


def sample_observations(story: Story, vocab: Vocab, patient: Patient, free: dict[str, float], item_days: dict[str, np.ndarray], rng: np.random.Generator, policy: Policy = NO_POLICY, noise_scale: float = 0.5) -> tuple[Observation, ...]:
    """按故事生成带噪声的观察（合成自检用；不是病例）。
    噪声结构和似然一致：每项一个病人级持久偏移（模型噪声）+ 逐日小抖动（测量噪声），都按 noise_scale 缩小。"""
    out: list[Observation] = []
    t1 = max([float(np.max(d)) for d in item_days.values() if len(d)] + [patient.now()]) + 1.0
    c = curves(story, vocab, patient, free, policy, t1=t1)
    for item, days in item_days.items():
        it = vocab.items[item]
        days = np.asarray(days, dtype=float)
        if it.kind == "binary":
            p = np.clip(c.at_p(item, days), 0.0, 1.0)
            for d, pp in zip(days, p):
                out.append(Observation(item, float(d), float(rng.random() < pp)))
        else:
            z = c.at_z(item, days)
            ro = story.readout(item)
            s_off = model_sigma(it, ro)
            off = noise_scale * s_off * rng.standard_normal()
            dt = np.abs(days[:, None] - days[None, :])
            L_dev = np.linalg.cholesky(np.exp(-dt / 5.0) + 1e-9 * np.eye(len(days)))
            dev = noise_scale * DEV_FRAC * s_off * (L_dev @ rng.standard_normal(len(days)))
            jit = noise_scale * obs_sigma(it) * rng.standard_normal(len(days))
            for d, zz, dv, j in zip(days, z, dev, jit):
                v = zz + off + dv + j
                out.append(Observation(item, float(d), float(it.untransform(v)) if it.log_scale else float(v)))
    return tuple(out)
