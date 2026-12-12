"""高速前向轨迹生成内核（支持单病、双病叠加、以及治疗生效/未生效分支的批量并行计算）。

若本地已编译 `vesmed_v6_rust`（见 `v6/rust_core/`），自动优先调用 Rust + rayon 多核原生核；
否则使用零 Python 时间步循环的 NumPy BLAS 矩阵核。
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from vocab.vocab import Vocab

from .physiology import (
    BATHTUB_SPECS,
    CHANNEL_INDEX,
    CHANNELS,
    CONSTITUTIONAL_INFLAMMATORY_ITEMS,
    HostModifiers,
    apply_steroid_demargination_to_trajectories,
    compute_action_physiological_effects,
    compute_organ_trajectories,
    compute_systemic_coupled_readouts,
    exact_bathtub_integrate,
)
from .schema import ActionEffect, DiseaseCard, FocalReadout, V6ActionEvent, V6Patient

try:
    import vesmed_v6_rust as _RUST_BACKEND  # type: ignore[import-not-found]
    HAS_RUST_BACKEND = True
except ImportError:
    _RUST_BACKEND = None
    HAS_RUST_BACKEND = False

DEFAULT_DT_H: float = 2.0
SEVERITY_GRID: tuple[float, ...] = (0.55, 0.85, 1.15, 1.55, 2.10)
_ANTIMICROBIAL_ACTION_IDS: frozenset[str] = frozenset((
    "start_antibiotics",
    "start_betalactam_antibiotics",
    "start_atypical_coverage",
    "start_anti_pneumocystis_therapy",
))


@dataclass(frozen=True)
class LatentGridSpec:
    """单个疾病卡在某个病人时间线上的离散隐变量网格（含治疗生效/未生效分支与每个格点的先验权重）。"""

    onset_h: np.ndarray            # (G,)
    severity: np.ndarray           # (G,)
    decay_or_plateau_h: np.ndarray # (G,) persistent/exposure 为 fire_decay_hl_h；self_limited 为 plateau_h
    action_mask: np.ndarray        # (G, A_rel) bool: 第 a 个相关治疗在该格点是否真正起效
    relevant_actions: tuple[V6ActionEvent, ...]
    prior_weights: np.ndarray      # (G,) 归一化先验概率（含 p_effective 与 severity 温和先验）


def _reported_onset_non_exposure_weight(st_cand_h: float, reported_onset_h: float) -> float:
    """患者申告の発症時刻 `reported_onset_h`（発症時期の問診 / Reported symptom onset）に対する非曝露型疾患のソフト想起＋不顕性前駆期カーネル重み：
    亜急性胆道・肝疾患などでは病理学的発症 `st` が自覚症状出現 `reported_onset_h` より `0..72h` 先行し得ることを許容し、
    `0.22 + 0.78 * exp(-0.5 * (delta_log / 0.85)^2)` で滑らかに重み付けする。
    """
    t_ref = max(0.0, reported_onset_h + 6.0)
    dur_rep = max(t_ref - reported_onset_h, 6.0)
    dur_cand = max(t_ref - st_cand_h, 4.0)
    covert_prodrome_h = min(72.0, max(24.0, 0.75 * dur_rep))
    if st_cand_h > reported_onset_h:
        delta_log = math.log((dur_rep + 12.0) / (dur_cand + 12.0))
    elif st_cand_h < (reported_onset_h - covert_prodrome_h):
        delta_log = math.log((dur_cand + 12.0) / (dur_rep + covert_prodrome_h + 12.0))
    else:
        delta_log = 0.0
    return float(0.22 + 0.78 * math.exp(-0.5 * ((delta_log / 0.85) ** 2)))


def _reported_onset_exposure_weight(st_cand_h: float, reported_onset_h: float) -> float:
    """薬剤曝露型疾患（薬物性肝障害 / Drug-induced liver injury 等）における推定発症時刻 `st_cand = exp.start_h + lag_h` と
    自覚症状発症 `reported_onset_h` のソフト整合重み（自覚黄疸出現前の無症候性生化学的先行 `st_cand <= reported_onset_h + 24h` を許容）：
    `0.25 + 0.75 * exp(-0.5 * (delta_log / 0.85)^2)`。
    """
    t_ref = max(0.0, reported_onset_h + 6.0)
    dur_rep = max(t_ref - reported_onset_h, 6.0)
    dur_cand = max(t_ref - st_cand_h, 4.0)
    if st_cand_h > (reported_onset_h + 24.0):
        delta_log = math.log(1.0 + (st_cand_h - (reported_onset_h + 24.0)) / 36.0)
    elif st_cand_h < (reported_onset_h - 120.0):
        delta_log = math.log((dur_cand + 24.0) / (dur_rep + 120.0 + 24.0))
    else:
        delta_log = 0.0
    return float(0.25 + 0.75 * math.exp(-0.5 * ((delta_log / 0.85) ** 2)))


def build_latent_grid(
    card: DiseaseCard,
    patient: V6Patient,
    n_onset: int = 4,
    n_decay: int = 3,
    severities: tuple[float, ...] = SEVERITY_GRID,
) -> LatentGridSpec:
    """构造向量化隐状态网格，自动把病例里发生过的关键治疗展开为【生效 vs 未生效(耐药/引流不通)】分支。"""
    now_h = patient.current_time_h()
    ro_h_raw = getattr(patient, "reported_onset_h", None)
    ro_h: float | None = float(ro_h_raw) if (ro_h_raw is not None and math.isfinite(float(ro_h_raw))) else None
    onset_weights: tuple[float, ...]
    if card.driver_mode == "exposure":
        # 暴露型（如 DILI）潜伏期自适应病人实际给药跨度，防短期给药病例 6/7 格点采样在停药数周后空转，同时完整覆盖跨月长疗程
        lo = min(4.0, max(card.onset_window_h.low, 1.0))
        hi_card = max(card.onset_window_h.high, 720.0)
        if patient.exposures:
            carry = max(card.carryover_h.mid(), 48.0)
            max_span = max(
                (
                    (e.stop_h - e.start_h + carry)
                    if e.stop_h is not None
                    else max(now_h - e.start_h + 48.0, 72.0)
                )
                for e in patient.exposures
            )
            hi = min(hi_card, max(max_span * 0.98, lo * 2.5))
        else:
            hi = hi_card
        lag_list = [math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * i / 6) for i in range(7)]
        if ro_h is not None:
            ref_exp_start = min(exp.start_h for exp in patient.exposures) if patient.exposures else None
            lag_anchor = (ro_h - ref_exp_start) if ref_exp_start is not None else abs(ro_h)
            if lo <= lag_anchor <= hi and all(abs(math.log(max(lag_anchor, 1.0)) - math.log(max(p, 1.0))) >= 0.18 for p in lag_list):
                lag_list.append(float(lag_anchor))
                lag_list.sort()
            onsets = tuple(lag_list)
            onset_weights = tuple(
                _reported_onset_exposure_weight(
                    (ref_exp_start + lg) if ref_exp_start is not None else (-abs(lg)),
                    ro_h,
                )
                for lg in onsets
            )
        else:
            onsets = tuple(lag_list)
            onset_weights = tuple(1.0 for _ in onsets)
    elif n_onset < 4:
        onsets = card.onset_window_h.grid(n_onset, log=False)
        if ro_h is not None:
            onset_weights = tuple(_reported_onset_non_exposure_weight(o_v, ro_h) for o_v in onsets)
        else:
            onset_weights = tuple(1.0 for _ in onsets)
    else:
        # 时间平移对称起病网格（Time-Translation-Invariant Onset Grid）：
        # t=0h（来院时刻）只是人为计时原点；除院前起病格点外，当 now_h > 4h 时自动纳入来院前后与院内急性点火格点，
        # 使初诊尚处无热前驱期、入院后数小时至数日内爆发败血症/危重恶化的病程同样能被毫秒级（< 500ms）精确捕捉。
        pre_pts = list(card.onset_window_h.grid(4, log=False))
        o_list: list[float] = list(pre_pts)
        w_list: list[float] = [1.0 for _ in pre_pts]

        has_anchor_pt = False
        if ro_h is not None:
            win_lo = min(card.onset_window_h.low * 1.5, -720.0)
            win_hi = min(now_h - 1.0, 0.0)
            plausible_card_lo = min(card.onset_window_h.low * 1.65, card.onset_window_h.low - 48.0)
            if ro_h >= max(win_lo, plausible_card_lo) and ro_h <= max(win_hi, 4.0):
                anchor_st = min(max(ro_h, max(win_lo, plausible_card_lo)), win_hi)
                if all(abs(anchor_st - prev_o) >= 3.0 for prev_o in o_list):
                    o_list.append(float(anchor_st))
                    w_list.append(1.0)
                    has_anchor_pt = True

        if now_h > 4.0:
            max_pts = 8 if has_anchor_pt else 7

            def _try_add_onset(cand_h: float, w_cand: float, min_gap_h: float = 2.0) -> None:
                if len(o_list) >= max_pts:
                    return
                if all(abs(cand_h - prev_o) >= min_gap_h for prev_o in o_list):
                    o_list.append(cand_h)
                    w_list.append(w_cand)

            max_ign = now_h - 2.0
            cand_ignitions: list[float] = [-2.0]
            if max_ign >= 2.0:
                cand_ignitions.append(min(5.0, max_ign))
            if max_ign >= 11.0:
                cand_ignitions.append(min(14.0 if now_h <= 36.0 else 22.0, max_ign))
            for c_h in cand_ignitions:
                _try_add_onset(c_h, 0.12)

        if ro_h is not None:
            w_list = [bw * _reported_onset_non_exposure_weight(ov, ro_h) for ov, bw in zip(o_list, w_list)]

        if len(o_list) > 4 or has_anchor_pt:
            paired = sorted(zip(o_list, w_list), key=lambda t: t[0])
            onsets = tuple(p[0] for p in paired)
            onset_weights = tuple(p[1] for p in paired)
        else:
            onsets = tuple(o_list)
            onset_weights = tuple(w_list)

    if card.driver_mode == "self_limited" and card.plateau_h is not None:
        third_axis = card.plateau_h.grid(n_decay, log=True)
    else:
        third_axis = card.fire_decay_hl_h.grid(n_decay, log=True)

    # 找出病人时间线上对该疾病有压制作用、且存在未生效不确定性的前 2 个治疗事件
    rel_events: list[V6ActionEvent] = []
    seen_aids: set[str] = set()
    for act in sorted(patient.actions, key=lambda a: a.t_h):
        if act.t_h > now_h + 1e-9:
            continue
        eff = card.action_effects.get(act.action_id)
        if eff is None or eff.residual_drive >= 0.999:
            continue
        if act.action_id not in seen_aids:
            rel_events.append(act)
            seen_aids.add(act.action_id)

    # 若 exposure 病例在 exposures 里记录了停药 stop_h 但未单独写 stop_suspected_drug action，自动对齐为停药事件分支
    if (
        card.driver_mode == "exposure"
        and "stop_suspected_drug" in card.action_effects
        and "stop_suspected_drug" not in seen_aids
    ):
        stopped_times = [e.stop_h for e in patient.exposures if e.stop_h is not None and e.stop_h <= now_h + 1e-9]
        if stopped_times:
            rel_events.append(V6ActionEvent("stop_suspected_drug", max(stopped_times), "exposure_stop_h"))
            seen_aids.add("stop_suspected_drug")

    # 只对 p_effective < 0.98 的最多 2 项动作做二值分支，其余确定生效，防止网格指数膨胀
    branch_options: list[tuple[tuple[bool, float], ...]] = []
    for act in rel_events[:2]:
        eff = card.action_effects[act.action_id]
        if eff.p_effective < 0.98:
            branch_options.append(((True, eff.p_effective), (False, 1.0 - eff.p_effective)))
        else:
            branch_options.append(((True, 1.0),))
    for _ in rel_events[2:]:
        branch_options.append(((True, 1.0),))

    if not branch_options:
        action_combos: list[tuple[tuple[bool, ...], float]] = [((), 1.0)]
    else:
        action_combos = []
        for prod in itertools.product(*branch_options):
            flags = tuple(p[0] for p in prod)
            prob = 1.0
            for p in prod:
                prob *= p[1]
            action_combos.append((flags, prob))

    if len(action_combos) >= 4 and n_decay >= 3:
        if card.driver_mode == "self_limited" and card.plateau_h is not None:
            third_axis = card.plateau_h.grid(2, log=True)
        else:
            third_axis = card.fire_decay_hl_h.grid(2, log=True)

    # 幅度温和先验：典型住院中等严重度(1.0)权重略高，极端重症(2.1)保留合理尾部但防无故拉满
    sev_priors = [math.exp(-0.5 * ((math.log(s) / 0.65) ** 2)) for s in severities]

    rows_onset: list[float] = []
    rows_sev: list[float] = []
    rows_third: list[float] = []
    rows_mask: list[tuple[bool, ...]] = []
    rows_w: list[float] = []

    for o_val, o_w in zip(onsets, onset_weights):
        for s_val, s_w in zip(severities, sev_priors):
            for d_val in third_axis:
                for flags, a_w in action_combos:
                    rows_onset.append(o_val)
                    rows_sev.append(s_val)
                    rows_third.append(d_val)
                    rows_mask.append(flags)
                    rows_w.append(o_w * s_w * a_w)

    w_arr = np.asarray(rows_w, dtype=np.float64)
    w_arr /= np.sum(w_arr)
    mask_arr = (
        np.asarray(rows_mask, dtype=bool)
        if rel_events
        else np.zeros((len(rows_onset), 0), dtype=bool)
    )
    return LatentGridSpec(
        onset_h=np.asarray(rows_onset, dtype=np.float64),
        severity=np.asarray(rows_sev, dtype=np.float64),
        decay_or_plateau_h=np.asarray(rows_third, dtype=np.float64),
        action_mask=mask_arr,
        relevant_actions=tuple(rel_events),
        prior_weights=w_arr,
    )


def compute_upstream_fire_batch(
    card: DiseaseCard,
    patient: V6Patient,
    grid: LatentGridSpec,
    t_h: np.ndarray,
    extra_actions: tuple[V6ActionEvent, ...] = (),
    extra_actions_effective: bool = True,
) -> np.ndarray:
    """一次性算出所有网格点 G 在时间轴 T 上的上游病灶活性 fire(g, t) ∈ [0, 1]，返回 shape (G, T)。"""
    g_len = len(grid.onset_h)
    t_row = t_h[None, :]  # (1, T)
    raw = np.zeros((g_len, len(t_h)), dtype=np.float64)

    if card.driver_mode == "exposure":
        carry = max(card.carryover_h.mid(), 48.0)
        lag_col = grid.onset_h[:, None]  # (G, 1)
        if patient.exposures:
            for exp in patient.exposures:
                st = exp.start_h + lag_col
                if exp.stop_h is None:
                    triggered = np.ones_like(st, dtype=bool)
                else:
                    # 必须在服药期间或停药后的致敏惯性窗内已触发起病；停药后的消退统一交由下方 stop_suspected_drug 生效/迁延双分支处理！
                    triggered = st <= (exp.stop_h + carry)
                active = triggered & (t_row >= st)
                raw = np.where(active, 1.0, raw)
                for ea in extra_actions:
                    if ea.action_id == "stop_suspected_drug" and extra_actions_effective:
                        raw = np.where(t_row >= (ea.t_h + carry), raw * 0.04, raw)
        else:
            st = -np.abs(lag_col)
            raw = np.where(t_row >= st, 1.0, raw)
    elif card.driver_mode == "self_limited":
        st = grid.onset_h[:, None]
        en = st + grid.decay_or_plateau_h[:, None]
        raw = np.where((t_row >= st) & (t_row < en), 1.0, 0.0)
    else:  # persistent_lesion
        st = grid.onset_h[:, None]
        raw = np.where(t_row >= st, 1.0, 0.0)

    # 施加病例已发生的相关治疗（按 grid.action_mask 区分迅速起效 vs 耐药/停药后迁延迟发恢复分支）
    # 同一抗菌薬薬理コンパートメント内の複数アクションは最小残存駆動 min(residual_drive) を取り、非物理的な二重乗算（抗菌薬単独で機械的ドレナージを偽装する現象）を防ぐ
    # 閉鎖腔貯留液（胸水・傍肺炎性膿胸 / 腎周囲膿瘍 / 腹腔内膿瘍）の薬物動態遅延：
    # ドレナージ未施行の閉鎖腔貯留が存在する場合、感受性抗菌薬（eff_col=True）が血中・実質を殺菌した後も、
    # フィブリン隔壁内の無菌性/残存炎症によりドレナージ施行まで ~10日時定数で緩徐に減衰する残存フロアを生じる
    now_h_fire = patient.current_time_h()
    closed_coll_times = [
        o.t_h
        for o in patient.observations
        if o.t_h <= now_h_fire + 1e-9
        and o.item_id in ("pleural_effusion", "perinephric_collection", "intra_abdominal_abscess_collection")
        and (o.value or 0.0) >= 0.5
    ]
    drain_times = [
        a.t_h
        for a in tuple(patient.actions) + tuple(extra_actions)
        if a.t_h <= now_h_fire + 1e-9 or a in extra_actions
        if a.action_id in (
            "source_control_drainage",
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "urinary_obstruction_relief",
        )
    ]
    has_undrained_closed_space = bool(closed_coll_times) and bool(getattr(card, "pathogen_distribution", None))
    t_first_drain = min(drain_times) if drain_times else 1e12

    carry_exp = max(card.carryover_h.mid(), 48.0) if card.driver_mode == "exposure" else 0.0
    abx_mult = np.ones_like(raw)
    for idx, act in enumerate(grid.relevant_actions):
        eff: ActionEffect = card.action_effects[act.action_id]
        eff_col = grid.action_mask[:, idx : idx + 1]  # (G, 1)
        if act.action_id == "stop_suspected_drug":
            # 停药事件：迅速缓解分支在 t_h + carry 后压至 residual_drive；迁延自持型 DILI 分支在停药后维持 ~16 天惯性平台后再消退
            t_fast = act.t_h + eff.lag_h + carry_exp
            t_slow = t_fast + 384.0
            raw_fast = np.where(t_row >= t_fast, raw * eff.residual_drive, raw)
            raw_slow = np.where(t_row >= t_slow, raw * max(eff.residual_drive, 0.08), raw)
            raw = np.where(eff_col, raw_fast, raw_slow)
        elif act.action_id in _ANTIMICROBIAL_ACTION_IDS:
            if has_undrained_closed_space and eff.residual_drive <= 0.15:
                dt_since_abx = np.maximum(t_row - (act.t_h + eff.lag_h), 0.0)
                if drain_times:
                    # 侵襲的ドレナージ (source_control_drainage 等) を要した閉鎖腔膿胸・膿瘍では、ドレナージ施行時点 (t <= t_first_drain) まで被包化膿瘍腔の残存炎症火勢が持続し、ドレナージ後 (t > t_first_drain) に速やかに消退する
                    pre_drain_res = np.maximum(
                        eff.residual_drive,
                        np.maximum(0.36, 0.55 * np.exp(-dt_since_abx / 168.0)),
                    )
                    eff_res_t = np.where(t_row <= t_first_drain, pre_drain_res, eff.residual_drive)
                else:
                    eff_res_t = np.maximum(eff.residual_drive, 0.50 * np.exp(-dt_since_abx / 168.0))
                mult = np.where(eff_col, eff_res_t, 1.0)
            else:
                mult = np.where(eff_col, eff.residual_drive, 1.0)
            after = t_row >= (act.t_h + eff.lag_h)
            abx_mult = np.where(after, np.minimum(abx_mult, mult), abx_mult)
        else:
            mult = np.where(eff_col, eff.residual_drive, 1.0)
            after = t_row >= (act.t_h + eff.lag_h)
            raw = np.where(after, raw * mult, raw)

    # 施加前向推演假设的新治疗动作（extra_actions）
    for ea in extra_actions:
        eff_opt = card.action_effects.get(ea.action_id)
        if eff_opt is not None:
            res_mult = eff_opt.residual_drive if extra_actions_effective else 1.0
            after = t_row >= (ea.t_h + eff_opt.lag_h)
            if ea.action_id in _ANTIMICROBIAL_ACTION_IDS:
                abx_mult = np.where(after, np.minimum(abx_mult, res_mult), abx_mult)
            else:
                raw = np.where(after, raw * res_mult, raw)

    raw = raw * abx_mult

    # 上升平滑 + 熄火衰减平滑（按离散半衰期分组调用矩阵卷积，零逐格循环）
    dt_h = float(t_h[1] - t_h[0]) if len(t_h) > 1 else DEFAULT_DT_H
    ramp_hl = max(card.ramp_up_h.mid(log=True) * 0.45, 1.0)
    ramped = exact_bathtub_integrate(raw, dt_h=dt_h, half_life_h=ramp_hl, c0=np.zeros(g_len))

    if card.driver_mode == "self_limited":
        decay_hl = card.fire_decay_hl_h.mid(log=True)
        smoothed_decay = exact_bathtub_integrate(ramped, dt_h=dt_h, half_life_h=decay_hl, c0=np.zeros(g_len))
        # 上升期跟 ramped，熄火期跟 smoothed_decay
        fire = np.where(raw > 0.5, ramped, np.maximum(ramped, smoothed_decay))
    else:
        fire = np.empty_like(ramped)
        unique_hls = np.unique(grid.decay_or_plateau_h)
        for hl in unique_hls:
            sel = grid.decay_or_plateau_h == hl
            sub_r = ramped[sel]
            sub_d = exact_bathtub_integrate(sub_r, dt_h=dt_h, half_life_h=float(hl), c0=np.zeros(np.sum(sel)))
            fire[sel] = np.where(raw[sel] > 0.5, sub_r, sub_d)

    return np.clip(fire, 0.0, 1.0)


def _effective_onset_h_col(card: DiseaseCard, patient: V6Patient, grid: LatentGridSpec) -> np.ndarray:
    """计算每个隐网格点 g 对应的有效发病起点时刻 t_onset(g)，返回 shape (G, 1)。"""
    lag_col = grid.onset_h[:, None]
    if card.driver_mode == "exposure":
        if patient.exposures:
            earliest_start = min(exp.start_h for exp in patient.exposures)
            return earliest_start + lag_col
        return -np.abs(lag_col)
    return lag_col


def compute_card_channels_batch(
    card: DiseaseCard,
    patient: V6Patient,
    grid: LatentGridSpec,
    t_h: np.ndarray,
    extra_actions: tuple[V6ActionEvent, ...] = (),
    extra_actions_effective: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """运行疾病卡内部的神经网络权重盒 `mechanism_box`，批量生成 6 条上游生理通道轨迹 (G, 6, T) 与因果病灶活性 (G, T)。"""
    assert card.mechanism_box is not None
    dt_h = float(t_h[1] - t_h[0]) if len(t_h) > 1 else DEFAULT_DT_H
    fire = compute_upstream_fire_batch(
        card,
        patient,
        grid,
        t_h,
        extra_actions=extra_actions,
        extra_actions_effective=extra_actions_effective,
    )  # (G, T)

    g_len = fire.shape[0]
    t_onset_col = _effective_onset_h_col(card, patient, grid)  # (G, 1)
    dt_since_onset = np.maximum(t_h[None, :] - t_onset_col, 0.0)  # (G, T)
    tau_week = np.minimum(dt_since_onset / 168.0, 4.0)
    tau_log_month = np.log1p(dt_since_onset / 168.0)
    untreated_integral = np.clip(
        exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=96.0, c0=np.zeros(g_len)),
        0.0,
        1.0,
    )

    u_channels = card.mechanism_box.evaluate_channels(
        tau_week=tau_week,
        tau_log_month=tau_log_month,
        severity_grid=grid.severity,
        lesion_drive=fire,
        untreated_integral=untreated_integral,
    )  # (G, 6, T)
    return u_channels, fire


def simulate_card_batch(
    card: DiseaseCard,
    patient: V6Patient,
    grid: LatentGridSpec,
    t_h: np.ndarray,
    vocab: Vocab,
    only_items: tuple[str, ...] | None = None,
    extra_actions: tuple[V6ActionEvent, ...] = (),
    extra_actions_effective: bool = True,
    companion_drives: np.ndarray | None = None,
) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """批量生成疾病卡在所有网格点上的：
    1. 临床指标期望轨迹 dict[item_id -> ndarray(G, T)]（经疾病神经网络盒 -> 器官水龙头神经网络盒 -> 锁死半衰期浴缸 + 局灶项）；
    2. 上游病灶活性 fire(G, T)。
    若提供 companion_drives (1, 6, T) 或 (G, 6, T)，在进入器官水龙头前与本病通道相加（多病叠加）。
    """
    dt_h = float(t_h[1] - t_h[0]) if len(t_h) > 1 else DEFAULT_DT_H
    u_channels, fire = compute_card_channels_batch(
        card,
        patient,
        grid,
        t_h,
        extra_actions=extra_actions,
        extra_actions_effective=extra_actions_effective,
    )

    g_len, t_len = fire.shape
    sev_col = grid.severity[:, None]  # (G, 1)

    if companion_drives is not None:
        u_channels = u_channels + companion_drives

    wanted = set(only_items) if only_items is not None else (set(BATHTUB_SPECS.keys()) | set(card.focal_readouts.keys()))
    wanted_bathtubs = tuple(k for k in wanted if k in BATHTUB_SPECS)

    trajectories: dict[str, np.ndarray] = {}
    if wanted_bathtubs:
        trajectories.update(
            compute_organ_trajectories(
                u_channels,
                dt_h=dt_h,
                modifiers=patient.modifiers,
                only_items=wanted_bathtubs,
            )
        )

    now_h = patient.current_time_h()
    act_tuples = tuple((a.action_id, a.t_h) for a in patient.actions if a.t_h <= now_h + 1e-9) + tuple(
        (a.action_id, a.t_h) for a in extra_actions
    )
    act_fx = compute_action_physiological_effects(act_tuples, t_h, dt_h)
    apply_steroid_demargination_to_trajectories(trajectories, act_fx)

    # 非浴缸局灶项（二值体征/影像的概率轨迹，或局部连续项如 serum_sodium / eosinophils）及公共全身血流动力学/サイトカイン/重度肝壊死耦合项
    sys_coupled: dict[str, np.ndarray] | None = None
    if wanted & ({"diastolic_blood_pressure", "shock", "gallbladder_wall_thickening"} | set(CONSTITUTIONAL_INFLAMMATORY_ITEMS)):
        sys_coupled = compute_systemic_coupled_readouts(u_channels, dt_h=dt_h)
    active_sys_items = card.active_systemic_coupled_items()
    max_ch_card = card.mechanism_box.max_channel_drives() if card.mechanism_box is not None else {}
    is_cytokine_card = max(float(max_ch_card.get("il6_push", 0.0)), float(max_ch_card.get("ifna_brake", 0.0))) > 0.25

    t_onset_col = _effective_onset_h_col(card, patient, grid)  # (G, 1)
    t_row = t_h[None, :]  # (1, T)
    inv_drain_times = [
        a.t_h
        for a in patient.actions
        if a.t_h <= now_h + 1e-9
        and a.action_id in (
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "urinary_obstruction_relief",
            "source_control_drainage",
        )
    ]
    t_inv_drain = min(inv_drain_times) if inv_drain_times else None
    for item_id in wanted:
        if item_id in BATHTUB_SPECS:
            continue
        if item_id == "diastolic_blood_pressure" and sys_coupled is not None and (
            "diastolic_blood_pressure" in active_sys_items or "diastolic_blood_pressure" in card.focal_readouts
        ):
            trajectories["diastolic_blood_pressure"] = sys_coupled["diastolic_blood_pressure"]
            continue
        if item_id == "shock" and sys_coupled is not None:
            trajectories["shock"] = np.clip(sys_coupled["shock"], 0.005, 0.96)
            continue
        v_item = vocab.items[item_id]
        fr: FocalReadout | None = card.focal_readouts.get(item_id)
        if v_item.kind == "binary":
            p0 = float(v_item.healthy_prevalence or 0.01)
            if item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS and sys_coupled is not None and is_cytokine_card:
                p_sys = p0 + (1.0 - p0) * sys_coupled[f"{item_id}_excess"]
                trajectories[item_id] = np.clip(p_sys, 0.005, 0.97)
                continue
            if fr is None:
                p_base = np.full((g_len, t_len), p0, dtype=np.float64)
            else:
                is_drained_closed_coll = (
                    t_inv_drain is not None
                    and item_id in ("pleural_effusion", "perinephric_collection", "intra_abdominal_abscess_collection")
                )
                if is_drained_closed_coll:
                    has_ign = np.maximum.accumulate(fire, axis=1) > 0.25
                    local_coll_drive = np.where(has_ign & (t_row <= t_inv_drain + 1e-9), np.maximum(fire, 0.95), fire)
                    f_resp = exact_bathtub_integrate(
                        local_coll_drive, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(g_len)
                    )
                else:
                    f_resp = exact_bathtub_integrate(
                        fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(g_len)
                    )
                if v_item.category == "imaging":
                    # 解剖学的画像浸潤影はドレナージ前マクロファージ緩徐吸収 (192h)、閉鎖腔液体貯留（胸水・膿胸・腎周囲/腹腔内膿瘍）は
                    # ドレナージ施行時刻 t <= t_inv_drain まで隔壁内蓄積・残存 (480h) し、ドレナージ施行後 (t > t_inv_drain) に急速排出 (18h) される
                    pre_drain_hl = 480.0 if is_drained_closed_coll else 192.0
                    decay_slow = 0.5 ** (dt_h / pre_drain_hl)
                    decay_drain = 0.5 ** (dt_h / 18.0)
                    f_env = f_resp.copy()
                    if t_inv_drain is None:
                        for t_i in range(1, t_len):
                            f_env[:, t_i] = np.maximum(f_env[:, t_i], decay_slow * f_env[:, t_i - 1])
                    else:
                        for t_i in range(1, t_len):
                            dec = decay_slow if float(t_h[t_i]) <= t_inv_drain + 1e-9 else decay_drain
                            f_env[:, t_i] = np.maximum(f_env[:, t_i], dec * f_env[:, t_i - 1])
                    f_resp = f_env
                if fr.lag_h > 0:
                    steps = int(round(fr.lag_h / dt_h))
                    if 0 < steps < t_len:
                        f_resp = np.concatenate([np.zeros((g_len, steps)), f_resp[:, : t_len - steps]], axis=-1)
                elif card.driver_mode == "persistent_lesion" and v_item.category in ("imaging", "symptom", "physical", "urinalysis"):
                    # 仅当格点处于来院前后/院内急性点火窗口 (t_onset > -6h) 时，原发机械/解剖病灶（lag_h==0，如尿路結石水腎症）
                    # 可早于全身性発熱点火出现并快速显现；常规院前起病格点 (t_onset <= -6h) 保持原始动力学完全不变
                    is_peri_ign = t_onset_col > -6.0  # (G, 1)
                    if np.any(is_peri_ign):
                        prod_raw = np.where((t_row >= (t_onset_col - 14.0)) & (t_row <= (t_onset_col + 18.0)), 0.92, 0.0)
                        f_prod = exact_bathtub_integrate(prod_raw, dt_h=dt_h, half_life_h=3.0, c0=np.zeros(g_len))
                        f_resp = np.where(is_peri_ign, np.maximum(f_resp, f_prod), f_resp)
                p_base = p0 + (float(fr.p_present) - p0) * np.clip(f_resp, 0.0, 1.0)
            if item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS and sys_coupled is not None:
                p_ex = sys_coupled[f"{item_id}_excess"]
                p_base = 1.0 - (1.0 - np.clip(p_base, 0.0, 0.99)) * (1.0 - p_ex)
                if fr is None and item_id not in active_sys_items:
                    trajectories[item_id] = np.full((g_len, t_len), p0, dtype=np.float64)
                    continue
                trajectories[item_id] = np.clip(p_base, 0.005, 0.97)
                continue
            if item_id == "gallbladder_wall_thickening" and sys_coupled is not None:
                p_react = sys_coupled["gallbladder_wall_thickening_reactive"]
                p_base = 1.0 - (1.0 - np.clip(p_base, 0.0, 0.99)) * (1.0 - p_react)
                if fr is None and "gallbladder_wall_thickening" not in active_sys_items:
                    trajectories[item_id] = np.full((g_len, t_len), p0, dtype=np.float64)
                    continue
            if fr is None and item_id != "gallbladder_wall_thickening":
                trajectories[item_id] = p_base
            else:
                trajectories[item_id] = np.clip(p_base, 0.03, 0.97)
        elif v_item.kind == "continuous":
            h_mid_z = v_item.healthy_mid_log()
            if fr is None or fr.peak_range is None:
                z_traj = np.full((g_len, t_len), h_mid_z, dtype=np.float64)
            else:
                f_resp = exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(g_len))
                peak_mid = fr.peak_range.mid(log=v_item.log_scale)
                peak_z = v_item.transform(peak_mid)
                z_traj = h_mid_z + sev_col * f_resp * (peak_z - h_mid_z)
            if item_id == "serum_amylase" and "serum_amylase_log_delta" in act_fx:
                z_traj = z_traj + act_fx["serum_amylase_log_delta"][None, :]
            elif item_id == "serum_lipase" and "serum_lipase_log_delta" in act_fx:
                z_traj = z_traj + act_fx["serum_lipase_log_delta"][None, :]
            elif item_id == "lymphocyte_fraction" and "lym_frac_delta" in act_fx:
                z_traj = np.clip(z_traj + act_fx["lym_frac_delta"][None, :], 2.0, 95.0)
            elif item_id == "absolute_lymphocyte_count" and "alc_delta" in act_fx:
                z_traj = np.clip(z_traj + act_fx["alc_delta"][None, :], 0.12, 20.0)
            if v_item.log_scale:
                trajectories[item_id] = np.maximum(np.exp(z_traj) - v_item.log_offset, 1e-6)
            else:
                trajectories[item_id] = z_traj

    return trajectories, fire
