"""底层人体生理接线与锁死半衰期器官浴缸层（Weight-Space Neural Grey-Box 版）。

设计原则：
1. 本文件只定义【有名字的外部接线】、【锁死的生理清除半衰期与合成延迟】和【多维网格硬约束检验器】，
   不写死任何 Hill 公式或手凑传输方程；
2. 器官水龙头内部的非线性映射全部由 `v6/weights/organ_faucets.json` 中的 4 个具名神经网络权重盒（MLP: W, b）计算：
   - `shock_domino`
   - `inflammation_marrow`
   - `hepatobiliary`
   - `cardiorespiratory_renal`
3. 多病并存时，各病的上游 6 通道信号在进入器官水龙头前相加（固定代码规矩）。
4. 每个化验/生命体征浴缸的下水口（生理半衰期 t_1/2）锁死为文献值，采用精确零阶保持指数积分。
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .boxes import ORGAN_CHANNEL_INDEX, ORGAN_CHANNELS, OrganFaucetBank

CHANNELS: tuple[str, ...] = ORGAN_CHANNELS
CHANNEL_INDEX: dict[str, int] = ORGAN_CHANNEL_INDEX

# 锁死的生理清除/周转半衰期（小时）与合成延迟（小时）
# 出处：
# - CRP 19.0 h: Vigushin 1993 (PMID 8473487), Pepys 2003 (PMID 12813013)
# - Procalcitonin 24.0 h: Meisner 2000 / Brunkhorst 1998
# - ALT 47.0 h, AST 17.0 h: Giannini 2005 (CMAJ, Liver enzyme alteration)
# - ALP 120.0 h (5 d), GGT 96.0 h (4 d): Dufour 2000 (NACB laboratory guidelines)
# - Tocilizumab U8 阈值 <= 10% (moderate push): Hirao 2009 (PMID 18519424), Nagai 2019 (PMID 30132358)
# - IFN-alpha 对 CRP 抑制 ~56%: Enocsson 2009 (PMID 19950271)
CRP_HALF_LIFE_H: float = 19.0
BILIARY_PRESSURE_ADAPT_HL_H: float = 60.0
MARROW_MOBILIZE_HL_H: float = 16.0
ATN_DAMAGE_HL_H: float = 8.0
ATN_REGEN_HL_H: float = 192.0

DEFAULT_ORGAN_WEIGHTS_PATH: Path = Path(__file__).resolve().parent / "weights" / "organ_faucets.json"
_CACHED_ORGAN_BANK: OrganFaucetBank | None = None
_CACHED_ORGAN_MTIME_NS: int = -1


def get_organ_faucet_bank(path: str | Path | None = None) -> OrganFaucetBank:
    """加载（并按文件修改时间自动热刷新缓存）器官水龙头神经网络权重组。"""
    global _CACHED_ORGAN_BANK, _CACHED_ORGAN_MTIME_NS
    if path is not None:
        return OrganFaucetBank.load(path)
    st = DEFAULT_ORGAN_WEIGHTS_PATH.stat()
    if _CACHED_ORGAN_BANK is None or st.st_mtime_ns != _CACHED_ORGAN_MTIME_NS:
        _CACHED_ORGAN_BANK = OrganFaucetBank.load(DEFAULT_ORGAN_WEIGHTS_PATH)
        _CACHED_ORGAN_MTIME_NS = st.st_mtime_ns
    return _CACHED_ORGAN_BANK


@dataclass(frozen=True)
class BathtubSpec:
    item_id: str
    half_life_h: float
    lag_h: float
    basal: float
    min_val: float
    max_val: float
    spread_log_or_lin: float  # 器官模型固有不确定度（对数项为 log SD，线性项为原单位 SD）


BATHTUB_SPECS: dict[str, BathtubSpec] = {
    # 炎症・骨髄・体温
    "serum_crp": BathtubSpec("serum_crp", CRP_HALF_LIFE_H, 6.0, 1.0, 0.1, 600.0, 0.55),
    "serum_procalcitonin": BathtubSpec("serum_procalcitonin", 24.0, 3.0, 0.04, 0.01, 200.0, 0.75),
    "serum_ferritin": BathtubSpec("serum_ferritin", 72.0, 12.0, 90.0, 10.0, 50000.0, 0.65),
    "white_blood_cell_count": BathtubSpec("white_blood_cell_count", 8.0, 1.0, 6.8, 0.5, 60.0, 3.2),
    "absolute_neutrophil_count": BathtubSpec("absolute_neutrophil_count", 8.0, 1.0, 4.08, 0.1, 55.0, 2.8),
    "neutrophil_fraction": BathtubSpec("neutrophil_fraction", 8.0, 1.0, 60.0, 5.0, 98.0, 7.5),
    "body_temperature": BathtubSpec("body_temperature", 4.0, 0.5, 36.9, 34.0, 42.0, 0.55),
    "serum_albumin": BathtubSpec("serum_albumin", 96.0, 12.0, 4.2, 1.2, 5.5, 0.40),
    # 肝胆道
    "serum_alt": BathtubSpec("serum_alt", 47.0, 2.0, 22.0, 5.0, 15000.0, 0.60),
    "serum_ast": BathtubSpec("serum_ast", 17.0, 1.0, 22.0, 5.0, 20000.0, 0.60),
    "serum_ldh": BathtubSpec("serum_ldh", 24.0, 2.0, 175.0, 80.0, 15000.0, 0.45),
    "serum_alkaline_phosphatase": BathtubSpec("serum_alkaline_phosphatase", 120.0, 12.0, 85.0, 30.0, 4000.0, 0.45),
    "serum_gamma_glutamyl_transferase": BathtubSpec("serum_gamma_glutamyl_transferase", 96.0, 12.0, 24.0, 5.0, 4000.0, 0.55),
    "serum_bilirubin_total": BathtubSpec("serum_bilirubin_total", 36.0, 6.0, 0.65, 0.1, 45.0, 0.55),
    "serum_bilirubin_direct": BathtubSpec("serum_bilirubin_direct", 36.0, 6.0, 0.14, 0.02, 35.0, 0.60),
    "prothrombin_time_inr": BathtubSpec("prothrombin_time_inr", 24.0, 12.0, 1.02, 0.8, 10.0, 0.20),
    # 呼吸・循環・ショック雪崩
    "oxygen_saturation": BathtubSpec("oxygen_saturation", 3.0, 0.0, 98.0, 50.0, 100.0, 2.2),
    "arterial_pao2": BathtubSpec("arterial_pao2", 3.0, 0.0, 92.0, 30.0, 110.0, 9.0),
    "pao2_fio2_ratio": BathtubSpec("pao2_fio2_ratio", 4.0, 0.0, 450.0, 40.0, 520.0, 45.0),
    "respiratory_rate": BathtubSpec("respiratory_rate", 3.0, 0.0, 15.0, 8.0, 50.0, 3.5),
    "heart_rate": BathtubSpec("heart_rate", 2.0, 0.0, 74.0, 40.0, 200.0, 12.0),
    "systolic_blood_pressure": BathtubSpec("systolic_blood_pressure", 2.0, 0.0, 122.0, 50.0, 220.0, 14.0),
    "mean_arterial_pressure": BathtubSpec("mean_arterial_pressure", 2.0, 0.0, 88.0, 35.0, 160.0, 11.0),
    "serum_lactate": BathtubSpec("serum_lactate", 4.0, 0.5, 1.1, 0.3, 25.0, 0.85),
    "serum_creatinine": BathtubSpec("serum_creatinine", 18.0, 4.0, 0.85, 0.3, 15.0, 0.32),
    "blood_urea_nitrogen": BathtubSpec("blood_urea_nitrogen", 24.0, 4.0, 13.5, 3.0, 180.0, 5.5),
    "platelet_count": BathtubSpec("platelet_count", 36.0, 6.0, 240.0, 5.0, 800.0, 55.0),
}

BATHTUB_ITEM_IDS: tuple[str, ...] = tuple(BATHTUB_SPECS.keys())

# 視床下部・脳幹サイトカイン応答（IL-6 / IFN-α）に直結する非局在性全身炎症随伴症状（カード側と U_open で完全対称に評価）
CONSTITUTIONAL_INFLAMMATORY_ITEMS: tuple[str, ...] = (
    "fever_history",
    "fatigue_malaise",
    "chills_rigors",
    "anorexia_poor_oral_intake",
)


def geriatric_pyrexia_gain(age_years: float | None) -> float:
    """高齢者発熱鈍麻（Geriatric pyrexia blunting; Castle 1991 / Norman 2000）：
    - age_years is None または <= 60歳：視床下部発熱応答ゲイン 1.00；
    - 60歳超で滑らかに減衰し（C^1 連続）、65歳 ~0.93、75歳 ~0.76、80歳 ~0.72、85歳 0.70（約30%鈍麻）、超高齢下限 0.65。
    """
    if age_years is None:
        return 1.0
    age = float(age_years)
    if not math.isfinite(age) or age <= 60.0:
        return 1.0
    x = (age - 60.0) / 25.0
    blunt = 0.35 * (x * x) / (1.0 / 6.0 + x * x)
    return float(min(max(1.0 - blunt, 0.65), 1.0))


def age_resting_renal_capacity(age_years: float | None) -> float:
    """生理的加齢に伴う安静時腎予備能の緩やかな低下（CKD/維持透析の明示がない場合のベースライン）：
    55歳以下 1.00、70歳 ~0.94、80歳 ~0.90、85歳 ~0.88、下限 0.85（加齢性サルコペニアによるクレアチニン産生低下とバランス）。
    """
    if age_years is None:
        return 1.0
    age = float(age_years)
    if not math.isfinite(age) or age <= 55.0:
        return 1.0
    frac = min(max((age - 55.0) / 35.0, 0.0), 1.0714)
    return float(min(max(1.0 - 0.14 * frac, 0.85), 1.0))


def compute_symptom_sensorium_reliability(
    age_years: float | None = None,
    gcs: float | None = None,
    altered_mental_status: float = 0.0,
) -> float:
    """C^1 滑らかな人間意識・知覚観測フィルタ（Human Sensorium Observation Filter）r_sens ∈ [0.30, 1.0]：
    - 高齢者内臓痛・自覚症状訴え鈍麻（Visceral pain & symptom reporting blunting in elderly）：
      `age_years <= 65` で `r_age = 1.0`、65歳超で C^1 連続単調減衰（80歳 `0.82`、85歳 `0.76`、95歳以上下限 `0.70`）；
    - 意識障害（グラスゴー・コーマ・スケール / Glasgow Coma Scale `glasgow_coma_scale`、意識障害・錯乱 / Altered mental status `altered_mental_status`）：
      `gcs >= 15` かつ `altered_mental_status < 0.5` で `r_cogn = 1.0`；`gcs < 15` で C^1 平滑化 `clip((gcs - 7.5) / 7.5, 0.32, 1.0)`；
      `altered_mental_status >= 0.5` で `r_cogn = min(r_cogn, 0.62)`。
    """
    r_age = 1.0
    if age_years is not None:
        age = float(age_years)
        if math.isfinite(age) and age > 65.0:
            if age >= 95.0:
                r_age = 0.70
            else:
                u = (age - 65.0) / 30.0
                u2 = u * u
                om = 1.0 - u
                g = u2 * (4.6 - 5.2 * u + 1.6 * u2 - 2.4 * (om * om) * (u - 0.5))
                r_age = 1.0 - 0.30 * g

    r_cogn = 1.0
    if gcs is not None:
        g_val = float(gcs)
        if math.isfinite(g_val) and g_val < 15.0:
            if g_val <= 9.9:
                r_cogn = 0.32
            else:
                # C^1 Hermite smooth clamp of (gcs - 7.5) / 7.5 onto [0.32, 1.0] over (9.9, 15.0)
                ug = (g_val - 9.9) / 5.1
                r_cogn = 0.32 + 0.68 * (ug * ug * (3.0 - 2.0 * ug))
    ams_val = float(altered_mental_status) if altered_mental_status is not None else 0.0
    if math.isfinite(ams_val) and ams_val >= 0.5:
        r_cogn = min(r_cogn, 0.62)

    return float(max(0.30, min(1.0, r_age * r_cogn)))


def patient_sensorium_reliability(
    observations: Sequence[Any],
    age_years: float | None = None,
    now_h: float | None = None,
) -> float:
    """時刻 `now_h` までの最新 `glasgow_coma_scale`（グラスゴー・コーマ・スケール / Glasgow Coma Scale）と
    `altered_mental_status`（意識障害・錯乱 / Altered mental status）および `age_years` から `r_sens` ∈ [0.30, 1.0] を算出する。
    """
    obs_seq = getattr(observations, "observations", observations)
    eff_age = age_years if age_years is not None else getattr(observations, "age_years", None)
    eff_now = now_h if now_h is not None else getattr(observations, "now_h", None)

    latest_gcs_t: float | None = None
    latest_gcs: float | None = None
    latest_ams_t: float | None = None
    latest_ams: float = 0.0

    for obs in obs_seq:
        t_obs = float(getattr(obs, "t_h", 0.0))
        if eff_now is not None and t_obs > float(eff_now) + 1e-9:
            continue
        iid = getattr(obs, "item_id", "")
        if iid not in ("glasgow_coma_scale", "altered_mental_status"):
            continue
        val = getattr(obs, "value", None)
        if val is None:
            c_thr = getattr(obs, "censor_threshold", None)
            if c_thr is not None:
                val = float(c_thr)
        if val is None:
            continue
        fval = float(val)
        if not math.isfinite(fval):
            continue
        if iid == "glasgow_coma_scale":
            if latest_gcs_t is None or t_obs >= latest_gcs_t - 1e-9:
                latest_gcs_t = t_obs
                latest_gcs = fval
        elif iid == "altered_mental_status":
            if latest_ams_t is None or t_obs > latest_ams_t + 1e-9:
                latest_ams_t = t_obs
                latest_ams = 1.0 if fval >= 0.5 else 0.0
            elif abs(t_obs - latest_ams_t) <= 1e-9:
                latest_ams = max(latest_ams, 1.0 if fval >= 0.5 else 0.0)

    return compute_symptom_sensorium_reliability(
        age_years=eff_age,
        gcs=latest_gcs,
        altered_mental_status=latest_ams,
    )


@dataclass(frozen=True)
class HostModifiers:
    """宿主底子与阻断读数的对症/受体药物（作用在器官水龙头层，对所有病统一生效）。"""

    liver_capacity: float = 1.0        # 1.0 = 正常, 2/3 = 代償性肝硬変, 1/3 = 非代償性肝硬変, 0.0 = 劇症肝不全
    renal_capacity: float = 1.0        # 1.0 = 正常, <1.0 = 慢性腎臓病 (CKD) / 加齢性排泄予備能低下
    tocilizumab_block: float = 0.0     # 0..1: トシリズマブ / tocilizumab IL-6R 阻断
    antipyretic_block: float = 0.0     # 0..1: 解熱薬 / antipyretics 体温中枢压制
    z_amplitude: float = 0.0           # 个体反应幅度旋钮（标准正态先验）
    age_years: float | None = None     # 宿主年齢（歳；None = 標準成人）
    pyrexia_gain: float | None = None  # 視床下部発熱ゲイン（None 時は age_years から自動導出；60歳以下 1.0）

    def __post_init__(self) -> None:
        if self.age_years is not None:
            age_f = float(self.age_years)
            if not math.isfinite(age_f) or not (0.0 <= age_f <= 130.0):
                raise ValueError(f"age_years must be in [0, 130], got {self.age_years}")
            object.__setattr__(self, "age_years", age_f)
            if self.pyrexia_gain is None:
                object.__setattr__(self, "pyrexia_gain", geriatric_pyrexia_gain(age_f))
            if abs(self.renal_capacity - 1.0) < 1e-9:
                object.__setattr__(self, "renal_capacity", age_resting_renal_capacity(age_f))
        elif self.pyrexia_gain is None:
            object.__setattr__(self, "pyrexia_gain", 1.0)

        if not (0.0 <= self.liver_capacity <= 1.0):
            raise ValueError(f"liver_capacity must be in [0, 1], got {self.liver_capacity}")
        if not (0.05 <= self.renal_capacity <= 1.5):
            raise ValueError(f"renal_capacity must be in [0.05, 1.5], got {self.renal_capacity}")
        if not (0.0 <= self.tocilizumab_block <= 1.0):
            raise ValueError(f"tocilizumab_block must be in [0, 1], got {self.tocilizumab_block}")
        if not (0.0 <= self.antipyretic_block <= 1.0):
            raise ValueError(f"antipyretic_block must be in [0, 1], got {self.antipyretic_block}")
        assert self.pyrexia_gain is not None
        if not (0.50 <= float(self.pyrexia_gain) <= 1.25):
            raise ValueError(f"pyrexia_gain must be in [0.50, 1.25], got {self.pyrexia_gain}")


def exact_bathtub_integrate(
    target_steady: np.ndarray,
    dt_h: float,
    half_life_h: float,
    c0: np.ndarray | float | None = None,
) -> np.ndarray:
    """精确零阶保持一阶浴缸积分：dC/dt = λ·(S(t) - C(t)), λ = ln(2)/t_{1/2}。

    采用 L1 缓存友好的 64 步分块精确递推（O(G·T) 复杂度，结果与逐点递推机器精度完全一致）。
    """
    s = np.asarray(target_steady, dtype=np.float64)
    orig_shape = s.shape
    t_steps = orig_shape[-1]
    if t_steps == 0:
        return s.copy()

    alpha = 0.5 ** (dt_h / max(half_life_h, 1e-6))
    s_2d = s.reshape(-1, t_steps)
    b_len = s_2d.shape[0]
    if c0 is None:
        init = s_2d[:, 0].copy()
    else:
        init = np.broadcast_to(np.asarray(c0, dtype=np.float64), orig_shape[:-1]).reshape(b_len).copy()

    out_2d = np.empty_like(s_2d)
    out_2d[:, 0] = init
    if t_steps == 1:
        return out_2d.reshape(orig_shape)

    rem = t_steps - 1
    blk = min(64, rem)
    idx = np.arange(blk, dtype=np.float64)
    diff = idx[:, None] - idx[None, :]
    mask = diff >= 0.0
    m_blk = np.where(mask, (1.0 - alpha) * (alpha ** np.where(mask, diff, 0.0)), 0.0)
    a_pow = alpha ** (idx + 1.0)

    n_full = rem // blk
    prev = init
    if n_full > 0:
        s_full = s_2d[:, 1 : 1 + n_full * blk].reshape(b_len, n_full, blk)
        local_conv = s_full @ m_blk.T
        for c_idx in range(n_full):
            chunk_out = prev[:, None] * a_pow[None, :] + local_conv[:, c_idx, :]
            out_2d[:, 1 + c_idx * blk : 1 + (c_idx + 1) * blk] = chunk_out
            prev = chunk_out[:, -1]

    tail_start = 1 + n_full * blk
    tail_len = t_steps - tail_start
    if tail_len > 0:
        s_tail = s_2d[:, tail_start:]
        local_tail = s_tail @ m_blk[:tail_len, :tail_len].T
        out_2d[:, tail_start:] = prev[:, None] * a_pow[:tail_len][None, :] + local_tail

    return out_2d.reshape(orig_shape)


def _shift_lag(signal: np.ndarray, lag_h: float, dt_h: float) -> np.ndarray:
    """按合成延迟把上游信号向右平移（起点前保持 t=0 的初值）。支持任意前缀 batch 维 (..., T)。"""
    if lag_h <= 0.0:
        return signal
    steps = lag_h / dt_h
    k0 = int(math.floor(steps))
    frac = steps - k0
    t_len = signal.shape[-1]

    def _pad_shift(arr: np.ndarray, k: int) -> np.ndarray:
        if k <= 0:
            return arr
        if k >= t_len:
            return np.repeat(arr[..., :1], t_len, axis=-1)
        pad = np.repeat(arr[..., :1], k, axis=-1)
        return np.concatenate([pad, arr[..., : t_len - k]], axis=-1)

    s0 = _pad_shift(signal, k0)
    if frac <= 1e-9:
        return s0
    s1 = _pad_shift(signal, k0 + 1)
    return (1.0 - frac) * s0 + frac * s1


def compute_hypoperfusion_shock(
    channel_drives: np.ndarray,
    organ_bank: OrganFaucetBank | None = None,
) -> np.ndarray:
    """调用 `shock_domino` 神经网络盒计算全身低灌注/ショック雪崩信号，输入 (..., 6, T) -> 输出 (..., T)。"""
    bank = organ_bank if organ_bank is not None else get_organ_faucet_bank()
    u = np.maximum(np.asarray(channel_drives, dtype=np.float64), 0.0)
    x_shock = np.stack(
        (u[..., 0, :], u[..., 4, :], u[..., 5, :], u[..., 2, :]),
        axis=-1,
    )  # (..., T, 4) = [il6_push, alveolar_shunt, direct_shock, hepatocyte_necrosis]
    y = bank.shock_domino.net(x_shock)[..., 0]
    return np.maximum(y, 0.0)


def compute_systemic_coupled_readouts(
    channel_drives: np.ndarray,
    dt_h: float,
    shock_precomputed: np.ndarray | None = None,
    organ_bank: OrganFaucetBank | None = None,
) -> dict[str, np.ndarray]:
    """计算由全身血流动力学、サイトカイン発熱・倦怠感中枢、重度肝実質壊死与重度肝内胆汁うっ滞直接驱动的公共跨疾病耦合读数
    （对全部疾病卡、双病叠加与 `open_world` 统一对称生效）：
    1. `diastolic_blood_pressure`（拡張期血圧 / Diastolic blood pressure, mmHg）：随 `hypoperfusion_shock` 与 `il6_push` 血管拡張下降，半衰期 2.0h；
    2. `shock`（ショック / Clinical shock, binary）：`hypoperfusion_shock` 的床旁临床低灌注表征確率；
    3. `gallbladder_wall_thickening_reactive`（反応性胆嚢壁浮腫性肥厚 / Reactive non-calculous gallbladder wall serosal edema）：
       在重度肝細胞壊死 (`hepatocyte_necrosis > 0.85`) 或持続性重度肝内胆汁うっ滞 (`biliary_stasis > 0.95`) 伴門脈・リンパ還流鬱滞/漿膜浮腫時激発；
    4. 非局在性全身サイトカイン随伴症状超過確率 (`*_excess`，健康安静 `il6_push = 0, ifna_brake = 0` 時厳密に `0.0`)：
       `fever_history`（発熱の訴え / History of fever）、`fatigue_malaise`（倦怠感 / Fatigue or malaise）、
       `chills_rigors`（悪寒・戦慄 / Chills or rigors）、`anorexia_poor_oral_intake`（食欲不振 / Anorexia or poor oral intake）。
    """
    u = np.maximum(np.asarray(channel_drives, dtype=np.float64), 0.0)
    il6 = u[..., 0, :]
    ifna = u[..., 1, :]
    nec = u[..., 2, :]
    bil = u[..., 3, :]
    shock = shock_precomputed if shock_precomputed is not None else compute_hypoperfusion_shock(u, organ_bank=organ_bank)

    dbp_target = np.clip(75.0 - 24.0 * np.clip(shock, 0.0, 1.35) - 2.5 * np.clip(il6, 0.0, 1.5), 30.0, 120.0)
    c0_dbp = dbp_target[..., 0] if dbp_target.shape[-1] > 0 else None
    dbp_traj = np.clip(exact_bathtub_integrate(dbp_target, dt_h=dt_h, half_life_h=2.0, c0=c0_dbp), 30.0, 120.0)

    shock_2h = exact_bathtub_integrate(shock, dt_h=dt_h, half_life_h=2.0, c0=0.0)
    p0_shock = 0.0005
    p_shock = np.clip(p0_shock + (0.92 - p0_shock) * np.clip(1.15 * shock_2h, 0.0, 1.0), p0_shock, 0.95)

    nec_24h = exact_bathtub_integrate(nec, dt_h=dt_h, half_life_h=24.0, c0=0.0)
    bil_36h = exact_bathtub_integrate(bil, dt_h=dt_h, half_life_h=36.0, c0=0.0)
    p_gb_nec = np.clip(0.54 * np.clip((nec_24h - 0.85) / 0.90, 0.0, 1.0), 0.0, 0.54)
    p_gb_bil = np.clip(0.44 * np.clip((bil_36h - 0.95) / 0.95, 0.0, 1.0), 0.0, 0.44)
    p_reactive_gb = 1.0 - (1.0 - p_gb_nec) * (1.0 - p_gb_bil)

    # 視床下部PGE2発熱中枢・脳幹sickness behavior飽和応答（il6 == 0 かつ ifna == 0 で恒等的に 0.0）
    cyt_pyro_6h = exact_bathtub_integrate(il6 + 0.85 * ifna, dt_h=dt_h, half_life_h=6.0, c0=0.0)
    cyt_rigor_6h = exact_bathtub_integrate(il6 + 0.40 * ifna, dt_h=dt_h, half_life_h=6.0, c0=0.0)
    cyt_sick_14h = exact_bathtub_integrate(il6 + 0.80 * ifna, dt_h=dt_h, half_life_h=14.0, c0=0.0)
    p_fev_ex = 0.90 * (1.0 - np.exp(-3.5 * np.maximum(cyt_pyro_6h, 0.0)))
    p_fat_ex = 0.78 * (1.0 - np.exp(-3.0 * np.maximum(cyt_sick_14h, 0.0)))
    p_chi_ex = 0.66 * (1.0 - np.exp(-2.1 * np.maximum(cyt_rigor_6h, 0.0)))
    p_ano_ex = 0.68 * (1.0 - np.exp(-2.5 * np.maximum(cyt_sick_14h, 0.0)))

    return {
        "diastolic_blood_pressure": dbp_traj,
        "shock": p_shock,
        "gallbladder_wall_thickening_reactive": p_reactive_gb,
        "fever_history_excess": p_fev_ex,
        "fatigue_malaise_excess": p_fat_ex,
        "chills_rigors_excess": p_chi_ex,
        "anorexia_poor_oral_intake_excess": p_ano_ex,
    }


def compute_action_physiological_effects(
    action_events: tuple[tuple[str, float], ...],
    t_h: np.ndarray,
    dt_h: float,
) -> dict[str, np.ndarray]:
    """医師処置・薬剤投与そのものが下流検査値に及ぼす疾患横断的な薬理・手技物理応答 (A -> Y_iatrogenic(t))：
    1. `ercp_biliary_drainage`（ERCP・胆道ドレナージ / ERCP or biliary drainage）：
       十二指腸乳頭・膵管口へのカニュレーション機械刺激と一過性乳頭浮腫（処置後 0..36h 放出窓、酵素クリアランス半減期 26h）により、
       胆管炎本体の消退とは独立に一過性高アミラーゼ・高リパーゼ血症（`serum_amylase`, `serum_lipase` 対数空間パルス）を誘導する。
    2. `start_corticosteroids`（全身ステロイド投与の開始 / Start systemic corticosteroids）：
       血管内皮 L-セレクチン脱落とリンパ組織再分布（半減期 12h）により、感染悪化に依存しない好中球デマージネーション白血球増多
       （`white_blood_cell_count`, `neutrophil_fraction`, `absolute_neutrophil_count` 上昇と `lymphocyte_fraction` 低下）を誘導する。
    処置が存在しない場合は空辞書を返し、健康ゼロ点・U1-U10 に一切影響しない。
    """
    t_len = len(t_h)
    if t_len == 0 or not action_events:
        return {}

    ercp_times = [th for aid, th in action_events if aid == "ercp_biliary_drainage"]
    steroid_times = [th for aid, th in action_events if aid == "start_corticosteroids"]
    out: dict[str, np.ndarray] = {}

    if ercp_times:
        pap_imp = np.zeros(t_len, dtype=np.float64)
        for te in ercp_times:
            pap_imp = np.maximum(pap_imp, ((t_h >= te) & (t_h <= (te + 36.0))).astype(np.float64))
        e_ercp = exact_bathtub_integrate(pap_imp, dt_h=dt_h, half_life_h=26.0, c0=0.0)
        out["ercp_papillary_pulse"] = e_ercp
        out["serum_amylase_log_delta"] = 3.30 * e_ercp
        out["serum_lipase_log_delta"] = 3.20 * e_ercp

    if steroid_times:
        cs_imp = np.zeros(t_len, dtype=np.float64)
        for ts in steroid_times:
            cs_imp = np.maximum(cs_imp, ((t_h >= (ts + 2.0)) & (t_h <= (ts + 240.0))).astype(np.float64))
        g_cs = exact_bathtub_integrate(cs_imp, dt_h=dt_h, half_life_h=12.0, c0=0.0)
        out["steroid_demargination_env"] = g_cs
        out["wbc_delta"] = 4.8 * g_cs
        out["nf_delta"] = 13.5 * g_cs
        out["anc_delta"] = 4.2 * g_cs
        out["lym_frac_delta"] = -8.5 * g_cs
        out["alc_delta"] = -0.42 * g_cs

    return out


def apply_steroid_demargination_to_trajectories(
    trajs: dict[str, np.ndarray],
    act_fx: dict[str, np.ndarray],
) -> None:
    """有限血管内辺縁プール（Marginated Granulocyte Pool, MGP）飽和則に基づきグルココルチコイド脱辺縁化シフトを適用する：
    - 非好中球性/ウイルス性/安静状態（WBC ~ 5–7, NF ~ 55–62%）では未動員 MGP が完全に循環血へ放出される；
    - 既に G-CSF / IL-6 / カテコラミンで辺縁プールが完全動員済みの重症細菌性好中球増多（WBC >= 14, NF >= 84%）では二重加算しない。
    """
    if "steroid_demargination_env" not in act_fx:
        return
    if "white_blood_cell_count" in trajs:
        sp = BATHTUB_SPECS["white_blood_cell_count"]
        base = trajs["white_blood_cell_count"]
        sat = np.clip((14.0 - base) / 7.5, 0.0, 1.0)
        trajs["white_blood_cell_count"] = np.clip(base + sat * act_fx["wbc_delta"][None, :], sp.min_val, sp.max_val)
    if "neutrophil_fraction" in trajs:
        sp = BATHTUB_SPECS["neutrophil_fraction"]
        base = trajs["neutrophil_fraction"]
        sat = np.clip((84.0 - base) / 26.0, 0.0, 1.0)
        trajs["neutrophil_fraction"] = np.clip(base + sat * act_fx["nf_delta"][None, :], sp.min_val, sp.max_val)
    if "absolute_neutrophil_count" in trajs:
        sp = BATHTUB_SPECS["absolute_neutrophil_count"]
        base = trajs["absolute_neutrophil_count"]
        sat = np.clip((11.0 - base) / 6.8, 0.0, 1.0)
        trajs["absolute_neutrophil_count"] = np.clip(base + sat * act_fx["anc_delta"][None, :], sp.min_val, sp.max_val)


def compute_tubular_injury(shock: np.ndarray, dt_h: float) -> np.ndarray:
    """虚血性急性尿細管壊死（Ischemic ATN）の非対称2時定数積分：
    shock > 0.35 の重症低灌流でのみ尿細管壊死が進行（半減期 ATN_DAMAGE_HL_H = 8.0h）し、
    ショック解除後は尿細管上皮再生時定数（半減期 ATN_REGEN_HL_H = 192.0h = 8日）で緩徐に回復する。
    健康静息時および shock <= 0.35 の非ショック疾患では恒等的に 0.0 を保つ。
    """
    s = np.asarray(shock, dtype=np.float64)
    orig_shape = s.shape
    t_steps = orig_shape[-1]
    if t_steps == 0:
        return np.zeros_like(s)
    insult = np.clip(1.8 * np.maximum(s - 0.35, 0.0), 0.0, 2.5)
    if float(np.max(insult)) <= 0.0:
        return np.zeros_like(insult)

    alpha_dmg = 0.5 ** (dt_h / max(ATN_DAMAGE_HL_H, 1e-6))
    alpha_reg = 0.5 ** (dt_h / max(ATN_REGEN_HL_H, 1e-6))
    ins_2d = insult.reshape(-1, t_steps)
    out_2d = np.empty_like(ins_2d)
    prev = (1.0 - alpha_dmg) * ins_2d[:, 0]
    out_2d[:, 0] = prev
    for t in range(1, t_steps):
        cur = ins_2d[:, t]
        alpha = np.where(cur > prev, alpha_dmg, alpha_reg)
        prev = alpha * prev + (1.0 - alpha) * cur
        out_2d[:, t] = prev
    return out_2d.reshape(orig_shape)


def compute_organ_trajectories(
    channel_drives: np.ndarray,
    dt_h: float,
    modifiers: HostModifiers = HostModifiers(),
    only_items: tuple[str, ...] | None = None,
    organ_bank: OrganFaucetBank | None = None,
) -> dict[str, np.ndarray]:
    """把上游 6 通道时间序列 (..., 6, T) 经 `organ_faucets.json` 的 4 个神经网络水龙头盒与锁死半衰期浴缸转换成各指标轨迹 (..., T)。"""
    bank = organ_bank if organ_bank is not None else get_organ_faucet_bank()
    u = np.maximum(np.asarray(channel_drives, dtype=np.float64), 0.0)
    if u.shape[-2] != len(CHANNELS):
        raise ValueError(f"Expected {len(CHANNELS)} channels on axis -2, got shape {u.shape}")

    il6 = u[..., 0, :]
    ifna = u[..., 1, :]
    necrosis = u[..., 2, :]
    biliary = u[..., 3, :]
    alveolar = u[..., 4, :]
    grid_shape = il6.shape  # (..., T)

    # 1. ショック多米诺神经网络盒
    shock = compute_hypoperfusion_shock(u, organ_bank=bank)

    amp_gain = math.exp(0.30 * modifiers.z_amplitude)
    liv_arr = np.full(grid_shape, float(modifiers.liver_capacity), dtype=np.float64)
    ren_arr = np.full(grid_shape, float(modifiers.renal_capacity), dtype=np.float64)
    toci_arr = np.full(grid_shape, float(modifiers.tocilizumab_block), dtype=np.float64)
    apyr_arr = np.full(grid_shape, float(modifiers.antipyretic_block), dtype=np.float64)

    wanted = set(only_items) if only_items is not None else set(BATHTUB_ITEM_IDS)
    targets: dict[str, np.ndarray] = {}

    # 2. 炎症・骨髄・体温神经网络水龙头盒
    inflam_group = {
        "serum_crp",
        "serum_procalcitonin",
        "serum_ferritin",
        "white_blood_cell_count",
        "absolute_neutrophil_count",
        "neutrophil_fraction",
        "body_temperature",
        "serum_albumin",
    }
    if inflam_group & wanted:
        marrow_mobilized = exact_bathtub_integrate(il6, dt_h, MARROW_MOBILIZE_HL_H, c0=0.0)
        x_inf = np.stack((il6, ifna, shock, necrosis, liv_arr, toci_arr, apyr_arr, marrow_mobilized), axis=-1)
        dy_inf = bank.inflammation_marrow.net(x_inf)  # (..., T, 7)

        if "serum_crp" in wanted:
            targets["serum_crp"] = BATHTUB_SPECS["serum_crp"].basal + amp_gain * np.maximum(dy_inf[..., 0], 0.0)
        if "serum_procalcitonin" in wanted:
            targets["serum_procalcitonin"] = (
                BATHTUB_SPECS["serum_procalcitonin"].basal + amp_gain * np.maximum(dy_inf[..., 1], 0.0)
            )
        if "serum_ferritin" in wanted:
            targets["serum_ferritin"] = (
                BATHTUB_SPECS["serum_ferritin"].basal + amp_gain * np.maximum(dy_inf[..., 2], 0.0)
            )
        if {"white_blood_cell_count", "absolute_neutrophil_count", "neutrophil_fraction"} & wanted:
            dw = dy_inf[..., 3]
            wbc_t = BATHTUB_SPECS["white_blood_cell_count"].basal + np.where(dw > 0.0, amp_gain * dw, dw)
            # 急性エンドトキシン血管内皮マージネーション（能動的血管内捕捉シンク）を許容しつつ上限をクリップ（最終出力は [min_val, max_val] で厳密保護）
            wbc_t = np.clip(wbc_t, -5.5, BATHTUB_SPECS["white_blood_cell_count"].max_val)
            nf_t = np.clip(
                BATHTUB_SPECS["neutrophil_fraction"].basal + dy_inf[..., 4],
                BATHTUB_SPECS["neutrophil_fraction"].min_val,
                BATHTUB_SPECS["neutrophil_fraction"].max_val,
            )
            if "white_blood_cell_count" in wanted:
                targets["white_blood_cell_count"] = wbc_t
            if "neutrophil_fraction" in wanted:
                targets["neutrophil_fraction"] = nf_t
            if "absolute_neutrophil_count" in wanted:
                targets["absolute_neutrophil_count"] = wbc_t * (nf_t / 100.0)
        if "body_temperature" in wanted:
            raw_bt = BATHTUB_SPECS["body_temperature"].basal + dy_inf[..., 5]
            pg = float(modifiers.pyrexia_gain if modifiers.pyrexia_gain is not None else 1.0)
            if abs(pg - 1.0) > 1e-9:
                raw_bt = np.where(raw_bt > 36.8, 36.8 + pg * (raw_bt - 36.8), raw_bt)
            targets["body_temperature"] = raw_bt
        if "serum_albumin" in wanted:
            targets["serum_albumin"] = BATHTUB_SPECS["serum_albumin"].basal + dy_inf[..., 6]

    # 3. 肝胆道神经网络水龙头盒（同时接收瞬时 biliary_stasis 与 60h 适应态 biliary_adapted）
    hep_group = {
        "serum_alt",
        "serum_ast",
        "serum_ldh",
        "serum_alkaline_phosphatase",
        "serum_gamma_glutamyl_transferase",
        "serum_bilirubin_total",
        "serum_bilirubin_direct",
        "prothrombin_time_inr",
    }
    ldh_hepatic: np.ndarray | float = 0.0
    if hep_group & wanted:
        biliary_adapted = exact_bathtub_integrate(biliary, dt_h, BILIARY_PRESSURE_ADAPT_HL_H)
        x_hep = np.stack((necrosis, biliary, biliary_adapted, shock, il6, liv_arr), axis=-1)
        dy_hep = bank.hepatobiliary.net(x_hep)  # (..., T, 8)

        if "serum_alt" in wanted:
            targets["serum_alt"] = BATHTUB_SPECS["serum_alt"].basal + amp_gain * np.maximum(dy_hep[..., 0], 0.0)
        if "serum_ast" in wanted:
            targets["serum_ast"] = BATHTUB_SPECS["serum_ast"].basal + amp_gain * np.maximum(dy_hep[..., 1], 0.0)
        if "serum_ldh" in wanted:
            ldh_hepatic = amp_gain * np.maximum(dy_hep[..., 2], 0.0)
        if "serum_alkaline_phosphatase" in wanted:
            targets["serum_alkaline_phosphatase"] = (
                BATHTUB_SPECS["serum_alkaline_phosphatase"].basal + amp_gain * np.maximum(dy_hep[..., 3], 0.0)
            )
        if "serum_gamma_glutamyl_transferase" in wanted:
            targets["serum_gamma_glutamyl_transferase"] = (
                BATHTUB_SPECS["serum_gamma_glutamyl_transferase"].basal + amp_gain * np.maximum(dy_hep[..., 4], 0.0)
            )
        if "serum_bilirubin_total" in wanted or "serum_bilirubin_direct" in wanted:
            bt_t = BATHTUB_SPECS["serum_bilirubin_total"].basal + amp_gain * np.maximum(dy_hep[..., 5], 0.0)
            bd_t = np.minimum(
                BATHTUB_SPECS["serum_bilirubin_direct"].basal + amp_gain * np.maximum(dy_hep[..., 6], 0.0),
                0.92 * bt_t,
            )
            if "serum_bilirubin_total" in wanted:
                targets["serum_bilirubin_total"] = bt_t
            if "serum_bilirubin_direct" in wanted:
                targets["serum_bilirubin_direct"] = bd_t
        if "prothrombin_time_inr" in wanted:
            targets["prothrombin_time_inr"] = (
                BATHTUB_SPECS["prothrombin_time_inr"].basal + np.maximum(dy_hep[..., 7], 0.0)
            )

    # 4. 心肺・循環・腎・血小板神经网络水龙头盒
    cr_group = {
        "pao2_fio2_ratio",
        "arterial_pao2",
        "oxygen_saturation",
        "respiratory_rate",
        "heart_rate",
        "systolic_blood_pressure",
        "mean_arterial_pressure",
        "serum_lactate",
        "serum_creatinine",
        "blood_urea_nitrogen",
        "platelet_count",
        "serum_ldh",
    }
    ldh_extra: np.ndarray | float = 0.0
    if cr_group & wanted:
        tubular_injury = compute_tubular_injury(shock, dt_h)
        x_cr = np.stack((alveolar, shock, il6, ifna, ren_arr, liv_arr, apyr_arr, tubular_injury), axis=-1)
        dy_cr = bank.cardiorespiratory_renal.net(x_cr)  # (..., T, 12)

        signed_cr_items = (
            (0, "pao2_fio2_ratio"),
            (1, "arterial_pao2"),
            (2, "oxygen_saturation"),
            (3, "respiratory_rate"),
            (4, "heart_rate"),
            (5, "systolic_blood_pressure"),
            (6, "mean_arterial_pressure"),
            (8, "serum_creatinine"),
            (9, "blood_urea_nitrogen"),
            (10, "platelet_count"),
        )
        for col_idx, item_id in signed_cr_items:
            if item_id in wanted:
                targets[item_id] = BATHTUB_SPECS[item_id].basal + dy_cr[..., col_idx]
        if "serum_lactate" in wanted:
            targets["serum_lactate"] = BATHTUB_SPECS["serum_lactate"].basal + np.maximum(dy_cr[..., 7], 0.0)
        if "serum_ldh" in wanted:
            ldh_extra = amp_gain * np.maximum(dy_cr[..., 11], 0.0)

    if "serum_ldh" in wanted:
        targets["serum_ldh"] = BATHTUB_SPECS["serum_ldh"].basal + ldh_hepatic + ldh_extra

    # 5. 锁死半衰期与合成延迟浴缸精确积分
    out: dict[str, np.ndarray] = {}
    for item_id, s_raw in targets.items():
        spec = BATHTUB_SPECS[item_id]
        s_lagged = _shift_lag(s_raw, spec.lag_h, dt_h)
        c0_init = (
            np.where(s_lagged[..., 0] < spec.min_val, spec.basal, s_lagged[..., 0])
            if s_lagged.shape[-1] > 0
            else None
        )
        integrated = exact_bathtub_integrate(s_lagged, dt_h, spec.half_life_h, c0=c0_init)
        out[item_id] = np.clip(integrated, spec.min_val, spec.max_val)
    return out


def verify_organ_hard_constraints(organ_bank: OrganFaucetBank | None = None) -> list[str]:
    """对 `organ_faucets.json` 中的神经网络权重做全面多维网格扫描（防藏错、保机理单调性与硬考题边界）。
    返回空列表表示全部通过。
    """
    violations: list[str] = []
    bank = organ_bank if organ_bank is not None else get_organ_faucet_bank()
    dt_h = 1.0
    t_steps = 160

    # 1. U2 健康零点稳态扫描（所有 6 通道为 0、器官能力 1.0 时，各核心指标必须落在健康静息范围）
    zero_u = np.zeros((len(CHANNELS), t_steps), dtype=np.float64)
    healthy = compute_organ_trajectories(zero_u, dt_h, organ_bank=bank)
    if float(np.max(healthy["serum_crp"])) >= 5.0:
        violations.append(f"U2 violated: healthy CRP max = {np.max(healthy['serum_crp']):.3f} >= 5.0")
    healthy_checks = (
        ("body_temperature", 36.3, 37.4),
        ("white_blood_cell_count", 4.5, 9.5),
        ("serum_alt", 8.0, 40.0),
        ("serum_ast", 8.0, 40.0),
        ("serum_alkaline_phosphatase", 45.0, 130.0),
        ("serum_bilirubin_total", 0.2, 1.2),
        ("oxygen_saturation", 95.5, 100.0),
        ("systolic_blood_pressure", 105.0, 138.0),
        ("serum_lactate", 0.5, 1.8),
        ("serum_creatinine", 0.5, 1.2),
    )
    for item_id, lo, hi in healthy_checks:
        val = float(healthy[item_id][-1])
        if not (lo <= val <= hi):
            violations.append(f"Healthy zero-point violated for {item_id}: {val:.3f} not in [{lo}, {hi}]")

    # 2. U5, U9, U10: 4 维网格扫描 (il6_push x ifna_brake x liver_capacity x tocilizumab_block)
    pushes = np.linspace(0.0, 2.2, 12)
    brakes = np.linspace(0.0, 1.5, 7)
    for cap in (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0):
        for blk in (0.0, 0.5, 1.0):
            grid_u = np.zeros((len(pushes), len(brakes), len(CHANNELS), 96), dtype=np.float64)
            grid_u[:, :, 0, :] = pushes[:, None, None]
            grid_u[:, :, 1, :] = brakes[None, :, None]
            mod = HostModifiers(liver_capacity=cap, tocilizumab_block=blk)
            res = compute_organ_trajectories(
                grid_u, dt_h, modifiers=mod, only_items=("serum_crp", "body_temperature"), organ_bank=bank
            )
            crp_end = res["serum_crp"][:, :, -1]
            if not np.all(np.isfinite(crp_end)):
                violations.append(f"U10 non-finite CRP at cap={cap:.2f}, blk={blk:.2f}")
                return violations
            # U2 across all brake/liver/block combinations when il6_push == 0
            if float(np.max(crp_end[0, :])) >= 5.0:
                violations.append(f"U2 violated at il6=0 (cap={cap:.2f}, blk={blk:.2f}): max CRP={np.max(crp_end[0, :]):.3f}")
            if np.any(np.diff(crp_end, axis=0) < -1e-7):
                violations.append(f"U10 violated: CRP not monotone non-decreasing in il6_push (cap={cap:.2f}, blk={blk:.2f})")
            if np.any(np.diff(crp_end, axis=1) > 1e-7):
                violations.append(f"U5/U10 violated: CRP not monotone non-increasing in ifna_brake (cap={cap:.2f}, blk={blk:.2f})")

    # 肝能力单调性扫描 (U9/U10)
    prev_liver_crp = -1.0
    u_mod = np.zeros((len(CHANNELS), 96), dtype=np.float64)
    u_mod[0, :] = 0.8
    for cap in (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0):
        val = float(
            compute_organ_trajectories(
                u_mod, dt_h, HostModifiers(liver_capacity=cap), only_items=("serum_crp",), organ_bank=bank
            )["serum_crp"][-1]
        )
        if val < prev_liver_crp - 1e-7:
            violations.append("U9/U10 violated: CRP not monotone non-decreasing in liver_capacity")
        prev_liver_crp = val

    # 3. U8a: 中等推力 (il6_push = 0.7) + tocilizumab_block = 1.0，CRP 升高量 <= 不阻断时的 10%
    u_med = np.zeros((len(CHANNELS), 120), dtype=np.float64)
    u_med[0, :] = 0.7
    crp_unblocked = float(
        compute_organ_trajectories(
            u_med, dt_h, HostModifiers(tocilizumab_block=0.0), only_items=("serum_crp",), organ_bank=bank
        )["serum_crp"][-1]
    )
    crp_blocked = float(
        compute_organ_trajectories(
            u_med, dt_h, HostModifiers(tocilizumab_block=1.0), only_items=("serum_crp",), organ_bank=bank
        )["serum_crp"][-1]
    )
    basal = BATHTUB_SPECS["serum_crp"].basal
    ratio = (crp_blocked - basal) / max(crp_unblocked - basal, 1e-9)
    if ratio > 0.10 + 1e-7:
        violations.append(f"U8a violated: tocilizumab blocked rise ratio = {ratio:.3f} > 0.10")

    # 4. 其余器官水龙头神经网络单调性扫描（肝壊死->ALT/AST/Hy's Law T-Bil、胆汁うっ滞->ALP/T-Bil、肺シャント->SpO2、ショック->乳酸/SBP/DBP/臨床ショック）
    levels = np.linspace(0.0, 2.0, 11)
    u_nec = np.zeros((len(levels), len(CHANNELS), 120), dtype=np.float64)
    u_nec[:, 2, :] = levels[:, None]
    r_nec = compute_organ_trajectories(
        u_nec, dt_h, only_items=("serum_alt", "serum_ast", "serum_bilirubin_total", "serum_alkaline_phosphatase"), organ_bank=bank
    )
    if np.any(np.diff(r_nec["serum_alt"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: ALT not monotone non-decreasing in hepatocyte_necrosis")
    if np.any(np.diff(r_nec["serum_ast"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: AST not monotone non-decreasing in hepatocyte_necrosis")
    if np.any(np.diff(r_nec["serum_bilirubin_total"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: total bilirubin not monotone non-decreasing in hepatocyte_necrosis")
    if float(r_nec["serum_bilirubin_total"][-1, -1]) < 12.0:
        violations.append(
            f"Hy's Law intracellular bilirubin retention violated at severe necrosis=2.0: TBil={r_nec['serum_bilirubin_total'][-1, -1]:.2f} < 12.0"
        )

    u_bil = np.zeros((len(levels), len(CHANNELS), 160), dtype=np.float64)
    u_bil[:, 3, :] = levels[:, None]
    r_bil = compute_organ_trajectories(
        u_bil, dt_h, only_items=("serum_alkaline_phosphatase", "serum_bilirubin_total"), organ_bank=bank
    )
    if np.any(np.diff(r_bil["serum_alkaline_phosphatase"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: ALP not monotone non-decreasing in biliary_stasis")
    if np.any(np.diff(r_bil["serum_bilirubin_total"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: total bilirubin not monotone non-decreasing in biliary_stasis")

    u_alv = np.zeros((len(levels), len(CHANNELS), 72), dtype=np.float64)
    u_alv[:, 4, :] = levels[:, None]
    r_alv = compute_organ_trajectories(
        u_alv, dt_h, only_items=("oxygen_saturation", "arterial_pao2", "respiratory_rate"), organ_bank=bank
    )
    if np.any(np.diff(r_alv["oxygen_saturation"][:, -1]) > 1e-7):
        violations.append("Organ scan violated: SpO2 not monotone non-increasing in alveolar_shunt")
    if np.any(np.diff(r_alv["respiratory_rate"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: respiratory_rate not monotone non-decreasing in alveolar_shunt")

    u_shk = np.zeros((len(levels), len(CHANNELS), 72), dtype=np.float64)
    u_shk[:, 5, :] = levels[:, None]
    r_shk = compute_organ_trajectories(
        u_shk, dt_h, only_items=("serum_lactate", "systolic_blood_pressure", "serum_creatinine"), organ_bank=bank
    )
    if np.any(np.diff(r_shk["serum_lactate"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: serum_lactate not monotone non-decreasing in direct_shock")
    if np.any(np.diff(r_shk["systolic_blood_pressure"][:, -1]) > 1e-7):
        violations.append("Organ scan violated: SBP not monotone non-increasing in direct_shock")
    if np.any(np.diff(r_shk["serum_creatinine"][:, -1]) < -1e-7):
        violations.append("Organ scan violated: serum_creatinine not monotone non-decreasing in direct_shock")
    sys_shk = compute_systemic_coupled_readouts(u_shk, dt_h, organ_bank=bank)
    if not (60.0 <= float(sys_shk["diastolic_blood_pressure"][0, -1]) <= 90.0):
        violations.append("Healthy zero-point violated for diastolic_blood_pressure")
    if float(sys_shk["shock"][0, -1]) > 0.002:
        violations.append("Healthy zero-point violated for systemic clinical shock")
    if np.any(np.diff(sys_shk["diastolic_blood_pressure"][:, -1]) > 1e-7):
        violations.append("Systemic scan violated: DBP not monotone non-increasing in direct_shock")
    if np.any(np.diff(sys_shk["shock"][:, -1]) < -1e-7):
        violations.append("Systemic scan violated: clinical shock probability not monotone non-decreasing in direct_shock")
    sys_zero = compute_systemic_coupled_readouts(zero_u, dt_h, organ_bank=bank)
    if float(np.max(sys_zero["gallbladder_wall_thickening_reactive"])) > 1e-12:
        violations.append("Reactive gallbladder wall edema zero-point violated at zero hepatocyte_necrosis and biliary_stasis")
    for c_iid in CONSTITUTIONAL_INFLAMMATORY_ITEMS:
        ex_key = f"{c_iid}_excess"
        if float(np.max(np.abs(sys_zero[ex_key]))) > 1e-12:
            violations.append(f"Constitutional symptom zero-point violated for {c_iid} at zero il6_push/ifna_brake")
    u_il6_scan = np.zeros((len(levels), len(CHANNELS), 72), dtype=np.float64)
    u_il6_scan[:, 0, :] = levels[:, None]
    sys_il6 = compute_systemic_coupled_readouts(u_il6_scan, dt_h, organ_bank=bank)
    for c_iid in CONSTITUTIONAL_INFLAMMATORY_ITEMS:
        if np.any(np.diff(sys_il6[f"{c_iid}_excess"][:, -1]) < -1e-7):
            violations.append(f"Systemic scan violated: {c_iid}_excess not monotone non-decreasing in il6_push")
    r_temp_adult = compute_organ_trajectories(
        u_il6_scan, dt_h, modifiers=HostModifiers(age_years=40.0), only_items=("body_temperature",), organ_bank=bank
    )["body_temperature"][:, -1]
    r_temp_elder = compute_organ_trajectories(
        u_il6_scan, dt_h, modifiers=HostModifiers(age_years=85.0), only_items=("body_temperature",), organ_bank=bank
    )["body_temperature"][:, -1]
    if not (36.3 <= float(r_temp_elder[0]) <= 37.4):
        violations.append(f"Geriatric healthy zero-point violated for body_temperature: {r_temp_elder[0]:.3f}")
    if np.any(np.diff(r_temp_elder) < -1e-7):
        violations.append("Geriatric scan violated: body_temperature not monotone non-decreasing in il6_push at age=85")
    if float(r_temp_elder[-1] - 36.8) >= 0.80 * float(r_temp_adult[-1] - 36.8):
        violations.append("Geriatric pyrexia blunting violated: age=85 fever rise not attenuated relative to age=40")
    sys_nec = compute_systemic_coupled_readouts(u_nec, dt_h, organ_bank=bank)
    if np.any(np.diff(sys_nec["gallbladder_wall_thickening_reactive"][:, -1]) < -1e-7):
        violations.append("Systemic scan violated: reactive gallbladder wall edema not monotone in hepatocyte_necrosis")
    sys_bil = compute_systemic_coupled_readouts(u_bil, dt_h, organ_bank=bank)
    if np.any(np.diff(sys_bil["gallbladder_wall_thickening_reactive"][:, -1]) < -1e-7):
        violations.append("Systemic scan violated: reactive gallbladder wall edema not monotone in biliary_stasis")

    # 慢性腎予備能 (renal_capacity) 単調性・維持透析基線検査
    prev_ren_cr = 1e9
    for r_cap in (0.08, 0.25, 0.50, 1.0):
        cr_val = float(
            compute_organ_trajectories(
                zero_u, dt_h, HostModifiers(renal_capacity=r_cap), only_items=("serum_creatinine",), organ_bank=bank
            )["serum_creatinine"][-1]
        )
        if cr_val > prev_ren_cr + 1e-7:
            violations.append("Renal scan violated: serum_creatinine not monotone non-increasing in renal_capacity")
        if r_cap == 0.08 and cr_val < 8.0:
            violations.append(f"ESRD maintenance dialysis baseline violated at renal_capacity=0.08: Cr={cr_val:.2f} < 8.0")
        prev_ren_cr = cr_val

    # 5. 2時定数遅状態（marrow_mobilized / tubular_injury）の健康ゼロ点および二相性白血球減少・ショック後 ATN クレアチニン遷延検査
    ti_zero = compute_tubular_injury(np.full(t_steps, 0.35, dtype=np.float64), dt_h)
    if float(np.max(np.abs(ti_zero))) > 1e-12:
        violations.append(f"ATN zero-point violated: tubular_injury non-zero ({np.max(ti_zero):.4f}) at shock <= 0.35")
    mm_zero = exact_bathtub_integrate(np.zeros(t_steps, dtype=np.float64), dt_h, MARROW_MOBILIZE_HL_H, c0=0.0)
    if float(np.max(np.abs(mm_zero))) > 1e-12:
        violations.append("Marrow zero-point violated: marrow_mobilized non-zero at il6_push == 0")

    # 超急性重症敗血症ステップ（il6_push + direct_shock）による早期一過性白血球減少 (< 4.5) と骨髄動員後の白血球増多 (> 14.0)
    u_endo = np.zeros((len(CHANNELS), 56), dtype=np.float64)
    u_endo[0, 4:] = 1.8
    u_endo[5, 4:] = 1.0
    r_endo = compute_organ_trajectories(u_endo, dt_h, only_items=("white_blood_cell_count",), organ_bank=bank)
    wbc_early_min = float(np.min(r_endo["white_blood_cell_count"][6:15]))
    wbc_late = float(r_endo["white_blood_cell_count"][44])
    if wbc_early_min >= 4.5:
        violations.append(f"Endotoxemic biphasic WBC violated: early 2-10h min WBC = {wbc_early_min:.3f} >= 4.5")
    if wbc_late <= 14.0:
        violations.append(f"Marrow-mobilized WBC rebound violated: 40h WBC = {wbc_late:.3f} <= 14.0")

    # 12h 重症ショックパルス後の虚血性急性尿細管壊死（ATN）クレアチニン遷延（ショック完全離脱 +72h で Cr > 2.2 mg/dL；非ショック炎症では < 1.2 mg/dL）
    u_atn = np.zeros((len(CHANNELS), 108), dtype=np.float64)
    u_atn[0, :12] = 1.8
    u_atn[5, :12] = 1.1
    r_atn = compute_organ_trajectories(u_atn, dt_h, only_items=("serum_creatinine",), organ_bank=bank)
    cr_post_72h = float(r_atn["serum_creatinine"][84])
    if cr_post_72h <= 2.2:
        violations.append(f"Post-shock ATN hysteresis violated: +72h serum_creatinine = {cr_post_72h:.3f} <= 2.2")

    u_mild_inf = np.zeros((len(CHANNELS), 108), dtype=np.float64)
    u_mild_inf[0, :] = 1.0
    r_mild_inf = compute_organ_trajectories(u_mild_inf, dt_h, only_items=("serum_creatinine",), organ_bank=bank)
    cr_mild_max = float(np.max(r_mild_inf["serum_creatinine"]))
    if cr_mild_max >= 1.2:
        violations.append(f"Non-shock creatinine specificity violated: mild inflammation max Cr = {cr_mild_max:.3f} >= 1.2")

    return violations
