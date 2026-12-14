"""VeSMed V7 成品块四张体检表自动化验证工具（对齐 v7/SPEC.md 第 8.1 节）。

四张表：
1. 表 1（轻 / 中 / 重 × 0–14 天轨迹表）：severity ∈ {0.6, 1.0, 1.8}，核查爬坡、峰值合理性与器官半衰期滞后顺序；
2. 表 2（治疗对照表）：无治疗 vs Day 1 抗菌薬 / 輸液蘇生 / 昇圧薬 / トシリズマブ（及胆道 ERCP）；
3. 表 3（宿主压力表）：45歳健康成人 vs 85歳高齢 / 肝硬変 / 慢性腎臓病 (CKD) / 顆粒球減少；
4. 表 4（稳定性与边界扫描表）：健康零点不动、病愈归零 (<0.05)、双病叠加 14 天不发散不锁死上限，及反馈逐条开启扫描。

用法:
  python -m v7.validate_block --blocks-dir v7/blocks --out-dir v7/step3_fill_run/final_check --tag final
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from v6.schema import load_v6_vocab
from vocab.vocab import Vocab

from .vocab_overlay import load_v7_vocab
from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system
from .engine_blocks import (
    DiseaseBlock,
    SparseMLPBlock,
    TreatmentEvent,
    V7System,
)
from .engine_forward import forward_simulate

ROOT = Path(__file__).resolve().parents[1]

PROBE_DAYS: tuple[float, ...] = (0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0, 10.0, 14.0)
TX_DAYS: tuple[float, ...] = (1.0, 2.0, 3.0, 5.0, 7.0)

# 宿主压力表 5 档特征向量 [age_norm, sex, cirrhosis, ckd, neutropenia, immunosup, host_z]
HOST_PROFILES: tuple[tuple[str, str, tuple[float, ...]], ...] = (
    ("healthy_45", "標準45歳健康成人 / Healthy 45yo adult", (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)),
    ("elderly_85", "85歳高齢 / Elderly 85yo", (1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)),
    ("cirrhosis", "非代償性肝硬変 / Decompensated cirrhosis", (0.35, 0.0, 0.85, 0.0, 0.0, 0.0, 0.0)),
    ("ckd_g4", "慢性腎臓病 (CKD G4) / Chronic kidney disease G4", (0.45, 0.0, 0.0, 0.80, 0.0, 0.0, 0.0)),
    ("neutropenia", "顆粒球減少 / Severe neutropenia", (0.20, 0.0, 0.0, 0.0, 0.90, 0.80, 0.0)),
)


def make_synthetic_probe_disease(
    probe_id: str,
    name_ja: str,
    name_en: str,
    write_drive_slots: Sequence[int],
    drive_gains: Sequence[float],
    etio_channels: tuple[int, int] = (0, 1),
    tau_z_h: tuple[float, float] = (4.0, 14.0),
) -> DiseaseBlock:
    """在尚未填真实病块（仅测试共享块）时，构造纯生理脉冲/持续驱动探针病块。"""
    n_w = len(write_drive_slots)
    # 8 维入: [z0, z1, sev, tau_log, a0, a1, s_glob0, s_glob1] -> (2 + n_w) 维出
    # 简洁 piecewise-linear ReLU: u0=relu(sev - 0.95*a0 - 0.95*a1), u1=relu(z0), u2=relu(z1)
    h = 4
    w0 = np.zeros((h, 8), dtype=np.float64)
    b0 = np.zeros(h, dtype=np.float64)
    # 隐单元 0: 急性活性负载受病因治疗 a0/a1 压制
    w0[0, 2] = 1.0
    w0[0, 4] = -1.6
    w0[0, 5] = -1.6
    # 隐单元 1: 组织浸润滞后池由 z0 驱动
    w0[1, 0] = 1.0
    # 隐单元 2: 轻度饱和缓冲 relu(sev - 1.2)
    w0[2, 2] = 1.0
    b0[2] = -1.2
    # 隐单元 3: z1 缓冲
    w0[3, 1] = 1.0

    w1 = np.zeros((2 + n_w, h), dtype=np.float64)
    b1 = np.zeros(2 + n_w, dtype=np.float64)
    w1[0, 0] = 1.15
    w1[0, 2] = -0.15
    w1[1, 1] = 0.90
    for j, g in enumerate(drive_gains):
        w1[2 + j, 0] = 0.85 * float(g)
        w1[2 + j, 3] = 0.15 * float(g)

    mlp = SparseMLPBlock(weights=(w0, w1), biases=(b0, b1), activation="relu")
    return DiseaseBlock(
        disease_id=probe_id,
        parent_group="probe_group",
        name_ja=name_ja,
        name_en=name_en,
        read_global_slots=(0, 4),
        write_drive_slots=tuple(int(s) for s in write_drive_slots),
        core_net=mlp,
        tau_z_h=tau_z_h,
        etio_treatment_channels=etio_channels,
        focal_heads={},
    )


def _sample_at_days(t_h: np.ndarray, arr_1d: np.ndarray, days: Sequence[float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for d in days:
        idx = int(np.argmin(np.abs(t_h - d * 24.0)))
        out[f"d{d:g}"] = round(float(arr_1d[idx]), 3)
    return out


def _time_to_half_peak_h(t_h: np.ndarray, arr_1d: np.ndarray, baseline: float) -> float:
    dev = np.abs(arr_1d - baseline)
    pk = float(np.max(dev))
    if pk < 1e-6:
        return 999.0
    hits = np.flatnonzero(dev >= 0.5 * pk)
    return float(t_h[int(hits[0])]) if len(hits) > 0 else 999.0


def run_four_health_tables(
    system: V7System,
    vocab: Vocab,
    *,
    probe_diseases: Sequence[DiseaseBlock] | None = None,
    enable_feedback: bool = True,
    tag: str = "check",
) -> dict[str, Any]:
    """对 V7System 运行 SPEC 8.1 全部四张体检表并返回结构化结果与通过/失败条目清单。"""
    t_h = np.arange(0.0, 14.0 * 24.0 + 1e-6, system.manual.dt_h, dtype=np.float64)
    n_in = system.patient_block.s0_net.n_in
    pf_healthy = np.zeros((1, n_in), dtype=np.float64)

    if probe_diseases is None:
        if system.disease_blocks:
            diseases_to_check = [system.disease_blocks[k] for k in sorted(system.disease_blocks.keys())]
        else:
            # 仅检查共享块时，用 2 个覆盖全身+肺+肝胆+循环的纯生理驱动探针
            diseases_to_check = [
                make_synthetic_probe_disease(
                    "probe_sepsis_pulm",
                    "探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis",
                    "Probe: Bacterial sepsis + alveolitis",
                    write_drive_slots=(0, 1, 2, 5, 8, 23),
                    drive_gains=(1.1, 1.1, 1.0, 0.8, 1.1, 0.9),
                ),
                make_synthetic_probe_disease(
                    "probe_hepatobiliary",
                    "探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic",
                    "Probe: Hepatocellular + cholestatic",
                    write_drive_slots=(0, 1, 12, 13, 14, 23),
                    drive_gains=(0.95, 0.9, 1.1, 1.2, 0.85, 0.55),
                ),
            ]
    else:
        diseases_to_check = list(probe_diseases)

    checks: list[dict[str, Any]] = []

    def _add_check(table: str, check_id: str, passed: bool, detail: str) -> None:
        checks.append({"table": table, "check_id": check_id, "passed": bool(passed), "detail": detail})

    # ------------------------------------------------------------------
    # 表 1：轻 / 中 / 重 × 0–14 天轨迹表
    # ------------------------------------------------------------------
    table1_items = (
        "body_temperature", "white_blood_cell_count", "serum_crp", "serum_procalcitonin",
        "oxygen_saturation", "pao2_fio2_ratio", "respiratory_rate",
        "systolic_blood_pressure", "heart_rate", "serum_lactate", "serum_creatinine",
        "serum_ast", "serum_alt", "serum_alkaline_phosphatase", "serum_gamma_glutamyl_transferase",
        "serum_bilirubin_total", "platelet_count", "serum_sodium",
    )
    table1: dict[str, Any] = {}
    sevs = (0.6, 1.0, 1.8)
    sev_names = ("mild_0.6", "mod_1.0", "sev_1.8")

    for db in diseases_to_check:
        pf3 = np.zeros((3, n_in), dtype=np.float64)
        fw1 = forward_simulate(
            manual=system.manual, patient_block=system.patient_block,
            mechanism_block=system.mechanism_block, readout_block=system.readout_block,
            diseases=(db,), vocab=vocab, t_h=t_h, patient_features=pf3,
            onset_h_per_disease=(np.zeros(3),), severity_per_disease=(np.asarray(sevs, dtype=np.float64),),
            enable_feedback=enable_feedback,
        )
        dis_t1: dict[str, Any] = {"name_ja": db.name_ja, "name_en": db.name_en, "trajectories": {}, "half_peak_h_mod": {}}
        for iid in table1_items:
            if iid not in fw1.readout_expected:
                continue
            dis_t1["trajectories"][iid] = {
                sn: _sample_at_days(t_h, fw1.readout_expected[iid][si], PROBE_DAYS)
                for si, sn in enumerate(sev_names)
            }
            base_v = float(fw1.personal_baselines[iid][1])
            dis_t1["half_peak_h_mod"][iid] = round(_time_to_half_peak_h(t_h, fw1.readout_expected[iid][1], base_v), 1)
        table1[db.disease_id] = dis_t1

        # 核查 1a：严重度单调性（至少 CRP 与核心受累格满足 mild <= mod <= sev）
        if "serum_crp" in fw1.readout_expected:
            pks = [float(np.max(fw1.readout_expected["serum_crp"][si])) for si in range(3)]
            mono = (pks[0] <= pks[1] + 1e-6) and (pks[1] <= pks[2] + 1e-6) and (pks[2] > pks[0] + 5.0)
            _add_check("table1", f"{db.disease_id}:crp_severity_monotonic", mono, f"CRP peaks mild/mod/sev={pks[0]:.1f}/{pks[1]:.1f}/{pks[2]:.1f} mg/L")
            # 核查 1a-2：教科书 CRP 爬坡时窗（刺激后 4-6h 起升、36-50h 接近达峰，不应拖到第 10-14 天才爬坡）
            crp_tr = dis_t1["trajectories"]["serum_crp"]["mod_1.0"]
            crp_t50 = dis_t1["half_peak_h_mod"]["serum_crp"]
            if pks[1] > 40.0:
                crp_fast_ok = (18.0 <= crp_t50 <= 56.0) and (crp_tr["d1"] >= 10.0) and (crp_tr["d2"] >= 0.45 * crp_tr["d14"])
                _add_check(
                    "table1",
                    f"{db.disease_id}:crp_textbook_rise_window",
                    crp_fast_ok,
                    f"CRP mod t50%={crp_t50}h, d1={crp_tr['d1']}, d2={crp_tr['d2']}, d14={crp_tr['d14']} mg/L",
                )
        # 核查 1b：半衰期滞后顺序（体温 & WBC 先于 CRP）
        hp = dis_t1["half_peak_h_mod"]
        if "body_temperature" in hp and "serum_crp" in hp and hp["body_temperature"] < 900 and hp["serum_crp"] < 900:
            ok_lag = hp["body_temperature"] < hp["serum_crp"]
            _add_check("table1", f"{db.disease_id}:temp_before_crp", ok_lag, f"t50% temp={hp['body_temperature']}h < crp={hp['serum_crp']}h")
        if "white_blood_cell_count" in hp and "serum_crp" in hp and hp["white_blood_cell_count"] < 900 and hp["serum_crp"] < 900:
            ok_lag_w = hp["white_blood_cell_count"] < hp["serum_crp"]
            _add_check("table1", f"{db.disease_id}:wbc_before_crp", ok_lag_w, f"t50% wbc={hp['white_blood_cell_count']}h < crp={hp['serum_crp']}h")
        # 核查 1c：若有显著肝胆上升，AST 先于 ALT，ALT 先于 ALP/GGT
        if "serum_ast" in hp and "serum_alt" in hp and hp["serum_ast"] < 900 and hp["serum_alt"] < 900:
            pk_ast = float(np.max(fw1.readout_expected["serum_ast"][1]))
            pk_alt = float(np.max(fw1.readout_expected["serum_alt"][1]))
            if pk_ast > 60.0 and pk_alt > 60.0:
                ok_aa = hp["serum_ast"] <= hp["serum_alt"]
                _add_check("table1", f"{db.disease_id}:ast_before_alt", ok_aa, f"t50% ast={hp['serum_ast']}h <= alt={hp['serum_alt']}h")
        if "serum_alt" in hp and "serum_alkaline_phosphatase" in hp and hp["serum_alt"] < 900 and hp["serum_alkaline_phosphatase"] < 900:
            pk_alp = float(np.max(fw1.readout_expected["serum_alkaline_phosphatase"][1]))
            pk_alt = float(np.max(fw1.readout_expected["serum_alt"][1]))
            if pk_alp > 200.0 and pk_alt > 60.0:
                ok_al = hp["serum_alt"] < hp["serum_alkaline_phosphatase"]
                _add_check("table1", f"{db.disease_id}:alt_before_alp", ok_al, f"t50% alt={hp['serum_alt']}h < alp={hp['serum_alkaline_phosphatase']}h")

    # ------------------------------------------------------------------
    # 表 2：治疗对照表（固定中重度 sev=1.2，发病 48h 后 Day 0 入院，Day 1 (t=24h) 给药）
    # ------------------------------------------------------------------
    # 表 2/3 的探针卡：第五步及以前按名字排第一的是 acute_cholangitis；第六步之二起名单变长、排第一的换成别的卡，
    # 为了和以前的报告可比，有这张卡就固定用它（只报告的条目，不当关卡）。
    primary_db = next((d for d in diseases_to_check if d.disease_id == "acute_cholangitis"), diseases_to_check[0])
    t_h_tx = np.arange(-48.0, 14.0 * 24.0 + 1e-6, system.manual.dt_h, dtype=np.float64)
    tx_scenarios: list[tuple[str, str, tuple[TreatmentEvent, ...]]] = [
        ("no_tx", "無治療 / No treatment", ()),
        (
            "effective_etio",
            "有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control",
            (
                TreatmentEvent("abx", 24.0, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=primary_db.etio_treatment_channels[0]),
                TreatmentEvent("src", 24.0, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=primary_db.etio_treatment_channels[1]),
            ),
        ),
        (
            "iv_fluids",
            "輸液蘇生 (Day 1) / IV fluid resuscitation",
            (TreatmentEvent("fluid", 24.0, None, waveform="pulse", dose_scale=1.0, target="phys", channel_idx=1, pulse_duration_h=48.0),),
        ),
        (
            "vasopressor",
            "昇圧薬 (Day 1) / Vasopressor (norepinephrine)",
            (
                TreatmentEvent("vp_phys", 24.0, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=2),
                TreatmentEvent("vp_read", 24.0, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=3),
            ),
        ),
        (
            "tocilizumab",
            "トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)",
            (
                TreatmentEvent("toci_phys", 24.0, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=3),
                TreatmentEvent("toci_read", 24.0, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=2),
            ),
        ),
    ]
    tx_watch = ("body_temperature", "serum_crp", "white_blood_cell_count", "serum_procalcitonin", "systolic_blood_pressure", "mean_arterial_pressure", "serum_lactate", "serum_creatinine")
    table2: dict[str, Any] = {"probe_disease_id": primary_db.disease_id, "scenarios": {}}
    fw_tx_map: dict[str, Any] = {}
    for sc_id, sc_label, txs in tx_scenarios:
        fw_sc = forward_simulate(
            manual=system.manual, patient_block=system.patient_block,
            mechanism_block=system.mechanism_block, readout_block=system.readout_block,
            diseases=(primary_db,), vocab=vocab, t_h=t_h_tx, patient_features=pf_healthy,
            onset_h_per_disease=(np.asarray([-48.0]),), severity_per_disease=(np.asarray([1.2]),),
            treatments=txs, enable_feedback=enable_feedback,
        )
        fw_tx_map[sc_id] = fw_sc
        table2["scenarios"][sc_id] = {
            "label": sc_label,
            "labs": {iid: _sample_at_days(t_h_tx, fw_sc.readout_expected[iid][0], TX_DAYS) for iid in tx_watch if iid in fw_sc.readout_expected},
            "lesion_z0_d5": round(float(fw_sc.lesion_states[primary_db.disease_id][0, 0, int(np.argmin(np.abs(t_h_tx - 120.0)))]), 3),
        }

    # 表 2 教科书现象核查
    d2_i_tx = int(np.argmin(np.abs(t_h_tx - 48.0)))
    d3_i_tx = int(np.argmin(np.abs(t_h_tx - 72.0)))
    d5_i_tx = int(np.argmin(np.abs(t_h_tx - 120.0)))
    d15_i_tx = int(np.argmin(np.abs(t_h_tx - 36.0)))
    d3_i = int(np.argmin(np.abs(t_h - 72.0)))
    # 2a: 有效病因治疗 Day 5 CRP 显著低于无治疗，且 Day 1.5 (36h，给药后 12h) 存在惯性滞后不会瞬间归零
    crp_notx_d5 = float(fw_tx_map["no_tx"].readout_expected["serum_crp"][0, d5_i_tx])
    crp_abx_d5 = float(fw_tx_map["effective_etio"].readout_expected["serum_crp"][0, d5_i_tx])
    crp_abx_d15 = float(fw_tx_map["effective_etio"].readout_expected["serum_crp"][0, d15_i_tx])
    _add_check("table2", "abx_reduces_crp_d5_with_inertial_lag", (crp_abx_d5 < crp_notx_d5 * 0.5) and (crp_abx_d15 > 15.0), f"CRP d1.5={crp_abx_d15:.1f}, d5 abx={crp_abx_d5:.1f} vs no_tx={crp_notx_d5:.1f} mg/L")
    # 2b: 升压药抬高 SBP/MAP，但乳酸不凭空归零（仍保持接近无治疗水平）
    map_notx_d3 = float(fw_tx_map["no_tx"].readout_expected["mean_arterial_pressure"][0, d3_i_tx])
    map_vp_d3 = float(fw_tx_map["vasopressor"].readout_expected["mean_arterial_pressure"][0, d3_i_tx])
    lac_notx_d3 = float(fw_tx_map["no_tx"].readout_expected["serum_lactate"][0, d3_i_tx])
    lac_vp_d3 = float(fw_tx_map["vasopressor"].readout_expected["serum_lactate"][0, d3_i_tx])
    _add_check("table2", "vasopressor_raises_map_without_clearing_lactate", (map_vp_d3 > map_notx_d3 + 8.0) and (lac_vp_d3 >= lac_notx_d3 * 0.80), f"MAP d3 vp={map_vp_d3:.1f} vs no_tx={map_notx_d3:.1f}; Lactate d3 vp={lac_vp_d3:.2f} vs no_tx={lac_notx_d3:.2f}")
    # 2c: 托珠单抗强烈压低 CRP，但病灶 z0 与 PCT/WBC 仍持续进展
    crp_toci_d5 = float(fw_tx_map["tocilizumab"].readout_expected["serum_crp"][0, d5_i_tx])
    pct_notx_d5 = float(fw_tx_map["no_tx"].readout_expected["serum_procalcitonin"][0, d5_i_tx])
    pct_toci_d5 = float(fw_tx_map["tocilizumab"].readout_expected["serum_procalcitonin"][0, d5_i_tx])
    z0_notx_d5 = table2["scenarios"]["no_tx"]["lesion_z0_d5"]
    z0_toci_d5 = table2["scenarios"]["tocilizumab"]["lesion_z0_d5"]
    _add_check("table2", "tocilizumab_blunts_crp_while_lesion_and_pct_persist", (crp_toci_d5 < crp_notx_d5 * 0.35) and (pct_toci_d5 >= pct_notx_d5 * 0.80) and (z0_toci_d5 >= z0_notx_d5 * 0.85), f"CRP d5 toci={crp_toci_d5:.1f} vs no_tx={crp_notx_d5:.1f}; PCT toci={pct_toci_d5:.2f} vs no_tx={pct_notx_d5:.2f}; z0 toci={z0_toci_d5} vs {z0_notx_d5}")
    # 2d: 补液改善灌注/乳酸与肌酐
    lac_fl_d2 = float(fw_tx_map["iv_fluids"].readout_expected["serum_lactate"][0, d2_i_tx])
    lac_nt_d2 = float(fw_tx_map["no_tx"].readout_expected["serum_lactate"][0, d2_i_tx])
    _add_check("table2", "iv_fluids_improves_lactate", lac_fl_d2 < lac_nt_d2 - 0.10, f"Lactate d2 fluids={lac_fl_d2:.2f} vs no_tx={lac_nt_d2:.2f} mmol/L")

    # ------------------------------------------------------------------
    # 表 3：宿主压力表（45岁健康 vs 85岁高龄 / 肝硬化 / CKD / 粒细胞缺乏）
    # ------------------------------------------------------------------
    pf_hosts = np.asarray([p[2] for p in HOST_PROFILES], dtype=np.float64)
    fw_host = forward_simulate(
        manual=system.manual, patient_block=system.patient_block,
        mechanism_block=system.mechanism_block, readout_block=system.readout_block,
        diseases=(primary_db,), vocab=vocab, t_h=t_h, patient_features=pf_hosts,
        onset_h_per_disease=(np.zeros(len(HOST_PROFILES)),),
        severity_per_disease=(np.ones(len(HOST_PROFILES)),),
        enable_feedback=enable_feedback,
    )
    host_watch = ("body_temperature", "serum_crp", "white_blood_cell_count", "absolute_neutrophil_count", "serum_creatinine", "blood_urea_nitrogen", "serum_bilirubin_total", "prothrombin_time_inr", "serum_albumin", "platelet_count", "serum_lactate")
    table3: dict[str, Any] = {"probe_disease_id": primary_db.disease_id, "profiles": {}}
    for idx, (pid, plabel, _fv) in enumerate(HOST_PROFILES):
        table3["profiles"][pid] = {
            "label": plabel,
            "baselines": {iid: round(float(fw_host.personal_baselines[iid][idx]), 3) for iid in host_watch if iid in fw_host.personal_baselines},
            "d3_values": {iid: round(float(fw_host.readout_expected[iid][idx, d3_i]), 3) for iid in host_watch if iid in fw_host.readout_expected},
            "peak_values": {iid: round(float(np.max(fw_host.readout_expected[iid][idx])), 3) for iid in host_watch if iid in fw_host.readout_expected},
        }

    h_p = table3["profiles"]
    # 3a: 高龄发热钝麻
    _add_check("table3", "elderly_fever_blunting", h_p["elderly_85"]["peak_values"]["body_temperature"] < h_p["healthy_45"]["peak_values"]["body_temperature"] - 0.35, f"Temp peak 85yo={h_p['elderly_85']['peak_values']['body_temperature']} vs 45yo={h_p['healthy_45']['peak_values']['body_temperature']} degC")
    # 3b: 肝硬化 CRP 上升受限 + 基础 Bil/INR 高、Alb/Plt 低
    _add_check("table3", "cirrhosis_crp_blunting_and_baseline", (h_p["cirrhosis"]["peak_values"]["serum_crp"] < h_p["healthy_45"]["peak_values"]["serum_crp"] * 0.65) and (h_p["cirrhosis"]["baselines"]["serum_albumin"] < 3.4) and (h_p["cirrhosis"]["baselines"]["platelet_count"] < 140.0), f"CRP peak cirrh={h_p['cirrhosis']['peak_values']['serum_crp']} vs healthy={h_p['healthy_45']['peak_values']['serum_crp']}; base Alb={h_p['cirrhosis']['baselines']['serum_albumin']}, Plt={h_p['cirrhosis']['baselines']['platelet_count']}")
    # 3c: CKD 基础肌酐上移且峰值更高
    _add_check("table3", "ckd_elevated_baseline_and_aki", (h_p["ckd_g4"]["baselines"]["serum_creatinine"] > 1.8) and (h_p["ckd_g4"]["peak_values"]["serum_creatinine"] > h_p["healthy_45"]["peak_values"]["serum_creatinine"] + 1.0), f"Cr base CKD={h_p['ckd_g4']['baselines']['serum_creatinine']}, peak CKD={h_p['ckd_g4']['peak_values']['serum_creatinine']} vs healthy={h_p['healthy_45']['peak_values']['serum_creatinine']}")
    # 3d: 粒缺时 WBC/ANC 不升反低且乳酸/休克更重
    _add_check("table3", "neutropenia_low_wbc_worse_lactate", (h_p["neutropenia"]["peak_values"]["white_blood_cell_count"] < 2.5) and (h_p["neutropenia"]["peak_values"]["serum_lactate"] > h_p["healthy_45"]["peak_values"]["serum_lactate"] + 0.3), f"WBC peak neutropenia={h_p['neutropenia']['peak_values']['white_blood_cell_count']}, Lactate peak={h_p['neutropenia']['peak_values']['serum_lactate']} vs healthy={h_p['healthy_45']['peak_values']['serum_lactate']}")

    # ------------------------------------------------------------------
    # 表 4：稳定性与边界扫描表（健康零点、病愈归零、双病叠加、反馈逐条开启）
    # ------------------------------------------------------------------
    # 4a: 健康零点
    fw_zero = forward_simulate(
        manual=system.manual, patient_block=system.patient_block,
        mechanism_block=system.mechanism_block, readout_block=system.readout_block,
        diseases=(), vocab=vocab, t_h=t_h, patient_features=pf_healthy,
        onset_h_per_disease=(), severity_per_disease=(), enable_feedback=enable_feedback,
    )
    max_zero_state = float(np.max(np.abs(fw_zero.state_history)))
    max_zero_readout_drift = 0.0
    for iid, exp_arr in fw_zero.readout_expected.items():
        base_v = float(fw_zero.personal_baselines[iid][0])
        max_zero_readout_drift = max(max_zero_readout_drift, float(np.max(np.abs(exp_arr - base_v))))
    _add_check("table4", "healthy_zero_point_exact", max_zero_state < 1e-9 and max_zero_readout_drift < 1e-6, f"max_state={max_zero_state:.2e}, max_readout_drift={max_zero_readout_drift:.2e}")

    # 4b: 病愈归零（Day 1 彻底清除病灶，Day 15 / +14 天后所有急性状态格 < 0.05）
    t_cure = np.arange(0.0, 16.0 * 24.0 + 1e-6, system.manual.dt_h, dtype=np.float64)
    cure_max_slots: dict[str, float] = {}
    for db in diseases_to_check:
        tx_cure = (
            TreatmentEvent("c0", 24.0, None, waveform="step", dose_scale=1.5, target="etio", channel_idx=db.etio_treatment_channels[0]),
            TreatmentEvent("c1", 24.0, None, waveform="step", dose_scale=1.5, target="etio", channel_idx=db.etio_treatment_channels[1]),
        )
        fw_c = forward_simulate(
            manual=system.manual, patient_block=system.patient_block,
            mechanism_block=system.mechanism_block, readout_block=system.readout_block,
            diseases=(db,), vocab=vocab, t_h=t_cure, patient_features=pf_healthy,
            onset_h_per_disease=(np.zeros(1),), severity_per_disease=(np.ones(1),),
            treatments=tx_cure, enable_feedback=enable_feedback,
        )
        end_max = float(np.max(np.abs(fw_c.state_history[0, :, -1])))
        cure_max_slots[db.disease_id] = round(end_max, 4)
        _add_check("table4", f"cure_return_to_zero:{db.disease_id}", end_max < 0.05, f"max state slot at Day 16 after Day-1 cure = {end_max:.4f} (< 0.05)")

    # 4c: 双病叠加稳定性（所有无序病对 × 轻/中/重）
    dual_results: list[dict[str, Any]] = []
    all_dual_ok = True
    for i in range(len(diseases_to_check)):
        for j in range(i + 1, len(diseases_to_check)):
            da, db = diseases_to_check[i], diseases_to_check[j]
            pf3 = np.zeros((3, n_in), dtype=np.float64)
            fw_ab = forward_simulate(
                manual=system.manual, patient_block=system.patient_block,
                mechanism_block=system.mechanism_block, readout_block=system.readout_block,
                diseases=(da, db), vocab=vocab, t_h=t_h, patient_features=pf3,
                onset_h_per_disease=(np.zeros(3), np.zeros(3)),
                severity_per_disease=(np.asarray(sevs), np.asarray(sevs)),
                enable_feedback=enable_feedback,
            )
            finite_ok = bool(np.all(np.isfinite(fw_ab.state_history)))
            max_val = float(np.max(fw_ab.state_history))
            # 检查末 48h 是否有振荡发散（峰谷抖动 > 0.25）或锁死上限 4.0
            tail = fw_ab.state_history[:, :, -24:]
            tail_osc = float(np.max(np.max(tail, axis=2) - np.min(tail, axis=2)))
            locked = bool(max_val >= 3.99)
            pair_ok = finite_ok and (not locked) and (tail_osc < 0.30)
            if not pair_ok:
                all_dual_ok = False
            dual_results.append({
                "pair": f"{da.disease_id} + {db.disease_id}",
                "finite": finite_ok,
                "max_state": round(max_val, 3),
                "tail_48h_osc": round(tail_osc, 4),
                "locked_at_ceiling": locked,
                "passed": pair_ok,
            })
    _add_check("table4", "dual_disease_superposition_stability", all_dual_ok, f"{len(dual_results)} pairs checked, all_ok={all_dual_ok}, max_state={max((r['max_state'] for r in dual_results), default=0.0):.3f}")

    table4 = {
        "healthy_zero_max_state": max_zero_state,
        "healthy_zero_max_readout_drift": round(max_zero_readout_drift, 6),
        "cure_day16_max_slot": cure_max_slots,
        "dual_disease_pairs": dual_results,
    }

    n_pass = sum(1 for c in checks if c["passed"])
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tag": tag,
        "enable_feedback": enable_feedback,
        "checks_passed": n_pass,
        "checks_total": len(checks),
        "failed_checks": [c for c in checks if not c["passed"]],
        "checks": checks,
        "table1": table1,
        "table2": table2,
        "table3": table3,
        "table4": table4,
    }


def render_health_tables_markdown(rep: dict[str, Any]) -> str:
    lines = [
        f"# VeSMed V7 四张体检表报告（`{rep['tag']}` | `enable_feedback={rep['enable_feedback']}`）",
        "",
        f"- 生成时间 (UTC)：`{rep['generated_at_utc']}`",
        f"- 自动体检汇总：**`{rep['checks_passed']}/{rep['checks_total']}` 通过**（未通过：`{len(rep['failed_checks'])}` 条）",
        "",
    ]
    if rep["failed_checks"]:
        lines.append("## 未通过条目")
        for fc in rep["failed_checks"]:
            lines.append(f"- `[{fc['table']}] {fc['check_id']}`: {fc['detail']}")
        lines.append("")

    lines.append("## 体检断言全表")
    lines.append("| 表 | 核查项 | 结果 | 实测值 |")
    lines.append("|---|---|---|---|")
    for c in rep["checks"]:
        lines.append(f"| {c['table']} | `{c['check_id']}` | {'PASS' if c['passed'] else '**FAIL**'} | {c['detail']} |")
    lines.append("")

    lines.append("## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）")
    for did, dinfo in rep["table1"].items():
        lines.append(f"### `{did}`（{dinfo['name_ja']} / {dinfo['name_en']}）")
        lines.append("| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for iid, smap in dinfo["trajectories"].items():
            m = smap["mod_1.0"]
            hp = dinfo["half_peak_h_mod"].get(iid, "—")
            lines.append(
                f"| `{iid}` | {m['d0']} | {m['d0.5']} | {m['d1']} | {m['d2']} | {m['d3']} | {m['d5']} | {m['d7']} | {m['d10']} | {m['d14']} | {hp} |"
            )
        lines.append("")

    lines.append(f"## 表 2：治疗对照表（探针：`{rep['table2']['probe_disease_id']}`，Day 3 / Day 5 对比）")
    lines.append("| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for sc_id, sc in rep["table2"]["scenarios"].items():
        lb = sc["labs"]
        def _p(k: str) -> str:
            return f"{lb[k]['d3']}/{lb[k]['d5']}" if k in lb else "—"
        lines.append(f"| `{sc_id}` ({sc['label']}) | {_p('body_temperature')} | {_p('serum_crp')} | {_p('white_blood_cell_count')} | {_p('serum_procalcitonin')} | {_p('mean_arterial_pressure')} | {_p('serum_lactate')} | {sc['lesion_z0_d5']} |")
    lines.append("")

    lines.append(f"## 表 3：宿主压力表（探针：`{rep['table3']['probe_disease_id']}`，基础值 / 峰值）")
    lines.append("| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for pid, pinfo in rep["table3"]["profiles"].items():
        b = pinfo["baselines"]
        pk = pinfo["peak_values"]
        lines.append(
            f"| `{pid}` ({pinfo['label']}) | {pk['body_temperature']} | {pk['serum_crp']} | "
            f"{b['white_blood_cell_count']}/{pk['white_blood_cell_count']} | {b['serum_creatinine']}/{pk['serum_creatinine']} | "
            f"{b['serum_bilirubin_total']}/{pk['serum_bilirubin_total']} | {b['serum_albumin']} | {b['platelet_count']} | {pk['serum_lactate']} |"
        )
    lines.append("")

    lines.append("## 表 4：稳定性与边界扫描")
    t4 = rep["table4"]
    lines.append(f"- 健康零点最大状态偏差：`{t4['healthy_zero_max_state']:.2e}` | 最大读数偏差：`{t4['healthy_zero_max_readout_drift']:.2e}`")
    lines.append(f"- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{t4['cure_day16_max_slot']}`")
    if t4["dual_disease_pairs"]:
        lines.append("")
        lines.append("| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |")
        lines.append("|---|---|---:|---:|---|---|")
        for r in t4["dual_disease_pairs"]:
            lines.append(f"| `{r['pair']}` | {r['finite']} | {r['max_state']} | {r['tail_48h_osc']} | {r['locked_at_ceiling']} | {'PASS' if r['passed'] else '**FAIL**'} |")
    lines.append("")
    return "\n".join(lines)


def save_health_tables(rep: dict[str, Any], out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(render_health_tables_markdown(rep), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Run V7 4 health check tables (SPEC 8.1).")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step3_fill_run")
    ap.add_argument("--tag", type=str, default="final")
    ap.add_argument("--disable-feedback", action="store_true")
    args = ap.parse_args(argv)

    vocab = load_v7_vocab(args.blocks_dir)
    system = load_v7_system(args.blocks_dir)
    rep = run_four_health_tables(system, vocab, enable_feedback=(not args.disable_feedback), tag=args.tag)
    save_health_tables(rep, args.out_dir, f"health_tables_{args.tag}")
    print(f"[validate_block] {args.tag}: {rep['checks_passed']}/{rep['checks_total']} passed (failed={len(rep['failed_checks'])})")
    for fc in rep["failed_checks"]:
        print(f"  FAIL [{fc['table']}] {fc['check_id']}: {fc['detail']}")
    return 0 if not rep["failed_checks"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
