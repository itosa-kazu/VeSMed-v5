"""浴缸与下水口：血中 CRP 只由"肝脏产量"和"固定速度的清除"决定。

固定代码。清除速度锁死，任何盒子、任何臂都不能改；tests/test_skeleton.py 有一条用例
直接核这几个常数的值。所有"不同病、不同人不一样"的东西只能放在产量那一侧（boxes.py）。

数值做法：把产量在相邻两个时间点之间当成直线，这一段上的方程有精确解，逐段往前推。
步长再大也不会发散，步长只影响"产量画成折线"的近似程度。
"""
from __future__ import annotations

import math

import numpy as np

from .errors import BathtubInputError

# CRP 血浆半衰期（小时）。出处与取舍见 experiments/crp_greybox/FACTS.md 的 U1 条。
HALF_LIFE_H = 19.0
# 清除速度（每小时清掉的比例）= ln2 / 半衰期。
K_PER_H = math.log(2.0) / HALF_LIFE_H

# 健康、无推无刹时的稳态 CRP（mg/L）。设计取值：只要求低于 5 mg/L（U2），取 1.0。
HEALTHY_STEADY_MG_L = 1.0
# 基础产量（mg/L 每小时）：让健康稳态正好落在 HEALTHY_STEADY_MG_L。
BASAL_PRODUCTION_MG_L_PER_H = K_PER_H * HEALTHY_STEADY_MG_L

# 前向的时间步长（小时）。
DT_H = 0.25


def steady_state(production_mg_l_per_h):
    """产量恒定时的稳态浓度（mg/L）。"""
    p = np.asarray(production_mg_l_per_h, dtype=float)
    if not np.all(np.isfinite(p)) or np.any(p < 0):
        raise BathtubInputError("production must be finite and >= 0")
    return p / K_PER_H


def simulate(t_h, production, c0):
    """逐段精确推进。

    t_h: 一维、严格递增的时间点（小时）。
    production: 形状 (..., len(t_h)) 的产量（mg/L 每小时），相邻点之间按直线。
        前面的维度可以用来一次算很多组（如一批 z）。
    c0: t_h[0] 时刻的血中浓度（mg/L），可以是数或形状与 production 前面维度一致的数组。
    返回形状与 production 相同的浓度（mg/L）。
    """
    t = np.asarray(t_h, dtype=float)
    p = np.asarray(production, dtype=float)
    if t.ndim != 1 or len(t) < 2:
        raise BathtubInputError("t_h must be 1-D with at least 2 points")
    if not np.all(np.diff(t) > 0):
        raise BathtubInputError("t_h must be strictly increasing")
    if p.shape[-1] != len(t):
        raise BathtubInputError(f"production last axis {p.shape[-1]} != len(t_h) {len(t)}")
    if not np.all(np.isfinite(p)) or np.any(p < 0):
        raise BathtubInputError("production must be finite and >= 0")
    c_init = np.broadcast_to(np.asarray(c0, dtype=float), p.shape[:-1]).copy()
    if not np.all(np.isfinite(c_init)) or np.any(c_init < 0):
        raise BathtubInputError("c0 must be finite and >= 0")

    k = K_PER_H
    out = np.empty_like(p)
    out[..., 0] = c_init
    cur = c_init
    for i in range(len(t) - 1):
        h = t[i + 1] - t[i]
        e = math.exp(-k * h)
        p0 = p[..., i]
        slope = (p[..., i + 1] - p0) / h
        # 产量是直线 p0 + slope·τ 时，这一段的精确解。
        cur = cur * e + p0 * (1.0 - e) / k + slope * (h / k - (1.0 - e) / (k * k))
        out[..., i + 1] = cur
    return out
