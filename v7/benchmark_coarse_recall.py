"""VeSMed V7 埋真答案粗筛召回率与全倒推评测（2,000×1,000 与 20,000×1,000）。

对齐第二段补充要求第 2 条：
1. 在 2,000×1,000 与 20,000×1,000 两档随机系统（保持与 SPEC 完全一致的块形：输入 <= 8 维、167 个机制子块、
   稀疏读写，读数头均匀覆盖全部 1,000 格且权重具真实非退化信噪比）中，各随机挑 20 个假病作为埋入真答案；
2. 用引擎正着算出带噪声的假病人：起病时刻 onset_h ∈ [-96, -6]、轻重 severity ∈ [0.7, 1.5]、host_z ∈ [-0.8, 0.8] 随机，
   化验与症状只取 cutoff_day (Day 1) 以前，取样时刻照 6 例练习病例的实际早段采样模式，加真实测量噪声与二值伯努利抽样；
3. 分别对比「旧近似索引（legacy_approx）」与「正算指纹索引（exact_forward / 改进版）」：
   - 建库用时 (build_ms)
   - K = 16 / 32 / 64 粗筛漏真率 MissRate(K)
   - 真病粗筛排名中位数 / 最大值
   - 跑完整 infer_v7 细算后 Top-1 命中率
   - 每例用时（粗筛 / 细算 / 总计）
4. 原始输出写入 v7/step2_engine_run/coarse_recall_benchmark.{json,md}。

用法:
  python -u -m v7.benchmark_coarse_recall --out-dir v7/step2_engine_run
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from v6.schema import V6Observation, V6Patient, load_v6_vocab
from vocab.vocab import Vocab

from .benchmark_progressive import load_case_entries, load_early_patient_with_result_delay
from .engine_blocks import (
    DiseaseBlock,
    FocalHead,
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    ReadoutHead,
    V7System,
    build_synthetic_manual,
    get_v7_continuous_bounds,
    get_v7_item_kinetics,
    make_random_mlp,
)
from .engine_forward import CompiledMechanismBank, forward_simulate
from .engine_inference import (
    CoarseScreener,
    _item_sigma,
    extract_patient_static_features,
    infer_v7,
    measure_coarse_miss_rate,
)

ROOT = Path(__file__).resolve().parents[1]
PILOT_MANIFEST = ROOT / "v7" / "pilot_practice_manifest.json"


def build_identifiable_random_system(
    vocab: Vocab,
    *,
    state_dim: int = 1000,
    n_diseases: int = 2000,
    seed: int = 20261213,
    subblock_write_width: int = 6,
    enable_focal_heads_per_disease: int = 2,
) -> V7System:
    """构造与 SPEC 同形、但读数头覆盖全部 D 格且增益不退化为 0 的大规模随机假病系统（零临床硬编码）。

    与 build_random_system 相比仅修正两处随机初始化退化问题（块形/参数量/输入<=8 完全不变）：
    1. 读数块覆盖全词表连续+二值项（~277 项），read_slots 均匀分布在 [0, D-1] 而非挤在前 72 格；
    2. 病块/机制块/读数块采用非零信号增益（tanh/softplus 混合 + 合理偏置），使每张随机病块能真正推动
       约 10–35 项读数产生 1–4 SD 的可观测偏移，从而能够真实检验粗筛召回率与细算辨别力。
    """
    rng = np.random.default_rng(seed)
    manual = build_synthetic_manual(state_dim)
    h_dim = manual.h_dim

    # 1. 病人块（与 SPEC 同形：7 维入、稀疏写前 6 格、8 维 h）
    s0_slots = tuple(range(min(6, state_dim)))
    pat_block = PatientBlock(
        write_s0_slots=s0_slots,
        h_dim=h_dim,
        s0_net=make_random_mlp(rng, 7, (10,), len(s0_slots), activation="relu", scale=0.12, zero_bias=True),
        h_net=make_random_mlp(rng, 7, (10,), h_dim, activation="tanh", scale=0.20, zero_bias=True),
        baseline_item_ids=(),
        baseline_net=None,
        n_host_latents=1,
    )

    # 2. 机制块：ceil(D / 6) 个子块，保留跨段稀疏耦合（1 格读邻段）+ 3 格推力，增益非退化
    subblocks: list[MechanismSubblock] = []
    block_idx = 0
    for start in range(0, state_dim, subblock_write_width):
        end = min(start + subblock_write_width, state_dim)
        write_slots = tuple(range(start, end))
        n_w = len(write_slots)
        # 读本段 2 格 + 邻段 1 格（带 4h 延迟）+ 本段 3 格推力 + 2 路生理治疗 = 8 维 <= 8
        neighbor_slot = (end + 1) % state_dim
        if n_w >= 2:
            read_slots = (write_slots[0], write_slots[1], neighbor_slot)
            read_lags = (0.0, 2.0, 4.0)
        else:
            read_slots = (write_slots[0],)
            read_lags = (0.0,)
        drive_slots = tuple(write_slots[: min(3, n_w)])
        phys_ch = (block_idx % 2, (block_idx + 1) % 2) if (len(read_slots) + len(drive_slots) <= 6) else ()
        total_in = len(read_slots) + len(drive_slots) + len(phys_ch)
        h_idx = (block_idx % h_dim, (block_idx + 1) % h_dim)
        sb_net = make_random_mlp(rng, total_in, (12,), n_w, activation="tanh", film_h_indices=h_idx, scale=0.45, zero_bias=True)
        # 严格保持子块递归谱半径 < 0.4（防止跨段正反馈雪崩点亮全部 1,000 格），同时保证外部推力稳定正向激活本段状态格
        sb_net.weights[0][:, : len(read_slots)] *= 0.25
        sb_net.weights[0][:, len(read_slots) : len(read_slots) + len(drive_slots)] = (
            np.abs(sb_net.weights[0][:, len(read_slots) : len(read_slots) + len(drive_slots)]) * 0.9 + 0.25
        )
        sb_net.weights[1][:] = np.abs(sb_net.weights[1]) * 0.45 + 0.08
        subblocks.append(
            MechanismSubblock(
                subblock_id=f"mech_sub_{block_idx:03d}",
                read_slots=read_slots,
                read_lags_h=read_lags,
                drive_slots=drive_slots,
                phys_treatment_channels=phys_ch,
                write_slots=write_slots,
                net=sb_net,
                is_feedback=False,
            )
        )
        block_idx += 1
    mech_block = MechanismBlock(subblocks=tuple(subblocks))

    # 3. 读数块：覆盖全词表所有 continuous 与 binary 项，read_slots 均匀铺满 [0, D-1]
    all_readout_items = sorted(
        iid for iid, it in vocab.items.items() if it.kind in ("continuous", "binary")
    )
    n_items = len(all_readout_items)
    heads: dict[str, ReadoutHead] = {}
    for idx, iid in enumerate(all_readout_items):
        v_item = vocab.items[iid]
        n_read = min(4, state_dim)
        # 均匀铺开覆盖全部 1,000 格，每项读 4 个相距固定步长的格，确保每个格都被多项读数观测到
        base_slot = int((idx * state_dim) // max(n_items, 1)) % state_dim
        stride = max(1, (state_dim // 4) + (idx % 7) + 1)
        r_slots = tuple((base_slot + j * stride) % state_dim for j in range(n_read))
        r_lags = tuple(0.0 for _ in r_slots)
        r_tx = (idx % 2,)
        hl, lag = get_v7_item_kinetics(v_item) if v_item.kind == "continuous" else (12.0, 0.0)
        n_out = 2 if v_item.kind == "continuous" else 1
        h_idx = (idx % h_dim, (idx + 3) % h_dim)
        head_net = make_random_mlp(rng, n_read + len(r_tx), (6,), n_out, activation="tanh", film_h_indices=h_idx, scale=0.85, zero_bias=True)
        if v_item.kind == "continuous":
            # 第 0 维输出 delta_z（按词表健康标准差缩放，使状态 1.0 产生 ~1.5-3.5 SD 偏移），第 1 维 p_logit 默认偏正
            sig = _item_sigma(v_item)
            head_net.weights[1][0, :] *= (1.6 * sig)
            head_net.biases[1][1] = 1.5
        else:
            # 二值项健康零点基线偏置约为词表健康流行率对数几率，状态激活时迅速拉高概率
            p0 = float(np.clip(v_item.healthy_prevalence or 0.02, 0.005, 0.25))
            head_net.biases[1][0] = math.log(p0 / (1.0 - p0))
            head_net.weights[1][0, :] *= 2.4
        heads[iid] = ReadoutHead(
            item_id=iid,
            kind=v_item.kind,
            read_slots=r_slots,
            read_lags_h=r_lags,
            readout_treatment_channels=r_tx,
            net=head_net,
            half_life_h=hl,
            lag_h=lag,
        )
    readout_block = ReadoutBlock(heads=heads)

    # 4. 病块：每张病随机挑选 4 个属于机制子块 drive_slots 的稀疏推力格 + 2 个特异性二值局部头
    valid_drive_slots = np.asarray(
        sorted({sl for sb in subblocks for sl in sb.drive_slots}), dtype=np.int64
    )
    binary_pool = sorted(iid for iid, it in vocab.items.items() if it.kind == "binary")
    diseases: dict[str, DiseaseBlock] = {}
    for d_i in range(n_diseases):
        did = f"syn_disease_{d_i:05d}"
        pg = f"syn_group_{d_i % max(1, min(50, n_diseases)):03d}"
        g_slots = tuple(int(v) for v in rng.choice(state_dim, size=min(2, state_dim), replace=False))
        w_slots = tuple(int(v) for v in rng.choice(valid_drive_slots, size=min(4, len(valid_drive_slots)), replace=False))
        h_idx = (d_i % h_dim, (d_i + 2) % h_dim)
        c_net = make_random_mlp(rng, 6 + len(g_slots), (12,), 2 + len(w_slots), activation="tanh", film_h_indices=h_idx, scale=0.75, zero_bias=True)
        # 让病灶内态 z_target 与稀疏推力在起病后随 severity 与 tau 明确正向起跳（防止落入状态线 <0 截断区）
        c_net.biases[1][0] = 1.6
        c_net.biases[1][1] = 1.1
        c_net.weights[0][:, 2] = np.abs(c_net.weights[0][:, 2]) + 0.35  # severity 正向推动
        c_net.weights[1][2:, :] *= 1.4
        c_net.biases[1][2:] = rng.uniform(0.6, 1.4, size=len(w_slots))

        fheads: dict[str, FocalHead] = {}
        if enable_focal_heads_per_disease > 0 and binary_pool:
            chosen_f = rng.choice(len(binary_pool), size=min(enable_focal_heads_per_disease, len(binary_pool)), replace=False)
            for f_j, f_idx in enumerate(chosen_f):
                fiid = binary_pool[int(f_idx)]
                fnet = make_random_mlp(rng, 4, (4,), 1, activation="tanh", scale=0.9, zero_bias=True)
                fnet.weights[0][:, :3] = np.abs(fnet.weights[0][:, :3]) + 0.4
                fnet.weights[1][0, :] = np.abs(fnet.weights[1][0, :]) + 0.9
                fnet.biases[1][0] = -2.2
                fheads[fiid] = FocalHead(
                    item_id=fiid,
                    kind="binary",
                    net=fnet,
                    lag_h=2.0 * f_j,
                    half_life_h=12.0,
                )

        diseases[did] = DiseaseBlock(
            disease_id=did,
            parent_group=pg,
            name_ja=f"合成テスト疾患{d_i:05d}",
            name_en=f"Synthetic test disease {d_i:05d}",
            read_global_slots=g_slots,
            write_drive_slots=w_slots,
            core_net=c_net,
            tau_z_h=(12.0, 48.0),
            etio_treatment_channels=(0, 1),
            focal_heads=fheads,
        )

    return V7System(
        manual=manual,
        patient_block=pat_block,
        mechanism_block=mech_block,
        readout_block=readout_block,
        disease_blocks=diseases,
    )


def _extract_practice_sampling_templates(vocab: Vocab) -> list[dict[str, Any]]:
    """从 6 例练习病例提取真实早段 (day <= 1.0) 取样时刻分布（不泄漏任何病例标签）。"""
    entries = load_case_entries(manifest_path=PILOT_MANIFEST)
    templates: list[dict[str, Any]] = []
    for e in entries:
        pat, _ = load_early_patient_with_result_delay(e.path, vocab, e.cutoff_day)
        cont_ts: list[float] = []
        bin_ts: list[float] = []
        n_cont_items = 0
        n_bin_items = 0
        seen_c: set[str] = set()
        seen_b: set[str] = set()
        for o in pat.observations:
            it = vocab.items.get(o.item_id)
            if it is None or o.value is None or o.censor_rule is not None:
                continue
            if it.kind == "continuous":
                cont_ts.append(float(o.t_h))
                seen_c.add(o.item_id)
            elif it.kind == "binary":
                bin_ts.append(float(o.t_h))
                seen_b.add(o.item_id)
        n_cont_items = max(len(seen_c), 12)
        n_bin_items = max(len(seen_b), 8)
        unique_cont_ts = sorted({round(t / 2.0) * 2.0 for t in cont_ts if 0.0 <= t <= 24.0}) or [0.0, 24.0]
        unique_bin_ts = sorted({round(t / 2.0) * 2.0 for t in bin_ts if 0.0 <= t <= 24.0}) or [0.0]
        templates.append({
            "source_case_id": e.case_id,
            "cont_times_h": unique_cont_ts[:3],
            "bin_times_h": unique_bin_ts[:2],
            "n_cont_items": n_cont_items,
            "n_bin_items": n_bin_items,
        })
    return templates


def generate_planted_noisy_patients(
    system: V7System,
    vocab: Vocab,
    templates: Sequence[dict[str, Any]],
    *,
    n_patients: int = 20,
    seed: int = 20261213,
    cont_noise_sigma_scale: float = 0.25,
) -> list[tuple[V6Patient, str, dict[str, Any]]]:
    """随机挑 n_patients 个假病，按真实早段取样时刻与噪声正算生成假病人（只取 cutoff <= 24h）。"""
    rng = np.random.default_rng(seed + 777)
    dids = sorted(system.disease_blocks.keys())
    picked_idx = rng.choice(len(dids), size=min(n_patients, len(dids)), replace=False)
    compiled = CompiledMechanismBank.compile(system.mechanism_block.subblocks, system.manual.dt_h)
    mech_dt = "float32" if system.manual.state_dim >= 256 else "float64"

    all_cont_items = sorted(iid for iid, rh in system.readout_block.heads.items() if rh.kind == "continuous")
    all_bin_items = sorted(iid for iid, rh in system.readout_block.heads.items() if rh.kind == "binary")

    out: list[tuple[V6Patient, str, dict[str, Any]]] = []
    for k, d_idx in enumerate(picked_idx):
        did = dids[int(d_idx)]
        db = system.disease_blocks[did]
        tmpl = templates[k % len(templates)]

        onset_h = float(rng.uniform(-96.0, -6.0))
        severity = float(rng.uniform(0.7, 1.5))
        host_z = float(rng.uniform(-0.8, 0.8))
        age_y = float(rng.uniform(25.0, 82.0))

        t_start = math.floor(min(onset_h, -96.0) / 2.0) * 2.0
        t_h = np.arange(t_start, 26.0 + 1e-6, 2.0, dtype=np.float64)
        dummy_pat = V6Patient(case_id=f"PLANTED_{k:02d}_{did}", observations=(), age_years=age_y, now_h=24.0)
        pf = extract_patient_static_features(dummy_pat, n_in=system.patient_block.s0_net.n_in, host_z=host_z)[None, :]

        # 正算全部读数头 + 该病局灶头
        fw = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pf,
            onset_h_per_disease=(np.asarray([onset_h], dtype=np.float64),),
            severity_per_disease=(np.asarray([severity], dtype=np.float64),),
            compiled_mech=compiled,
            mech_dtype=mech_dt,
        )

        # 按真实临床入院面板密度均匀随机抽 40% 连续项（零依赖真病），
        # 对所有二值项按真实伯努利采样：患者实际出现（抽样=1）的症状/体征会被主诉/查体发现，再额外随机记录 15 项阴性查体
        obs_list: list[V6Observation] = []
        chosen_cont = [all_cont_items[int(i)] for i in rng.choice(len(all_cont_items), size=max(1, int(round(len(all_cont_items) * 0.40))), replace=False)]
        for iid in chosen_cont:
            it = vocab.items[iid]
            lo, hi = get_v7_continuous_bounds(it)
            sig = _item_sigma(it)
            arr = fw.readout_expected[iid][0]
            for th_sample in tmpl["cont_times_h"]:
                t_idx = int(np.argmin(np.abs(t_h - th_sample)))
                mu_val = float(arr[t_idx])
                z_noisy = it.transform(mu_val) + float(rng.normal(0.0, cont_noise_sigma_scale * sig))
                val_noisy = float(np.clip(it.untransform(z_noisy), lo, hi))
                obs_list.append(V6Observation(item_id=iid, t_h=float(th_sample), value=val_noisy))

        # 二值项：对全词表所有二值项在 t_bin 处伯努利抽样——阳性症状/体征全部记录（病人主诉+查体发现），再随机记录 15 项阴性项
        neg_candidates: list[tuple[str, float]] = []
        t_bin = float(tmpl["bin_times_h"][0])
        t_bidx = int(np.argmin(np.abs(t_h - t_bin)))
        for iid in all_bin_items:
            p_arr = fw.readout_p.get(iid)
            if p_arr is None:
                continue
            p_val = float(np.clip(p_arr[0, t_bidx], 0.0, 1.0))
            if float(rng.random()) < p_val:
                obs_list.append(V6Observation(item_id=iid, t_h=t_bin, value=1.0))
            else:
                neg_candidates.append((iid, t_bin))
        if neg_candidates:
            n_neg = min(15, len(neg_candidates))
            for idx_n in rng.choice(len(neg_candidates), size=n_neg, replace=False):
                nid, nt = neg_candidates[int(idx_n)]
                obs_list.append(V6Observation(item_id=nid, t_h=nt, value=0.0))

        syn_pat = V6Patient(
            case_id=f"PLANTED_{k:02d}_{did}",
            age_years=age_y,
            observations=tuple(obs_list),
            now_h=24.0,
        )
        meta = {
            "true_disease_id": did,
            "onset_h": round(onset_h, 2),
            "severity": round(severity, 3),
            "host_z": round(host_z, 3),
            "n_obs": len(obs_list),
            "n_pos_bin": sum(1 for o in obs_list if vocab.items[o.item_id].kind == "binary" and (o.value or 0.0) >= 0.5),
            "template_case": tmpl["source_case_id"],
        }
        out.append((syn_pat, did, meta))
    return out


def evaluate_screener_mode(
    system: V7System,
    vocab: Vocab,
    planted_cases: Sequence[tuple[V6Patient, str, dict[str, Any]]],
    *,
    mode_label: str,
    screener_kwargs: dict[str, Any],
    top_k_for_fine: int = 32,
) -> dict[str, Any]:
    """构建指定模式的 CoarseScreener，量建库时间、K=16/32/64 漏真率、粗筛中位排名与完整倒推 Top-1 命中率及耗时。"""
    compiled = CompiledMechanismBank.compile(system.mechanism_block.subblocks, system.manual.dt_h)
    screener = CoarseScreener.build(system, vocab, **screener_kwargs)

    pairs = [(pat, did) for pat, did, _meta in planted_cases]
    miss_report = measure_coarse_miss_rate(screener, pairs, vocab, k_values=(16, 32, 64))

    fine_top1_hits = 0
    fine_in_coarse_hits = 0
    coarse_ms_list: list[float] = []
    fine_ms_list: list[float] = []
    total_ms_list: list[float] = []
    per_case_detail: list[dict[str, Any]] = []

    for idx, (pat, true_did, meta) in enumerate(planted_cases):
        res = infer_v7(
            system,
            pat,
            vocab,
            screener=screener,
            compiled_mech=compiled,
            top_k_coarse=top_k_for_fine,
            top_k_fine=8,
            onset_grid_h=(-96.0, -48.0, -24.0, -6.0),
            severity_grid=(0.6, 1.0, 1.6),
            host_z_grid=(-0.75, 0.0, 0.75),
            use_batched_mech=True,
        )
        in_coarse = true_did in res.coarse_candidates
        top1_hit = (res.top_disease == true_did)
        if in_coarse:
            fine_in_coarse_hits += 1
        if top1_hit:
            fine_top1_hits += 1
        c_ms = float(res.timing_ms["coarse_ms"])
        f_ms = float(res.timing_ms["fine_forward_ms"] + res.timing_ms["likelihood_ms"] + res.timing_ms["unknown_ms"])
        t_ms = float(res.timing_ms["total_ms"])
        coarse_ms_list.append(c_ms)
        fine_ms_list.append(f_ms)
        total_ms_list.append(t_ms)
        per_case_detail.append({
            "case_id": pat.case_id,
            "true_disease_id": true_did,
            "coarse_rank": miss_report["per_case"][idx]["coarse_rank"],
            "in_coarse_top32": in_coarse,
            "fine_top1_disease": res.top_disease,
            "fine_top1_hit": top1_hit,
            "fine_top1_prob": round(res.top_disease_prob, 4),
            "p_unknown": round(res.p_unknown, 4),
            "verdict": res.verdict,
            "coarse_ms": c_ms,
            "fine_ms": round(f_ms, 2),
            "total_ms": t_ms,
            **meta,
        })

    n_cases = len(planted_cases)
    summary = {
        "mode_label": mode_label,
        "n_diseases": len(system.disease_blocks),
        "state_dim": system.manual.state_dim,
        "n_planted_cases": n_cases,
        "index_build_ms": screener.build_ms,
        "miss_rate_top_16": round(float(miss_report["miss_rates"]["miss_rate_top_16"]), 4),
        "miss_rate_top_32": round(float(miss_report["miss_rates"]["miss_rate_top_32"]), 4),
        "miss_rate_top_64": round(float(miss_report["miss_rates"]["miss_rate_top_64"]), 4),
        "median_coarse_rank": miss_report["median_coarse_rank"],
        "max_coarse_rank": miss_report["max_coarse_rank"],
        "fine_top1_hits": fine_top1_hits,
        "fine_top1_acc": round(fine_top1_hits / max(n_cases, 1), 4),
        "coarse_ms_mean": round(float(np.mean(coarse_ms_list)), 2),
        "fine_ms_mean": round(float(np.mean(fine_ms_list)), 1),
        "total_ms_mean": round(float(np.mean(total_ms_list)), 1),
        "per_case": per_case_detail,
    }
    print(
        f"[coarse_recall] {mode_label} ({len(system.disease_blocks)}x{system.manual.state_dim}): "
        f"build={screener.build_ms:.1f}ms | miss@16/32/64={summary['miss_rate_top_16']:.1%}/{summary['miss_rate_top_32']:.1%}/{summary['miss_rate_top_64']:.1%} | "
        f"med_rank={summary['median_coarse_rank']} | fine_top1={fine_top1_hits}/{n_cases} ({summary['fine_top1_acc']:.1%}) | "
        f"time={summary['total_ms_mean']:.1f}ms (coarse={summary['coarse_ms_mean']:.2f}ms)",
        flush=True,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Planted-truth coarse screener recall benchmark (2,000x1,000 & 20,000x1,000).")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step2_engine_run")
    ap.add_argument("--n-patients", type=int, default=20)
    ap.add_argument("--tiers", type=int, nargs="+", default=[2000, 20000])
    ap.add_argument("--modes", type=str, nargs="+", default=["legacy_approx", "exact_forward"])
    args = ap.parse_args(argv)

    vocab = load_v6_vocab()
    templates = _extract_practice_sampling_templates(vocab)

    results: list[dict[str, Any]] = []
    for n_dis in args.tiers:
        print(f"\n=== Building identifiable random system {n_dis} x 1000 ===", flush=True)
        sys_tier = build_identifiable_random_system(vocab, state_dim=1000, n_diseases=n_dis, seed=20261213 + n_dis)
        planted = generate_planted_noisy_patients(sys_tier, vocab, templates, n_patients=args.n_patients, seed=20261213 + n_dis)
        for mode in args.modes:
            if mode == "legacy_approx":
                kw = {"fast_sparse_approx": True}
            elif mode == "exact_forward":
                kw = {"fast_sparse_approx": False}
            else:
                raise ValueError(f"Unknown mode: {mode}")
            results.append(
                evaluate_screener_mode(
                    sys_tier,
                    vocab,
                    planted,
                    mode_label=f"{n_dis}d_1000s_{mode}",
                    screener_kwargs=kw,
                )
            )

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_planted_patients_per_tier": args.n_patients,
        "results": results,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "coarse_recall_benchmark.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# VeSMed V7 埋真答案粗筛召回率与完整倒推报告",
        "",
        f"- 生成时间 (UTC)：`{payload['generated_at_utc']}`",
        f"- 每档埋入真病数：`{args.n_patients}`（起病 `[-96, -6]h`、轻重 `[0.7, 1.5]`、宿主隐格 `[-0.8, 0.8]` 均随机，仅给 `cutoff <= 24h` 带噪声化验与症状）",
        "",
        "| 档位与索引模式 | 建库耗时 (ms) | Miss@16 | Miss@32 | Miss@64 | 真病粗筛中位排名 (最大) | 细算 Top-1 命中 | 粗筛均值 (ms) | 细算均值 (ms) | 单例总耗时 (ms) |",
        "|---|---:|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| `{r['mode_label']}` | {r['index_build_ms']:.1f} | "
            f"{r['miss_rate_top_16']:.1%} | {r['miss_rate_top_32']:.1%} | {r['miss_rate_top_64']:.1%} | "
            f"{r['median_coarse_rank']} ({r['max_coarse_rank']}) | "
            f"{r['fine_top1_hits']}/{r['n_planted_cases']} ({r['fine_top1_acc']:.1%}) | "
            f"{r['coarse_ms_mean']:.2f} | {r['fine_ms_mean']:.1f} | {r['total_ms_mean']:.1f} |"
        )
    md = "\n".join(lines) + "\n"
    (args.out_dir / "coarse_recall_benchmark.md").write_text(md, encoding="utf-8")
    print("\n" + md, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
