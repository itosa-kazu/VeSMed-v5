"""VeSMed V7 第三段：纯生理知识手填 D=24 手册与三大共享块（ReadoutBlock -> PatientBlock -> MechanismBlock）。

[历史快照说明（2026-12-13 第三步起）]
从第三步起，共享块与病卡的数值改由直接编辑 `v7/blocks/**/*.json` 维护，并经 `python -m v7.block_io --refresh-manifest`
刷新指纹；本脚本内硬编码的初始构造数值仅为第二步留档的历史快照（保留不删）。校验磁盘现存 JSON 块请使用 `--validate-only`。

严格遵守第三段填数铁律：
1. 全部权重仅凭生理学与内科学知识直接填入，零优化器、零病例拟合、不读 diag_out、不看练习病例、不抄 v6/cards；
2. 27 项共享浴缸连续项的清除半衰期 (half_life_h)、延迟 (lag_h) 与生理上下限沿用 v6/physiology.py BATHTUB_SPECS；
3. 格数 D = 24，标尺 0.0=健康 / 1.0=中等度 / 2.0=重症/危重；
4. 机制块按「先关全部反馈 -> 逐条开反馈扫稳定性」顺序验证，每轮四张体检表留档 v7/step3_fill_run/。

用法:
  python -u -m v7.build_shared_blocks --blocks-dir v7/blocks --out-dir v7/step3_fill_run
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from v6.physiology import BATHTUB_SPECS
from v6.schema import load_v6_vocab
from vocab.vocab import Vocab

from .block_io import (
    DEFAULT_BLOCKS_DIR,
    load_mechanism_block,
    load_patient_block,
    load_readout_block,
    load_state_manual,
    save_v7_system_and_manifest,
)
from .engine_blocks import (
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    ReadoutHead,
    SlotSpec,
    SparseMLPBlock,
    StateManual,
    V7System,
    get_v7_item_kinetics,
)
from .validate_block import run_four_health_tables, save_health_tables

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. D=24 状态线手册（每格一行：编号、含义、加入日期、默认时间常数）
# ---------------------------------------------------------------------------

SLOT_DEFINITIONS: tuple[tuple[int, str, str, float, str], ...] = (
    # 模块 0: 炎症・免疫 (Inflammation / Immune)
    (0, "il6_acute_phase", "全身IL-6・急性期炎症 / Systemic IL-6 & acute-phase inflammation (0=正常, 1=CRP~100, 2=CRP~280)", 3.0, "2026-12-13"),
    (1, "bacterial_pamp_neutrophil", "細菌性PAMPs・好中球動員 / Bacterial PAMP & neutrophil mobilization (0=正常, 1=WBC~15k/PCT~1.6, 2=WBC~23k/PCT~15)", 4.0, "2026-12-13"),
    (2, "hypothalamic_fever", "視床下部発熱ドライブ / Hypothalamic pyrexia drive (0=37.0℃, 1=38.7℃, 2=39.9℃)", 4.0, "2026-12-13"),
    (3, "catabolic_macrophage", "異化・マクロファージ活性化 / Catabolic & macrophage activation (0=正常, 1=Alb~3.4/Fer~520, 2=Alb~2.7/Fer~2100)", 24.0, "2026-12-13"),
    # 模块 1: 循環・灌流 (Hemodynamics / Perfusion)
    (4, "vasodilation_leak", "全身血管拡張・透過性亢進 / Systemic vasodilation & capillary leak (0=SBP120, 1=SBP98, 2=SBP74)", 4.0, "2026-12-13"),
    (5, "hypovolemia", "有効循環血漿量不足 / Intravascular volume depletion (0=正常, 1=中等度脱水, 2=高度循環虚脱)", 6.0, "2026-12-13"),
    (6, "tissue_hypoperfusion", "組織低灌流・嫌気代謝 / Tissue hypoperfusion & anaerobic lactate (0=Lac1.25, 1=Lac3.4, 2=Lac7.1)", 4.0, "2026-12-13"),
    (7, "sympathetic_drive", "交感神経頻脈ドライブ / Sympathetic chronotropic drive (0=HR75, 1=HR105, 2=HR133)", 3.0, "2026-12-13"),
    # 模块 2: 呼吸・肺 (Respiratory / Pulmonary)
    (8, "alveolar_consolidation", "肺胞炎症・実変 / Alveolar inflammation & consolidation (0=無, 1=大葉・区域浸潤, 2=広範両側浸潤)", 8.0, "2026-12-13"),
    (9, "vq_shunt_hypoxemia", "換気血流不均等・シャント / V/Q mismatch & intrapulmonary shunt (0=SpO2 97.5, 1=SpO2 90/PF270, 2=SpO2 82/PF140)", 6.0, "2026-12-13"),
    (10, "respiratory_drive", "呼吸ドライブ・頻呼吸 / Ventilatory drive & tachypnea (0=RR16, 1=RR25, 2=RR35)", 4.0, "2026-12-13"),
    (11, "airway_pleural_irritation", "気道・胸膜刺激 / Airway & pleural irritation (0=無, 1=咳嗽・喀痰, 2=高度咳嗽・胸膜痛・胸水)", 8.0, "2026-12-13"),
    # 模块 3: 肝・胆道 (Hepatobiliary)
    (12, "hepatocellular_injury", "肝細胞壊死・逸脱 / Hepatocellular injury (0=AST/ALT20, 1=AST/ALT~170, 2=AST/ALT~850)", 10.0, "2026-12-13"),
    (13, "biliary_cholestasis", "胆道内圧上昇・胆汁うっ滞 / Biliary obstruction & cholestasis (0=正常, 1=Bil3.8/ALP340, 2=Bil10/ALP840)", 12.0, "2026-12-13"),
    (14, "biliary_sepsis_translocation", "胆道局所炎症・菌血症移行 / Biliary wall inflammation & bacterial translocation (0=無, 1=RUQ痛・胆管炎, 2=化膿性胆管炎)", 8.0, "2026-12-13"),
    (15, "hepatic_synthetic_dysfunction", "肝合成能低下 / Hepatic synthetic dysfunction (0=INR1.05, 1=INR1.45, 2=INR2.20)", 18.0, "2026-12-13"),
    # 模块 4: 腎・電解質 (Renal / Electrolytes)
    (16, "aki_gfr_loss", "急性腎障害・GFR低下 / Acute kidney injury & GFR loss (0=Cr0.9, 1=Cr1.9, 2=Cr3.7)", 10.0, "2026-12-13"),
    (17, "urinary_tract_inflammation", "腎実質・尿路炎症 / Renal & urinary tract inflammation (0=無, 1=急性腎盂腎炎, 2=重症尿路感染)", 8.0, "2026-12-13"),
    (18, "siadh_hyponatremia", "SIADH・低ナトリウム血症ドライブ / SIADH & hyponatremia drive (0=Na140, 1=Na130, 2=Na120)", 12.0, "2026-12-13"),
    (19, "metabolic_acidosis", "代謝性アシドーシス負荷 / Metabolic acidosis load (0=pH7.40/HCO3 25.5, 1=pH7.31/HCO3 18, 2=pH7.18/HCO3 11)", 6.0, "2026-12-13"),
    # 模块 5: 凝固・血液・神経 (Coag / Heme / Neuro)
    (20, "dic_platelet_consumption", "凝固活性化・血小板消費 / Coagulopathy & platelet consumption (0=Plt250k, 1=Plt130k, 2=Plt55k)", 12.0, "2026-12-13"),
    (21, "encephalopathy_delirium", "敗血症性脳症・意識障害 / Encephalopathy & delirium (0=GCS15, 1=GCS13/錯乱, 2=GCS9/昏睡)", 8.0, "2026-12-13"),
    (22, "gi_myocyte_injury", "消化管・筋組織障害 / GI & myocyte injury (0=無, 1=下痢・軽度CK上昇, 2=高度下痢・横紋筋融解)", 10.0, "2026-12-13"),
    (23, "bacteremia_load", "菌血症・血行性播種負荷 / Bacteremia & bloodstream load (0=陰性, 1=中等度菌血症, 2=高負荷菌血症)", 8.0, "2026-12-13"),
)


def build_state_manual_d24() -> tuple[StateManual, dict[str, Any]]:
    slots = tuple(
        SlotSpec(slot_id=sid, hint=f"{key}: {desc}", added_on=added, default_tau_h=tau)
        for sid, key, desc, tau, added in SLOT_DEFINITIONS
    )
    manual = StateManual(slots=slots, dt_h=2.0, max_lag_h=48.0, h_dim=8)
    extra_docs = {
        "patient_feature_channels": [
            {"idx": 0, "name": "age_norm", "formula": "clip((age_years - 45)/40, -1.5, 2.0); 45yo=0.0, 85yo=1.0"},
            {"idx": 1, "name": "sex_reserved", "formula": "0.0 default"},
            {"idx": 2, "name": "cirrhosis_severity", "formula": "1.0 - liver_capacity in [0, 1]"},
            {"idx": 3, "name": "ckd_severity", "formula": "1.0 - renal_capacity in [0, 1]"},
            {"idx": 4, "name": "neutropenia_severity", "formula": "0.0 healthy -> 0.9 severe marrow suppression"},
            {"idx": 5, "name": "immunosuppression", "formula": "0.0 -> 1.0"},
            {"idx": 6, "name": "host_z", "formula": "individual latent reactivity in [-1.5, 1.5]"},
        ],
        "host_vector_h_meaning": [
            {"h_idx": 0, "meaning": "高齢発熱鈍麻 / Geriatric pyrexia blunting"},
            {"h_idx": 1, "meaning": "肝硬変・急性期蛋白産生低下 / Cirrhosis hepatic reserve loss"},
            {"h_idx": 2, "meaning": "慢性腎臓病・腎排泄予備能低下 / CKD renal reserve loss"},
            {"h_idx": 3, "meaning": "顆粒球減少・骨髄予備能低下 / Neutropenia & marrow suppression"},
            {"h_idx": 4, "meaning": "高齢虚弱・脳症/AKI脆弱性 / Geriatric frailty & encephalopathy susceptibility"},
            {"h_idx": 5, "meaning": "個体炎症反応強度 / Individual inflammatory reactivity"},
            {"h_idx": 6, "meaning": "個体循環予備能 / Individual hemodynamic vulnerability"},
            {"h_idx": 7, "meaning": "低Na・体液貯留脆弱性 / Hyponatremia & fluid vulnerability"},
        ],
        "treatments": [
            {"id": "start_betalactam_antibiotics", "waveform": "step", "target": "etio", "channel_idx": 0, "effect": "β-ラクタム系抗菌薬：定型細菌病灶 z0 を抑制 / Beta-lactam antimicrobial"},
            {"id": "start_atypical_coverage", "waveform": "step", "target": "etio", "channel_idx": 2, "effect": "非定型抗菌薬（マクロライド/キノロン）：細胞内病原体病灶 z0 を抑制 / Atypical antimicrobial"},
            {"id": "start_antibiotics", "waveform": "step", "target": "etio", "channel_idx": [0, 2], "effect": "広域経験的抗菌薬：etio ch 0 & 2 同時作動 / Broad empiric antimicrobials"},
            {"id": "ercp_biliary_drainage / source_control_drainage", "waveform": "step (+36h readout ch 1 pulse for ERCP)", "target": "etio", "channel_idx": 1, "effect": "胆道ドレナージ・ソースコントロール：閉塞/膿瘍 z1 と z0 を解除 / Source control drainage"},
            {"id": "start_corticosteroids", "waveform": "step", "target": ["phys", "readout"], "channel_idx": [0, 0], "effect": "副腎皮質ステロイド：炎症/発熱/血管拡張を緩和し WBC 軽度上昇 / Corticosteroids"},
            {"id": "iv_fluid_resuscitation", "waveform": "pulse (36-48h)", "target": "phys", "channel_idx": 1, "effect": "輸液蘇生：有効循環血漿量不足 (slot 5) を是正し灌流・乳酸・腎血流を改善 / IV fluids"},
            {"id": "start_vasopressors", "waveform": "step", "target": ["phys", "readout"], "channel_idx": [2, 3], "effect": "昇圧薬（ノルアドレナリン）：SBP/MAP を直接挙上、乳酸・病灶は消去しない / Vasopressors"},
            {"id": "start_tocilizumab", "waveform": "step", "target": ["phys", "readout"], "channel_idx": [3, 2], "effect": "トシリズマブ（抗IL-6R）：CRP 産生と発熱を強力抑制、病灶・PCT・WBC は持続 / Tocilizumab"},
        ],
        "kinetics_source": "27 bathtub items inherit half_life_h, lag_h, (min_val, max_val) verbatim from v6/physiology.py BATHTUB_SPECS.",
    }
    return manual, extra_docs


# ---------------------------------------------------------------------------
# 2. 确定性分段线性 ReLU 构造辅助（零点严格为 0、单调平滑饱和、支持精确 FiLM 缩放）
# ---------------------------------------------------------------------------


def _make_pwl_continuous_head(
    *,
    n_slots: int,
    n_tx: int,
    slot_weights_mod: Sequence[float],
    slot_weights_sat_delta: Sequence[float] | None = None,
    tx_delta_z: Sequence[float] = (),
    p_base_logit: float = -1.8,
    p_slot_gain: float = 4.8,
    sat_threshold: float = 1.05,
    sat_ratio_cap: float = 0.62,
    film_h_indices: Sequence[int] = (),
    film_gamma_scale: Sequence[float] = (),
) -> SparseMLPBlock:
    """构造单隐藏层 ReLU ReadoutHead（输入 <= 8 维，输出 2 维 (delta_z, p_logit)）：
    - 当全部读入格 = 0 且治疗 = 0 时，delta_z 严格为 0.000000（健康零点精确不动）；
    - 在 [0, 1.2] 呈线性斜率 slot_weights_mod，在 > 1.2 处经折点 relu(x - 1.2) 平滑饱和（防双病叠加越界）；
    - FiLM 仅作用于正向响应隐单元，保证健康零点下 γ(h)*0 = 0 恒成立！
    """
    n_in = n_slots + n_tx
    sat_d = slot_weights_sat_delta if slot_weights_sat_delta is not None else tuple(-0.35 * w for w in slot_weights_mod)
    # 隐层设计：
    # 0: 正向主响应单元 u_pos = relu(sum_j w_j * s_j) -> 受 FiLM 调制
    # 1: 饱和折点单元 u_sat = relu(sum_j |w_j| * s_j - 1.25 * max(|w|)) -> 防高载饱和失控
    # 2: 出现概率激活单元 u_p = relu(sum_j s_j)
    # 3..(3+n_tx-1): 治疗直通单元 u_tx_k = relu(a_tx_k)
    n_h = 3 + n_tx
    w0 = np.zeros((n_h, n_in), dtype=np.float64)
    b0 = np.zeros(n_h, dtype=np.float64)
    w1 = np.zeros((2, n_h), dtype=np.float64)
    b1 = np.zeros(2, dtype=np.float64)

    # 主响应方向（符号放 w1[0,0]，w0[0] 保持非负以便 ReLU 完美通过）
    sign = 1.0 if sum(slot_weights_mod) >= 0 else -1.0
    abs_w = [abs(float(w)) for w in slot_weights_mod]
    max_w = max(abs_w) if abs_w else 1.0
    for j in range(n_slots):
        w0[0, j] = abs_w[j] / max(max_w, 1e-6)
        w0[1, j] = abs_w[j] / max(max_w, 1e-6)
        w0[2, j] = 1.0
    b0[1] = -float(sat_threshold)  # 超过中等度阈值后柔和折弯防失控

    w1[0, 0] = sign * max_w
    # 饱和段斜率折减
    sat_ratio = abs(sum(sat_d)) / max(abs(sum(slot_weights_mod)), 1e-6)
    w1[0, 1] = -sign * max_w * min(sat_ratio, sat_ratio_cap)

    # 出现概率 p_logit：健康零点时 b1[1] = p_base_logit (~0.08)，格激活 >= 0.6 时迅速升至 0.85–0.98
    w1[1, 2] = p_slot_gain
    b1[1] = p_base_logit

    for k in range(n_tx):
        w0[3 + k, n_slots + k] = 1.0
        w1[0, 3 + k] = float(tx_delta_z[k]) if k < len(tx_delta_z) else 0.0

    fh_idx = tuple(int(i) for i in film_h_indices)
    if fh_idx:
        fwg = np.zeros((n_h, len(fh_idx)), dtype=np.float64)
        fwb = np.zeros((n_h, len(fh_idx)), dtype=np.float64)
        for ki, g_val in enumerate(film_gamma_scale):
            fwg[0, ki] = float(g_val)
            fwg[1, ki] = float(g_val) * 0.5
    else:
        fwg = None
        fwb = None

    return SparseMLPBlock(
        weights=(w0, w1),
        biases=(b0, b1),
        activation="relu",
        film_h_indices=fh_idx,
        film_w_gamma=fwg,
        film_w_beta=fwb,
    )


def _make_binary_head(
    *,
    n_slots: int,
    slot_gains: Sequence[float],
    p0: float,
    tx_gain: float = 0.0,
    n_tx: int = 0,
) -> SparseMLPBlock:
    """构造二值项 ReadoutHead：健康零点严格输出 logit(p0)，格激活时平滑升至高概率。"""
    n_in = n_slots + n_tx
    p0_c = min(max(float(p0), 0.005), 0.45)
    base_logit = math.log(p0_c / (1.0 - p0_c))
    n_h = 2 + n_tx
    w0 = np.zeros((n_h, n_in), dtype=np.float64)
    b0 = np.zeros(n_h, dtype=np.float64)
    w1 = np.zeros((1, n_h), dtype=np.float64)
    b1 = np.asarray([base_logit], dtype=np.float64)

    for j in range(n_slots):
        w0[0, j] = float(slot_gains[j])
        w0[1, j] = float(slot_gains[j])
    b0[1] = -4.5  # 高值饱和封顶防止 logit 爆炸
    w1[0, 0] = 1.0
    w1[0, 1] = -0.65
    for k in range(n_tx):
        w0[2 + k, n_slots + k] = 1.0
        w1[0, 2 + k] = float(tx_gain)

    return SparseMLPBlock(weights=(w0, w1), biases=(b0, b1), activation="relu")


# ---------------------------------------------------------------------------
# 3. 读数块（ReadoutBlock）：27 项共享浴缸 + 核心扩展连续项 + 核心全身/器官二值项
# ---------------------------------------------------------------------------


def build_readout_block(vocab: Vocab, *, round_num: int = 2) -> ReadoutBlock:
    """按生理学标尺（0=健康, 1=中度, 2=危重）手填 ReadoutBlock。
    round_num=1 为初填，round_num=2 纳入第 1 轮体检发现的微调（见 step3_fill_run 迭代记录）。
    """
    heads: dict[str, ReadoutHead] = {}

    def _add_cont(
        iid: str,
        read_slots: Sequence[int],
        slot_weights_mod: Sequence[float],
        *,
        read_lags_h: Sequence[float] | None = None,
        tx_channels: Sequence[int] = (),
        tx_delta_z: Sequence[float] = (),
        film_h: Sequence[int] = (),
        film_g: Sequence[float] = (),
        hl_override: float | None = None,
        lag_override: float | None = None,
        sat_delta: Sequence[float] | None = None,
        sat_threshold: float = 1.05,
        sat_ratio_cap: float = 0.62,
    ) -> None:
        it = vocab.items[iid]
        hl, lag = get_v7_item_kinetics(it)
        if hl_override is not None:
            hl = hl_override
        if lag_override is not None:
            lag = lag_override
        r_lags = tuple(float(v) for v in read_lags_h) if read_lags_h is not None else tuple(0.0 for _ in read_slots)
        p_base_l = -1.8 if round_num <= 3 else -2.4
        p_gain_l = 4.8 if round_num <= 3 else 14.0
        net = _make_pwl_continuous_head(
            n_slots=len(read_slots),
            n_tx=len(tx_channels),
            slot_weights_mod=slot_weights_mod,
            slot_weights_sat_delta=sat_delta,
            tx_delta_z=tx_delta_z,
            p_base_logit=p_base_l,
            p_slot_gain=p_gain_l,
            sat_threshold=sat_threshold,
            sat_ratio_cap=sat_ratio_cap,
            film_h_indices=film_h,
            film_gamma_scale=film_g,
        )
        heads[iid] = ReadoutHead(
            item_id=iid,
            kind="continuous",
            read_slots=tuple(int(s) for s in read_slots),
            read_lags_h=r_lags,
            readout_treatment_channels=tuple(int(c) for c in tx_channels),
            net=net,
            half_life_h=hl,
            lag_h=lag,
        )

    # --- A. 全部 27 项共享浴缸连续项（半衰期与延迟严格沿用 v6/physiology.py BATHTUB_SPECS）---
    # 1. 炎症・感染
    # CRP: log_scale, mid=1.0 mg/L; round 5 引入肝细胞 IL-6 受体早期饱和折点 (sat_threshold=0.75)，
    # 使刺激后 6-12h 起升、24h 达 20-45 mg/L、36-50h 接近峰值，同时维持肝硬変钝麻与托珠单抗压制
    crp_w = 4.75 if round_num <= 2 else (4.10 if round_num <= 4 else 5.80)
    crp_sat = (-1.65,) if round_num <= 2 else ((-2.65,) if round_num <= 4 else (-4.35,))
    crp_thr = 0.95 if round_num <= 4 else 0.75
    crp_cap = 0.68 if round_num <= 4 else 0.78
    toci_crp = -3.4 if round_num == 1 else (-3.8 if round_num <= 4 else -4.2)
    _add_cont("serum_crp", (0,), (crp_w,), sat_delta=crp_sat, sat_threshold=crp_thr, sat_ratio_cap=crp_cap, tx_channels=(2,), tx_delta_z=(toci_crp,), film_h=(1, 5), film_g=(-0.60 if round_num >= 3 else -0.48, 0.14))
    # PCT: log_scale, mid=0.0447; slot 1 + slot 23; 不受托珠单抗抑制！
    _add_cont("serum_procalcitonin", (1, 23), (3.1, 1.9), sat_delta=(-1.8, -1.0), sat_threshold=1.0, sat_ratio_cap=0.62, film_h=(5,), film_g=(0.12,))
    # Ferritin: log_scale, mid=70.7; slot 3 + slot 0
    _add_cont("serum_ferritin", (3, 0), (1.7, 0.7))
    # WBC: linear, mid=7.0; 粒缺(h[3] 经外层 tanh 后约 0.78，故 film_g=-1.26 可精确归零增幅)
    neu_g = -0.94 if round_num <= 2 else -1.26
    _add_cont("white_blood_cell_count", (1,), (8.5,), tx_channels=(0,), tx_delta_z=(3.2,), film_h=(3, 5), film_g=(neu_g, 0.15))
    # ANC: linear, mid=4.5; 粒缺(h[3])抑制
    _add_cont("absolute_neutrophil_count", (1,), (8.0,), tx_channels=(0,), tx_delta_z=(2.8,), film_h=(3,), film_g=(neu_g,))
    # Neutrophil %: linear, mid=57.5%
    _add_cont("neutrophil_fraction", (1,), (24.0,), tx_channels=(0,), tx_delta_z=(6.0,), film_h=(3,), film_g=(neu_g,))
    # Body temp: linear, mid=37.0; 高龄(h[0])钝麻发热
    elder_temp_g = -0.35 if round_num == 1 else (-0.48 if round_num == 2 else -0.58)
    _add_cont("body_temperature", (2,), (1.65,), tx_channels=(0, 2), tx_delta_z=(-0.60, -1.05), film_h=(0, 5), film_g=(elder_temp_g, 0.10))
    # Albumin: linear, mid=4.25; slot 3 + slot 15 -> 下降
    _add_cont("serum_albumin", (3, 15), (-0.70, -0.45))

    # 2. 肝・胆道（round 3 校正斜率与折点，使中度 AST/ALT ~200-450 U/L、Bil ~3.5-6.5 mg/dL）
    ast_w = (2.20, 1.15) if round_num <= 2 else (1.75, 0.75)
    alt_w = (2.25, 1.15) if round_num <= 2 else (1.80, 0.75)
    bil_w = (1.85, 0.55) if round_num <= 2 else (1.50, 0.40)
    dbil_w = (2.95, 0.75) if round_num <= 2 else (2.40, 0.55)
    _add_cont("serum_ast", (12, 13), ast_w, sat_delta=(-1.0, -0.4), sat_threshold=1.0, sat_ratio_cap=0.60, tx_channels=(1,), tx_delta_z=(0.25,))
    _add_cont("serum_alt", (12, 13), alt_w, sat_delta=(-1.0, -0.4), sat_threshold=1.0, sat_ratio_cap=0.60, tx_channels=(1,), tx_delta_z=(0.20,))
    _add_cont("serum_ldh", (12, 8, 6), (0.55, 0.35, 0.30))
    _add_cont("serum_alkaline_phosphatase", (13, 12), (1.35, 0.20), sat_delta=(-0.75, -0.10), sat_threshold=1.0, sat_ratio_cap=0.58)
    _add_cont("serum_gamma_glutamyl_transferase", (13, 12), (2.05, 0.35), sat_delta=(-1.15, -0.20), sat_threshold=1.0, sat_ratio_cap=0.58)
    _add_cont("serum_bilirubin_total", (13, 12), bil_w, sat_delta=(-0.85, -0.25), sat_threshold=1.0, sat_ratio_cap=0.60)
    _add_cont("serum_bilirubin_direct", (13, 12), dbil_w, sat_delta=(-1.35, -0.35), sat_threshold=1.0, sat_ratio_cap=0.60)
    _add_cont("prothrombin_time_inr", (15, 20), (0.42, 0.30))

    # 3. 呼吸・酸素化
    _add_cont("oxygen_saturation", (9,), (-7.5,))
    _add_cont("arterial_pao2", (9,), (-27.0,))
    _add_cont("pao2_fio2_ratio", (9,), (-175.0,))
    _add_cont("respiratory_rate", (10,), (9.5,))

    # 4. 循環・灌流
    _add_cont("heart_rate", (7,), (29.0,), film_h=(6,), film_g=(0.10,))
    # SBP & MAP: 昇圧薬 (readout ch 3) 直接抬高血压，但不清乳酸！
    vp_sbp = 22.0 if round_num == 1 else 26.0
    vp_map = 16.0 if round_num == 1 else 20.0
    _add_cont("systolic_blood_pressure", (4, 5), (-22.0, -10.0), tx_channels=(3,), tx_delta_z=(vp_sbp,), film_h=(6,), film_g=(0.15,))
    _add_cont("mean_arterial_pressure", (4, 5), (-16.0, -7.5), tx_channels=(3,), tx_delta_z=(vp_map,), film_h=(6,), film_g=(0.15,))
    # Lactate: 仅读 slot 6 (组织低灌流)，不接昇圧薬读数通道！
    _add_cont("serum_lactate", (6,), (2.25,))

    # 5. 腎・凝固
    _add_cont("serum_creatinine", (16,), (1.05,), film_h=(2,), film_g=(0.75,))
    _add_cont("blood_urea_nitrogen", (16, 5), (21.0, 9.0), film_h=(2,), film_g=(0.55,))
    _add_cont("platelet_count", (20,), (-120.0,))

    # --- B. 核心非浴缸连续项（显式给出 half_life_h 与 lag_h）---
    _add_cont("serum_sodium", (18,), (-10.0,), hl_override=24.0, lag_override=8.0, film_h=(7,), film_g=(0.25,))
    _add_cont("serum_creatine_kinase", (22,), (1.65,), hl_override=24.0, lag_override=6.0)
    _add_cont("arterial_ph", (19,), (-0.095,), hl_override=4.0, lag_override=0.0)
    _add_cont("serum_bicarbonate", (19,), (-6.5,), hl_override=8.0, lag_override=0.0)
    _add_cont("d_dimer", (20, 0), (1.80, 0.70), hl_override=18.0, lag_override=4.0)
    _add_cont("glasgow_coma_scale", (21,), (-2.4,), hl_override=6.0, lag_override=0.0, film_h=(4,), film_g=(0.35,))
    _add_cont("diastolic_blood_pressure", (4, 5), (-14.0, -6.0), tx_channels=(3,), tx_delta_z=(14.0,), hl_override=2.0, lag_override=0.0)
    _add_cont("serum_potassium", (16, 19), (0.65, 0.35), hl_override=12.0, lag_override=2.0)
    _add_cont("serum_glucose", (0,), (45.0,), tx_channels=(0,), tx_delta_z=(40.0,), hl_override=6.0, lag_override=0.0)
    _add_cont("prothrombin_time_seconds", (15, 20), (4.5, 3.0), hl_override=24.0, lag_override=12.0)
    _add_cont("urine_output", (16, 5), (-0.45, -0.35), hl_override=4.0, lag_override=0.0)

    # --- C. 核心全身与器官二值项（覆盖全身感染、肺、胆道、泌尿、休克、菌血症等）---
    binary_specs: tuple[tuple[str, tuple[int, ...], tuple[float, ...], float], ...] = (
        ("fever_history", (2,), (4.8,), 0.0),
        ("chills_rigors", (1, 2), (2.4, 2.2), 0.0),
        ("fatigue_malaise", (0, 3), (2.5, 2.0), 0.0),
        ("anorexia_poor_oral_intake", (0, 3), (2.2, 1.8), 0.0),
        ("shock", (4, 6), (3.4, 2.8), 0.0),
        ("dehydration_signs", (5,), (4.2,), 0.0),
        ("altered_mental_status", (21,), (4.6,), 0.0),
        ("cough", (11, 8), (3.4, 2.4), 0.0),
        ("dyspnea", (9, 10), (3.5, 2.5), 0.0),
        ("pulmonary_infiltrate", (8,), (5.2,), 2.0),
        ("pulmonary_consolidation", (8,), (4.6,), 2.0),
        ("crackles", (8,), (4.4,), 0.0),
        ("jaundice", (13,), (5.2,), 6.0),
        ("dark_urine", (13,), (4.2,), 4.0),
        ("right_upper_quadrant_pain", (14,), (5.0,), 0.0),
        ("right_upper_quadrant_tenderness", (14,), (5.0,), 0.0),
        ("biliary_duct_dilation", (13,), (4.8,), 2.0),
        ("abdominal_pain", (14, 22), (3.2, 2.8), 0.0),
        ("diarrhea", (22,), (4.6,), 0.0),
        ("flank_pain", (17,), (5.2,), 0.0),
        ("cva_tenderness", (17,), (5.2,), 0.0),
        ("dysuria", (17,), (4.5,), 0.0),
        ("urine_leukocyte_esterase_positivity", (17,), (5.0,), 0.0),
        ("urine_nitrite_positivity", (17,), (4.6,), 0.0),
        ("blood_culture_positivity", (23,), (4.5,), 0.0),
        ("gram_negative_bacteremia", (23, 14), (2.8, 2.6), 0.0),
    )
    for iid, r_slots, r_gains, lag_h in binary_specs:
        if iid not in vocab.items:
            continue
        it = vocab.items[iid]
        p0 = float(it.healthy_prevalence or 0.01)
        net_b = _make_binary_head(n_slots=len(r_slots), slot_gains=r_gains, p0=p0)
        heads[iid] = ReadoutHead(
            item_id=iid,
            kind="binary",
            read_slots=r_slots,
            read_lags_h=tuple(0.0 for _ in r_slots),
            readout_treatment_channels=(),
            net=net_b,
            half_life_h=12.0,
            lag_h=lag_h,
        )

    return ReadoutBlock(heads=heads)


# ---------------------------------------------------------------------------
# 4. 病人块（PatientBlock）：s0 + 8 维宿主调制向量 h + 慢病基础化验偏移
# ---------------------------------------------------------------------------


def build_patient_block(*, round_num: int = 2) -> PatientBlock:
    """7 维患者特征 -> (s0 稀疏写 4 格, h 8 维, 慢病个人基础化验偏移)。
    严格零点保障：标准 45 岁健康成人 x = [0,0,0,0,0,0,0] 时，s0=0, h=0, baseline_shift=0！
    """
    # s0_net: 7 -> 6 -> 4（写慢病轻度基础稳态占位 [15, 16, 18, 20]，健康时恒为 0）
    # 慢病基础化验主要由 baseline_net 表达，s0 保持为 0（避免把慢病基线混成急性器官负荷！）
    w0_s0 = np.zeros((4, 7), dtype=np.float64)
    b0_s0 = np.zeros(4, dtype=np.float64)
    w1_s0 = np.zeros((4, 4), dtype=np.float64)
    b1_s0 = np.zeros(4, dtype=np.float64)
    s0_net = SparseMLPBlock(weights=(w0_s0, w1_s0), biases=(b0_s0, b1_s0), activation="relu")

    # h_net: 7 -> 8 -> 8 (activation="tanh", zero bias -> x=0 时 h=0 精确恒等!)
    # x = [age_norm, sex, cirrhosis, ckd, neutropenia, immunosup, host_z]
    w0_h = np.zeros((8, 7), dtype=np.float64)
    b0_h = np.zeros(8, dtype=np.float64)
    w1_h = np.zeros((8, 8), dtype=np.float64)
    b1_h = np.zeros(8, dtype=np.float64)
    # 隐单元 0: 高龄正部 -> h[0] 高龄发热钝麻 & h[4] 高龄虚弱
    w0_h[0, 0] = 1.0
    w0_h[1, 2] = 1.0   # cirrhosis -> h[1]
    w0_h[2, 3] = 1.0   # ckd -> h[2]
    w0_h[3, 4] = 1.0   # neutropenia -> h[3]
    w0_h[4, 5] = 0.6   # immunosup -> 辅助 h[3]
    w0_h[5, 6] = 1.0   # host_z -> h[5] 炎症个体差异
    w0_h[6, 0] = 0.6; w0_h[6, 6] = -0.5  # h[6] 循环脆弱性
    w0_h[7, 2] = 0.5; w0_h[7, 3] = 0.5; w0_h[7, 0] = 0.4  # h[7] 低 Na 脆弱性

    # 输出映射（tanh(1.0)=0.7616，按 1/0.76 ≈ 1.31 标定使典型慢病强度 1.0 输出 h ≈ 1.0）
    w1_h[0, 0] = 1.30                    # h[0]: 高龄发热钝麻 (85yo -> ~1.0)
    w1_h[1, 1] = 1.35                    # h[1]: 肝硬変 CRP 钝麻
    w1_h[2, 2] = 1.35                    # h[2]: CKD AKI 易感
    w1_h[3, 3] = 1.35; w1_h[3, 4] = 0.15 # h[3]: 粒缺抑制白细胞
    w1_h[4, 0] = 1.25                    # h[4]: 高龄脑症/AKI 脆弱
    w1_h[5, 5] = 1.00                    # h[5]: 个体炎症反应
    w1_h[6, 6] = 0.90                    # h[6]: 循环脆弱
    w1_h[7, 7] = 1.00                    # h[7]: 低 Na 脆弱
    h_net = SparseMLPBlock(weights=(w0_h, w1_h), biases=(b0_h, b1_h), activation="tanh")

    # baseline_net: 7 -> 6 -> 8 项慢病个人平时基础化验偏移（在变换空间 Δz，x=0 严格为 0！）
    base_items = (
        "serum_creatinine",         # 0: CKD -> +1.6 mg/dL (Cr 0.9 -> 2.2)
        "blood_urea_nitrogen",      # 1: CKD -> +28 mg/dL (BUN 13.5 -> 36)
        "serum_bilirubin_total",    # 2: cirrhosis -> +1.15 log (Bil 0.6 -> 1.9)
        "serum_bilirubin_direct",   # 3: cirrhosis -> +1.10 log
        "prothrombin_time_inr",     # 4: cirrhosis -> +0.55 (INR 1.05 -> 1.52)
        "serum_albumin",            # 5: cirrhosis -> -1.35 (Alb 4.25 -> 3.10)
        "platelet_count",           # 6: cirrhosis -> -155 (Plt 250 -> 118)
        "white_blood_cell_count",   # 7: neutropenia -> -6.1 (WBC 7.0 -> 1.5)
        "absolute_neutrophil_count",# 8: neutropenia -> -4.1 (ANC 4.5 -> 0.8)
        "neutrophil_fraction",      # 9: neutropenia -> -36% (57.5 -> 25%)
    )
    w0_b = np.zeros((4, 7), dtype=np.float64)
    b0_b = np.zeros(4, dtype=np.float64)
    w0_b[0, 2] = 1.0  # cirrhosis >= 0
    w0_b[1, 3] = 1.0  # ckd >= 0
    w0_b[2, 4] = 1.0  # neutropenia >= 0
    w0_b[3, 0] = 1.0  # age > 45 mild baseline Cr/Alb drift

    w1_b = np.zeros((len(base_items), 4), dtype=np.float64)
    b1_b = np.zeros(len(base_items), dtype=np.float64)
    # CKD (unit 1)
    w1_b[0, 1] = 1.75 if round_num >= 2 else 1.50
    w1_b[1, 1] = 30.0
    # Cirrhosis (unit 0)
    w1_b[2, 0] = 1.25
    w1_b[3, 0] = 1.20
    w1_b[4, 0] = 0.58
    w1_b[5, 0] = -1.40
    w1_b[6, 0] = -160.0
    # Neutropenia (unit 2)
    w1_b[7, 2] = -6.30
    w1_b[8, 2] = -4.30
    w1_b[9, 2] = -38.0
    # Mild age drift (unit 3): 85yo baseline Alb -0.25, Cr +0.15
    w1_b[0, 3] = 0.15
    w1_b[5, 3] = -0.25

    baseline_net = SparseMLPBlock(weights=(w0_b, w1_b), biases=(b0_b, b1_b), activation="relu")
    return PatientBlock(
        write_s0_slots=(15, 16, 18, 20),
        h_dim=8,
        s0_net=s0_net,
        h_net=h_net,
        baseline_item_ids=base_items,
        baseline_net=baseline_net,
        n_host_latents=1,
    )


# ---------------------------------------------------------------------------
# 5. 机制块（MechanismBlock）：6 个前馈器官子块 + 2 条显式有界反馈子块
# ---------------------------------------------------------------------------


def _make_mech_subblock_mlp(
    *,
    n_in: int,
    n_out: int,
    gain_matrix: np.ndarray,      # (n_out, n_in) 线性生理耦合增益
    sat_threshold: float = 2.2,   # 超过 2.2 时平滑限幅，防双病叠加触顶 4.0
    sat_damping: float = 0.65,
    film_h_indices: Sequence[int] = (),
    film_gamma_per_out: np.ndarray | None = None,  # (n_out, len(film_h))
) -> SparseMLPBlock:
    """用 2*n_out 个 ReLU 隐单元精确编码带饱和保护与 FiLM 宿主调制的机制子块。
    - 全零输入 -> 全零输出（健康零点绝对不动）；
    - 对每个输出格 k：u_k = relu(gain[k] · x)（带 FiLM γ_k(h)），u_{sat,k} = relu(gain[k] · x - sat_threshold)；
      out[k] = u_k - sat_damping * u_{sat,k}，既保持 0/1/2 标尺线性精确，又在双病叠加 >2.2 时自动柔和限幅！
    """
    n_h = 2 * n_out
    w0 = np.zeros((n_h, n_in), dtype=np.float64)
    b0 = np.zeros(n_h, dtype=np.float64)
    w1 = np.zeros((n_out, n_h), dtype=np.float64)
    b1 = np.zeros(n_out, dtype=np.float64)

    for k in range(n_out):
        w0[k, :] = gain_matrix[k, :]
        w0[n_out + k, :] = gain_matrix[k, :]
        b0[n_out + k] = -sat_threshold
        w1[k, k] = 1.0
        w1[k, n_out + k] = -sat_damping

    fh_idx = tuple(int(i) for i in film_h_indices)
    if fh_idx and film_gamma_per_out is not None:
        fwg = np.zeros((n_h, len(fh_idx)), dtype=np.float64)
        fwb = np.zeros((n_h, len(fh_idx)), dtype=np.float64)
        for k in range(n_out):
            fwg[k, :] = film_gamma_per_out[k, :]
            fwg[n_out + k, :] = film_gamma_per_out[k, :] * 0.5
    else:
        fwg = None
        fwb = None

    return SparseMLPBlock(
        weights=(w0, w1),
        biases=(b0, b1),
        activation="relu",
        film_h_indices=fh_idx,
        film_w_gamma=fwg,
        film_w_beta=fwb,
    )


def build_mechanism_block(*, round_num: int = 2, include_feedback_ids: Sequence[str] = ("fb_septic_shock", "fb_hypoxemia_strain")) -> MechanismBlock:
    """构造 6 个前馈器官机制子块 + 最多 2 条可逐条开启的有界生理反馈子块（每子块输入严格 <= 8 维）。"""
    sbs: list[MechanismSubblock] = []

    # --- 子块 0：炎症・免疫 [writes 0, 1, 2, 3] ---
    # 输入 (8 维): read=(0[lag 2h], 23[lag 2h]) + drive=(0, 1, 2, 3) + phys=(0[steroid], 3[toci])
    g0 = np.zeros((4, 8), dtype=np.float64)
    # slot 0 (il6_acute_phase): du0 + 0.35*s23(bacteremia) - 0.45*steroid - 0.35*toci
    g0[0, 1] = 0.30; g0[0, 2] = 1.00; g0[0, 6] = -0.45; g0[0, 7] = -0.35
    # slot 1 (bacterial_pamp_neutrophil): du1 + 0.30*s23 (不受 toci 抑制!)
    g0[1, 1] = 0.30; g0[1, 3] = 1.00
    # slot 2 (hypothalamic_fever): du2 + 0.65*s0(IL-6发热) - 0.40*steroid - 0.55*toci
    g0[2, 0] = 0.65; g0[2, 4] = 0.85; g0[2, 6] = -0.40; g0[2, 7] = -0.55
    # slot 3 (catabolic_macrophage): du3 + 0.55*s0(滞后消耗)
    g0[3, 0] = 0.55; g0[3, 5] = 0.85
    fg0 = np.zeros((4, 2), dtype=np.float64)  # film h=(0[elderly], 5[host_z])
    fg0[0, 1] = 0.12
    fg0[2, 0] = -0.25 if round_num >= 2 else -0.15  # 高龄也在中枢层轻度钝麻
    sbs.append(MechanismSubblock(
        subblock_id="mech_0_inflammation",
        read_slots=(0, 23), read_lags_h=(4.0, 2.0),
        drive_slots=(0, 1, 2, 3), phys_treatment_channels=(0, 3),
        write_slots=(0, 1, 2, 3),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g0, film_h_indices=(0, 5), film_gamma_per_out=fg0),
        is_feedback=False,
    ))

    # --- 子块 1：循環・灌流 [writes 4, 5, 6, 7] ---
    # 输入 (8 维): read=(0[lag 2h], 2[lag 0h], 4[lag 2h], 5[lag 0h], 23[lag 2h]) + drive=(4, 5) + phys=(1[iv_fluid])
    # 注意: 仅让 4->6, 5->6 前馈（不让 4 反馈回 4 形成自激），phys ch 1 (输液) 直接缓解 slot 5 (低血容量)！
    g1 = np.zeros((4, 8), dtype=np.float64)
    # slot 4 (vasodilation_leak): du4 + 0.38*s0(IL-6) + 0.55*s23(菌血症)
    g1[0, 0] = 0.38; g1[0, 4] = 0.55; g1[0, 5] = 0.90
    # slot 5 (hypovolemia): du5 + 0.35*s4(渗漏) + 0.20*s2(高热隐性失水) - 0.85*iv_fluid(ch1)
    g1[1, 1] = 0.20; g1[1, 2] = 0.35; g1[1, 6] = 0.95; g1[1, 7] = -0.85
    # slot 6 (tissue_hypoperfusion): 0.62*s4(血管扩张低血压) + 0.55*s5(低血容量) - 0.15*iv_fluid
    g1[2, 2] = 0.62; g1[2, 3] = 0.55; g1[2, 7] = -0.20
    # slot 7 (sympathetic_drive): 0.45*s2(发热) + 0.55*s4(血管扩张) + 0.45*s5(低血容量)
    g1[3, 1] = 0.45; g1[3, 2] = 0.55; g1[3, 3] = 0.45
    fg1 = np.zeros((4, 2), dtype=np.float64)  # film h=(3[neutropenia], 6[hemo_vuln])
    fg1[0, 0] = 0.35; fg1[0, 1] = 0.15  # 粒缺时脓毒症血管麻痹更重
    fg1[2, 0] = 0.35; fg1[2, 1] = 0.15
    sbs.append(MechanismSubblock(
        subblock_id="mech_1_hemodynamics",
        read_slots=(0, 2, 4, 5, 23), read_lags_h=(2.0, 0.0, 2.0, 0.0, 2.0),
        drive_slots=(4, 5), phys_treatment_channels=(1,),
        write_slots=(4, 5, 6, 7),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g1, film_h_indices=(3, 6), film_gamma_per_out=fg1),
        is_feedback=False,
    ))

    # --- 子块 2：呼吸・肺 [writes 8, 9, 10, 11] ---
    # 输入 (8 维): read=(2[fever], 8[alveolar], 9[hypox], 19[acidosis]) + drive=(8, 9, 10, 11)
    g2 = np.zeros((4, 8), dtype=np.float64)
    # slot 8 (alveolar_consolidation): du8
    g2[0, 4] = 1.00
    # slot 9 (vq_shunt_hypoxemia): 0.85*s8(肺胞実変) + du9
    g2[1, 1] = 0.85; g2[1, 5] = 0.90
    # slot 10 (respiratory_drive): 0.72*s9(低酸素) + 0.50*s19(酸中毒 Kussmaul) + 0.25*s2(発熱) + du10
    g2[2, 0] = 0.25; g2[2, 2] = 0.72; g2[2, 3] = 0.50; g2[2, 6] = 0.80
    # slot 11 (airway_pleural_irritation): 0.55*s8 + du11
    g2[3, 1] = 0.55; g2[3, 7] = 0.90
    sbs.append(MechanismSubblock(
        subblock_id="mech_2_respiratory",
        read_slots=(2, 8, 9, 19), read_lags_h=(0.0, 2.0, 0.0, 2.0),
        drive_slots=(8, 9, 10, 11), phys_treatment_channels=(),
        write_slots=(8, 9, 10, 11),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g2),
        is_feedback=False,
    ))

    # --- 子块 3：肝・胆道 [writes 12, 13, 14, 15] ---
    # 输入 (8 维): read=(6[hypoperfusion], 12[hep], 13[chol], 14[biliary_inf]) + drive=(12, 13, 14, 15)
    g3 = np.zeros((4, 8), dtype=np.float64)
    # slot 12 (hepatocellular_injury): du12 + 0.30*s6(虚血性肝障害) + 0.28*s13(胆汁うっ滞二次性肝細胞障害) + 0.25*s14
    g3[0, 0] = 0.30; g3[0, 2] = 0.28; g3[0, 3] = 0.25; g3[0, 4] = 1.00
    # slot 13 (biliary_cholestasis): du13 + 0.30*s14(胆管壁浮腫)
    g3[1, 3] = 0.30; g3[1, 5] = 1.00
    # slot 14 (biliary_sepsis_translocation): du14 + 0.20*s13(胆道内圧)
    g3[2, 2] = 0.20; g3[2, 6] = 1.00
    # slot 15 (hepatic_synthetic_dysfunction): du15 + 0.50*s12 + 0.25*s6
    g3[3, 0] = 0.25; g3[3, 1] = 0.50; g3[3, 7] = 0.90
    fg3 = np.zeros((4, 1), dtype=np.float64)  # h[1] cirrhosis amplifies synthetic dysfunction
    fg3[3, 0] = 0.45
    sbs.append(MechanismSubblock(
        subblock_id="mech_3_hepatobiliary",
        read_slots=(6, 12, 13, 14), read_lags_h=(4.0, 6.0, 4.0, 2.0),
        drive_slots=(12, 13, 14, 15), phys_treatment_channels=(),
        write_slots=(12, 13, 14, 15),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g3, film_h_indices=(1,), film_gamma_per_out=fg3),
        is_feedback=False,
    ))

    # --- 子块 4：腎・電解質 [writes 16, 17, 18, 19] ---
    # 输入 (8 维): read=(5[hypovol], 6[hypoperf], 16[aki], 8[alveolar]) + drive=(16, 17, 18, 19)
    g4 = np.zeros((4, 8), dtype=np.float64)
    # slot 16 (aki_gfr_loss): du16 + 0.50*s6(腎低灌流) + 0.40*s5(腎前性脱水)
    g4[0, 0] = 0.40; g4[0, 1] = 0.50; g4[0, 4] = 1.00
    # slot 17 (urinary_tract_inflammation): du17
    g4[1, 5] = 1.00
    # slot 18 (siadh_hyponatremia): du18 + 0.15*s8(肺病変軽度SIADH)
    g4[2, 3] = 0.15; g4[2, 6] = 1.00
    # slot 19 (metabolic_acidosis): du19 + 0.65*s6(乳酸アシドーシス) + 0.35*s16(腎性アシドーシス)
    g4[3, 1] = 0.65; g4[3, 2] = 0.35; g4[3, 7] = 0.90
    fg4 = np.zeros((4, 2), dtype=np.float64)  # h=(2[ckd], 4[elderly_frailty])
    fg4[0, 0] = 0.50; fg4[0, 1] = 0.25
    sbs.append(MechanismSubblock(
        subblock_id="mech_4_renal_electrolyte",
        read_slots=(5, 6, 16, 8), read_lags_h=(2.0, 4.0, 4.0, 6.0),
        drive_slots=(16, 17, 18, 19), phys_treatment_channels=(),
        write_slots=(16, 17, 18, 19),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g4, film_h_indices=(2, 4), film_gamma_per_out=fg4),
        is_feedback=False,
    ))

    # --- 子块 5：凝固・血液・神経・菌血症 [writes 20, 21, 22, 23] ---
    # 输入 (8 维): read=(0[il6], 6[hypoperf], 9[hypox], 14[biliary_inf], 18[siadh]) + drive=(20, 22, 23)
    g5 = np.zeros((4, 8), dtype=np.float64)
    # slot 20 (dic_platelet_consumption): du20 + 0.35*s0 + 0.45*s6 + 0.35*du23
    g5[0, 0] = 0.32; g5[0, 1] = 0.45; g5[0, 5] = 0.90; g5[0, 7] = 0.32
    # slot 21 (encephalopathy_delirium): 0.22*s0 + 0.45*s6 + 0.40*s9 + 0.45*s18(低Na脳症)
    g5[1, 0] = 0.22; g5[1, 1] = 0.45; g5[1, 2] = 0.40; g5[1, 4] = 0.45
    # slot 22 (gi_myocyte_injury): du22
    g5[2, 6] = 1.00
    # slot 23 (bacteremia_load): du23 + 0.65*s14(胆道菌血症移行)
    g5[3, 3] = 0.65; g5[3, 7] = 0.95
    fg5 = np.zeros((4, 2), dtype=np.float64)  # h=(3[neutropenia], 4[elderly_frailty])
    fg5[1, 1] = 0.45  # 高龄更容易谵妄/脑病
    fg5[3, 0] = 0.55  # 粒缺菌血症负荷放大
    sbs.append(MechanismSubblock(
        subblock_id="mech_5_coag_neuro_bacteremia",
        read_slots=(0, 6, 9, 14, 18), read_lags_h=(4.0, 2.0, 2.0, 2.0, 4.0),
        drive_slots=(20, 22, 23), phys_treatment_channels=(),
        write_slots=(20, 21, 22, 23),
        net=_make_mech_subblock_mlp(n_in=8, n_out=4, gain_matrix=g5, film_h_indices=(3, 4), film_gamma_per_out=fg5),
        is_feedback=False,
    ))

    # --- 反馈子块（默认先关、逐条开启并扫稳定；有界阈值启动 + 严格上限 <= 0.30，确保谱半径 << 1）---
    if "fb_septic_shock" in include_feedback_ids:
        # 反馈 1：严重组织低灌流 (slot 6 > 1.0) + 高菌血症 (slot 23 > 0.8) 轻度放大血管麻痹 (slot 4) 与全身炎症 (slot 0)
        # 2 个输入 -> 4 个 ReLU 单元（带阈值与上限封顶）-> 写 (0, 4)
        w0_f1 = np.asarray([[1.0, 0.5], [1.0, 0.5], [0.5, 1.0], [0.5, 1.0]], dtype=np.float64)
        b0_f1 = np.asarray([-1.2, -2.4, -1.0, -2.2], dtype=np.float64)
        w1_f1 = np.asarray([[0.18, -0.18, 0.0, 0.0], [0.0, 0.0, 0.22, -0.22]], dtype=np.float64)
        b1_f1 = np.zeros(2, dtype=np.float64)
        sbs.append(MechanismSubblock(
            subblock_id="fb_septic_shock",
            read_slots=(6, 23), read_lags_h=(4.0, 4.0),
            drive_slots=(), phys_treatment_channels=(),
            write_slots=(0, 4),
            net=SparseMLPBlock(weights=(w0_f1, w1_f1), biases=(b0_f1, b1_f1), activation="relu"),
            is_feedback=True,
        ))

    if "fb_hypoxemia_strain" in include_feedback_ids:
        # 反馈 2：严重低氧 (slot 9 > 1.0) + 酸中毒 (slot 19 > 0.8) 轻度放大组织低灌流 (slot 6) 与交感驱动 (slot 7)
        w0_f2 = np.asarray([[1.0, 0.6], [1.0, 0.6], [0.8, 0.5], [0.8, 0.5]], dtype=np.float64)
        b0_f2 = np.asarray([-1.1, -2.3, -1.0, -2.2], dtype=np.float64)
        w1_f2 = np.asarray([[0.18, -0.18, 0.0, 0.0], [0.0, 0.0, 0.20, -0.20]], dtype=np.float64)
        b1_f2 = np.zeros(2, dtype=np.float64)
        sbs.append(MechanismSubblock(
            subblock_id="fb_hypoxemia_strain",
            read_slots=(9, 19), read_lags_h=(4.0, 4.0),
            drive_slots=(), phys_treatment_channels=(),
            write_slots=(6, 7),
            net=SparseMLPBlock(weights=(w0_f2, w1_f2), biases=(b0_f2, b1_f2), activation="relu"),
            is_feedback=True,
        ))

    return MechanismBlock(subblocks=tuple(sbs))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Build V7 D=24 manual & 3 shared blocks and run multi-round health tables.")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step3_fill_run")
    ap.add_argument("--round-tag", type=str, default="shared_validate", help="校验输出文件名前缀（仅 --validate-only 模式使用）")
    ap.add_argument("--validate-only", action="store_true", help="不跑 builder、不改写块 JSON，直接从 --blocks-dir 读取共享块跑四张体检表")
    ap.add_argument("--rerun-historical-rounds", action="store_true", help="Also rerun rounds 1-3 (off by default to preserve historical round1-3 outputs).")
    args = ap.parse_args(argv)

    vocab = load_v6_vocab()

    if args.validate_only:
        bdir = args.blocks_dir.resolve()
        manual_disk = load_state_manual(bdir / "state_manual.json")
        pb_disk = load_patient_block(bdir / "patient_block.json")
        mb_disk = load_mechanism_block(bdir / "mechanism_block.json")
        rb_disk = load_readout_block(bdir / "readout_block.json")

        non_fb_sbs = tuple(sb for sb in mb_disk.subblocks if not sb.is_feedback)
        fb_sbs = tuple(sb for sb in mb_disk.subblocks if sb.is_feedback)
        val_runs: list[tuple[str, MechanismBlock, bool]] = [
            (f"{args.round_tag}_no_fb", MechanismBlock(subblocks=non_fb_sbs), False),
        ]
        if len(fb_sbs) >= 2:
            val_runs.append((f"{args.round_tag}_fb1_only", MechanismBlock(subblocks=non_fb_sbs + (fb_sbs[0],)), True))
        val_runs.append((f"{args.round_tag}_with_fb", mb_disk, True))

        for fb_tag, mb_cur, en_fb in val_runs:
            sys_cur = V7System(
                manual=manual_disk,
                patient_block=pb_disk,
                mechanism_block=mb_cur,
                readout_block=rb_disk,
                disease_blocks={},
            )
            rep = run_four_health_tables(sys_cur, vocab, enable_feedback=en_fb, tag=fb_tag)
            save_health_tables(rep, args.out_dir, fb_tag)
            print(f"[validate-only {fb_tag}] {rep['checks_passed']}/{rep['checks_total']} passed; failed={len(rep['failed_checks'])}", flush=True)
            for fc in rep["failed_checks"]:
                print(f"  FAIL [{fc['table']}] {fc['check_id']}: {fc['detail']}", flush=True)
        return 0

    manual, extra_docs = build_state_manual_d24()

    if args.rerun_historical_rounds:
        # 第 1 轮：初填（关闭全部反馈）并出四张体检表
        rb1 = build_readout_block(vocab, round_num=1)
        pb1 = build_patient_block(round_num=1)
        mb1_nofb = build_mechanism_block(round_num=1, include_feedback_ids=())
        sys_r1 = V7System(manual=manual, patient_block=pb1, mechanism_block=mb1_nofb, readout_block=rb1, disease_blocks={})
        rep_r1 = run_four_health_tables(sys_r1, vocab, enable_feedback=False, tag="shared_round1_no_fb")
        save_health_tables(rep_r1, args.out_dir, "shared_round1_no_fb")
        print(f"[shared R1 no_fb] {rep_r1['checks_passed']}/{rep_r1['checks_total']} passed; failed={len(rep_r1['failed_checks'])}", flush=True)

        # 第 2 轮：微调高龄发热钝麻、托珠单抗压制、升压药抬压、CKD 基线 -> 关反馈体检
        rb2 = build_readout_block(vocab, round_num=2)
        pb2 = build_patient_block(round_num=2)
        mb2_nofb = build_mechanism_block(round_num=2, include_feedback_ids=())
        sys_r2 = V7System(manual=manual, patient_block=pb2, mechanism_block=mb2_nofb, readout_block=rb2, disease_blocks={})
        rep_r2 = run_four_health_tables(sys_r2, vocab, enable_feedback=False, tag="shared_round2_no_fb")
        save_health_tables(rep_r2, args.out_dir, "shared_round2_no_fb")
        print(f"[shared R2 no_fb] {rep_r2['checks_passed']}/{rep_r2['checks_total']} passed; failed={len(rep_r2['failed_checks'])}", flush=True)

    # 第 5 轮（保留历史 R1-R4 文件不覆盖）：
    # 引入肝细胞 IL-6->CRP 早期饱和折点 (sat_threshold=0.75, crp_w=5.80, sat_ratio_cap=0.78) 与 slot 0 tau=3h，
    # 使双探针与三张病卡 CRP 均稳定落在教科书 4-6h 起升、36-50h 达峰窗口；依次扫「关反馈 -> 开 fb1 -> 开 fb1+fb2」。
    rb5 = build_readout_block(vocab, round_num=5)
    pb5 = build_patient_block(round_num=5)

    for fb_tag, fb_ids, en_fb in (
        ("shared_round6_no_fb", (), False),
        ("shared_round6_fb1_only", ("fb_septic_shock",), True),
        ("shared_round6_fb1_and_fb2", ("fb_septic_shock", "fb_hypoxemia_strain"), True),
    ):
        mb5 = build_mechanism_block(round_num=5, include_feedback_ids=fb_ids)
        sys_cur = V7System(manual=manual, patient_block=pb5, mechanism_block=mb5, readout_block=rb5, disease_blocks={})
        rep = run_four_health_tables(sys_cur, vocab, enable_feedback=en_fb, tag=fb_tag)
        save_health_tables(rep, args.out_dir, fb_tag)
        print(f"[{fb_tag}] {rep['checks_passed']}/{rep['checks_total']} passed; failed={len(rep['failed_checks'])}", flush=True)
        for fc in rep["failed_checks"]:
            print(f"  FAIL [{fc['table']}] {fc['check_id']}: {fc['detail']}", flush=True)

    # 写出最终 D=24 手册与三大共享块（含完整 2 条通过稳定扫描的反馈子块）
    mb_final = build_mechanism_block(round_num=5, include_feedback_ids=("fb_septic_shock", "fb_hypoxemia_strain"))
    # 把每个机制子块与读数头的读写映射摘要写进 state_manual.json 供后续病块填数查手册
    extra_docs["mechanism_subblocks_interface"] = [
        {
            "subblock_id": sb.subblock_id,
            "is_feedback": sb.is_feedback,
            "read_slots": list(sb.read_slots),
            "read_lags_h": list(sb.read_lags_h),
            "drive_slots": list(sb.drive_slots),
            "phys_treatment_channels": list(sb.phys_treatment_channels),
            "write_slots": list(sb.write_slots),
        }
        for sb in mb_final.subblocks
    ]
    extra_docs["readout_heads_interface"] = {
        iid: {
            "kind": rh.kind,
            "read_slots": list(rh.read_slots),
            "readout_treatment_channels": list(rh.readout_treatment_channels),
            "half_life_h": rh.half_life_h,
            "lag_h": rh.lag_h,
        }
        for iid, rh in sorted(rb5.heads.items())
    }
    sys_final = V7System(manual=manual, patient_block=pb5, mechanism_block=mb_final, readout_block=rb5, disease_blocks={})
    manifest = save_v7_system_and_manifest(
        sys_final,
        args.blocks_dir,
        manual_extra_docs=extra_docs,
        shared_notes={
            "patient_block": {"rounds": 5, "changes_r2": "CKD baseline Cr gain 1.50 -> 1.75", "changes_r3": "verified neutropenia/cirrhosis/CKD/elderly baseline shifts", "changes_r4": "unchanged weights; re-verified under concentration-space bathtub kinetics", "changes_r5": "unchanged weights; re-verified under R5 CRP kinetics"},
            "mechanism_block": {"rounds": 5, "changes_r2": "elderly hypothalamic FiLM -0.15 -> -0.25", "changes_r3": "enabled fb_septic_shock & fb_hypoxemia_strain sequentially and verified stability", "changes_r4": "updated slot 0/1 default_tau_h 6h -> 4h", "changes_r5": "updated slot 0 default_tau_h 4h -> 3h for plasma IL-6 kinetics"},
            "readout_block": {"rounds": 5, "changes_r2": "tocilizumab CRP -3.4 -> -3.8; vasopressor SBP/MAP +22/+16 -> +26/+20; elderly fever FiLM -0.35 -> -0.48", "changes_r3": "recalibrated CRP/AST/ALT/Bil saturation hinges; neutropenia WBC/ANC FiLM -0.94 -> -1.26", "changes_r4": "p_base_logit -1.8 -> -2.4, p_slot_gain 4.8 -> 14.0 with concentration-space bathtub", "changes_r5": "CRP hepatocyte IL-6 saturation knee at s0=0.75 (crp_w=5.80, sat_ratio_cap=0.78, toci=-4.2) so CRP reaches textbook d1>=15-40 mg/L and t50% 30-48h"},
        },
    )
    print(f"\n[shared_blocks saved] bundle_sha256={manifest['bundle_sha256']}", flush=True)
    for k, info in manifest["shared_blocks"].items():
        print(f"  {k:16s} params={info.get('n_params', '—')} sha256={info['sha256'][:16]}...", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
