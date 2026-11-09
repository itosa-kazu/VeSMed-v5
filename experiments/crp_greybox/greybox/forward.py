"""整条链：场景（诊断、严重度、阻断随时间、肝能力）→ 推 / 刹 → 肝脏盒产量 → 浴缸 → 血中 CRP。

病例 fixture 先变成场景（scenario_from_case），单元测试也直接造场景。

由 fixture 变场景的两条规则是代理 A 的暂定（2026-11-09），等工头 / CEO 定：
- 阻断：modifiers.tocilizumab.on 为 true 时整个病程阻断 = 1；treatments 里 kind = tocilizumab 的，
  从开始那一刻起阻断 = 1 直到病程结束（不建药物消退）。其余情况阻断 = 0。
- 肝能力：按 LIVER_CAPACITY_BY_GRADE 把等级换成 0 到 1 的数（等距的序数，不是文献数）；
  "not_mentioned" 当作没有肝病。肝能力降多少 CRP 降多少由肝脏盒自己的数决定。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import bathtub
from .boxes import BoxSet
from .combine import signals_for_diagnosis

LIVER_CAPACITY_BY_GRADE = {
    "none": 1.0,
    "not_mentioned": 1.0,
    "cirrhosis_compensated": 2.0 / 3.0,
    "cirrhosis_decompensated": 1.0 / 3.0,
    "acute_liver_failure": 0.0,
}
# 从最早的时刻再往前推这么多小时开始算，起点按当时的输入取稳态，十个半衰期后起点的影响可以忽略。
WARMUP_H = 10.0 * bathtub.HALF_LIFE_H


@dataclass
class Scenario:
    diagnosis_key: str
    severity: float
    liver_capacity: float = 1.0
    block_constant: float = 0.0
    block_from_h: float | None = None  # 从这一刻起阻断 = 1（与 block_constant 取大）

    def block(self, t_h):
        t = np.asarray(t_h, dtype=float)
        b = np.full_like(t, float(self.block_constant))
        if self.block_from_h is not None:
            b = np.where(t >= self.block_from_h, 1.0, b)
        return b


def scenario_from_case(case) -> Scenario:
    block_const = 1.0 if case.tocilizumab_on is True else 0.0
    starts = [tr.start_hours_since_onset for tr in case.treatments if tr.kind == "tocilizumab"]
    return Scenario(
        diagnosis_key=case.diagnosis_key,
        severity=case.severity,
        liver_capacity=LIVER_CAPACITY_BY_GRADE[case.liver_grade],
        block_constant=block_const,
        block_from_h=min(starts) if starts else None,
    )


@dataclass
class Trajectory:
    t_h: np.ndarray
    push: np.ndarray
    brake: np.ndarray
    block: np.ndarray
    production: np.ndarray  # (..., nt)
    crp_mg_l: np.ndarray  # (..., nt)

    def at(self, t_query):
        """在 t_query 处线性插值，返回 (..., len(t_query))。"""
        tq = np.asarray(t_query, dtype=float)
        flat = self.crp_mg_l.reshape(-1, self.crp_mg_l.shape[-1])
        out = np.stack([np.interp(tq, self.t_h, row) for row in flat])
        return out.reshape(self.crp_mg_l.shape[:-1] + tq.shape)


def run(boxes: BoxSet, sc: Scenario, t_end_h: float, z1=0.0, z2=0.0, t_first_h: float = 0.0) -> Trajectory:
    """从 min(0, t_first_h) − WARMUP_H 算到 t_end_h。z1、z2 可以是同形数组（一次算一批病人旋钮）。"""
    t0 = min(0.0, float(t_first_h)) - WARMUP_H
    t = np.arange(t0, float(t_end_h) + bathtub.DT_H, bathtub.DT_H)
    push, brake = signals_for_diagnosis(sc.diagnosis_key, boxes, t, sc.severity)
    block = sc.block(t)
    z1a = np.asarray(z1, dtype=float)[..., None]
    z2a = np.asarray(z2, dtype=float)[..., None]
    prod = boxes.liver.production(push, brake, block, sc.liver_capacity, z1=z1a, z2=z2a)
    prod = np.broadcast_to(prod, np.broadcast_shapes(prod.shape, z1a.shape[:-1] + (len(t),), z2a.shape[:-1] + (len(t),)))
    c0 = bathtub.steady_state(prod[..., 0])
    crp = bathtub.simulate(t, prod, c0)
    return Trajectory(t, push, brake, block, np.asarray(prod), crp)


def predict(boxes: BoxSet, sc: Scenario, t_query, z1=0.0, z2=0.0):
    tq = np.asarray(t_query, dtype=float)
    traj = run(boxes, sc, float(tq.max()), z1, z2, t_first_h=float(tq.min()))
    return traj.at(tq)
