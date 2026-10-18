"""生成器：给定（故事，病人时间线，空格取值，假如策略），算出三项化验的期望曲线；
需要时再加上噪声往前跑。

诊断和治疗都只调用这里：
- 诊断（posterior.py）拿曲线和观察比
- 治疗（decide.py）拿同一条曲线往前模拟
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from .schema import Action, LabSpec, Patient, Policy, Story

DT = 0.25  # 天
NO_POLICY = Policy("natural", ())


def total_sigma(story: Story, labs: dict[str, LabSpec], lab: str) -> float:
    """观察值与曲线之间允许的总偏差（对数尺度）：测量噪声 ⊕ 模型噪声（由蒸馏范围宽度决定）。"""
    return math.hypot(labs[lab].obs_sigma_log, story.responses[lab].model_sigma_log(story.model_sigma_log))


def free_grid(story: Story) -> list[dict[str, float]]:
    names = story.free_names()
    grids = [fp.grid for fp in story.free_params]
    return [dict(zip(names, combo)) for combo in itertools.product(*grids)]


def apply_policy(patient: Patient, policy: Policy) -> Patient:
    """把"假如"里的动作加到病人时间线上。停药 = 把还没停的暴露在那天截断。"""
    if not policy.actions:
        return patient
    exposures = list(patient.exposures)
    actions = list(patient.actions)
    for act in policy.actions:
        actions.append(act)
        if act.action_id == "stop_suspected_drug":
            exposures = [
                e.__class__(e.drug, e.start_day, act.day if (e.stop_day is None or e.stop_day > act.day) else e.stop_day, e.source_text)
                for e in exposures
            ]
    return Patient(patient.case_id, patient.observations, tuple(exposures), tuple(actions), patient.checks, patient.now_day)


@dataclass(frozen=True)
class Curves:
    t: np.ndarray                 # 时间网格（天）
    z: dict[str, np.ndarray]      # 每项化验 log(值/ULN)
    drive: np.ndarray             # 故事驱动力 0/1

    def at(self, lab: str, days: np.ndarray) -> np.ndarray:
        return np.interp(days, self.t, self.z[lab])


def _relief_day(story: Story, patient: Patient) -> float | None:
    days = [a.day for a in patient.actions if a.action_id in story.relieving_actions]
    return min(days) if days else None


def _drive(story: Story, patient: Patient, free: dict[str, float], t: np.ndarray) -> np.ndarray:
    a = np.zeros_like(t)
    if story.driver == "exposure":
        lag = free["onset_lag_days"]
        # 停药后的惯性：药停了，损伤还会继续几天才开始恢复（人群参数，故事里声明）
        carry = story.population["carryover_after_stop_days"].mid() if "carryover_after_stop_days" in story.population else 0.0
        for e in patient.exposures:
            start = e.start_day + lag
            stop = math.inf if e.stop_day is None else e.stop_day + carry
            a[(t >= start) & (t < stop)] = 1.0
        relief = _relief_day(story, patient)
        if relief is not None:
            a[t >= relief + carry] = 0.0
    elif story.driver == "persistent_lesion":
        onset = free["onset_day"]
        a[t >= onset] = 1.0
        relief = _relief_day(story, patient)
        if relief is not None:
            a[t >= relief] = 0.0
    elif story.driver == "self_limited":
        onset = free["onset_day"]
        plateau = story.population["plateau_days"].mid()
        a[(t >= onset) & (t < onset + plateau)] = 1.0
    return a


def _response(a: np.ndarray, rise_days: float, decay_hl: float, adapt_hl: float | None) -> np.ndarray:
    """一阶跟随：驱动力在时向上追（时间常数 rise_days），驱动力消失后按半衰期回落；
    adapt_hl 设置时，驱动力持续期间有效驱动力也按半衰期消退。"""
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


_CACHE: dict[tuple, Curves] = {}


def curves(story: Story, labs: dict[str, LabSpec], patient: Patient, free: dict[str, float], policy: Policy = NO_POLICY, t0: float | None = None, t1: float | None = None) -> Curves:
    """期望曲线（无噪声）。结果按（故事、空格、时间线、策略、时间范围）缓存——曲线不依赖观察值。"""
    p = apply_policy(patient, policy)
    if t0 is None:
        t0 = _default_t0(story, p)
    if t1 is None:
        t1 = p.now() + 1.0
    t0 = math.floor(t0)
    t1 = math.ceil(t1)
    key = (story.story_id, tuple(sorted(free.items())), p.timeline_key(), t0, t1)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    t = np.arange(t0, t1 + DT / 2, DT)
    a = _drive(story, p, free, t)
    sev = float(free.get("severity", 1.0))
    hl = story.recovery_half_life(free)
    z: dict[str, np.ndarray] = {}
    for lab, resp in story.responses.items():
        spec = labs[lab]
        shift = int(round(resp.lag_days.mid() / DT))
        a_lab = np.concatenate([np.zeros(shift), a[: len(a) - shift]]) if shift > 0 else a
        adapt = resp.adapt_half_life_days.mid() if resp.adapt_half_life_days else None
        r = _response(a_lab, resp.rise_days.mid(), hl * resp.decay_scale.mid(), adapt)
        base = math.log(spec.baseline_mult)
        peak = math.log(resp.peak_mult.mid())
        z[lab] = base + sev * r * (peak - base)
    c = Curves(t=t, z=z, drive=a)
    if len(_CACHE) > 20000:
        _CACHE.clear()
    _CACHE[key] = c
    return c


def _default_t0(story: Story, p: Patient) -> float:
    cands = [-30.0]
    for fp in story.free_params:
        if fp.name == "onset_day":
            cands.append(min(fp.grid) - 1)
    for e in p.exposures:
        cands.append(e.start_day - 1)
    if p.observations:
        cands.append(min(o.day for o in p.observations) - 1)
    return min(cands)


def predict(story: Story, labs: dict[str, LabSpec], patient: Patient, free: dict[str, float], lab: str, days: np.ndarray, policy: Policy = NO_POLICY) -> np.ndarray:
    t1 = max(float(np.max(days)) + 1.0, patient.now() + 1.0) if len(days) else None
    c = curves(story, labs, patient, free, policy, t1=t1)
    return c.at(lab, days)


# ---------------------------------------------------------------- 带噪声往前跑


@dataclass(frozen=True)
class Rollout:
    t: np.ndarray
    x: dict[str, np.ndarray]  # log(值/ULN) 含过程噪声

    def days_until_alt_below(self, mult: float, from_day: float, sustain_days: float = 2.0) -> float:
        """从 from_day 起，ALT 第一次降到 mult×ULN 以下并维持 sustain_days 的那天（相对 from_day）；没达到返回窗口长度。"""
        thr = math.log(mult)
        mask = self.t >= from_day
        t = self.t[mask]
        x = self.x["alt"][mask]
        need = int(round(sustain_days / DT))
        below = x < thr
        for k in range(len(t)):
            if below[k] and np.all(below[k : k + need]) and k + need <= len(t):
                return float(t[k] - from_day)
        return float(t[-1] - from_day) if len(t) else 0.0

    def peak_after(self, lab: str, from_day: float) -> float:
        mask = self.t >= from_day
        return float(np.exp(np.max(self.x[lab][mask]))) if mask.any() else float("nan")


def rollout(story: Story, labs: dict[str, LabSpec], patient: Patient, free: dict[str, float], policy: Policy, from_day: float, horizon_days: float, rng: np.random.Generator, process_sigma: float = 0.08, revert_rate: float = 0.5) -> Rollout:
    """从 from_day 起往前 horizon_days 天：曲线 + 围绕曲线的随机游走（均值回归到曲线）。
    同一个 rng 状态用于不同策略 = 共同随机数（配对比较）。"""
    c = curves(story, labs, patient, free, policy, t1=from_day + horizon_days + 1)
    mask = c.t >= from_day - 1e-9
    t = c.t[mask]
    n = len(t)
    eps = rng.standard_normal((len(story.responses), n))
    x: dict[str, np.ndarray] = {}
    for j, lab in enumerate(story.responses):
        z = c.z[lab][mask]
        path = np.empty(n)
        path[0] = z[0]
        for k in range(1, n):
            path[k] = path[k - 1] + revert_rate * (z[k] - path[k - 1]) * DT + process_sigma * math.sqrt(DT) * eps[j, k]
        x[lab] = path
    return Rollout(t=t, x=x)


def sample_observations(story: Story, labs: dict[str, LabSpec], patient: Patient, free: dict[str, float], lab_days: dict[str, np.ndarray], rng: np.random.Generator, policy: Policy = NO_POLICY) -> dict[str, np.ndarray]:
    """按故事生成带测量噪声的观察值（合成自检用；不是病例）。返回 lab -> 原单位数值。"""
    out = {}
    for lab, days in lab_days.items():
        spec = labs[lab]
        z = predict(story, labs, patient, free, lab, np.asarray(days, dtype=float), policy)
        # 合成数据的噪声取模型允许偏差的一半：机器对自己生成的数据应当有把握
        sigma = 0.5 * total_sigma(story, labs, lab)
        out[lab] = spec.uln * np.exp(z + sigma * rng.standard_normal(len(days)))
    return out
