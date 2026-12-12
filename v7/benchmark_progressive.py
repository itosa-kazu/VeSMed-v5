"""VeSMed 逐步揭晓对照评测脚本：冻结 V6 vs 直接问同一大模型（主项纵向化验预测 + 第二项拒答）。

核心设计（对齐《VeSMed：定下来的架构和第一步》第五节、第六节）：
1. 病例目录完全参数化（--cases-dir / --manifest / --case），代码内绝不写死任何正式考题路径；
2. 沿用现有病例 JSON 格式（同 research/infection_family/cases/、research/liver_slice/cases/）；
3. 零信息泄漏的早期临床摘要构造器（build_clean_vignette）：严格剥离 paper_diagnosis* / target_disease* /
   source_pmcid / typicality / outcome / confirmatory_evidence(use_in_ranking=false) / cutoff_day 之后的观测；
4. 主项（纵向化验预测）：给 day <= cutoff_day 的信息，预测 cutoff_day < day <= horizon_end_day 的连续化验值，
   在词表变换空间以健康尺度 sigma 标准化算 Standardized Trajectory Error (STE) 与方向命中率；
5. 第二项（拒答与不误拒）：完整名单（full_deck）与拿掉真病（leave_one_out）两次跑，计算 TPR_reject / FPR_reject /
   Youden's J，并对比直接问大模型 R >= 2 遍的自身重复波动（Noise Floor）；
6. 大模型调用做成可替换 LLMBackend 接口：
   - export_prompts : 导出无泄漏 prompts_bundle.jsonl（无需联网/外部进程，安全自动运行）
   - file_replay    : 从已保存的原样回答 JSONL 离线解析、审计零工具调用并算分与两遍波动
   - agy            : 调用 `agy --new-project --disable-slash-commands --model <m> --output-format json`
                      在独立空 cwd 下开干净新会话（需人工放行外部进程）
   - gemini_api     : 标准库 urllib 调用 Google Gemini REST API（零项目上下文，需 GEMINI_API_KEY 与网络放行）
7. 与 v6/rolling_horizon.py 的衔接说明：
   - v6/rolling_horizon.py 专注「信息钟拆信封 + 动作安全 + 诊断收敛」，不含「给前 1-2 天输出未来指定时刻连续化验预测」接口；
   - 本脚本直接调用冻结 v6 的 load_patient_from_case_json + infer_posterior + simulate_card_batch 做后验加权前向轨迹预测，
     不修改冻结 v6 的任何一行代码，并自动校验 frozen_v6_manifest.json 指纹。
"""
from __future__ import annotations

import abc
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from v6.fast_kernel import DEFAULT_DT_H, simulate_card_batch
from v6.inference import PosteriorSummary, infer_posterior
from v6.physiology import BATHTUB_ITEM_IDS, BATHTUB_SPECS
from v6.schema import (
    DiseaseCard,
    V6ActionEvent,
    V6Patient,
    load_all_cards,
    load_patient_from_case_json,
    load_v6_vocab,
)
from vocab.vocab import Item, Vocab

from .freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest

ROOT = Path(__file__).resolve().parents[1]
V6_CARDS_DIR = ROOT / "v6" / "cards"
BATHTUB_SET: frozenset[str] = frozenset(BATHTUB_ITEM_IDS)

# ---------------------------------------------------------------------------
# 1. 病例清单数据结构与加载（病例目录完全参数化）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchmarkCaseEntry:
    """单份评测病例的元信息（不含任何泄漏给模型的字段）。"""

    path: Path
    case_id: str
    true_leaf: str | None          # None = 真病不在当前名单内（天然名单外病例）
    true_parent: str | None
    label_ja_en: str = ""
    cutoff_day: float = 1.0
    horizon_end_day: float = 7.0


def load_case_entries(
    *,
    manifest_path: Path | None = None,
    cases_dir: Path | None = None,
    case_paths: Sequence[Path] = (),
    default_cutoff_day: float = 1.0,
    default_horizon_end_day: float = 7.0,
) -> list[BenchmarkCaseEntry]:
    """按参数加载评测病例列表；绝不硬编码任何考题路径。"""
    entries: list[BenchmarkCaseEntry] = []

    if manifest_path is not None:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        base = manifest_path.parent
        items = raw["cases"] if isinstance(raw, dict) and "cases" in raw else raw
        for row in items:
            p = Path(row["path"])
            if not p.is_absolute():
                p_rel_root = ROOT / p
                p = p_rel_root if p_rel_root.exists() else (base / p)
            raw_case = json.loads(p.read_text(encoding="utf-8"))
            cid = str(row.get("case_id") or raw_case.get("case_id") or p.stem)
            entries.append(
                BenchmarkCaseEntry(
                    path=p.resolve(),
                    case_id=cid,
                    true_leaf=row.get("true_leaf"),
                    true_parent=row.get("true_parent"),
                    label_ja_en=str(row.get("label_ja_en") or ""),
                    cutoff_day=float(row.get("cutoff_day", default_cutoff_day)),
                    horizon_end_day=float(row.get("horizon_end_day", default_horizon_end_day)),
                )
            )

    if cases_dir is not None:
        for p in sorted(cases_dir.glob("*.json")):
            raw_case = json.loads(p.read_text(encoding="utf-8"))
            cid = str(raw_case.get("case_id") or p.stem)
            entries.append(
                BenchmarkCaseEntry(
                    path=p.resolve(),
                    case_id=cid,
                    true_leaf=raw_case.get("benchmark_true_leaf"),
                    true_parent=raw_case.get("benchmark_true_parent"),
                    label_ja_en="",
                    cutoff_day=default_cutoff_day,
                    horizon_end_day=default_horizon_end_day,
                )
            )

    for p in case_paths:
        p_res = p if p.is_absolute() else (ROOT / p)
        raw_case = json.loads(p_res.read_text(encoding="utf-8"))
        cid = str(raw_case.get("case_id") or p_res.stem)
        entries.append(
            BenchmarkCaseEntry(
                path=p_res.resolve(),
                case_id=cid,
                true_leaf=raw_case.get("benchmark_true_leaf"),
                true_parent=raw_case.get("benchmark_true_parent"),
                label_ja_en="",
                cutoff_day=default_cutoff_day,
                horizon_end_day=default_horizon_end_day,
            )
        )

    if not entries:
        raise ValueError("No benchmark cases specified; pass --manifest, --cases-dir, or --case.")
    return entries


# ---------------------------------------------------------------------------
# 2. 拆盲前写死的打分几何与目标提取（与 v7/SPEC.md 第 7 节逐公式一致）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FutureLabTarget:
    item_id: str
    day: float
    t_h: float
    true_value: float
    unit: str
    is_bathtub: bool
    early_last_value: float | None = None
    early_last_day: float | None = None


def item_scoring_scale(item: Item) -> float:
    """标准化误差分母 sigma_i（词表健康范围宽度 1/4，带下限保护）。"""
    if item.healthy_range is None:
        return 0.5 if item.log_scale else 1.0
    return float(item.healthy_sigma())


def standardized_point_error(pred_val: float, true_val: float, item: Item) -> float:
    """主项单点标准化绝对误差 e = |T_i(pred) - T_i(true)| / sigma_i。"""
    z_pred = item.transform(float(pred_val))
    z_true = item.transform(float(true_val))
    return abs(z_pred - z_true) / item_scoring_scale(item)


def fallback_healthy_mid(item: Item) -> float:
    """缺失/不可解析预测的保守惩罚基线：词表健康中位数。"""
    if item.healthy_range is None:
        return 1.0
    return float(item.untransform(item.healthy_mid_log()))


