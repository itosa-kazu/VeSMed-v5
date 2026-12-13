"""VeSMed V7 纯 NumPy 向量化状态线递推前向内核（含环形延迟缓冲、双病推力相加、打包子块加速）。

核心特性：
1. 格数 D 完全参数化：仅从 manual.state_dim 读取，绝无固定格数假设；
2. 只许往后加格零漂移：所有块通过稀疏 slot 索引读写，末尾追加新格时旧格计算逐比特不变；
3. 两病叠加：各活跃 DiseaseBlock 独立递推自身病灶内态 z_k(t)，稀疏推力 Δu_k(t) 按格编号直接相加进同一个 MechanismBlock；
4. 读数块统一输出 (mu(t), p(t))：所有连续项（全身与局部）统一经过延迟移位、清除半衰期精确指数积分、生理上下限截断，
   并按 p(t) 在受累轨迹 μ(t) 与个人平时基础值 b_base 之间混合；
5. 提供两种机制块执行模式：
   - `use_batched_mech=False`：直观逐子块循环（参考基线，便于验证与换设计前后对比）；
   - `use_batched_mech=True`（默认）：同构子块按形状分组打包为连续 3D 张量并用一次批量 einsum 完成全部子块计算，
     在大规模 D=1,000（~167 个子块）下仍保持毫秒级速度，且与逐子块循环数值逐点一致。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

from v6.physiology import exact_bathtub_integrate
from vocab.vocab import Vocab

from .engine_blocks import (
    DEFAULT_DT_H,
    STATE_CLIP_MAX,
    STATE_CLIP_MIN,
    DiseaseBlock,
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    StateManual,
    TreatmentEvent,
    _apply_activation,
    _sigmoid,
    evaluate_treatments_grid,
    get_v7_continuous_bounds,
)


@dataclass(frozen=True)
class BatchedSubblockGroup:
    """将输入/隐藏/输出形状与激活函数完全相同的机制子块打包，供单步批量 BLAS matmul 加速。"""

    activation: str
    n_blocks: int
    n_read: int
    n_drive: int
    n_phys: int
    read_slots: np.ndarray            # (M, n_read) int64
    read_lag_steps: np.ndarray        # (M, n_read) int64
    drive_slots: np.ndarray           # (M, n_drive) int64
    phys_channels: np.ndarray         # (M, n_phys) int64
    write_slots: np.ndarray           # (M, n_out) int64
    flat_write_slots: np.ndarray      # (M * n_out,) int64
    write_slots_disjoint: bool
    write_contiguous_slice: tuple[int, int] | None
    w1_t: np.ndarray                  # (M, n_in, H) contiguous for BLAS matmul
    b1: np.ndarray                    # (M, H)
    w2_t: np.ndarray                  # (M, H, n_out) contiguous for BLAS matmul
    b2: np.ndarray                    # (M, n_out)
    has_film: bool
    film_h_idx: np.ndarray | None     # (M, K) int64
    film_w_gamma_t: np.ndarray | None # (M, K, H)
    film_w_beta_t: np.ndarray | None  # (M, K, H)
    w1_t32: np.ndarray                # float32 SIMD copy for large-D fast path
    b1_32: np.ndarray
    w2_t32: np.ndarray
    b2_32: np.ndarray
    film_w_gamma_t32: np.ndarray | None
    film_w_beta_t32: np.ndarray | None


@dataclass
class CompiledMechanismBank:
    """机制块打包缓存：同构 1 隐藏层子块走批量 einsum，其余异构子块回退逐块计算，两者数学完全等价。"""

    groups: tuple[BatchedSubblockGroup, ...]
    fallback: tuple[MechanismSubblock, ...]

    @staticmethod
    def compile(subblocks: Sequence[MechanismSubblock], dt_h: float) -> "CompiledMechanismBank":
        buckets: dict[tuple[Any, ...], list[MechanismSubblock]] = {}
        fallback: list[MechanismSubblock] = []

        for sb in subblocks:
            net = sb.net
            if len(net.weights) != 2:
                fallback.append(sb)
                continue
            key = (
                net.activation,
                len(sb.read_slots),
                len(sb.drive_slots),
                len(sb.phys_treatment_channels),
                net.weights[0].shape[0],
                len(sb.write_slots),
                len(net.film_h_indices),
            )
            buckets.setdefault(key, []).append(sb)

        groups: list[BatchedSubblockGroup] = []
        for key, sbs in buckets.items():
            act, n_r, n_d, n_p, _h, _o, n_fh = key
            if len(sbs) < 2:
                fallback.extend(sbs)
                continue
            r_slots = np.asarray([sb.read_slots for sb in sbs], dtype=np.int64).reshape(len(sbs), n_r)
            r_lags = np.asarray(
                [[max(0, int(round(lg / dt_h))) for lg in sb.read_lags_h] for sb in sbs],
                dtype=np.int64,
            ).reshape(len(sbs), n_r)
            d_slots = np.asarray([sb.drive_slots for sb in sbs], dtype=np.int64).reshape(len(sbs), n_d)
            p_chs = np.asarray([sb.phys_treatment_channels for sb in sbs], dtype=np.int64).reshape(len(sbs), n_p)
            w_slots = np.asarray([sb.write_slots for sb in sbs], dtype=np.int64)
            flat_w_slots = np.ascontiguousarray(w_slots.ravel())
            w_disjoint = int(np.unique(flat_w_slots).size) == int(flat_w_slots.size)
            w_contig: tuple[int, int] | None = None
            if w_disjoint and flat_w_slots.size > 0:
                s0_idx = int(flat_w_slots[0])
                if np.array_equal(flat_w_slots, np.arange(s0_idx, s0_idx + flat_w_slots.size, dtype=np.int64)):
                    w_contig = (s0_idx, s0_idx + int(flat_w_slots.size))
            w1_t = np.ascontiguousarray(np.stack([sb.net.weights[0].T for sb in sbs], axis=0))
            b1 = np.ascontiguousarray(np.stack([sb.net.biases[0] for sb in sbs], axis=0))
            w2_t = np.ascontiguousarray(np.stack([sb.net.weights[1].T for sb in sbs], axis=0))
            b2 = np.ascontiguousarray(np.stack([sb.net.biases[1] for sb in sbs], axis=0))
            has_film = n_fh > 0
            fh_idx = np.asarray([sb.net.film_h_indices for sb in sbs], dtype=np.int64) if has_film else None
            fwg_t = np.ascontiguousarray(np.stack([sb.net.film_w_gamma.T for sb in sbs], axis=0)) if has_film else None
            fwb_t = np.ascontiguousarray(np.stack([sb.net.film_w_beta.T for sb in sbs], axis=0)) if has_film else None
            groups.append(
                BatchedSubblockGroup(
                    activation=act,
                    n_blocks=len(sbs),
                    n_read=n_r,
                    n_drive=n_d,
                    n_phys=n_p,
                    read_slots=r_slots,
                    read_lag_steps=r_lags,
                    drive_slots=d_slots,
                    phys_channels=p_chs,
                    write_slots=w_slots,
                    flat_write_slots=flat_w_slots,
                    write_slots_disjoint=w_disjoint,
                    write_contiguous_slice=w_contig,
                    w1_t=w1_t,
                    b1=b1,
                    w2_t=w2_t,
                    b2=b2,
                    has_film=has_film,
                    film_h_idx=fh_idx,
                    film_w_gamma_t=fwg_t,
                    film_w_beta_t=fwb_t,
                    w1_t32=np.ascontiguousarray(w1_t, dtype=np.float32),
                    b1_32=np.ascontiguousarray(b1, dtype=np.float32),
                    w2_t32=np.ascontiguousarray(w2_t, dtype=np.float32),
                    b2_32=np.ascontiguousarray(b2, dtype=np.float32),
                    film_w_gamma_t32=np.ascontiguousarray(fwg_t, dtype=np.float32) if fwg_t is not None else None,
                    film_w_beta_t32=np.ascontiguousarray(fwb_t, dtype=np.float32) if fwb_t is not None else None,
                )
            )
        return CompiledMechanismBank(groups=tuple(groups), fallback=tuple(fallback))


@dataclass
class ForwardOutput:
    """V7 前向轨迹输出：状态线全历史 + 每项读数的期望轨迹 μ(t)、出现概率 p(t) 及混合期望值。"""

    t_h: np.ndarray                             # (T,)
    state_history: np.ndarray                   # (G, D, T)
    s0: np.ndarray                              # (G, D)
    h: np.ndarray                               # (G, h_dim)
    lesion_states: dict[str, np.ndarray]        # disease_id -> (G, 2, T)
    readout_mu: dict[str, np.ndarray]           # continuous item_id -> (G, T) 受累期望轨迹（原单位，已延迟/积分/截断）
    readout_p: dict[str, np.ndarray]            # continuous & binary item_id -> (G, T) 出现/受累概率
    readout_expected: dict[str, np.ndarray]     # continuous item_id -> (G, T) 按 p 在 μ 与个人基础值之间混合的期望预测（原单位）
    personal_baselines: dict[str, np.ndarray]   # continuous item_id -> (G,) 个人平时基础值（原单位）


def _shift_lag_2d(arr: np.ndarray, lag_h: float, dt_h: float, pad_val: np.ndarray | float) -> np.ndarray:
    if lag_h <= 0.0:
        return arr
    steps = int(round(lag_h / dt_h))
    t_len = arr.shape[-1]
    if steps <= 0:
        return arr
    if steps >= t_len:
        if isinstance(pad_val, np.ndarray):
            return np.broadcast_to(pad_val[:, None], arr.shape).copy()
        return np.full_like(arr, float(pad_val))
    if isinstance(pad_val, np.ndarray):
        pad = np.broadcast_to(pad_val[:, None], (arr.shape[0], steps))
    else:
        pad = np.full((arr.shape[0], steps), float(pad_val), dtype=arr.dtype)
    return np.concatenate([pad, arr[:, : t_len - steps]], axis=-1)


def forward_simulate(
    *,
    manual: StateManual,
    patient_block: PatientBlock,
    mechanism_block: MechanismBlock,
    readout_block: ReadoutBlock,
    diseases: Sequence[DiseaseBlock],
    vocab: Vocab,
    t_h: np.ndarray,
    patient_features: np.ndarray,                      # (G, n_pat_in)
    onset_h_per_disease: Sequence[np.ndarray],         # 每个病 (G,)
    severity_per_disease: Sequence[np.ndarray],        # 每个病 (G,)
    treatments: Sequence[TreatmentEvent] = (),
    explicit_baseline_labs: Mapping[str, float] | None = None,
    only_readout_items: Sequence[str] | None = None,
    enable_feedback: bool = True,
    use_batched_mech: bool = True,
    compiled_mech: CompiledMechanismBank | None = None,
    mech_dtype: str = "float64",
) -> ForwardOutput:
    """运行统一状态线递推前向模拟（支持单病、多病推力相加、0 病健康零点与全延迟缓冲）。"""
    t_h = np.asarray(t_h, dtype=np.float64)
    t_len = len(t_h)
    dt_h = float(t_h[1] - t_h[0]) if t_len > 1 else manual.dt_h
    g_len = int(patient_features.shape[0])
    d_dim = manual.state_dim
    n_dis = len(diseases)
    if len(onset_h_per_disease) != n_dis or len(severity_per_disease) != n_dis:
        raise ValueError("onset_h_per_disease and severity_per_disease must match len(diseases)")

    # 1. 病人块：计算稳态初值 s0 (G, D)、宿主调制向量 h (G, h_dim) 及个人基础化验偏移
    s0, h, base_z_shifts = patient_block.evaluate(patient_features, state_dim=d_dim)

    # 2. 治疗时间波形预求值（病因 / 生理 / 读数三路）
    etio_ch = max((max(db.etio_treatment_channels) + 1 for db in diseases), default=2)
    active_sbs = mechanism_block.active_subblocks(enable_feedback=enable_feedback)
    phys_ch = max(
        (max(sb.phys_treatment_channels) + 1 for sb in active_sbs if sb.phys_treatment_channels),
        default=2,
    )
    read_ch = max(
        (max(rh.readout_treatment_channels) + 1 for rh in readout_block.heads.values() if rh.readout_treatment_channels),
        default=2,
    )
    a_etio_all = evaluate_treatments_grid(treatments, t_h, target="etio", n_channels=etio_ch)      # (C_e, T)
    a_phys_all = evaluate_treatments_grid(treatments, t_h, target="phys", n_channels=phys_ch)      # (C_p, T)
    a_read_all = evaluate_treatments_grid(treatments, t_h, target="readout", n_channels=read_ch)   # (C_r, T)

    # 3. 机制衰减因子与延迟环形缓冲初始化（采用 (L, D, G) 布局使子块批量 gather 与 (M, G, I) BLAS matmul 零拷贝对齐）
    tau_arr = manual.tau_array()                                # (D,)
    decay_s = np.exp(-dt_h / tau_arr)[None, :]                  # (1, D)
    one_minus_decay_s = 1.0 - decay_s                           # (1, D)

    max_lag_steps = max(1, int(round(manual.max_lag_h / dt_h))) + 1
    ring_buf_ldg = np.broadcast_to(s0.T[None, :, :], (max_lag_steps, d_dim, g_len)).copy()  # (L, D, G)
    s_cur = s0.copy()                                           # (G, D)
    state_hist = np.empty((g_len, d_dim, t_len), dtype=np.float64)

    # 4. 病灶内态初始化
    z_cur = [np.zeros((g_len, 2), dtype=np.float64) for _ in range(n_dis)]
    z_hist = [np.empty((g_len, 2, t_len), dtype=np.float64) for _ in range(n_dis)]
    z_decays = [
        (math.exp(-dt_h / max(db.tau_z_h[0], 1e-3)), math.exp(-dt_h / max(db.tau_z_h[1], 1e-3)))
        for db in diseases
    ]
    z_decay_vecs = [np.asarray([d0, d1], dtype=np.float64)[None, :] for d0, d1 in z_decays]

    # 预编译打包机制子块，并在时间循环外预计算与时间无关的 FiLM (gamma, beta_eff) 及输入缓冲
    bank: CompiledMechanismBank | None = None
    group_film_cache: list[tuple[np.ndarray, np.ndarray] | None] = []
    group_x_bufs: list[np.ndarray] = []
    use_f32 = (mech_dtype == "float32")
    m_dtype = np.float32 if use_f32 else np.float64
    if use_batched_mech:
        bank = compiled_mech if compiled_mech is not None else CompiledMechanismBank.compile(active_sbs, dt_h)
        for grp in bank.groups:
            n_in_grp = grp.n_read + grp.n_drive + grp.n_phys
            group_x_bufs.append(np.empty((grp.n_blocks, g_len, n_in_grp), dtype=m_dtype))
            if grp.has_film and grp.film_h_idx is not None and grp.film_w_gamma_t is not None and grp.film_w_beta_t is not None:
                # h: (G, h_dim) -> h_mgk: (M, G, K); 将 b1 折叠进 beta_eff 省去每步一次大数组加法
                h_mgk = np.ascontiguousarray(h[:, grp.film_h_idx].swapaxes(0, 1), dtype=m_dtype)
                wg = grp.film_w_gamma_t32 if use_f32 else grp.film_w_gamma_t
                wb = grp.film_w_beta_t32 if use_f32 else grp.film_w_beta_t
                b1_use = grp.b1_32 if use_f32 else grp.b1
                gamma_mgh = np.asarray(1.0, dtype=m_dtype) + (h_mgk @ wg)              # (M, G, H)
                beta_eff_mgh = gamma_mgh * b1_use[:, None, :] + (h_mgk @ wb)
                group_film_cache.append((gamma_mgh, beta_eff_mgh))
            else:
                group_film_cache.append(None)

    # 5. 逐步时间递推（步长 dt_h = 2.0h）
    du_total = np.zeros((g_len, d_dim), dtype=np.float64)
    mech_target = np.zeros((g_len, d_dim), dtype=np.float64)
    g_arange = np.arange(g_len, dtype=np.int64)

    for step_i in range(t_len):
        t_now = float(t_h[step_i])
        ring_pos = step_i % max_lag_steps
        ring_buf_ldg[ring_pos, :, :] = s_cur.T
        state_hist[:, :, step_i] = s_cur

        # 5a. 所有活跃病块各自更新 z_k(t) 并将稀疏推力 Δu_k(t) 相加进 du_total
        du_total.fill(0.0)
        for k, db in enumerate(diseases):
            z_hist[k][:, :, step_i] = z_cur[k]
            onset_k = onset_h_per_disease[k]
            sev_k = severity_per_disease[k]
            dt_on = t_now - onset_k
            active_mask = dt_on >= -1e-9  # (G,)
            if not np.any(active_mask):
                continue

            tau_log = np.log1p(np.maximum(dt_on, 0.0) / 24.0)
            c0, c1 = db.etio_treatment_channels
            a0 = np.full(g_len, a_etio_all[c0, step_i], dtype=np.float64)
            a1 = np.full(g_len, a_etio_all[c1, step_i], dtype=np.float64)

            cols = [z_cur[k][:, 0], z_cur[k][:, 1], sev_k, tau_log, a0, a1]
            if db.read_global_slots:
                s_glob = s_cur[:, list(db.read_global_slots)]
                for gj in range(s_glob.shape[1]):
                    cols.append(s_glob[:, gj])
            x_dis = np.stack(cols, axis=-1)  # (G, <=8)
            out_dis = db.core_net.forward(x_dis, h)  # (G, 2 + len(write_drive_slots))

            # 起病前因果门控恒为 0
            mask_col = active_mask.astype(np.float64)[:, None]
            z_target = np.clip(out_dis[:, :2], 0.0, 4.0) * mask_col
            z_dec = z_decay_vecs[k]
            z_cur[k] = np.where(mask_col > 0.5, z_dec * z_cur[k] + (1.0 - z_dec) * z_target, 0.0)

            du_k = out_dis[:, 2:] * mask_col  # (G, len(write_drive_slots))
            if db.write_drive_slots:
                du_total[:, list(db.write_drive_slots)] += du_k

        # 5b. 机制块更新状态线（先算出 target = sum_m P_m^T SubMLP_m(...)）
        mech_target.fill(0.0)
        if bank is not None:
            du_dg = du_total.T  # (D, G) 零拷贝视图
            for g_idx, grp in enumerate(bank.groups):
                x_mgi = group_x_bufs[g_idx]
                col_off = 0
                if grp.n_read > 0:
                    lag_pos = (step_i - grp.read_lag_steps) % max_lag_steps  # (M, n_read)
                    # 从 (L, D, G) 环形缓冲批量 gather -> (M, n_read, G) -> 写入预分配 (M, G, n_in)
                    x_mgi[:, :, col_off : col_off + grp.n_read] = ring_buf_ldg[lag_pos, grp.read_slots].swapaxes(1, 2)
                    col_off += grp.n_read
                if grp.n_drive > 0:
                    x_mgi[:, :, col_off : col_off + grp.n_drive] = du_dg[grp.drive_slots].swapaxes(1, 2)
                    col_off += grp.n_drive
                if grp.n_phys > 0:
                    p_vec = a_phys_all[grp.phys_channels, step_i]  # (M, n_phys)
                    x_mgi[:, :, col_off : col_off + grp.n_phys] = p_vec[:, None, :]

                w1_use = grp.w1_t32 if use_f32 else grp.w1_t
                w2_use = grp.w2_t32 if use_f32 else grp.w2_t
                b1_use = grp.b1_32 if use_f32 else grp.b1
                b2_use = grp.b2_32 if use_f32 else grp.b2

                a1 = x_mgi @ w1_use  # (M, G, H)
                film_pair = group_film_cache[g_idx]
                if film_pair is not None:
                    a1 *= film_pair[0]
                    a1 += film_pair[1]
                else:
                    a1 += b1_use[:, None, :]
                if grp.activation == "tanh":
                    np.tanh(a1, out=a1)
                    h1 = a1
                elif grp.activation == "relu":
                    np.maximum(a1, np.asarray(0.0, dtype=m_dtype), out=a1)
                    h1 = a1
                else:
                    h1 = _apply_activation(a1, grp.activation)
                out_mgo = h1 @ w2_use  # (M, G, n_out)
                out_mgo += b2_use[:, None, :]
                flat_out = out_mgo.swapaxes(0, 1).reshape(g_len, -1)  # (G, M * n_out)
                # 稀疏写回状态线：若同组写格互不重叠则直写（O(1) 切片或直接向量加），有重叠才回退 np.add.at
                if grp.write_contiguous_slice is not None:
                    ws, we = grp.write_contiguous_slice
                    mech_target[:, ws:we] += flat_out
                elif grp.write_slots_disjoint:
                    mech_target[:, grp.flat_write_slots] += flat_out
                else:
                    np.add.at(mech_target, (g_arange[:, None], grp.flat_write_slots[None, :]), flat_out)

            fallback_sbs = bank.fallback
        else:
            fallback_sbs = active_sbs

        for sb in fallback_sbs:
            cols_sb: list[np.ndarray] = []
            for r_slot, r_lag in zip(sb.read_slots, sb.read_lags_h):
                l_steps = max(0, int(round(r_lag / dt_h)))
                l_pos = (step_i - l_steps) % max_lag_steps
                cols_sb.append(ring_buf_ldg[l_pos, r_slot, :])
            for d_slot in sb.drive_slots:
                cols_sb.append(du_total[:, d_slot])
            for p_ch in sb.phys_treatment_channels:
                cols_sb.append(np.full(g_len, a_phys_all[p_ch, step_i], dtype=np.float64))
            x_sb = np.stack(cols_sb, axis=-1)  # (G, <=8)
            out_sb = sb.net.forward(x_sb, h)   # (G, len(write_slots))
            mech_target[:, list(sb.write_slots)] += out_sb

        s_cur = np.clip(decay_s * s_cur + one_minus_decay_s * mech_target, STATE_CLIP_MIN, STATE_CLIP_MAX)

    # 6. 读数块（一次性对全部时间步向量化求值 + 延迟 + 清除半衰期积分 + 生理上下限截断 + μ/p 混合）
    wanted_set = set(only_readout_items) if only_readout_items is not None else (
        set(readout_block.heads.keys()) | {iid for db in diseases for iid in db.focal_heads}
    )

    readout_mu: dict[str, np.ndarray] = {}
    readout_p: dict[str, np.ndarray] = {}
    readout_expected: dict[str, np.ndarray] = {}
    personal_baselines: dict[str, np.ndarray] = {}

    for iid in sorted(wanted_set):
        v_item = vocab.items.get(iid)
        if v_item is None:
            continue

        rh = readout_block.heads.get(iid)
        if v_item.kind == "continuous":
            # 个人平时基础值（优先用病例显式 baseline_labs，否则词表健康中位数 + 病人块偏移）
            if explicit_baseline_labs is not None and iid in explicit_baseline_labs:
                base_val = float(explicit_baseline_labs[iid])
                base_z = np.full(g_len, v_item.transform(base_val), dtype=np.float64)
            else:
                h_mid_z = v_item.healthy_mid_log()
                shift = base_z_shifts.get(iid)
                base_z = (h_mid_z + shift) if shift is not None else np.full(g_len, h_mid_z, dtype=np.float64)

            lo, hi = get_v7_continuous_bounds(v_item)
            if v_item.log_scale:
                base_orig = np.clip(np.exp(base_z) - v_item.log_offset, lo, hi)
                base_z = np.log(np.maximum(base_orig + v_item.log_offset, 1e-9))
            else:
                base_orig = np.clip(base_z, lo, hi)
                base_z = base_orig.copy()
            personal_baselines[iid] = base_orig

            if rh is not None:
                # 构造 (G, T, n_in) 批量过 ReadoutHead MLP
                feats: list[np.ndarray] = []
                for r_slot, r_lag in zip(rh.read_slots, rh.read_lags_h):
                    s_tr = state_hist[:, r_slot, :]  # (G, T)
                    s_tr = _shift_lag_2d(s_tr, r_lag, dt_h, s0[:, r_slot])
                    feats.append(s_tr)
                for r_ch in rh.readout_treatment_channels:
                    feats.append(np.broadcast_to(a_read_all[r_ch][None, :], (g_len, t_len)))
                x_rh = np.stack(feats, axis=-1)  # (G, T, n_in)
                h_exp = np.broadcast_to(h[:, None, :], (g_len, t_len, h.shape[-1]))
                out_rh = rh.net.forward(x_rh, h_exp)  # (G, T, 2)
                delta_z_raw = out_rh[:, :, 0]
                p_sys_raw = np.clip(_sigmoid(out_rh[:, :, 1]), 0.02, 0.99)
                # 强制延迟生效；p_sys 沿用同延迟与慢包络记忆，避免治疗撤除刺激瞬间把浴缸惯性抹平
                delta_z_lagged = _shift_lag_2d(delta_z_raw, rh.lag_h, dt_h, 0.0)
                hl_sys = max(rh.half_life_h, 2.0)
                p_init = p_sys_raw[:, 0]
                p_lagged = _shift_lag_2d(p_sys_raw, rh.lag_h, dt_h, p_init)
                p_mem = exact_bathtub_integrate(
                    p_lagged, dt_h=dt_h, half_life_h=max(4.0 * hl_sys, 96.0), c0=p_init
                )
                p_sys = np.clip(np.maximum(p_lagged, p_mem), 0.02, 0.99)
            else:
                delta_z_lagged = np.zeros((g_len, t_len), dtype=np.float64)
                p_sys = np.full((g_len, t_len), 0.02, dtype=np.float64)
                hl_sys = 24.0

            # 叠加任何活跃病块的局部连续输出头（同样强制延迟 + 质量守恒浴缸积分）
            p_total = p_sys
            linear_focal_int = np.zeros((g_len, t_len), dtype=np.float64)
            log_focal_dz = np.zeros((g_len, t_len), dtype=np.float64)
            for k, db in enumerate(diseases):
                fh = db.focal_heads.get(iid)
                if fh is None or fh.kind != "continuous":
                    continue
                onset_k = onset_h_per_disease[k][:, None]
                sev_k = np.broadcast_to(severity_per_disease[k][:, None], (g_len, t_len))
                dt_on = t_h[None, :] - onset_k
                mask_f = (dt_on >= -1e-9).astype(np.float64)
                tau_log = np.log1p(np.maximum(dt_on, 0.0) / 24.0)
                x_fh = np.stack([z_hist[k][:, 0, :], z_hist[k][:, 1, :], sev_k, tau_log], axis=-1)
                h_exp = np.broadcast_to(h[:, None, :], (g_len, t_len, h.shape[-1]))
                out_fh = fh.net.forward(x_fh, h_exp)
                dz_f = _shift_lag_2d(out_fh[:, :, 0] * mask_f, fh.lag_h, dt_h, 0.0)
                hl_f = max(fh.half_life_h, 2.0)
                if v_item.log_scale:
                    log_focal_dz = log_focal_dz + dz_f
                    if rh is None:
                        hl_sys = hl_f
                else:
                    linear_focal_int = linear_focal_int + exact_bathtub_integrate(
                        dz_f, dt_h=dt_h, half_life_h=hl_f, c0=np.zeros(g_len)
                    )
                p_f_raw = np.clip(_sigmoid(out_fh[:, :, 1]) * mask_f, 0.0, 0.98)
                p_f_lag = _shift_lag_2d(p_f_raw, fh.lag_h, dt_h, 0.0)
                p_f_mem = exact_bathtub_integrate(
                    p_f_lag, dt_h=dt_h, half_life_h=max(4.0 * hl_f, 96.0), c0=np.zeros(g_len)
                )
                p_f = np.clip(np.maximum(p_f_lag, p_f_mem), 0.0, 0.98)
                p_total = np.clip(1.0 - (1.0 - p_total) * (1.0 - p_f), 0.02, 0.99)

            if v_item.log_scale:
                # 物理质量守恒浴缸：对数尺度血浆指标（CRP/PCT/AST/ALT/Bil/ALP/GGT/CK 等）
                # 必须在原单位浓度空间做一阶指数积分，才能忠实呈现 4-6h 起升、36-50h 达峰及精确 t_1/2 清除动力学。
                z_target = base_z[:, None] + delta_z_lagged + log_focal_dz
                c_target = np.clip(np.exp(np.clip(z_target, -20.0, 20.0)) - v_item.log_offset, lo, hi)
                mu_orig = np.clip(
                    exact_bathtub_integrate(c_target, dt_h=dt_h, half_life_h=hl_sys, c0=base_orig),
                    lo,
                    hi,
                )
                z_mu_clipped = np.log(np.maximum(mu_orig + v_item.log_offset, 1e-9))
                z_exp = p_total * z_mu_clipped + (1.0 - p_total) * base_z[:, None]
                exp_orig = np.clip(np.exp(np.clip(z_exp, -20.0, 20.0)) - v_item.log_offset, lo, hi)
            else:
                delta_z_int = exact_bathtub_integrate(
                    delta_z_lagged, dt_h=dt_h, half_life_h=hl_sys, c0=np.zeros(g_len)
                ) + linear_focal_int
                mu_orig = np.clip(base_orig[:, None] + delta_z_int, lo, hi)
                exp_orig = np.clip(p_total * mu_orig + (1.0 - p_total) * base_orig[:, None], lo, hi)

            readout_mu[iid] = mu_orig
            readout_p[iid] = p_total
            readout_expected[iid] = exp_orig

        elif v_item.kind == "binary":
            p0 = min(max(float(v_item.healthy_prevalence or 0.01), 0.005), 0.50)
            if rh is not None:
                feats_b: list[np.ndarray] = []
                for r_slot, r_lag in zip(rh.read_slots, rh.read_lags_h):
                    s_tr = _shift_lag_2d(state_hist[:, r_slot, :], r_lag, dt_h, s0[:, r_slot])
                    feats_b.append(s_tr)
                for r_ch in rh.readout_treatment_channels:
                    feats_b.append(np.broadcast_to(a_read_all[r_ch][None, :], (g_len, t_len)))
                x_rh = np.stack(feats_b, axis=-1)
                h_exp = np.broadcast_to(h[:, None, :], (g_len, t_len, h.shape[-1]))
                raw_logit = rh.net.forward(x_rh, h_exp)[:, :, 0]
                raw_p = _shift_lag_2d(_sigmoid(raw_logit), rh.lag_h, dt_h, p0)
                p_cur = np.clip(raw_p, 0.005, 0.98)
            else:
                p_cur = np.full((g_len, t_len), p0, dtype=np.float64)

            for k, db in enumerate(diseases):
                fh = db.focal_heads.get(iid)
                if fh is None or fh.kind != "binary":
                    continue
                onset_k = onset_h_per_disease[k][:, None]
                sev_k = np.broadcast_to(severity_per_disease[k][:, None], (g_len, t_len))
                dt_on = t_h[None, :] - onset_k
                mask_f = (dt_on >= -1e-9).astype(np.float64)
                tau_log = np.log1p(np.maximum(dt_on, 0.0) / 24.0)
                x_fh = np.stack([z_hist[k][:, 0, :], z_hist[k][:, 1, :], sev_k, tau_log], axis=-1)
                h_exp = np.broadcast_to(h[:, None, :], (g_len, t_len, h.shape[-1]))
                p_f_raw = _sigmoid(fh.net.forward(x_fh, h_exp)[:, :, 0]) * mask_f
                p_f = _shift_lag_2d(p_f_raw, fh.lag_h, dt_h, 0.0)
                p_cur = np.clip(1.0 - (1.0 - p_cur) * (1.0 - p_f), 0.005, 0.98)

            readout_p[iid] = p_cur

    return ForwardOutput(
        t_h=t_h,
        state_history=state_hist,
        s0=s0,
        h=h,
        lesion_states={db.disease_id: z_hist[k] for k, db in enumerate(diseases)},
        readout_mu=readout_mu,
        readout_p=readout_p,
        readout_expected=readout_expected,
        personal_baselines=personal_baselines,
    )
