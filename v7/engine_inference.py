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
    get_v7_item_kinetics,
)
from .engine_forward import CompiledMechanismBank, ForwardOutput, _shift_lag_2d, forward_simulate

EPS_OUTLIER: float = 0.05
EPS_OUTLIER_BIN: float = 0.04
ALPHA_UNK_CONT: float = 0.22
ALPHA_UNK_BIN: float = 0.16
Q_UNK_POS_BIN: float = 0.65
OPEN_WORLD_RANGE_SIGMA: float = 6.0
OPEN_WORLD_SLOPE_SCALE: float = 1.6
UNK_REGIMES: tuple[tuple[float, float], ...] = (
    (0.15, 0.10),  # 局所轻症未知病 / Focal unknown
    (0.45, 0.16),  # 中度多系统未知病 / Moderate multi-organ unknown
    (0.70, 0.20),  # 重症全身炎症/败血症未知病 / Systemic critical unknown
)
GOF_ALLOWANCE_NATS: float = 5.0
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


def map_v6_actions_to_v7_treatments(
    patient: V6Patient,
    treatment_table: Mapping[str, Sequence[Any]] | None = None,
) -> tuple[TreatmentEvent, ...]:
    """将病例中的动作统一转换为 V7 的带时刻脉冲/阶跃 TreatmentEvent（零病名特判，纯药理通道映射）。

    通道约定（写入 v7/blocks/state_manual.json）：
    - etio ch 0: β-ラクタム系/一般細菌抗菌薬或停药 (start_betalactam_antibiotics, start_antibiotics, stop_suspected_drug)
    - etio ch 1: 解剖学的ソースコントロール・ドレナージ (ercp_biliary_drainage, source_control_drainage 等)
    - etio ch 2: 非定型肺炎カバー抗菌薬 / 抗ウイルス薬 (start_atypical_coverage, start_antibiotics, start_antivirals)
    - phys ch 0 / readout ch 0: 副腎皮質ステロイド (start_corticosteroids)
    - phys ch 1: 輸液蘇生 (iv_fluid_resuscitation)
    - phys ch 2 / readout ch 3: 昇圧薬 (start_vasopressors)
    - phys ch 3 / readout ch 2: 抗IL-6受容体抗体トシリズマブ (start_tocilizumab)

    第五步起：手册 treatments 里用新写法（action_ids + channels）声明过的动作名，一律按手册发信号，
    下面写死的对照只管手册没声明的动作名（手册不声明任何新写法条目时，结果与第五步之前逐字节一致）。
    """
    out: list[TreatmentEvent] = []
    table = treatment_table or {}
    for act in patient.actions:
        aid = act.action_id
        if aid in table:
            for j, spec in enumerate(table[aid]):
                out.append(
                    TreatmentEvent(
                        f"{aid}#{j}",
                        act.t_h,
                        None,
                        waveform=spec.waveform,
                        dose_scale=1.0,
                        target=spec.target,
                        channel_idx=int(spec.channel_idx),
                        pulse_duration_h=float(spec.pulse_duration_h),
                    )
                )
            continue
        if aid == "start_antibiotics":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0))
            out.append(TreatmentEvent(aid + "_atyp", act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=2))
        elif aid in ("start_betalactam_antibiotics", "stop_suspected_drug"):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0))
        elif aid in ("start_atypical_coverage", "start_antivirals"):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=2))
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
        elif aid == "iv_fluid_resuscitation":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="pulse", dose_scale=1.0, target="phys", channel_idx=1, pulse_duration_h=36.0))
        elif aid == "start_vasopressors":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=2))
            out.append(TreatmentEvent(aid + "_readout", act.t_h, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=3))
        elif aid == "start_tocilizumab":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=3))
            out.append(TreatmentEvent(aid + "_readout", act.t_h, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=2))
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
                hl_sys = max(rh.half_life_h, 2.0)
                p_sys_raw = np.clip(_sigmoid(out_rh[:, :, 1]), 0.02, 0.99)
                p_init = p_sys_raw[:, 0]
                p_lag = _shift_lag_2d(p_sys_raw, rh.lag_h, dt_h, p_init)
                p_mem = exact_bathtub_integrate(
                    p_lag, dt_h=dt_h, half_life_h=max(4.0 * hl_sys, 96.0), c0=p_init
                )
                p_sys = np.clip(np.maximum(p_lag, p_mem), 0.02, 0.99)
                if it.log_scale:
                    c_target = np.clip(np.exp(np.clip(bz + dz_lag, -20.0, 20.0)) - it.log_offset, lo, hi)
                    mu_orig = np.clip(
                        exact_bathtub_integrate(
                            c_target, dt_h=dt_h, half_life_h=hl_sys, c0=np.full(n_act, b_orig, dtype=np.float64)
                        ),
                        lo,
                        hi,
                    )
                    z_mu_c = np.log(np.maximum(mu_orig + it.log_offset, 1e-9))
                    z_exp = p_sys * z_mu_c + (1.0 - p_sys) * bz
                    z_dev_bt = (z_exp - bz) / sig
                else:
                    dz_int = exact_bathtub_integrate(dz_lag, dt_h=dt_h, half_life_h=hl_sys, c0=np.zeros(n_act))
                    mu_orig = np.clip(bz + dz_int, lo, hi)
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
    gof_p: float = 1.0
    gof_unexplained_nats: float = 0.0
    gof_claimed_nats: float = 0.0
    score_ledger: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class _PreparedContBlock:
    item_id: str
    item: Item
    t_h: np.ndarray            # (m,)
    y_z: np.ndarray            # (m,)
    sig_base: float
    sig_aff: float             # 对称受累尺度 max(sig_base, 0.22 * max_dev)，与 AGENTS.md 峰值范围/4 一致
    base_z_ref: float
    weight: float              # 结构共线去重权 1/sqrt(同主读格已观测项数)，两侧完全对称
    chol_aff: np.ndarray       # (m, m)
    logdet_aff: float
    v_ones_aff: np.ndarray     # L_aff^{-1} 1_m，供自由幅值开放世界边际似然闭式求解
    a_ones_aff: float          # 1^T Sigma_aff^{-1} 1
    chol_trend: np.ndarray | None
    logdet_trend: float
    v_ones_trend: np.ndarray | None
    a_ones_trend: float
    chol_base: np.ndarray      # (m, m)
    logdet_base: float
    ll_base_ref: float
    ll_open_aff_ref: float
    ll_unk: float              # MAP 开放世界档位下未乘 weight 的单项对数似然
    is_abnormal: bool


@dataclass(frozen=True)
class _PreparedBinBlock:
    item_id: str
    item: Item
    t_h: np.ndarray            # (m,)
    y_bin: np.ndarray          # (m,)
    p0: float
    q_unk: float
    ll_unk: float
    is_abnormal_pos: bool