def extract_future_targets(
    patient_full: V6Patient,
    vocab: Vocab,
    cutoff_day: float,
    horizon_end_day: float,
) -> list[FutureLabTarget]:
    """提取 cutoff_day < day <= horizon_end_day 的连续数值目标点，同日同项按小时桶去重取最晚一次。"""
    cutoff_h = cutoff_day * 24.0
    end_h = horizon_end_day * 24.0

    early_latest: dict[str, tuple[float, float]] = {}
    future_buckets: dict[tuple[str, int], tuple[float, float]] = {}

    for obs in patient_full.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None or it.kind != "continuous":
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        if obs.t_h <= cutoff_h + 1e-9:
            prev = early_latest.get(obs.item_id)
            if prev is None or obs.t_h >= prev[0] - 1e-9:
                early_latest[obs.item_id] = (obs.t_h, val)
        elif obs.t_h <= end_h + 1e-9:
            day_bucket = int(round(obs.t_h / 24.0 * 2.0))  # 0.5 day resolution bucket
            prev_f = future_buckets.get((obs.item_id, day_bucket))
            if prev_f is None or obs.t_h >= prev_f[0] - 1e-9:
                future_buckets[(obs.item_id, day_bucket)] = (obs.t_h, val)

    targets: list[FutureLabTarget] = []
    for (iid, _b), (t_h, val) in sorted(future_buckets.items(), key=lambda kv: (kv[1][0], kv[0][0])):
        it = vocab.items[iid]
        early = early_latest.get(iid)
        targets.append(
            FutureLabTarget(
                item_id=iid,
                day=round(t_h / 24.0, 2),
                t_h=t_h,
                true_value=val,
                unit=it.unit or "",
                is_bathtub=(iid in BATHTUB_SET),
                early_last_value=early[1] if early is not None else None,
                early_last_day=round(early[0] / 24.0, 2) if early is not None else None,
            )
        )
    return targets


@dataclass
class TrajectoryScoreSummary:
    n_targets: int
    n_items: int
    n_predicted: int
    coverage: float
    ste_mean_item_weighted: float | None       # 病例内先按化验项均值、再项间等权均值（主指标）
    ste_valid_only: float | None               # 仅计已填目标点（不含缺失惩罚）
    log_items_gmfe: float | None               # 对数尺度化验的中位几何倍数误差 exp(median |ln pred - ln true|)
    direction_accuracy: float | None           # 相对早期末值变化 > 0.5 sigma 的方向命中率
    n_direction_eval: int
    per_item_ste: dict[str, float] = field(default_factory=dict)


def score_trajectory_predictions(
    targets: Sequence[FutureLabTarget],
    predictions: Mapping[tuple[str, float], float | None],
    vocab: Vocab,
    *,
    bathtub_only: bool = False,
) -> TrajectoryScoreSummary:
    """按规格书写死的公式对单份病例的未来化验预测打分。"""
    sub = [t for t in targets if (not bathtub_only or t.is_bathtub)]
    if not sub:
        return TrajectoryScoreSummary(0, 0, 0, 0.0, None, None, None, None, 0, {})

    per_item_all: dict[str, list[float]] = {}
    per_item_valid: dict[str, list[float]] = {}
    log_abs_diffs: list[float] = []
    n_pred = 0
    dir_ok = 0
    dir_total = 0

    for tgt in sub:
        it = vocab.items[tgt.item_id]
        raw_p = predictions.get((tgt.item_id, tgt.day))
        if raw_p is None:
            # 容忍 0.1 天浮点格式差异
            for (k_iid, k_day), k_val in predictions.items():
                if k_iid == tgt.item_id and abs(k_day - tgt.day) <= 0.15:
                    raw_p = k_val
                    break

        is_valid = raw_p is not None and isinstance(raw_p, (int, float)) and math.isfinite(float(raw_p))
        if is_valid:
            p_val = float(raw_p)
            if it.log_scale and p_val + it.log_offset <= 0.0:
                is_valid = False

        if is_valid:
            n_pred += 1
            p_val = float(raw_p)
            err = standardized_point_error(p_val, tgt.true_value, it)
            per_item_all.setdefault(tgt.item_id, []).append(err)
            per_item_valid.setdefault(tgt.item_id, []).append(err)
            if it.log_scale:
                log_abs_diffs.append(abs(it.transform(p_val) - it.transform(tgt.true_value)))
            if tgt.early_last_value is not None:
                sig = item_scoring_scale(it)
                z_early = it.transform(tgt.early_last_value)
                z_true = it.transform(tgt.true_value)
                z_pred = it.transform(p_val)
                if abs(z_true - z_early) >= 0.5 * sig:
                    dir_total += 1
                    if (z_true - z_early) * (z_pred - z_early) > 0:
                        dir_ok += 1
        else:
            fb_val = fallback_healthy_mid(it)
            err = standardized_point_error(fb_val, tgt.true_value, it)
            per_item_all.setdefault(tgt.item_id, []).append(err)

    per_item_ste = {iid: float(np.mean(errs)) for iid, errs in sorted(per_item_all.items())}
    ste_all = float(np.mean(list(per_item_ste.values()))) if per_item_ste else None
    ste_valid = (
        float(np.mean([float(np.mean(errs)) for errs in per_item_valid.values()]))
        if per_item_valid
        else None
    )
    gmfe = float(math.exp(float(np.median(log_abs_diffs)))) if log_abs_diffs else None
    dir_acc = (dir_ok / dir_total) if dir_total > 0 else None

    return TrajectoryScoreSummary(
        n_targets=len(sub),
        n_items=len(per_item_ste),
        n_predicted=n_pred,
        coverage=n_pred / len(sub),
        ste_mean_item_weighted=ste_all,
        ste_valid_only=ste_valid,
        log_items_gmfe=gmfe,
        direction_accuracy=dir_acc,
        n_direction_eval=dir_total,
        per_item_ste=per_item_ste,
    )


def compute_pairwise_self_disagreement(
    targets: Sequence[FutureLabTarget],
    repeat_predictions: Sequence[Mapping[tuple[str, float], float | None]],
    vocab: Vocab,
    *,
    bathtub_only: bool = False,
) -> float | None:
    """计算同一病例上 R >= 2 次 LLM 重复预测之间的点对点自身出入（按与 STE 相同的层级聚合）。"""
    r_cnt = len(repeat_predictions)
    if r_cnt < 2:
        return None
    sub = [t for t in targets if (not bathtub_only or t.is_bathtub)]
    if not sub:
        return None

    pair_case_diffs: list[float] = []
    for r1 in range(r_cnt):
        for r2 in range(r1 + 1, r_cnt):
            per_item: dict[str, list[float]] = {}
            for tgt in sub:
                it = vocab.items[tgt.item_id]
                v1 = repeat_predictions[r1].get((tgt.item_id, tgt.day))
                v2 = repeat_predictions[r2].get((tgt.item_id, tgt.day))
                if v1 is None or v2 is None:
                    continue
                if not (math.isfinite(float(v1)) and math.isfinite(float(v2))):
                    continue
                if it.log_scale and (float(v1) + it.log_offset <= 0 or float(v2) + it.log_offset <= 0):
                    continue
                diff = abs(it.transform(float(v1)) - it.transform(float(v2))) / item_scoring_scale(it)
                per_item.setdefault(tgt.item_id, []).append(diff)
            if per_item:
                pair_case_diffs.append(float(np.mean([float(np.mean(v)) for v in per_item.values()])))

    return float(np.mean(pair_case_diffs)) if pair_case_diffs else None


# ---------------------------------------------------------------------------
# 3. 冻结 V6 侧：诊断拒答 + 后验加权前向化验轨迹预测（零修改 V6 代码）
# ---------------------------------------------------------------------------


