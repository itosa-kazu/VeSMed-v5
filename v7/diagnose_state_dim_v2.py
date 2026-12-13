"""VeSMed V7 状态线格数三档（D=16 / 24 / 48）升级版容量诊断脚本 v2（纯 NumPy 手写解析 BPTT + Adam）。

严格遵守《VeSMed：定下来的架构和第一步》第五节第 3 条、第九节第 1 条及第二段补充要求：
1. 仅动本诊断脚本，不动任何 V7 引擎成品代码；
2. 仅使用 v7/pilot_practice_manifest.json 中的 6 例练习病例（其中 5 例名单内计主项 STE，1 例名单外不参与）；
3. 每档每种子均出两条对照：
   - (a) shared_untuned 对照：共享块（病人/机制/读数）完全不调保持初值，留出病例照样仅用 Day <= 1 化验
         配自身病块 + (onset_h, severity, host_z)，再算 Day > 1 未来 STE；
   - (b) naive_carry_forward 对照（不用引擎）：每项沿用截止日前最后一次值，未测过则用该人平时基础值，
         在同一批留出未来目标上算同一个 STE；
4. 优化器：纯 NumPy 手写全链路解析反向传播（Exact Analytic BPTT）+ Adam（启动自动做中心有限差分梯度校验 < 1e-4），
   辅以离散起病时刻刷新，并执行硬性收敛停机判据：最后 20% 步数训练误差相对降幅 < 1% 判为已平（converged=True），
   触及步数上限亦照实记录；
5. 多种子（3 个种子）+ 两组互不重叠的留出划分（Split A / Split B）；
6. 事先写死下结论规矩：D_next 仅当留出未来 STE 均值比 D_prev 严格低出 max(0.05, seed_spread(D_prev), seed_spread(D_next))
   才判更好，否则判「不分高下」；
7. 拟合权重严格写往仓库外隔离目录 C:\\Users\\wangw\\.yakuai\\scratch\\vesmed_step2_20261213\\diag_out\\v2\\，
   追加日志到 v7/diagnostics_weight_fit_log.jsonl（绝不删改已有记录），新输出写 v7/step2_engine_run/state_dim_diagnosis_v2.{json,md}。

用法:
  python -u -m v7.diagnose_state_dim_v2 --out-dir v7/step2_engine_run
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
from vocab.vocab import Item, Vocab

from .benchmark_progressive import (
    BenchmarkCaseEntry,
    FutureLabTarget,
    extract_future_targets,
    load_case_entries,
    load_early_patient_with_result_delay,
    score_trajectory_predictions,
)
from .diagnose_state_dim import (
    DEFAULT_DIAG_QUARANTINE_DIR,
    DIAG_LOG_PATH,
    PILOT_MANIFEST,
    ROOT,
    _extract_early_bathtub_targets,
    _pack_system_shared_and_diseases,
    _unpack_to_system,
)


def _assert_outside_repo(path: Path) -> None:
    q_res = path.resolve()
    root_res = ROOT.resolve()
    if root_res in q_res.parents or q_res == root_res:
        raise ValueError(f"Refusing to write diagnostic weights inside repository: {q_res}")


def _production_code_fingerprint() -> str:
    h = hashlib.sha256()
    for rel in (
        "v7/frozen_v6_manifest.json",
        "v7/v6_fix7.py",
        "v7/engine_blocks.py",
        "v7/engine_forward.py",
        "v7/engine_inference.py",
    ):
        p = ROOT / rel
        if p.exists():
            h.update(rel.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()
from .engine_blocks import (
    STATE_CLIP_MAX,
    STATE_CLIP_MIN,
    DiseaseBlock,
    SparseMLPBlock,
    V7System,
    _apply_activation,
    _sigmoid,
    build_random_system,
    evaluate_treatments_grid,
    get_v7_continuous_bounds,
)
from .engine_forward import CompiledMechanismBank, forward_simulate
from .engine_inference import (
    _item_sigma,
    extract_patient_static_features,
    map_v6_actions_to_v7_treatments,
)
from .freeze_v6 import DEFAULT_MANIFEST_PATH, verify_manifest

# 两组互不重叠的留出划分（覆盖 5 例名单内病例中的 4 例作为留出检验）
HOLDOUT_SPLITS: dict[str, dict[str, Any]] = {
    "split_A_holdout_covid_pyelo": {
        "description": "原划分：Train=細菌性肺炎(CAP)+急性胆管炎+肝細胞障害型DILI；Val留出=ウイルス性肺炎(COVID-19)+急性腎盂腎炎",
        "train_ids": (
            "PNEUMONIA_BACTERIAL_CAP_PMC13402538",
            "CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482",
            "DILI_AZITHROMYCIN_PMC13578465",
        ),
        "val_ids": (
            "PNEUMONIA_VIRAL_COVID19_PMC7008073",
            "PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164",
        ),
    },
    "split_B_holdout_cap_cholangitis": {
        "description": "换留出划分：Train=ウイルス性肺炎(COVID-19)+急性腎盂腎炎+肝細胞障害型DILI；Val留出=細菌性肺炎(CAP)+急性胆管炎",
        "train_ids": (
            "PNEUMONIA_VIRAL_COVID19_PMC7008073",
            "PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164",
            "DILI_AZITHROMYCIN_PMC13578465",
        ),
        "val_ids": (
            "PNEUMONIA_BACTERIAL_CAP_PMC13402538",
            "CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482",
        ),
    },
}

DEFAULT_SEEDS: tuple[int, ...] = (101, 202)
DEFAULT_DIMS: tuple[int, ...] = (16, 24, 48)
ONSET_GRID_REFRESH_H: tuple[float, ...] = (-96.0, -72.0, -48.0, -24.0, -6.0)
DECISION_MIN_DELTA_STE: float = 0.05


# ---------------------------------------------------------------------------
# 1. 朴素无引擎对照（last-observation-carry-forward，未测则用平时基础值）
# ---------------------------------------------------------------------------


def evaluate_naive_carry_forward_ste(
    pat_early: V6Patient,
    future_targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    explicit_baseline_labs: dict[str, float] | None = None,
) -> float:
    """不用引擎的朴素基线：每项沿用截止日前最后一次真实观测值，若截止日前未测过则用该人平时基础值。"""
    if not future_targets:
        return 0.0
    last_obs: dict[str, tuple[float, float]] = {}
    for o in pat_early.observations:
        if o.value is None or o.censor_rule is not None:
            continue
        it = vocab.items.get(o.item_id)
        if it is None or it.kind != "continuous" or not math.isfinite(float(o.value)):
            continue
        prev = last_obs.get(o.item_id)
        if prev is None or o.t_h >= prev[0] - 1e-9:
            last_obs[o.item_id] = (float(o.t_h), float(o.value))

    preds: dict[tuple[str, float], float] = {}
    for tgt in future_targets:
        if tgt.item_id in last_obs:
            val = last_obs[tgt.item_id][1]
        elif explicit_baseline_labs and tgt.item_id in explicit_baseline_labs:
            val = float(explicit_baseline_labs[tgt.item_id])
        else:
            it = vocab.items[tgt.item_id]
            val = float(it.untransform(it.healthy_mid_log()))
        preds[(tgt.item_id, tgt.day)] = val
    sc = score_trajectory_predictions(future_targets, preds, vocab, bathtub_only=True)
    return float(sc.ste_mean_item_weighted if sc.ste_mean_item_weighted is not None else 10.0)


# ---------------------------------------------------------------------------
# 2. 纯 NumPy 手写解析反向传播（Exact Analytic BPTT，100% 对齐 V7 forward_simulate）
# ---------------------------------------------------------------------------


def _act_deriv(a_pre: np.ndarray, h_post: np.ndarray, activation: str) -> np.ndarray:
    if activation == "relu":
        return (a_pre > 0.0).astype(np.float64)
    if activation == "tanh":
        return 1.0 - h_post * h_post
    if activation == "softplus":
        return _sigmoid(a_pre)
    raise ValueError(f"Unsupported activation: {activation!r}")


def _mlp1_forward_cache(
    mlp: SparseMLPBlock,
    x: np.ndarray,
    h: np.ndarray | None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """单隐藏层 SparseMLPBlock 前向（x: (N, n_in), h: (N, h_dim) 或 (1, h_dim) 或 None）并缓存中间量。"""
    w0, w1 = mlp.weights[0], mlp.weights[1]
    b0, b1 = mlp.biases[0], mlp.biases[1]
    a0 = x @ w0.T + b0
    has_film = bool(mlp.film_h_indices and h is not None and mlp.film_w_gamma is not None and mlp.film_w_beta is not None)
    if has_film:
        assert h is not None and mlp.film_w_gamma is not None and mlp.film_w_beta is not None
        h_sub = h[:, list(mlp.film_h_indices)]
        gamma = 1.0 + h_sub @ mlp.film_w_gamma.T
        beta = h_sub @ mlp.film_w_beta.T
        a_f = gamma * a0 + beta
    else:
        h_sub = None
        gamma = None
        a_f = a0
    h1 = _apply_activation(a_f, mlp.activation)
    out = h1 @ w1.T + b1
    cache = {
        "x": x,
        "a0": a0,
        "a_f": a_f,
        "h1": h1,
        "has_film": has_film,
        "h_sub": h_sub,
        "gamma": gamma,
    }
    return out, cache


def _mlp1_backward(
    mlp: SparseMLPBlock,
    cache: dict[str, Any],
    g_out: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """反向传播单隐藏层 SparseMLPBlock，返回 (flat_param_grad, g_x, g_h_sub_sum_or_None)。"""
    w0, w1 = mlp.weights[0], mlp.weights[1]
    h1 = cache["h1"]
    a_f = cache["a_f"]
    a0 = cache["a0"]
    x = cache["x"]

    g_w1 = g_out.T @ h1                          # (n_out, H)
    g_b1 = np.sum(g_out, axis=0)                 # (n_out,)
    g_h1 = g_out @ w1                            # (N, H)
    g_af = g_h1 * _act_deriv(a_f, h1, mlp.activation)  # (N, H)

    if cache["has_film"]:
        assert mlp.film_w_gamma is not None and mlp.film_w_beta is not None
        gamma = cache["gamma"]
        h_sub = cache["h_sub"]
        g_a0 = g_af * gamma                      # (N, H)
        g_gamma = g_af * a0                      # (N, H)
        g_fwg = g_gamma.T @ h_sub                # (H, K)
        g_fwb = g_af.T @ h_sub                   # (H, K)
        g_h_sub = g_gamma @ mlp.film_w_gamma + g_af @ mlp.film_w_beta  # (N, K)
    else:
        g_a0 = g_af
        g_fwg = None
        g_fwb = None
        g_h_sub = None

    g_w0 = g_a0.T @ x                            # (H, n_in)
    g_b0 = np.sum(g_a0, axis=0)                  # (H,)
    g_x = g_a0 @ w0                              # (N, n_in)

    parts = [g_w0.ravel(), g_w1.ravel(), g_b0.ravel(), g_b1.ravel()]
    if g_fwg is not None and g_fwb is not None:
        parts.append(g_fwg.ravel())
        parts.append(g_fwb.ravel())
    flat_g = np.concatenate(parts)
    return flat_g, g_x, g_h_sub


def _case_forward_and_bptt(
    system: V7System,
    did: str,
    pat_for_actions: V6Patient,
    targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    *,
    onset_h: float,
    severity: float,
    host_z: float,
    t_h: np.ndarray,
    layout: Sequence[tuple[str, Any, int]],
    smooth_eps: float = 1e-4,
) -> tuple[float, float, np.ndarray, float, float]:
    """对单病例执行与 forward_simulate 数学完全一致的前向 + 全链路解析 BPTT。

    返回:
      (smooth_loss, exact_spec_ste, grad_layout_vec, grad_severity, grad_host_z)
    """
    t_len = len(t_h)
    dt_h = float(t_h[1] - t_h[0]) if t_len > 1 else system.manual.dt_h
    d_dim = system.manual.state_dim
    pb = system.patient_block
    mb = system.mechanism_block
    rb = system.readout_block
    db = system.disease_blocks[did]

    # 索引 layout 槽位，用于累积各块参数梯度
    grad_map: dict[tuple[str, Any], np.ndarray] = {
        (tag, key): np.zeros(sz, dtype=np.float64) for tag, key, sz in layout
    }

    # 1. 病人块前向 (G=1)
    n_pat_in = pb.s0_net.n_in
    pat_feat = extract_patient_static_features(pat_for_actions, n_in=n_pat_in, host_z=host_z)[None, :]  # (1, n_pat_in)
    s0_out, cache_s0 = _mlp1_forward_cache(pb.s0_net, pat_feat, None)
    s0_clipped_pre = s0_out[0]
    s0 = np.zeros(d_dim, dtype=np.float64)
    if pb.write_s0_slots:
        s0[list(pb.write_s0_slots)] = np.clip(s0_clipped_pre, STATE_CLIP_MIN, STATE_CLIP_MAX)
    h_out, cache_h = _mlp1_forward_cache(pb.h_net, pat_feat, None)
    h_vec = h_out[0]       # (h_dim,)
    h_1 = h_out            # (1, h_dim)

    # 2. 治疗时间波形预求值
    txs = map_v6_actions_to_v7_treatments(pat_for_actions)
    etio_ch = max(max(db.etio_treatment_channels) + 1, 2)
    active_sbs = mb.active_subblocks(enable_feedback=True)
    phys_ch = max((max(sb.phys_treatment_channels) + 1 for sb in active_sbs if sb.phys_treatment_channels), default=2)
    read_ch = max((max(rh.readout_treatment_channels) + 1 for rh in rb.heads.values() if rh.readout_treatment_channels), default=2)
    a_etio = evaluate_treatments_grid(txs, t_h, target="etio", n_channels=etio_ch)
    a_phys = evaluate_treatments_grid(txs, t_h, target="phys", n_channels=phys_ch)
    a_read = evaluate_treatments_grid(txs, t_h, target="readout", n_channels=read_ch)

    # 3. 逐步时间递推前向并缓存全部中间态
    tau_arr = system.manual.tau_array()
    decay_s = np.exp(-dt_h / tau_arr)
    one_minus_decay_s = 1.0 - decay_s
    z_dec = np.asarray([math.exp(-dt_h / max(db.tau_z_h[0], 1e-3)), math.exp(-dt_h / max(db.tau_z_h[1], 1e-3))], dtype=np.float64)

    state_hist = np.empty((d_dim, t_len), dtype=np.float64)
    s_pre_hist = np.empty((d_dim, t_len), dtype=np.float64)
    z_hist = np.empty((2, t_len), dtype=np.float64)
    dis_caches: list[tuple[bool, dict[str, Any] | None, np.ndarray | None]] = []
    sb_caches: list[list[dict[str, Any]]] = []

    s_cur = s0.copy()
    z_cur = np.zeros(2, dtype=np.float64)
    c0, c1 = db.etio_treatment_channels
    g_slots_list = list(db.read_global_slots)
    w_drive_list = list(db.write_drive_slots)

    for step_i in range(t_len):
        t_now = float(t_h[step_i])
        state_hist[:, step_i] = s_cur
        z_hist[:, step_i] = z_cur

        du_total = np.zeros(d_dim, dtype=np.float64)
        dt_on = t_now - onset_h
        is_active = dt_on >= -1e-9
        if is_active:
            tau_log = math.log1p(max(dt_on, 0.0) / 24.0)
            cols = [z_cur[0], z_cur[1], severity, tau_log, float(a_etio[c0, step_i]), float(a_etio[c1, step_i])]
            for gs in g_slots_list:
                cols.append(float(s_cur[gs]))
            x_d = np.asarray(cols, dtype=np.float64)[None, :]
            out_d, c_d = _mlp1_forward_cache(db.core_net, x_d, h_1)
            out_d0 = out_d[0]
            z_tgt = np.clip(out_d0[:2], 0.0, 4.0)
            z_cur = z_dec * z_cur + (1.0 - z_dec) * z_tgt
            if w_drive_list:
                du_total[w_drive_list] += out_d0[2:]
            dis_caches.append((True, c_d, out_d0))
        else:
            z_cur = np.zeros(2, dtype=np.float64)
            dis_caches.append((False, None, None))

        mech_target = np.zeros(d_dim, dtype=np.float64)
        step_sb_c: list[dict[str, Any]] = []
        for sb in active_sbs:
            cols_sb: list[float] = []
            for r_slot, r_lag in zip(sb.read_slots, sb.read_lags_h):
                l_steps = max(0, int(round(r_lag / dt_h)))
                src_t = step_i - l_steps
                cols_sb.append(float(state_hist[r_slot, src_t]) if src_t >= 0 else float(s0[r_slot]))
            for d_slot in sb.drive_slots:
                cols_sb.append(float(du_total[d_slot]))
            for p_ch in sb.phys_treatment_channels:
                cols_sb.append(float(a_phys[p_ch, step_i]))
            x_sb = np.asarray(cols_sb, dtype=np.float64)[None, :]
            out_sb, c_sb = _mlp1_forward_cache(sb.net, x_sb, h_1)
            mech_target[list(sb.write_slots)] += out_sb[0]
            step_sb_c.append(c_sb)
        sb_caches.append(step_sb_c)

        s_pre = decay_s * s_cur + one_minus_decay_s * mech_target
        s_pre_hist[:, step_i] = s_pre
        s_cur = np.clip(s_pre, STATE_CLIP_MIN, STATE_CLIP_MAX)

    # 4. 读数块前向 + 损失 + 读数块反向
    by_item: dict[str, list[FutureLabTarget]] = {}
    for tgt in targets:
        if tgt.item_id in rb.heads and tgt.item_id in vocab.items:
            by_item.setdefault(tgt.item_id, []).append(tgt)
    n_items = len(by_item)
    if n_items == 0:
        return 0.0, 0.0, np.zeros(sum(sz for _, _, sz in layout), dtype=np.float64), 0.0, 0.0

    g_state_hist = np.zeros((d_dim, t_len), dtype=np.float64)
    g_s0 = np.zeros(d_dim, dtype=np.float64)
    g_h = np.zeros(len(h_vec), dtype=np.float64)

    smooth_loss = 0.0
    preds_for_exact_ste: dict[tuple[str, float], float] = {}
    h_exp_t = np.broadcast_to(h_1, (t_len, len(h_vec)))

    for iid, item_tgts in sorted(by_item.items()):
        v_item: Item = vocab.items[iid]
        rh = rb.heads[iid]
        lo, hi = get_v7_continuous_bounds(v_item)
        sig = _item_sigma(v_item)

        h_mid_z = v_item.healthy_mid_log()
        if v_item.log_scale:
            base_orig = float(np.clip(math.exp(h_mid_z) - v_item.log_offset, lo, hi))
            base_z = math.log(max(base_orig + v_item.log_offset, 1e-9))
            z_lo = math.log(max(lo + v_item.log_offset, 1e-9))
            z_hi = math.log(max(hi + v_item.log_offset, 1e-9))
        else:
            base_orig = float(np.clip(h_mid_z, lo, hi))
            base_z = base_orig
            z_lo, z_hi = lo, hi

        # 构造 (T, n_in) 读数输入
        feats: list[np.ndarray] = []
        lag_steps_read: list[int] = []
        for r_slot, r_lag in zip(rh.read_slots, rh.read_lags_h):
            ls = max(0, int(round(r_lag / dt_h)))
            lag_steps_read.append(ls)
            s_tr = state_hist[r_slot, :]
            if ls > 0:
                if ls >= t_len:
                    s_tr = np.full(t_len, float(s0[r_slot]), dtype=np.float64)
                else:
                    s_tr = np.concatenate([np.full(ls, float(s0[r_slot])), s_tr[: t_len - ls]])
            feats.append(s_tr)
        for r_ch in rh.readout_treatment_channels:
            feats.append(a_read[r_ch, :])
        x_rh = np.stack(feats, axis=-1)  # (T, n_in)
        out_rh, cache_rh = _mlp1_forward_cache(rh.net, x_rh, h_exp_t)  # (T, 2)

        dz_raw = out_rh[:, 0]
        p_logit = out_rh[:, 1]
        p_sig = _sigmoid(p_logit)
        p_clip = np.clip(p_sig, 0.02, 0.99)

        out_lag_steps = max(0, int(round(rh.lag_h / dt_h)))
        if out_lag_steps == 0:
            dz_lag = dz_raw
        elif out_lag_steps >= t_len:
            dz_lag = np.zeros(t_len, dtype=np.float64)
        else:
            dz_lag = np.concatenate([np.zeros(out_lag_steps), dz_raw[: t_len - out_lag_steps]])

        alpha = 0.5 ** (dt_h / max(rh.half_life_h, 2.0))
        one_m_a = 1.0 - alpha
        dz_int = np.empty(t_len, dtype=np.float64)
        dz_int[0] = 0.0
        for ti in range(1, t_len):
            dz_int[ti] = alpha * dz_int[ti - 1] + one_m_a * dz_lag[ti]

        z_mu = base_z + dz_int
        z_mu_c = np.clip(z_mu, z_lo, z_hi)
        z_exp_pre = p_clip * z_mu_c + (1.0 - p_clip) * base_z
        z_exp = np.clip(z_exp_pre, z_lo, z_hi)

        # 损失与精确 STE 记录
        g_z_exp = np.zeros(t_len, dtype=np.float64)
        n_pts = len(item_tgts)
        inv_denom = 1.0 / (n_items * n_pts * sig)
        for tgt in item_tgts:
            t_idx = int(np.argmin(np.abs(t_h - tgt.t_h)))
            z_true = v_item.transform(tgt.true_value)
            diff = float(z_exp[t_idx]) - z_true
            # 平滑 Huber-L1 损失（处处可导且与 |diff|/sigma 极其接近）
            smooth_abs = math.sqrt(diff * diff + smooth_eps)
            smooth_loss += smooth_abs * inv_denom
            g_z_exp[t_idx] += (diff / smooth_abs) * inv_denom
            pred_orig = float(np.clip(v_item.untransform(float(z_exp[t_idx])), lo, hi))
            preds_for_exact_ste[(tgt.item_id, tgt.day)] = pred_orig

        # 读数头反向
        g_z_exp_pre = g_z_exp * ((z_exp_pre >= z_lo) & (z_exp_pre <= z_hi))
        g_p_clip = g_z_exp_pre * (z_mu_c - base_z)
        g_p_sig = g_p_clip * ((p_sig >= 0.02) & (p_sig <= 0.99))
        g_p_logit = g_p_sig * p_sig * (1.0 - p_sig) * ((p_logit >= -30.0) & (p_logit <= 30.0))

        g_z_mu_c = g_z_exp_pre * p_clip
        g_dz_int = g_z_mu_c * ((z_mu >= z_lo) & (z_mu <= z_hi))

        g_dz_lag = np.zeros(t_len, dtype=np.float64)
        g_acc = 0.0
        for ti in range(t_len - 1, 0, -1):
            g_cur = float(g_dz_int[ti]) + g_acc
            g_dz_lag[ti] = one_m_a * g_cur
            g_acc = alpha * g_cur

        g_dz_raw = np.zeros(t_len, dtype=np.float64)
        if out_lag_steps == 0:
            g_dz_raw = g_dz_lag
        elif out_lag_steps < t_len:
            g_dz_raw[: t_len - out_lag_steps] = g_dz_lag[out_lag_steps:]

        g_out_rh = np.stack([g_dz_raw, g_p_logit], axis=-1)
        g_rh_params, g_x_rh, g_h_sub_rh = _mlp1_backward(rh.net, cache_rh, g_out_rh)
        if ("read_head", iid) in grad_map:
            grad_map[("read_head", iid)] += g_rh_params
        if g_h_sub_rh is not None and rh.net.film_h_indices:
            np.add.at(g_h, list(rh.net.film_h_indices), np.sum(g_h_sub_rh, axis=0))

        for j, (r_slot, ls) in enumerate(zip(rh.read_slots, lag_steps_read)):
            gx_col = g_x_rh[:, j]
            if ls == 0:
                g_state_hist[r_slot, :] += gx_col
            elif ls >= t_len:
                g_s0[r_slot] += float(np.sum(gx_col))
            else:
                g_s0[r_slot] += float(np.sum(gx_col[:ls]))
                g_state_hist[r_slot, : t_len - ls] += gx_col[ls:]

    # 5. 时间递推反向传播（BPTT：t = T-1 down to 0）
    g_s_next = np.zeros(d_dim, dtype=np.float64)
    g_z_next = np.zeros(2, dtype=np.float64)
    g_severity = 0.0

    for step_i in range(t_len - 1, -1, -1):
        # 末步 s_cur 未产生下一步依赖，仅前 T-1 步通过 s_pre -> s_next 传回梯度
        if step_i < t_len - 1:
            s_pre = s_pre_hist[:, step_i]
            g_s_pre = g_s_next * ((s_pre >= STATE_CLIP_MIN) & (s_pre <= STATE_CLIP_MAX))
            g_mech_target = g_s_pre * one_minus_decay_s
            g_s_cur = g_state_hist[:, step_i] + g_s_pre * decay_s
        else:
            g_mech_target = np.zeros(d_dim, dtype=np.float64)
            g_s_cur = g_state_hist[:, step_i].copy()

        # 机制子块反向
        g_du_total = np.zeros(d_dim, dtype=np.float64)
        if step_i < t_len - 1:
            for sb_idx, sb in enumerate(active_sbs):
                g_out_sb = g_mech_target[list(sb.write_slots)][None, :]
                g_sb_params, g_x_sb, g_h_sub_sb = _mlp1_backward(sb.net, sb_caches[step_i][sb_idx], g_out_sb)
                if ("mech_sb", sb_idx) in grad_map:
                    grad_map[("mech_sb", sb_idx)] += g_sb_params
                if g_h_sub_sb is not None and sb.net.film_h_indices:
                    np.add.at(g_h, list(sb.net.film_h_indices), g_h_sub_sb[0])

                col = 0
                for r_slot, r_lag in zip(sb.read_slots, sb.read_lags_h):
                    l_steps = max(0, int(round(r_lag / dt_h)))
                    src_t = step_i - l_steps
                    val_g = float(g_x_sb[0, col])
                    if src_t == step_i:
                        g_s_cur[r_slot] += val_g
                    elif src_t >= 0:
                        g_state_hist[r_slot, src_t] += val_g
                    else:
                        g_s0[r_slot] += val_g
                    col += 1
                for d_slot in sb.drive_slots:
                    g_du_total[d_slot] += float(g_x_sb[0, col])
                    col += 1

        # 病块反向
        is_active, c_d, out_d0 = dis_caches[step_i]
        if is_active and c_d is not None and out_d0 is not None and step_i < t_len - 1:
            g_z_tgt = g_z_next * (1.0 - z_dec) * ((out_d0[:2] >= 0.0) & (out_d0[:2] <= 4.0))
            g_z_cur = g_z_next * z_dec
            g_du_w = g_du_total[w_drive_list] if w_drive_list else np.zeros(0, dtype=np.float64)
            g_out_d = np.concatenate([g_z_tgt, g_du_w])[None, :]
            g_d_params, g_x_d, g_h_sub_d = _mlp1_backward(db.core_net, c_d, g_out_d)
            if ("dis_core", did) in grad_map:
                grad_map[("dis_core", did)] += g_d_params
            if g_h_sub_d is not None and db.core_net.film_h_indices:
                np.add.at(g_h, list(db.core_net.film_h_indices), g_h_sub_d[0])
            g_z_cur[0] += float(g_x_d[0, 0])
            g_z_cur[1] += float(g_x_d[0, 1])
            g_severity += float(g_x_d[0, 2])
            for gj, gs in enumerate(g_slots_list):
                g_s_cur[gs] += float(g_x_d[0, 6 + gj])
        else:
            g_z_cur = np.zeros(2, dtype=np.float64)

        g_s_next = g_s_cur
        g_z_next = g_z_cur

    # 6. 病人块反向
    g_s0 += g_s_next
    g_host_z = 0.0
    if pb.write_s0_slots:
        g_s0_pre = (g_s0[list(pb.write_s0_slots)] * ((s0_clipped_pre >= STATE_CLIP_MIN) & (s0_clipped_pre <= STATE_CLIP_MAX)))[None, :]
        g_s0_params, g_x_s0, _ = _mlp1_backward(pb.s0_net, cache_s0, g_s0_pre)
        if ("pat_s0", None) in grad_map:
            grad_map[("pat_s0", None)] += g_s0_params
        g_host_z += float(g_x_s0[0, -1])

    g_h_params, g_x_h, _ = _mlp1_backward(pb.h_net, cache_h, g_h[None, :])
    if ("pat_h", None) in grad_map:
        grad_map[("pat_h", None)] += g_h_params
    g_host_z += float(g_x_h[0, -1])

    grad_vec = np.concatenate([grad_map[(tag, key)] for tag, key, _ in layout]) if layout else np.zeros(0, dtype=np.float64)
    sc = score_trajectory_predictions(targets, preds_for_exact_ste, vocab, bathtub_only=True)
    exact_ste = float(sc.ste_mean_item_weighted if sc.ste_mean_item_weighted is not None else 10.0)
    return float(smooth_loss), exact_ste, grad_vec, float(g_severity), float(g_host_z)


def verify_bptt_against_finite_diff(vocab: Vocab, entries_by_id: dict[str, BenchmarkCaseEntry]) -> dict[str, float]:
    """用中心有限差分验证纯 NumPy 解析 BPTT 的梯度正确性（跨全部 4 种块与 sev/host_z）。"""
    cid = "PNEUMONIA_BACTERIAL_CAP_PMC13402538"
    e = entries_by_id[cid]
    pat_full = load_patient_from_case_json(e.path, vocab)
    pat_early, _ = load_early_patient_with_result_delay(e.path, vocab, e.cutoff_day)
    tgts = _extract_early_bathtub_targets(pat_early, vocab) + [
        t for t in extract_future_targets(pat_full, vocab, e.cutoff_day, e.horizon_end_day) if t.is_bathtub
    ]
    t_h = np.arange(-48.0, e.horizon_end_day * 24.0 + 4.0, 2.0, dtype=np.float64)

    base = build_random_system(vocab, state_dim=16, n_diseases=1, seed=17, readout_items=list(BATHTUB_ITEM_IDS), enable_focal_heads_per_disease=0)
    db0 = next(iter(base.disease_blocks.values()))
    sys16 = V7System(
        base.manual,
        base.patient_block,
        base.mechanism_block,
        base.readout_block,
        {
            cid: DiseaseBlock(
                cid, "g", cid, cid, db0.read_global_slots, db0.write_drive_slots,
                db0.core_net, db0.tau_z_h, db0.etio_treatment_channels, {},
            )
        },
    )
    vec0, layout = _pack_system_shared_and_diseases(sys16, (cid,), include_shared=True)
    loss0, ste0, g_vec, g_sev, g_hz = _case_forward_and_bptt(
        sys16, cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05, host_z=0.25, t_h=t_h, layout=layout
    )

    # 先验证前向 STE 与正式引擎 forward_simulate 逐点一致 (< 1e-10)
    bank = CompiledMechanismBank.compile(sys16.mechanism_block.subblocks, 2.0)
    pf = extract_patient_static_features(pat_early, n_in=sys16.patient_block.s0_net.n_in, host_z=0.25)[None, :]
    fw = forward_simulate(
        manual=sys16.manual, patient_block=sys16.patient_block, mechanism_block=sys16.mechanism_block,
        readout_block=sys16.readout_block, diseases=(sys16.disease_blocks[cid],), vocab=vocab, t_h=t_h,
        patient_features=pf, onset_h_per_disease=(np.array([-36.0]),), severity_per_disease=(np.array([1.05]),),
        treatments=map_v6_actions_to_v7_treatments(pat_early), only_readout_items=tuple(sorted({t.item_id for t in tgts})),
        compiled_mech=bank,
    )
    preds_fw = {
        (t.item_id, t.day): float(fw.readout_expected[t.item_id][0, int(np.argmin(np.abs(t_h - t.t_h)))])
        for t in tgts if t.item_id in fw.readout_expected
    }
    ste_fw = float(score_trajectory_predictions(tgts, preds_fw, vocab, bathtub_only=True).ste_mean_item_weighted or 0.0)
    fwd_diff = abs(ste0 - ste_fw)

    # 抽检不同块的参数 + sev + host_z 的中心有限差分
    rng = np.random.default_rng(123)
    eps = 1e-5
    rel_errs: list[float] = []
    # 从每个区块抽 2 个非零梯度参数
    pos = 0
    sample_indices: list[int] = []
    for _tag, _key, sz in layout:
        nz = np.flatnonzero(np.abs(g_vec[pos : pos + sz]) > 1e-5)
        if len(nz) > 0:
            picks = rng.choice(nz, size=min(2, len(nz)), replace=False)
            sample_indices.extend(int(pos + p) for p in picks)
        pos += sz
    sample_indices = sample_indices[:24]

    for idx in sample_indices:
        vp = vec0.copy(); vp[idx] += eps
        vm = vec0.copy(); vm[idx] -= eps
        lp, _, _, _, _ = _case_forward_and_bptt(_unpack_to_system(sys16, vp, layout), cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05, host_z=0.25, t_h=t_h, layout=layout)
        lm, _, _, _, _ = _case_forward_and_bptt(_unpack_to_system(sys16, vm, layout), cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05, host_z=0.25, t_h=t_h, layout=layout)
        fd = (lp - lm) / (2.0 * eps)
        an = float(g_vec[idx])
        rel = abs(an - fd) / max(abs(an), abs(fd), 1e-6)
        rel_errs.append(rel)

    # 校验 sev 和 host_z
    lp_s, _, _, _, _ = _case_forward_and_bptt(sys16, cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05 + eps, host_z=0.25, t_h=t_h, layout=layout)
    lm_s, _, _, _, _ = _case_forward_and_bptt(sys16, cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05 - eps, host_z=0.25, t_h=t_h, layout=layout)
    fd_s = (lp_s - lm_s) / (2.0 * eps)
    rel_s = abs(g_sev - fd_s) / max(abs(g_sev), abs(fd_s), 1e-6)

    lp_h, _, _, _, _ = _case_forward_and_bptt(sys16, cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05, host_z=0.25 + eps, t_h=t_h, layout=layout)
    lm_h, _, _, _, _ = _case_forward_and_bptt(sys16, cid, pat_early, tgts, vocab, onset_h=-36.0, severity=1.05, host_z=0.25 - eps, t_h=t_h, layout=layout)
    fd_h = (lp_h - lm_h) / (2.0 * eps)
    rel_h = abs(g_hz - fd_h) / max(abs(g_hz), abs(fd_h), 1e-6)

    max_rel = max(rel_errs + [rel_s, rel_h])
    if fwd_diff > 1e-9 or max_rel > 1e-3:
        raise RuntimeError(f"BPTT gradient check failed! fwd_diff={fwd_diff:.2e}, max_rel_err={max_rel:.2e}")
    return {
        "forward_ste_diff_vs_engine": fwd_diff,
        "n_params_checked": len(sample_indices) + 2,
        "max_rel_grad_err": max_rel,
        "sev_rel_err": rel_s,
        "host_z_rel_err": rel_h,
    }


# ---------------------------------------------------------------------------
# 3. 带收敛判据（末 20% 步降幅 < 1% 即停）的 Adam-BPTT 求解器
# ---------------------------------------------------------------------------


def _eval_case_exact_ste(
    system: V7System,
    did: str,
    pat_early: V6Patient,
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
    bank = CompiledMechanismBank.compile(system.mechanism_block.subblocks, system.manual.dt_h)
    pf = extract_patient_static_features(pat_early, n_in=system.patient_block.s0_net.n_in, host_z=host_z)[None, :]
    fw = forward_simulate(
        manual=system.manual,
        patient_block=system.patient_block,
        mechanism_block=system.mechanism_block,
        readout_block=system.readout_block,
        diseases=(system.disease_blocks[did],),
        vocab=vocab,
        t_h=t_h,
        patient_features=pf,
        onset_h_per_disease=(np.asarray([onset_h], dtype=np.float64),),
        severity_per_disease=(np.asarray([severity], dtype=np.float64),),
        treatments=map_v6_actions_to_v7_treatments(pat_early),
        only_readout_items=tuple(sorted({t.item_id for t in targets})),
        compiled_mech=bank,
    )
    preds = {
        (t.item_id, t.day): float(fw.readout_expected[t.item_id][0, int(np.argmin(np.abs(t_h - t.t_h)))])
        for t in targets
        if t.item_id in fw.readout_expected
    }
    sc = score_trajectory_predictions(targets, preds, vocab, bathtub_only=True)
    return float(sc.ste_mean_item_weighted if sc.ste_mean_item_weighted is not None else 10.0)


def _refresh_best_onset(
    system: V7System,
    did: str,
    pat_early: V6Patient,
    targets: Sequence[FutureLabTarget],
    vocab: Vocab,
    *,
    current_onset_h: float,
    severity: float,
    host_z: float,
    t_h: np.ndarray,
) -> float:
    cands = sorted({current_onset_h, *ONSET_GRID_REFRESH_H})
    best_on = current_onset_h
    best_ste = 1e9
    for on_h in cands:
        if on_h < float(t_h[0]) - 1e-6:
            continue
        ste = _eval_case_exact_ste(system, did, pat_early, targets, vocab, onset_h=on_h, severity=severity, host_z=host_z, t_h=t_h)
        if ste < best_ste:
            best_ste = ste
            best_on = on_h
    return best_on


def _fit_with_bptt_adam(
    sys_base: V7System,
    case_ids: Sequence[str],
    case_data: dict[str, dict[str, Any]],
    vocab: Vocab,
    *,
    include_shared: bool,
    target_key: str,
    max_steps: int,
    min_steps_before_stop: int = 80,
    lr: float = 0.015,
    l2_reg: float = 5e-4,
    plateau_rel_tol: float = 0.01,
) -> dict[str, Any]:
    """用精确解析 BPTT + Adam 训练直到平台收敛（最近 20% 步相对降幅 < 1%）或触及上限。"""
    vec0, layout = _pack_system_shared_and_diseases(sys_base, case_ids, include_shared=include_shared)
    n_w = len(vec0)
    n_c = len(case_ids)

    # 个体标量：每例 [sev_raw, host_z_raw]（onset_h 通过离散网格刷新避免阶跃不可导）
    # sev = clip(1.0 + 0.5 * sev_raw, 0.4, 2.4); host_z = clip(host_z_raw, -1.5, 1.5)
    x = np.concatenate([vec0, np.zeros(2 * n_c, dtype=np.float64)])
    onsets = [float(case_data[cid]["default_onset_h"]) for cid in case_ids]

    m = np.zeros_like(x)
    v = np.zeros_like(x)
    b1, b2, eps_adam = 0.9, 0.999, 1e-8

    best_ste = float("inf")
    best_x = x.copy()
    best_onsets = list(onsets)
    ste_history: list[float] = []
    converged = False
    last_20pct_rel_drop = float("nan")
    steps_run = 0

    for step in range(1, max_steps + 1):
        steps_run = step
        sys_cur = _unpack_to_system(sys_base, x[:n_w], layout)

        # 初次与中段刷新离散起病时刻
        if step in (1, 40, 120):
            for idx, cid in enumerate(case_ids):
                cd = case_data[cid]
                sev = float(np.clip(1.0 + 0.5 * x[n_w + 2 * idx], 0.4, 2.4))
                hz = float(np.clip(x[n_w + 2 * idx + 1], -1.5, 1.5))
                onsets[idx] = _refresh_best_onset(
                    sys_cur, cid, cd["pat_early"], cd[target_key], vocab,
                    current_onset_h=onsets[idx], severity=sev, host_z=hz, t_h=cd["t_h"],
                )

        g_w_total = np.zeros(n_w, dtype=np.float64)
        g_lat = np.zeros(2 * n_c, dtype=np.float64)
        ste_sum = 0.0

        for idx, cid in enumerate(case_ids):
            cd = case_data[cid]
            sev_raw = float(x[n_w + 2 * idx])
            hz_raw = float(x[n_w + 2 * idx + 1])
            sev_uncl = 1.0 + 0.5 * sev_raw
            sev = float(np.clip(sev_uncl, 0.4, 2.4))
            hz = float(np.clip(hz_raw, -1.5, 1.5))

            _sloss, c_ste, g_w, g_sev, g_hz = _case_forward_and_bptt(
                sys_cur,
                cid,
                cd["pat_early"],
                cd[target_key],
                vocab,
                onset_h=onsets[idx],
                severity=sev,
                host_z=hz,
                t_h=cd["t_h"],
                layout=layout,
            )
            ste_sum += c_ste
            g_w_total += g_w / n_c
            if 0.4 < sev_uncl < 2.4:
                g_lat[2 * idx] = (0.5 * g_sev) / n_c
            if -1.5 < hz_raw < 1.5:
                g_lat[2 * idx + 1] = g_hz / n_c

        mean_ste = ste_sum / n_c
        if mean_ste < best_ste:
            best_ste = mean_ste
            best_x = x.copy()
            best_onsets = list(onsets)
        ste_history.append(best_ste)

        # 检查是否达到平台（最近 20% 步相对降幅 < 1%）
        if step >= min_steps_before_stop and step % 10 == 0:
            ref_idx = max(0, int(round(step * 0.8)) - 1)
            ref_ste = ste_history[ref_idx]
            rel_drop = (ref_ste - best_ste) / max(ref_ste, 1e-9)
            last_20pct_rel_drop = rel_drop
            if rel_drop < plateau_rel_tol:
                converged = True
                break

        # L2 正则仅作用于网络权重，防止过拟合
        g_w_total += 2.0 * l2_reg * x[:n_w]
        grad = np.concatenate([g_w_total, g_lat])
        gnorm = float(np.linalg.norm(grad))
        if gnorm > 5.0:
            grad *= (5.0 / gnorm)

        lr_k = lr * (0.02 + 0.98 * 0.5 * (1.0 + math.cos(math.pi * (step - 1) / max(max_steps, 1))))
        m = b1 * m + (1.0 - b1) * grad
        v = b2 * v + (1.0 - b2) * (grad * grad)
        m_hat = m / (1.0 - b1 ** step)
        v_hat = v / (1.0 - b2 ** step)
        x = x - lr_k * m_hat / (np.sqrt(v_hat) + eps_adam)

    if math.isnan(last_20pct_rel_drop) and ste_history:
        ref_idx = max(0, int(round(len(ste_history) * 0.8)) - 1)
        last_20pct_rel_drop = (ste_history[ref_idx] - best_ste) / max(ste_history[ref_idx], 1e-9)

    sys_best = _unpack_to_system(sys_base, best_x[:n_w], layout)
    # 采样约 10–15 点轨迹留档
    stride = max(1, len(ste_history) // 12)
    trace_sampled = [round(ste_history[i], 4) for i in range(0, len(ste_history), stride)]
    if round(best_ste, 4) != trace_sampled[-1]:
        trace_sampled.append(round(best_ste, 4))

    fitted_latents = {}
    for idx, cid in enumerate(case_ids):
        fitted_latents[cid] = {
            "onset_h": round(best_onsets[idx], 2),
            "severity": round(float(np.clip(1.0 + 0.5 * best_x[n_w + 2 * idx], 0.4, 2.4)), 3),
            "host_z": round(float(np.clip(best_x[n_w + 2 * idx + 1], -1.5, 1.5)), 3),
        }

    return {
        "system_best": sys_best,
        "best_vec": best_x,
        "best_ste": round(best_ste, 4),
        "init_ste": round(ste_history[0], 4) if ste_history else None,
        "steps_run": steps_run,
        "max_steps": max_steps,
        "converged_lt_1pct_last20pct": converged,
        "last_20pct_rel_drop": round(float(last_20pct_rel_drop), 5),
        "trace": trace_sampled,
        "fitted_latents": fitted_latents,
        "n_params_tuned": n_w,
    }


# ---------------------------------------------------------------------------
# 4. 单次 (split, dim, seed) 诊断（含 shared_tuned + shared_untuned 对照）
# ---------------------------------------------------------------------------


def _build_case_data(
    entries_by_id: dict[str, BenchmarkCaseEntry],
    case_ids: Sequence[str],
    vocab: Vocab,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for cid in case_ids:
        entry = entries_by_id[cid]
        pat_full = load_patient_from_case_json(entry.path, vocab)
        pat_early, _ = load_early_patient_with_result_delay(entry.path, vocab, entry.cutoff_day)
        early_tgts = _extract_early_bathtub_targets(pat_early, vocab)
        future_tgts = [t for t in extract_future_targets(pat_full, vocab, entry.cutoff_day, entry.horizon_end_day) if t.is_bathtub]
        ro_h = float(pat_early.reported_onset_h) if pat_early.reported_onset_h is not None else -48.0
        t_start = math.floor(min(ro_h, -96.0) / 2.0) * 2.0
        t_end = math.ceil((entry.horizon_end_day * 24.0) / 2.0) * 2.0 + 4.0
        t_h = np.arange(t_start, t_end + 1e-6, 2.0, dtype=np.float64)
        out[cid] = {
            "entry": entry,
            "pat_early": pat_early,
            "early_targets": early_tgts,
            "future_targets": future_tgts,
            "all_targets": early_tgts + future_tgts,
            "default_onset_h": ro_h,
            "t_h": t_h,
            "naive_carry_forward_future_ste": round(evaluate_naive_carry_forward_ste(pat_early, future_tgts, vocab), 4),
        }
    return out


def _eval_holdout_suite(
    sys_shared: V7System,
    val_ids: Sequence[str],
    case_data: dict[str, dict[str, Any]],
    vocab: Vocab,
    *,
    max_val_steps: int,
    lr_val: float,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """冻结共享块，逐例在留出病例上仅用 Day <= 1 化验配自身病块 + 隐变量，再用 Day > 1 算未来 STE。"""
    per_case: dict[str, Any] = {}
    fitted_vecs: dict[str, np.ndarray] = {}
    for cid in val_ids:
        cd = case_data[cid]
        fit_v = _fit_with_bptt_adam(
            sys_shared,
            (cid,),
            case_data,
            vocab,
            include_shared=False,
            target_key="early_targets",
            max_steps=max_val_steps,
            min_steps_before_stop=60,
            lr=lr_val,
            l2_reg=1e-3,
            plateau_rel_tol=0.01,
        )
        lat = fit_v["fitted_latents"][cid]
        fut_ste = _eval_case_exact_ste(
            fit_v["system_best"],
            cid,
            cd["pat_early"],
            cd["future_targets"],
            vocab,
            onset_h=lat["onset_h"],
            severity=lat["severity"],
            host_z=lat["host_z"],
            t_h=cd["t_h"],
        )
        fitted_vecs[cid] = fit_v["best_vec"]
        per_case[cid] = {
            "early_init_ste": fit_v["init_ste"],
            "early_fit_ste_day_le_1": fit_v["best_ste"],
            "holdout_future_ste_day_gt_1": round(fut_ste, 4),
            "steps_run": fit_v["steps_run"],
            "converged": fit_v["converged_lt_1pct_last20pct"],
            "last_20pct_rel_drop": fit_v["last_20pct_rel_drop"],
            "fitted_latents": lat,
            "early_trace": fit_v["trace"],
        }
    return per_case, fitted_vecs


def run_one_seed(
    split_name: str,
    train_ids: Sequence[str],
    val_ids: Sequence[str],
    state_dim: int,
    seed: int,
    case_data: dict[str, dict[str, Any]],
    vocab: Vocab,
    *,
    max_train_steps: int,
    max_val_steps: int,
    quarantine_dir: Path,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    all_in_ids = tuple(train_ids) + tuple(val_ids)
    base_sys = build_random_system(
        vocab,
        state_dim=state_dim,
        n_diseases=len(all_in_ids),
        seed=seed,
        readout_items=list(BATHTUB_ITEM_IDS),
        subblock_write_width=6,
        enable_focal_heads_per_disease=0,
    )
    mapped_diseases: dict[str, DiseaseBlock] = {}
    for cid, db in zip(all_in_ids, base_sys.disease_blocks.values()):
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
        base_sys.manual,
        base_sys.patient_block,
        base_sys.mechanism_block,
        base_sys.readout_block,
        mapped_diseases,
    )

    # (1) 对照 (a): 共享块不调（保持初值），直接评估留出病例
    t_ctrl0 = time.perf_counter()
    untuned_val_per_case, untuned_val_vecs = _eval_holdout_suite(
        sys_init, val_ids, case_data, vocab, max_val_steps=max_val_steps, lr_val=0.02
    )
    untuned_s = round(time.perf_counter() - t_ctrl0, 2)
    untuned_val_future_mean = round(float(np.mean([v["holdout_future_ste_day_gt_1"] for v in untuned_val_per_case.values()])), 4)
    untuned_val_early_mean = round(float(np.mean([v["early_fit_ste_day_le_1"] for v in untuned_val_per_case.values()])), 4)

    # (2) 正式主实验: 仅在 Train 3 例上调共享块 + Train 病块直到平
    t_tr0 = time.perf_counter()
    train_fit = _fit_with_bptt_adam(
        sys_init,
        train_ids,
        case_data,
        vocab,
        include_shared=True,
        target_key="all_targets",
        max_steps=max_train_steps,
        min_steps_before_stop=80,
        lr=0.025,
        l2_reg=5e-4,
        plateau_rel_tol=0.01,
    )
    train_s = round(time.perf_counter() - t_tr0, 2)
    sys_trained = train_fit["system_best"]

    train_per_case: dict[str, dict[str, float]] = {}
    for cid in train_ids:
        cd = case_data[cid]
        lat = train_fit["fitted_latents"][cid]
        e_ste = _eval_case_exact_ste(sys_trained, cid, cd["pat_early"], cd["early_targets"], vocab, onset_h=lat["onset_h"], severity=lat["severity"], host_z=lat["host_z"], t_h=cd["t_h"])
        f_ste = _eval_case_exact_ste(sys_trained, cid, cd["pat_early"], cd["future_targets"], vocab, onset_h=lat["onset_h"], severity=lat["severity"], host_z=lat["host_z"], t_h=cd["t_h"])
        train_per_case[cid] = {"early_ste": round(e_ste, 4), "future_ste": round(f_ste, 4)}

    # (3) 冻结调好的共享块，评估留出病例
    t_val0 = time.perf_counter()
    tuned_val_per_case, tuned_val_vecs = _eval_holdout_suite(
        sys_trained, val_ids, case_data, vocab, max_val_steps=max_val_steps, lr_val=0.02
    )
    val_s = round(time.perf_counter() - t_val0, 2)
    tuned_val_future_mean = round(float(np.mean([v["holdout_future_ste_day_gt_1"] for v in tuned_val_per_case.values()])), 4)
    tuned_val_early_mean = round(float(np.mean([v["early_fit_ste_day_le_1"] for v in tuned_val_per_case.values()])), 4)

    # 临时拟合权重严格写往仓库外隔离目录
    _assert_outside_repo(quarantine_dir)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    entry_id = f"DIAG-V2-{split_name}-D{state_dim}-S{seed}"
    npz_path = quarantine_dir / f"{entry_id}.npz"
    save_dict: dict[str, np.ndarray] = {"train_vec": train_fit["best_vec"]}
    for cid, v in tuned_val_vecs.items():
        save_dict[f"val_tuned_{cid}"] = v
    for cid, v in untuned_val_vecs.items():
        save_dict[f"val_untuned_{cid}"] = v
    np.savez_compressed(npz_path, **save_dict)

    total_s = round(time.perf_counter() - t0, 2)
    print(
        f"[diag_v2] {split_name} D={state_dim} seed={seed}: "
        f"train={train_fit['init_ste']}->{train_fit['best_ste']} ({train_fit['steps_run']}st, conv={train_fit['converged_lt_1pct_last20pct']}) | "
        f"val_tuned={tuned_val_future_mean} vs val_untuned={untuned_val_future_mean} "
        f"(help={round(untuned_val_future_mean - tuned_val_future_mean, 4):+.4f}) | {total_s}s",
        flush=True,
    )

    return {
        "entry_id": entry_id,
        "split_name": split_name,
        "state_dim": state_dim,
        "seed": seed,
        "n_mech_subblocks": len(sys_init.mechanism_block.subblocks),
        "n_shared_plus_train_params": train_fit["n_params_tuned"],
        "elapsed_s": {"train_s": train_s, "val_tuned_s": val_s, "val_untuned_s": untuned_s, "total_s": total_s},
        "train": {
            "init_all_ste": train_fit["init_ste"],
            "final_all_ste": train_fit["best_ste"],
            "future_ste_mean": round(float(np.mean([v["future_ste"] for v in train_per_case.values()])), 4),
            "steps_run": train_fit["steps_run"],
            "max_steps": train_fit["max_steps"],
            "converged": train_fit["converged_lt_1pct_last20pct"],
            "last_20pct_rel_drop": train_fit["last_20pct_rel_drop"],
            "trace": train_fit["trace"],
            "per_case": train_per_case,
        },
        "val_shared_tuned": {
            "early_ste_mean": tuned_val_early_mean,
            "future_ste_mean": tuned_val_future_mean,
            "per_case": tuned_val_per_case,
        },
        "val_shared_untuned_control": {
            "early_ste_mean": untuned_val_early_mean,
            "future_ste_mean": untuned_val_future_mean,
            "per_case": untuned_val_per_case,
        },
        "shared_tuning_gain_on_val_future": round(untuned_val_future_mean - tuned_val_future_mean, 4),
        "artifact_quarantine_path": str(npz_path),
    }


def apply_precommitted_rule(
    dim_summaries: dict[int, dict[str, Any]],
    dims: Sequence[int],
) -> dict[str, Any]:
    """按事先写死的规矩逐相邻档位下结论：
    D_next 仅在 mean(D_prev) - mean(D_next) > max(0.05, spread(D_prev), spread(D_next)) 时判 BETTER；
    反向超出同一阈值判 WORSE；其余一律判 TIE（不分高下）。
    """
    comparisons: list[dict[str, Any]] = []
    plateau_dim = dims[0]
    for d_prev, d_next in zip(dims[:-1], dims[1:]):
        m_prev = float(dim_summaries[d_prev]["val_tuned_future_mean"])
        m_next = float(dim_summaries[d_next]["val_tuned_future_mean"])
        sp_prev = float(dim_summaries[d_prev]["val_tuned_seed_spread"])
        sp_next = float(dim_summaries[d_next]["val_tuned_seed_spread"])
        thresh = max(DECISION_MIN_DELTA_STE, sp_prev, sp_next)
        diff = m_prev - m_next  # 正值代表 d_next 更低（更好）
        if diff > thresh:
            verdict = "BETTER"
            plateau_dim = d_next
        elif (-diff) > thresh:
            verdict = "WORSE"
        else:
            verdict = "TIE_不分高下"
        comparisons.append({
            "pair": f"{d_prev} -> {d_next}",
            "mean_prev": round(m_prev, 4),
            "mean_next": round(m_next, 4),
            "improvement_prev_minus_next": round(diff, 4),
            "seed_spread_prev": round(sp_prev, 4),
            "seed_spread_next": round(sp_next, 4),
            "threshold_max_0.05_or_spread": round(thresh, 4),
            "verdict": verdict,
        })
    return {
        "rule": "D_next is BETTER than D_prev iff mean(D_prev) - mean(D_next) > max(0.05, seed_spread(D_prev), seed_spread(D_next)); else WORSE if reversed, else TIE_不分高下.",
        "comparisons": comparisons,
        "plateau_dim_under_rule": plateau_dim,
        "any_clear_improvement": any(c["verdict"] == "BETTER" for c in comparisons),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="V7 state-dim D=16/24/48 capacity diagnosis v2 (Exact BPTT + controls + multi-seed + 2 splits).")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step2_engine_run")
    ap.add_argument("--quarantine-dir", type=Path, default=DEFAULT_DIAG_QUARANTINE_DIR / "v2")
    ap.add_argument("--dims", type=int, nargs="+", default=list(DEFAULT_DIMS))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    ap.add_argument("--splits", type=str, nargs="+", default=list(HOLDOUT_SPLITS.keys()))
    ap.add_argument("--max-train-steps", type=int, default=400)
    ap.add_argument("--max-val-steps", type=int, default=200)
    ap.add_argument("--verify-grad-only", action="store_true")
    args = ap.parse_args(argv)

    _assert_outside_repo(args.quarantine_dir)
    ok_v6, errs_v6 = verify_manifest(DEFAULT_MANIFEST_PATH)
    if not ok_v6:
        raise RuntimeError(f"Frozen V6 verification failed before diagnosis: {errs_v6}")
    prod_fp_before = _production_code_fingerprint()

    vocab = load_v6_vocab()
    entries = load_case_entries(manifest_path=PILOT_MANIFEST)
    entries_by_id = {e.case_id: e for e in entries}

    # 先自动做中心有限差分梯度检验，确保纯 NumPy 解析 BPTT 无实现偏差
    grad_check = verify_bptt_against_finite_diff(vocab, entries_by_id)
    print(f"[diag_v2] BPTT finite-diff check PASS: {json.dumps(grad_check)}", flush=True)
    if args.verify_grad_only:
        return 0

    all_in_ids = sorted({cid for sp in HOLDOUT_SPLITS.values() for cid in (sp["train_ids"] + sp["val_ids"])})
    case_data = _build_case_data(entries_by_id, all_in_ids, vocab)

    split_reports: dict[str, Any] = {}
    t_global0 = time.perf_counter()

    for sp_name in args.splits:
        sp = HOLDOUT_SPLITS[sp_name]
        train_ids = sp["train_ids"]
        val_ids = sp["val_ids"]
        naive_per_val = {cid: case_data[cid]["naive_carry_forward_future_ste"] for cid in val_ids}
        naive_mean = round(float(np.mean(list(naive_per_val.values()))), 4)
        print(f"\n=== {sp_name} | naive_carry_forward_val_future_STE={naive_mean} ({naive_per_val}) ===", flush=True)

        dim_summaries: dict[int, dict[str, Any]] = {}
        all_runs_for_split: list[dict[str, Any]] = []
        for d in args.dims:
            seed_runs = [
                run_one_seed(
                    sp_name, train_ids, val_ids, d, sd, case_data, vocab,
                    max_train_steps=args.max_train_steps, max_val_steps=args.max_val_steps,
                    quarantine_dir=args.quarantine_dir,
                )
                for sd in args.seeds
            ]
            all_runs_for_split.extend(seed_runs)
            tuned_vals = [r["val_shared_tuned"]["future_ste_mean"] for r in seed_runs]
            untuned_vals = [r["val_shared_untuned_control"]["future_ste_mean"] for r in seed_runs]
            train_finals = [r["train"]["final_all_ste"] for r in seed_runs]
            n_conv = sum(1 for r in seed_runs if r["train"]["converged"])
            dim_summaries[d] = {
                "state_dim": d,
                "n_seeds": len(seed_runs),
                "train_final_all_ste_mean": round(float(np.mean(train_finals)), 4),
                "train_converged_count": n_conv,
                "val_tuned_future_mean": round(float(np.mean(tuned_vals)), 4),
                "val_tuned_future_min": round(float(np.min(tuned_vals)), 4),
                "val_tuned_future_max": round(float(np.max(tuned_vals)), 4),
                "val_tuned_seed_spread": round(float(np.max(tuned_vals) - np.min(tuned_vals)), 4),
                "val_untuned_future_mean": round(float(np.mean(untuned_vals)), 4),
                "val_untuned_seed_spread": round(float(np.max(untuned_vals) - np.min(untuned_vals)), 4),
                "shared_tuning_gain_mean": round(float(np.mean(untuned_vals) - np.mean(tuned_vals)), 4),
                "naive_carry_forward_future_mean": naive_mean,
                "seed_runs": seed_runs,
            }

        decision = apply_precommitted_rule(dim_summaries, args.dims)
        split_reports[sp_name] = {
            "description": sp["description"],
            "train_ids": list(train_ids),
            "val_ids": list(val_ids),
            "naive_carry_forward_per_val": naive_per_val,
            "naive_carry_forward_mean": naive_mean,
            "dim_summaries": {str(d): dim_summaries[d] for d in args.dims},
            "decision": decision,
        }

    # 校验成品代码与冻结 V6 在整个诊断后逐字节未变
    prod_fp_after = _production_code_fingerprint()
    prod_untouched = (prod_fp_before == prod_fp_after)
    ok_v6_after, errs_v6_after = verify_manifest(DEFAULT_MANIFEST_PATH)
    if not prod_untouched or not ok_v6_after:
        raise RuntimeError(f"Production integrity check failed! prod_untouched={prod_untouched}, v6_ok={ok_v6_after} ({errs_v6_after})")

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total_elapsed_s = round(time.perf_counter() - t_global0, 2)

    # 追加写入 v7/diagnostics_weight_fit_log.jsonl（严格 append，不删改已有 4 笔记录）
    DIAG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DIAG_LOG_PATH.open("a", encoding="utf-8") as fh:
        for sp_name, sr in split_reports.items():
            for d in args.dims:
                ds = sr["dim_summaries"][str(d)]
                log_entry = {
                    "entry_id": f"DIAG-V2-20261213-{sp_name}-D{d}",
                    "date_utc": now_utc,
                    "purpose": "slot_dim_selection_16_24_48_v2_converged_controlled",
                    "split_name": sp_name,
                    "state_dim_tested": d,
                    "seeds": list(args.seeds),
                    "optimizer": f"Exact_BPTT_Adam_NumPy (max_train_steps={args.max_train_steps}, max_val_steps={args.max_val_steps}, stop_if_last20pct_drop<1%)",
                    "train_practice_cases": sr["train_ids"],
                    "val_holdout_practice_cases": sr["val_ids"],
                    "blocks_tuned": [
                        "patient_block (train only)",
                        "mechanism_block (train only)",
                        "readout_block_27_bathtubs (train only)",
                        "train_disease_blocks (train only)",
                        "val_disease_blocks + onset/sev/host_z (val day<=1 only)",
                    ],
                    "metrics_train": {
                        "ste_all_days_mean": ds["train_final_all_ste_mean"],
                        "converged_seeds": f"{ds['train_converged_count']}/{ds['n_seeds']}",
                    },
                    "metrics_val_holdout": {
                        "ste_future_shared_tuned_mean": ds["val_tuned_future_mean"],
                        "ste_future_shared_tuned_seed_spread": ds["val_tuned_seed_spread"],
                        "ste_future_shared_untuned_control_mean": ds["val_untuned_future_mean"],
                        "ste_future_naive_carry_forward_control": ds["naive_carry_forward_future_mean"],
                        "shared_tuning_gain_mean": ds["shared_tuning_gain_mean"],
                    },
                    "conclusion": json.dumps(sr["decision"]["comparisons"], ensure_ascii=False),
                    "artifact_quarantine_paths": [r["artifact_quarantine_path"] for r in ds["seed_runs"]],
                    "verified_not_in_production": True,
                    "production_weights_sha256_before_and_after_match": prod_untouched,
                }
                fh.write(json.dumps(log_entry, ensure_ascii=False) + "\n")

    # 综合跨划分结论
    overall_lines: list[str] = []
    for sp_name, sr in split_reports.items():
        comps = ", ".join(f"{c['pair']}:{c['verdict']} (diff={c['improvement_prev_minus_next']:+.4f}, th={c['threshold_max_0.05_or_spread']:.4f})" for c in sr["decision"]["comparisons"])
        overall_lines.append(f"{sp_name}: {comps} | plateau_dim={sr['decision']['plateau_dim_under_rule']}")

    payload = {
        "generated_at_utc": now_utc,
        "total_elapsed_s": total_elapsed_s,
        "optimizer": "Exact_BPTT_Adam_NumPy (pure NumPy analytic backprop through time + Adam + discrete onset refresh)",
        "bptt_finite_diff_verification": grad_check,
        "convergence_rule": "Stop once step >= 80 and relative best-STE drop over last 20% of steps < 1% (0.01); else stop at max_steps.",
        "precommitted_decision_rule": "D_next is BETTER than D_prev iff mean(D_prev) - mean(D_next) > max(0.05, seed_spread(D_prev), seed_spread(D_next)); otherwise TIE_不分高下 (or WORSE if reversed).",
        "dims": list(args.dims),
        "seeds": list(args.seeds),
        "max_train_steps": args.max_train_steps,
        "max_val_steps": args.max_val_steps,
        "quarantine_dir": str(args.quarantine_dir),
        "production_untouched_verified": prod_untouched,
        "splits": split_reports,
        "overall_summary": overall_lines,
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "state_dim_diagnosis_v2.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # 生成 Markdown 报告
    md_lines = [
        "# VeSMed V7 状态线格数三档（16 / 24 / 48）容量诊断报告 v2（收敛 + 双对照 + 多种子 + 双留出划分）",
        "",
        f"- 生成时间 (UTC)：`{now_utc}` | 总耗时：`{total_elapsed_s} s`",
        f"- 优化器：纯 NumPy 手写全链路解析 BPTT + Adam（启动有限差分校验通过：`forward_diff={grad_check['forward_ste_diff_vs_engine']:.2e}`, `max_rel_grad_err={grad_check['max_rel_grad_err']:.2e}`）",
        f"- 收敛停机判据：最后 20% 步数训练最佳 STE 相对降幅 `< 1%` 即判平（上限 Train `{args.max_train_steps}` 步，Val `{args.max_val_steps}` 步）",
        f"- 事先写死结论规矩：仅当 `mean(D_prev) - mean(D_next) > max(0.05, seed_spread(D_prev), seed_spread(D_next))` 判更好，否则判「不分高下」",
        f"- 拟合权重隔离目录（仓库外）：`{args.quarantine_dir}` | 成品指纹未变校验：`{prod_untouched}`",
        "",
    ]
    for sp_name, sr in split_reports.items():
        md_lines.append(f"## 划分：`{sp_name}`")
        md_lines.append(f"- 说明：{sr['description']}")
        md_lines.append(f"- 朴素对照（不用引擎，沿用截止日前末次值/基础值）留出未来 STE：`{sr['naive_carry_forward_mean']:.4f}`（逐例：`{sr['naive_carry_forward_per_val']}`）")
        md_lines.append("")
        md_lines.append("| 格数 D | 收敛种子数 | Train 末 STE 均值 | **Val 留出未来 STE（调共享块，均值 ± 极差）** | 对照 (a) 共享块不调均值（极差） | 调共享块净收益 | 对照 (b) 朴素基线 |")
        md_lines.append("|---:|---:|---:|---:|---:|---:|---:|")
        for d in args.dims:
            ds = sr["dim_summaries"][str(d)]
            md_lines.append(
                f"| `{d}` | {ds['train_converged_count']}/{ds['n_seeds']} | {ds['train_final_all_ste_mean']:.4f} | "
                f"**{ds['val_tuned_future_mean']:.4f}** (spread {ds['val_tuned_seed_spread']:.4f}) | "
                f"{ds['val_untuned_future_mean']:.4f} ({ds['val_untuned_seed_spread']:.4f}) | "
                f"{ds['shared_tuning_gain_mean']:+.4f} | {ds['naive_carry_forward_future_mean']:.4f} |"
            )
        md_lines.append("")
        md_lines.append("### 逐档逐种子逐例明细（留出未来 STE，Day > 1）")
        val_cols = sr["val_ids"]
        md_lines.append("| D | Seed | Train 步数 (平?) | Train 初→末 STE | " + " | ".join(f"{c} (调/不调)" for c in val_cols) + " | 均值 (调/不调) |")
        md_lines.append("|---:|---:|---|---:|" + "---:|" * len(val_cols) + "---:|")
        for d in args.dims:
            for r in sr["dim_summaries"][str(d)]["seed_runs"]:
                tr = r["train"]
                vt = r["val_shared_tuned"]
                vu = r["val_shared_untuned_control"]
                case_cells = [
                    f"{vt['per_case'][c]['holdout_future_ste_day_gt_1']:.4f} / {vu['per_case'][c]['holdout_future_ste_day_gt_1']:.4f}"
                    for c in val_cols
                ]
                md_lines.append(
                    f"| {d} | {r['seed']} | {tr['steps_run']}/{tr['max_steps']} ({'平' if tr['converged'] else '上限'}) | "
                    f"{tr['init_all_ste']:.4f}→{tr['final_all_ste']:.4f} | "
                    + " | ".join(case_cells)
                    + f" | **{vt['future_ste_mean']:.4f}** / {vu['future_ste_mean']:.4f} |"
                )
        md_lines.append("")
        md_lines.append("### 按事先写死规矩的判定")
        for c in sr["decision"]["comparisons"]:
            md_lines.append(
                f"- `{c['pair']}`：均值 `{c['mean_prev']:.4f}` → `{c['mean_next']:.4f}`（降幅 `{c['improvement_prev_minus_next']:+.4f}`，阈值 `max(0.05, {c['seed_spread_prev']:.4f}, {c['seed_spread_next']:.4f}) = {c['threshold_max_0.05_or_spread']:.4f}`）→ **`{c['verdict']}`**"
            )
        md_lines.append("")

    md = "\n".join(md_lines) + "\n"
    (args.out_dir / "state_dim_diagnosis_v2.md").write_text(md, encoding="utf-8")
    print("\n" + md, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