@dataclass(frozen=True)
class _PreparedPatientBlocks:
    cont_blocks: tuple[_PreparedContBlock, ...]
    bin_blocks: tuple[_PreparedBinBlock, ...]
    ll_unk_total: float
    latest_cont_obs: dict[str, tuple[float, float]]                    # item_id -> (t_h, y_z)
    all_cont_obs: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)  # 全部已观测连续项（含未建模项）-> (t_h, y_z)


def _chol_and_logdet(cov: np.ndarray) -> tuple[np.ndarray, float]:
    chol = np.linalg.cholesky(cov)
    logdet = float(2.0 * np.sum(np.log(np.diag(chol))))
    return chol, logdet


def _mvn_logpdf_batch(resid_gm: np.ndarray, chol_mm: np.ndarray, logdet: float) -> tuple[np.ndarray, np.ndarray]:
    """计算批量残差 resid_gm (G, m) 在协方差 L L^T 下的二次型 q (G,) 与对数密度 lp (G,)。"""
    m = resid_gm.shape[1]
    if m == 1:
        z = resid_gm[:, 0] / float(chol_mm[0, 0])
        q = z * z
    else:
        sol = np.linalg.solve(chol_mm, resid_gm.T)  # (m, G)
        q = np.sum(sol * sol, axis=0)
    lp = -0.5 * (m * LOG2PI + logdet + q)
    return lp, q


def _open_world_aff_logpdf_batch(
    resid_gm: np.ndarray,
    chol_cov: np.ndarray,
    logdet_cov: float,
    v_ones: np.ndarray,
    a_ones: float,
    sig_aff: float,
) -> np.ndarray:
    """开放世界自由幅值边际对数似然：
    假设未知病把该项推向未知持久水平 delta ~ Uniform[-W, +W]（W = 6*sig_aff，超界平滑高斯衰减）。
    与平滑趋势协方差组合后，对任意幅值与上升/下降斜率的异常轨迹，候选相对零模型的奥卡姆增益恒温和有界。
    """
    m = resid_gm.shape[1]
    s_eff = max(sig_aff, 1e-6)
    w_range = OPEN_WORLD_RANGE_SIGMA * s_eff
    if m == 1:
        delta_hat = resid_gm[:, 0]
        q_perp = np.zeros_like(delta_hat)
    else:
        w_mg = np.linalg.solve(chol_cov, resid_gm.T)         # (m, G)
        delta_hat = (v_ones @ w_mg) / max(a_ones, 1e-12)
        q_tot = np.sum(w_mg * w_mg, axis=0)
        q_perp = np.maximum(0.0, q_tot - a_ones * delta_hat * delta_hat)
    excess = np.maximum(0.0, np.abs(delta_hat) - w_range)
    tail_pen = -0.5 * ((excess / (3.0 * s_eff)) ** 2)
    const = -0.5 * (m * LOG2PI + logdet_cov) + 0.5 * math.log(2.0 * math.pi / max(a_ones, 1e-12)) - math.log(2.0 * w_range)
    return const - 0.5 * q_perp + tail_pen


def _open_world_mix_logpdf_batch(
    resid_gm: np.ndarray,
    chol_aff: np.ndarray,
    logdet_aff: float,
    v_ones_aff: np.ndarray,
    a_ones_aff: float,
    chol_trend: np.ndarray | None,
    logdet_trend: float,
    v_ones_trend: np.ndarray | None,
    a_ones_trend: float,
    sig_aff: float,
) -> np.ndarray:
    """2 成分开放世界平滑轨迹似然：50% 平台未知病 (cov_aff) + 50% 进展/消退趋势未知病 (cov_trend)。
    彻底消除平直零模型在 PT/INR/GCS/Cr/BUN/Bil/GGT/ALT 等随时间攀升或下降指标上的 q_perp 二次型爆炸。
    """
    lp_flat = _open_world_aff_logpdf_batch(resid_gm, chol_aff, logdet_aff, v_ones_aff, a_ones_aff, sig_aff)
    if chol_trend is None or v_ones_trend is None:
        return lp_flat
    lp_trend = _open_world_aff_logpdf_batch(resid_gm, chol_trend, logdet_trend, v_ones_trend, a_ones_trend, sig_aff)
    log_half = math.log(0.5)
    return np.logaddexp(log_half + lp_flat, log_half + lp_trend)


def _chi2_sf_approx(chi2_val: float, df: int) -> float:
    """Wilson-Hilferty 近似的卡方上尾 p 值（纯标准库，零 SciPy 依赖）。"""
    if df <= 0 or chi2_val <= 0.0:
        return 1.0
    if df == 1:
        return float(math.erfc(math.sqrt(chi2_val / 2.0)))
    k = float(df)
    w = 2.0 / (9.0 * k)
    z = ((chi2_val / k) ** (1.0 / 3.0) - (1.0 - w)) / math.sqrt(w)
    return float(min(max(0.5 * math.erfc(z / math.sqrt(2.0)), 0.0), 1.0))


