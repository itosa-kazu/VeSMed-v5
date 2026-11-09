"""对一批病例跑主任务：前两个 CRP 点推 z → 预测整条序列 → 算每例误差。三个臂共用。

不吞错：任何一例出错整批停下（报出是哪一例）。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import forward, metrics, patient_knobs
from .boxes import BoxSet
from .errors import GreyboxError


@dataclass
class CaseResult:
    case_id: str
    diagnosis_key: str
    times_h: list
    observed_mg_l: list
    predicted_mg_l: list
    z1: float
    z2: float
    abs_log_error: float


def evaluate_case(boxes: BoxSet, case) -> CaseResult:
    sc = forward.scenario_from_case(case)
    t = np.asarray(case.times_h(), dtype=float)
    v = np.asarray(case.values_mg_l(), dtype=float)
    n = patient_knobs.N_FIT_POINTS
    fit = patient_knobs.infer_z(boxes, sc, t[:n], v[:n])
    pred = forward.predict(boxes, sc, t, fit.z1, fit.z2)
    err = metrics.case_abs_log_error(pred, v)
    return CaseResult(case.case_id, case.diagnosis_key, t.tolist(), v.tolist(), np.asarray(pred).tolist(), fit.z1, fit.z2, err)


def evaluate_cases(boxes: BoxSet, cases) -> dict:
    results = []
    for c in cases:
        try:
            results.append(evaluate_case(boxes, c))
        except (GreyboxError, ValueError, KeyError) as exc:
            raise GreyboxError(f"evaluation failed on {c.case_id}: {exc}") from exc
    errs = [r.abs_log_error for r in results]
    mean, lo, hi = metrics.bootstrap_ci(errs) if errs else (float("nan"),) * 3
    return {"results": results, "main_metric": mean, "ci95": (lo, hi), "n_cases": len(results)}