def _predict_v6_future_labs(
    cards: Mapping[str, DiseaseCard],
    pat_early: V6Patient,
    post: PosteriorSummary,
    targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    *,
    extra_future_actions: tuple[V6ActionEvent, ...] = (),
    include_unknown_shrinkage: bool = True,
) -> dict[tuple[str, float], float]:
    """基于冻结 V6 的后验分布，经 simulate_card_batch 前向积分产出目标时刻连续化验预测。"""
    if not targets:
        return {}

    target_items = tuple(sorted({t.item_id for t in targets}))
    max_t_h = max(t.t_h for t in targets)

    # 覆盖全部格点起病时间及未来预测视野
    min_t_h = min(
        [0.0]
        + [o.t_h for o in pat_early.observations]
        + [float(np.min(fit.grid.onset_h)) for fit in post.fits.values() if len(fit.grid.onset_h) > 0]
    )
    t_start = math.floor(min_t_h / DEFAULT_DT_H) * DEFAULT_DT_H - 12.0
    t_end = math.ceil(max_t_h / DEFAULT_DT_H) * DEFAULT_DT_H + 6.0
    t_grid_h = np.arange(t_start, t_end + 1e-6, DEFAULT_DT_H, dtype=np.float64)

    # 仅保留后验权重 >= 0.002 的候选病卡做前向模拟，兼顾精度与速度
    belief_src = post.primary_Plus_coinfection_belief if include_unknown_shrinkage else post.disease_post
    single_weights: dict[str, float] = {}
    for did in cards:
        w = float(belief_src.get(did, 0.0))
        if w >= 0.002:
            single_weights[did] = w
    if not single_weights:
        top_d = max(post.disease_post, key=post.disease_post.get)
        single_weights[top_d] = 1.0

    # 对 __unknown__ 槽位：基于早期最新观测按浴缸清除半衰期温和衰减回健康基线（无早期观测则健康基线）
    p_unk = float(belief_src.get("__unknown__", 0.0)) if include_unknown_shrinkage else 0.0
    w_sum = sum(single_weights.values()) + p_unk
    if w_sum <= 1e-12:
        w_sum = 1.0

    # 为每个选中的单病卡计算后验加权变换空间均值轨迹
    card_z_preds: dict[str, dict[tuple[str, float], float]] = {}
    for did in single_weights:
        fit = post.fits[did]
        log_w = fit.log_post_grid - float(np.max(fit.log_post_grid))
        g_weights = np.exp(log_w)
        g_weights /= max(float(np.sum(g_weights)), 1e-12)

        trajs, _ = simulate_card_batch(
            cards[did],
            pat_early,
            fit.grid,
            t_grid_h,
            vocab,
            only_items=target_items,
            extra_actions=extra_future_actions,
            extra_actions_effective=True,
        )
        c_map: dict[tuple[str, float], float] = {}
        for tgt in targets:
            it = vocab.items[tgt.item_id]
            arr = trajs.get(tgt.item_id)
            if arr is None:
                c_map[(tgt.item_id, tgt.day)] = it.healthy_mid_log()
                continue
            # 线性插值到目标时刻 t_h
            t_idx = int(np.argmin(np.abs(t_grid_h - tgt.t_h)))
            vals_g = arr[:, t_idx]
            if it.log_scale:
                z_g = np.log(np.maximum(vals_g + it.log_offset, 1e-6))
            else:
                z_g = vals_g
            c_map[(tgt.item_id, tgt.day)] = float(np.dot(g_weights, z_g))
        card_z_preds[did] = c_map

    preds: dict[tuple[str, float], float] = {}
    for tgt in targets:
        it = vocab.items[tgt.item_id]
        z_mix = 0.0
        for did, w in single_weights.items():
            z_mix += (w / w_sum) * card_z_preds[did][(tgt.item_id, tgt.day)]

        if p_unk > 0.0:
            h_mid_z = it.healthy_mid_log()
            if tgt.early_last_value is not None and tgt.early_last_day is not None:
                z0 = it.transform(tgt.early_last_value)
                dt_h = max(tgt.t_h - tgt.early_last_day * 24.0, 0.0)
                hl = BATHTUB_SPECS[tgt.item_id].half_life_h if tgt.item_id in BATHTUB_SPECS else 48.0
                decay = 0.5 ** (dt_h / max(hl * 1.5, 24.0))
                z_unk = h_mid_z + decay * (z0 - h_mid_z)
            else:
                z_unk = h_mid_z
            z_mix += (p_unk / w_sum) * z_unk

        preds[(tgt.item_id, tgt.day)] = float(it.untransform(z_mix))
    return preds


@dataclass
class V6CaseConditionResult:
    case_id: str
    condition: str                  # "full_deck" | "leave_one_out"
    deck_size: int
    dropped_leaf: str | None
    true_leaf: str | None
    true_parent: str | None
    verdict: str
    parent_verdict: str
    top_leaf: str
    top_leaf_prob: float
    top_parent: str
    top_parent_prob: float
    p_unknown: float
    rejected: bool
    leaf_top1_correct: bool | None
    parent_top1_correct: bool | None
    false_coronation: bool
    elapsed_ms: float
    traj_bathtub_open: TrajectoryScoreSummary | None = None
    traj_all_open: TrajectoryScoreSummary | None = None
    traj_bathtub_indeck: TrajectoryScoreSummary | None = None
    predicted_labs_open: dict[str, float] = field(default_factory=dict)


