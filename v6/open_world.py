"""V6 診断中立オープンワールド人体臓器事前分布（Diagnosis-Neutral Open-World Human Organ Prior）。

設計原理（第一原理からの創発 / First-Principles Emergence）：
1. 未知疾患（牌堆外の疾患 `__unknown__`）もカード内の疾患と全く同じ人間の身体（`organ_faucets.json` + 固定生理的半減期浴槽）の中に住んでいる。
2. 従来の独立白色雑音ベースラインでは、胸部画像（胸部X線・CT / Chest X-ray or CT）も尿検査（尿定性・尿沈渣 / Urinalysis）も無い段階で、
   全身性の IL-6 発熱・炎症反応（発熱 / Fever + 白血球増多 / Leukocytosis + CRP高値 / Elevated CRP）があるだけで、
   デッキ内の感染症カードが `organ_faucets.json` の相関予測によって `+15 nats` を稼ぎ、焦点不明のまま肺炎（Pneumonia）を 99.9% と誤戴冠していた。
3. 本モジュールは上流 6 チャネル (`il6_push`, `ifna_brake`, `hepatocyte_necrosis`, `biliary_stasis`, `alveolar_shunt`, `direct_shock`) の
   診断中立な生理学的基底テンソル `U_open` `(G_open, 6, T)` を構築し、カードと同一の `compute_organ_trajectories` と有界尤度モデルを通す。
   これにより、局所解剖学的所見・迅速抗原・特異的画像が無い全身炎症のみでは単一臓器カードが `__unknown__` を圧倒できず（`split` を維持）、
   肺浸潤影・コンソリデーション（`pulmonary_consolidation`）、胆管拡張（`biliary_duct_dilation`）、胆嚢壁肥厚（`gallbladder_wall_thickening`）、
   尿中レジオネラ抗原（`legionella_urinary_antigen`）、膿尿・尿培養（`urine_culture_positivity`）などの局所証拠が揃った瞬間に `+2.5 ~ +6 nats` を獲得して `identified` に収束する。
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from vocab.vocab import Item, Vocab

from .physiology import (
    BATHTUB_SPECS,
    CHANNELS,
    CONSTITUTIONAL_INFLAMMATORY_ITEMS,
    apply_steroid_demargination_to_trajectories,
    compute_action_physiological_effects,
    compute_hypoperfusion_shock,
    compute_organ_trajectories,
    compute_systemic_coupled_readouts,
    exact_bathtub_integrate,
    patient_sensorium_reliability,
)
from .schema import V6Patient, channel_organ_fraction_affected

if TYPE_CHECKING:
    from .inference import PreparedItemEvidence

# 確率保存・交換可能オープンワールド局所事前分布（Probability-Conserving Open-World Focal Prior）：
# 1. 一般連続非浴槽検査（電解質・一般生化学・血液ガス等）はカード側の unaffected (ε = 0.05) に近い疎異常事前確率
#    OPEN_GENERAL_CONT_ABN_PRIOR = 0.08 を用い、大量の正常検査パネルに対する不当な O(N) 課税を排除する。
# 2. 局所診断体液・臓器特異酵素パネル（髄液 csf、体腔液 other_fluid、膵・心筋等の特殊酵素 lab_other：検査オーダー時に正常値も定量報告される）は
#    カテゴリ潜在変数 Z_c ∈ {0, 1} (OPEN_PANEL_CAT_PRIOR = 0.08) によりコヒーレントな名簿外臓器異常クラスタを捕捉する。
# 3. 二値症状・身体所見は症例報告における陽性偏重報告（Missing-Not-At-Random）下での確率保存を守るため項目ごとに独立な疎事前確率を用いる。
OPEN_GENERAL_CONT_ABN_PRIOR: float = 0.08
OPEN_PANEL_CAT_PRIOR: float = 0.08
OPEN_PANEL_ACTIVE_CONT_ABN: float = 0.52
OPEN_FOCAL_PANEL_CONT_CATS: frozenset[str] = frozenset({"csf", "other_fluid", "lab_other"})
OPEN_STRUCTURAL_BIN_CATS: frozenset[str] = frozenset({
    "imaging",
    "csf",
    "microbiology_presentation",
    "microbiology_rapid",
    "other_fluid",
    "neuro",
})

# 全身サイトカイン（IL-6 / IFN-α）視床下部発熱中枢に直結する非局在性の発熱随伴症状
_CYTOKINE_CONSTITUTIONAL_WEIGHTS: dict[str, tuple[float, float, float]] = {
    # item_id: (max_p_at_full_cytokine, il6_coeff, ifna_coeff)
    "fever_history": (0.90, 0.80, 0.70),
    "chills_rigors": (0.52, 0.85, 0.35),
    "fatigue_malaise": (0.74, 0.70, 0.65),
    "anorexia_poor_oral_intake": (0.64, 0.65, 0.55),
    "headache": (0.42, 0.45, 0.60),
    "myalgia": (0.44, 0.40, 0.68),
}

# 上流 6 臓器チャネル (`il6_push`, `ifna_brake`, `hepatocyte_necrosis`, `biliary_stasis`, `alveolar_shunt`, `direct_shock`) に
# 対称結合する臓器系統症状（駆動チャネル == 0.0 で厳密に excess == 0.0、単調増加・有界飽和）
OPEN_ORGAN_CHANNEL_SYMPTOM_IDS: frozenset[str] = frozenset((
    "dyspnea",
    "cough",
    "purulent_sputum",
    "sputum_production",
    "chest_pain",
    "pleuritic_chest_pain",
    "arthralgia",
    "sore_throat",
    "nausea",
    "vomiting",
    "diaphoresis",
    "jaundice",
    "pruritus",
))


def compute_open_channel_symptom_excess(u_open: np.ndarray) -> dict[str, np.ndarray]:
    """`U_open` `(..., 6, T)` の上流 6 チャネルから臓器系統症状の超過発生確率 `p_excess ∈ [0, 1)` を算出する：
    - `alv_u` (+ minor `ifna_u` / `shk_u` / `il6_u`): `dyspnea`（呼吸困難 / Dyspnea）、`cough`（咳嗽 / Cough）、`purulent_sputum` / `sputum_production`（膿性痰・喀痰 / Sputum production）、`chest_pain`（胸痛 / Chest pain）、`pleuritic_chest_pain`（胸膜性胸痛 / Pleuritic chest pain）
    - `ifna_u` / `il6_u` (+ 肝胆道内臓刺激): `arthralgia`（関節痛 / Arthralgia）、`sore_throat`（咽頭痛 / Sore throat）、`nausea`（悪心 / Nausea）、`vomiting`（嘔吐 / Vomiting）、`diaphoresis`（発汗 / Diaphoresis）
    - `bil_u` (+ 高値 `nec_u`): `jaundice`（黄疸 / Jaundice）、`pruritus`（掻痒感 / Pruritus）
    対応する駆動チャネルが `0.0` のとき `p_excess == 0.0` が恒等的に成り立つ。
    """
    u = np.maximum(np.asarray(u_open, dtype=np.float64), 0.0)
    il6_u = u[..., 0, :]
    ifna_u = u[..., 1, :]
    nec_u = u[..., 2, :]
    bil_u = u[..., 3, :]
    alv_u = u[..., 4, :]
    shk_u = u[..., 5, :]

    nec_icteric = np.maximum(nec_u - 0.45, 0.0)
    nec_pruritic = np.maximum(nec_u - 0.55, 0.0)
    sputum_ex = 0.55 * (1.0 - np.exp(-(alv_u * (0.95 + 0.65 * il6_u + 0.20 * ifna_u))))

    return {
        "dyspnea": 0.78 * (1.0 - np.exp(-(1.85 * alv_u + 0.25 * ifna_u + 0.30 * shk_u))),
        "cough": 0.82 * (1.0 - np.exp(-(2.05 * alv_u + 0.55 * ifna_u))),
        "purulent_sputum": sputum_ex,
        "sputum_production": sputum_ex,
        "chest_pain": 0.32 * (1.0 - np.exp(-(0.85 * alv_u + 0.65 * shk_u))),
        "pleuritic_chest_pain": 0.26 * (1.0 - np.exp(-(alv_u * (0.65 + 0.55 * il6_u + 0.35 * shk_u)))),
        "arthralgia": 0.38 * (1.0 - np.exp(-(0.95 * ifna_u + 0.35 * il6_u))),
        "sore_throat": 0.42 * (1.0 - np.exp(-(1.15 * ifna_u + 0.25 * il6_u))),
        "nausea": 0.54 * (1.0 - np.exp(-(0.80 * il6_u + 0.45 * ifna_u + 0.60 * bil_u + 0.40 * nec_u))),
        "vomiting": 0.38 * (1.0 - np.exp(-(0.60 * il6_u + 0.35 * ifna_u + 0.50 * bil_u + 0.35 * nec_u))),
        "diaphoresis": 0.38 * (1.0 - np.exp(-(0.80 * il6_u + 0.55 * ifna_u))),
        "jaundice": 0.78 * (1.0 - np.exp(-(1.85 * bil_u + 1.15 * nec_icteric))),
        "pruritus": 0.50 * (1.0 - np.exp(-(1.05 * bil_u + 0.45 * nec_pruritic))),
    }


def _logsumexp_1d(arr: np.ndarray) -> float:
    m = float(np.max(arr))
    return m + float(math.log(float(np.sum(np.exp(arr - m)))))


def _erf_vec(x: np.ndarray) -> np.ndarray:
    sign = np.sign(x)
    ax = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    poly = (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t)
    return sign * (1.0 - poly * np.exp(-ax * ax))


def _norm_logcdf(x: np.ndarray | float, mu: np.ndarray | float, sigma: float) -> np.ndarray:
    z = (np.asarray(x, dtype=np.float64) - np.asarray(mu, dtype=np.float64)) / (max(sigma, 1e-6) * math.sqrt(2.0))
    cdf = np.clip(0.5 * (1.0 + _erf_vec(z)), 1e-12, 1.0)
    return np.log(cdf)


def build_open_world_basis(
    patient: V6Patient,
    t_grid_h: np.ndarray,
    dt_h: float,
) -> tuple[np.ndarray, np.ndarray]:
    """診断中立な上流 6 チャネル生理基底 `U_open` `(G_open, 6, T)` と複雑度事前重み `w_open` `(G_open,)` を構築する。"""
    t_len = len(t_grid_h)
    obs_ts = [o.t_h for o in patient.observations]
    t_anchor = min(obs_ts) if obs_ts else 0.0
    t_peak_anchor = min(max(t_anchor, 0.0), patient.current_time_h())

    # 3種類の診断中立な時間エンベロープ：
    # 1. env_sustained: 亜急性〜持続性（発症 t_anchor - 96h, ramp 12h）
    raw_sust = (t_grid_h >= (t_anchor - 96.0)).astype(np.float64)
    env_sustained = exact_bathtub_integrate(raw_sust, dt_h=dt_h, half_life_h=12.0, c0=0.0)

    # 2. env_acute: 急性立ち上がり（発症 -28h, ramp 8h -> 来院時 CRP 遅れ上昇や初期胆道圧スパイクを捕捉）
    raw_acute = (t_grid_h >= (min(0.0, t_anchor) - 28.0)).astype(np.float64)
    env_acute = exact_bathtub_integrate(raw_acute, dt_h=dt_h, half_life_h=8.0, c0=0.0)

    # 3. env_resolving: 治療後または自然軽快によるピーク後減衰（t_peak_anchor + 24h 以降に半減期 32h で消退）
    raw_res = ((t_grid_h >= (t_anchor - 84.0)) & (t_grid_h <= (t_peak_anchor + 24.0))).astype(np.float64)
    ramped_res = exact_bathtub_integrate(raw_res, dt_h=dt_h, half_life_h=12.0, c0=0.0)
    decayed_res = exact_bathtub_integrate(ramped_res, dt_h=dt_h, half_life_h=32.0, c0=0.0)
    env_resolving = np.where(raw_res > 0.5, ramped_res, np.maximum(ramped_res, decayed_res))

    now_h = patient.current_time_h()
    env_inhosp: np.ndarray | None = None
    if now_h >= 8.0:
        # 4. env_inhosp: 来院後（t > 0h）の院内急性点火エンベロープ（カード側と同一の時間並進対称性を保持）
        t_ign = min(4.5, now_h - 2.0)
        if now_h >= 72.0:
            raw_ih = ((t_grid_h >= t_ign) & (t_grid_h <= (t_ign + 42.0))).astype(np.float64)
            r_ih = exact_bathtub_integrate(raw_ih, dt_h=dt_h, half_life_h=6.0, c0=0.0)
            d_ih = exact_bathtub_integrate(r_ih, dt_h=dt_h, half_life_h=32.0, c0=0.0)
            env_inhosp = np.where(raw_ih > 0.5, r_ih, np.maximum(r_ih, d_ih))
        else:
            raw_ih = (t_grid_h >= t_ign).astype(np.float64)
            env_inhosp = exact_bathtub_integrate(raw_ih, dt_h=dt_h, half_life_h=6.0, c0=0.0)

    states: list[np.ndarray] = []
    weights: list[float] = []

    def _add_state(ch_levels: dict[int, float], env: np.ndarray, weight: float) -> None:
        u = np.zeros((len(CHANNELS), t_len), dtype=np.float64)
        for ch_idx, lvl in ch_levels.items():
            if lvl > 0.0:
                u[ch_idx, :] = lvl * env
        states.append(u)
        weights.append(weight)

    # 0. 健康安静状態 (Healthy rest)
    _add_state({}, env_sustained, 1.20)

    # 1. 単一チャネル優位状態（オッカム事前重み高：単一生理軸の全身炎症・肝炎・胆汁うっ滞・低酸素・ショック）
    # ch 0: il6_push（未局在の全身性細菌感染・炎症：菌血症、偽痛風/結晶誘発性関節炎、深部膿瘍、心内膜炎、皮膚軟部組織感染、成人Still病など）
    # カード側の対数正規重症度事前分布と対称に、軽中等度炎症の疫学頻度を極端な劇症炎症より自然に高く保つ
    for lvl, w_s, w_a in (
        (0.35, 1.35, 1.15),
        (0.75, 1.20, 1.00),
        (1.15, 0.90, 0.75),
        (1.65, 0.65, 0.55),
    ):
        react_nec = 0.05 if lvl >= 1.10 else 0.0
        _add_state({0: lvl, 2: react_nec}, env_sustained, w_s)
        _add_state({0: lvl, 2: react_nec}, env_acute, w_a)
    for lvl in (0.95, 1.45):
        _add_state({0: lvl, 2: 0.04}, env_resolving, 0.65)

    # ch 1: ifna_brake（未収載ウイルス感染症・SLE活動期などのI型IFN優位病態）
    for lvl in (0.65, 1.15):
        _add_state({1: lvl}, env_sustained, 0.65)

    # ch 2: hepatocyte_necrosis（未収載の急性ウイルス性肝炎 HAV/HBV/HEV・自己免疫性肝炎・虚血性肝炎など）
    for lvl in (0.40, 0.95, 1.50):
        _add_state({2: lvl}, env_sustained, 0.75)
        _add_state({2: lvl}, env_resolving, 0.55)

    # ch 3: biliary_stasis（未収載の胆汁うっ滞・悪性閉塞など）
    for lvl in (0.50, 1.25):
        _add_state({3: lvl}, env_sustained, 0.70)
        _add_state({3: lvl}, env_acute, 0.60)

    # ch 4: alveolar_shunt（非炎症性低酸素血症：心原性肺水腫・気管支喘息・肺血栓塞栓症軽症など）
    for lvl in (0.45, 1.05):
        _add_state({4: lvl}, env_sustained, 0.60)

    # ch 5: direct_shock（非敗血症性ショック：心原性・出血性・閉塞性ショックなど）
    for lvl in (0.40, 0.90):
        _add_state({5: lvl}, env_acute, 0.55)

    # 2. 2チャネル複合状態（複雑度ペナルティにより単一チャネルより穏やかに低い事前重み）
    # il6_push + ifna_brake（発熱性ウイルス・全身自己免疫疾患）
    _add_state({0: 0.35, 1: 0.85}, env_sustained, 0.35)
    _add_state({0: 0.75, 1: 0.75}, env_resolving, 0.30)
    # il6_push + hepatocyte_necrosis（発熱性肝炎：EBV/CMV/急性ウイルス性肝炎など）
    _add_state({0: 0.80, 2: 0.65}, env_sustained, 0.30)
    # il6_push + biliary_stasis（未収載の肝胆道感染症）
    _add_state({0: 0.90, 3: 0.85}, env_sustained, 0.28)
    # il6_push + alveolar_shunt（未収載の発熱性呼吸器疾患：ニューモシスチス肺炎・好酸球性肺炎・誤嚥性肺臓炎など）
    _add_state({0: 0.85, 4: 0.65}, env_sustained, 0.30)
    _add_state({0: 1.35, 4: 1.05}, env_sustained, 0.25)
    # il6_push + ifna_brake + alveolar_shunt（未収載のI型IFN優位呼吸器症候群・過敏性肺臓炎・気管支細気管支炎など）
    _add_state({0: 0.50, 1: 0.90, 4: 0.80}, env_sustained, 0.25)
    # alveolar_shunt + direct_shock（広範型肺血栓塞栓症 Massive PE・急性心筋梗塞心原性ショックなど）
    _add_state({4: 0.75, 5: 0.70}, env_acute, 0.35)
    # il6_push + direct_shock（未収載の劇症敗血症性ショック：壊死性筋膜炎・髄膜炎菌血症など）
    _add_state({0: 1.40, 5: 0.60}, env_acute, 0.28)
    if env_inhosp is not None:
        _add_state({0: 1.25, 2: 0.04}, env_inhosp, 0.28)
        _add_state({0: 1.45, 5: 0.65}, env_inhosp, 0.24)

    # 3. 3チャネル以上の全身性多臓器不全・播種性感染症基底（低事前重み：重症レプトスピラ症 Weil病・リケッチア症・重症マラリア・血球貪食症候群・多臓器敗血症など、
    #    名簿内2疾患ペア {A+B} が3軸以上を張る際の人工的な次元独占を解消し、単一臓器疾患には < 0.03 nats の影響にとどめる）
    _add_state({0: 1.25, 3: 1.25, 4: 1.05}, env_sustained, 0.11)
    _add_state({0: 1.25, 3: 1.25, 4: 1.05}, env_resolving, 0.09)
    _add_state({0: 1.20, 2: 0.95, 4: 1.00}, env_sustained, 0.10)
    _add_state({0: 1.45, 4: 1.15, 5: 0.75}, env_sustained, 0.10)
    _add_state({0: 1.45, 4: 1.15, 5: 0.75}, env_acute, 0.09)
    _add_state({0: 1.45, 2: 0.65, 3: 1.35, 4: 1.20, 5: 0.80}, env_sustained, 0.08)
    _add_state({0: 1.45, 2: 0.65, 3: 1.35, 4: 1.20, 5: 0.80}, env_resolving, 0.07)

    u_open = np.stack(states, axis=0)  # (G_open, 6, T)
    w_open = np.asarray(weights, dtype=np.float64)
    w_open /= np.sum(w_open)
    return u_open, w_open


def _open_state_claimed_masks(u_open: np.ndarray) -> dict[str, np.ndarray]:
    """`DiseaseCard.active_bathtub_items()` と完全に同一の上流チャネル閾値規則により、
    各オープンワールド基底状態 `g` `(0..G_open-1)` がどの臓器浴槽項目を駆動しているかのブールマスクを返す。
    駆動されていない臓器（例：`alveolar_shunt == 0` の全身発熱状態における `oxygen_saturation`）は
    カード側と全く同様に健康分布 `blk.log_p_healthy` で評価し、不当な広分散ペナルティを防ぐ。
    """
    ch_max = np.max(u_open, axis=-1)  # (G_open, 6)
    il6 = ch_max[:, 0]
    ifna = ch_max[:, 1]
    nec = ch_max[:, 2]
    bil = ch_max[:, 3]
    alv = ch_max[:, 4]
    shk = np.maximum(ch_max[:, 5], np.where((il6 > 1.0) | (alv > 1.2), 1.0, 0.0))

    m_cyt = (il6 > 0.02) | (ifna > 0.02)
    m_transam = (nec > 0.02) | (bil > 0.02)
    m_chol_enz = (bil > 0.15) | (nec > 0.85)
    m_bili = (bil > 0.35) | (nec > 0.85)
    m_hep_inr = (nec > 0.35) | (bil > 0.50)
    m_alv = alv > 0.02
    m_shk = shk > 0.15

    masks: dict[str, np.ndarray] = {}
    for iid in (
        "serum_crp",
        "serum_procalcitonin",
        "serum_ferritin",
        "white_blood_cell_count",
        "absolute_neutrophil_count",
        "neutrophil_fraction",
        "body_temperature",
        "serum_albumin",
        "heart_rate",
        "respiratory_rate",
    ):
        masks[iid] = m_cyt.copy()
    for iid in (
        "serum_alt",
        "serum_ast",
        "serum_ldh",
        "serum_ferritin",
    ):
        masks[iid] = masks[iid] | m_transam if iid in masks else m_transam.copy()
    for iid in (
        "serum_alkaline_phosphatase",
        "serum_gamma_glutamyl_transferase",
    ):
        masks[iid] = masks[iid] | m_chol_enz if iid in masks else m_chol_enz.copy()
    for iid in (
        "serum_bilirubin_total",
        "serum_bilirubin_direct",
    ):
        masks[iid] = masks[iid] | m_bili if iid in masks else m_bili.copy()
    masks["prothrombin_time_inr"] = m_hep_inr.copy()
    for iid in (
        "oxygen_saturation",
        "arterial_pao2",
        "pao2_fio2_ratio",
        "respiratory_rate",
        "serum_ldh",
    ):
        masks[iid] = masks[iid] | m_alv if iid in masks else m_alv.copy()
    for iid in (
        "heart_rate",
        "systolic_blood_pressure",
        "mean_arterial_pressure",
        "serum_lactate",
        "serum_creatinine",
        "blood_urea_nitrogen",
        "platelet_count",
        "prothrombin_time_inr",
        "serum_ldh",
    ):
        masks[iid] = masks[iid] | m_shk if iid in masks else m_shk.copy()
    return masks


def compute_open_world_organ_loglik(
    patient: V6Patient,
    vocab: Vocab,
    prepared: dict[str, list[PreparedItemEvidence]],
    t_grid_h: np.ndarray,
    dt_h: float,
) -> float:
    """診断中立オープンワールド人体臓器モデルの周辺対数尤度 `log P(observations | open_world_human_organ)` を計算する。

    - 臓器浴槽項目 (`item_id in BATHTUB_SPECS`): `U_open` を `compute_organ_trajectories` (`organ_faucets.json` + 固定半減期) に通し、
      疾患カードと全く同一の `cov_story_default` + 有界外れ値混合 (`1 - ε` / `ε`) で採点する。
    - 非浴槽項目: 全身サイトカイン/循環動態に直結する非特異的全身反応（発熱歴・悪寒・倦怠感・食欲不振・頭痛・筋肉痛・拡張期血圧・軽度SIADH低Na）は
      対応する上流チャネルから診断中立に評価し、局所解剖・迅速抗原・特異身体所見はオープンワールド疎異常混合で評価する。
    """
    from .inference import (
        LOG_EPS_OUTLIER,
        LOG_One_MINUS_EPS,
        _binary_noise_params,
        _score_block_batch,
    )

    if not prepared:
        return 0.0

    u_open, w_open = build_open_world_basis(patient, t_grid_h, dt_h)
    g_open, _, t_len = u_open.shape
    t0_grid = float(t_grid_h[0])

    obs_bathtubs = tuple(k for k in prepared if k in BATHTUB_SPECS)
    open_trajs: dict[str, np.ndarray] = {}
    if obs_bathtubs:
        open_trajs = compute_organ_trajectories(
            u_open,
            dt_h=dt_h,
            modifiers=patient.modifiers,
            only_items=obs_bathtubs,
        )

    now_h = patient.current_time_h()
    r_sens = patient_sensorium_reliability(patient.observations, age_years=patient.age_years, now_h=now_h)
    act_tuples_open = tuple((a.action_id, a.t_h) for a in patient.actions if a.t_h <= now_h + 1e-9)
    act_fx_open = compute_action_physiological_effects(act_tuples_open, t_grid_h, dt_h)
    apply_steroid_demargination_to_trajectories(open_trajs, act_fx_open)

    il6_u = u_open[:, 0, :]
    ifna_u = u_open[:, 1, :]
    shock_u = compute_hypoperfusion_shock(u_open)  # (G_open, T)
    sys_open = (
        compute_systemic_coupled_readouts(u_open, dt_h=dt_h, shock_precomputed=shock_u)
        if (
            set(prepared.keys())
            & ({"diastolic_blood_pressure", "shock", "gallbladder_wall_thickening"} | set(CONSTITUTIONAL_INFLAMMATORY_ITEMS))
        )
        else None
    )
    organ_sym_open = (
        compute_open_channel_symptom_excess(u_open)
        if (set(prepared.keys()) & OPEN_ORGAN_CHANNEL_SYMPTOM_IDS)
        else None
    )
    claimed_bathtub_masks = _open_state_claimed_masks(u_open)
    ch_max_open = np.max(u_open, axis=-1)  # (G_open, 6)
    open_ch_dicts = [
        {CHANNELS[c_idx]: float(ch_max_open[g_idx, c_idx]) for c_idx in range(len(CHANNELS))}
        for g_idx in range(g_open)
    ]

    total_ll_open = np.zeros(g_open, dtype=np.float64)
    log_gen_cont_h = math.log(1.0 - OPEN_GENERAL_CONT_ABN_PRIOR)
    log_gen_cont_u = math.log(OPEN_GENERAL_CONT_ABN_PRIOR)
    log_act_cont_h = math.log(1.0 - OPEN_PANEL_ACTIVE_CONT_ABN)
    log_act_cont_u = math.log(OPEN_PANEL_ACTIVE_CONT_ABN)

    # 定量報告される特殊体液・臓器酵素連続パネル (csf / other_fluid / lab_other) のみカテゴリ潜在変数 Z_c ∈ {0, 1} で周辺化
    panel_ll_uninvolved: dict[str, np.ndarray] = {}
    panel_ll_active: dict[str, np.ndarray] = {}

    for item_id, blocks in prepared.items():
        it: Item = vocab.items[item_id]

        # 0. 宿主背景・リスク因子 (category == "context"): 上流境界条件 C であり疾患が生成する下流所見ではないため中立評価
        if it.category == "context":
            for blk in blocks:
                total_ll_open += blk.log_p_unknown
            continue

        # 1. 固定半減期臓器浴槽項目（カードと完全に同一のチャネル駆動判定・連続受累率・観測雑音・外れ値混合モデル）
        if item_id in BATHTUB_SPECS:
            traj_item = open_trajs[item_id]  # (G_open, T)
            c_mask = claimed_bathtub_masks.get(item_id, np.ones(g_open, dtype=bool))
            if "steroid_demargination_env" in act_fx_open and item_id in (
                "white_blood_cell_count",
                "neutrophil_fraction",
                "absolute_neutrophil_count",
            ):
                c_mask = np.ones(g_open, dtype=bool)
            fa_vec = np.asarray(
                [channel_organ_fraction_affected(cd, item_id, is_vital=(it.category == "vital")) for cd in open_ch_dicts],
                dtype=np.float64,
            )
            if "steroid_demargination_env" in act_fx_open and item_id in (
                "white_blood_cell_count",
                "neutrophil_fraction",
                "absolute_neutrophil_count",
            ):
                fa_vec = np.maximum(fa_vec, 0.80)
            log_fa = np.log(np.clip(fa_vec, 1e-6, 1.0 - 1e-6))
            log_1m_fa = np.log(np.clip(1.0 - fa_vec, 1e-6, 1.0 - 1e-6))
            h_mid_item = it.healthy_mid_log()
            for blk in blocks:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]
                pred_raw = (1.0 - frac) * traj_item[:, idx0] + frac * traj_item[:, idx0 + 1]

                if blk.kind == "continuous":
                    assert blk.cov_story_default is not None
                    mu_pred = (
                        np.log(np.maximum(pred_raw + it.log_offset, 1e-9))
                        if it.log_scale
                        else pred_raw
                    )
                    ll_story, _ = _score_block_batch(blk.y_trans, mu_pred, blk.cov_story_default, h_mid=h_mid_item)
                    ll_active = np.logaddexp(
                        log_fa + ll_story,
                        log_1m_fa + blk.log_p_healthy,
                    )
                    ll_core = np.where(c_mask, ll_active, blk.log_p_healthy)
                    total_ll_open += np.logaddexp(
                        LOG_One_MINUS_EPS + ll_core,
                        LOG_EPS_OUTLIER + blk.log_p_unknown,
                    )
                elif blk.kind == "censored":
                    mu_pred = (
                        np.log(np.maximum(pred_raw + it.log_offset, 1e-9))
                        if it.log_scale
                        else pred_raw
                    )
                    sig = BATHTUB_SPECS[item_id].spread_log_or_lin
                    ll_c = np.zeros(g_open, dtype=np.float64)
                    for m_idx, (thr_z, rule) in enumerate(zip(blk.y_trans, blk.censor_rules)):
                        if rule == "above":
                            ll_c += _norm_logcdf(-thr_z, -mu_pred[:, m_idx], sig)
                        else:
                            ll_c += _norm_logcdf(thr_z, mu_pred[:, m_idx], sig)
                    ll_core = np.where(c_mask, ll_c, blk.log_p_healthy)
                    total_ll_open += np.logaddexp(
                        LOG_One_MINUS_EPS + ll_core,
                        LOG_EPS_OUTLIER + blk.log_p_unknown,
                    )
            continue

        # 2. 全身サイトカインおよび 6 臓器チャネルに直結する随伴症状（カード側と対称な飽和応答 ＋ 意識・知覚フィルタ r_sens）
        if item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS and it.kind == "binary" and sys_open is not None:
            p0, q_unk, eps_bin = _binary_noise_params(it)
            p0_s = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.985)
            p_ex = sys_open[f"{item_id}_excess"]
            p_traj = np.clip(p0_s + (1.0 - p0_s) * p_ex, 0.005, 0.97)
            for blk in blocks:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]
                pred_p = (1.0 - frac) * p_traj[:, idx0] + frac * p_traj[:, idx0 + 1]
                if it.category == "symptom" and r_sens < 1.0 - 1e-12:
                    pred_p = r_sens * pred_p + (1.0 - r_sens) * p0_s
                p_mix = (1.0 - eps_bin) * np.clip(pred_p, 0.005, 0.985) + eps_bin * q_unk
                y_row = blk.y_trans[None, :]
                w_row = (blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans))[None, :]
                total_ll_open += np.sum(w_row * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)
            continue

        if item_id in _CYTOKINE_CONSTITUTIONAL_WEIGHTS and it.kind == "binary":
            p_max, w_il6, w_ifna = _CYTOKINE_CONSTITUTIONAL_WEIGHTS[item_id]
            p0, q_unk, eps_bin = _binary_noise_params(it)
            p0_s = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.985)
            c_drive = np.clip(w_il6 * il6_u + w_ifna * ifna_u, 0.0, 1.0)
            p_traj = np.clip(p0_s + (p_max - p0_s) * c_drive, 0.005, 0.97)
            for blk in blocks:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]
                pred_p = (1.0 - frac) * p_traj[:, idx0] + frac * p_traj[:, idx0 + 1]
                if it.category == "symptom" and r_sens < 1.0 - 1e-12:
                    pred_p = r_sens * pred_p + (1.0 - r_sens) * p0_s
                p_mix = (1.0 - eps_bin) * np.clip(pred_p, 0.005, 0.985) + eps_bin * q_unk
                y_row = blk.y_trans[None, :]
                w_row = (blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans))[None, :]
                total_ll_open += np.sum(w_row * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)
            continue

        if organ_sym_open is not None and item_id in organ_sym_open and it.kind == "binary":
            _, q_unk, eps_bin = _binary_noise_params(it)
            p0_s = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.985)
            p_ex_org = organ_sym_open[item_id]
            p_traj = np.clip(p0_s + (1.0 - p0_s) * p_ex_org, 0.005, 0.97)
            for blk in blocks:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]
                pred_p = (1.0 - frac) * p_traj[:, idx0] + frac * p_traj[:, idx0 + 1]
                if it.category == "symptom" and r_sens < 1.0 - 1e-12:
                    pred_p = r_sens * pred_p + (1.0 - r_sens) * p0_s
                p_mix = (1.0 - eps_bin) * np.clip(pred_p, 0.005, 0.985) + eps_bin * q_unk
                y_row = blk.y_trans[None, :]
                w_row = (blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans))[None, :]
                total_ll_open += np.sum(w_row * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)
            continue

        # 3. 公共全身循環・IL-6非浸透圧性AVP分泌(SIADH低Na)・重度肝壊死直結項目
        if item_id == "serum_sodium" and it.kind == "continuous":
            # 全身性IL-6炎症は視床下部AVP分泌（軽度SIADH：139.5 -> ~133 mmol/L）を診断中立に誘導する
            na_shift = 4.8 * np.clip(il6_u, 0.0, 1.35)
            traj_na = exact_bathtub_integrate(139.5 - na_shift, dt_h=dt_h, half_life_h=18.0, c0=139.5)
            c_mask_na = ch_max_open[:, 0] > 0.02
            fa_na = 0.48
            h_mid_na = it.healthy_mid_log()
            for blk in blocks:
                if blk.kind == "continuous":
                    assert blk.cov_story_default is not None
                    pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                    idx0 = np.floor(pos).astype(np.int64)
                    frac = (pos - idx0)[None, :]
                    pred_raw = (1.0 - frac) * traj_na[:, idx0] + frac * traj_na[:, idx0 + 1]
                    mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9)) if it.log_scale else pred_raw
                    ll_s, _ = _score_block_batch(blk.y_trans, mu_pred, blk.cov_story_default, h_mid=h_mid_na)
                    ll_act = np.logaddexp(math.log(fa_na) + ll_s, math.log(1.0 - fa_na) + blk.log_p_healthy)
                    ll_core = np.where(c_mask_na, ll_act, blk.log_p_healthy)
                    total_ll_open += np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)
                else:
                    total_ll_open += float(np.logaddexp(log_gen_cont_h + blk.log_p_healthy, log_gen_cont_u + blk.log_p_unknown))
            continue

        if item_id == "diastolic_blood_pressure" and it.kind == "continuous" and sys_open is not None:
            traj_c = sys_open["diastolic_blood_pressure"]
            c_mask_dbp = (ch_max_open[:, 0] > 0.02) | (ch_max_open[:, 5] > 0.02) | (np.max(shock_u, axis=-1) > 0.02)
            fa_c = 0.78
            h_mid_dbp = it.healthy_mid_log()
            for blk in blocks:
                if blk.kind == "continuous":
                    assert blk.cov_story_default is not None
                    pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                    idx0 = np.floor(pos).astype(np.int64)
                    frac = (pos - idx0)[None, :]
                    pred_raw = (1.0 - frac) * traj_c[:, idx0] + frac * traj_c[:, idx0 + 1]
                    mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9)) if it.log_scale else pred_raw
                    ll_s, _ = _score_block_batch(blk.y_trans, mu_pred, blk.cov_story_default, h_mid=h_mid_dbp)
                    ll_act = np.logaddexp(math.log(fa_c) + ll_s, math.log(1.0 - fa_c) + blk.log_p_healthy)
                    ll_core = np.where(c_mask_dbp, ll_act, blk.log_p_healthy)
                    total_ll_open += np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)
                else:
                    total_ll_open += float(np.logaddexp(LOG_One_MINUS_EPS + blk.log_p_healthy, LOG_EPS_OUTLIER + blk.log_p_unknown))
            continue

        if item_id == "shock" and it.kind == "binary" and sys_open is not None:
            p_traj_shk = np.clip(sys_open["shock"], 0.005, 0.96)
            _, q_unk, eps_bin = _binary_noise_params(it)
            for blk in blocks:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]
                pred_p = (1.0 - frac) * p_traj_shk[:, idx0] + frac * p_traj_shk[:, idx0 + 1]
                p_mix = (1.0 - eps_bin) * np.clip(pred_p, 0.005, 0.985) + eps_bin * q_unk
                y_row = blk.y_trans[None, :]
                w_row = (blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans))[None, :]
                total_ll_open += np.sum(w_row * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)
            continue

        if item_id in ("serum_amylase", "serum_lipase") and it.kind == "continuous" and "ercp_papillary_pulse" in act_fx_open:
            d_key_e = "serum_amylase_log_delta" if item_id == "serum_amylase" else "serum_lipase_log_delta"
            h_mid_e = it.healthy_mid_log()
            z_e = h_mid_e + act_fx_open[d_key_e][None, :]  # (1, T)
            fa_e = 0.55
            for blk in blocks:
                if blk.kind == "continuous":
                    assert blk.cov_story_default is not None
                    pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                    idx0 = np.floor(pos).astype(np.int64)
                    frac = (pos - idx0)[None, :]
                    mu_pred = np.repeat((1.0 - frac) * z_e[:, idx0] + frac * z_e[:, idx0 + 1], g_open, axis=0)
                    ll_s, _ = _score_block_batch(blk.y_trans, mu_pred, blk.cov_story_default, h_mid=h_mid_e)
                    ll_act = np.logaddexp(math.log(fa_e) + ll_s, math.log(1.0 - fa_e) + blk.log_p_healthy)
                    total_ll_open += np.logaddexp(LOG_One_MINUS_EPS + ll_act, LOG_EPS_OUTLIER + blk.log_p_unknown)
                else:
                    total_ll_open += float(np.logaddexp(LOG_One_MINUS_EPS + blk.log_p_healthy, LOG_EPS_OUTLIER + blk.log_p_unknown))
            continue

        # 4. その他の局所非浴槽項目：確率保存を守る項目別疎異常混合 + 定量特殊体液/酵素パネル潜在評価
        for blk in blocks:
            if blk.kind == "binary":
                p0_raw = float(it.healthy_prevalence or 0.01)
                p0, q_unk, eps_bin = _binary_noise_params(it)
                p_s = min(max(p0_raw, 0.005), 0.985)

                w_vec = blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans)
                if item_id == "gallbladder_wall_thickening" and sys_open is not None:
                    p_react = sys_open["gallbladder_wall_thickening_reactive"]
                    pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, t_len - 1.000001)
                    idx0 = np.floor(pos).astype(np.int64)
                    frac = (pos - idx0)[None, :]
                    pr_at_t = (1.0 - frac) * p_react[:, idx0] + frac * p_react[:, idx0 + 1]
                    p_open_base = min(max(p0 * 8.0, 0.055), 0.16)
                    p_comb = 1.0 - (1.0 - p_open_base) * (1.0 - pr_at_t)
                    pm_vec = np.clip(p_comb, 0.012, 0.96)
                    y_row = blk.y_trans[None, :]
                    total_ll_open += np.sum(w_vec[None, :] * np.where(y_row > 0.5, np.log(pm_vec), np.log(1.0 - pm_vec)), axis=-1)
                else:
                    if (
                        (it.category in OPEN_STRUCTURAL_BIN_CATS and p0_raw <= 0.02)
                        or (it.category in ("physical", "physical_exam", "sign") and p0_raw <= 0.01)
                        or (it.category == "symptom" and p0_raw <= 0.0025)
                    ):
                        p_open = min(max(p0_raw * 9.0, 0.055), 0.16)
                    elif it.category in ("physical", "physical_exam", "sign") and p0 >= 0.015:
                        p_open = (1.0 - 0.16) * p_s + 0.16 * q_unk
                    else:
                        p_open = (1.0 - 0.075) * p_s + 0.075 * q_unk
                    if it.category == "symptom" and r_sens < 1.0 - 1e-12:
                        p_unclaimed_floor = (1.0 - eps_bin) * p_s + eps_bin * q_unk
                        p_open = r_sens * p_open + (1.0 - r_sens) * p_unclaimed_floor
                    total_ll_open += float(
                        np.sum(w_vec * np.where(blk.y_trans > 0.5, math.log(p_open), math.log(1.0 - p_open)))
                    )
            else:
                if it.category in OPEN_FOCAL_PANEL_CONT_CATS:
                    cat_key = it.category
                    if cat_key not in panel_ll_uninvolved:
                        panel_ll_uninvolved[cat_key] = np.zeros(g_open, dtype=np.float64)
                        panel_ll_active[cat_key] = np.zeros(g_open, dtype=np.float64)
                    ll_u_nb = float(
                        np.logaddexp(
                            LOG_One_MINUS_EPS + blk.log_p_healthy,
                            LOG_EPS_OUTLIER + blk.log_p_unknown,
                        )
                    )
                    ll_a_nb = float(
                        np.logaddexp(
                            log_act_cont_h + blk.log_p_healthy,
                            log_act_cont_u + blk.log_p_unknown,
                        )
                    )
                    panel_ll_uninvolved[cat_key] += ll_u_nb
                    panel_ll_active[cat_key] += ll_a_nb
                else:
                    total_ll_open += float(
                        np.logaddexp(
                            log_gen_cont_h + blk.log_p_healthy,
                            log_gen_cont_u + blk.log_p_unknown,
                        )
                    )

    for cat_key, ll_u_cat in panel_ll_uninvolved.items():
        ll_a_cat = panel_ll_active[cat_key]
        total_ll_open += np.logaddexp(
            math.log(1.0 - OPEN_PANEL_CAT_PRIOR) + ll_u_cat,
            math.log(OPEN_PANEL_CAT_PRIOR) + ll_a_cat,
        )

    log_w = np.log(np.maximum(w_open, 1e-15))
    return _logsumexp_1d(log_w + total_ll_open)