def _prepare_patient_blocks(
    patient: V6Patient,
    vocab: Vocab,
    *,
    modeled_cont_items: frozenset[str] | None = None,
    explicit_baseline_labs: Mapping[str, float] | None = None,
    cont_primary_slot: Mapping[str, int] | None = None,
) -> _PreparedPatientBlocks:
    """按项分块预计算相关观测协方差、结构共线去重权与开放世界零模型 __unknown__ 对数似然（与候选严格同尺度、同项集）。"""
    cont_raw: dict[str, list[tuple[float, float]]] = {}
    all_cont_raw: dict[str, list[tuple[float, float]]] = {}
    bin_raw: dict[str, list[tuple[float, float]]] = {}
    latest_cont: dict[str, tuple[float, float]] = {}

    for obs in patient.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None or it.category == "context":
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        if it.kind == "continuous":
            if it.log_scale and val + it.log_offset <= 0.0:
                continue
            y_z = float(it.transform(val))
            prev = latest_cont.get(obs.item_id)
            if prev is None or obs.t_h >= prev[0] - 1e-9:
                latest_cont[obs.item_id] = (float(obs.t_h), y_z)
            all_cont_raw.setdefault(obs.item_id, []).append((float(obs.t_h), y_z))
            if modeled_cont_items is not None and obs.item_id not in modeled_cont_items:
                continue
            cont_raw.setdefault(obs.item_id, []).append((float(obs.t_h), y_z))
        elif it.kind == "binary":
            bin_raw.setdefault(obs.item_id, []).append((float(obs.t_h), 1.0 if val >= 0.5 else 0.0))

    # 纯图结构共线去重：多个已观测连续项读取同一主状态格 (read_slots[0]) 时按 1/sqrt(n_slot) 两侧对称折权，
    # 防止同一生理格的 3-4 个派生指标（如 SBP/DBP/MAP、WBC/ANC/Neu%）以 3x 权重淹没其他器官异常。
    slot_counts: dict[Any, int] = {}
    item_slot_key: dict[str, Any] = {}
    for iid in cont_raw:
        skey: Any = cont_primary_slot[iid] if (cont_primary_slot is not None and iid in cont_primary_slot) else iid
        item_slot_key[iid] = skey
        slot_counts[skey] = slot_counts.get(skey, 0) + 1

    n_regimes = len(UNK_REGIMES)
    regime_totals = np.zeros(n_regimes, dtype=np.float64)

    cont_staged: list[dict[str, Any]] = []
    for iid in sorted(cont_raw.keys()):
        pts = sorted(cont_raw[iid], key=lambda x: x[0])
        it = vocab.items[iid]
        t_arr = np.asarray([p[0] for p in pts], dtype=np.float64)
        y_arr = np.asarray([p[1] for p in pts], dtype=np.float64)
        m = len(pts)
        sig = _item_sigma(it)
        base_z_ref = (
            float(it.transform(float(explicit_baseline_labs[iid])))
            if (explicit_baseline_labs is not None and iid in explicit_baseline_labs)
            else float(it.healthy_mid_log())
        )
        r_ref = (y_arr - base_z_ref)[None, :]
        max_dev = float(np.max(np.abs(r_ref)))
        # 对称受累尺度：正常项保持 healthy_sigma，显著异常项按峰值偏离/4.5 随幅值扩展（与 AGENTS.md 峰值范围/4 一致，候选与零模型完全共用）
        sig_aff = max(sig, 0.22 * max_dev)

        dt_mat = np.abs(t_arr[:, None] - t_arr[None, :])
        corr = np.exp(-dt_mat / 120.0)
        eye = np.eye(m, dtype=np.float64)
        ones = np.ones((m, m), dtype=np.float64)

        cov_aff = ((1.35 * sig_aff) ** 2) * ones + ((0.85 * sig_aff) ** 2) * corr + ((0.50 * sig_aff) ** 2) * eye
        cov_base = ((0.75 * sig) ** 2) * ones + ((0.66 * sig) ** 2) * eye

        c_aff, ld_aff = _chol_and_logdet(cov_aff)
        c_base, ld_base = _chol_and_logdet(cov_base)
        v_ones_aff = np.linalg.solve(c_aff, np.ones(m, dtype=np.float64))
        a_ones_aff = float(np.dot(v_ones_aff, v_ones_aff))

        t_span = float(t_arr[-1] - t_arr[0]) if m >= 2 else 0.0
        if m >= 2 and t_span > 1e-6:
            u_vec = (t_arr - float(np.mean(t_arr))) / max(0.5 * t_span, 24.0)
            cov_trend = (
                cov_aff
                + ((OPEN_WORLD_SLOPE_SCALE * sig_aff) ** 2) * np.outer(u_vec, u_vec)
                + ((0.65 * sig_aff) ** 2) * corr
            )
            c_tr, ld_tr = _chol_and_logdet(cov_trend)
            v_ones_tr = np.linalg.solve(c_tr, np.ones(m, dtype=np.float64))
            a_ones_tr = float(np.dot(v_ones_tr, v_ones_tr))
        else:
            c_tr, ld_tr, v_ones_tr, a_ones_tr = None, 0.0, None, 0.0

        lp_base_arr, q_base_arr = _mvn_logpdf_batch(r_ref, c_base, ld_base)
        lp_open_arr = _open_world_mix_logpdf_batch(
            r_ref, c_aff, ld_aff, v_ones_aff, a_ones_aff, c_tr, ld_tr, v_ones_tr, a_ones_tr, sig_aff
        )
        ll_base_ref = float(lp_base_arr[0])
        ll_open_aff_ref = float(lp_open_arr[0])
        weight_i = 1.0 / math.sqrt(float(slot_counts[item_slot_key[iid]]))
        ll_unk_per_reg: list[float] = []
        for rk, (ac, _ab) in enumerate(UNK_REGIMES):
            lu_k = float(np.logaddexp(math.log(1.0 - ac) + ll_base_ref, math.log(ac) + ll_open_aff_ref))
            ll_unk_per_reg.append(lu_k)
            regime_totals[rk] += weight_i * lu_k
        z_rms = math.sqrt(max(float(q_base_arr[0]), 0.0) / max(m, 1))
        cont_staged.append({
            "item_id": iid,
            "item": it,
            "t_h": t_arr,
            "y_z": y_arr,
            "sig_base": sig,
            "sig_aff": sig_aff,
            "base_z_ref": base_z_ref,
            "weight": weight_i,
            "chol_aff": c_aff,
            "logdet_aff": ld_aff,
            "v_ones_aff": v_ones_aff,
            "a_ones_aff": a_ones_aff,
            "chol_trend": c_tr,
            "logdet_trend": ld_tr,
            "v_ones_trend": v_ones_tr,
            "a_ones_trend": a_ones_tr,
            "chol_base": c_base,
            "logdet_base": ld_base,
            "ll_base_ref": ll_base_ref,
            "ll_open_aff_ref": ll_open_aff_ref,
            "ll_unk_per_reg": ll_unk_per_reg,
            "is_abnormal": (z_rms >= 2.2),
        })

    bin_staged: list[dict[str, Any]] = []
    for iid in sorted(bin_raw.keys()):
        pts = sorted(bin_raw[iid], key=lambda x: x[0])
        it = vocab.items[iid]
        t_arr = np.asarray([p[0] for p in pts], dtype=np.float64)
        y_arr = np.asarray([p[1] for p in pts], dtype=np.float64)
        p0 = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50)
        q_unk_per_reg: list[float] = []
        ll_unk_per_reg_b: list[float] = []
        for rk, (_ac, ab) in enumerate(UNK_REGIMES):
            qk = min(max((1.0 - ab) * p0 + ab * Q_UNK_POS_BIN, p0), 0.50)
            lu_b = float(np.mean(np.where(y_arr >= 0.5, math.log(qk), math.log(1.0 - qk))))
            q_unk_per_reg.append(qk)
            ll_unk_per_reg_b.append(lu_b)
            regime_totals[rk] += lu_b
        bin_staged.append({
            "item_id": iid,
            "item": it,
            "t_h": t_arr,
            "y_bin": y_arr,
            "p0": p0,
            "q_unk_per_reg": q_unk_per_reg,
            "ll_unk_per_reg": ll_unk_per_reg_b,
            "is_abnormal_pos": bool(np.max(y_arr) >= 0.5 and p0 <= 0.15),
        })

    # 层次化开放世界边际似然：在局所/中度/全身三档未知病之间按均匀先验求边际，
    # 单项残余与逐项分账采用 MAP 档位（与边际总分差距 <= log(3) ≈ 1.1 nats）。
    ll_unk_total = float(_logsumexp(regime_totals) - math.log(n_regimes))
    best_rk = int(np.argmax(regime_totals))

    cont_blocks = tuple(
        _PreparedContBlock(
            item_id=d["item_id"],
            item=d["item"],
            t_h=d["t_h"],
            y_z=d["y_z"],
            sig_base=d["sig_base"],
            sig_aff=d["sig_aff"],
            base_z_ref=d["base_z_ref"],
            weight=d["weight"],
            chol_aff=d["chol_aff"],
            logdet_aff=d["logdet_aff"],
            v_ones_aff=d["v_ones_aff"],
            a_ones_aff=d["a_ones_aff"],
            chol_trend=d["chol_trend"],
            logdet_trend=d["logdet_trend"],
            v_ones_trend=d["v_ones_trend"],
            a_ones_trend=d["a_ones_trend"],
            chol_base=d["chol_base"],
            logdet_base=d["logdet_base"],
            ll_base_ref=d["ll_base_ref"],
            ll_open_aff_ref=d["ll_open_aff_ref"],
            ll_unk=d["ll_unk_per_reg"][best_rk],
            is_abnormal=d["is_abnormal"],
        )
        for d in cont_staged
    )
    bin_blocks = tuple(
        _PreparedBinBlock(
            item_id=d["item_id"],
            item=d["item"],
            t_h=d["t_h"],
            y_bin=d["y_bin"],
            p0=d["p0"],
            q_unk=d["q_unk_per_reg"][best_rk],
            ll_unk=d["ll_unk_per_reg"][best_rk],
            is_abnormal_pos=d["is_abnormal_pos"],
        )
        for d in bin_staged
    )

    all_cont_obs: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for iid, pts_raw in all_cont_raw.items():
        pts_s = sorted(pts_raw, key=lambda x: x[0])
        all_cont_obs[iid] = (
            np.asarray([p[0] for p in pts_s], dtype=np.float64),
            np.asarray([p[1] for p in pts_s], dtype=np.float64),
        )

    return _PreparedPatientBlocks(
        cont_blocks=cont_blocks,
        bin_blocks=bin_blocks,
        ll_unk_total=ll_unk_total,
        latest_cont_obs=latest_cont,
        all_cont_obs=all_cont_obs,
    )


