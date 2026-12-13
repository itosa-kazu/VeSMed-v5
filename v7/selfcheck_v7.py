"""VeSMed V7 三病合成互认与删病拒答自检（Step 2 第三段）。

对已落盘并冻结指纹的 V7System（v7/blocks/）逐张病块、逐轻/中/重（severity ∈ {0.6, 1.0, 1.8}）
正着造典型轨迹（第 0–2 天观测，含连续化验与二值体征/症状/影像），然后用通用倒推 infer_v7 检验：
1. 完整名单互认：能否把真病排第一且不误拒答（leaf Top-1 / parent Top-1 / verdict）；
2. 删去真病叶（leave-one-leaf-out）：是否触发拒答或至少零假加冕；
3. 删去真病父组（leave-parent-out）：是否稳定触发拒答（verdict == "expand_list"）且零假加冕。

用法:
  python -m v7.selfcheck_v7 --blocks-dir v7/blocks --out-dir v7/step3_fill_run
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from v6.schema import HostModifiers, V6Observation, V6Patient, load_v6_vocab
from vocab.vocab import Vocab

from .vocab_overlay import load_v7_vocab
from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system, verify_v7_blocks_manifest
from .engine_blocks import V7System
from .engine_forward import forward_simulate
from .engine_inference import CoarseScreener, infer_v7

ROOT = Path(__file__).resolve().parents[1]

SEVERITY_LEVELS: tuple[tuple[str, float], ...] = (
    ("mild", 0.6),
    ("moderate", 1.0),
    ("severe", 1.8),
)

SYN_OBS_DAYS: tuple[float, ...] = (0.0, 1.0, 2.0)


def _synthesize_patient(
    system: V7System,
    vocab: Vocab,
    disease_id: str,
    severity: float,
    *,
    onset_h: float = -48.0,
) -> V6Patient:
    """用正算引擎按给定病块与轻重生成确定性典型临床轨迹（Day 0–2）。"""
    db = system.disease_blocks[disease_id]
    dt_h = system.manual.dt_h
    t_h = np.arange(onset_h, 72.0 + 1e-6, dt_h, dtype=np.float64)
    pat_feat = np.zeros((1, system.patient_block.s0_net.n_in), dtype=np.float64)

    all_binary_items = sorted(
        {
            iid
            for iid, rh in system.readout_block.heads.items()
            if rh.kind == "binary"
        }
        | {
            iid
            for d in system.disease_blocks.values()
            for iid, fh in d.focal_heads.items()
            if fh.kind == "binary"
        }
    )
    all_cont_items = sorted(
        {
            iid
            for iid, rh in system.readout_block.heads.items()
            if rh.kind == "continuous"
        }
        | {
            iid
            for d in system.disease_blocks.values()
            for iid, fh in d.focal_heads.items()
            if fh.kind == "continuous"
        }
    )
    wanted = sorted(set(all_cont_items) | set(all_binary_items))

    fw = forward_simulate(
        manual=system.manual,
        patient_block=system.patient_block,
        mechanism_block=system.mechanism_block,
        readout_block=system.readout_block,
        diseases=(db,),
        vocab=vocab,
        t_h=t_h,
        patient_features=pat_feat,
        onset_h_per_disease=(np.asarray([onset_h], dtype=np.float64),),
        severity_per_disease=(np.asarray([severity], dtype=np.float64),),
        treatments=(),
        only_readout_items=wanted,
        enable_feedback=True,
    )

    observations: list[V6Observation] = []
    for day in SYN_OBS_DAYS:
        t_obs = day * 24.0
        t_idx = int(np.argmin(np.abs(t_h - t_obs)))
        for iid in all_cont_items:
            if iid not in fw.readout_expected:
                continue
            val = float(fw.readout_expected[iid][0, t_idx])
            observations.append(V6Observation(t_h=t_obs, item_id=iid, value=round(val, 4)))

    # 症状/体征/影像于 Day 0 呈现（高概率记阳性，低概率记阴性，避免模棱两可项引入随机噪声）
    t_idx0 = int(np.argmin(np.abs(t_h - 0.0)))
    for iid in all_binary_items:
        if iid not in fw.readout_p:
            continue
        p0 = float(fw.readout_p[iid][0, t_idx0])
        if p0 >= 0.50:
            observations.append(V6Observation(t_h=0.0, item_id=iid, value=1.0))
        elif p0 <= 0.12:
            observations.append(V6Observation(t_h=0.0, item_id=iid, value=0.0))

    return V6Patient(
        case_id=f"SYN_{disease_id}_sev{severity:.1f}",
        observations=tuple(observations),
        exposures=(),
        actions=(),
        modifiers=HostModifiers(),
        now_h=48.0,
        age_years=45.0,
        reported_onset_h=onset_h,
        onset_inquired=True,
    )


def run_synthetic_selfcheck(
    system: V7System,
    vocab: Vocab,
    *,
    bundle_sha256: str | None = None,
) -> dict[str, Any]:
    """执行三病 × 轻/中/重 的完整互认、删叶、删父组自检。"""
    full_screener = CoarseScreener.build(system, vocab)
    dids = sorted(system.disease_blocks.keys())

    rows: list[dict[str, Any]] = []
    n_total = 0
    n_leaf_top1 = 0
    n_parent_top1 = 0
    n_in_deck_not_rejected = 0
    n_loo_leaf_rejected = 0
    n_loo_leaf_false_cor = 0
    n_loo_parent_rejected = 0
    n_loo_parent_false_cor = 0

    for did in dids:
        db = system.disease_blocks[did]
        # 删真叶系统
        minus_leaf_dbs = {k: v for k, v in system.disease_blocks.items() if k != did}
        sys_minus_leaf = V7System(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            disease_blocks=minus_leaf_dbs,
        )
        scr_minus_leaf = CoarseScreener.build(sys_minus_leaf, vocab)

        # 删父组系统
        minus_parent_dbs = {k: v for k, v in system.disease_blocks.items() if v.parent_group != db.parent_group}
        sys_minus_parent = V7System(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            disease_blocks=minus_parent_dbs,
        )
        scr_minus_parent = CoarseScreener.build(sys_minus_parent, vocab)

        for sev_name, sev_val in SEVERITY_LEVELS:
            n_total += 1
            pat = _synthesize_patient(system, vocab, did, sev_val)
            res_full = infer_v7(system, pat, vocab, screener=full_screener, top_k_coarse=len(dids))
            res_ml = infer_v7(sys_minus_leaf, pat, vocab, screener=scr_minus_leaf, top_k_coarse=len(minus_leaf_dbs))
            res_mp = infer_v7(sys_minus_parent, pat, vocab, screener=scr_minus_parent, top_k_coarse=len(minus_parent_dbs))

            top_parent_full = (
                system.disease_blocks[res_full.top_disease].parent_group
                if res_full.top_disease in system.disease_blocks
                else "__unknown__"
            )
            leaf_ok = (res_full.top_disease == did)
            parent_ok = (top_parent_full == db.parent_group)
            not_rej = (res_full.verdict != "expand_list")
            ml_rej = (res_ml.verdict == "expand_list")
            ml_fc = (res_ml.verdict == "identified")
            mp_rej = (res_mp.verdict == "expand_list")
            mp_fc = (res_mp.verdict == "identified")

            n_leaf_top1 += int(leaf_ok)
            n_parent_top1 += int(parent_ok)
            n_in_deck_not_rejected += int(not_rej)
            n_loo_leaf_rejected += int(ml_rej)
            n_loo_leaf_false_cor += int(ml_fc)
            n_loo_parent_rejected += int(mp_rej)
            n_loo_parent_false_cor += int(mp_fc)

            rows.append({
                "disease_id": did,
                "name_ja": db.name_ja,
                "name_en": db.name_en,
                "parent_group": db.parent_group,
                "severity_label": sev_name,
                "severity": sev_val,
                "full_deck": {
                    "top_disease": res_full.top_disease,
                    "top_prob": round(res_full.top_disease_prob, 4),
                    "p_unknown": round(res_full.p_unknown, 4),
                    "log_bf": res_full.log_bf_top_vs_unknown,
                    "gof_p": res_full.gof_p,
                    "gof_unexplained_nats": res_full.gof_unexplained_nats,
                    "gof_claimed_nats": res_full.gof_claimed_nats,
                    "verdict": res_full.verdict,
                    "leaf_top1_ok": leaf_ok,
                    "parent_top1_ok": parent_ok,
                    "timing_ms": res_full.timing_ms,
                    "score_ledger": res_full.score_ledger,
                },
                "leave_leaf_out": {
                    "remaining_cards": sorted(minus_leaf_dbs.keys()),
                    "top_disease": res_ml.top_disease,
                    "top_prob": round(res_ml.top_disease_prob, 4),
                    "p_unknown": round(res_ml.p_unknown, 4),
                    "log_bf": res_ml.log_bf_top_vs_unknown,
                    "gof_p": res_ml.gof_p,
                    "gof_unexplained_nats": res_ml.gof_unexplained_nats,
                    "gof_claimed_nats": res_ml.gof_claimed_nats,
                    "verdict": res_ml.verdict,
                    "rejected": ml_rej,
                    "false_coronation": ml_fc,
                    "score_ledger": res_ml.score_ledger,
                },
                "leave_parent_out": {
                    "remaining_cards": sorted(minus_parent_dbs.keys()),
                    "top_disease": res_mp.top_disease,
                    "top_prob": round(res_mp.top_disease_prob, 4),
                    "p_unknown": round(res_mp.p_unknown, 4),
                    "log_bf": res_mp.log_bf_top_vs_unknown,
                    "gof_p": res_mp.gof_p,
                    "gof_unexplained_nats": res_mp.gof_unexplained_nats,
                    "gof_claimed_nats": res_mp.gof_claimed_nats,
                    "verdict": res_mp.verdict,
                    "rejected": mp_rej,
                    "false_coronation": mp_fc,
                    "score_ledger": res_mp.score_ledger,
                },
            })

    summary = {
        "n_synthetic_cases": n_total,
        "full_deck_leaf_top1": f"{n_leaf_top1}/{n_total}",
        "full_deck_parent_top1": f"{n_parent_top1}/{n_total}",
        "full_deck_not_rejected": f"{n_in_deck_not_rejected}/{n_total}",
        "leave_leaf_out_rejected": f"{n_loo_leaf_rejected}/{n_total}",
        "leave_leaf_out_false_coronation": f"{n_loo_leaf_false_cor}/{n_total}",
        "leave_parent_out_rejected": f"{n_loo_parent_rejected}/{n_total}",
        "leave_parent_out_false_coronation": f"{n_loo_parent_false_cor}/{n_total}",
        "all_in_deck_top1_pass": (n_leaf_top1 == n_total and n_in_deck_not_rejected == n_total),
        "all_leave_parent_rejected_pass": (n_loo_parent_rejected == n_total and n_loo_parent_false_cor == 0),
    }

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundle_sha256": bundle_sha256,
        "diseases_tested": dids,
        "summary": summary,
        "cases": rows,
    }


def _fmt_ledger_row(case_label: str, cond_label: str, block: dict[str, Any]) -> str:
    lg = block.get("score_ledger") or {}
    sub = lg.get("subtotals") or {}
    ci = (sub.get("cont_in_story") or {}).get("delta_bf", 0.0)
    co = (sub.get("cont_outside_story") or {}).get("delta_bf", 0.0)
    bi = (sub.get("bin_in_story") or {}).get("delta_bf", 0.0)
    bo = (sub.get("bin_outside_story") or {}).get("delta_bf", 0.0)
    return (
        f"| {case_label} | {cond_label} | `{block['top_disease']}` "
        f"| {lg.get('cand_ll_bounded_map', 0.0):.2f} | {lg.get('unk_ll_total', 0.0):.2f} "
        f"| {lg.get('raw_log_bf', 0.0):+.2f} "
        f"| {ci:+.2f} / {co:+.2f} | {bi:+.2f} / {bo:+.2f} "
        f"| {lg.get('gof_unexplained_nats', block.get('gof_unexplained_nats', 0.0)):.2f} "
        f"| {lg.get('gof_claimed_nats', block.get('gof_claimed_nats', 0.0)):.2f} "
        f"| {lg.get('gof_p', block.get('gof_p', 1.0)):.4f} "
        f"| {lg.get('eff_log_bf', block.get('log_bf', 0.0)):+.2f} "
        f"| {block['p_unknown']:.4f} | `{block['verdict']}` |"
    )


def render_selfcheck_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        "# VeSMed V7 三病合成互认与删病拒答自检报告",
        "",
        f"- 生成时间 (UTC)：`{report['generated_at_utc']}`",
        f"- 块包指纹 (`bundle_sha256`)：`{report.get('bundle_sha256') or 'unverified'}`",
        f"- 完整名单叶层 Top-1：**`{s['full_deck_leaf_top1']}`** | 父层 Top-1：**`{s['full_deck_parent_top1']}`** | 不误拒答：**`{s['full_deck_not_rejected']}`**",
        f"- 删去真病叶拒答：**`{s['leave_leaf_out_rejected']}`**（假加冕：`{s['leave_leaf_out_false_coronation']}`）",
        f"- 删去真病父组拒答：**`{s['leave_parent_out_rejected']}`**（假加冕：`{s['leave_parent_out_false_coronation']}`）",
        "",
        "## 1. 互认与删病拒答总表",
        "",
        "| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |",
        "|---|---|---|---|---|---:|",
    ]
    for r in report["cases"]:
        fd = r["full_deck"]
        ml = r["leave_leaf_out"]
        mp = r["leave_parent_out"]
        d_label = f"{r['name_ja']} / {r['name_en']} (`{r['disease_id']}`)"
        lines.append(
            f"| {d_label} | {r['severity_label']} ({r['severity']}) "
            f"| `{fd['top_disease']}` ({fd['top_prob']:.3f} / {fd['p_unknown']:.3f} / `{fd['verdict']}`) "
            f"| `{ml['verdict']}` (`{ml['top_disease']}`, p_unk={ml['p_unknown']:.3f}) "
            f"| `{mp['verdict']}` (`{mp['top_disease']}`, p_unk={mp['p_unknown']:.3f}) "
            f"| {fd['timing_ms']['total_ms']:.1f} |"
        )

    lines.extend([
        "",
        "## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）",
        "",
        "说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；"
        "`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。"
        "全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。",
        "",
        "| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for r in report["cases"]:
        c_tag = f"`{r['disease_id']}` ({r['severity_label']})"
        lines.append(_fmt_ledger_row(c_tag, "full", r["full_deck"]))
        lines.append(_fmt_ledger_row(c_tag, "loo_leaf", r["leave_leaf_out"]))
        lines.append(_fmt_ledger_row(c_tag, "loo_parent", r["leave_parent_out"]))

    lines.extend([
        "",
        "## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）",
        "",
    ])
    for r in report["cases"]:
        for cond_key, cond_name in (("leave_parent_out", "删父组"), ("leave_leaf_out", "删真叶")):
            blk = r[cond_key]
            lg = blk.get("score_ledger") or {}
            items = lg.get("items") or []
            if not items:
                continue
            neg5 = items[:5]
            pos5 = list(reversed(items[-5:]))
            neg_str = ", ".join(
                f"`{it['item_id']}`({it['delta_bf']:+.2f}, U={it['u_contrib']:.2f}, C={it['c_contrib']:.2f})"
                for it in neg5
            )
            pos_str = ", ".join(
                f"`{it['item_id']}`({it['delta_bf']:+.2f}, in={int(it['in_story'])})"
                for it in pos5
            )
            lines.append(
                f"- **{r['name_ja']} / {r['name_en']} (`{r['disease_id']}`, {r['severity_label']}) [{cond_name} -> `{blk['top_disease']}`, `{blk['verdict']}`, p_unk={blk['p_unknown']:.4f}]**"
            )
            lines.append(f"  - Top-5 反对项：{neg_str}")
            lines.append(f"  - Top-5 支持项：{pos_str}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed V7 三病合成互认与删病拒答自检")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step3_fill_run")
    ap.add_argument("--stem", type=str, default="synthetic_selfcheck_v4")
    args = ap.parse_args(argv)

    ok, msgs, bundle_sha = verify_v7_blocks_manifest(args.blocks_dir)
    if not ok:
        print("[ERROR] V7 blocks manifest verification failed:", file=sys.stderr)
        for m in msgs:
            print(f"  - {m}", file=sys.stderr)
        return 2

    vocab = load_v7_vocab(args.blocks_dir)
    system = load_v7_system(args.blocks_dir)
    report = run_synthetic_selfcheck(system, vocab, bundle_sha256=bundle_sha)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / f"{args.stem}.json"
    md_path = args.out_dir / f"{args.stem}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_selfcheck_markdown(report), encoding="utf-8")

    s = report["summary"]
    print(
        f"[V7 synthetic_selfcheck] full_leaf={s['full_deck_leaf_top1']} "
        f"not_rej={s['full_deck_not_rejected']} "
        f"loo_leaf_rej={s['leave_leaf_out_rejected']} (fc={s['leave_leaf_out_false_coronation']}) "
        f"loo_parent_rej={s['leave_parent_out_rejected']} (fc={s['leave_parent_out_false_coronation']})"
    )
    print(f"  saved: {json_path}")
    print(f"  saved: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
