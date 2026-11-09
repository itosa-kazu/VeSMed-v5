"""硬约束：对盒子的每个输入做网格扫描，违反直接抛 HardConstraintViolation。

肝脏盒 g：
- 产量有限且 ≥ 0；
- 对推单调不减、对刹单调不增、对肝能力单调不减（相邻格点比较，容差 TOL）；
- 阻断 = 1 时，"推带来的产量"（同一组其余输入下，推 = p 与推 = 0 的产量差）不超过
  阻断 = 0 时那个差的 U8_MAX_RESIDUAL_FRACTION 倍（只在阻断 = 0 的差够大、能量出比例的格点上比）。
疾病盒 h：推、刹有限且都在 0 到 1；起病前都是 0。

扫描范围：推 0 到 2（多病并存时推相加可以过 1），刹 / 阻断 / 肝能力 0 到 1，z 在 −3 到 3。
"""
from __future__ import annotations

import numpy as np

from .boxes import BoxSet, DiseaseBox, LiverBox
from .errors import HardConstraintViolation
from .limits import U8_MAX_RESIDUAL_FRACTION

PUSH_SCAN = np.linspace(0.0, 2.0, 41)
BRAKE_SCAN = np.linspace(0.0, 1.0, 11)
BLOCK_SCAN = np.linspace(0.0, 1.0, 11)
LIVER_SCAN = np.linspace(0.0, 1.0, 11)
Z_SCAN = np.linspace(-3.0, 3.0, 7)
T_SCAN_H = np.concatenate([np.arange(-48.0, 0.0, 6.0), np.arange(0.0, 721.0, 1.0)])
SEVERITY_SCAN = np.linspace(0.0, 1.0, 21)
TOL = 1e-9
# 阻断 = 0 时推带来的产量差小于这个值（mg/L 每小时）的格点不比比例（量不出来）。
U8_MIN_UNBLOCKED_RESPONSE = 1e-6


def _first(mask, *axes_values):
    idx = tuple(int(i[0]) for i in np.nonzero(mask))
    return {name: float(vals[i]) for (name, vals), i in zip(axes_values, idx)}


def liver_grid(box: LiverBox):
    """返回 产量网格，轴顺序 (推, 刹, 阻断, 肝能力, z1, z2)。"""
    z2 = Z_SCAN if box.n_patient_knobs == 2 else np.array([0.0])
    grids = np.meshgrid(PUSH_SCAN, BRAKE_SCAN, BLOCK_SCAN, LIVER_SCAN, Z_SCAN, z2, indexing="ij")
    p = box.production(*grids[:4], z1=grids[4], z2=grids[5])
    return p, z2


def check_liver_box(box: LiverBox) -> dict:
    p, z2 = liver_grid(box)
    axes = (("push", PUSH_SCAN), ("brake", BRAKE_SCAN), ("block", BLOCK_SCAN), ("liver", LIVER_SCAN), ("z1", Z_SCAN), ("z2", z2))
    where = box.source_path or "liver box"
    bad = ~np.isfinite(p)
    if bad.any():
        raise HardConstraintViolation(f"{where}: production not finite at {_first(bad, *axes)}")
    bad = p < 0
    if bad.any():
        raise HardConstraintViolation(f"{where}: production < 0 at {_first(bad, *axes)}")
    scale = max(1.0, float(np.max(np.abs(p))))
    tol = TOL * scale
    d_push = np.diff(p, axis=0)
    bad = d_push < -tol
    if bad.any():
        raise HardConstraintViolation(f"{where}: production decreases with push near {_first(bad, *axes)}")
    d_brake = np.diff(p, axis=1)
    bad = d_brake > tol
    if bad.any():
        raise HardConstraintViolation(f"{where}: production increases with brake near {_first(bad, *axes)}")
    d_liver = np.diff(p, axis=3)
    bad = d_liver < -tol
    if bad.any():
        raise HardConstraintViolation(f"{where}: production decreases with liver capacity near {_first(bad, *axes)}")
    # U8：阻断 = 1 对比 阻断 = 0
    resp_open = p[:, :, 0] - p[0:1, :, 0]
    resp_block = p[:, :, -1] - p[0:1, :, -1]
    measurable = resp_open > U8_MIN_UNBLOCKED_RESPONSE
    ratio = np.where(measurable, resp_block / np.where(measurable, resp_open, 1.0), 0.0)
    worst = float(ratio.max()) if measurable.any() else 0.0
    if worst > U8_MAX_RESIDUAL_FRACTION + 1e-12:
        ax5 = (axes[0], axes[1], axes[3], axes[4], axes[5])
        raise HardConstraintViolation(
            f"{where}: with block = 1 the push response keeps {worst:.3f} of the unblocked response "
            f"(limit {U8_MAX_RESIDUAL_FRACTION}) near {_first(ratio == ratio.max(), *ax5)}"
        )
    return {"n_grid_points": int(p.size), "max_block_residual_fraction": worst}


def check_disease_box(box: DiseaseBox) -> dict:
    where = box.source_path or f"disease box {box.key}"
    for s in SEVERITY_SCAN:
        push, brake = box.signals(T_SCAN_H, float(s))
        for name, v in (("push", push), ("brake", brake)):
            if not np.all(np.isfinite(v)):
                raise HardConstraintViolation(f"{where}: {name} not finite at severity {s}")
            if np.any(v < 0.0) or np.any(v > 1.0):
                i = int(np.nonzero((v < 0.0) | (v > 1.0))[0][0])
                raise HardConstraintViolation(f"{where}: {name} = {v[i]} outside [0, 1] at t = {T_SCAN_H[i]} h, severity {s}")
            if np.any(v[T_SCAN_H < 0] != 0.0):
                raise HardConstraintViolation(f"{where}: {name} nonzero before onset at severity {s}")
    return {"n_grid_points": int(len(T_SCAN_H) * len(SEVERITY_SCAN))}


def check_box_set(boxes: BoxSet) -> dict:
    """扫描一整套盒子；任一违反直接抛错。返回每个盒子的扫描摘要。"""
    out = {"liver": check_liver_box(boxes.liver)}
    for key, box in boxes.diseases.items():
        out[key] = check_disease_box(box)
    return out
