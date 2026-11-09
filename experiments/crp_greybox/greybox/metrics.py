"""评价。

主指标：每个病例从第 3 个 CRP 点起（前两个只用来推病人旋钮 z），每点算"预测与实测的自然对数之差的绝对值"，
先在病例内平均，再在病例之间平均（每个病例同样的分量，点多的病例不多占）。低于 LOG_FLOOR_MG_L 的值
（预测或实测）按 LOG_FLOOR_MG_L 算。
区间：按病例 bootstrap（有放回地重抽病例，重算平均），取 2.5% 与 97.5% 分位。两臂比较用成对 bootstrap
（同一次重抽的病例集合上算两臂之差），区间跨 0 = 分不出。

次要指标（两组二选一后验：SLE 活動期 / active SLE vs SLE＋細菌感染 / SLE with bacterial infection；
ウイルス / viral vs 細菌 / bacterial）第一批只留接口与说明，不实现。
"""
from __future__ import annotations

import numpy as np

from .patient_knobs import N_FIT_POINTS

SCORE_FROM_INDEX = N_FIT_POINTS  # 0 起算：第 3 个点
LOG_FLOOR_MG_L = 0.1
N_BOOT = 2000
BOOT_SEED = 20261109


def case_abs_log_error(pred_mg_l, obs_mg_l) -> float:
    """一个病例：从第 3 个点起每点 |ln 预测 − ln 实测| 的平均。pred、obs 是整条序列（含前两个点）。"""
    p = np.asarray(pred_mg_l, dtype=float)
    o = np.asarray(obs_mg_l, dtype=float)
    if p.shape != o.shape or p.ndim != 1:
        raise ValueError("pred and obs must be 1-D of the same length")
    if len(o) <= SCORE_FROM_INDEX:
        raise ValueError(f"case has {len(o)} points; need > {SCORE_FROM_INDEX} to score")
    if np.any(~np.isfinite(p)) or np.any(p < 0):
        raise ValueError("predictions must be finite and >= 0")
    lp = np.log(np.maximum(p[SCORE_FROM_INDEX:], LOG_FLOOR_MG_L))
    lo = np.log(np.maximum(o[SCORE_FROM_INDEX:], LOG_FLOOR_MG_L))
    return float(np.mean(np.abs(lp - lo)))


def main_metric(case_errors) -> float:
    e = np.asarray(case_errors, dtype=float)
    if e.ndim != 1 or len(e) == 0:
        raise ValueError("need a non-empty 1-D list of per-case errors")
    return float(np.mean(e))


def bootstrap_ci(case_errors, n_boot: int = N_BOOT, seed: int = BOOT_SEED):
    """返回 (平均, 2.5% 分位, 97.5% 分位)。"""
    e = np.asarray(case_errors, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(e), size=(n_boot, len(e)))
    means = e[idx].mean(axis=1)
    return main_metric(e), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def paired_bootstrap_diff(errors_a, errors_b, n_boot: int = N_BOOT, seed: int = BOOT_SEED):
    """同一批病例上两臂之差（A − B）的平均与 95% 区间。负 = A 误差小。"""
    a = np.asarray(errors_a, dtype=float)
    b = np.asarray(errors_b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired comparison needs the same cases in the same order")
    return bootstrap_ci(a - b, n_boot, seed)


def binary_posterior(*_args, **_kwargs):
    """次要指标接口（第一批不实现）。

    打算的做法：只给 CRP 序列和已知的 トシリズマブ / tocilizumab、肝病，对一对候选诊断
    （如 sle_active_no_infection vs sle_with_bacterial_infection）各自推 z、算全序列的似然，
    两者先验各半，得后验；报正确率与对数损失。
    """
    raise NotImplementedError("secondary binary posterior is not implemented in batch 1")