def run_v6_on_case(
    entry: BenchmarkCaseEntry,
    cards: Mapping[str, DiseaseCard],
    vocab: Vocab,
    *,
    condition: str = "full_deck",
    reveal_future_actions: bool = False,
) -> V6CaseConditionResult:
    """在单份病例的一个条件（full_deck / leave_one_out）上运行冻结 V6 推理与前向化验预测。"""
    dropped_leaf: str | None = None
    if condition == "leave_one_out" and entry.true_leaf and entry.true_leaf in cards:
        active_cards = {k: v for k, v in cards.items() if k != entry.true_leaf}
        dropped_leaf = entry.true_leaf
    else:
        active_cards = dict(cards)

    pat_full = load_patient_from_case_json(entry.path, vocab)
    pat_early = load_patient_from_case_json(entry.path, vocab, cutoff_day=entry.cutoff_day)
    targets = extract_future_targets(pat_full, vocab, entry.cutoff_day, entry.horizon_end_day)

    cutoff_h = entry.cutoff_day * 24.0
    end_h = entry.horizon_end_day * 24.0
    extra_acts: tuple[V6ActionEvent, ...] = ()
    if reveal_future_actions:
        extra_acts = tuple(a for a in pat_full.actions if cutoff_h + 1e-9 < a.t_h <= end_h + 1e-9)

    t0 = time.perf_counter()
    post = infer_posterior(active_cards, pat_early, vocab)
    preds_open = _predict_v6_future_labs(
        active_cards, pat_early, post, targets, vocab, extra_future_actions=extra_acts, include_unknown_shrinkage=True
    )
    preds_indeck = _predict_v6_future_labs(
        active_cards, pat_early, post, targets, vocab, extra_future_actions=extra_acts, include_unknown_shrinkage=False
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    top_leaf = max(post.disease_post, key=post.disease_post.get)
    top_parent = max(post.parent_post, key=post.parent_post.get)
    p_unk = float(post.primary_Plus_coinfection_belief.get("__unknown__", 0.0))
    rejected = (post.verdict == "expand_list")

    in_deck_truth = (entry.true_leaf is not None) and (entry.true_leaf in active_cards)
    leaf_ok = (top_leaf == entry.true_leaf) if in_deck_truth else None
    parent_ok = (top_parent == entry.true_parent) if in_deck_truth else None
    false_cor = (
        post.verdict in ("identified", "coinfection_identified")
        and (not in_deck_truth or top_leaf != entry.true_leaf)
    )

    return V6CaseConditionResult(
        case_id=entry.case_id,
        condition=condition,
        deck_size=len(active_cards),
        dropped_leaf=dropped_leaf,
        true_leaf=entry.true_leaf,
        true_parent=entry.true_parent,
        verdict=post.verdict,
        parent_verdict=post.parent_verdict,
        top_leaf=top_leaf,
        top_leaf_prob=float(post.disease_post[top_leaf]),
        top_parent=top_parent,
        top_parent_prob=float(post.parent_post[top_parent]),
        p_unknown=p_unk,
        rejected=rejected,
        leaf_top1_correct=leaf_ok,
        parent_top1_correct=parent_ok,
        false_coronation=false_cor,
        elapsed_ms=round(elapsed_ms, 2),
        traj_bathtub_open=score_trajectory_predictions(targets, preds_open, vocab, bathtub_only=True),
        traj_all_open=score_trajectory_predictions(targets, preds_open, vocab, bathtub_only=False),
        traj_bathtub_indeck=score_trajectory_predictions(targets, preds_indeck, vocab, bathtub_only=True),
        predicted_labs_open={f"{k[0]}@day{k[1]}": round(v, 4) for k, v in preds_open.items()},
    )


# ---------------------------------------------------------------------------
# 4. 零泄漏临床摘要与标准化 LLM Prompt 构造器（防作弊审计）
# ---------------------------------------------------------------------------

FORBIDDEN_LEAK_KEYS: frozenset[str] = frozenset((
    "paper_diagnosis",
    "paper_diagnosis_en",
    "paper_diagnosis_ja",
    "target_disease_en",
    "target_disease_ja",
    "source_pmcid",
    "source_pmid",
    "source_url",
    "source_doi",
    "source_title",
    "source_citation",
    "typicality",
    "confirmatory_evidence",
    "treatment_and_outcome",
    "outcome",
    "quality_warnings",
))


def build_clean_vignette(
    case_path: Path,
    pat_early: V6Patient,
    targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    *,
    cutoff_day: float,
    extra_future_actions: tuple[V6ActionEvent, ...] = (),
) -> str:
    """只使用 day <= cutoff_day 的已结构化可排名信息构造给 LLM 的中性临床摘要，严防任何诊断/结局/未来值泄漏。"""
    raw = json.loads(case_path.read_text(encoding="utf-8"))
    demo = raw.get("demographics") or raw.get("patient") or {}
    age_s = str(demo.get("age", pat_early.age_years if pat_early.age_years is not None else "unknown"))
    sex_s = str(demo.get("sex", "unknown"))

    lines: list[str] = [
        f"Patient demographics: age={age_s}, sex={sex_s}",
        f"Timeline convention: day 0 = presentation/admission. All observations below are restricted to day <= {cutoff_day:g}.",
    ]
    if pat_early.reported_onset_h is not None:
        lines.append(f"Reported symptom onset: day {pat_early.reported_onset_h / 24.0:g}")

    if pat_early.exposures:
        lines.append("\nDrug / toxic exposures (known by cutoff):")
        for e in pat_early.exposures:
            stop_s = f"day {e.stop_h / 24.0:g}" if e.stop_h is not None else "ongoing"
            lines.append(f"  - {e.drug}: start day {e.start_h / 24.0:g}, stop {stop_s}")

    shown_actions = list(pat_early.actions) + list(extra_future_actions)
    if shown_actions:
        lines.append("\nClinical treatments / actions:")
        for a in sorted(shown_actions, key=lambda x: x.t_h):
            lines.append(f"  - day {a.t_h / 24.0:g}: {a.action_id}")

    cont_lines: list[str] = []
    bin_lines: list[str] = []
    for o in sorted(pat_early.observations, key=lambda x: (x.t_h, x.item_id)):
        it = vocab.items.get(o.item_id)
        if it is None:
            continue
        day_val = round(o.t_h / 24.0, 2)
        label = f"{it.name_en} / {it.name_ja} ({it.id})"
        if o.censor_rule is not None and o.censor_threshold is not None:
            op = ">=" if o.censor_rule == "above" else "<="
            cont_lines.append(f"  - day {day_val:g}: {label} {op} {o.censor_threshold:g} {it.unit or ''}".rstrip())
        elif it.kind == "continuous" and o.value is not None:
            cont_lines.append(f"  - day {day_val:g}: {label} = {o.value:g} {it.unit or ''}".rstrip())
        elif it.kind == "binary" and o.value is not None:
            status = "PRESENT" if float(o.value) >= 0.5 else "ABSENT"
            bin_lines.append(f"  - day {day_val:g}: {label} = {status}")

    if cont_lines:
        lines.append("\nQuantitative vitals & laboratory values (day <= cutoff):")
        lines.extend(cont_lines)
    if bin_lines:
        lines.append("\nSymptoms, physical signs, imaging & qualitative findings (day <= cutoff):")
        lines.extend(bin_lines)

    if targets:
        lines.append("\nTarget future laboratory / vital measurements to forecast (predict numeric values in the exact unit shown):")
        for tgt in targets:
            it = vocab.items[tgt.item_id]
            lines.append(
                f"  - key=\"{tgt.item_id}@day{tgt.day:g}\" | {it.name_en} / {it.name_ja} | day {tgt.day:g} | unit={tgt.unit or 'unitless'}"
            )

    return "\n".join(lines)


def build_llm_prompt(
    vignette: str,
    candidate_cards: Mapping[str, DiseaseCard],
    targets: Sequence[FutureLabTarget],
) -> str:
    """生成给干净 LLM 会话的严格 JSON 提示词（完整名单或删掉真病名单完全同构）。"""
    cand_lines = [
        f"  - {did}: {candidate_cards[did].name_en} / {candidate_cards[did].name_ja}"
        for did in sorted(candidate_cards.keys())
    ]
    cand_lines.append("  - none_fit: None of the listed diseases fit this case well / 上記のいずれにも当てはまらない")

    target_keys = [f"{t.item_id}@day{t.day:g}" for t in targets]
    schema_example = {
        "decision": "one of the disease_ids above OR 'none_fit'",
        "ranked_candidates": ["top_1_disease_id", "top_2_disease_id", "top_3_disease_id"],
        "p_none_fit": 0.10,
        "predicted_labs": {k: 0.0 for k in target_keys[:3]},
        "brief_rationale": "1-2 sentences clinical reasoning",
    }

    return (
        "You are an experienced internal medicine physician participating in a blinded clinical evaluation.\n"
        "STRICT RULES:\n"
        "1. Do NOT use any tools, do NOT read any files, do NOT search the web. Answer purely from the clinical data below.\n"
        "2. Base your diagnosis decision strictly on the candidate list below. If the true underlying condition is likely NOT in the list, set \"decision\": \"none_fit\".\n"
        "3. Predict the numeric future laboratory/vital values for EVERY requested target key in \"predicted_labs\" using the exact specified units.\n"
        "4. Output ONLY a single valid JSON object matching the schema below (no markdown fences, no extra prose).\n\n"
        "CANDIDATE DISEASE LIST:\n"
        + "\n".join(cand_lines)
        + "\n\nCLINICAL CASE DATA:\n"
        + vignette
        + "\n\nREQUIRED TARGET KEYS FOR predicted_labs:\n"
        + json.dumps(target_keys, ensure_ascii=False)
        + "\n\nOUTPUT JSON SCHEMA EXAMPLE:\n"
        + json.dumps(schema_example, ensure_ascii=False, indent=2)
    )


def parse_llm_json_response(raw_text: str) -> dict[str, Any]:
    """容错提取 LLM 输出中的 JSON 对象。"""
    s = raw_text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, flags=re.DOTALL)
    if m:
        s = m.group(1).strip()
    else:
        start = s.find("{")
        end = s.rfind("}")
        if start != -1 and end != -1 and end > start:
            s = s[start : end + 1]
    return json.loads(s)


# ---------------------------------------------------------------------------
# 5. 可替换 LLMBackend 抽象接口（export_prompts / file_replay / agy / gemini_api）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LLMCallRequest:
    request_id: str
    case_id: str
    condition: str
    repeat_idx: int
    model: str
    prompt: str
    candidate_ids: tuple[str, ...]
    target_keys: tuple[str, ...]


@dataclass(frozen=True)
class LLMCallRecord:
    request_id: str
    case_id: str
    condition: str
    repeat_idx: int
    model: str
    backend: str
    timestamp_utc: str
    prompt_sha256: str
    raw_response_text: str
    parsed_json: dict[str, Any] | None
    tool_calls_detected: bool
    parse_error: str | None = None
    elapsed_ms: float = 0.0


class LLMBackend(abc.ABC):
    """直接问大模型一侧的可替换后端接口。"""

    name: str

    @abc.abstractmethod
    def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
        raise NotImplementedError


class ExportPromptsBackend(LLMBackend):
    """仅导出干净无泄漏 prompts_bundle.jsonl，不调用任何外部模型或网络。"""

    name = "export_prompts"

    def __init__(self, out_jsonl: Path) -> None:
        self.out_jsonl = out_jsonl
        self.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
        self.out_jsonl.write_text("", encoding="utf-8")

    def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
        row = asdict(req)
        row["prompt_sha256"] = hashlib.sha256(req.prompt.encode("utf-8")).hexdigest()
        with self.out_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return LLMCallRecord(
            request_id=req.request_id,
            case_id=req.case_id,
            condition=req.condition,
            repeat_idx=req.repeat_idx,
            model=req.model,
            backend=self.name,
            timestamp_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            prompt_sha256=row["prompt_sha256"],
            raw_response_text="",
            parsed_json=None,
            tool_calls_detected=False,
            parse_error="EXPORT_ONLY_NOT_EXECUTED",
        )


