"""对一批病例跑主任务：前两个 CRP 点推 z → 预测整条序列 → 算每例误差。三个臂共用。

不吞错：任何一例出错整批停下（报出是哪一例）。

命令行（保留集只经显式参数 --holdout-dir 读；--practice-dir 指到保留集会被守卫拦下）：

    python -m greybox.evaluate --boxes <盒子目录> --practice-dir <练习集目录>
    python -m greybox.evaluate --boxes <盒子目录> --holdout-dir <封存目录\\holdout>
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass

import numpy as np

from . import fixture, forward, metrics, patient_knobs
from .boxes import BoxSet, load_box_set
from .errors import GreyboxError
from .sealed import load_practice_cases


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="evaluate one box set on practice or holdout cases")
    ap.add_argument("--boxes", required=True, help="盒子目录（liver.json + disease_<key>.json）")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--practice-dir", help="练习集目录；指到保留集会报 SealedPathError")
    which.add_argument("--holdout-dir", help="保留集目录：读保留集的唯一入口，只在最后一次性评估时用")
    args = ap.parse_args(argv)
    if args.practice_dir is not None:
        split, cases = "practice", load_practice_cases(args.practice_dir)
    else:
        split, cases = "holdout", fixture.load_cases(args.holdout_dir)
    out = evaluate_cases(load_box_set(args.boxes), cases)
    print(json.dumps({"split": split, "n_cases": out["n_cases"], "main_metric": out["main_metric"],
                      "ci95": list(out["ci95"]), "results": [asdict(r) for r in out["results"]]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