def _forecast_candidate_z(
    *,
    fw: ForwardOutput,
    db: DiseaseBlock,
    readout_heads: Mapping[str, Any],
    prepared: _PreparedPatientBlocks,
    cont_block_by_id: Mapping[str, _PreparedContBlock],
    grid_weights: np.ndarray,
    forecast_targets: Sequence[tuple[str, float]],
    vocab: Vocab,
) -> dict[tuple[str, float], float]:
    """与打分噪声模型严格一致的未来化验变换空间预测（C1 后验受累概率 + C2 高斯条件期望）。

    - 不新增任何常数：严格复用 _prepare_patient_blocks 与 _score_forward_blocks 中的
      cov_aff = (1.35*sig_aff)^2 * 1 + (0.85*sig_aff)^2 * exp(-|dt|/120h) + (0.50*sig_aff)^2 * I
      与 cov_base = (0.75*sig)^2 * 1 + (0.66*sig)^2 * I；
    - C1：受累支中心取 readout_mu（不受时间衰减包络 readout_expected 拖曳），按病人一次定后验受累概率 P_post；
    - C2：受累支与基线支各自加 Σ_fe Σ_ee^{-1} r_e（无读数头且无局部头的项走纯基线支条件期望）。
    """
    t_h = fw.t_h
    by_item: dict[str, list[float]] = {}
    for iid, day in forecast_targets:
        it = vocab.items.get(iid)
        if it is None or it.kind != "continuous":
            continue
        by_item.setdefault(iid, []).append(float(day))

    out_z: dict[tuple[str, float], float] = {}
    for iid, days_list in by_item.items():
        if iid not in fw.personal_baselines:
            continue
        it = vocab.items[iid]
        unique_days = list(dict.fromkeys(days_list))
        t_fc_h = np.asarray([d * 24.0 for d in unique_days], dtype=np.float64)
        t_fc_idx = np.argmin(np.abs(t_h[None, :] - t_fc_h[:, None]), axis=1)  # (F,)

        base_orig = fw.personal_baselines[iid]  # (G,)
        if it.log_scale:
            base_z = np.log(np.maximum(base_orig + it.log_offset, 1e-9))
        else:
            base_z = base_orig.astype(np.float64, copy=False)

        is_modeled = (iid in readout_heads) or (iid in db.focal_heads)
        if is_modeled and (iid in fw.readout_mu) and (iid in fw.readout_p):
            mu_orig_all = fw.readout_mu[iid]  # (G, T)
            if it.log_scale:
                mu_z_all = np.log(np.maximum(mu_orig_all + it.log_offset, 1e-9))
            else:
                mu_z_all = mu_orig_all.astype(np.float64, copy=False)
            mu_f_z = mu_z_all[:, t_fc_idx]  # (G, F)

            blk = cont_block_by_id.get(iid)
            if blk is not None:
                t_e_idx = np.argmin(np.abs(t_h[None, :] - blk.t_h[:, None]), axis=1)  # (m,)
                mu_e_z = mu_z_all[:, t_e_idx]                                        # (G, m)
                p_aff_e = fw.readout_p[iid][:, t_e_idx]                              # (G, m)
                p_item = np.clip(np.max(p_aff_e, axis=1), 0.02, 0.99)                # (G,)

                r_aff_e = blk.y_z[None, :] - mu_e_z                                  # (G, m)
                r_base_e = blk.y_z[None, :] - base_z[:, None]                        # (G, m)
                lp_aff, _ = _mvn_logpdf_batch(r_aff_e, blk.chol_aff, blk.logdet_aff)
                lp_base, _ = _mvn_logpdf_batch(r_base_e, blk.chol_base, blk.logdet_base)

                # C1：精确后验受累概率 P_post = p*L_aff / (p*L_aff + (1-p)*L_base)（对整段预测期恒定）
                log_odds = (np.log(p_item) + lp_aff) - (np.log(1.0 - p_item) + lp_base)
                p_post = _sigmoid(log_odds)  # (G,)

                # C2：受累支与基线支各自按同一组协方差做高斯条件期望 Σ_fe Σ_ee^{-1} r_e
                dt_fe = np.abs(t_fc_h[:, None] - blk.t_h[None, :])  # (F, m)
                cov_fe_aff = ((1.35 * blk.sig_aff) ** 2) + ((0.85 * blk.sig_aff) ** 2) * np.exp(-dt_fe / 120.0)
                alpha_aff = np.linalg.solve(blk.chol_aff.T, np.linalg.solve(blk.chol_aff, r_aff_e.T))  # (m, G)
                z_cond_aff = mu_f_z + (cov_fe_aff @ alpha_aff).T  # (G, F)

                cov_fe_base = np.full((len(unique_days), len(blk.t_h)), (0.75 * blk.sig_base) ** 2, dtype=np.float64)
                alpha_base = np.linalg.solve(blk.chol_base.T, np.linalg.solve(blk.chol_base, r_base_e.T))  # (m, G)
                z_cond_base = base_z[:, None] + (cov_fe_base @ alpha_base).T  # (G, F)

                z_pred = p_post[:, None] * z_cond_aff + (1.0 - p_post[:, None]) * z_cond_base
            else:
                # 早期未观测的建模项：按与打分相同的 max 规则取预测目标时刻上 p_aff 最大值，整段预测期恒定
                p_aff_f = fw.readout_p[iid][:, t_fc_idx]  # (G, F)
                p_item = np.clip(np.max(p_aff_f, axis=1), 0.02, 0.99)  # (G,)
                z_pred = p_item[:, None] * mu_f_z + (1.0 - p_item[:, None]) * base_z[:, None]
        else:
            # 无读数头、亦无该病块局部头的项：只有基线支，用 cov_base 做高斯条件期望
            obs_pair = prepared.all_cont_obs.get(iid)
            if obs_pair is not None:
                t_e, y_e = obs_pair
                m = len(t_e)
                sig = _item_sigma(it)
                cov_base = ((0.75 * sig) ** 2) * np.ones((m, m), dtype=np.float64) + ((0.66 * sig) ** 2) * np.eye(m, dtype=np.float64)
                c_base, _ = _chol_and_logdet(cov_base)
                r_base_e = y_e[None, :] - base_z[:, None]  # (G, m)
                cov_fe_base = np.full((len(unique_days), m), (0.75 * sig) ** 2, dtype=np.float64)
                alpha_base = np.linalg.solve(c_base.T, np.linalg.solve(c_base, r_base_e.T))  # (m, G)
                z_pred = base_z[:, None] + (cov_fe_base @ alpha_base).T  # (G, F)
            else:
                z_pred = np.broadcast_to(base_z[:, None], (len(base_z), len(unique_days)))

        z_cand = grid_weights @ z_pred  # (F,)
        for fi, d_val in enumerate(unique_days):
            out_z[(iid, d_val)] = float(z_cand[fi])

    return out_z


