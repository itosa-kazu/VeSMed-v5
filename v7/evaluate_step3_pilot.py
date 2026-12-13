"""VeSMed Step 2 第三段：6 例练习集四线逐例并排评测脚本。

严格在冻结 v7/blocks/manifest.json 与校验 v7/frozen_v6_manifest.json 之后运行；
统一采用 benchmark_progressive.py 的逐步揭晓框架与业主四条裁定（B.1–B.4）：
  1. 晚出结果检查按结果回报日延迟揭晓（load_early_patient_with_result_delay）；
  2. 主项不给截止日后治疗（causal_cutoff）；另附给了后续治疗的参考汇总（reveal_future_actions）；
  3. 名单外病例只考「都不像」拒答，不算进主项猜化验 STE；对三张卡系统（V7 与 冻结 V6 三卡），
     真病不在三张卡里的病例同样按名单外处理（仅考拒答，不计入三卡主项 STE）；
  4. 直接问 Gemini 线只重放第一段已保存的回答记录
     （v7/step2_fix7_run/fix7_causal_live/raw_llm_responses.jsonl），绝不重新调用 agy。

四条并排线：
  - Line 1: 新架构 V7（三张试水卡 + __unknown__）+ 每例粗筛/细算/总耗时
  - Line 2: 冻结 V6（完整十张卡，正式对照底）
  - Line 3: 冻结 V6（仅保留同样三张卡，同一张名单对照）
  - Line 4: 直接问 Gemini（离线重放第一段原始回答）

用法:
  python -m v7.evaluate_step3_pilot --blocks-dir v7/blocks --out-dir v7/step3_fill_run
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from v6.schema import V6ActionEvent, V6Patient, load_all_cards, load_patient_from_case_json, load_v6_vocab
from vocab.vocab import Vocab

from .vocab_overlay import load_v7_vocab
from .benchmark_progressive import (
    OUT_OF_DECK_LABEL,
    V6_CARDS_DIR,
    BenchmarkCaseEntry,
    FileReplayBackend,
    evaluate_suite,
    extract_future_targets,
    is_in_deck_truth,
    load_case_entries,
    load_early_patient_with_result_delay,
    normalize_true_leaf,
    run_v6_on_case,
    score_trajectory_predictions,
)
from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system, verify_v7_blocks_manifest
from .engine_blocks import V7System
from .engine_inference import CoarseScreener, infer_v7
from .freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PILOT_MANIFEST = ROOT / "v7" / "pilot_practice_manifest.json"
DEFAULT_LLM_REPLAY = ROOT / "v7" / "step2_fix7_run" / "fix7_causal_live" / "raw_llm_responses.jsonl"
EXPECTED_FROZEN_V7_BUNDLE_SHA256 = "3a8dd3270e9285c6108ffc3e10372f9a2c37cb9133393884f7c77f4d68e03d33"


def _mean_or_none(vals: Sequence[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return round(sum(clean) / len(clean), 4) if clean else None


def _run_v7_on_case(
    entry: BenchmarkCaseEntry,
    system: V7System,
    screener: CoarseScreener,
    vocab: Vocab,
    *,
    condition: str = "full_deck",
    reveal_future_actions: bool = False,
) -> dict[str, Any]:
    """在单份病例的一个条件上运行 V7 推理与后验加权未来化验预测。"""
    true_leaf_norm = normalize_true_leaf(entry.true_leaf)
    in_3deck = is_in_deck_truth(true_leaf_norm) and (true_leaf_norm in system.disease_blocks)

    if condition == "leave_one_out" and in_3deck:
        active_dbs = {k: v for k, v in system.disease_blocks.items() if k != true_leaf_norm}
        active_sys = V7System(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            disease_blocks=active_dbs,
        )
        active_scr = CoarseScreener.build(active_sys, vocab)
        dropped_leaf: str | None = true_leaf_norm
    else:
        active_sys = system
        active_scr = screener
        dropped_leaf = None

    pat_full = load_patient_from_case_json(entry.path, vocab)
    pat_early, masked_delayed = load_early_patient_with_result_delay(entry.path, vocab, cutoff_day=entry.cutoff_day)
    targets = extract_future_targets(pat_full, vocab, entry.cutoff_day, entry.horizon_end_day)

    cutoff_h = entry.cutoff_day * 24.0
    end_h = entry.horizon_end_day * 24.0
    if reveal_future_actions:
        extra_acts = tuple(a for a in pat_full.actions if cutoff_h + 1e-9 < a.t_h <= end_h + 1e-9)
        pat_for_infer = V6Patient(
            case_id=pat_early.case_id,
            observations=pat_early.observations,
            exposures=pat_early.exposures,
            actions=pat_early.actions + extra_acts,
            modifiers=pat_early.modifiers,
            now_h=pat_early.now_h,
            unmapped=pat_early.unmapped,
            age_years=pat_early.age_years,
            reported_onset_h=pat_early.reported_onset_h,
            onset_inquired=pat_early.onset_inquired,
            exposure_inquired=pat_early.exposure_inquired,
        )
    else:
        pat_for_infer = pat_early

    fc_targets = tuple((t.item_id, t.day) for t in targets)
    res = infer_v7(
        active_sys,
        pat_for_infer,
        vocab,
        screener=active_scr,
        top_k_coarse=len(active_sys.disease_blocks),
        forecast_targets=fc_targets,
        enable_feedback=True,
    )

    in_deck_active = is_in_deck_truth(true_leaf_norm) and (true_leaf_norm in active_sys.disease_blocks)
    included_primary_ste = (condition == "full_deck") and in_deck_active
    rejected = (res.verdict == "expand_list")
    leaf_ok = (res.top_disease == true_leaf_norm) if in_deck_active else None
    top_parent = (
        active_sys.disease_blocks[res.top_disease].parent_group
        if res.top_disease in active_sys.disease_blocks
        else "__unknown__"
    )
    parent_ok = (top_parent == entry.true_parent) if in_deck_active else None
    false_cor = (res.verdict == "identified") and (not in_deck_active or res.top_disease != true_leaf_norm)

    traj_bath = score_trajectory_predictions(targets, res.predicted_future_labs, vocab, bathtub_only=True) if included_primary_ste else None
    traj_all = score_trajectory_predictions(targets, res.predicted_future_labs, vocab, bathtub_only=False) if included_primary_ste else None

    coarse_ms = float(res.timing_ms.get("coarse_ms", 0.0))
    fine_ms = round(
        float(res.timing_ms.get("fine_forward_ms", 0.0))
        + float(res.timing_ms.get("likelihood_ms", 0.0))
        + float(res.timing_ms.get("unknown_ms", 0.0)),
        3,
    )
    total_ms = float(res.timing_ms.get("total_ms", 0.0))

    return {
        "case_id": entry.case_id,
        "condition": condition,
        "deck_size": len(active_sys.disease_blocks),
        "dropped_leaf": dropped_leaf,
        "true_leaf": true_leaf_norm,
        "effective_truth_for_3deck": true_leaf_norm if in_3deck else OUT_OF_DECK_LABEL,
        "in_deck_for_line": in_deck_active,
        "included_in_primary_ste": included_primary_ste,
        "verdict": res.verdict,
        "top_disease": res.top_disease,
        "top_prob": round(res.top_disease_prob, 4),
        "top_parent": top_parent,
        "p_unknown": round(res.p_unknown, 4),
        "log_bf": res.log_bf_top_vs_unknown,
        "rejected": rejected,
        "leaf_top1_correct": leaf_ok,
        "parent_top1_correct": parent_ok,
        "false_coronation": false_cor,
        "masked_delayed_items": masked_delayed,
        "timing_ms": {
            "coarse_ms": round(coarse_ms, 3),
            "fine_ms": fine_ms,
            "total_ms": round(total_ms, 3),
            "raw": res.timing_ms,
        },
        "traj_bathtub_open": asdict(traj_bath) if traj_bath is not None else None,
        "traj_all_open": asdict(traj_all) if traj_all is not None else None,
    }


def _run_v6_3card_on_case(
    entry: BenchmarkCaseEntry,
    cards_3: Mapping[str, Any],
    vocab: Vocab,
    *,
    condition: str = "full_deck",
    reveal_future_actions: bool = False,
) -> dict[str, Any]:
    """在同样三张卡的冻结 V6 上评测单份病例，严格按 3 卡名单定义 in-deck / OUT_OF_DECK。"""
    true_leaf_norm = normalize_true_leaf(entry.true_leaf)
    in_3deck = is_in_deck_truth(true_leaf_norm) and (true_leaf_norm in cards_3)
    # 若真病不在三张卡中，对三卡对照线而言就是名单外（OUT_OF_DECK），只考拒答、不算主项 STE
    eff_entry = BenchmarkCaseEntry(
        path=entry.path,
        case_id=entry.case_id,
        true_leaf=true_leaf_norm if in_3deck else OUT_OF_DECK_LABEL,
        true_parent=entry.true_parent if in_3deck else None,
        label_ja_en=entry.label_ja_en,
        cutoff_day=entry.cutoff_day,
        horizon_end_day=entry.horizon_end_day,
    )
    res = run_v6_on_case(
        eff_entry,
        cards_3,
        vocab,
        condition=condition,
        reveal_future_actions=reveal_future_actions,
        v6_variant="frozen",
    )
    d = asdict(res)
    d["original_true_leaf"] = true_leaf_norm
    d["effective_truth_for_3deck"] = true_leaf_norm if in_3deck else OUT_OF_DECK_LABEL
    d["in_deck_for_line"] = in_3deck and (condition == "full_deck")
    return d


def _summarize_line(
    full_rows: Sequence[dict[str, Any]],
    loo_rows: Sequence[dict[str, Any]],
    *,
    common_3deck_case_ids: set[str],
    ste_getter,
    all_ste_getter,
    rej_getter,
    top1_getter,
    fc_getter,
    included_getter,
) -> dict[str, Any]:
    in_deck_full = [r for r in full_rows if included_getter(r)]
    ood_full = [r for r in full_rows if not included_getter(r)]
    common_full = [r for r in in_deck_full if r["case_id"] in common_3deck_case_ids]

    primary_ste = _mean_or_none([ste_getter(r) for r in in_deck_full])
    primary_ste_all = _mean_or_none([all_ste_getter(r) for r in in_deck_full])
    common_ste = _mean_or_none([ste_getter(r) for r in common_full])

    # 拒答指标：名单外病例（含全 deck 自然名单外 + LOO 删真病）
    ood_eval = list(ood_full) + list(loo_rows)
    n_ood = len(ood_eval)
    n_ood_rej = sum(1 for r in ood_eval if rej_getter(r))
    n_ood_fc = sum(1 for r in ood_eval if fc_getter(r))

    n_in = len(in_deck_full)
    n_in_rej = sum(1 for r in in_deck_full if rej_getter(r))
    n_in_top1 = sum(1 for r in in_deck_full if top1_getter(r))

    tpr_rej = round(n_ood_rej / n_ood, 4) if n_ood > 0 else None
    fpr_rej = round(n_in_rej / n_in, 4) if n_in > 0 else None
    youden = round(tpr_rej - fpr_rej, 4) if (tpr_rej is not None and fpr_rej is not None) else None

    return {
        "n_in_deck_primary": n_in,
        "n_ood_full_deck": len(ood_full),
        "n_loo": len(loo_rows),
        "primary_ste_bathtub_mean": primary_ste,
        "primary_ste_all_cont_mean": primary_ste_all,
        "common_3deck_subset_ste_bathtub_mean": common_ste,
        "in_deck_leaf_top1": f"{n_in_top1}/{n_in}",
        "ood_reject_tpr": tpr_rej,
        "ood_reject_count": f"{n_ood_rej}/{n_ood}",
        "in_deck_false_reject_fpr": fpr_rej,
        "in_deck_false_reject_count": f"{n_in_rej}/{n_in}",
        "youden_j": youden,
        "ood_false_coronation_count": f"{n_ood_fc}/{n_ood}",
    }


def run_step3_pilot_benchmark(
    *,
    blocks_dir: Path = DEFAULT_BLOCKS_DIR,
    manifest_path: Path = DEFAULT_PILOT_MANIFEST,
    llm_replay_path: Path = DEFAULT_LLM_REPLAY,
    reveal_future_actions: bool = False,
    expected_v7_bundle_sha256: str | None = None,
) -> dict[str, Any]:
    # 1. 强制校验 V7 块包指纹（含冻结 SHA256 锁定）与冻结 V6 清单指纹
    v7_ok, v7_msgs, v7_bundle = verify_v7_blocks_manifest(blocks_dir)
    if not v7_ok:
        raise RuntimeError(f"V7 blocks manifest verification failed: {v7_msgs}")
    if expected_v7_bundle_sha256 and v7_bundle != expected_v7_bundle_sha256:
        raise RuntimeError(
            f"V7 frozen bundle_sha256 mismatch: expected {expected_v7_bundle_sha256}, got {v7_bundle}"
        )
    v6_ok, v6_errs = verify_manifest(DEFAULT_MANIFEST_PATH)
    if not v6_ok:
        raise RuntimeError(f"Frozen V6 manifest verification failed: {v6_errs}")

    v7_manifest = json.loads((blocks_dir / "manifest.json").read_text(encoding="utf-8"))
    v6_manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))

    vocab = load_v7_vocab(blocks_dir)
    entries = load_case_entries(manifest_path=manifest_path)
    v7_sys = load_v7_system(blocks_dir)
    v7_scr = CoarseScreener.build(v7_sys, vocab)
    pilot_card_ids = tuple(sorted(v7_sys.disease_blocks.keys()))

    v6_cards_10 = load_all_cards(V6_CARDS_DIR, vocab)
    v6_cards_3 = {k: v6_cards_10[k] for k in pilot_card_ids if k in v6_cards_10}
    if set(v6_cards_3.keys()) != set(pilot_card_ids):
        raise RuntimeError(f"Mismatch between V7 cards {pilot_card_ids} and V6 3-card subset {sorted(v6_cards_3.keys())}")

    # 2. Line 2 (Frozen V6 10-card) + Line 4 (Direct Gemini offline replay, causal_cutoff only for replay)
    llm_failure_summary: dict[str, Any] = {}
    if not reveal_future_actions and llm_replay_path.exists():
        replay_backend = FileReplayBackend(llm_replay_path, require_prompt_sha_match=True)
        suite_10_llm = evaluate_suite(
            entries,
            llm_backend=replay_backend,
            llm_repeats=2,
            reveal_future_actions=False,
            out_dir=None,
            verify_freeze=True,
            v6_variant="frozen",
        )
        llm_failure_summary = suite_10_llm.get("llm_failure_summary") or {}
        if llm_failure_summary.get("aborted_early") or int(llm_failure_summary.get("failed_calls", 0)) > 0:
            raise RuntimeError(
                f"Offline LLM replay failed or aborted ({llm_failure_summary.get('failed_calls')} failed calls): "
                f"{llm_failure_summary.get('abort_reason') or llm_failure_summary.get('failed_records', [])[:3]}"
            )
        v6_10_rows = suite_10_llm["v6_case_results"]
        llm_rows = suite_10_llm["llm_case_results"]
        llm_summary_raw = suite_10_llm.get("aggregate", {})
    else:
        v6_10_rows = []
        for entry in entries:
            tl = normalize_true_leaf(entry.true_leaf)
            conds = ["full_deck", "leave_one_out"] if (is_in_deck_truth(tl) and tl in v6_cards_10) else ["full_deck"]
            for c in conds:
                v6_10_rows.append(
                    asdict(
                        run_v6_on_case(
                            entry, v6_cards_10, vocab, condition=c, reveal_future_actions=reveal_future_actions, v6_variant="frozen"
                        )
                    )
                )
        llm_rows = []
        llm_summary_raw = {}

    # 3. Line 1 (V7 3-card) & Line 3 (Frozen V6 3-card)
    v7_rows: list[dict[str, Any]] = []
    v6_3_rows: list[dict[str, Any]] = []
    common_3deck_ids: set[str] = set()

    for entry in entries:
        tl = normalize_true_leaf(entry.true_leaf)
        in_3deck = is_in_deck_truth(tl) and (tl in v7_sys.disease_blocks)
        if in_3deck:
            common_3deck_ids.add(entry.case_id)
        conds = ["full_deck", "leave_one_out"] if in_3deck else ["full_deck"]
        for c in conds:
            v7_rows.append(
                _run_v7_on_case(entry, v7_sys, v7_scr, vocab, condition=c, reveal_future_actions=reveal_future_actions)
            )
            v6_3_rows.append(
                _run_v6_3card_on_case(entry, v6_cards_3, vocab, condition=c, reveal_future_actions=reveal_future_actions)
            )

    # 4. 四线汇总
    v7_full = [r for r in v7_rows if r["condition"] == "full_deck"]
    v7_loo = [r for r in v7_rows if r["condition"] == "leave_one_out"]
    v6_10_full = [r for r in v6_10_rows if r["condition"] == "full_deck"]
    v6_10_loo = [r for r in v6_10_rows if r["condition"] == "leave_one_out"]
    v6_3_full = [r for r in v6_3_rows if r["condition"] == "full_deck"]
    v6_3_loo = [r for r in v6_3_rows if r["condition"] == "leave_one_out"]
    llm_full = [r for r in llm_rows if r["condition"] == "full_deck"]
    llm_loo = [r for r in llm_rows if r["condition"] == "leave_one_out"]

    sum_v7 = _summarize_line(
        v7_full,
        v7_loo,
        common_3deck_case_ids=common_3deck_ids,
        ste_getter=lambda r: (r.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
        all_ste_getter=lambda r: (r.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
        rej_getter=lambda r: bool(r.get("rejected")),
        top1_getter=lambda r: bool(r.get("leaf_top1_correct")),
        fc_getter=lambda r: bool(r.get("false_coronation")),
        included_getter=lambda r: bool(r.get("included_in_primary_ste")),
    )
    sum_v7["mean_timing_ms"] = {
        "coarse_ms": _mean_or_none([r["timing_ms"]["coarse_ms"] for r in v7_full]),
        "fine_ms": _mean_or_none([r["timing_ms"]["fine_ms"] for r in v7_full]),
        "total_ms": _mean_or_none([r["timing_ms"]["total_ms"] for r in v7_full]),
    }

    sum_v6_10 = _summarize_line(
        v6_10_full,
        v6_10_loo,
        common_3deck_case_ids=common_3deck_ids,
        ste_getter=lambda r: (r.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
        all_ste_getter=lambda r: (r.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
        rej_getter=lambda r: bool(r.get("rejected")),
        top1_getter=lambda r: bool(r.get("leaf_top1_correct")),
        fc_getter=lambda r: bool(r.get("false_coronation")),
        included_getter=lambda r: bool(r.get("included_in_primary_ste")),
    )

    sum_v6_3 = _summarize_line(
        v6_3_full,
        v6_3_loo,
        common_3deck_case_ids=common_3deck_ids,
        ste_getter=lambda r: (r.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
        all_ste_getter=lambda r: (r.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
        rej_getter=lambda r: bool(r.get("rejected")),
        top1_getter=lambda r: bool(r.get("leaf_top1_correct")),
        fc_getter=lambda r: bool(r.get("false_coronation")),
        included_getter=lambda r: bool(r.get("included_in_primary_ste")),
    )

    if llm_full:
        sum_llm = _summarize_line(
            llm_full,
            llm_loo,
            common_3deck_case_ids=common_3deck_ids,
            ste_getter=lambda r: r.get("ste_bathtub_mean"),
            all_ste_getter=lambda r: r.get("ste_all_mean"),
            rej_getter=lambda r: (r.get("reject_rate") or 0.0) >= 0.5,
            top1_getter=lambda r: (
                bool(r.get("decisions"))
                and sum(1 for d in r["decisions"] if d == r.get("true_leaf")) >= 0.5 * len(r["decisions"])
            ),
            fc_getter=lambda r: False,
            included_getter=lambda r: bool(r.get("included_in_primary_ste")),
        )
        sum_llm["self_disagreement_bathtub"] = _mean_or_none(
            [r.get("self_disagreement_bathtub") for r in llm_full if r.get("included_in_primary_ste")]
        )
        sum_llm["noise_floor_bathtub"] = llm_summary_raw.get("llm_primary_noise_floor_bathtub")
        sum_llm["suite_aggregate_fpr_reject"] = llm_summary_raw.get("llm_secondary_fpr_reject_in_deck")
        sum_llm["suite_aggregate_tpr_reject"] = llm_summary_raw.get("llm_secondary_tpr_reject_out_or_loo")
        sum_llm["suite_aggregate_youden_j"] = llm_summary_raw.get("llm_secondary_youden_j")
        try:
            rel_replay = str(llm_replay_path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
        except ValueError:
            rel_replay = str(llm_replay_path)
        sum_llm["replay_source"] = rel_replay
    else:
        sum_llm = {
            "n_in_deck_primary": 0,
            "primary_ste_bathtub_mean": None,
            "primary_ste_all_cont_mean": None,
            "common_3deck_subset_ste_bathtub_mean": None,
            "in_deck_leaf_top1": "—",
            "ood_reject_tpr": None,
            "ood_reject_count": "—",
            "in_deck_false_reject_fpr": None,
            "in_deck_false_reject_count": "—",
            "youden_j": None,
            "ood_false_coronation_count": "—",
            "replay_source": None,
            "note": "Not replayed in reveal_future_actions mode" if reveal_future_actions else "Replay file not found",
        }

    # 5. 逐例并排行（按病例顺序聚合四线 full_deck 结果）
    v7_by_cid = {r["case_id"]: r for r in v7_full}
    v6_10_by_cid = {r["case_id"]: r for r in v6_10_full}
    v6_3_by_cid = {r["case_id"]: r for r in v6_3_full}
    llm_by_cid = {r["case_id"]: r for r in llm_full}

    per_case_side_by_side: list[dict[str, Any]] = []
    for entry in entries:
        cid = entry.case_id
        r_v7 = v7_by_cid[cid]
        r_v6_10 = v6_10_by_cid[cid]
        r_v6_3 = v6_3_by_cid[cid]
        r_llm = llm_by_cid.get(cid)
        per_case_side_by_side.append({
            "case_id": cid,
            "label_ja_en": entry.label_ja_en,
            "true_leaf_10deck": normalize_true_leaf(entry.true_leaf),
            "in_3deck": cid in common_3deck_ids,
            "v7_3card": {
                "included_primary_ste": r_v7["included_in_primary_ste"],
                "top_disease": r_v7["top_disease"],
                "verdict": r_v7["verdict"],
                "p_unknown": r_v7["p_unknown"],
                "ste_bathtub": (r_v7.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
                "ste_all": (r_v7.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
                "timing_ms": r_v7["timing_ms"],
            },
            "frozen_v6_10card": {
                "included_primary_ste": r_v6_10["included_in_primary_ste"],
                "top_leaf": r_v6_10["top_leaf"],
                "verdict": r_v6_10["verdict"],
                "p_unknown": r_v6_10["p_unknown"],
                "ste_bathtub": (r_v6_10.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
                "ste_all": (r_v6_10.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
            },
            "frozen_v6_3card": {
                "included_primary_ste": r_v6_3["included_in_primary_ste"],
                "top_leaf": r_v6_3["top_leaf"],
                "verdict": r_v6_3["verdict"],
                "p_unknown": r_v6_3["p_unknown"],
                "ste_bathtub": (r_v6_3.get("traj_bathtub_open") or {}).get("ste_mean_item_weighted"),
                "ste_all": (r_v6_3.get("traj_all_open") or {}).get("ste_mean_item_weighted"),
            },
            "direct_gemini_replay": (
                {
                    "included_primary_ste": r_llm["included_in_primary_ste"],
                    "decisions": r_llm.get("decisions"),
                    "reject_rate": r_llm.get("reject_rate"),
                    "ste_bathtub": r_llm.get("ste_bathtub_mean"),
                    "ste_all": r_llm.get("ste_all_mean"),
                    "self_disagreement_bathtub": r_llm.get("self_disagreement_bathtub"),
                }
                if r_llm is not None
                else None
            ),
        })

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": "reveal_future_actions" if reveal_future_actions else "causal_cutoff",
        "v7_bundle_sha256": v7_manifest.get("bundle_sha256"),
        "frozen_v6_bundle_sha256": (v6_manifest.get("summary_digests") or {}).get("full_manifest_bundle_sha256"),
        "pilot_3card_ids": list(pilot_card_ids),
        "common_3deck_case_ids": sorted(common_3deck_ids),
        "summary": {
            "v7_3card": sum_v7,
            "frozen_v6_10card": sum_v6_10,
            "frozen_v6_3card": sum_v6_3,
            "direct_gemini_replay": sum_llm,
        },
        "per_case_side_by_side": per_case_side_by_side,
        "raw": {
            "v7_rows": v7_rows,
            "v6_10_rows": v6_10_rows,
            "v6_3_rows": v6_3_rows,
            "llm_rows": llm_rows,
            "llm_suite_aggregate": llm_summary_raw,
            "llm_failure_summary": llm_failure_summary,
        },
    }


def _fmt(v: float | None, digits: int = 3) -> str:
    if v is None:
        return "—"
    return f"{v:.{digits}f}"


def render_side_by_side_markdown(primary: dict[str, Any], ref_future: dict[str, Any] | None = None) -> str:
    s = primary["summary"]
    n_common = len(primary.get("common_3deck_case_ids") or [])
    lines = [
        "# VeSMed Step 2 第三段：6 例练习集四线逐例并排评测报告",
        "",
        f"- 生成时间 (UTC)：`{primary['generated_at_utc']}`",
        f"- V7 冻结块包指纹 (`v7/blocks/manifest.json`)：`{primary['v7_bundle_sha256']}`",
        f"- 冻结 V6 清单指纹 (`v7/frozen_v6_manifest.json`)：`{primary['frozen_v6_bundle_sha256']}`",
        f"- 三张试水卡：`{', '.join(primary['pilot_3card_ids'])}`",
        f"- 四线共同名单内病例（计入三卡主项 STE）：`{', '.join(primary['common_3deck_case_ids'])}`",
        "",
        "## 主项汇总（`causal_cutoff`：截止日后治疗未揭晓；晚出结果按回报日延迟；名单外只考拒答）",
        "",
        f"| 评测线 | 主项 STE 病例数 | 主项 STE（各线名单内） | 共同 {n_common} 例 STE（三卡子集） | 名单内叶 Top-1 | 拒答 TPR（名单外+LOO） | 误拒 FPR（名单内） | Youden's J | 假加冕 |",
        "|---|---:|---:|---:|---|---:|---:|---:|---|",
    ]
    for label, key in (
        ("新架构 V7（3 卡 + 都不像）", "v7_3card"),
        ("冻结 V6（10 卡，正式底）", "frozen_v6_10card"),
        ("冻结 V6（同 3 卡对照）", "frozen_v6_3card"),
        ("直接问 Gemini（10 卡离线重放）", "direct_gemini_replay"),
    ):
        row = s[key]
        lines.append(
            f"| {label} | {row.get('n_in_deck_primary', '—')} "
            f"| {_fmt(row.get('primary_ste_bathtub_mean'))} "
            f"| {_fmt(row.get('common_3deck_subset_ste_bathtub_mean'))} "
            f"| {row.get('in_deck_leaf_top1', '—')} "
            f"| {_fmt(row.get('ood_reject_tpr'))} ({row.get('ood_reject_count', '—')}) "
            f"| {_fmt(row.get('in_deck_false_reject_fpr'))} ({row.get('in_deck_false_reject_count', '—')}) "
            f"| {_fmt(row.get('youden_j'))} "
            f"| {row.get('ood_false_coronation_count', '—')} |"
        )

    tm = s["v7_3card"]["mean_timing_ms"]
    lines.append("")
    lines.append(
        f"- V7 平均每例用时：粗筛 `{tm['coarse_ms']} ms` | 细算 `{tm['fine_ms']} ms` | 总计 `{tm['total_ms']} ms`"
    )
    if s["direct_gemini_replay"].get("self_disagreement_bathtub") is not None:
        lines.append(
            f"- 直接问 Gemini 两遍自身出入（Noise Floor）：`{_fmt(s['direct_gemini_replay']['self_disagreement_bathtub'])}`（来源：`{s['direct_gemini_replay']['replay_source']}`）"
        )

    lines.extend([
        "",
        "## 逐例四线并排表（`causal_cutoff` 主项）",
        "",
        "| 病例 ID（真病） | 算主项 STE？（V7&V6-3 / V6-10&LLM） | 新架构 V7 (3卡)：首选 / 判决 / STE | 冻结 V6 (10卡)：首选 / 判决 / STE | 冻结 V6 (同3卡)：首选 / 判决 / STE | 直接问 Gemini (重放)：首选 / 判决 / STE | V7 耗时 (粗/细/总 ms) |",
        "|---|---|---|---|---|---|---|",
    ])
    for r in primary["per_case_side_by_side"]:
        v7 = r["v7_3card"]
        v6_10 = r["frozen_v6_10card"]
        v6_3 = r["frozen_v6_3card"]
        llm = r["direct_gemini_replay"]
        in_str = f"{'是' if v7['included_primary_ste'] else '否(OOD)'} / {'是' if v6_10['included_primary_ste'] else '否(OOD)'}"
        v7_s = f"`{v7['top_disease']}` / `{v7['verdict']}` (p_unk={v7['p_unknown']:.2f}) / {_fmt(v7['ste_bathtub'])}"
        v6_10_s = f"`{v6_10['top_leaf']}` / `{v6_10['verdict']}` (p_unk={v6_10['p_unknown']:.2f}) / {_fmt(v6_10['ste_bathtub'])}"
        v6_3_s = f"`{v6_3['top_leaf']}` / `{v6_3['verdict']}` (p_unk={v6_3['p_unknown']:.2f}) / {_fmt(v6_3['ste_bathtub'])}"
        if llm is not None:
            decs = ",".join(str(x) for x in (llm.get("decisions") or []))
            llm_s = f"`{decs}` (rej={_fmt(llm.get('reject_rate'), 2)}) / {_fmt(llm.get('ste_bathtub'))}"
        else:
            llm_s = "—"
        t_v7 = v7["timing_ms"]
        t_s = f"{t_v7['coarse_ms']:.1f} / {t_v7['fine_ms']:.1f} / {t_v7['total_ms']:.1f}"
        lines.append(
            f"| `{r['case_id']}` ({r['label_ja_en']}; `{r['true_leaf_10deck']}`) | {in_str} | {v7_s} | {v6_10_s} | {v6_3_s} | {llm_s} | {t_s} |"
        )

    if ref_future is not None:
        sr = ref_future["summary"]
        lines.extend([
            "",
            "## 参考表（`reveal_future_actions`：给了截止日后治疗，仅作参考对照）",
            "",
            f"| 评测线 | 主项 STE（各线名单内） | 共同 {n_common} 例 STE（三卡子集） |",
            "|---|---:|---:|",
            f"| 新架构 V7（3 卡） | {_fmt(sr['v7_3card']['primary_ste_bathtub_mean'])} | {_fmt(sr['v7_3card']['common_3deck_subset_ste_bathtub_mean'])} |",
            f"| 冻结 V6（10 卡） | {_fmt(sr['frozen_v6_10card']['primary_ste_bathtub_mean'])} | {_fmt(sr['frozen_v6_10card']['common_3deck_subset_ste_bathtub_mean'])} |",
            f"| 冻结 V6（同 3 卡） | {_fmt(sr['frozen_v6_3card']['primary_ste_bathtub_mean'])} | {_fmt(sr['frozen_v6_3card']['common_3deck_subset_ste_bathtub_mean'])} |",
        ])

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed Step 2 第三段 6 例练习集四线并排评测")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_PILOT_MANIFEST)
    ap.add_argument("--llm-replay", type=Path, default=DEFAULT_LLM_REPLAY)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step3_fill_run")
    ap.add_argument(
        "--expected-v7-sha",
        type=str,
        default=EXPECTED_FROZEN_V7_BUNDLE_SHA256,
        help="启动时强制校验的 V7 冻结 bundle_sha256（传空字符串可跳过指定哈希比对，但仍校验清单完整性）",
    )
    args = ap.parse_args(argv)
    exp_sha = args.expected_v7_sha.strip() or None

    primary = run_step3_pilot_benchmark(
        blocks_dir=args.blocks_dir,
        manifest_path=args.manifest,
        llm_replay_path=args.llm_replay,
        reveal_future_actions=False,
        expected_v7_bundle_sha256=exp_sha,
    )
    ref_future = run_step3_pilot_benchmark(
        blocks_dir=args.blocks_dir,
        manifest_path=args.manifest,
        llm_replay_path=args.llm_replay,
        reveal_future_actions=True,
        expected_v7_bundle_sha256=exp_sha,
    )

    payload = {"primary_causal_cutoff": primary, "reference_reveal_future_actions": ref_future}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / "pilot_side_by_side.json"
    md_path = args.out_dir / "pilot_side_by_side.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_side_by_side_markdown(primary, ref_future), encoding="utf-8")

    s = primary["summary"]
    n_common = len(primary.get("common_3deck_case_ids") or [])
    print("[Step 3 Pilot 4-Line Benchmark (causal_cutoff)]")
    for k in ("v7_3card", "frozen_v6_10card", "frozen_v6_3card", "direct_gemini_replay"):
        r = s[k]
        print(
            f"  {k:22s}: primary_STE={_fmt(r.get('primary_ste_bathtub_mean'))} "
            f"common{n_common}_STE={_fmt(r.get('common_3deck_subset_ste_bathtub_mean'))} "
            f"top1={r.get('in_deck_leaf_top1', '—')} rej_TPR={_fmt(r.get('ood_reject_tpr'))} ({r.get('ood_reject_count', '—')}) "
            f"FPR={_fmt(r.get('in_deck_false_reject_fpr'))}"
        )
    print(f"  saved: {json_path}")
    print(f"  saved: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
