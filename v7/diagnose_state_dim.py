"""VeSMed V7 状态线格数三档（D=16 / 24 / 48）容量诊断脚本（仅当诊断用，绝不进成品）。

严格遵守《VeSMed：定下来的架构和第一步》第五节第 3 条与第九节第 1 条：
1. 仅使用 v7/pilot_practice_manifest.json 中的 6 例练习病例（其中 5 例名单内计主项 STE，1 例名单外不参与）；
2. 明确划分：
   - 参与调共享块（Train，3 例）：PNEUMONIA_BACTERIAL_CAP_PMC13402538、CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482、DILI_AZITHROMYCIN_PMC13578465；
   - 留出不参与调共享块（Holdout Val，2 例）：PNEUMONIA_VIRAL_COVID19_PMC7008073、PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164；
   留出病例严禁改动共享病人块/机制块/读数块，仅允许用其 cutoff_day (Day 1) 以前的化验配自身病块与 (onset_h, severity, host_z)，
   再锁死权重拿 Day 2 以后的真实化验按 SPEC 写死的 STE 公式算成绩；
3. 纯 NumPy 手写 SPSA + Adam（无需 PyTorch/SciPy）；
4. 调出的临时权重只写仓库外隔离目录 C:\\Users\\wangw\\.yakuai\\scratch\\vesmed_step2_20261213\\diag_out\\，
   仓库里任何成品代码不读该目录；仓库内仅保留本诊断脚本、日志 v7/diagnostics_weight_fit_log.jsonl 与汇总表。

用法:
  python -m v7.diagnose_state_dim --out-dir v7/step2_engine_run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from v6.physiology import BATHTUB_ITEM_IDS
from v6.schema import V6Patient, load_patient_from_case_json, load_v6_vocab
from vocab.vocab import Vocab

from .benchmark_progressive import (
    BenchmarkCaseEntry,
    FutureLabTarget,
    extract_future_targets,
    load_case_entries,
    load_early_patient_with_result_delay,
    score_trajectory_predictions,
)
from .engine_blocks import (
    DiseaseBlock,
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    ReadoutHead,
    SparseMLPBlock,
    V7System,
    build_random_system,
)
from .engine_forward import CompiledMechanismBank, forward_simulate
from .engine_inference import (
    extract_patient_static_features,
    map_v6_actions_to_v7_treatments,
)
from .freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest

ROOT = Path(__file__).resolve().parents[1]
PILOT_MANIFEST = ROOT / "v7" / "pilot_practice_manifest.json"
DEFAULT_DIAG_QUARANTINE_DIR = Path(r"C:\Users\wangw\.yakuai\scratch\vesmed_step2_20261213\diag_out")
DIAG_LOG_PATH = ROOT / "v7" / "diagnostics_weight_fit_log.jsonl"

TRAIN_CASE_IDS: tuple[str, ...] = (
    "PNEUMONIA_BACTERIAL_CAP_PMC13402538",
    "CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482",
    "DILI_AZITHROMYCIN_PMC13578465",
)
VAL_HOLDOUT_CASE_IDS: tuple[str, ...] = (
    "PNEUMONIA_VIRAL_COVID19_PMC7008073",
    "PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164",
)


def _pack_system_shared_and_diseases(
    system: V7System,
    disease_ids: Sequence[str],
    *,
    include_shared: bool,
) -> tuple[np.ndarray, list[tuple[str, Any, int]]]:
    """把指定模块（共享块和/或指定病块）打平成一个一维参数向量，便于 SPSA 统一更新。"""
    parts: list[np.ndarray] = []
    layout: list[tuple[str, Any, int]] = []

    def _add(tag: str, key: Any, mlp: SparseMLPBlock) -> None:
        v = mlp.flat_params()
        parts.append(v)
        layout.append((tag, key, len(v)))

    if include_shared:
        _add("pat_s0", None, system.patient_block.s0_net)
        _add("pat_h", None, system.patient_block.h_net)
        for idx, sb in enumerate(system.mechanism_block.subblocks):
            _add("mech_sb", idx, sb.net)
        for iid in sorted(system.readout_block.heads.keys()):
            _add("read_head", iid, system.readout_block.heads[iid].net)

    for did in disease_ids:
        _add("dis_core", did, system.disease_blocks[did].core_net)

    vec = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float64)
    return vec, layout


def _unpack_to_system(
    base_system: V7System,
    vec: np.ndarray,
    layout: Sequence[tuple[str, Any, int]],
) -> V7System:
    """用新参数向量无副作用重建 V7System（不修改原对象）。"""
    s0_net = base_system.patient_block.s0_net
    h_net = base_system.patient_block.h_net
    sbs = list(base_system.mechanism_block.subblocks)
    heads = dict(base_system.readout_block.heads)
    diseases = dict(base_system.disease_blocks)

    pos = 0
    for tag, key, sz in layout:
        sl = vec[pos : pos + sz]
        pos += sz
        if tag == "pat_s0":
            s0_net = s0_net.with_flat_params(sl)
        elif tag == "pat_h":
            h_net = h_net.with_flat_params(sl)
        elif tag == "mech_sb":
            old = sbs[key]
            sbs[key] = MechanismSubblock(
                subblock_id=old.subblock_id,
                read_slots=old.read_slots,
                read_lags_h=old.read_lags_h,
                drive_slots=old.drive_slots,
                phys_treatment_channels=old.phys_treatment_channels,
                write_slots=old.write_slots,
                net=old.net.with_flat_params(sl),
                is_feedback=old.is_feedback,
            )
        elif tag == "read_head":
            old_h = heads[key]
            heads[key] = ReadoutHead(
                item_id=old_h.item_id,
                kind=old_h.kind,
                read_slots=old_h.read_slots,
                read_lags_h=old_h.read_lags_h,
                readout_treatment_channels=old_h.readout_treatment_channels,
                net=old_h.net.with_flat_params(sl),
                half_life_h=old_h.half_life_h,
                lag_h=old_h.lag_h,
            )
        elif tag == "dis_core":
            old_d = diseases[key]
            diseases[key] = DiseaseBlock(
                disease_id=old_d.disease_id,
                parent_group=old_d.parent_group,
                name_ja=old_d.name_ja,
                name_en=old_d.name_en,
                read_global_slots=old_d.read_global_slots,
                write_drive_slots=old_d.write_drive_slots,
                core_net=old_d.core_net.with_flat_params(sl),
                tau_z_h=old_d.tau_z_h,
                etio_treatment_channels=old_d.etio_treatment_channels,
                focal_heads=old_d.focal_heads,
            )

    return V7System(
        manual=base_system.manual,
        patient_block=PatientBlock(
            write_s0_slots=base_system.patient_block.write_s0_slots,
            h_dim=base_system.patient_block.h_dim,
            s0_net=s0_net,
            h_net=h_net,
            baseline_item_ids=base_system.patient_block.baseline_item_ids,
            baseline_net=base_system.patient_block.baseline_net,
            n_host_latents=base_system.patient_block.n_host_latents,
        ),
        mechanism_block=MechanismBlock(subblocks=tuple(sbs)),
        readout_block=ReadoutBlock(heads=heads),
        disease_blocks=diseases,
    )


def _extract_early_bathtub_targets(pat_early: V6Patient, vocab: Vocab) -> list[FutureLabTarget]:
    """把 day <= cutoff_day 的连续浴缸观测也整理成 FutureLabTarget 格式，复用同一套 STE 打分公式。"""
    buckets: dict[tuple[str, int], tuple[float, float]] = {}
    for o in pat_early.observations:
        if o.value is None or o.censor_rule is not None or o.item_id not in BATHTUB_ITEM_IDS:
            continue
        it = vocab.items.get(o.item_id)
        if it is None or it.kind != "continuous" or not math.isfinite(float(o.value)):
            continue
        b = int(round(o.t_h / 24.0 * 2.0))
        prev = buckets.get((o.item_id, b))
        if prev is None or o.t_h >= prev[0] - 1e-9:
            buckets[(o.item_id, b)] = (o.t_h, float(o.value))
    out: list[FutureLabTarget] = []
    for (iid, _b), (th, val) in sorted(buckets.items(), key=lambda kv: (kv[1][0], kv[0][0])):
        it = vocab.items[iid]
        out.append(FutureLabTarget(iid, round(th / 24.0, 2), th, val, it.unit or "", True))
    return out


def _eval_case_ste(
    system: V7System,
    compiled_mech: CompiledMechanismBank,
    did: str,
    pat_for_actions: V6Patient,
    targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    *,
    onset_h: float,
    severity: float,
    host_z: float,
    t_h: np.ndarray,
) -> float:
    if not targets:
        return 0.0
    needed = tuple(sorted({t.item_id for t in targets}))
    n_in = system.patient_block.s0_net.n_in
    pat_feat = extract_patient_static_features(pat_for_actions, n_in=n_in, host_z=host_z)[None, :]
    fw = forward_simulate(
        manual=system.manual,
        patient_block=system.patient_block,
        mechanism_block=system.mechanism_block,
        readout_block=system.readout_block,
        diseases=(system.disease_blocks[did],),
        vocab=vocab,
        t_h=t_h,
        patient_features=pat_feat,
        onset_h_per_disease=(np.asarray([onset_h], dtype=np.float64),),
        severity_per_disease=(np.asarray([severity], dtype=np.float64),),
        treatments=map_v6_actions_to_v7_treatments(pat_for_actions),
        only_readout_items=needed,
        use_batched_mech=True,
        compiled_mech=compiled_mech,
    )
    preds: dict[tuple[str, float], float] = {}
    for tgt in targets:
        arr = fw.readout_expected.get(tgt.item_id)
        if arr is not None:
            t_idx = int(np.argmin(np.abs(t_h - tgt.t_h)))
            preds[(tgt.item_id, tgt.day)] = float(arr[0, t_idx])
    sc = score_trajectory_predictions(targets, preds, vocab, bathtub_only=True)
    return float(sc.ste_mean_item_weighted if sc.ste_mean_item_weighted is not None else 10.0)


def _spsa_adam_minimize(
    loss_fn,
    x0: np.ndarray,
    *,
    n_steps: int,
    lr: float,
    eps_init: float,
    rng: np.random.Generator,
    l2_reg: float = 1e-4,
) -> tuple[np.ndarray, float, list[float]]:
    """纯 NumPy 手写 SPSA + Adam（每步仅 2 次前向求双向有限差分随机梯度，保留历史最优解）。"""
    x = x0.astype(np.float64).copy()
    m = np.zeros_like(x)
    v = np.zeros_like(x)
    b1, b2, adam_eps = 0.9, 0.999, 1e-8

    best_loss = float(loss_fn(x))
    best_x = x.copy()
    trace = [round(best_loss, 4)]

    for step in range(1, n_steps + 1):
        frac = (step - 1) / max(n_steps, 1)
        c_k = eps_init * ((1.0 - 0.7 * frac) ** 0.5)
        lr_k = lr * (0.5 * (1.0 + math.cos(math.pi * frac)))
        lr_k = max(lr_k, lr * 0.08)

        delta = rng.choice((-1.0, 1.0), size=x.shape)
        lp = float(loss_fn(x + c_k * delta)) + l2_reg * float(np.mean((x + c_k * delta) ** 2))
        lm = float(loss_fn(x - c_k * delta)) + l2_reg * float(np.mean((x - c_k * delta) ** 2))
        grad = ((lp - lm) / (2.0 * c_k)) * delta + 2.0 * l2_reg * x / max(len(x), 1)
        grad = np.clip(grad, -5.0, 5.0)

        m = b1 * m + (1.0 - b1) * grad
        v = b2 * v + (1.0 - b2) * (grad * grad)
        m_hat = m / (1.0 - b1 ** step)
        v_hat = v / (1.0 - b2 ** step)
        x = x - lr_k * m_hat / (np.sqrt(v_hat) + adam_eps)

        # 每 10 步或末步记录真实评估并更新精英解
        if step % 10 == 0 or step == n_steps:
            cur_loss = float(loss_fn(x))
            if cur_loss < best_loss:
                best_loss = cur_loss
                best_x = x.copy()
            trace.append(round(best_loss, 4))

    return best_x, best_loss, trace


def run_single_dim_diagnosis(
    state_dim: int,
    entries_by_id: dict[str, BenchmarkCaseEntry],
    vocab: Vocab,
    *,
    train_steps: int = 180,
    val_steps: int = 90,
    seed: int = 20261213,
    quarantine_dir: Path = DEFAULT_DIAG_QUARANTINE_DIR,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed + state_dim)

    # 准备 5 例名单内病例的观测与预测目标
    all_in_ids = TRAIN_CASE_IDS + VAL_HOLDOUT_CASE_IDS
    case_data: dict[str, dict[str, Any]] = {}
    for cid in all_in_ids:
        entry = entries_by_id[cid]
        pat_full = load_patient_from_case_json(entry.path, vocab)
        pat_early, _ = load_early_patient_with_result_delay(entry.path, vocab, entry.cutoff_day)
        early_tgts = _extract_early_bathtub_targets(pat_early, vocab)
        future_tgts = [t for t in extract_future_targets(pat_full, vocab, entry.cutoff_day, entry.horizon_end_day) if t.is_bathtub]
        ro_h = float(pat_early.reported_onset_h) if pat_early.reported_onset_h is not None else -48.0
        t_start = math.floor(min(ro_h, -48.0) / 2.0) * 2.0
        t_end = math.ceil((entry.horizon_end_day * 24.0) / 2.0) * 2.0 + 4.0
        t_h = np.arange(t_start, t_end + 1e-6, 2.0, dtype=np.float64)
        case_data[cid] = {
            "entry": entry,
            "pat_early": pat_early,
            "early_targets": early_tgts,
            "future_targets": future_tgts,
            "all_targets": early_tgts + future_tgts,
            "default_onset_h": ro_h,
            "t_h": t_h,
        }

    # 构建该档位 D 的随机初始 V7System（仅建 27 项浴缸读数头 + 5 张对应病块，每块形状完全同 SPEC）
    base_sys = build_random_system(
        vocab,
        state_dim=state_dim,
        n_diseases=len(all_in_ids),
        seed=seed,
        readout_items=list(BATHTUB_ITEM_IDS),
        subblock_write_width=6,
        enable_focal_heads_per_disease=0,
    )
    # 映射到 5 个病例对应病块 ID
    syn_list = list(base_sys.disease_blocks.values())
    mapped_diseases: dict[str, DiseaseBlock] = {}
    for cid, db in zip(all_in_ids, syn_list):
        mapped_diseases[cid] = DiseaseBlock(
            disease_id=cid,
            parent_group="diag_group",
            name_ja=cid,
            name_en=cid,
            read_global_slots=db.read_global_slots,
            write_drive_slots=db.write_drive_slots,
            core_net=db.core_net,
            tau_z_h=db.tau_z_h,
            etio_treatment_channels=db.etio_treatment_channels,
            focal_heads={},
        )
    sys_init = V7System(
        manual=base_sys.manual,
        patient_block=base_sys.patient_block,
        mechanism_block=base_sys.mechanism_block,
        readout_block=base_sys.readout_block,
        disease_blocks=mapped_diseases,
    )

    # --- Stage 1: 仅在 Train 3 例上联合调共享块（病人/机制/读数）+ Train 3 张病块 ---
    x_train0, layout_train = _pack_system_shared_and_diseases(sys_init, TRAIN_CASE_IDS, include_shared=True)
    # 附带 3 例 Train 的 (onset_shift, severity, host_z) 共 9 个个体标量
    lat0_train = np.zeros(len(TRAIN_CASE_IDS) * 3, dtype=np.float64)
    full_x0 = np.concatenate([x_train0, lat0_train])
    n_w_train = len(x_train0)

    def _train_loss(vec: np.ndarray) -> float:
        sys_cur = _unpack_to_system(sys_init, vec[:n_w_train], layout_train)
        bank = CompiledMechanismBank.compile(sys_cur.mechanism_block.subblocks, sys_cur.manual.dt_h)
        lat = vec[n_w_train:]
        errs: list[float] = []
        for idx, cid in enumerate(TRAIN_CASE_IDS):
            cd = case_data[cid]
            onset_h = cd["default_onset_h"] + float(np.clip(lat[3 * idx] * 24.0, -72.0, 24.0))
            sev = float(np.clip(1.0 + 0.5 * lat[3 * idx + 1], 0.4, 2.4))
            hz = float(np.clip(lat[3 * idx + 2], -1.5, 1.5))
            errs.append(_eval_case_ste(sys_cur, bank, cid, cd["pat_early"], cd["all_targets"], vocab, onset_h=onset_h, severity=sev, host_z=hz, t_h=cd["t_h"]))
        return float(np.mean(errs))

    t_tr0 = time.perf_counter()
    best_train_vec, best_train_loss, train_trace = _spsa_adam_minimize(
        _train_loss, full_x0, n_steps=train_steps, lr=0.04, eps_init=0.06, rng=rng
    )
    train_s = round(time.perf_counter() - t_tr0, 2)

    sys_trained = _unpack_to_system(sys_init, best_train_vec[:n_w_train], layout_train)
    bank_locked = CompiledMechanismBank.compile(sys_trained.mechanism_block.subblocks, sys_trained.manual.dt_h)

    # 评估 Train 3 例各自在未来窗口 (day > 1) 的 STE
    train_per_case: dict[str, dict[str, float]] = {}
    lat_tr = best_train_vec[n_w_train:]
    for idx, cid in enumerate(TRAIN_CASE_IDS):
        cd = case_data[cid]
        onset_h = cd["default_onset_h"] + float(np.clip(lat_tr[3 * idx] * 24.0, -72.0, 24.0))
        sev = float(np.clip(1.0 + 0.5 * lat_tr[3 * idx + 1], 0.4, 2.4))
        hz = float(np.clip(lat_tr[3 * idx + 2], -1.5, 1.5))
        ste_early = _eval_case_ste(sys_trained, bank_locked, cid, cd["pat_early"], cd["early_targets"], vocab, onset_h=onset_h, severity=sev, host_z=hz, t_h=cd["t_h"])
        ste_future = _eval_case_ste(sys_trained, bank_locked, cid, cd["pat_early"], cd["future_targets"], vocab, onset_h=onset_h, severity=sev, host_z=hz, t_h=cd["t_h"])
        train_per_case[cid] = {
            "early_ste": round(ste_early, 4),
            "future_ste": round(ste_future, 4),
        }

    # --- Stage 2: 共享块 100% 锁死！对 Val 2 例仅凭 Day <= 1 化验配自身病块 + (onset, sev, host_z)，再算 Day > 1 留出 STE ---
    val_per_case: dict[str, dict[str, Any]] = {}
    val_fitted_vecs: dict[str, np.ndarray] = {}
    t_val0 = time.perf_counter()

    for cid in VAL_HOLDOUT_CASE_IDS:
        cd = case_data[cid]
        x_val0, layout_val = _pack_system_shared_and_diseases(sys_trained, (cid,), include_shared=False)
        n_wv = len(x_val0)
        full_v0 = np.concatenate([x_val0, np.zeros(3, dtype=np.float64)])

        def _val_early_loss(vec: np.ndarray) -> float:
            sys_v = _unpack_to_system(sys_trained, vec[:n_wv], layout_val)
            onset_h = cd["default_onset_h"] + float(np.clip(vec[n_wv] * 24.0, -72.0, 24.0))
            sev = float(np.clip(1.0 + 0.5 * vec[n_wv + 1], 0.4, 2.4))
            hz = float(np.clip(vec[n_wv + 2], -1.5, 1.5))
            # 严格只用 early_targets (day <= cutoff_day=1.0)，绝不偷看 future_targets！
            return _eval_case_ste(sys_v, bank_locked, cid, cd["pat_early"], cd["early_targets"], vocab, onset_h=onset_h, severity=sev, host_z=hz, t_h=cd["t_h"])

        best_v_vec, best_early_ste, v_trace = _spsa_adam_minimize(
            _val_early_loss, full_v0, n_steps=val_steps, lr=0.04, eps_init=0.06, rng=rng
        )
        val_fitted_vecs[cid] = best_v_vec

        # 锁死后在未见过的 future_targets (day > 1.0) 上算留出主项 STE
        sys_v_best = _unpack_to_system(sys_trained, best_v_vec[:n_wv], layout_val)
        onset_v = cd["default_onset_h"] + float(np.clip(best_v_vec[n_wv] * 24.0, -72.0, 24.0))
        sev_v = float(np.clip(1.0 + 0.5 * best_v_vec[n_wv + 1], 0.4, 2.4))
        hz_v = float(np.clip(best_v_vec[n_wv + 2], -1.5, 1.5))
        future_ste = _eval_case_ste(sys_v_best, bank_locked, cid, cd["pat_early"], cd["future_targets"], vocab, onset_h=onset_v, severity=sev_v, host_z=hz_v, t_h=cd["t_h"])
        val_per_case[cid] = {
            "early_fit_ste_day_le_1": round(best_early_ste, 4),
            "holdout_future_ste_day_gt_1": round(future_ste, 4),
            "fitted_onset_h": round(onset_v, 2),
            "fitted_severity": round(sev_v, 3),
            "fitted_host_z": round(hz_v, 3),
            "early_trace": v_trace,
        }
    val_s = round(time.perf_counter() - t_val0, 2)

    # 临时拟合权重严格写入仓库外隔离目录（绝不写入仓库内）
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    entry_id = f"DIAG-20261213-D{state_dim}"
    artifact_path = quarantine_dir / f"{entry_id}.npz"
    save_payload = {
        "train_shared_and_diseases": best_train_vec,
        **{f"val_{cid}": v for cid, v in val_fitted_vecs.items()},
    }
    np.savez_compressed(artifact_path, **save_payload)

    mean_train_future = float(np.mean([r["future_ste"] for r in train_per_case.values()]))
    mean_val_early = float(np.mean([r["early_fit_ste_day_le_1"] for r in val_per_case.values()]))
    mean_val_future = float(np.mean([r["holdout_future_ste_day_gt_1"] for r in val_per_case.values()]))

    return {
        "entry_id": entry_id,
        "state_dim": state_dim,
        "n_mech_subblocks": len(sys_init.mechanism_block.subblocks),
        "n_shared_plus_train_params": n_w_train,
        "optimizer": "SPSA_Adam_NumPy",
        "train_steps": train_steps,
        "val_steps_per_case": val_steps,
        "train_elapsed_s": train_s,
        "val_elapsed_s": val_s,
        "total_elapsed_s": round(time.perf_counter() - t0, 2),
        "train_all_ste_final": round(best_train_loss, 4),
        "train_future_ste_mean": round(mean_train_future, 4),
        "val_holdout_early_ste_mean": round(mean_val_early, 4),
        "val_holdout_future_ste_mean": round(mean_val_future, 4),
        "train_trace": train_trace,
        "train_per_case": train_per_case,
        "val_per_case": val_per_case,
        "artifact_quarantine_path": str(artifact_path),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="V7 D=16/24/48 capacity diagnosis on 6 practice cases (weights quarantined outside repo).")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step2_engine_run")
    ap.add_argument("--quarantine-dir", type=Path, default=DEFAULT_DIAG_QUARANTINE_DIR)
    ap.add_argument("--dims", type=int, nargs="+", default=[16, 24, 48])
    ap.add_argument("--train-steps", type=int, default=180)
    ap.add_argument("--val-steps", type=int, default=90)
    ap.add_argument("--seed", type=int, default=20261213)
    args = ap.parse_args(argv)

    # 铁律检查：隔离目录必须在仓库根目录之外
    q_res = args.quarantine_dir.resolve()
    root_res = ROOT.resolve()
    if root_res in q_res.parents or q_res == root_res:
        raise RuntimeError(f"Refusing to write diagnostic weights inside repository: {q_res}")

    ok_before, errs_before = verify_manifest(DEFAULT_MANIFEST_PATH)
    if not ok_before:
        raise RuntimeError(f"Frozen V6 verification failed before diagnosis: {errs_before}")
    prod_sha_before = hashlib.sha256(DEFAULT_MANIFEST_PATH.read_bytes()).hexdigest()

    vocab = load_v6_vocab()
    entries = load_case_entries(manifest_path=PILOT_MANIFEST)
    entries_by_id = {e.case_id: e for e in entries}

    dim_results: list[dict[str, Any]] = []
    for d in args.dims:
        res = run_single_dim_diagnosis(
            d,
            entries_by_id,
            vocab,
            train_steps=args.train_steps,
            val_steps=args.val_steps,
            seed=args.seed,
            quarantine_dir=q_res,
        )
        dim_results.append(res)

    ok_after, errs_after = verify_manifest(DEFAULT_MANIFEST_PATH)
    prod_sha_after = hashlib.sha256(DEFAULT_MANIFEST_PATH.read_bytes()).hexdigest()
    prod_untouched = bool(ok_after and prod_sha_before == prod_sha_after)

    # 判断哪一档不再显著变好（看留出 Val 未来预测 STE，容忍阈值 0.05 STE）
    best_dim = min(dim_results, key=lambda r: r["val_holdout_future_ste_mean"])["state_dim"]
    val_map = {r["state_dim"]: r["val_holdout_future_ste_mean"] for r in dim_results}
    selected_dim = dim_results[0]["state_dim"]
    for prev_r, cur_r in zip(dim_results[:-1], dim_results[1:]):
        if prev_r["val_holdout_future_ste_mean"] - cur_r["val_holdout_future_ste_mean"] > 0.05:
            selected_dim = cur_r["state_dim"]

    conclusion = (
        f"Holdout val future STE across dims={args.dims}: {val_map}; "
        f"min_val_dim={best_dim}, plateau_selected_dim={selected_dim} (tolerance 0.05 STE). "
        f"Note: only 5 in-deck cases (3 train / 2 holdout val); confidence is low-to-moderate and serves as an engineering sizing check only."
    )

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # 写入 SPEC 8.3 诊断记录本（每档一条）
    with DIAG_LOG_PATH.open("a", encoding="utf-8") as fh:
        for r in dim_results:
            log_row = {
                "entry_id": r["entry_id"],
                "date_utc": now_utc,
                "purpose": "slot_dim_selection_16_24_48",
                "state_dim_tested": r["state_dim"],
                "optimizer": f"{r['optimizer']} (train_steps={r['train_steps']}, val_steps={r['val_steps_per_case']})",
                "train_practice_cases": list(TRAIN_CASE_IDS),
                "val_holdout_practice_cases": list(VAL_HOLDOUT_CASE_IDS),
                "blocks_tuned": [
                    "patient_block (train only)",
                    "mechanism_block (train only)",
                    "readout_block_27_bathtubs (train only)",
                    "train_disease_blocks (train only)",
                    "val_disease_blocks + onset/sev/host_z (val day<=1 only)",
                ],
                "metrics_train": {
                    "ste_all_days": r["train_all_ste_final"],
                    "ste_future_days": r["train_future_ste_mean"],
                },
                "metrics_val_holdout": {
                    "ste_early_day_le_1": r["val_holdout_early_ste_mean"],
                    "ste_future_day_gt_1": r["val_holdout_future_ste_mean"],
                },
                "conclusion": conclusion,
                "artifact_quarantine_path": r["artifact_quarantine_path"],
                "verified_not_in_production": True,
                "production_weights_sha256_before_and_after_match": prod_untouched,
            }
            fh.write(json.dumps(log_row, ensure_ascii=False) + "\n")

    summary = {
        "generated_at_utc": now_utc,
        "train_cases": list(TRAIN_CASE_IDS),
        "val_holdout_cases": list(VAL_HOLDOUT_CASE_IDS),
        "out_of_deck_excluded_from_ste": ["NSTI_GROUP_A_STREP_PMC13398231"],
        "quarantine_dir": str(q_res),
        "production_untouched_verified": prod_untouched,
        "plateau_selected_dim": selected_dim,
        "best_val_dim": best_dim,
        "conclusion": conclusion,
        "dims": dim_results,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "state_dim_diagnosis.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# VeSMed V7 状态线格数三档（16 / 24 / 48）容量诊断报告",
        "",
        f"- 生成时间 (UTC)：`{now_utc}`",
        f"- 参与调共享块（Train，3 例）：`{', '.join(TRAIN_CASE_IDS)}`",
        f"- 留出不调共享块（Val，2 例）：`{', '.join(VAL_HOLDOUT_CASE_IDS)}`（仅用 Day ≤ 1 化验配自身病块与隐变量，再用 Day > 1 真实化验算 STE）",
        f"- 优化器：纯 NumPy 手写 `SPSA + Adam`（Train `{args.train_steps}` 步，Val `{args.val_steps}` 步/例）",
        f"- 拟合权重隔离目录（仓库外）：`{q_res}` | 成品指纹未变校验：`{prod_untouched}`",
        f"- 结论：`{conclusion}`",
        "",
        "## 1. 三档总表",
        "",
        "| 格数 D | 机制子块数 | 共享+Train 参数数 | 用时 (s) | Train 全程 STE | Train 未来 STE | **Val 留出早期 STE (Day≤1)** | **Val 留出未来 STE (Day>1)** |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in dim_results:
        lines.append(
            f"| `{r['state_dim']}` | {r['n_mech_subblocks']} | {r['n_shared_plus_train_params']} | "
            f"{r['total_elapsed_s']:.1f} | {r['train_all_ste_final']:.4f} | {r['train_future_ste_mean']:.4f} | "
            f"{r['val_holdout_early_ste_mean']:.4f} | **{r['val_holdout_future_ste_mean']:.4f}** |"
        )
    lines.extend(["", "## 2. 逐档逐例明细（Day > 1 未来浴缸 STE）", "", "| 病例 | 角色 | D=16 | D=24 | D=48 |", "|---|---|---:|---:|---:|"])
    by_d = {r["state_dim"]: r for r in dim_results}
    for cid in TRAIN_CASE_IDS:
        vals = [f"{by_d[d]['train_per_case'][cid]['future_ste']:.4f}" if d in by_d else "—" for d in (16, 24, 48)]
        lines.append(f"| `{cid}` | Train | {vals[0]} | {vals[1]} | {vals[2]} |")
    for cid in VAL_HOLDOUT_CASE_IDS:
        vals = [f"{by_d[d]['val_per_case'][cid]['holdout_future_ste_day_gt_1']:.4f}" if d in by_d else "—" for d in (16, 24, 48)]
        lines.append(f"| `{cid}` | **Val Holdout** | {vals[0]} | {vals[1]} | {vals[2]} |")

    md = "\n".join(lines) + "\n"
    (args.out_dir / "state_dim_diagnosis.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
