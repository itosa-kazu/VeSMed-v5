"""VeSMed V7 通用两阶段倒推诊断引擎（面向 2,000–20,000 病的粗筛 + 细算 + 开放世界拒答 + 计时埋点）。

对齐 v7/SPEC.md 第 6 节与第九节第 4 条：
1. 彻底移除按 6 条通道写死的门槛，全部候选由「正着跑状态线与读数块 -> 混合观测似然 -> 排序」涌现；
2. 两阶段粗筛-细算：
   - 阶段 1（CoarseScreener）：为每张病块构建 3 时间窗（0–24h, 24–96h, 96–336h）稀疏生理指纹倒排索引，
     在线单次向量化检索对 2,000–20,000 病在数毫秒内筛出 Top-K；
   - 阶段 2（Fine Forward + Bounded Mixture Likelihood）：仅对 Top-K 候选展开 (onset_h × severity × host_z) 网格
     跑完整状态线递推，用 (μ, p) 混合观测似然加有界宽尾打分，并与开放世界零模型 __unknown__ 归一化比较；
3. 内置粗筛漏真率量化函数 `measure_coarse_miss_rate`，以及分阶段耗时埋点 `timing_ms`（粗筛/细算前向/似然/总计）。
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from v6.physiology import exact_bathtub_integrate
from v6.schema import V6Patient
from vocab.vocab import Item, Vocab

from .engine_blocks import (
    DEFAULT_DT_H,
    STATE_CLIP_MAX,
    STATE_CLIP_MIN,
    DiseaseBlock,
    TreatmentEvent,
    V7System,
    _apply_activation,
    _sigmoid,
    get_v7_continuous_bounds,
)
from .engine_forward import CompiledMechanismBank, ForwardOutput, _shift_lag_2d, forward_simulate

EPS_OUTLIER: float = 0.05
PRIOR_UNKNOWN_MASS: float = 0.20
LOG2PI: float = math.log(2.0 * math.pi)
COARSE_WINDOWS_H: tuple[tuple[float, float], ...] = (
    (0.0, 24.0),
    (24.0, 96.0),
    (96.0, 336.0),
)


def _logsumexp(arr: np.ndarray) -> float:
    m = float(np.max(arr))
    return m + math.log(float(np.sum(np.exp(arr - m))))


def _item_sigma(it: Item) -> float:
    if it.healthy_range is None:
        return 0.5 if it.log_scale else 1.0
    return max(float(it.healthy_sigma()), 0.15 if it.log_scale else 1e-4)


def extract_patient_static_features(patient: V6Patient, n_in: int = 7, host_z: float = 0.0) -> np.ndarray:
    """将患者人口学与基础慢病标志编码为长度 <= 8 的基础特征向量（不含临床规则分支）。"""
    vec = np.zeros(n_in, dtype=np.float64)
    age = float(patient.age_years) if patient.age_years is not None else 45.0
    vec[0] = np.clip((age - 45.0) / 40.0, -1.5, 2.0)
    # 慢病保留槽位（从现有宿主修饰器线性映射到 [0, 1]；新病例可由独立编码器直传）
    if n_in > 2:
        vec[2] = float(np.clip(1.0 - patient.modifiers.liver_capacity, 0.0, 1.0))
    if n_in > 3:
        vec[3] = float(np.clip(1.0 - patient.modifiers.renal_capacity, 0.0, 1.0))
    if n_in >= 1:
        vec[-1] = float(host_z)
    return vec


def map_v6_actions_to_v7_treatments(patient: V6Patient) -> tuple[TreatmentEvent, ...]:
    """将病例中的动作统一转换为 V7 的带时刻脉冲/阶跃 TreatmentEvent（零病名特判）。"""
    out: list[TreatmentEvent] = []
    for act in patient.actions:
        aid = act.action_id
        if aid in (
            "start_antibiotics",
            "start_betalactam_antibiotics",
            "start_atypical_coverage",
            "start_antivirals",
            "stop_suspected_drug",
        ):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0))
        elif aid in (
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "source_control_drainage",
            "urinary_obstruction_relief",
            "valve_surgery",
        ):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=1))
            if aid == "ercp_biliary_drainage":
                out.append(TreatmentEvent(aid + "_pulse", act.t_h, None, waveform="pulse", dose_scale=1.0, target="readout", channel_idx=1, pulse_duration_h=36.0))
        elif aid == "start_corticosteroids":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=0))
            out.append(TreatmentEvent(aid + "_readout", act.t_h, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=0))
        else:
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=1))
    return tuple(out)


# ---------------------------------------------------------------------------
# 1. 阶段 1 粗筛：面向 2,000–20,000 病的 3 时间窗稀疏生理指纹倒排索引
# ---------------------------------------------------------------------------


@dataclass
class CoarseScreener:
    """稀疏倒排指纹粗筛器：对 N=2,000..20,000 病在线毫秒级筛出 Top-K。"""

    disease_ids: tuple[str, ...]
    # 连续项倒排索引：item_id -> (disease_idx: int32(E,), win_idx: int8(E,), z_shift_norm: float32(E,))
    cont_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]
    # 二值项倒排索引：item_id -> (disease_idx: int32(E,), win_idx: int8(E,), p_act: float32(E,))
    bin_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]
    n_windows: int = 3
    build_ms: float = 0.0
    index_mode: str = "exact_forward_batched"
    cont_fp_norm: np.ndarray | None = None  # (N, n_windows) float32 尺度不变连续指纹 L2 范数

    @staticmethod
    def _build_exact_forward_batched(
        system: V7System,
        vocab: Vocab,
        dids: tuple[str, ...],
        *,
        max_items_per_disease_window: int = 24,
        batch_size: int = 256,
    ) -> tuple[dict[str, list[tuple[int, int, float]]], dict[str, list[tuple[int, int, float]]]]:
        """批量并行正算全部病块的真实 3 时间窗生理指纹（与逐病 forward_simulate 数学一致，速度提升 20×+）。"""
        dt_h = system.manual.dt_h
        d_dim = system.manual.state_dim
        t_h = np.arange(0.0, 336.0 + 1e-6, dt_h, dtype=np.float64)
        t_len = len(t_h)
        win_masks = [(t_h >= w0) & (t_h <= w1) for w0, w1 in COARSE_WINDOWS_H]
        tau_log_t = np.log1p(np.maximum(t_h, 0.0) / 24.0)  # (T,)

        # 病人零点初值与宿主调制向量（全部候选病共享同一健康零点）
        pat_feat_1 = np.zeros((1, system.patient_block.s0_net.n_in), dtype=np.float64)
        s0_1, h_1, base_z_shifts_1 = system.patient_block.evaluate(pat_feat_1, state_dim=d_dim)
        s0_vec = s0_1[0]  # (D,)
        h_vec = h_1[0]    # (h_dim,)

        tau_arr = system.manual.tau_array()
        decay_s = np.exp(-dt_h / tau_arr)[None, :]       # (1, D)
        one_minus_decay_s = 1.0 - decay_s
        max_lag_steps = max(1, int(round(system.manual.max_lag_h / dt_h))) + 1

        active_sbs = system.mechanism_block.active_subblocks(enable_feedback=True)
        bank = CompiledMechanismBank.compile(active_sbs, dt_h)
        use_f32 = (d_dim >= 256)
        m_dtype = np.float32 if use_f32 else np.float64

        # 预先整理每个读数头的基线与动力学参数
        cont_heads: list[tuple[str, Any, Any, float, float, float, float, float]] = []
        bin_heads: list[tuple[str, Any, Any, float]] = []
        for iid, rh in system.readout_block.heads.items():
            it = vocab.items.get(iid)
            if it is None:
                continue
            if it.kind == "continuous":
                lo, hi = get_v7_continuous_bounds(it)
                h_mid_z = it.healthy_mid_log()
                sh = base_z_shifts_1.get(iid)
                bz = float(h_mid_z + sh[0]) if sh is not None else float(h_mid_z)
                if it.log_scale:
                    b_orig = float(np.clip(math.exp(bz) - it.log_offset, lo, hi))
                    bz = math.log(max(b_orig + it.log_offset, 1e-9))
                else:
                    b_orig = float(np.clip(bz, lo, hi))
                    bz = b_orig
                cont_heads.append((iid, rh, it, bz, b_orig, lo, hi, _item_sigma(it)))
            elif it.kind == "binary":
                p0 = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50)
                bin_heads.append((iid, rh, it, p0))

        # 预先针对共享健康 h_vec 计算各机制组 (M, 1, H) 的 FiLM 系数
        group_film_1: list[tuple[np.ndarray, np.ndarray] | None] = []
        for grp in bank.groups:
            if grp.has_film and grp.film_h_idx is not None and grp.film_w_gamma_t is not None and grp.film_w_beta_t is not None:
                h_m1k = np.ascontiguousarray(h_1[:, grp.film_h_idx].swapaxes(0, 1), dtype=m_dtype)  # (M, 1, K)
                wg = grp.film_w_gamma_t32 if use_f32 else grp.film_w_gamma_t
                wb = grp.film_w_beta_t32 if use_f32 else grp.film_w_beta_t
                b1_u = grp.b1_32 if use_f32 else grp.b1
                gam = np.asarray(1.0, dtype=m_dtype) + (h_m1k @ wg)
                bet = gam * b1_u[:, None, :] + (h_m1k @ wb)
                group_film_1.append((gam, bet))
            else:
                group_film_1.append(None)

        cont_lists: dict[str, list[tuple[int, int, float]]] = {}
        bin_lists: dict[str, list[tuple[int, int, float]]] = {}
        n_dis = len(dids)

        for b_start in range(0, n_dis, batch_size):
            b_end = min(b_start + batch_size, n_dis)
            b_len = b_end - b_start
            batch_dbs = [system.disease_blocks[dids[i]] for i in range(b_start, b_end)]
            h_batch = np.broadcast_to(h_1, (b_len, len(h_vec)))

            # 检查该批病块是否同构（1 隐藏层、相同 n_in / H / n_out / activation / film_len），同构则 3D 批量前向
            db0 = batch_dbs[0]
            can_batch_dis = (
                len(db0.core_net.weights) == 2
                and all(
                    len(db.core_net.weights) == 2
                    and db.core_net.activation == db0.core_net.activation
                    and db.core_net.n_in == db0.core_net.n_in
                    and db.core_net.n_out == db0.core_net.n_out
                    and db.core_net.weights[0].shape == db0.core_net.weights[0].shape
                    and len(db.read_global_slots) == len(db0.read_global_slots)
                    and len(db.write_drive_slots) == len(db0.write_drive_slots)
                    and len(db.core_net.film_h_indices) == len(db0.core_net.film_h_indices)
                    for db in batch_dbs
                )
            )
            if can_batch_dis:
                d_w1_t = np.ascontiguousarray(np.stack([db.core_net.weights[0].T for db in batch_dbs], axis=0))  # (B, I, H)
                d_b1 = np.ascontiguousarray(np.stack([db.core_net.biases[0] for db in batch_dbs], axis=0))       # (B, H)
                d_w2_t = np.ascontiguousarray(np.stack([db.core_net.weights[1].T for db in batch_dbs], axis=0))  # (B, H, O)
                d_b2 = np.ascontiguousarray(np.stack([db.core_net.biases[1] for db in batch_dbs], axis=0))       # (B, O)
                d_act = db0.core_net.activation
                n_gslots = len(db0.read_global_slots)
                d_gslots = np.asarray([db.read_global_slots for db in batch_dbs], dtype=np.int64) if n_gslots > 0 else None
                d_wslots = np.asarray([db.write_drive_slots for db in batch_dbs], dtype=np.int64)
                if len(db0.core_net.film_h_indices) > 0:
                    f_idx = np.asarray([db.core_net.film_h_indices for db in batch_dbs], dtype=np.int64)
                    h_bk = h_vec[f_idx]  # (B, K)
                    fwg = np.stack([db.core_net.film_w_gamma for db in batch_dbs], axis=0)  # (B, H, K)
                    fwb = np.stack([db.core_net.film_w_beta for db in batch_dbs], axis=0)   # (B, H, K)
                    d_gam = 1.0 + np.einsum("bk,bhk->bh", h_bk, fwg)
                    d_bet = d_gam * d_b1 + np.einsum("bk,bhk->bh", h_bk, fwb)
                else:
                    d_gam, d_bet = None, None
                d_x_buf = np.zeros((b_len, db0.core_net.n_in), dtype=np.float64)
                d_x_buf[:, 2] = 1.0  # severity = 1.0
            else:
                d_w1_t = d_b1 = d_w2_t = d_b2 = d_gslots = d_wslots = d_gam = d_bet = d_x_buf = None
                d_act = ""

            z_dec = np.asarray(
                [[math.exp(-dt_h / max(db.tau_z_h[0], 1e-3)), math.exp(-dt_h / max(db.tau_z_h[1], 1e-3))] for db in batch_dbs],
                dtype=np.float64,
            )  # (B, 2)
            z_cur = np.zeros((b_len, 2), dtype=np.float64)
            z_hist = np.empty((b_len, 2, t_len), dtype=np.float64)

            ring_buf_ldg = np.broadcast_to(s0_vec[None, :, None], (max_lag_steps, d_dim, b_len)).copy()
            s_cur = np.broadcast_to(s0_vec[None, :], (b_len, d_dim)).copy()
            state_hist = np.empty((b_len, d_dim, t_len), dtype=np.float64)
            du_total = np.zeros((b_len, d_dim), dtype=np.float64)
            mech_target = np.zeros((b_len, d_dim), dtype=np.float64)
            b_arange = np.arange(b_len, dtype=np.int64)

            group_x_bufs = [
                np.empty((grp.n_blocks, b_len, grp.n_read + grp.n_drive + grp.n_phys), dtype=m_dtype)
                for grp in bank.groups
            ]
            # 治疗通道全零，预置零
            for g_idx, grp in enumerate(bank.groups):
                if grp.n_phys > 0:
                    group_x_bufs[g_idx][:, :, grp.n_read + grp.n_drive :] = 0.0

            for step_i in range(t_len):
                ring_pos = step_i % max_lag_steps
                ring_buf_ldg[ring_pos, :, :] = s_cur.T
                state_hist[:, :, step_i] = s_cur
                z_hist[:, :, step_i] = z_cur

                du_total.fill(0.0)
                if can_batch_dis:
                    assert d_x_buf is not None and d_w1_t is not None and d_w2_t is not None and d_b2 is not None and d_wslots is not None
                    d_x_buf[:, :2] = z_cur
                    d_x_buf[:, 3] = tau_log_t[step_i]
                    if d_gslots is not None:
                        d_x_buf[:, 6:] = s_cur[b_arange[:, None], d_gslots]
                    a1_d = np.einsum("bi,bih->bh", d_x_buf, d_w1_t)
                    if d_gam is not None and d_bet is not None:
                        a1_d = d_gam * a1_d + d_bet
                    else:
                        a1_d = a1_d + d_b1
                    h1_d = _apply_activation(a1_d, d_act)
                    out_d = np.einsum("bh,bho->bo", h1_d, d_w2_t) + d_b2
                    z_tgt = np.clip(out_d[:, :2], 0.0, 4.0)
                    z_cur = z_dec * z_cur + (1.0 - z_dec) * z_tgt
                    du_total[b_arange[:, None], d_wslots] = out_d[:, 2:]
                else:
                    for bi, db in enumerate(batch_dbs):
                        cols = [z_cur[bi, 0], z_cur[bi, 1], 1.0, float(tau_log_t[step_i]), 0.0, 0.0]
                        for gs in db.read_global_slots:
                            cols.append(float(s_cur[bi, gs]))
                        x_bi = np.asarray(cols, dtype=np.float64)[None, :]
                        o_bi = db.core_net.forward(x_bi, h_1)[0]
                        z_tgt = np.clip(o_bi[:2], 0.0, 4.0)
                        z_cur[bi] = z_dec[bi] * z_cur[bi] + (1.0 - z_dec[bi]) * z_tgt
                        for wj, ws in enumerate(db.write_drive_slots):
                            du_total[bi, ws] += o_bi[2 + wj]

                mech_target.fill(0.0)
                du_dg = du_total.T
                for g_idx, grp in enumerate(bank.groups):
                    x_mgi = group_x_bufs[g_idx]
                    col_off = 0
                    if grp.n_read > 0:
                        lag_pos = (step_i - grp.read_lag_steps) % max_lag_steps
                        x_mgi[:, :, col_off : col_off + grp.n_read] = ring_buf_ldg[lag_pos, grp.read_slots].swapaxes(1, 2)
                        col_off += grp.n_read
                    if grp.n_drive > 0:
                        x_mgi[:, :, col_off : col_off + grp.n_drive] = du_dg[grp.drive_slots].swapaxes(1, 2)

                    w1_u = grp.w1_t32 if use_f32 else grp.w1_t
                    w2_u = grp.w2_t32 if use_f32 else grp.w2_t
                    b1_u = grp.b1_32 if use_f32 else grp.b1
                    b2_u = grp.b2_32 if use_f32 else grp.b2

                    a1 = x_mgi @ w1_u
                    fp = group_film_1[g_idx]
                    if fp is not None:
                        a1 *= fp[0]
                        a1 += fp[1]
                    else:
                        a1 += b1_u[:, None, :]
                    if grp.activation == "tanh":
                        np.tanh(a1, out=a1)
                        h1 = a1
                    elif grp.activation == "relu":
                        np.maximum(a1, np.asarray(0.0, dtype=m_dtype), out=a1)
                        h1 = a1
                    else:
                        h1 = _apply_activation(a1, grp.activation)
                    out_mgo = h1 @ w2_u
                    out_mgo += b2_u[:, None, :]
                    flat_out = out_mgo.swapaxes(0, 1).reshape(b_len, -1)
                    if grp.write_contiguous_slice is not None:
                        ws, we = grp.write_contiguous_slice
                        mech_target[:, ws:we] += flat_out
                    elif grp.write_slots_disjoint:
                        mech_target[:, grp.flat_write_slots] += flat_out
                    else:
                        np.add.at(mech_target, (b_arange[:, None], grp.flat_write_slots[None, :]), flat_out)

                for sb in bank.fallback:
                    cols_sb: list[np.ndarray] = []
                    for r_slot, r_lag in zip(sb.read_slots, sb.read_lags_h):
                        l_steps = max(0, int(round(r_lag / dt_h)))
                        l_pos = (step_i - l_steps) % max_lag_steps
                        cols_sb.append(ring_buf_ldg[l_pos, r_slot, :])
                    for d_slot in sb.drive_slots:
                        cols_sb.append(du_total[:, d_slot])
                    for _p_ch in sb.phys_treatment_channels:
                        cols_sb.append(np.zeros(b_len, dtype=np.float64))
                    x_sb = np.stack(cols_sb, axis=-1)
                    out_sb = sb.net.forward(x_sb, h_batch)
                    mech_target[:, list(sb.write_slots)] += out_sb

                s_cur = np.clip(decay_s * s_cur + one_minus_decay_s * mech_target, STATE_CLIP_MIN, STATE_CLIP_MAX)

            # 向量化求值全部读数头 -> 提取每病每时间窗的稀疏生理指纹
            h_exp_bt = np.broadcast_to(h_1[:, None, :], (b_len, t_len, len(h_vec)))
            # 按病收集连续项候选，便于按每病每窗截取 top max_items_per_disease_window
            per_dis_win_cont: list[list[list[tuple[float, str, float]]]] = [
                [[], [], []] for _ in range(b_len)
            ]

            for iid, rh, it, bz, b_orig, lo, hi, sig in cont_heads:
                # 稀疏过滤：只对至少 1 个读入格偏离健康稳态 s0 的病块求值，数学完全等价且在大 D 下提速 20–50×
                r_slots_arr = np.asarray(rh.read_slots, dtype=np.int64)
                moved_b = np.any(
                    np.abs(state_hist[:, r_slots_arr, :] - s0_vec[None, r_slots_arr, None]) > 1e-6,
                    axis=(1, 2),
                )
                active_bs = np.flatnonzero(moved_b)
                if active_bs.size == 0:
                    continue
                n_act = int(active_bs.size)
                feats: list[np.ndarray] = []
                for r_slot, r_lag in zip(rh.read_slots, rh.read_lags_h):
                    s_tr = state_hist[active_bs, r_slot, :]
                    if r_lag > 0.0:
                        s_tr = _shift_lag_2d(s_tr, r_lag, dt_h, float(s0_vec[r_slot]))
                    feats.append(s_tr)
                for _r_ch in rh.readout_treatment_channels:
                    feats.append(np.zeros((n_act, t_len), dtype=np.float64))
                x_rh = np.stack(feats, axis=-1)  # (n_act, T, n_in)
                out_rh = rh.net.forward(x_rh, h_exp_bt[:n_act])  # (n_act, T, 2)
                dz_lag = _shift_lag_2d(out_rh[:, :, 0], rh.lag_h, dt_h, 0.0)
                dz_int = exact_bathtub_integrate(dz_lag, dt_h=dt_h, half_life_h=max(rh.half_life_h, 2.0), c0=np.zeros(n_act))
                p_sys = np.clip(_sigmoid(out_rh[:, :, 1]), 0.02, 0.99)
                z_mu = bz + dz_int
                if it.log_scale:
                    mu_orig = np.clip(np.exp(np.clip(z_mu, -20.0, 20.0)) - it.log_offset, lo, hi)
                    z_mu_c = np.log(np.maximum(mu_orig + it.log_offset, 1e-9))
                    z_exp = p_sys * z_mu_c + (1.0 - p_sys) * bz
                    z_dev_bt = (z_exp - bz) / sig
                else:
                    mu_orig = np.clip(z_mu, lo, hi)
                    exp_orig = np.clip(p_sys * mu_orig + (1.0 - p_sys) * b_orig, lo, hi)
                    z_dev_bt = (exp_orig - bz) / sig

                for w_i, w_mask in enumerate(win_masks):
                    mean_dev = np.mean(z_dev_bt[:, w_mask], axis=1)  # (n_act,)
                    hit_local = np.flatnonzero(np.abs(mean_dev) >= 0.05)
                    for li in hit_local:
                        dn = float(mean_dev[li])
                        per_dis_win_cont[int(active_bs[li])][w_i].append((abs(dn), iid, dn))

            for bi in range(b_len):
                d_idx = b_start + bi
                for w_i in range(len(win_masks)):
                    cands = per_dis_win_cont[bi][w_i]
                    if len(cands) > max_items_per_disease_window:
                        cands.sort(key=lambda x: -x[0])
                        cands = cands[:max_items_per_disease_window]
                    for _mag, iid, dn in cands:
                        cont_lists.setdefault(iid, []).append((d_idx, w_i, dn))

            for iid, rh, it, p0 in bin_heads:
                r_slots_arr = np.asarray(rh.read_slots, dtype=np.int64)
                moved_b = np.any(
                    np.abs(state_hist[:, r_slots_arr, :] - s0_vec[None, r_slots_arr, None]) > 1e-6,
                    axis=(1, 2),
                )
                active_bs = np.flatnonzero(moved_b)
                if active_bs.size == 0:
                    continue
                n_act = int(active_bs.size)
                feats_b: list[np.ndarray] = []
                for r_slot, r_lag in zip(rh.read_slots, rh.read_lags_h):
                    s_tr = state_hist[active_bs, r_slot, :]
                    if r_lag > 0.0:
                        s_tr = _shift_lag_2d(s_tr, r_lag, dt_h, float(s0_vec[r_slot]))
                    feats_b.append(s_tr)
                for _r_ch in rh.readout_treatment_channels:
                    feats_b.append(np.zeros((n_act, t_len), dtype=np.float64))
                x_rh = np.stack(feats_b, axis=-1)
                p_raw = _shift_lag_2d(_sigmoid(rh.net.forward(x_rh, h_exp_bt[:n_act])[:, :, 0]), rh.lag_h, dt_h, p0)
                p_cur = np.clip(p_raw, 0.005, 0.98)
                for w_i, w_mask in enumerate(win_masks):
                    p_max = np.max(p_cur[:, w_mask], axis=1)
                    hit_local = np.flatnonzero(p_max > p0 + 0.05)
                    for li in hit_local:
                        bin_lists.setdefault(iid, []).append((b_start + int(active_bs[li]), w_i, float(p_max[li])))

            # 叠加每张病块自己的局灶头（focal_heads）
            h_exp_1t = np.broadcast_to(h_1[:, None, :], (1, t_len, len(h_vec)))
            sev_1t = np.ones((1, t_len), dtype=np.float64)
            tau_1t = tau_log_t[None, :]
            for bi, db in enumerate(batch_dbs):
                if not db.focal_heads:
                    continue
                d_idx = b_start + bi
                x_fh = np.stack([z_hist[bi : bi + 1, 0, :], z_hist[bi : bi + 1, 1, :], sev_1t, tau_1t], axis=-1)
                for fiid, fh in db.focal_heads.items():
                    fit = vocab.items.get(fiid)
                    if fit is None:
                        continue
                    if fh.kind == "binary":
                        p0 = min(max(float(fit.healthy_prevalence or 0.01), 0.005), 0.50)
                        pf = _shift_lag_2d(_sigmoid(fh.net.forward(x_fh, h_exp_1t)[:, :, 0]), fh.lag_h, dt_h, 0.0)
                        for w_i, w_mask in enumerate(win_masks):
                            pv = float(np.max(pf[0, w_mask]))
                            if pv > p0 + 0.05:
                                bin_lists.setdefault(fiid, []).append((d_idx, w_i, min(pv, 0.98)))
                    elif fh.kind == "continuous":
                        sig = _item_sigma(fit)
                        out_f = fh.net.forward(x_fh, h_exp_1t)
                        dz_f = _shift_lag_2d(out_f[:, :, 0], fh.lag_h, dt_h, 0.0)
                        dz_i = exact_bathtub_integrate(dz_f, dt_h=dt_h, half_life_h=max(fh.half_life_h, 2.0), c0=np.zeros(1))
                        p_f = np.clip(_sigmoid(out_f[:, :, 1]), 0.02, 0.99)
                        dn_t = (p_f[0] * dz_i[0]) / sig
                        for w_i, w_mask in enumerate(win_masks):
                            dn = float(np.mean(dn_t[w_mask]))
                            if abs(dn) >= 0.05:
                                cont_lists.setdefault(fiid, []).append((d_idx, w_i, dn))

        return cont_lists, bin_lists

    @staticmethod
    def build(
        system: V7System,
        vocab: Vocab,
        *,
        fast_sparse_approx: bool | None = None,
        max_items_per_disease_window: int = 24,
        batch_size: int = 256,
    ) -> "CoarseScreener":
        """构建全部病块的 3 时间窗稀疏生理指纹。
        - 默认（fast_sparse_approx=False / None）：批量并行正算每张病块的真实状态线与读数轨迹（含机制块与局灶头），
          2,000×1,000 约数秒、20,000×1,000 约数十秒离线建完，零近似漏真；
        - fast_sparse_approx=True：保留旧版跳过机制块的局部直连近似索引，仅作换设计前对照。
        """
        t0 = time.perf_counter()
        dids = tuple(sorted(system.disease_blocks.keys()))
        use_fast = False if fast_sparse_approx is None else bool(fast_sparse_approx)

        cont_lists: dict[str, list[tuple[int, int, float]]] = {}
        bin_lists: dict[str, list[tuple[int, int, float]]] = {}

        if not use_fast:
            cont_lists, bin_lists = CoarseScreener._build_exact_forward_batched(
                system,
                vocab,
                dids,
                max_items_per_disease_window=max_items_per_disease_window,
                batch_size=batch_size,
            )
            mode_name = "exact_forward_batched"
        else:
            mode_name = "legacy_approx"
            # 旧版局部直连近似建索引（跳过机制块，保留作换设计前对照）
            slot_to_heads: dict[int, list[str]] = {}
            for iid, rh in system.readout_block.heads.items():
                for sl in rh.read_slots:
                    slot_to_heads.setdefault(sl, []).append(iid)

            win_tau = (math.log1p(12.0 / 24.0), math.log1p(60.0 / 24.0), math.log1p(180.0 / 24.0))
            h_zero = np.zeros((3, system.manual.h_dim), dtype=np.float64)

            for d_idx, did in enumerate(dids):
                db = system.disease_blocks[did]
                x_d = np.zeros((3, db.core_net.n_in), dtype=np.float64)
                x_d[:, 0] = (0.6, 1.0, 0.7)
                x_d[:, 1] = (0.2, 0.6, 0.8)
                x_d[:, 2] = 1.0
                x_d[:, 3] = win_tau
                out_d = db.core_net.forward(x_d, h_zero)
                du_w = np.clip(out_d[:, 2:], 0.0, 4.0)
                slot_val = {sl: du_w[:, j] for j, sl in enumerate(db.write_drive_slots)}

                touched_heads: set[str] = set()
                for sl in db.write_drive_slots:
                    touched_heads.update(slot_to_heads.get(sl, ()))

                for iid in touched_heads:
                    rh = system.readout_block.heads[iid]
                    it = vocab.items[iid]
                    x_r = np.zeros((3, rh.net.n_in), dtype=np.float64)
                    for j, sl in enumerate(rh.read_slots):
                        if sl in slot_val:
                            x_r[:, j] = slot_val[sl]
                    out_r = rh.net.forward(x_r, h_zero)
                    if it.kind == "continuous":
                        sig = _item_sigma(it)
                        for w_i in range(3):
                            dn = float(out_r[w_i, 0] / sig)
                            if abs(dn) >= 0.05:
                                cont_lists.setdefault(iid, []).append((d_idx, w_i, dn))
                    else:
                        p0 = float(it.healthy_prevalence or 0.01)
                        for w_i in range(3):
                            pv = float(1.0 / (1.0 + math.exp(-float(np.clip(out_r[w_i, 0], -20.0, 20.0)))))
                            if pv > p0 + 0.05:
                                bin_lists.setdefault(iid, []).append((d_idx, w_i, pv))

                for fiid, fh in db.focal_heads.items():
                    if fh.kind == "binary":
                        x_f = x_d[:, :4]
                        out_f = fh.net.forward(x_f, h_zero)[:, 0]
                        for w_i in range(3):
                            pv = float(1.0 / (1.0 + math.exp(-float(np.clip(out_f[w_i], -20.0, 20.0)))))
                            if pv > 0.10:
                                bin_lists.setdefault(fiid, []).append((d_idx, w_i, pv))

        # 合并同 (disease, window) 可能因 shared + focal 重复写入的条目（保留最大值/和）
        cont_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        for iid, triples in cont_lists.items():
            cont_index[iid] = (
                np.asarray([t[0] for t in triples], dtype=np.int32),
                np.asarray([t[1] for t in triples], dtype=np.int8),
                np.asarray([t[2] for t in triples], dtype=np.float32),
            )
        bin_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        for iid, triples in bin_lists.items():
            bin_index[iid] = (
                np.asarray([t[0] for t in triples], dtype=np.int32),
                np.asarray([t[1] for t in triples], dtype=np.int8),
                np.asarray([t[2] for t in triples], dtype=np.float32),
            )

        n_win = len(COARSE_WINDOWS_H)
        fp_norm2 = np.zeros((len(dids), n_win), dtype=np.float32)
        for d_arr, w_arr, v_arr in cont_index.values():
            np.add.at(fp_norm2, (d_arr, w_arr), v_arr * v_arr)
        cont_fp_norm = np.sqrt(fp_norm2 + np.float32(1.0))

        return CoarseScreener(
            disease_ids=dids,
            cont_index=cont_index,
            bin_index=bin_index,
            n_windows=n_win,
            build_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            index_mode=mode_name,
            cont_fp_norm=cont_fp_norm,
        )

    def screen(
        self,
        patient: V6Patient,
        vocab: Vocab,
        *,
        top_k: int = 32,
        return_all_scores: bool = False,
    ) -> tuple[tuple[str, ...], np.ndarray | None, float]:
        """对全部 N 个候选病执行稀疏倒排粗筛，返回 (top_k_disease_ids, all_scores_or_None, coarse_ms)。"""
        t0 = time.perf_counter()
        n_dis = len(self.disease_ids)
        if n_dis == 0:
            return (), np.zeros(0, dtype=np.float32) if return_all_scores else None, 0.0

        scores = np.zeros((n_dis, self.n_windows), dtype=np.float32)

        # 按词表项汇总患者已观测异常（连续项取标准化偏移均值，二值项取最大激活值）
        cont_obs: dict[str, list[float]] = {}
        bin_obs: dict[str, float] = {}
        for obs in patient.observations:
            if obs.value is None or obs.censor_rule is not None:
                continue
            it = vocab.items.get(obs.item_id)
            if it is None:
                continue
            val = float(obs.value)
            if not math.isfinite(val):
                continue
            if it.kind == "continuous":
                sig = _item_sigma(it)
                z_dev = (it.transform(val) - it.healthy_mid_log()) / sig
                cont_obs.setdefault(obs.item_id, []).append(float(np.clip(z_dev, -8.0, 8.0)))
            elif it.kind == "binary":
                bval = 1.0 if val >= 0.5 else 0.0
                prev = bin_obs.get(obs.item_id)
                bin_obs[obs.item_id] = max(prev, bval) if prev is not None else bval

        # 稀疏倒排向量累加（每条已观测项只碰该项的非零病块）
        use_legacy_score = (self.index_mode == "legacy_approx")
        cont_scores = np.zeros((n_dis, self.n_windows), dtype=np.float32)
        for iid, devs in cont_obs.items():
            entry = self.cont_index.get(iid)
            if entry is None:
                continue
            obs_dev = float(np.mean(devs))
            d_idx, w_idx, fp_dev = entry
            if use_legacy_score:
                if abs(obs_dev) < 0.25:
                    continue
                sim = np.clip(obs_dev * fp_dev, -2.0, 6.0) - 0.15 * np.minimum(np.abs(obs_dev - fp_dev), 6.0)
            else:
                # 尺度不变方向匹配：有界带符号内积，随后按各病连续指纹范数归一化，避免轻症(severity<1)被固定幅度误差误伤
                sim = np.clip(obs_dev * fp_dev, -3.0, 8.0)
            np.add.at(cont_scores, (d_idx, w_idx), sim.astype(np.float32))

        if not use_legacy_score and self.cont_fp_norm is not None:
            scores += (cont_scores / self.cont_fp_norm) * np.float32(4.0)
        else:
            scores += cont_scores

        for iid, bval in bin_obs.items():
            entry = self.bin_index.get(iid)
            if entry is None:
                continue
            d_idx, w_idx, p_act = entry
            it_b = vocab.items.get(iid)
            p0 = min(max(float((it_b.healthy_prevalence if it_b else None) or 0.02), 0.01), 0.50)
            if bval >= 0.5:
                denom = 0.05 if use_legacy_score else p0
                contrib = np.log(np.clip(p_act / denom, 0.2, 40.0)).astype(np.float32)
            else:
                if use_legacy_score:
                    contrib = np.log(np.clip(1.0 - p_act, 0.15, 1.0)).astype(np.float32)
                else:
                    contrib = np.log(np.clip((1.0 - p_act) / max(1.0 - p0, 0.2), 0.10, 1.5)).astype(np.float32)
            np.add.at(scores, (d_idx, w_idx), contrib)

        best_per_dis = np.max(scores, axis=1)  # (N,)
        k_eff = min(max(1, top_k), n_dis)
        if k_eff < n_dis:
            part_idx = np.argpartition(-best_per_dis, k_eff - 1)[:k_eff]
            order = part_idx[np.argsort(-best_per_dis[part_idx], kind="stable")]
        else:
            order = np.argsort(-best_per_dis, kind="stable")

        top_ids = tuple(self.disease_ids[int(i)] for i in order)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return top_ids, (best_per_dis if return_all_scores else None), round(elapsed_ms, 3)


def measure_coarse_miss_rate(
    screener: CoarseScreener,
    cases_with_truth: Sequence[tuple[V6Patient, str]],
    vocab: Vocab,
    k_values: Sequence[int] = (16, 32, 64),
) -> dict[str, Any]:
    """按 v7/SPEC.md 第 6.2 节公式量化粗筛漏真率 MissRate(K) 与真病粗筛排名。"""
    id_to_idx = {did: i for i, did in enumerate(screener.disease_ids)}
    ranks: list[int] = []
    per_case: list[dict[str, Any]] = []
    for pat, true_did in cases_with_truth:
        if true_did not in id_to_idx:
            continue
        _top, scores, ms = screener.screen(pat, vocab, top_k=len(screener.disease_ids), return_all_scores=True)
        assert scores is not None
        t_idx = id_to_idx[true_did]
        t_score = float(scores[t_idx])
        rank_1based = int(np.sum(scores > t_score)) + 1
        ranks.append(rank_1based)
        per_case.append({
            "case_id": pat.case_id,
            "true_disease_id": true_did,
            "coarse_rank": rank_1based,
            "coarse_score": round(t_score, 4),
            "coarse_ms": ms,
        })

    n_eval = len(ranks)
    miss_rates = {
        f"miss_rate_top_{k}": (sum(1 for r in ranks if r > k) / n_eval) if n_eval > 0 else None
        for k in k_values
    }
    return {
        "n_cases_evaluated": n_eval,
        "median_coarse_rank": float(np.median(ranks)) if ranks else None,
        "max_coarse_rank": int(max(ranks)) if ranks else None,
        "miss_rates": miss_rates,
        "per_case": per_case,
    }


# ---------------------------------------------------------------------------
# 2. 阶段 2 细算：通用候选前向 + 有界混合似然 + 开放世界拒答 + 计时埋点
# ---------------------------------------------------------------------------


@dataclass
class V7InferenceResult:
    case_id: str
    verdict: str                                 # "identified" | "split" | "expand_list"
    top_disease: str
    top_disease_prob: float
    p_unknown: float
    log_bf_top_vs_unknown: float
    coarse_candidates: tuple[str, ...]
    posterior: dict[str, float]                  # 包含 "__unknown__"
    log_marginal_liks: dict[str, float]
    log_lik_unknown: float
    timing_ms: dict[str, float]                  # {"coarse_ms", "fine_forward_ms", "likelihood_ms", "unknown_ms", "total_ms"}
    predicted_future_labs: dict[tuple[str, float], float] = field(default_factory=dict)


def _score_forward_against_observations(
    fw: ForwardOutput,
    patient: V6Patient,
    vocab: Vocab,
) -> np.ndarray:
    """给定前向轨迹输出 fw (G 格点)，计算每个格点的有界混合对数似然 log_lik (G,)。"""
    g_len = fw.state_history.shape[0]
    t_h = fw.t_h
    total_ll = np.zeros(g_len, dtype=np.float64)

    for obs in patient.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None:
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        t_idx = int(np.argmin(np.abs(t_h - obs.t_h)))

        if it.kind == "continuous":
            if obs.item_id not in fw.readout_mu:
                continue
            y_z = it.transform(val)
            mu_orig = fw.readout_mu[obs.item_id][:, t_idx]            # (G,)
            p_aff = fw.readout_p[obs.item_id][:, t_idx]               # (G,)
            base_orig = fw.personal_baselines[obs.item_id]            # (G,)

            mu_z = np.log(np.maximum(mu_orig + it.log_offset, 1e-9)) if it.log_scale else mu_orig
            base_z = np.log(np.maximum(base_orig + it.log_offset, 1e-9)) if it.log_scale else base_orig

            sig_base = _item_sigma(it)
            sig_aff = 1.6 * sig_base
            sig_out = 6.0 * sig_base

            lp_aff = -0.5 * (LOG2PI + 2.0 * math.log(sig_aff) + ((y_z - mu_z) / sig_aff) ** 2)
            lp_base = -0.5 * (LOG2PI + 2.0 * math.log(sig_base) + ((y_z - base_z) / sig_base) ** 2)
            lp_out = -0.5 * (LOG2PI + 2.0 * math.log(sig_out) + ((y_z - base_z) / sig_out) ** 2)

            # 稳定混合对数似然：(1-eps)[p*N_aff + (1-p)*N_base] + eps*N_out
            a1 = math.log(1.0 - EPS_OUTLIER) + np.log(np.clip(p_aff, 1e-6, 1.0)) + lp_aff
            a2 = math.log(1.0 - EPS_OUTLIER) + np.log(np.clip(1.0 - p_aff, 1e-6, 1.0)) + lp_base
            a3 = math.log(EPS_OUTLIER) + lp_out
            m = np.maximum(np.maximum(a1, a2), a3)
            total_ll += m + np.log(np.exp(a1 - m) + np.exp(a2 - m) + np.exp(a3 - m))

        elif it.kind == "binary":
            p_arr = fw.readout_p.get(obs.item_id)
            if p_arr is None:
                p_cur = np.full(g_len, min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50), dtype=np.float64)
            else:
                p_cur = p_arr[:, t_idx]
            y_bin = 1.0 if val >= 0.5 else 0.0
            prob_core = y_bin * p_cur + (1.0 - y_bin) * (1.0 - p_cur)
            prob_mix = (1.0 - EPS_OUTLIER) * np.clip(prob_core, 1e-6, 1.0) + 0.5 * EPS_OUTLIER
            total_ll += np.log(prob_mix)

    return total_ll


def _score_open_world_unknown(
    patient: V6Patient,
    vocab: Vocab,
    explicit_baseline_labs: Mapping[str, float] | None = None,
) -> float:
    """开放世界零模型 __unknown__ 的对称有界宽尾对数似然（零通道写死门槛）。"""
    total_ll = 0.0
    for obs in patient.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None:
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        if it.kind == "continuous":
            y_z = it.transform(val)
            base_z = (
                it.transform(float(explicit_baseline_labs[obs.item_id]))
                if (explicit_baseline_labs is not None and obs.item_id in explicit_baseline_labs)
                else it.healthy_mid_log()
            )
            sig_base = _item_sigma(it)
            sig_unk = 3.5 * sig_base
            lp_base = -0.5 * (LOG2PI + 2.0 * math.log(sig_base) + ((y_z - base_z) / sig_base) ** 2)
            lp_unk = -0.5 * (LOG2PI + 2.0 * math.log(sig_unk) + ((y_z - base_z) / sig_unk) ** 2)
            m = max(lp_base, lp_unk)
            total_ll += math.log(0.5) + m + math.log(math.exp(lp_base - m) + math.exp(lp_unk - m))
        elif it.kind == "binary":
            p0 = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50)
            q_unk = max(p0, 0.22)
            y_bin = 1.0 if val >= 0.5 else 0.0
            prob = y_bin * q_unk + (1.0 - y_bin) * (1.0 - q_unk)
            total_ll += math.log(max(prob, 1e-6))
    return float(total_ll)


def infer_v7(
    system: V7System,
    patient: V6Patient,
    vocab: Vocab,
    *,
    screener: CoarseScreener | None = None,
    compiled_mech: CompiledMechanismBank | None = None,
    top_k_coarse: int = 32,
    top_k_fine: int = 8,
    onset_grid_h: Sequence[float] = (-96.0, -48.0, -24.0, -6.0),
    severity_grid: Sequence[float] = (0.6, 1.0, 1.6),
    host_z_grid: Sequence[float] = (-0.75, 0.0, 0.75),
    explicit_baseline_labs: Mapping[str, float] | None = None,
    forecast_targets: Sequence[tuple[str, float]] = (),
    enable_feedback: bool = True,
    use_batched_mech: bool = True,
    mech_dtype: str | None = None,
) -> V7InferenceResult:
    """通用两阶段倒推诊断：阶段 1 稀疏粗筛 -> 阶段 2 Top-K 状态线递推细算（中网格预筛 + 全网格精算）-> 开放世界归一化与未来预测。"""
    t_total0 = time.perf_counter()

    # 阶段 1：粗筛
    scr = screener if screener is not None else CoarseScreener.build(system, vocab)
    top_candidates, _, coarse_ms = scr.screen(patient, vocab, top_k=top_k_coarse, return_all_scores=False)

    # 构建离散候选隐变量笛卡尔积网格 (onset × severity × host_z)
    on_arr = np.asarray(onset_grid_h, dtype=np.float64)
    sv_arr = np.asarray(severity_grid, dtype=np.float64)
    hz_arr = np.asarray(host_z_grid, dtype=np.float64)
    mesh_on, mesh_sv, mesh_hz = np.meshgrid(on_arr, sv_arr, hz_arr, indexing="ij")
    flat_on = mesh_on.ravel()
    flat_sv = mesh_sv.ravel()
    flat_hz = mesh_hz.ravel()
    g_len = len(flat_on)

    # 统一时间轴覆盖最早起病至最晚观测/预测视野
    obs_ts = [o.t_h for o in patient.observations] or [0.0]
    fc_ts = [d * 24.0 for _iid, d in forecast_targets]
    min_t = min(float(np.min(flat_on)), min(obs_ts), 0.0)
    max_t = max(max(obs_ts), max(fc_ts) if fc_ts else 0.0, patient.current_time_h())
    dt_h = system.manual.dt_h
    t_start = math.floor(min_t / dt_h) * dt_h
    t_end = math.ceil(max_t / dt_h) * dt_h + dt_h
    t_h = np.arange(t_start, t_end + 1e-6, dt_h, dtype=np.float64)

    # 患者基础特征矩阵 (G, n_pat_in)
    n_pat_in = system.patient_block.s0_net.n_in
    pat_feats = np.stack(
        [extract_patient_static_features(patient, n_in=n_pat_in, host_z=float(hz)) for hz in flat_hz],
        axis=0,
    )
    treatments = map_v6_actions_to_v7_treatments(patient)

    obs_item_ids = {o.item_id for o in patient.observations if o.item_id in vocab.items}
    fc_item_ids = {iid for iid, _day in forecast_targets if iid in vocab.items}
    needed_items = tuple(sorted(obs_item_ids | fc_item_ids))
    obs_only_items = tuple(sorted(obs_item_ids))

    # 预编译机制块（在全部 Top-K 候选中共享）；大状态线 (D >= 256) 默认在机制块 MLP 内部走 float32 SIMD 加速，
    # 状态线累加、读数块与似然仍全程保持 float64。
    active_sbs = system.mechanism_block.active_subblocks(enable_feedback=enable_feedback)
    bank = compiled_mech if (compiled_mech is not None or not use_batched_mech) else CompiledMechanismBank.compile(active_sbs, dt_h)
    eff_mech_dtype = mech_dtype if mech_dtype is not None else ("float32" if system.manual.state_dim >= 256 else "float64")

    # 阶段 2：若粗筛候选多于 top_k_fine，先对全部粗筛候选跑紧凑中网格（onset 3 点 × severity 2 点 × host_z=0，G=6），
    # 再对胜出的 top_k_fine 跑全量细网格 (4×3×3=36)，既保证 2,000–20,000 病规模下的毫秒级细算，又保留全部粗筛候选进入后验。
    log_marginals: dict[str, float] = {}
    cand_forecasts: dict[str, dict[tuple[str, float], float]] = {}
    fine_forward_s = 0.0
    likelihood_s = 0.0

    use_two_step_fine = (top_k_fine > 0) and (len(top_candidates) > top_k_fine) and (g_len > 6)
    if use_two_step_fine:
        med_on_vals = (float(on_arr[0]), float(on_arr[len(on_arr) // 2]), float(on_arr[-1])) if len(on_arr) >= 3 else tuple(float(v) for v in on_arr)
        med_sv_vals = (float(sv_arr[0]), float(sv_arr[-1])) if len(sv_arr) >= 2 else tuple(float(v) for v in sv_arr)
        m_on, m_sv = np.meshgrid(np.asarray(med_on_vals, dtype=np.float64), np.asarray(med_sv_vals, dtype=np.float64), indexing="ij")
        med_flat_on = m_on.ravel()
        med_flat_sv = m_sv.ravel()
        g_med = len(med_flat_on)
        med_pat_feats = np.repeat(extract_patient_static_features(patient, n_in=n_pat_in, host_z=0.0)[None, :], g_med, axis=0)

        for did in top_candidates:
            db = system.disease_blocks[did]
            tf0 = time.perf_counter()
            fw_med = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db,),
                vocab=vocab,
                t_h=t_h,
                patient_features=med_pat_feats,
                onset_h_per_disease=(med_flat_on,),
                severity_per_disease=(med_flat_sv,),
                treatments=treatments,
                explicit_baseline_labs=explicit_baseline_labs,
                only_readout_items=obs_only_items,
                enable_feedback=enable_feedback,
                use_batched_mech=use_batched_mech,
                compiled_mech=bank,
                mech_dtype=eff_mech_dtype,
            )
            fine_forward_s += time.perf_counter() - tf0
            tl0 = time.perf_counter()
            ll_med = _score_forward_against_observations(fw_med, patient, vocab)
            log_marginals[did] = float(_logsumexp(ll_med) - math.log(g_med))
            likelihood_s += time.perf_counter() - tl0

        fine_candidates = [
            d for d, _ in sorted(log_marginals.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k_fine]
        ]
    else:
        fine_candidates = list(top_candidates)

    for did in fine_candidates:
        db = system.disease_blocks[did]
        tf0 = time.perf_counter()
        fw = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feats,
            onset_h_per_disease=(flat_on,),
            severity_per_disease=(flat_sv,),
            treatments=treatments,
            explicit_baseline_labs=explicit_baseline_labs,
            only_readout_items=needed_items,
            enable_feedback=enable_feedback,
            use_batched_mech=use_batched_mech,
            compiled_mech=bank,
            mech_dtype=eff_mech_dtype,
        )
        fine_forward_s += time.perf_counter() - tf0

        tl0 = time.perf_counter()
        ll_grid = _score_forward_against_observations(fw, patient, vocab)  # (G,)
        log_marg = _logsumexp(ll_grid) - math.log(g_len)
        log_marginals[did] = float(log_marg)

        if forecast_targets:
            w = np.exp(ll_grid - float(np.max(ll_grid)))
            w /= max(float(np.sum(w)), 1e-12)
            fc_map: dict[tuple[str, float], float] = {}
            for iid, day in forecast_targets:
                if iid in fw.readout_expected:
                    t_idx = int(np.argmin(np.abs(t_h - day * 24.0)))
                    it = vocab.items[iid]
                    vals = fw.readout_expected[iid][:, t_idx]
                    if it.log_scale:
                        z_avg = float(np.dot(w, np.log(np.maximum(vals + it.log_offset, 1e-9))))
                        fc_map[(iid, day)] = float(it.untransform(z_avg))
                    else:
                        fc_map[(iid, day)] = float(np.dot(w, vals))
            cand_forecasts[did] = fc_map
        likelihood_s += time.perf_counter() - tl0

    # 开放世界零模型 __unknown__
    tu0 = time.perf_counter()
    ll_unk = _score_open_world_unknown(patient, vocab, explicit_baseline_labs=explicit_baseline_labs)
    unknown_ms = (time.perf_counter() - tu0) * 1000.0

    # 归一化开放世界后验
    n_cands = max(len(top_candidates), 1)
    log_prior_each = math.log((1.0 - PRIOR_UNKNOWN_MASS) / n_cands)
    log_prior_unk = math.log(PRIOR_UNKNOWN_MASS)

    keys = list(top_candidates) + ["__unknown__"]
    joints = np.asarray(
        [log_marginals[d] + log_prior_each for d in top_candidates] + [ll_unk + log_prior_unk],
        dtype=np.float64,
    )
    lse = _logsumexp(joints)
    probs = np.exp(joints - lse)
    posterior = {k: float(p) for k, p in zip(keys, probs)}

    p_unk = posterior["__unknown__"]
    top_did = max(top_candidates, key=lambda d: posterior[d]) if top_candidates else "__unknown__"
    top_prob = posterior.get(top_did, 0.0)
    log_bf = (log_marginals[top_did] - ll_unk) if top_candidates else -999.0

    if p_unk >= 0.50 or log_bf < 1.40:
        verdict = "expand_list"
    elif top_prob >= 0.85 and p_unk < 0.20:
        verdict = "identified"
    else:
        verdict = "split"

    # 后验加权未来化验预测
    pred_future: dict[tuple[str, float], float] = {}
    if forecast_targets and cand_forecasts:
        for iid, day in forecast_targets:
            it = vocab.items.get(iid)
            if it is None or it.kind != "continuous":
                continue
            z_mix = 0.0
            w_sum = 0.0
            for d in top_candidates:
                if (iid, day) in cand_forecasts.get(d, {}):
                    wd = posterior[d]
                    z_mix += wd * it.transform(cand_forecasts[d][(iid, day)])
                    w_sum += wd
            base_z = (
                it.transform(float(explicit_baseline_labs[iid]))
                if (explicit_baseline_labs is not None and iid in explicit_baseline_labs)
                else it.healthy_mid_log()
            )
            z_mix += p_unk * base_z
            w_sum += p_unk
            if w_sum > 1e-12:
                pred_future[(iid, day)] = float(it.untransform(z_mix / w_sum))

    total_ms = (time.perf_counter() - t_total0) * 1000.0
    return V7InferenceResult(
        case_id=patient.case_id,
        verdict=verdict,
        top_disease=top_did,
        top_disease_prob=top_prob,
        p_unknown=p_unk,
        log_bf_top_vs_unknown=round(log_bf, 4),
        coarse_candidates=top_candidates,
        posterior=posterior,
        log_marginal_liks=log_marginals,
        log_lik_unknown=float(ll_unk),
        timing_ms={
            "coarse_ms": round(coarse_ms, 3),
            "fine_forward_ms": round(fine_forward_s * 1000.0, 3),
            "likelihood_ms": round(likelihood_s * 1000.0, 3),
            "unknown_ms": round(unknown_ms, 3),
            "total_ms": round(total_ms, 3),
        },
        predicted_future_labs=pred_future,
    )