def _score_forward_blocks(
    fw: ForwardOutput,
    prepared: _PreparedPatientBlocks,
    *,
    return_map_ledger_at: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """按项分块计算候选轨迹在 G 个隐变量格点上的：
    (total_ll_bounded, unexp_deficit_nats, claimed_deficit_nats, gof_chi2, gof_df, ledger_items)。
    """
    g_len = fw.state_history.shape[0]
    t_h = fw.t_h
    total_ll = np.zeros(g_len, dtype=np.float64)
    unexp_nats = np.zeros(g_len, dtype=np.float64)
    claim_nats = np.zeros(g_len, dtype=np.float64)
    gof_chi2 = np.zeros(g_len, dtype=np.float64)
    gof_df = np.zeros(g_len, dtype=np.int64)
    ledger_items: list[dict[str, Any]] = []

    log_eps = math.log(EPS_OUTLIER)
    log_1m_eps = math.log(1.0 - EPS_OUTLIER)
    g_idx = return_map_ledger_at

    for blk in prepared.cont_blocks:
        w = blk.weight
        if blk.item_id not in fw.readout_mu:
            total_ll += w * blk.ll_unk
            continue
        t_idx = np.argmin(np.abs(t_h[None, :] - blk.t_h[:, None]), axis=1)  # (m,)
        mu_orig = fw.readout_mu[blk.item_id][:, t_idx]                      # (G, m)
        p_aff_mat = fw.readout_p[blk.item_id][:, t_idx]                     # (G, m)
        base_orig = fw.personal_baselines[blk.item_id]                      # (G,)

        it = blk.item
        if it.log_scale:
            mu_z = np.log(np.maximum(mu_orig + it.log_offset, 1e-9))
            base_z = np.log(np.maximum(base_orig + it.log_offset, 1e-9))
        else:
            mu_z = mu_orig
            base_z = base_orig

        r_aff = blk.y_z[None, :] - mu_z
        lp_aff, q_aff = _mvn_logpdf_batch(r_aff, blk.chol_aff, blk.logdet_aff)

        if float(np.max(np.abs(base_z - blk.base_z_ref))) < 1e-9:
            lp_base = np.full(g_len, blk.ll_base_ref, dtype=np.float64)
            lp_open = np.full(g_len, blk.ll_open_aff_ref, dtype=np.float64)
        else:
            r_base = blk.y_z[None, :] - base_z[:, None]
            lp_base, _ = _mvn_logpdf_batch(r_base, blk.chol_base, blk.logdet_base)
            lp_open = _open_world_mix_logpdf_batch(
                r_base,
                blk.chol_aff,
                blk.logdet_aff,
                blk.v_ones_aff,
                blk.a_ones_aff,
                blk.chol_trend,
                blk.logdet_trend,
                blk.v_ones_trend,
                blk.a_ones_trend,
                blk.sig_aff,
            )

        p_item = np.clip(np.max(p_aff_mat, axis=1), 0.02, 0.99)
        ll_core = np.logaddexp(np.log(p_item) + lp_aff, np.log(1.0 - p_item) + lp_base)
        ll_bounded = np.logaddexp(log_1m_eps + ll_core, log_eps + lp_open)
        total_ll += w * ll_bounded

        max_dev_sig = np.max(np.abs(mu_z - base_z[:, None]), axis=1) / max(blk.sig_base, 1e-6)
        is_claimed = (p_item >= 0.50) & (max_dev_sig >= 1.5)
        u_vec = np.where(~is_claimed, np.clip(blk.ll_unk - ll_core, 0.0, 4.5), 0.0) if blk.is_abnormal else np.zeros(g_len)
        c_vec = np.where(is_claimed, np.clip(blk.ll_unk - ll_core, 0.0, 3.5), 0.0)
        unexp_nats += w * u_vec
        claim_nats += w * c_vec
        m = len(blk.t_h)
        gof_chi2 += np.where(is_claimed, np.minimum(q_aff, 16.0 * m), 0.0)
        gof_df += np.where(is_claimed, m, 0)

        if g_idx is not None:
            cl_b = float(w * ll_bounded[g_idx])
            cl_c = float(w * ll_core[g_idx])
            ul = float(w * blk.ll_unk)
            ledger_items.append({
                "item_id": blk.item_id,
                "kind": "continuous",
                "weight": round(w, 4),
                "in_story": bool(is_claimed[g_idx]),
                "is_abnormal": bool(blk.is_abnormal),
                "cand_ll_bounded": round(cl_b, 4),
                "cand_ll_core": round(cl_c, 4),
                "unk_ll": round(ul, 4),
                "delta_bf": round(cl_b - ul, 4),
                "u_contrib": round(float(w * u_vec[g_idx]), 4),
                "c_contrib": round(float(w * c_vec[g_idx]), 4),
            })

    for blk in prepared.bin_blocks:
        t_idx = np.argmin(np.abs(t_h[None, :] - blk.t_h[:, None]), axis=1)
        p_arr = fw.readout_p.get(blk.item_id)
        if p_arr is None:
            p_mat = np.full((g_len, len(blk.t_h)), blk.p0, dtype=np.float64)
        else:
            p_mat = np.clip(p_arr[:, t_idx], 0.005, 0.985)
        y_row = blk.y_bin[None, :]
        ll_core = np.mean(np.where(y_row >= 0.5, np.log(p_mat), np.log(1.0 - p_mat)), axis=1)
        p_mix = np.clip((1.0 - EPS_OUTLIER_BIN) * p_mat + EPS_OUTLIER_BIN * blk.q_unk, 1e-6, 1.0 - 1e-6)
        ll_bounded = np.mean(np.where(y_row >= 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=1)
        total_ll += ll_bounded

        max_p = np.max(p_mat, axis=1)
        in_story_bin = max_p >= max(0.35, 3.0 * blk.p0)
        u_vec = np.clip(blk.ll_unk - ll_core, 0.0, 3.5) if blk.is_abnormal_pos else np.zeros(g_len)
        if float(np.max(blk.y_bin)) < 0.5:
            claimed_absent = max_p >= 0.55
            c_vec = np.where(claimed_absent, np.clip(blk.ll_unk - ll_core, 0.0, 3.0), 0.0)
        else:
            c_vec = np.zeros(g_len)
        unexp_nats += u_vec
        claim_nats += c_vec

        if g_idx is not None:
            cl_b = float(ll_bounded[g_idx])
            cl_c = float(ll_core[g_idx])
            ul = float(blk.ll_unk)
            ledger_items.append({
                "item_id": blk.item_id,
                "kind": "binary",
                "weight": 1.0,
                "in_story": bool(in_story_bin[g_idx]),
                "is_abnormal": bool(blk.is_abnormal_pos),
                "obs_pos": bool(float(np.max(blk.y_bin)) >= 0.5),
                "cand_p_max": round(float(max_p[g_idx]), 4),
                "cand_ll_bounded": round(cl_b, 4),
                "cand_ll_core": round(cl_c, 4),
                "unk_ll": round(ul, 4),
                "delta_bf": round(cl_b - ul, 4),
                "u_contrib": round(float(u_vec[g_idx]), 4),
                "c_contrib": round(float(c_vec[g_idx]), 4),
            })

    return total_ll, unexp_nats, claim_nats, gof_chi2, gof_df, ledger_items


def _summarize_score_ledger(
    *,
    top_did: str,
    ledger_items: Sequence[dict[str, Any]],
    cand_ll_map: float,
    cand_ll_marginal_raw: float,
    unk_ll_total: float,
    u_nats: float,
    c_nats: float,
    gof_excess: float,
    gof_p: float,
) -> dict[str, Any]:
    buckets: dict[str, dict[str, Any]] = {
        k: {"n_items": 0, "cand_ll_bounded": 0.0, "unk_ll": 0.0, "delta_bf": 0.0, "u_nats": 0.0, "c_nats": 0.0}
        for k in ("cont_in_story", "cont_outside_story", "bin_in_story", "bin_outside_story")
    }
    for row in ledger_items:
        prefix = "cont" if row["kind"] == "continuous" else "bin"
        suffix = "in_story" if row["in_story"] else "outside_story"
        b = buckets[f"{prefix}_{suffix}"]
        b["n_items"] += 1
        b["cand_ll_bounded"] += row["cand_ll_bounded"]
        b["unk_ll"] += row["unk_ll"]
        b["delta_bf"] += row["delta_bf"]
        b["u_nats"] += row["u_contrib"]
        b["c_nats"] += row["c_contrib"]
    for b in buckets.values():
        for fk in ("cand_ll_bounded", "unk_ll", "delta_bf", "u_nats", "c_nats"):
            b[fk] = round(float(b[fk]), 4)

    eff_marg = cand_ll_marginal_raw - gof_excess
    sorted_items = sorted(ledger_items, key=lambda r: r["delta_bf"])
    return {
        "top_disease": top_did,
        "cand_ll_bounded_map": round(float(cand_ll_map), 4),
        "cand_ll_marginal_raw": round(float(cand_ll_marginal_raw), 4),
        "gof_allowance_nats": GOF_ALLOWANCE_NATS,
        "gof_unexplained_nats": round(float(u_nats), 4),
        "gof_claimed_nats": round(float(c_nats), 4),
        "gof_excess_nats": round(float(gof_excess), 4),
        "cand_ll_marginal_eff": round(float(eff_marg), 4),
        "unk_ll_total": round(float(unk_ll_total), 4),
        "raw_log_bf": round(float(cand_ll_marginal_raw - unk_ll_total), 4),
        "eff_log_bf": round(float(eff_marg - unk_ll_total), 4),
        "gof_p": round(float(gof_p), 4),
        "subtotals": buckets,
        "items": sorted_items,
    }


def _score_forward_against_observations(
    fw: ForwardOutput,
    patient: V6Patient,
    vocab: Vocab,
) -> np.ndarray:
    """兼容旧调用签名：返回按项分块的有界混合对数似然 log_lik (G,)。"""
    modeled = frozenset(fw.readout_mu.keys())
    prepared = _prepare_patient_blocks(patient, vocab, modeled_cont_items=modeled)
    ll, _, _, _, _, _ = _score_forward_blocks(fw, prepared)
    return ll


def _score_open_world_unknown(
    patient: V6Patient,
    vocab: Vocab,
    explicit_baseline_labs: Mapping[str, float] | None = None,
    modeled_cont_items: frozenset[str] | None = None,
) -> float:
    """开放世界零模型 __unknown__ 的按项分块对称对数似然（零通道写死门槛）。"""
    prepared = _prepare_patient_blocks(
        patient, vocab, modeled_cont_items=modeled_cont_items, explicit_baseline_labs=explicit_baseline_labs
    )
    return prepared.ll_unk_total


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
    patient_feature_overrides: Mapping[int, float] | None = None,
) -> V7InferenceResult:
    """通用两阶段倒推诊断：阶段 1 稀疏粗筛 -> 阶段 2 Top-K 状态线递推细算（中网格预筛 + 全网格精算）-> 开放世界归一化与未来预测。"""
    t_total0 = time.perf_counter()

    # 阶段 1：粗筛
    scr = screener if screener is not None else CoarseScreener.build(system, vocab)
    top_candidates, _, coarse_ms = scr.screen(patient, vocab, top_k=top_k_coarse, return_all_scores=False)

    # 第五步起：病人特征里手册已定义、但 V6Patient 带不进来的几路（如免疫抑制 idx 5、粒细胞缺乏 idx 4），
    # 调用方可按特征下标直接给值；None = 与第五步之前完全一致。
    def _pat_feat(hz_: float) -> np.ndarray:
        vec_ = extract_patient_static_features(patient, n_in=n_pat_in, host_z=float(hz_))
        if patient_feature_overrides:
            for k_, v_ in patient_feature_overrides.items():
                if 0 <= int(k_) < n_pat_in - 1:
                    vec_[int(k_)] = float(v_)
        return vec_

    n_pat_in = system.patient_block.s0_net.n_in

    # 构建离散候选隐变量笛卡尔积网格 (onset × severity × host_z)
    # 第五步起：卡上声明了 onset_grid_h 的用卡自己的起病网格，其余用本函数参数里的默认网格（网格形状与次序不变）。
    sv_arr = np.asarray(severity_grid, dtype=np.float64)
    hz_arr = np.asarray(host_z_grid, dtype=np.float64)
    default_on_arr = np.asarray(onset_grid_h, dtype=np.float64)

    def _card_onset_arr(did_: str) -> np.ndarray:
        og = system.disease_blocks[did_].onset_grid_h
        return default_on_arr if og is None else np.asarray(og, dtype=np.float64)

    def _card_grid(did_: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        on_d = _card_onset_arr(did_)
        m_on, m_sv, m_hz = np.meshgrid(on_d, sv_arr, hz_arr, indexing="ij")
        return on_d, m_on.ravel(), m_sv.ravel(), m_hz.ravel()

    on_arr = default_on_arr
    mesh_on, mesh_sv, mesh_hz = np.meshgrid(on_arr, sv_arr, hz_arr, indexing="ij")
    flat_on = mesh_on.ravel()
    flat_sv = mesh_sv.ravel()
    flat_hz = mesh_hz.ravel()
    g_len = len(flat_on)
    earliest_onset = min(
        [float(np.min(flat_on))] + [float(np.min(_card_onset_arr(d))) for d in top_candidates]
    )

    # 统一时间轴覆盖最早起病至最晚观测/预测视野
    obs_ts = [o.t_h for o in patient.observations] or [0.0]
    fc_ts = [d * 24.0 for _iid, d in forecast_targets]
    min_t = min(earliest_onset, min(obs_ts), 0.0)
    max_t = max(max(obs_ts), max(fc_ts) if fc_ts else 0.0, patient.current_time_h())
    dt_h = system.manual.dt_h
    t_start = math.floor(min_t / dt_h) * dt_h
    t_end = math.ceil(max_t / dt_h) * dt_h + dt_h
    t_h = np.arange(t_start, t_end + 1e-6, dt_h, dtype=np.float64)

    # 第五步起：每张卡用自己的时间轴（从它自己最早的起病时刻起），卡上起病网格很长的病（如慢性病）不拖慢别的卡；
    # 没声明 onset_grid_h 的卡的时间轴与第五步之前完全相同。
    def _card_t_axis(did_: str) -> np.ndarray:
        if system.disease_blocks[did_].onset_grid_h is None:
            mt_ = min(float(np.min(default_on_arr)), min(obs_ts), 0.0)
        else:
            mt_ = min(float(np.min(_card_onset_arr(did_))), min(obs_ts), 0.0)
        ts_ = math.floor(mt_ / dt_h) * dt_h
        return np.arange(ts_, t_end + 1e-6, dt_h, dtype=np.float64)

    # 患者基础特征矩阵 (G, n_pat_in)
    n_pat_in = system.patient_block.s0_net.n_in
    pat_feats = np.stack(
        [_pat_feat(float(hz)) for hz in flat_hz],
        axis=0,
    )
    treatments = map_v6_actions_to_v7_treatments(patient, system.manual.treatment_table)

    obs_item_ids = {o.item_id for o in patient.observations if o.item_id in vocab.items}
    fc_item_ids = {iid for iid, _day in forecast_targets if iid in vocab.items}
    needed_items = tuple(sorted(obs_item_ids | fc_item_ids))
    obs_only_items = tuple(sorted(obs_item_ids))

    # 预计算按项分块的相关观测协方差、结构共线去重权与开放世界零模型 __unknown__（与候选严格同尺度、同项集）
    tu0 = time.perf_counter()
    modeled_cont_items = frozenset(
        iid for iid, rh in system.readout_block.heads.items() if rh.kind == "continuous"
    ) | frozenset(
        iid
        for db in system.disease_blocks.values()
        for iid, fh in db.focal_heads.items()
        if fh.kind == "continuous"
    )
    cont_primary_slot = {
        iid: int(rh.read_slots[0])
        for iid, rh in system.readout_block.heads.items()
        if rh.kind == "continuous" and len(rh.read_slots) > 0
    }
    prepared_blocks = _prepare_patient_blocks(
        patient,
        vocab,
        modeled_cont_items=modeled_cont_items,
        explicit_baseline_labs=explicit_baseline_labs,
        cont_primary_slot=cont_primary_slot,
    )
    ll_unk = prepared_blocks.ll_unk_total
    unknown_ms = (time.perf_counter() - tu0) * 1000.0

    # 预编译机制块（在全部 Top-K 候选中共享）；大状态线 (D >= 256) 默认在机制块 MLP 内部走 float32 SIMD 加速，
    # 状态线累加、读数块与似然仍全程保持 float64。
    active_sbs = system.mechanism_block.active_subblocks(enable_feedback=enable_feedback)
    bank = compiled_mech if (compiled_mech is not None or not use_batched_mech) else CompiledMechanismBank.compile(active_sbs, dt_h)
    eff_mech_dtype = mech_dtype if mech_dtype is not None else ("float32" if system.manual.state_dim >= 256 else "float64")

    # 阶段 2：若粗筛候选多于 top_k_fine，先对全部粗筛候选跑紧凑中网格（onset 3 点 × severity 2 点 × host_z=0，G=6），
    # 再对胜出的 top_k_fine 跑全量细网格 (4×3×3=36)，既保证 2,000–20,000 病规模下的毫秒级细算，又保留全部粗筛候选进入后验。
    log_marginals: dict[str, float] = {}
    cand_gof_info: dict[str, tuple[float, float, float]] = {}  # did -> (gof_p, unexp_nats, claim_nats)
    cand_forecasts_z: dict[str, dict[tuple[str, float], float]] = {}
    cont_block_by_id = {blk.item_id: blk for blk in prepared_blocks.cont_blocks}
    fine_forward_s = 0.0
    likelihood_s = 0.0

    use_two_step_fine = (top_k_fine > 0) and (len(top_candidates) > top_k_fine) and (g_len > 6)
    if use_two_step_fine:
        med_sv_vals = (float(sv_arr[0]), float(sv_arr[-1])) if len(sv_arr) >= 2 else tuple(float(v) for v in sv_arr)

        for did in top_candidates:
            db = system.disease_blocks[did]
            on_arr_d = _card_onset_arr(did)
            med_on_vals = (float(on_arr_d[0]), float(on_arr_d[len(on_arr_d) // 2]), float(on_arr_d[-1])) if len(on_arr_d) >= 3 else tuple(float(v) for v in on_arr_d)
            m_on, m_sv = np.meshgrid(np.asarray(med_on_vals, dtype=np.float64), np.asarray(med_sv_vals, dtype=np.float64), indexing="ij")
            med_flat_on = m_on.ravel()
            med_flat_sv = m_sv.ravel()
            g_med = len(med_flat_on)
            med_pat_feats = np.repeat(_pat_feat(0.0)[None, :], g_med, axis=0)
            tf0 = time.perf_counter()
            fw_med = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db,),
                vocab=vocab,
                t_h=_card_t_axis(did),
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
            ll_med, u_med, c_med, q_med, df_med, _ = _score_forward_blocks(fw_med, prepared_blocks)
            g_star_m = int(np.argmax(ll_med))
            u_m = float(u_med[g_star_m])
            c_m = float(c_med[g_star_m])
            gof_ex_m = max(0.0, (u_m + c_m) - GOF_ALLOWANCE_NATS)
            log_marginals[did] = float(_logsumexp(ll_med) - math.log(g_med) - gof_ex_m)
            cand_gof_info[did] = (_chi2_sf_approx(float(q_med[g_star_m]), int(df_med[g_star_m])), u_m, c_m)
            likelihood_s += time.perf_counter() - tl0

        fine_candidates = [
            d for d, _ in sorted(log_marginals.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k_fine]
        ]
    else:
        fine_candidates = list(top_candidates)

    fine_best_did: str | None = None
    fine_best_ll: float = -1e30
    fine_best_fw_and_idx: tuple[str, ForwardOutput, int, float, float, float, float, float] | None = None

    for did in fine_candidates:
        db = system.disease_blocks[did]
        if db.onset_grid_h is None:
            flat_on_d, flat_sv_d, pat_feats_d, g_len_d = flat_on, flat_sv, pat_feats, g_len
        else:
            _on_d, flat_on_d, flat_sv_d, flat_hz_d = _card_grid(did)
            g_len_d = len(flat_on_d)
            pat_feats_d = np.stack(
                [_pat_feat(float(hz)) for hz in flat_hz_d],
                axis=0,
            )
        tf0 = time.perf_counter()
        fw = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db,),
            vocab=vocab,
            t_h=_card_t_axis(did),
            patient_features=pat_feats_d,
            onset_h_per_disease=(flat_on_d,),
            severity_per_disease=(flat_sv_d,),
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
        ll_grid, u_grid, c_grid, q_grid, df_grid, _ = _score_forward_blocks(fw, prepared_blocks)  # (G,)
        g_star = int(np.argmax(ll_grid))
        u_star = float(u_grid[g_star])
        c_star = float(c_grid[g_star])
        gof_p_star = _chi2_sf_approx(float(q_grid[g_star]), int(df_grid[g_star]))
        gof_excess = max(0.0, (u_star + c_star) - GOF_ALLOWANCE_NATS)
        log_marg_raw = float(_logsumexp(ll_grid) - math.log(g_len_d))
        log_marg = log_marg_raw - gof_excess
        log_marginals[did] = float(log_marg)
        cand_gof_info[did] = (gof_p_star, u_star, c_star)
        if log_marg > fine_best_ll:
            fine_best_ll = log_marg
            fine_best_did = did
            fine_best_fw_and_idx = (did, fw, g_star, float(ll_grid[g_star]), log_marg_raw, u_star, c_star, gof_p_star)

        if forecast_targets:
            w = np.exp(ll_grid - float(np.max(ll_grid)))
            w /= max(float(np.sum(w)), 1e-12)
            cand_forecasts_z[did] = _forecast_candidate_z(
                fw=fw,
                db=db,
                readout_heads=system.readout_block.heads,
                prepared=prepared_blocks,
                cont_block_by_id=cont_block_by_id,
                grid_weights=w,
                forecast_targets=forecast_targets,
                vocab=vocab,
            )
        likelihood_s += time.perf_counter() - tl0

    # 仅为胜出的第一名候选生成逐项对数似然分账（几乎零开销，便于全透明审计开放世界拒答）
    top_ledger: dict[str, Any] = {}
    if fine_best_fw_and_idx is not None:
        b_did, b_fw, b_gstar, b_ll_map, b_lm_raw, b_u, b_c, b_gof_p = fine_best_fw_and_idx
        _, _, _, _, _, b_items = _score_forward_blocks(b_fw, prepared_blocks, return_map_ledger_at=b_gstar)
        top_ledger = _summarize_score_ledger(
            top_did=b_did,
            ledger_items=b_items,
            cand_ll_map=b_ll_map,
            cand_ll_marginal_raw=b_lm_raw,
            unk_ll_total=ll_unk,
            u_nats=b_u,
            c_nats=b_c,
            gof_excess=max(0.0, (b_u + b_c) - GOF_ALLOWANCE_NATS),
            gof_p=b_gof_p,
        )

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
    gof_p_top, u_top, c_top = cand_gof_info.get(top_did, (1.0, 0.0, 0.0))

    # 通用开放世界判决（与 AGENTS.md 判决几何一致：log BF >= 2.3 + 绝对拟合检验 p >= 0.02 + 无大块未解释残余）
    if p_unk >= 0.50 or log_bf < 2.30:
        verdict = "expand_list"
    elif top_prob >= 0.90 and p_unk < 0.10 and gof_p_top >= 0.02 and (u_top + c_top) < 8.0:
        verdict = "identified"
    else:
        verdict = "split"

    # 后验加权未来化验预测（未知成分保持从早期末值按生理半衰期平滑回归的中性先验）
    pred_future: dict[tuple[str, float], float] = {}
    if forecast_targets and cand_forecasts_z:
        for iid, day in forecast_targets:
            it = vocab.items.get(iid)
            if it is None or it.kind != "continuous":
                continue
            day_f = float(day)
            z_mix = 0.0
            w_sum = 0.0
            for d in top_candidates:
                fc_d = cand_forecasts_z.get(d)
                if fc_d is not None and (iid, day_f) in fc_d:
                    wd = posterior[d]
                    z_mix += wd * fc_d[(iid, day_f)]
                    w_sum += wd
            base_z = (
                it.transform(float(explicit_baseline_labs[iid]))
                if (explicit_baseline_labs is not None and iid in explicit_baseline_labs)
                else it.healthy_mid_log()
            )
            latest = prepared_blocks.latest_cont_obs.get(iid)
            if latest is not None:
                t_last, z_last = latest
                dt_fc = max(day_f * 24.0 - t_last, 0.0)
                hl_item, _ = get_v7_item_kinetics(it)
                decay_u = 0.5 ** (dt_fc / max(1.5 * hl_item, 24.0))
                z_unk = base_z + decay_u * (z_last - base_z)
            else:
                z_unk = base_z
            z_mix += p_unk * z_unk
            w_sum += p_unk
            if w_sum > 1e-12:
                lo, hi = get_v7_continuous_bounds(it)
                val_pred = float(it.untransform(z_mix / w_sum))
                pred_future[(iid, day)] = float(min(max(val_pred, lo), hi))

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
        gof_p=round(gof_p_top, 4),
        gof_unexplained_nats=round(u_top, 3),
        gof_claimed_nats=round(c_top, 3),
        score_ledger=top_ledger,
    )
