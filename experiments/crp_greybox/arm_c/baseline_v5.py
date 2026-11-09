"""C 臂基线：v5 现行的 serum_crp 表示（只读 distillations/v5_*.json 里的数据，不导入、不改任何 v5 代码）。

曲线照抄 v5_joint_sde_case_test.py:4575-4601 的 sample_mu_and_baseline：五个区间里各均匀抽一个数，
起病当天在基线 → 直线涨到峰 → 平台 → 按半衰期（天）向基线指数回落。v5 运行时不读 trajectory_modifications，
所以这里也不加药物、不加肝病（这正是 v5 的样子）。

个体化：v5 自己的区间当先验，抽 N_SAMPLES 条折线，按病人前两个 CRP 点给每条加权（宽度与 A、B 臂推 z 用的
FIT_LOG_SIGMA 相同），每个时刻取加权中位数当预测。附带读数：所有区间取中点、不加权的那一条。

两个病的叠加（sle_with_bacterial_infection）按 v5 规则（v5_joint_sde_case_test.py:10486-10495）：
各病相对健康背景的偏移在 log10 空间里相加（方向相同时）；健康背景取 v5 健康范围 0.2–5.0 mg/L 的几何中点。
第一批只搭接口，不在病例上跑。
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
V5_DIR = os.path.join(REPO_ROOT, "distillations")

N_SAMPLES = 4000
SEED = 20261109
FIT_LOG_SIGMA = 0.3  # 与 greybox/patient_knobs.FIT_LOG_SIGMA 相同
LOG_FLOOR_MG_L = 0.1
HEALTHY_BACKGROUND_MG_L = math.sqrt(0.2 * 5.0)
RANGE_KEYS = ("baseline_range", "peak_day_range", "peak_value_range", "plateau_duration_days", "decline_half_life_days")

# 诊断键 → v5 文件（见 README.md 第 1 节的表）。influenza_covid19 按 diagnosis.name_en 选。
V5_FILES = {
    "bacterial_pneumonia": ("v5_D-PNEUMOCOCCAL-PNEUMONIA.json",),
    "acute_pyelonephritis": ("v5_D-PYELONEPHRITIS.json",),
    "influenza": ("v5_D-INFLUENZA.json",),
    "covid19": ("v5_D-COVID19-ACUTE.json",),
    "sle_active_no_infection": ("v5_D-SLE-FLARE.json",),
    "adult_onset_still": ("v5_D137.json",),
    "sle_with_bacterial_infection": ("v5_D-SLE-FLARE.json", "v5_D-PNEUMOCOCCAL-PNEUMONIA.json"),
}


def v5_key(diagnosis_key: str, name_en: str) -> str:
    if diagnosis_key == "influenza_covid19":
        low = name_en.lower()
        return "covid19" if ("covid" in low or "sars-cov-2" in low) else "influenza"
    if diagnosis_key not in V5_FILES:
        raise KeyError(f"no v5 entry for {diagnosis_key!r}")
    return diagnosis_key


def load_v5_crp_entry(file_name: str) -> dict:
    with open(os.path.join(V5_DIR, file_name), encoding="utf-8") as fh:
        j = json.load(fh)
    hits = [a for a in j["axes"] if a.get("axis_id") == "serum_crp"]
    if len(hits) != 1:
        raise ValueError(f"{file_name}: expected one serum_crp axis, found {len(hits)}")
    entry = hits[0]
    for k in RANGE_KEYS:
        r = entry.get(k)
        if not (isinstance(r, list) and len(r) == 2):
            raise ValueError(f"{file_name}: serum_crp.{k} missing or not a 2-number range")
    return entry


def curve(params: dict, t_days):
    """一条 v5 折线。params 每个键是一个数（已抽好）。返回 mg/L。"""
    t = np.asarray(t_days, dtype=float)
    base, peak_day, peak, plateau, hl = (params[k] for k in RANGE_KEYS)
    peak_day = max(peak_day, 1e-6)
    end = peak_day + max(plateau, 0.0)
    rise = base + (peak - base) * (t / peak_day)
    fall = base + (peak - base) * 0.5 ** ((t - end) / max(hl, 1e-6))
    mu = np.where(t <= 0, base, np.where(t < peak_day, rise, np.where(t < end, peak, fall)))
    return np.asarray(mu)


def _sample(entry: dict, rng, n: int) -> dict:
    return {k: rng.uniform(entry[k][0], entry[k][1], size=n) for k in RANGE_KEYS}


def _midpoints(entry: dict) -> dict:
    return {k: 0.5 * (entry[k][0] + entry[k][1]) for k in RANGE_KEYS}


def _combine(curves_mg_l):
    """v5 叠加规则（同方向）：log10 偏移相加。"""
    z_bg = math.log10(HEALTHY_BACKGROUND_MG_L)
    z = z_bg + sum(np.log10(np.maximum(c, 1e-12)) - z_bg for c in curves_mg_l)
    return 10.0 ** z


def _weighted_median(values, weights):
    order = np.argsort(values)
    cw = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cw, 0.5 * cw[-1])])


def predict(diagnosis_key: str, name_en: str, times_h, values_mg_l, n_fit: int = 2):
    """返回 (加权中位数预测, 区间中点折线)，都是 mg/L、与 times_h 等长。"""
    entries = [load_v5_crp_entry(f) for f in V5_FILES[v5_key(diagnosis_key, name_en)]]
    t_days = np.asarray(times_h, dtype=float) / 24.0
    rng = np.random.default_rng(SEED)
    samples = [_sample(e, rng, N_SAMPLES) for e in entries]
    per_sample = np.stack([
        _combine([curve({k: s[k][i] for k in RANGE_KEYS}, t_days) for s in samples]) for i in range(N_SAMPLES)
    ])  # (N, n_times)
    obs = np.log(np.maximum(np.asarray(values_mg_l, dtype=float)[:n_fit], LOG_FLOOR_MG_L))
    pred_fit = np.log(np.maximum(per_sample[:, :n_fit], LOG_FLOOR_MG_L))
    logw = -0.5 * np.sum(((pred_fit - obs) / FIT_LOG_SIGMA) ** 2, axis=1)
    w = np.exp(logw - logw.max())
    conditioned = np.array([_weighted_median(per_sample[:, j], w) for j in range(len(t_days))])
    mid = _combine([curve(_midpoints(e), t_days) for e in entries])
    return conditioned, np.asarray(mid)