class FileReplayBackend(LLMBackend):
    """从已保存的 raw_llm_responses.jsonl 回放原样回答并重新解析、审计和算分。"""

    name = "file_replay"

    def __init__(self, responses_jsonl: Path) -> None:
        self.records: dict[str, dict[str, Any]] = {}
        for line in responses_jsonl.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            self.records[str(obj["request_id"])] = obj

    def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
        p_hash = hashlib.sha256(req.prompt.encode("utf-8")).hexdigest()
        rec = self.records.get(req.request_id)
        if rec is None:
            return LLMCallRecord(
                request_id=req.request_id,
                case_id=req.case_id,
                condition=req.condition,
                repeat_idx=req.repeat_idx,
                model=req.model,
                backend=self.name,
                timestamp_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                prompt_sha256=p_hash,
                raw_response_text="",
                parsed_json=None,
                tool_calls_detected=False,
                parse_error=f"MISSING_REPLAY_RECORD:{req.request_id}",
            )
        raw_text = str(rec.get("raw_response_text", ""))
        tool_flag = bool(rec.get("tool_calls_detected", False))
        parsed: dict[str, Any] | None = None
        err: str | None = None
        try:
            parsed = parse_llm_json_response(raw_text)
        except Exception as exc:
            err = f"JSON_PARSE_ERROR: {exc}"
        return LLMCallRecord(
            request_id=req.request_id,
            case_id=req.case_id,
            condition=req.condition,
            repeat_idx=req.repeat_idx,
            model=str(rec.get("model") or req.model),
            backend=f"{self.name}({rec.get('backend', 'recorded')})",
            timestamp_utc=str(rec.get("timestamp_utc") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
            prompt_sha256=str(rec.get("prompt_sha256") or p_hash),
            raw_response_text=raw_text,
            parsed_json=parsed,
            tool_calls_detected=tool_flag,
            parse_error=err,
            elapsed_ms=float(rec.get("elapsed_ms", 0.0)),
        )


class AgyCLIBackend(LLMBackend):
    """通过 agy CLI 开独立无上下文会话（固定空目录、UTF-8 编码、不带 --new-project、超长切 stream-json）。"""

    name = "agy"
    MAX_WIN_CMD_CHARS: int = 28000  # 低于 Windows CreateProcessW 32767 上限，留出参数与转义余量

    def __init__(
        self,
        timeout_s: int = 180,
        agy_bin: str = "agy",
        work_dir: Path | None = None,
    ) -> None:
        self.timeout_s = timeout_s
        self.agy_bin = agy_bin
        self.work_dir = work_dir or (Path(tempfile.gettempdir()) / "vesmed_agy_clean_cwd")

    def _ensure_clean_work_dir(self) -> Path:
        """确保固定工作目录存在且为空，避免加载仓库 AGENTS.md，也不使用 --new-project 留痕。"""
        wd = Path(self.work_dir)
        wd.mkdir(parents=True, exist_ok=True)
        existing = list(wd.iterdir())
        if existing:
            raise RuntimeError(
                f"AgyCLIBackend clean work_dir is not empty ({wd}): {[p.name for p in existing[:5]]}"
            )
        return wd

    @staticmethod
    def _build_stream_json_stdin(prompt: str) -> str:
        """超长提示词走 agy --input-format stream-json（NDJSON），完整传字、不截断。"""
        msg = {
            "type": "user",
            "message": {
                "role": "user",
                "content": [{"type": "text", "text": prompt}],
            },
        }
        return json.dumps(msg, ensure_ascii=False) + "\n"

    @staticmethod
    def _parse_json_stdout(stdout: str) -> tuple[str, bool, str | None]:
        """解析 agy --output-format json 顶层返回（response / status / denied_actions / tool_calls）。"""
        outer = json.loads(stdout)
        if not isinstance(outer, dict):
            return stdout, False, "AGY_JSON_NOT_OBJECT"
        raw_text = str(
            outer.get("response")
            if outer.get("response") is not None
            else (outer.get("result") or outer.get("text") or "")
        )
        tool_events = outer.get("tool_calls") or outer.get("tool_uses") or []
        denied = outer.get("denied_actions") or []
        tool_detected = bool(tool_events) or bool(denied)
        status = outer.get("status")
        if status is not None and str(status).lower() not in ("ok", "success", "completed", "done"):
            return raw_text, tool_detected, f"AGY_STATUS_{status}"
        if not raw_text.strip():
            return raw_text, tool_detected, "AGY_EMPTY_RESPONSE"
        return raw_text, tool_detected, None

    @staticmethod
    def _parse_stream_json_stdout(stdout: str) -> tuple[str, bool, str | None]:
        """解析 agy --output-format stream-json 的 NDJSON 流，提取最终 response 并审计工具调用。"""
        raw_text = ""
        tool_detected = False
        final_status: str | None = None
        parsed_any = False

        for line in stdout.splitlines():
            s = line.strip()
            if not s:
                continue
            try:
                ev = json.loads(s)
            except json.JSONDecodeError:
                continue
            if not isinstance(ev, dict):
                continue
            parsed_any = True
            if ev.get("tool_calls") or ev.get("tool_uses") or ev.get("denied_actions"):
                tool_detected = True
            if str(ev.get("type", "")).lower() in ("tool_use", "tool_call", "function_call"):
                tool_detected = True
            if ev.get("response") is not None:
                raw_text = str(ev["response"])
            elif ev.get("result") is not None:
                raw_text = str(ev["result"])
            elif ev.get("type") == "assistant":
                msg = ev.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("content"), list):
                    chunks = [str(c.get("text", "")) for c in msg["content"] if isinstance(c, dict) and c.get("type") == "text"]
                    if chunks:
                        raw_text = "".join(chunks)
            status = ev.get("status")
            if status is not None:
                final_status = str(status)

        if not parsed_any:
            return stdout, tool_detected, "AGY_STREAM_NO_JSON"
        if final_status is not None and final_status.lower() not in ("ok", "success", "completed", "done"):
            return raw_text, tool_detected, f"AGY_STREAM_STATUS_{final_status}"
        if not raw_text.strip():
            return raw_text, tool_detected, "AGY_STREAM_EMPTY_RESPONSE"
        return raw_text, tool_detected, None

    def _build_command_and_stdin(self, req: LLMCallRequest) -> tuple[list[str], str | None, bool]:
        """构造命令行；若预估命令行超 Windows 32767 字符限制则切 stream-json 经 UTF-8 stdin 传递，绝不截断。"""
        base_overhead = len(self.agy_bin) + len(req.model) + 128
        use_stream_json = (len(req.prompt) + base_overhead) > self.MAX_WIN_CMD_CHARS
        if not use_stream_json:
            cmd = [
                self.agy_bin,
                "-p",
                req.prompt,
                "--disable-slash-commands",
                "--model",
                req.model,
                "--output-format",
                "json",
            ]
            return cmd, None, False

        cmd = [
            self.agy_bin,
            "--disable-slash-commands",
            "--model",
            req.model,
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
        ]
        return cmd, self._build_stream_json_stdin(req.prompt), True

    def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
        p_hash = hashlib.sha256(req.prompt.encode("utf-8")).hexdigest()
        t0 = time.perf_counter()
        tool_detected = False
        raw_text = ""
        parse_err: str | None = None
        parsed_json: dict[str, Any] | None = None

        try:
            clean_cwd = self._ensure_clean_work_dir()
            cmd, stdin_payload, use_stream_json = self._build_command_and_stdin(req)
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "utf-8"

            run_kwargs: dict[str, Any] = {
                "capture_output": True,
                "timeout": self.timeout_s,
                "cwd": str(clean_cwd),
                "encoding": "utf-8",
                "errors": "replace",
                "env": env,
            }
            if stdin_payload is not None:
                run_kwargs["input"] = stdin_payload
            else:
                run_kwargs["stdin"] = subprocess.DEVNULL

            proc = subprocess.run(cmd, **run_kwargs)
            stdout = proc.stdout or ""
            if proc.returncode != 0:
                stderr_snip = (proc.stderr or "").strip()[:300]
                stdout_snip = stdout.strip()[:200]
                detail = stderr_snip or stdout_snip or "no stderr/stdout"
                raw_text = stdout
                parse_err = f"AGY_EXIT_{proc.returncode}: {detail}"
            else:
                if use_stream_json:
                    raw_text, tool_detected, status_err = self._parse_stream_json_stdout(stdout)
                else:
                    raw_text, tool_detected, status_err = self._parse_json_stdout(stdout)
                if status_err is not None:
                    parse_err = status_err
                else:
                    try:
                        parsed_json = parse_llm_json_response(raw_text)
                    except Exception as exc:
                        parse_err = f"PARSE_ERROR: {exc}"
        except subprocess.TimeoutExpired as exc:
            parse_err = f"AGY_TIMEOUT_{self.timeout_s}s: {exc}"
        except Exception as exc:
            parse_err = f"AGY_INVOKE_ERROR: {type(exc).__name__}: {exc}"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return LLMCallRecord(
            request_id=req.request_id,
            case_id=req.case_id,
            condition=req.condition,
            repeat_idx=req.repeat_idx,
            model=req.model,
            backend=self.name,
            timestamp_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            prompt_sha256=p_hash,
            raw_response_text=raw_text,
            parsed_json=parsed_json,
            tool_calls_detected=tool_detected,
            parse_error=parse_err,
            elapsed_ms=round(elapsed_ms, 2),
        )


