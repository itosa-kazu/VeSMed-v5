"""多病并存：各病的推相加、刹相加，再送进肝脏盒。固定代码，不交给写手。

规则：
- 推：各病的推直接相加，不截断（肝脏盒的推→产量曲线在最后一个控制点之后保持水平）。
- 刹：各病的刹相加后截在 1（肝脏盒的"刹到满"就是 1）。
- 每个诊断键由哪几个疾病盒组成、各自的时间怎么对齐，写在 COMPOSITIONS 里。

COMPOSITIONS 里 sle_with_bacterial_infection 的两处是代理 A 的暂定（2026-11-09），等工头 / CEO 定：
1. 感染那一半用 bacterial_pneumonia 的盒子（fixture 里只有"细菌感染"，没有分部位的盒子）。
2. 病例的 0 点 = 感染起病；SLE 在那之前已经活动了一段时间，取 SLE_BACKGROUND_OFFSET_H 小时，
   即 SLE 的盒子从它自己的第 240 小时读起（控制点网格最后一点，之后保持水平）。
两个病都用病例的同一个严重度。
"""
from __future__ import annotations

import numpy as np

from .boxes import BoxSet

SLE_BACKGROUND_OFFSET_H = 240.0

# 诊断键 → ((疾病盒 key, 这个盒子的时间 = 病例时间 + 偏移小时), ...)
COMPOSITIONS = {
    "bacterial_pneumonia": (("bacterial_pneumonia", 0.0),),
    "acute_pyelonephritis": (("acute_pyelonephritis", 0.0),),
    "influenza_covid19": (("influenza_covid19", 0.0),),
    "sle_active_no_infection": (("sle_active_no_infection", 0.0),),
    "adult_onset_still": (("adult_onset_still", 0.0),),
    "sle_with_bacterial_infection": (
        ("sle_active_no_infection", SLE_BACKGROUND_OFFSET_H),
        ("bacterial_pneumonia", 0.0),
    ),
}


def combine_signals(parts):
    """parts: [(push, brake), ...] 同形数组。返回 (推之和, 刹之和截在 1)。"""
    if not parts:
        raise ValueError("combine_signals needs at least one disease")
    push = np.sum([np.asarray(p, dtype=float) for p, _ in parts], axis=0)
    brake = np.minimum(np.sum([np.asarray(b, dtype=float) for _, b in parts], axis=0), 1.0)
    return push, brake


def signals_for_diagnosis(diagnosis_key: str, boxes: BoxSet, t_h, severity: float):
    if diagnosis_key not in COMPOSITIONS:
        raise KeyError(f"no composition for diagnosis {diagnosis_key!r}")
    t = np.asarray(t_h, dtype=float)
    parts = []
    for box_key, offset in COMPOSITIONS[diagnosis_key]:
        box = boxes.disease(box_key)
        # 偏移 > 0 的盒子在病例 0 点之前就已经起病（如感染前已活动的 SLE），所以直接加偏移。
        parts.append(box.signals(t + offset, severity))
    return combine_signals(parts)
