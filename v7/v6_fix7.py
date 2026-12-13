"""V6 第七节两处毛病的非侵入式修复变体（零修改冻结的 v6/ 目录）。

严格只修第七节列明的两处毛病，其余全部逻辑直接委托冻结原版 v6，保证在不涉及延迟、不出界的卡和项上逐比特一致：
1. 连续类局部项的延迟 `fr.lag_h` 生效：
   - 对应 `v6/fast_kernel.py:640-643`（`simulate_card_batch`）
   - 对应 `v6/inference.py:1192-1208`（`_focal_continuous_z_shift`）
   延迟移位公式与原版二值项 (`v6/fast_kernel.py:604-607`, `v6/inference.py:1185-1188`) 完全一致。
2. 非对数刻度的连续局灶项按生理上下限截断：
   - 对应 `v6/fast_kernel.py:654-655`（`simulate_card_batch` 中 `not v_item.log_scale` 分支）
   上下限来源见 `NON_LOG_CONTINUOUS_BOUNDS` 及 `get_non_log_continuous_bounds()`。

接入方式：
- 通过上下文管理器 `v6_fix7_context()` 在作用域内临时替换 `v6.fast_kernel.simulate_card_batch`、
  `v6.inference.simulate_card_batch` 与 `v6.inference._focal_continuous_z_shift`，退出时无条件恢复原引用；
- 提供独立入口 `simulate_card_batch_fix7(...)`、`infer_posterior_fix7(...)` 与 `compute_fix7_fingerprint()`。
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from v6 import fast_kernel as _v6_fk
from v6 import inference as _v6_inf
from v6.fast_kernel import DEFAULT_DT_H, LatentGridSpec
from v6.inference import PosteriorSummary
from v6.physiology import (
    BATHTUB_SPECS,
    compute_action_physiological_effects,
    exact_bathtub_integrate,
)
from v6.schema import DiseaseCard, FocalReadout, V6ActionEvent, V6Patient
from vocab.vocab import Item, Vocab

from .freeze_v6 import DEFAULT_MANIFEST_PATH

_ORIG_SIMULATE_CARD_BATCH = _v6_fk.simulate_card_batch
_ORIG_FOCAL_CONTINUOUS_Z_SHIFT = _v6_inf._focal_continuous_z_shift

# ---------------------------------------------------------------------------
# 非对数刻度连续项的生理极限截断表（min_val, max_val）
# 来源说明：
#   (A) 沿用现版 v6 代码中已有截断常数的 3 项：
#       - diastolic_blood_pressure: (30.0, 120.0)   <- v6/physiology.py:394
#       - lymphocyte_fraction:      (2.0, 95.0)     <- v6/fast_kernel.py:649
#       - absolute_lymphocyte_count:(0.12, 20.0)    <- v6/fast_kernel.py:651
#   (B) 词表 vocab/core_vocab.json 当前仅含 healthy_range / lln / uln / unit，无生理极限字段，
#       且冻结阶段不改词表；以下为其全部非浴缸、非对数连续项另定的宽生理极限（覆盖 10 张卡
#       全部 25 个非对数局灶连续项 + 词表其余 33 个非对数连续项），保证宽于临床真实极端值、
#       同时挡住负数计数/负数血钠/超 100% 百分比/GCS 跌破 3 分等物理不可能值。
# ---------------------------------------------------------------------------

V6_EXISTING_NON_LOG_BOUNDS: dict[str, tuple[float, float]] = {
    "diastolic_blood_pressure": (30.0, 120.0),    # v6/physiology.py:394
    "lymphocyte_fraction": (2.0, 95.0),           # v6/fast_kernel.py:649
    "absolute_lymphocyte_count": (0.12, 20.0),    # v6/fast_kernel.py:651
}

ADDED_NON_LOG_CONTINUOUS_BOUNDS: dict[str, tuple[float, float]] = {
    # 10 张卡 focal_readouts 中出现的非对数连续项（除上述 3 项外共 22 项）
    "absolute_eosinophil_count": (0.0, 30.0),                 # 10^9/L，非负计数
    "activated_partial_thromboplastin_time": (15.0, 200.0),   # seconds
    "anion_gap": (0.0, 45.0),                                 # mmol/L
    "arterial_paco2": (10.0, 120.0),                          # mmHg
    "arterial_ph": (6.70, 7.80),                              # pH
    "atypical_lymphocyte_fraction": (0.0, 100.0),             # percent
    "band_neutrophil_fraction": (0.0, 100.0),                 # percent
    "base_excess": (-30.0, 30.0),                             # mmol/L
    "eosinophil_fraction": (0.0, 100.0),                      # percent
    "erythrocyte_sedimentation_rate": (0.0, 150.0),           # mm/hr
    "glasgow_coma_scale": (3.0, 15.0),                        # points (GCS 生理定义 [3, 15])
    "prothrombin_time_seconds": (8.0, 120.0),                 # seconds
    "serum_ammonia": (5.0, 500.0),                            # umol/L
    "serum_bicarbonate": (4.0, 55.0),                         # mmol/L
    "serum_chloride": (65.0, 145.0),                          # mmol/L
    "serum_fibrinogen": (30.0, 1500.0),                       # mg/dL
    "serum_haptoglobin": (0.0, 600.0),                        # mg/dL
    "serum_phosphate": (0.3, 15.0),                           # mg/dL
    "serum_sodium": (100.0, 180.0),                           # mmol/L
    "urine_output": (0.0, 10.0),                              # mL/kg/hr
    "urine_protein_dipstick": (0.0, 4.0),                     # grade_0_4 (试纸分级 [0, 4])
    "urine_rbc_per_hpf": (0.0, 500.0),                        # RBC/HPF
    "urine_wbc_per_hpf": (0.0, 500.0),                        # WBC/HPF
    # 词表中其余非浴缸、非对数连续项（33 项，供未来新卡或未声称项兜底一致）
    "anti_dsdna_antibody_titer": (0.0, 10000.0),              # IU/mL
    "basophil_fraction": (0.0, 100.0),                        # percent
    "cd4_t_cell_count": (0.0, 3000.0),                        # cells/uL
    "complement_c3": (5.0, 300.0),                            # mg/dL
    "complement_c4": (1.0, 100.0),                            # mg/dL
    "csf_glucose": (0.0, 300.0),                              # mg/dL
    "csf_lymphocyte_fraction": (0.0, 100.0),                  # percent
    "csf_neutrophil_fraction": (0.0, 100.0),                  # percent
    "csf_opening_pressure": (0.0, 80.0),                      # cmH2O
    "csf_protein": (5.0, 1500.0),                             # mg/dL
    "csf_red_blood_cell_count": (0.0, 500000.0),              # cells/uL
    "free_thyroxine": (0.05, 15.0),                           # ng/dL
    "hematocrit": (10.0, 75.0),                               # percent
    "hemoglobin": (3.0, 24.0),                                # g/dL
    "hemoglobin_a1c": (3.0, 20.0),                            # percent
    "left_ventricular_ejection_fraction": (5.0, 85.0),        # percent
    "mean_corpuscular_volume": (50.0, 140.0),                 # fL
    "monocyte_fraction": (0.0, 100.0),                        # percent
    "peripheral_blood_blast_fraction": (0.0, 100.0),          # percent_leukocytes
    "reticulocyte_count": (0.0, 1000.0),                      # 10^9/L
    "reticulocyte_percentage": (0.0, 40.0),                   # percent
    "rheumatoid_factor_titer": (0.0, 5000.0),                 # IU/mL
    "schistocyte_fraction": (0.0, 100.0),                     # percent_red_cells
    "serum_calcium": (4.0, 18.0),                             # mg/dL
    "serum_glucose": (15.0, 1500.0),                          # mg/dL
    "serum_magnesium": (0.3, 10.0),                           # mg/dL
    "serum_osmolality": (200.0, 420.0),                       # mOsm/kg
    "serum_potassium": (1.5, 10.0),                           # mmol/L
    "serum_total_protein": (2.0, 15.0),                       # g/dL
    "serum_uric_acid": (0.5, 25.0),                           # mg/dL
    "synovial_fluid_neutrophil_fraction": (0.0, 100.0),       # percent
    "thyroid_stimulating_hormone": (0.0, 200.0),              # mIU/L
}

NON_LOG_CONTINUOUS_BOUNDS: dict[str, tuple[float, float]] = {
    **V6_EXISTING_NON_LOG_BOUNDS,
    **ADDED_NON_LOG_CONTINUOUS_BOUNDS,
}


def get_non_log_continuous_bounds(v_item: Item) -> tuple[float, float]:
    """返回非对数连续项的生理截断上下限 (lo, hi)。"""
    iid = v_item.id
    if iid in BATHTUB_SPECS:
        sp = BATHTUB_SPECS[iid]
        return float(sp.min_val), float(sp.max_val)
    if iid in NON_LOG_CONTINUOUS_BOUNDS:
        return NON_LOG_CONTINUOUS_BOUNDS[iid]
    # 兜底：若未来词表追加新非对数连续项且未入表，按词表 healthy_range / unit 推导确定性宽界
    unit_low = (v_item.unit or "").lower()
    if "percent" in unit_low:
        return 0.0, 100.0
    if v_item.healthy_range is not None:
        h_lo, h_hi = v_item.healthy_range
        sig = v_item.healthy_sigma()
        lo = h_lo - 10.0 * sig
        if h_lo >= 0.0:
            lo = max(0.0, lo)
        hi = h_hi + 10.0 * sig
        return float(lo), float(hi)
    return -1e9, 1e9


def _apply_lag_steps(f_resp: np.ndarray, lag_h: float, dt_h: float) -> np.ndarray:
    """与 v6/fast_kernel.py:604-607、v6/inference.py:1185-1188 完全一致的延迟步数右移。"""
    if lag_h > 0.0:
        steps = int(round(lag_h / dt_h))
        t_len = f_resp.shape[-1]
        if 0 < steps < t_len:
            return np.concatenate([np.zeros((f_resp.shape[0], steps), dtype=f_resp.dtype), f_resp[:, : t_len - steps]], axis=-1)
    return f_resp


def _focal_continuous_z_shift_fix7(
    card: DiseaseCard,
    fire: np.ndarray,
    severity: np.ndarray,
    v_item: Item,
    h_mid_z: float,
    dt_h: float,
) -> np.ndarray:
    """修复毛病 1（v6/inference.py:1192-1208）：为连续局灶项应用 `fr.lag_h` 延迟移位。"""
    m_len, _t_len = fire.shape
    fr: FocalReadout | None = card.focal_readouts.get(v_item.id)
    if fr is None or fr.peak_range is None:
        return np.zeros_like(fire, dtype=np.float64)
    f_resp = exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(m_len))
    f_resp = _apply_lag_steps(f_resp, float(fr.lag_h), dt_h)
    peak_mid = fr.peak_range.mid(log=v_item.log_scale)
    peak_z = v_item.transform(peak_mid)
    return severity[:, None] * f_resp * (peak_z - h_mid_z)


def simulate_card_batch_fix7(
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
    """外包冻结版 `simulate_card_batch`，严格只修正连续局灶项的延迟与非对数截断，其余逐比特复用原版输出。"""
    trajectories, fire = _ORIG_SIMULATE_CARD_BATCH(
        card,
        patient,
        grid,
        t_h,
        vocab,
        only_items=only_items,
        extra_actions=extra_actions,
        extra_actions_effective=extra_actions_effective,
        companion_drives=companion_drives,
    )

    dt_h = float(t_h[1] - t_h[0]) if len(t_h) > 1 else DEFAULT_DT_H
    g_len, t_len = fire.shape
    sev_col = grid.severity[:, None]
    active_sys_items = card.active_systemic_coupled_items()

    # 检查是否存在任何需要重算的连续局灶项（只有进入 v6/fast_kernel.py:635-655 的项才可能受两处毛病影响）
    target_cont_items: list[str] = []
    for item_id in trajectories:
        if item_id in BATHTUB_SPECS:
            continue
        if item_id == "diastolic_blood_pressure" and (
            "diastolic_blood_pressure" in active_sys_items or "diastolic_blood_pressure" in card.focal_readouts
        ):
            # 该分支在原版 v6/fast_kernel.py:556-560 已走 sys_coupled（自带 [30, 120] 截断），不进入 635-655
            continue
        v_item = vocab.items.get(item_id)
        if v_item is None or v_item.kind != "continuous":
            continue
        fr = card.focal_readouts.get(item_id)
        has_lag = (fr is not None and fr.peak_range is not None and float(fr.lag_h) > 0.0)
        needs_clip = not v_item.log_scale
        if has_lag or needs_clip:
            target_cont_items.append(item_id)

    if not target_cont_items:
        return trajectories, fire

    now_h = patient.current_time_h()
    act_tuples = tuple((a.action_id, a.t_h) for a in patient.actions if a.t_h <= now_h + 1e-9) + tuple(
        (a.action_id, a.t_h) for a in extra_actions
    )
    act_fx = compute_action_physiological_effects(act_tuples, t_h, dt_h)

    for item_id in target_cont_items:
        v_item = vocab.items[item_id]
        fr = card.focal_readouts.get(item_id)
        h_mid_z = v_item.healthy_mid_log()
        if fr is None or fr.peak_range is None:
            z_traj = np.full((g_len, t_len), h_mid_z, dtype=np.float64)
        else:
            f_resp = exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(g_len))
            f_resp = _apply_lag_steps(f_resp, float(fr.lag_h), dt_h)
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
            lo, hi = get_non_log_continuous_bounds(v_item)
            trajectories[item_id] = np.clip(z_traj, lo, hi)

    return trajectories, fire


@contextmanager
def v6_fix7_context() -> Iterator[None]:
    """作用域内启用修后版 V6，退出时无条件恢复冻结原版引用。"""
    prev_fk = _v6_fk.simulate_card_batch
    prev_inf_sim = _v6_inf.simulate_card_batch
    prev_inf_shift = _v6_inf._focal_continuous_z_shift
    _v6_fk.simulate_card_batch = simulate_card_batch_fix7
    _v6_inf.simulate_card_batch = simulate_card_batch_fix7
    _v6_inf._focal_continuous_z_shift = _focal_continuous_z_shift_fix7
    try:
        yield
    finally:
        _v6_fk.simulate_card_batch = prev_fk
        _v6_inf.simulate_card_batch = prev_inf_sim
        _v6_inf._focal_continuous_z_shift = prev_inf_shift


def infer_posterior_fix7(
    cards: Mapping[str, DiseaseCard],
    patient: V6Patient,
    vocab: Vocab,
    **kwargs: Any,
) -> PosteriorSummary:
    """在修后版 V6 上下文内运行推理（v6/ 文件零改动）。"""
    with v6_fix7_context():
        return _v6_inf.infer_posterior(cards, patient, vocab, **kwargs)


def compute_fix7_fingerprint(manifest_path: Path = DEFAULT_MANIFEST_PATH) -> dict[str, str]:
    """计算修后版 V6 组合指纹：冻结清单总指纹 + 本修补文件 SHA256。"""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frozen_bundle = str(manifest["summary_digests"]["full_manifest_bundle_sha256"])
    frozen_core = str(manifest["summary_digests"]["v6_core_code_cards_weights_sha256"])
    patch_path = Path(__file__).resolve()
    patch_sha = hashlib.sha256(patch_path.read_bytes()).hexdigest()
    combined = hashlib.sha256(f"{frozen_bundle}\nv7/v6_fix7.py:{patch_sha}".encode("utf-8")).hexdigest()
    return {
        "frozen_manifest_bundle_sha256": frozen_bundle,
        "frozen_v6_core_sha256": frozen_core,
        "fix7_patch_file": "v7/v6_fix7.py",
        "fix7_patch_sha256": patch_sha,
        "v6_fix7_combined_sha256": combined,
    }
