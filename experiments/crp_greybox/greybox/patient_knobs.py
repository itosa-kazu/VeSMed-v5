"""病人旋钮 z：每个病人 1 到 2 个数，先验标准正态，事先不填。

评估时只用这个病人自己的前 N_FIT_POINTS 个 CRP 值，在网格上找后验最大的 z（网格最大后验）。
"对得上"的度量：对数 CRP 的差，按 FIT_LOG_SIGMA 的宽度算正态。FIT_LOG_SIGMA 是设计取值
（测量误差加模型误差的总宽度），不是文献数；三个臂共用同一个值。
旋钮个数由肝脏盒的 n_patient_knobs 决定；z 怎么作用由肝脏盒自己说明（boxes.py）。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import forward
from .boxes import BoxSet

N_FIT_POINTS = 2
Z_GRID = np.linspace(-3.0, 3.0, 61)
FIT_LOG_SIGMA = 0.3
LOG_FLOOR_MG_L = 0.1  # 与 metrics.LOG_FLOOR_MG_L 相同：低于它的值按它算对数


@dataclass
class ZFit:
    z1: float
    z2: float
    log_posterior: float
    grid_log_posterior: np.ndarray  # (len(Z_GRID),) 或 (len(Z_GRID), len(Z_GRID))
    n_points_used: int


def log_posterior(pred_mg_l, obs_mg_l, z1, z2):
    """pred: (..., n)；obs: (n,)；z1、z2 与 pred 前面维度同形。"""
    lp = np.log(np.maximum(pred_mg_l, LOG_FLOOR_MG_L))
    lo = np.log(np.maximum(np.asarray(obs_mg_l, dtype=float), LOG_FLOOR_MG_L))
    ll = -0.5 * np.sum(((lp - lo) / FIT_LOG_SIGMA) ** 2, axis=-1)
    return ll - 0.5 * (np.asarray(z1) ** 2 + np.asarray(z2) ** 2)


def infer_z(boxes: BoxSet, sc: forward.Scenario, fit_times_h, fit_values_mg_l) -> ZFit:
    t = np.asarray(fit_times_h, dtype=float)
    v = np.asarray(fit_values_mg_l, dtype=float)
    if t.shape != v.shape or t.ndim != 1 or not (1 <= len(t) <= N_FIT_POINTS):
        raise ValueError(f"need 1..{N_FIT_POINTS} fit points with matching times and values")
    if boxes.liver.n_patient_knobs == 2:
        z1, z2 = np.meshgrid(Z_GRID, Z_GRID, indexing="ij")
    else:
        z1, z2 = Z_GRID.copy(), np.zeros_like(Z_GRID)
    pred = forward.predict(boxes, sc, t, z1, z2)
    lp = log_posterior(pred, v, z1, z2)
    i = np.unravel_index(int(np.argmax(lp)), lp.shape)
    return ZFit(float(z1[i]), float(z2[i]), float(lp[i]), lp, len(t))
