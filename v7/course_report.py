"""VeSMed V7 教科书核对用合成病程表生成器（第三步任务 E）。

仅使用合成标准成人患者（零病例读取、零治疗偏好标签），针对单张病卡：
- 严重度：轻 (0.6) / 中 (1.0) / 重 (1.8)；
- 情形：
  1. 无治疗（no_tx）；
  2. 从 state_manual.json 治疗表与本卡 etio_treatment_channels 自动推导出本卡实际会响应的各单通道病因治疗
     （于起病后 Day 1 = 24h 开始）；
  3. 若本卡响应 >= 2 条病因通道，附加全部响应通道于 Day 1 同时开始的联合情形。
- 对本卡会动到的每一个词表项（连续项取受累中心 readout_mu 作为生理浴缸主曲线，JSON 同时附 readout_expected；
  二值项取 readout_p），输出：
  d0, d0.5, d1, d1.5, d2, d3, d4, d5, d7, d10, d14 的值，以及：
  - onset_10pct_h（偏离健康基线达峰偏离 10% 的时刻）
  - t50_rise_h（半程时刻）
  - t_peak_h / peak_val（到顶时刻与峰值）
  - tx_half_decline_h（治疗开始后降到治疗后峰偏离一半所需小时数）

用法:
  python -m v7.course_report <card_id> [--blocks-dir v7/blocks] [--out-md path] [--out-json path]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from v6.schema import load_v6_vocab
from vocab.vocab import Vocab

from .vocab_overlay import load_v7_vocab
from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system
from .engine_blocks import DiseaseBlock, TreatmentEvent, V7System
from .engine_forward import forward_simulate
from .engine_inference import _item_sigma

ROOT = Path(__file__).resolve().parents[1]

SEVERITIES: tuple[tuple[str, float], ...] = (
    ("mild", 0.6),
    ("moderate", 1.0),
    ("severe", 1.8),
)
REPORT_DAYS: tuple[float, ...] = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0, 14.0)
TX_START_H: float = 24.0


def _discover_responsive_etio_scenarios(
    db: DiseaseBlock,
    manual_raw: dict[str, Any],
) -> list[dict[str, Any]]:
    """从 state_manual.json 的治疗表与本卡 core_net 权重自动推导本卡会响应的病因治疗情形（零偏好标签）。"""
    # 检查 core_net 第一层权重中 a0 (col 4) 与 a1 (col 5) 是否有非零响应
    w0 = db.core_net.weights[0]
    active_chs: list[int] = []
    for local_idx, col_idx in ((0, 4), (1, 5)):
        ch = int(db.etio_treatment_channels[local_idx])
        if col_idx < w0.shape[1] and float(np.max(np.abs(w0[:, col_idx]))) > 1e-9:
            if ch not in active_chs:
                active_chs.append(ch)

    # 从 state_manual.json 查找单通道 etio 治疗说明（优先单通道条目，不写任何偏好标签）
    ch_to_spec: dict[int, dict[str, Any]] = {}
    for tr in manual_raw.get("treatments") or ():
        if tr.get("target") != "etio":
            continue
        ch_field = tr.get("channel_idx")
        if isinstance(ch_field, int):
            ch_to_spec.setdefault(ch_field, tr)

    scenarios: list[dict[str, Any]] = [
        {
            "scenario_id": "no_tx",
            "label": "無治療 / No treatment",
            "tx_start_h": None,
            "events": (),
        }
    ]

    single_events: list[tuple[int, str, TreatmentEvent]] = []
    for ch in active_chs:
        spec = ch_to_spec.get(ch)
        tr_id = str(spec["id"]) if spec is not None else f"etio_ch_{ch}"
        tr_eff = str(spec.get("effect", "")) if spec is not None else f"etio channel {ch}"
        ev = TreatmentEvent(
            treatment_id=tr_id,
            t_start_h=TX_START_H,
            t_end_h=None,
            waveform="step",
            dose_scale=1.0,
            target="etio",
            channel_idx=ch,
        )
        single_events.append((ch, tr_id, ev))
        scenarios.append({
            "scenario_id": f"tx_etio_ch{ch}_d1",
            "label": f"Day 1 (24h) 開始: {tr_id} [etio ch {ch}] ({tr_eff})",
            "tx_start_h": TX_START_H,
            "events": (ev,),
        })

    if len(single_events) >= 2:
        combo_ids = " + ".join(tid for _c, tid, _e in single_events)
        combo_chs = "+".join(str(c) for c, _t, _e in single_events)
        scenarios.append({
            "scenario_id": f"tx_etio_all_ch{combo_chs}_d1",
            "label": f"Day 1 (24h) 同時開始: {combo_ids}",
            "tx_start_h": TX_START_H,
            "events": tuple(ev for _c, _t, ev in single_events),
        })

    return scenarios


def _compute_curve_metrics(
    t_h: np.ndarray,
    arr_1d: np.ndarray,
    baseline: float,
    *,
    tx_start_h: float | None,
) -> dict[str, Any]:
    dev = np.abs(arr_1d - baseline)
    pk_idx = int(np.argmax(dev))
    pk_dev = float(dev[pk_idx])
    pk_val = float(arr_1d[pk_idx])
    t_peak_h = float(t_h[pk_idx])

    if pk_dev < 1e-6:
        onset_10_h: float | None = None
        t50_h: float | None = None
    else:
        hits10 = np.flatnonzero(dev >= 0.10 * pk_dev)
        hits50 = np.flatnonzero(dev >= 0.50 * pk_dev)
        onset_10_h = round(float(t_h[int(hits10[0])]), 1) if len(hits10) > 0 else None
        t50_h = round(float(t_h[int(hits50[0])]), 1) if len(hits50) > 0 else None

    tx_half_decline_h: float | None = None
    if tx_start_h is not None and pk_dev >= 1e-6:
        post_mask = t_h >= tx_start_h - 1e-9
        post_idx = np.flatnonzero(post_mask)
        if len(post_idx) > 0:
            post_dev = dev[post_idx]
            post_pk_rel = int(np.argmax(post_dev))
            post_pk_dev = float(post_dev[post_pk_rel])
            if post_pk_dev >= 1e-6:
                after_pk_idx = post_idx[post_pk_rel:]
                drop_hits = np.flatnonzero(dev[after_pk_idx] <= 0.50 * post_pk_dev)
                if len(drop_hits) > 0:
                    t_drop = float(t_h[int(after_pk_idx[int(drop_hits[0])])])
                    tx_half_decline_h = round(max(0.0, t_drop - tx_start_h), 1)

    vals_by_day: dict[str, float] = {}
    for d in REPORT_DAYS:
        idx = int(np.argmin(np.abs(t_h - d * 24.0)))
        vals_by_day[f"d{d:g}"] = round(float(arr_1d[idx]), 3)

    return {
        "baseline": round(float(baseline), 4),
        "values_by_day": vals_by_day,
        "onset_10pct_h": onset_10_h,
        "t50_rise_h": t50_h,
        "t_peak_h": round(t_peak_h, 1),
        "peak_val": round(pk_val, 3),
        "peak_dev": round(pk_dev, 4),
        "tx_half_decline_h": tx_half_decline_h,
    }


def build_course_report(
    card_id: str,
    *,
    blocks_dir: Path = DEFAULT_BLOCKS_DIR,
    vocab: Vocab | None = None,
) -> dict[str, Any]:
    """为单张病卡生成纯合成教科书核对病程表（不读任何病例）。"""
    blocks_dir = Path(blocks_dir)
    v = vocab if vocab is not None else load_v7_vocab(blocks_dir)
    system: V7System = load_v7_system(blocks_dir)
    if card_id not in system.disease_blocks:
        raise KeyError(f"Card {card_id!r} not found in {blocks_dir / 'diseases'}")

    db = system.disease_blocks[card_id]
    manual_raw = json.loads((blocks_dir / "state_manual.json").read_text(encoding="utf-8"))
    scenarios = _discover_responsive_etio_scenarios(db, manual_raw)

    dt_h = system.manual.dt_h
    t_h = np.arange(0.0, 14.0 * 24.0 + 1e-6, dt_h, dtype=np.float64)
    sevs = np.asarray([sv for _sn, sv in SEVERITIES], dtype=np.float64)
    n_in = system.patient_block.s0_net.n_in
    pf3 = np.zeros((len(SEVERITIES), n_in), dtype=np.float64)
    onsets = np.zeros(len(SEVERITIES), dtype=np.float64)

    # 先跑无治疗全项，筛出这张卡确实会动到的词表项（连续项 + 二值项）
    fw_base = forward_simulate(
        manual=system.manual,
        patient_block=system.patient_block,
        mechanism_block=system.mechanism_block,
        readout_block=system.readout_block,
        diseases=(db,),
        vocab=v,
        t_h=t_h,
        patient_features=pf3,
        onset_h_per_disease=(onsets,),
        severity_per_disease=(sevs,),
        treatments=(),
        only_readout_items=None,
        enable_feedback=True,
    )

    moved_cont: list[str] = []
    for iid in sorted(fw_base.readout_mu.keys()):
        it = v.items.get(iid)
        if it is None or it.kind != "continuous":
            continue
        sig = _item_sigma(it)
        mu_arr = fw_base.readout_mu[iid]
        base_orig = fw_base.personal_baselines[iid]
        if it.log_scale:
            z_mu = np.log(np.maximum(mu_arr + it.log_offset, 1e-9))
            z_b = np.log(np.maximum(base_orig + it.log_offset, 1e-9))[:, None]
        else:
            z_mu = mu_arr
            z_b = base_orig[:, None]
        if float(np.max(np.abs(z_mu - z_b))) >= 0.15 * sig:
            moved_cont.append(iid)

    moved_bin: list[str] = []
    for iid in sorted(fw_base.readout_p.keys()):
        it = v.items.get(iid)
        if it is None or it.kind != "binary":
            continue
        p_arr = fw_base.readout_p[iid]
        if float(np.max(np.abs(p_arr - p_arr[:, :1]))) >= 0.05:
            moved_bin.append(iid)

    moved_items = tuple(moved_cont + moved_bin)

    scenario_reports: list[dict[str, Any]] = []
    for sc in scenarios:
        if sc["scenario_id"] == "no_tx":
            fw = fw_base
        else:
            fw = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db,),
                vocab=v,
                t_h=t_h,
                patient_features=pf3,
                onset_h_per_disease=(onsets,),
                severity_per_disease=(sevs,),
                treatments=sc["events"],
                only_readout_items=moved_items,
                enable_feedback=True,
            )

        by_sev: dict[str, Any] = {}
        for si, (sev_name, sev_val) in enumerate(SEVERITIES):
            cont_rows: dict[str, Any] = {}
            for iid in moved_cont:
                it = v.items[iid]
                base_v = float(fw.personal_baselines[iid][si])
                mu_metrics = _compute_curve_metrics(t_h, fw.readout_mu[iid][si], base_v, tx_start_h=sc["tx_start_h"])
                exp_metrics = _compute_curve_metrics(
                    t_h, fw.readout_expected[iid][si], base_v, tx_start_h=sc["tx_start_h"]
                )
                cont_rows[iid] = {
                    "item_id": iid,
                    "name_ja": it.name_ja,
                    "name_en": it.name_en,
                    "unit": it.unit,
                    "kind": "continuous",
                    **mu_metrics,
                    "expected_values_by_day": exp_metrics["values_by_day"],
                }

            bin_rows: dict[str, Any] = {}
            for iid in moved_bin:
                it = v.items[iid]
                p0_v = float(fw.readout_p[iid][si, 0])
                p_metrics = _compute_curve_metrics(t_h, fw.readout_p[iid][si], p0_v, tx_start_h=sc["tx_start_h"])
                bin_rows[iid] = {
                    "item_id": iid,
                    "name_ja": it.name_ja,
                    "name_en": it.name_en,
                    "kind": "binary",
                    **p_metrics,
                }

            by_sev[sev_name] = {
                "severity": sev_val,
                "continuous": cont_rows,
                "binary": bin_rows,
            }

        scenario_reports.append({
            "scenario_id": sc["scenario_id"],
            "label": sc["label"],
            "tx_start_h": sc["tx_start_h"],
            "treatments": [
                {
                    "treatment_id": ev.treatment_id,
                    "t_start_h": ev.t_start_h,
                    "waveform": ev.waveform,
                    "target": ev.target,
                    "channel_idx": ev.channel_idx,
                }
                for ev in sc["events"]
            ],
            "by_severity": by_sev,
        })

    return {
        "card_id": card_id,
        "name_ja": db.name_ja,
        "name_en": db.name_en,
        "parent_group": db.parent_group,
        "etio_treatment_channels": list(db.etio_treatment_channels),
        "tau_z_h": list(db.tau_z_h),
        "report_days": list(REPORT_DAYS),
        "moved_continuous_items": moved_cont,
        "moved_binary_items": moved_bin,
        "note": "Continuous primary series uses affected-branch physiological curve readout_mu (exact locked bathtub kinetics); readout_expected is stored alongside in JSON.",
        "scenarios": scenario_reports,
    }


def _fmt_opt_h(v: float | None) -> str:
    return "—" if v is None else f"{v:g}"


def render_course_report_markdown(report: dict[str, Any]) -> str:
    day_cols = [f"d{d:g}" for d in report["report_days"]]
    lines = [
        f"# 合成病程核对表：{report['name_ja']} / {report['name_en']} (`{report['card_id']}`)",
        "",
        f"- 父组：`{report['parent_group']}` | 病因通道：`{report['etio_treatment_channels']}` | 病灶时间常数 `tau_z_h`：`{report['tau_z_h']}`",
        f"- 动到的词表项：连续 `{len(report['moved_continuous_items'])}` 项 + 二值 `{len(report['moved_binary_items'])}` 项（纯合成标准成人，零病例读取）",
        "- 口径说明：连续项主表给受累生理浴缸曲线 `readout_mu`（准确反映锁死半衰期与治疗后清除动力学）；二值项给出现概率 `readout_p`。",
    ]

    header_days = " | ".join(day_cols)
    sep_days = " | ".join("---:" for _ in day_cols)

    for sc in report["scenarios"]:
        lines.append("")
        lines.append(f"## 情形：`{sc['scenario_id']}` — {sc['label']}")
        for sev_name, sev_val in SEVERITIES:
            block = sc["by_severity"][sev_name]
            lines.append("")
            lines.append(f"### 严重度：`{sev_name}` (sev={sev_val})")
            lines.append(
                f"| 词表项（日本語 / English / id） | {header_days} | 10%起升(h) | 半程(h) | 峰值(h) | 治后半降(h) |"
            )
            lines.append(f"|---|{sep_days}|---:|---:|---:|---:|")
            for iid in report["moved_continuous_items"]:
                row = block["continuous"][iid]
                v_str = " | ".join(f"{row['values_by_day'][dc]:g}" for dc in day_cols)
                lbl = f"{row['name_ja']} / {row['name_en']} (`{iid}`)"
                lines.append(
                    f"| {lbl} | {v_str} | {_fmt_opt_h(row['onset_10pct_h'])} | {_fmt_opt_h(row['t50_rise_h'])} "
                    f"| {row['peak_val']:g} ({row['t_peak_h']:g}h) | {_fmt_opt_h(row['tx_half_decline_h'])} |"
                )
            for iid in report["moved_binary_items"]:
                row = block["binary"][iid]
                v_str = " | ".join(f"{row['values_by_day'][dc]:.2f}" for dc in day_cols)
                lbl = f"[二値] {row['name_ja']} / {row['name_en']} (`{iid}`)"
                lines.append(
                    f"| {lbl} | {v_str} | {_fmt_opt_h(row['onset_10pct_h'])} | {_fmt_opt_h(row['t50_rise_h'])} "
                    f"| {row['peak_val']:.2f} ({row['t_peak_h']:g}h) | {_fmt_opt_h(row['tx_half_decline_h'])} |"
                )

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed V7 教科书核对用合成病程表生成器（不读任何病例）")
    ap.add_argument("card_id", type=str, help="目标病卡 disease_id（例如 acute_cholangitis）")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown 病程表输出路径")
    ap.add_argument("--out-json", type=Path, default=None, help="全量 JSON 输出路径")
    args = ap.parse_args(argv)

    rep = build_course_report(args.card_id, blocks_dir=args.blocks_dir)
    md = render_course_report_markdown(rep)

    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)

    if args.out_json is not None:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    out_stream = sys.stderr if args.out_md is None else sys.stdout
    print(
        f"[v7.course_report] card={rep['card_id']} scenarios={len(rep['scenarios'])} "
        f"cont={len(rep['moved_continuous_items'])} bin={len(rep['moved_binary_items'])}",
        file=out_stream,
    )
    if args.out_md is not None:
        print(f"  saved md:   {args.out_md}", file=out_stream)
    if args.out_json is not None:
        print(f"  saved json: {args.out_json}", file=out_stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
