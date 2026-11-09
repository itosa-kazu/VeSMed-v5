"""C 臂（v5 基线）跑一批病例：每例给诊断 + 前两个 CRP 点 → baseline_v5.predict → 整条预测序列 → 每例误差。

输出与 greybox/evaluate.py 逐字段同形（split、n_cases、main_metric、ci95、results[]，每例 case_id、diagnosis_key、
times_h、observed_mg_l、predicted_mg_l、z1、z2、abs_log_error），另加两项：
    variant   weighted_median（主读数：v5 区间当先验、前两个点加权、取加权中位数）| midpoint（附带读数：区间中点、不加权）
    v5_files  {case_id: [用到的 v5 文件名]}，看每例实际走了哪条 v5 条目
C 臂没有病人旋钮 z（v5 的个体化是"给抽出的折线加权"，不是推 z），所以 z1、z2 写 null，不编数。

工头定的两处选择（README.md 第 1 节第 4 条，照做，实现在 baseline_v5.V5_FILES 与 v5_key）：
    1. influenza_covid19 一个键对 v5 两条：按 fixture 的 diagnosis.name_en 选；name_en 含 "covid" 或 "sars-cov-2"
       （不分大小写）走 v5_D-COVID19-ACUTE.json，否则走 v5_D-INFLUENZA.json。
    2. bacterial_pneumonia：v5 没有不分菌的"細菌性肺炎 / bacterial pneumonia"条目，用
       肺炎球菌肺炎 / pneumococcal pneumonia（v5_D-PNEUMOCOCCAL-PNEUMONIA.json）。
v5 运行时不读药物与肝病（README.md 第 1 节），所以这里也不读 modifiers 与 treatments。

评分口径与 A、B 两臂相同：metrics.case_abs_log_error（从第 3 个点起）与 metrics.bootstrap_ci（按病例 bootstrap，
重抽次数与种子用 metrics 模块里写死的 N_BOOT、BOOT_SEED，显式传入）。

不吞错：任何一例出错整批停下，报出是哪一例。

命令行（工作目录 experiments/crp_greybox；保留集只经 --holdout-dir 读，--practice-dir 指到保留集会被守卫拦下）：

    python -m arm_c.evaluate --variant weighted_median --practice-dir corpus/practice
    python -m arm_c.evaluate --variant weighted_median --holdout-dir <封存目录\\holdout>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)

from arm_c import baseline_v5  # noqa: E402
from greybox import fixture, metrics, patient_knobs  # noqa: E402
from greybox.errors import GreyboxError  # noqa: E402
from greybox.evaluate import CaseResult  # noqa: E402  同一个结果类型，保证逐例字段与 A、B 一样
from greybox.sealed import load_practice_cases  # noqa: E402

VARIANTS = ("weighted_median", "midpoint")
# 前几个点给 v5 折线加权：与 A、B 推 z 用的点数相同（patient_knobs.N_FIT_POINTS = 2），三臂用的信息一样多。
N_FIT = patient_knobs.N_FIT_POINTS


def v5_files_for(case) -> list:
    return list(baseline_v5.V5_FILES[baseline_v5.v5_key(case.diagnosis_key, case.diagnosis_name_en)])


def evaluate_case(case, variant: str) -> CaseResult:
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}, got {variant!r}")
    t = np.asarray(case.times_h(), dtype=float)
    v = np.asarray(case.values_mg_l(), dtype=float)
    weighted, mid = baseline_v5.predict(case.diagnosis_key, case.diagnosis_name_en, t, v, n_fit=N_FIT)
    pred = weighted if variant == "weighted_median" else mid
    err = metrics.case_abs_log_error(pred, v)
    return CaseResult(case.case_id, case.diagnosis_key, t.tolist(), v.tolist(), np.asarray(pred).tolist(), None, None, err)


def evaluate_cases(cases, variant: str) -> dict:
    results, files = [], {}
    for c in cases:
        try:
            results.append(evaluate_case(c, variant))
            files[c.case_id] = v5_files_for(c)
        except (GreyboxError, ValueError, KeyError, OSError) as exc:
            raise GreyboxError(f"arm C evaluation failed on {c.case_id}: {exc}") from exc
    if not results:
        raise GreyboxError("no cases to evaluate")
    errs = [r.abs_log_error for r in results]
    mean, lo, hi = metrics.bootstrap_ci(errs, metrics.N_BOOT, metrics.BOOT_SEED)
    return {"results": results, "main_metric": mean, "ci95": (lo, hi), "n_cases": len(results), "v5_files": files}


def to_json(split: str, variant: str, out: dict) -> dict:
    return {"split": split, "n_cases": out["n_cases"], "main_metric": out["main_metric"], "ci95": list(out["ci95"]),
            "results": [asdict(r) for r in out["results"]], "variant": variant, "v5_files": out["v5_files"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="arm C (v5 baseline) on practice or holdout cases")
    ap.add_argument("--variant", required=True, choices=VARIANTS,
                    help="weighted_median = 主读数（前两个点加权）；midpoint = 附带读数（区间中点、不加权）")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--practice-dir", help="练习集目录；指到保留集会报 SealedPathError")
    which.add_argument("--holdout-dir", help="保留集目录：读保留集的唯一入口，只在最后一次性评估时用")
    args = ap.parse_args(argv)
    if args.practice_dir is not None:
        split, cases = "practice", load_practice_cases(args.practice_dir)
    else:
        split, cases = "holdout", fixture.load_cases(args.holdout_dir)
    print(json.dumps(to_json(split, args.variant, evaluate_cases(cases, args.variant)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