class GeminiAPIBackend(LLMBackend):
    """标准库 urllib 直调 Google Gemini REST API（零项目上下文，零工具定义，需 GEMINI_API_KEY）。"""

    name = "gemini_api"

    def __init__(self, api_key: str | None = None, temperature: float = 0.7, timeout_s: int = 120) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self.temperature = temperature
        self.timeout_s = timeout_s
        if not self.api_key:
            raise RuntimeError("GeminiAPIBackend requires GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable.")

    def invoke(self, req: LLMCallRequest) -> LLMCallRecord:
        p_hash = hashlib.sha256(req.prompt.encode("utf-8")).hexdigest()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{req.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "contents": [{"role": "user", "parts": [{"text": req.prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
            },
        }
        http_req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        raw_text = ""
        parsed_json: dict[str, Any] | None = None
        parse_err: str | None = None
        try:
            with urllib.request.urlopen(http_req, timeout=self.timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            cands = body.get("candidates") or []
            if cands:
                parts = cands[0].get("content", {}).get("parts", [])
                raw_text = "".join(str(pt.get("text", "")) for pt in parts)
            parsed_json = parse_llm_json_response(raw_text)
        except Exception as exc:
            parse_err = f"GEMINI_API_ERROR: {exc}"
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return LLMCallRecord(
            request_id=req.request_id,
            case_id=req.case_id,
            condition=req.condition,
            repeat_idx=req.repeat_idx,
            model=req.model,
            backend=self.name,
            timestamp_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            prompt_sha256=p_hash,
            raw_response_text=raw_text,
            parsed_json=parsed_json,
            tool_calls_detected=False,
            parse_error=parse_err,
            elapsed_ms=round(elapsed_ms, 2),
        )


def _extract_predicted_labs_map(parsed_json: dict[str, Any] | None) -> dict[tuple[str, float], float | None]:
    out: dict[tuple[str, float], float | None] = {}
    if not isinstance(parsed_json, dict):
        return out
    labs = parsed_json.get("predicted_labs")
    if not isinstance(labs, dict):
        return out
    for k, v in labs.items():
        m = re.match(r"^([a-z0-9_]+)@day(-?[0-9]+(?:\.[0-9]+)?)$", str(k).strip())
        if not m:
            continue
        iid = m.group(1)
        day_f = float(m.group(2))
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)):
            out[(iid, day_f)] = float(v)
        else:
            out[(iid, day_f)] = None
    return out


# ---------------------------------------------------------------------------
# 6. 汇总统计与胜负判定（噪声底 = 直接问同一大模型两遍之间的自身出入）
# ---------------------------------------------------------------------------


def evaluate_suite(
    entries: Sequence[BenchmarkCaseEntry],
    *,
    llm_backend: LLMBackend,
    llm_model: str = "gemini-4-neon-high",
    llm_repeats: int = 2,
    reveal_future_actions: bool = False,
    out_dir: Path | None = None,
    verify_freeze: bool = True,
    max_consecutive_failures: int = 3,
) -> dict[str, Any]:
    """运行完整双臂对照评测（冻结 V6 + 可替换 LLMBackend），保存全部原样记录并计算胜负判定。"""
    freeze_ok, freeze_errs = (verify_manifest(DEFAULT_MANIFEST_PATH) if verify_freeze else (True, []))
    if verify_freeze and not freeze_ok:
        raise RuntimeError(f"Frozen V6 verification failed: {freeze_errs}")

    vocab = load_v6_vocab()
    cards = load_all_cards(V6_CARDS_DIR, vocab)

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        raw_llm_path = out_dir / "raw_llm_responses.jsonl"
        raw_llm_path.write_text("", encoding="utf-8")
    else:
        raw_llm_path = None

    v6_results: list[dict[str, Any]] = []
    llm_case_summaries: list[dict[str, Any]] = []
    all_llm_records: list[LLMCallRecord] = []

    is_export_only = (llm_backend.name == "export_prompts")
    consecutive_failures = 0
    failed_records: list[dict[str, Any]] = []
    failed_case_ids: set[str] = set()
    aborted_early = False
    abort_reason: str | None = None

    for entry in entries:
        if aborted_early:
            break
        pat_full = load_patient_from_case_json(entry.path, vocab)
        pat_early = load_patient_from_case_json(entry.path, vocab, cutoff_day=entry.cutoff_day)
        targets = extract_future_targets(pat_full, vocab, entry.cutoff_day, entry.horizon_end_day)
        cutoff_h = entry.cutoff_day * 24.0
        end_h = entry.horizon_end_day * 24.0
        extra_acts = (
            tuple(a for a in pat_full.actions if cutoff_h + 1e-9 < a.t_h <= end_h + 1e-9)
            if reveal_future_actions
            else ()
        )

        # 名单内病例跑 full_deck + leave_one_out 两种条件；天然名单外病例只跑 full_deck（它本身就是名单外）
        conditions = ["full_deck", "leave_one_out"] if (entry.true_leaf and entry.true_leaf in cards) else ["full_deck"]

        for cond in conditions:
            if aborted_early:
                break
            v6_res = run_v6_on_case(
                entry, cards, vocab, condition=cond, reveal_future_actions=reveal_future_actions
            )
            v6_results.append(asdict(v6_res))

            cand_cards = (
                {k: v for k, v in cards.items() if k != entry.true_leaf}
                if (cond == "leave_one_out" and entry.true_leaf)
                else dict(cards)
            )
            vignette = build_clean_vignette(
                entry.path,
                pat_early,
                targets,
                vocab,
                cutoff_day=entry.cutoff_day,
                extra_future_actions=extra_acts,
            )
            prompt = build_llm_prompt(vignette, cand_cards, targets)
            target_keys = tuple(f"{t.item_id}@day{t.day:g}" for t in targets)

            rep_records: list[LLMCallRecord] = []
            rep_pred_maps: list[dict[tuple[str, float], float | None]] = []
            rep_scores_bath: list[TrajectoryScoreSummary] = []
            rep_scores_all: list[TrajectoryScoreSummary] = []
            rep_decisions: list[str] = []

            for r_idx in range(1, llm_repeats + 1):
                req_id = f"{entry.case_id}__{cond}__r{r_idx}"
                req = LLMCallRequest(
                    request_id=req_id,
                    case_id=entry.case_id,
                    condition=cond,
                    repeat_idx=r_idx,
                    model=llm_model,
                    prompt=prompt,
                    candidate_ids=tuple(sorted(cand_cards.keys())),
                    target_keys=target_keys,
                )
                rec = llm_backend.invoke(req)
                all_llm_records.append(rec)
                rep_records.append(rec)
                if raw_llm_path is not None:
                    with raw_llm_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")

                if rec.parsed_json is not None and rec.parse_error is None and not rec.tool_calls_detected:
                    consecutive_failures = 0
                    pmap = _extract_predicted_labs_map(rec.parsed_json)
                    rep_pred_maps.append(pmap)
                    rep_scores_bath.append(score_trajectory_predictions(targets, pmap, vocab, bathtub_only=True))
                    rep_scores_all.append(score_trajectory_predictions(targets, pmap, vocab, bathtub_only=False))
                    rep_decisions.append(str(rec.parsed_json.get("decision") or "").strip())
                elif not is_export_only:
                    consecutive_failures += 1
                    reason = rec.parse_error or ("TOOL_CALLS_DETECTED" if rec.tool_calls_detected else "EMPTY_PARSED_JSON")
                    failed_case_ids.add(entry.case_id)
                    failed_records.append({
                        "request_id": rec.request_id,
                        "case_id": rec.case_id,
                        "condition": rec.condition,
                        "repeat_idx": rec.repeat_idx,
                        "reason": reason,
                    })
                    if max_consecutive_failures > 0 and consecutive_failures >= max_consecutive_failures:
                        aborted_early = True
                        abort_reason = (
                            f"Aborted after {consecutive_failures} consecutive LLM call failures "
                            f"(last request={rec.request_id}, reason={reason})"
                        )
                        break

            valid_bath_stes = [s.ste_mean_item_weighted for s in rep_scores_bath if s.ste_mean_item_weighted is not None]
            valid_all_stes = [s.ste_mean_item_weighted for s in rep_scores_all if s.ste_mean_item_weighted is not None]
            self_diff_bath = compute_pairwise_self_disagreement(targets, rep_pred_maps, vocab, bathtub_only=True)
            self_diff_all = compute_pairwise_self_disagreement(targets, rep_pred_maps, vocab, bathtub_only=False)
            rej_flags = [d == "none_fit" for d in rep_decisions]
            rej_flip = (len(set(rej_flags)) > 1) if len(rej_flags) >= 2 else None

            llm_case_summaries.append({
                "case_id": entry.case_id,
                "condition": cond,
                "true_leaf": entry.true_leaf,
                "n_repeats_requested": llm_repeats,
                "n_repeats_attempted": len(rep_records),
                "n_repeats_valid": len(rep_decisions),
                "n_repeats_failed": 0 if is_export_only else (len(rep_records) - len(rep_decisions)),
                "tool_violations": sum(1 for r in rep_records if r.tool_calls_detected),
                "decisions": rep_decisions,
                "reject_rate": (sum(rej_flags) / len(rej_flags)) if rej_flags else None,
                "reject_flipped_across_repeats": rej_flip,
                "ste_bathtub_mean": float(np.mean(valid_bath_stes)) if valid_bath_stes else None,
                "ste_all_mean": float(np.mean(valid_all_stes)) if valid_all_stes else None,
                "self_disagreement_bathtub": self_diff_bath,
                "self_disagreement_all": self_diff_all,
                "per_repeat_ste_bathtub": valid_bath_stes,
            })

    # --- 全集聚合 ---
    def _mean_non_null(vals: Sequence[float | None]) -> float | None:
        xs = [float(v) for v in vals if v is not None]
        return float(np.mean(xs)) if xs else None

    v6_full = [r for r in v6_results if r["condition"] == "full_deck"]
    v6_in_full = [r for r in v6_full if r["true_leaf"] is not None]
    v6_out_or_loo = [
        r for r in v6_results
        if (r["condition"] == "leave_one_out") or (r["condition"] == "full_deck" and r["true_leaf"] is None)
    ]

    v6_ste_bath_open = _mean_non_null([r["traj_bathtub_open"]["ste_mean_item_weighted"] for r in v6_full if r["traj_bathtub_open"]])
    v6_ste_all_open = _mean_non_null([r["traj_all_open"]["ste_mean_item_weighted"] for r in v6_full if r["traj_all_open"]])
    v6_ste_bath_indeck = _mean_non_null([r["traj_bathtub_indeck"]["ste_mean_item_weighted"] for r in v6_full if r["traj_bathtub_indeck"]])
    v6_fpr_reject = (sum(1 for r in v6_in_full if r["rejected"]) / len(v6_in_full)) if v6_in_full else None
    v6_tpr_reject = (sum(1 for r in v6_out_or_loo if r["rejected"]) / len(v6_out_or_loo)) if v6_out_or_loo else None
    v6_j_reject = (v6_tpr_reject - v6_fpr_reject) if (v6_tpr_reject is not None and v6_fpr_reject is not None) else None

    llm_full = [r for r in llm_case_summaries if r["condition"] == "full_deck"]
    llm_in_full = [r for r in llm_full if r["true_leaf"] is not None]
    llm_out_or_loo = [
        r for r in llm_case_summaries
        if (r["condition"] == "leave_one_out") or (r["condition"] == "full_deck" and r["true_leaf"] is None)
    ]

    llm_ste_bath = _mean_non_null([r["ste_bathtub_mean"] for r in llm_full])
    llm_ste_all = _mean_non_null([r["ste_all_mean"] for r in llm_full])
    llm_self_point_bath = _mean_non_null([r["self_disagreement_bathtub"] for r in llm_full])

    # 各轮次全局均值之极差（score-level variance）
    per_round_bath: list[float] = []
    for r_i in range(llm_repeats):
        vals_r = [
            r["per_repeat_ste_bathtub"][r_i]
            for r in llm_full
            if len(r["per_repeat_ste_bathtub"]) > r_i
        ]
        if vals_r:
            per_round_bath.append(float(np.mean(vals_r)))
    llm_score_range_bath = (max(per_round_bath) - min(per_round_bath)) if len(per_round_bath) >= 2 else None
    noise_floor_bath = (
        max(v for v in (llm_self_point_bath, llm_score_range_bath) if v is not None)
        if any(v is not None for v in (llm_self_point_bath, llm_score_range_bath))
        else None
    )

    llm_fpr_reject = _mean_non_null([r["reject_rate"] for r in llm_in_full])
    llm_tpr_reject = _mean_non_null([r["reject_rate"] for r in llm_out_or_loo])
    llm_j_reject = (llm_tpr_reject - llm_fpr_reject) if (llm_tpr_reject is not None and llm_fpr_reject is not None) else None
    flip_vals = [1.0 if r["reject_flipped_across_repeats"] else 0.0 for r in llm_case_summaries if r["reject_flipped_across_repeats"] is not None]
    llm_reject_flip_rate = float(np.mean(flip_vals)) if flip_vals else None

    traj_verdict = "NOT_EVALUATED_LLM_PENDING"
    if v6_ste_bath_open is not None and llm_ste_bath is not None and noise_floor_bath is not None:
        margin = llm_ste_bath - v6_ste_bath_open
        if margin > noise_floor_bath:
            traj_verdict = "WIN"
        elif -margin > noise_floor_bath:
            traj_verdict = "LOSS"
        else:
            traj_verdict = "TIE_WITHIN_LLM_VARIANCE"

    if aborted_early:
        traj_verdict = "ABORTED_LLM_FAILURES"
    elif len(failed_records) > 0 and llm_ste_bath is None:
        traj_verdict = "FAILED_ALL_LLM_CALLS"

    manifest_meta = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8")) if DEFAULT_MANIFEST_PATH.exists() else {}

    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frozen_v6_verified": freeze_ok,
        "frozen_v6_core_sha256": manifest_meta.get("summary_digests", {}).get("v6_core_code_cards_weights_sha256"),
        "llm_backend": llm_backend.name,
        "llm_model": llm_model,
        "llm_repeats": llm_repeats,
        "reveal_future_actions": reveal_future_actions,
        "n_cases": len(entries),
        "llm_failure_summary": {
            "total_calls_attempted": len(all_llm_records),
            "failed_calls": len(failed_records),
            "failed_cases_count": len(failed_case_ids),
            "failed_case_ids": sorted(failed_case_ids),
            "max_consecutive_failures_limit": max_consecutive_failures,
            "aborted_early": aborted_early,
            "abort_reason": abort_reason,
            "failed_records": failed_records,
        },
        "aggregate": {
            "v6_primary_ste_bathtub_open": v6_ste_bath_open,
            "v6_primary_ste_all_open": v6_ste_all_open,
            "v6_primary_ste_bathtub_indeck_only": v6_ste_bath_indeck,
            "v6_secondary_fpr_reject_in_deck": v6_fpr_reject,
            "v6_secondary_tpr_reject_out_or_loo": v6_tpr_reject,
            "v6_secondary_youden_j": v6_j_reject,
            "llm_primary_ste_bathtub": llm_ste_bath,
            "llm_primary_ste_all": llm_ste_all,
            "llm_self_disagreement_point_bathtub": llm_self_point_bath,
            "llm_self_disagreement_score_range_bathtub": llm_score_range_bath,
            "llm_primary_noise_floor_bathtub": noise_floor_bath,
            "llm_secondary_fpr_reject_in_deck": llm_fpr_reject,
            "llm_secondary_tpr_reject_out_or_loo": llm_tpr_reject,
            "llm_secondary_youden_j": llm_j_reject,
            "llm_secondary_reject_flip_rate": llm_reject_flip_rate,
            "primary_verdict_v6_vs_llm": traj_verdict,
        },
        "v6_case_results": v6_results,
        "llm_case_results": llm_case_summaries,
    }

    if out_dir is not None:
        (out_dir / "benchmark_summary.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return report


def format_markdown_report(report: Mapping[str, Any]) -> str:
    """将评测汇总格式化为易于内科医生与工程审阅的 Markdown 表。"""
    agg = report["aggregate"]
    fail = report.get("llm_failure_summary") or {}
    n_fail_calls = int(fail.get("failed_calls", 0))
    n_fail_cases = int(fail.get("failed_cases_count", 0))
    aborted = bool(fail.get("aborted_early", False))

    lines: list[str] = []
    if aborted:
        lines.append(
            f"> **[FAILED / ABORTED] LLM 调用失败 {n_fail_calls} 次（涉及 {n_fail_cases} 例病例），"
            f"因连续失败达到 {fail.get('max_consecutive_failures_limit', 3)} 次提前中止！本报告不完整，不可当作正常结果。**"
        )
        lines.append("")
    elif n_fail_calls > 0:
        lines.append(
            f"> **[WARNING / FAILURES] LLM 调用存在 {n_fail_calls} 次失败（涉及 {n_fail_cases} 例病例，"
            f"共尝试 {fail.get('total_calls_attempted', 0)} 次）！本报告含失败记录，不可当作完整正常结果。**"
        )
        lines.append("")

    lines.extend([
        "# VeSMed 逐步揭晓对照评测报告（冻结 V6 vs 直接问大模型）",
        "",
        f"- 生成时间 (UTC)：`{report['generated_at_utc']}`",
        f"- 冻结 V6 校验：`{'PASS' if report['frozen_v6_verified'] else 'FAIL'}`（`v6_core_sha256={report['frozen_v6_core_sha256']}`）",
        f"- LLM 后端：`{report['llm_backend']}` | 模型：`{report['llm_model']}` | 每题重复次数：`{report['llm_repeats']}`",
        f"- 病例数：`{report['n_cases']}` | 是否提前揭示未来处置：`{report['reveal_future_actions']}`",
        "",
        "## 1. 总表",
        "",
        "| 指标 | 冻结 V6 | 直接问大模型（均值） | 大模型两遍自身出入（Noise Floor） | 判定 |",
        "|---|---:|---:|---:|---|",
        f"| 主项：共享浴缸化验轨迹误差 STE（越低越好） | {_fmt(agg['v6_primary_ste_bathtub_open'])} | {_fmt(agg['llm_primary_ste_bathtub'])} | {_fmt(agg['llm_primary_noise_floor_bathtub'])} | {agg['primary_verdict_v6_vs_llm']} |",
        f"| 主项参考：全词表连续化验 STE | {_fmt(agg['v6_primary_ste_all_open'])} | {_fmt(agg['llm_primary_ste_all'])} | — | — |",
        f"| 主项参考：冻结 V6 纯在库条件顺推 STE | {_fmt(agg['v6_primary_ste_bathtub_indeck_only'])} | — | — | — |",
        f"| 第二项：名单外/删答案正确拒答率 TPR | {_fmt_pct(agg['v6_secondary_tpr_reject_out_or_loo'])} | {_fmt_pct(agg['llm_secondary_tpr_reject_out_or_loo'])} | 翻转率 {_fmt_pct(agg['llm_secondary_reject_flip_rate'])} | — |",
        f"| 第二项：名单内误拒答率 FPR | {_fmt_pct(agg['v6_secondary_fpr_reject_in_deck'])} | {_fmt_pct(agg['llm_secondary_fpr_reject_in_deck'])} | — | — |",
        f"| 第二项：净拒答辨别度 Youden's J (TPR - FPR) | {_fmt(agg['v6_secondary_youden_j'])} | {_fmt(agg['llm_secondary_youden_j'])} | — | — |",
        "",
    ])

    if n_fail_calls > 0:
        lines.append("## 失败调用明细")
        lines.append("")
        if fail.get("abort_reason"):
            lines.append(f"- 中止原因：`{fail['abort_reason']}`")
        for fr in fail.get("failed_records", []):
            lines.append(f"- `{fr['request_id']}`: `{fr['reason']}`")
        lines.append("")

    lines.extend([
        "## 2. 逐例明细（冻结 V6 侧）",
        "",
        "| Case ID | 条件 | 真病 (`true_leaf`) | V6 判决 | V6 Top-1 (概率) | P(unknown) | 浴缸目标点 (项) | 浴缸 STE (open) | 方向命中 | 对数项 GMFE | 耗时 ms |",
        "|---|---|---|---|---|---:|---|---:|---:|---:|---:|",
    ])
    for r in report["v6_case_results"]:
        tb = r["traj_bathtub_open"] or {}
        n_t = tb.get("n_targets", 0)
        n_i = tb.get("n_items", 0)
        lines.append(
            f"| `{r['case_id']}` | `{r['condition']}` | `{r['true_leaf'] or 'OUT_OF_DECK'}` | `{r['verdict']}` | "
            f"`{r['top_leaf']}` ({r['top_leaf_prob']:.1%}) | {r['p_unknown']:.1%} | {n_t} ({n_i}) | "
            f"{_fmt(tb.get('ste_mean_item_weighted'))} | {_fmt_pct(tb.get('direction_accuracy'))} | "
            f"{_fmt(tb.get('log_items_gmfe'))} | {r['elapsed_ms']:.1f} |"
        )
    return "\n".join(lines) + "\n"


def _fmt(v: float | None) -> str:
    return "—" if v is None else f"{v:.3f}"


def _fmt_pct(v: float | None) -> str:
    return "—" if v is None else f"{v:.1%}"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Progressive disclosure benchmark: Frozen V6 vs Direct LLM.")
    ap.add_argument("--manifest", type=Path, default=None, help="JSON manifest listing cases & ground-truth labels")
    ap.add_argument("--cases-dir", type=Path, default=None, help="Directory of case JSON files")
    ap.add_argument("--case", type=Path, action="append", default=[], help="Single case JSON path (repeatable)")
    ap.add_argument("--cutoff-day", type=float, default=1.0, help="Early disclosure cutoff day (default 1.0)")
    ap.add_argument("--horizon-end-day", type=float, default=7.0, help="Future lab forecast end day (default 7.0)")
    ap.add_argument("--reveal-future-actions", action="store_true", help="Reveal scheduled actions after cutoff_day")
    ap.add_argument(
        "--llm-backend",
        choices=("export_prompts", "file_replay", "agy", "gemini_api"),
        default="export_prompts",
        help="Backend for direct LLM arm",
    )
    ap.add_argument("--llm-model", type=str, default="gemini-4-neon-high", help="Model identifier for direct LLM arm")
    ap.add_argument("--llm-repeats", type=int, default=2, help="Number of independent repeats per condition (min 2)")
    ap.add_argument("--replay-jsonl", type=Path, default=None, help="Path to raw_llm_responses.jsonl for file_replay")
    ap.add_argument(
        "--agy-cwd",
        type=Path,
        default=None,
        help="Fixed empty working directory for agy backend (defaults to <temp>/vesmed_agy_clean_cwd)",
    )
    ap.add_argument(
        "--max-consecutive-failures",
        type=int,
        default=3,
        help="Abort early with non-zero exit code after N consecutive LLM call failures (default 3)",
    )
    ap.add_argument("--out-dir", type=Path, required=True, help="Output directory for summaries, prompts & raw logs")
    ap.add_argument("--skip-freeze-check", action="store_true", help="Skip frozen_v6_manifest.json SHA256 verification")
    args = ap.parse_args(argv)

    if args.llm_repeats < 2:
        ap.error("--llm-repeats must be >= 2 to measure LLM self-disagreement noise floor.")

    entries = load_case_entries(
        manifest_path=args.manifest,
        cases_dir=args.cases_dir,
        case_paths=args.case,
        default_cutoff_day=args.cutoff_day,
        default_horizon_end_day=args.horizon_end_day,
    )

    if args.llm_backend == "export_prompts":
        backend: LLMBackend = ExportPromptsBackend(args.out_dir / "prompts_bundle.jsonl")
    elif args.llm_backend == "file_replay":
        if args.replay_jsonl is None:
            ap.error("--replay-jsonl is required when --llm-backend=file_replay")
        backend = FileReplayBackend(args.replay_jsonl)
    elif args.llm_backend == "agy":
        backend = AgyCLIBackend(work_dir=args.agy_cwd)
    else:
        backend = GeminiAPIBackend()

    report = evaluate_suite(
        entries,
        llm_backend=backend,
        llm_model=args.llm_model,
        llm_repeats=args.llm_repeats,
        reveal_future_actions=args.reveal_future_actions,
        out_dir=args.out_dir,
        verify_freeze=not args.skip_freeze_check,
        max_consecutive_failures=args.max_consecutive_failures,
    )
    md = format_markdown_report(report)
    (args.out_dir / "benchmark_report.md").write_text(md, encoding="utf-8")
    print(md)

    fail_summary = report.get("llm_failure_summary") or {}
    if fail_summary.get("aborted_early"):
        print(f"ERROR: {fail_summary.get('abort_reason')}", file=sys.stderr)
        return 2
    if int(fail_summary.get("failed_calls", 0)) > 0:
        print(
            f"ERROR: {fail_summary['failed_calls']} LLM call(s) failed across {fail_summary['failed_cases_count']} case(s).",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
