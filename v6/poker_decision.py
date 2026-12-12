"""V6 打牌式决策与检查选择层（Poker-AI Belief Lookahead & Decision-Flip EVOI）。

三条核心原则：
1. 拿着整手底牌概率范围算账（Whole-Range Lookahead）：不押第一名，把所有存活候选疾病按后验权重同时往后推 24~72 小时，
   先算不对称保命红线（48 小时内失控危重火势/ショック概率），再算 72 小时生理损伤积分 + 动作创伤代价。
2. 只买会改变出牌的信息（Decision-Flip EVOI）：同时计算传统诊断熵减（info_gain_nats）与出牌改变价值（evoi, p_action_flip）。
   若两张疑似底牌眼下的最优救命动作完全相同，则区分它们的检查 EVOI = 0（不必急查）；能直接翻转"上不上侵入操作/换不换抗菌薬"的检查排第一。
3. 只精算眼下 24~72 小时分水岭，且当名单全对不上（expand_list）时诚实弃权并提示扩名单（若已出现危重失代偿则仅提示紧急支持）。
"""
from __future__ import annotations

from collections.abc import Mapping
import inspect
import math
from dataclasses import dataclass, field

import numpy as np

from vocab.vocab import Item, Vocab

from . import physiology as _physiology_mod
from .fast_kernel import DEFAULT_DT_H, compute_card_channels_batch
from .inference import PosteriorSummary, build_adaptive_time_grid
from .microbiology import (
    ANTIMICROBIAL_AGENTS,
    ASTSusceptibilityProfile,
    MICROBE_GROUP_IDS,
    compute_regimen_coverage,
    compute_regimen_spectrum,
    infer_pathogen_posterior,
    resolve_agents_from_action,
)
from .physiology import BATHTUB_SPECS, CHANNEL_INDEX, CHANNELS, compute_hypoperfusion_shock
from .schema import (
    DiseaseCard,
    V6_ACTIONS,
    V6ActionEvent,
    V6Patient,
    load_assay_target_channels,
    load_v6_vocab,
)

HORIZON_H: float = 72.0
REDLINE_THRESHOLD_48H: float = 1.30   # 48h 综合器官火势超过此线记为未受控危重风险
REDLINE_PENALTY_WEIGHT: float = 2.80  # 保命红线不对称惩罚权重

# 活菌培養（血液培養陽性 / Blood culture positivity、尿培養陽性 / Urine culture positivity）の客観的物理パラメータ
VIABLE_CULTURE_ITEMS: tuple[str, ...] = (
    "blood_culture_positivity",
    "urine_culture_positivity",
)
DELAYED_CULTURE_ITEM_IDS: frozenset[str] = frozenset((
    "blood_culture_positivity",
    "urine_culture_positivity",
    "gram_negative_bacteremia",
))
DEFAULT_CULTURE_BASELINE_P0: dict[str, float] = {
    "blood_culture_positivity": 0.01,
    "urine_culture_positivity": 0.03,
}
SPECIMEN_LABELS_JA_EN: dict[str, tuple[str, str]] = {
    "blood_culture_positivity": ("血液培養2セット採取", "Collect blood cultures (2 sets)"),
    "urine_culture_positivity": ("尿培養検体採取", "Collect urine culture"),
}
TAU_CULTURE_H: float = 36.0               # 培養成熟遅延（0h 初期投与には間に合わず、48h 第2段階判断に成熟）
C_SPECIMEN: float = 0.008                 # 検体採取コスト（静脈穿刺・無菌採尿 ~10分）
POST_ABX_VIABILITY_FACTOR: float = 0.20   # 全身抗菌薬投与後の生体内殺菌による活菌回収感度減衰係数（80% 感度喪失）
SYSTEMIC_ANTIMICROBIAL_ACTIONS: frozenset[str] = frozenset((
    "start_antibiotics",
    "start_betalactam_antibiotics",
    "start_atypical_coverage",
    "start_anti_pneumocystis_therapy",
))

# 48h 第2段階（難治例標的レスキュー / 感受性判明後デエスカレーション）POMDP パラメータ
HARM_TARGETED_RESCUE_48H: float = 0.11
HARM_BLIND_ESCALATION_48H: float = 0.24
P_TARGETED_RESCUE_48H: float = 0.90
P_BLIND_RESCUE_48H: float = 0.52
BROAD_CONT_HARM_FRAC_48H: float = 0.45
NARROW_CONT_HARM_48H: float = 0.016
CONTAMINANT_DEESC_PENALTY_48H: float = 0.35
TAU_CLINICAL_REEVAL_H: float = 26.0       # 初期抗菌薬スペクトラム外れ時の翌日臨床再評価・広域レスキュー切り替え遅延（26h）
DUAL_ABX_POLYPHARMACY_HARM: float = 0.035  # 2系統抗菌薬同時併用に伴う追加ポリファーマシー・腸内細菌叢撹乱・QT延長相互作用コスト
PAN_SUSCEPTIBLE_INTRINSIC_THR: float = 0.65  # 感受性試験で pan-susceptible 確定時、自然耐性でない薬剤クラスが示す確認済感受性閾値
PAN_SUSCEPTIBLE_CONFIRMED_COV: float = 0.98  # 感受性確認済株に対する有効クラスの有効率
SOURCE_CONTROL_PROCEDURES: tuple[str, ...] = (
    "ercp_biliary_drainage",
    "cholecystectomy_or_gallbladder_drainage",
    "urinary_obstruction_relief",
)


@dataclass(frozen=True)
class StrategySpec:
    strategy_id: str
    action_ids: tuple[str, ...]
    label_ja: str
    label_en: str
    harm_cost: float


@dataclass(frozen=True)
class ActionEvaluation:
    strategy_id: str
    label_ja: str
    label_en: str
    total_loss_72h: float
    expected_organ_burden_72h: float
    p_redline_danger_48h: float
    harm_cost: float
    loss_by_disease: dict[str, float]  # 条件期望损失 E[Loss | disease=d, strategy=a]（不含公用 harm_cost 之外的偏置）


@dataclass(frozen=True)
class RegimenEvaluation:
    regimen_id: str
    agent_ids: tuple[str, ...]
    companion_action_ids: tuple[str, ...]
    parent_strategy_id: str
    label_ja: str
    label_en: str
    expected_microbial_coverage: float
    total_loss_72h: float
    expected_organ_burden_72h: float
    p_redline_danger_48h: float
    harm_cost: float
    coverage_by_disease: dict[str, float]


@dataclass(frozen=True)
class PokerDecisionReport:
    status: str  # "recommend_action" | "defer_for_rapid_workup" | "watchful_waiting" | "abstain_expand_list"
    recommended_strategy: StrategySpec | None
    ranked_strategies: tuple[ActionEvaluation, ...]
    expected_gain_vs_wait: float
    rationale_cn: str
    card_loss_matrix: np.ndarray       # shape (D_active, S) 供毫秒级 EVOI 复用
    active_disease_ids: tuple[str, ...]
    active_belief_weights: np.ndarray  # shape (D_active,)
    pre_action_specimens: tuple[str, ...] = ()
    culture_evoi_48h: dict[str, tuple[float, float]] = field(default_factory=dict)
    clinical_sequence_ja_en: str = ""
    recommended_regimen: RegimenEvaluation | None = None
    ranked_regimens: tuple[RegimenEvaluation, ...] = ()
    deescalation_preview_48h: RegimenEvaluation | None = None
    card_loss_matrix_confirmed_anat: np.ndarray | None = None
    procedure_anatomical_targets: dict[str, frozenset[str]] = field(default_factory=dict)
    particle_loss_by_disease: dict[str, np.ndarray] = field(default_factory=dict)
    particle_shock_now_by_disease: dict[str, np.ndarray] = field(default_factory=dict)
    particle_alv_now_by_disease: dict[str, np.ndarray] = field(default_factory=dict)
    defer_horizon_h: float = 0.0
    defer_net_advantage: float = 0.0
    hourly_delay_hazard: float = 0.0
    manual_belief_override: bool = False


@dataclass(frozen=True)
class TestEVOI:
    item_id: str
    name_ja: str
    name_en: str
    evoi: float                # 出牌改变价值（扣除等待延迟与采集成本后的净期望损失下降量 >= 0）
    p_action_flip: float       # 查完后改变当前最优治疗/停顿出牌的概率 [0, 1]
    info_gain_nats: float      # 传统诊断后验香农熵下降量（对照展示：高熵减但 EVOI=0 = 分清亚型也不改治法）
    action_if_positive_or_high: str
    action_if_negative_or_low: str
    tau_tat_h: float = 0.0
    c_acq: float = 0.0


def get_modality_tat_and_cost(item: Item | str) -> tuple[float, float]:
    """検査モダリティ・語彙カテゴリのみから客観的な結果判明時間 `tau_tat_h`（時間）と採取・侵襲コスト `c_acq` を返す（疾患固有ハードコードゼロ）：
    - 口頭問診 / Verbal anamnesis（`symptom`, `context`, `history_drug_exposure`, `history_symptom_onset`）：`tau = 0.01h` (~36秒), `c = 0.0004`
    - `vital`, `neuro`（ベッドサイドバイタルサイン・意識レベル GCS）：`tau = 0.03h` (~2分), `c = 0.001`
    - `physical`（ベッドサイド身体診察）：`tau = 0.05h` (~3分), `c = 0.002`
    - POCT / 血液ガス / 尿定性・尿沈渣 / ポータブルX線・POCUSエコー：`tau = 0.25h` (~15分), `c = 0.008`
    - 一般静脈採血パネル・迅速抗原/PCR：`tau = 0.65h` (~39分), `c = 0.016`
    - 造影CTA・髄液/体腔穿刺液：`tau = 1.20h` (~72分), `c = 0.030`
    """
    if isinstance(item, str):
        if item in META_HISTORY_PROBES:
            return TAU_ANAMNESIS_H, C_ANAMNESIS
        v = load_v6_vocab()
        if item not in v.items:
            return 0.65, 0.016
        item = v.items[item]

    cat = item.category
    if cat in ("symptom", "context") or item.id in META_HISTORY_PROBES:
        return TAU_ANAMNESIS_H, C_ANAMNESIS
    if cat in ("vital", "neuro"):
        return 0.03, 0.001
    if cat in ("physical", "physical_exam", "sign"):
        return 0.05, 0.002
    if cat in ("blood_gas", "urinalysis") or item.id in ("serum_glucose", "serum_lactate"):
        return 0.25, 0.008
    if cat == "imaging":
        if "cta" in item.id or "angiography" in (item.name_en or "").lower():
            return 1.20, 0.030
        return 0.25, 0.008
    if cat in ("csf", "other_fluid"):
        return 1.20, 0.030
    return 0.65, 0.016


META_HISTORY_PROBES: dict[str, tuple[str, str]] = {
    "history_drug_exposure": (
        "服薬歴・新規薬剤/サプリメント曝露の問診",
        "Medication & recent drug/supplement exposure history",
    ),
    "history_symptom_onset": (
        "発症時期・症状経過速度の問診",
        "Symptom onset timing & temporal course history",
    ),
}
TAU_ANAMNESIS_H: float = 0.01  # ~36秒 口頭問診 / Verbal anamnesis
C_ANAMNESIS: float = 0.0004    # 超低侵襲口頭聴取コスト
_RESISTANCE_SHIFTING_CONTEXT_ITEMS: frozenset[str] = frozenset((
    "recent_antibiotic_exposure",
    "indwelling_urinary_catheter_present",
    "recent_surgery_instrumentation",
    "central_venous_catheter_present",
    "immunosuppression",
    "solid_organ_transplant",
))


def is_history_probe_id(item_id: str, vocab: Vocab | None = None) -> bool:
    """項目IDが口頭問診プローブ（症状・宿主/曝露コンテキスト・服薬歴メタ問診・発症経過メタ問診）であるか判定する。"""
    if item_id in META_HISTORY_PROBES:
        return True
    if vocab is not None and item_id in vocab.items:
        return vocab.items[item_id].category in ("symptom", "context")
    return _get_item_category_map().get(item_id, "") in ("symptom", "context")


def _extract_patient_context_flags(patient: V6Patient, now_h: float | None = None) -> dict[str, float]:
    """時刻 `now_h` までに観測済みの `category == 'context'` 項目マップを抽出する。"""
    cut_h = patient.current_time_h() if now_h is None else now_h
    cat_map = _get_item_category_map()
    flags: dict[str, float] = {}
    for o in patient.observations:
        if o.t_h <= cut_h + 1e-9 and o.value is not None and cat_map.get(o.item_id) == "context":
            flags[o.item_id] = float(o.value)
    return flags


def _call_infer_pathogen_posterior(
    pathogen_prior: dict[str, float],
    observations: tuple[object, ...] | list[object],
    failed_agent_ids: tuple[str, ...] = (),
    pan_susceptible_isolated: bool = False,
    context_flags: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """`infer_pathogen_posterior` シグネチャを動的検査し、`context_flags` 対応時は宿主・デバイス耐性シフトを伝達する。"""
    params = inspect.signature(infer_pathogen_posterior).parameters
    if "context_flags" in params:
        return infer_pathogen_posterior(
            pathogen_prior,
            observations,
            failed_agent_ids=failed_agent_ids,
            pan_susceptible_isolated=pan_susceptible_isolated,
            context_flags=context_flags,
        )
    return infer_pathogen_posterior(
        pathogen_prior,
        observations,
        failed_agent_ids=failed_agent_ids,
        pan_susceptible_isolated=pan_susceptible_isolated,
    )


def _get_patient_sensorium_reliability(patient: V6Patient, now_h: float) -> float:
    """患者の意識レベル（GCS / 意識変容）および高齢内臓痛覚鈍麻から症状自己申告信頼度 `r_sens` ∈ [0.30, 1.0] を取得する。"""
    fn = getattr(_physiology_mod, "patient_sensorium_reliability", None)
    if callable(fn):
        return float(fn(patient.observations, patient.age_years, now_h))
    return 1.0


def _card_context_prior_rr(card: DiseaseCard, item_id: str) -> float:
    fn = getattr(card, "context_prior_multiplier", None)
    if callable(fn):
        return float(fn(item_id))
    cp = getattr(card, "context_priors", None) or {}
    return float(cp.get(item_id, 1.0))


def _collect_latest_obs_map(patient: V6Patient, now_h: float) -> tuple[dict[str, float], set[str]]:
    """現在時刻 `now_h` までの最新数値観測マップ（直近6h以内の連続バイタル/検査および全期間の二値所見）と既観測カテゴリ集合を返す。"""
    latest_ts: dict[str, float] = {}
    latest_val: dict[str, float] = {}
    obs_cats: set[str] = set()
    cat_map = _get_item_category_map()
    for o in patient.observations:
        if o.t_h > now_h + 1e-9:
            continue
        val_eff: float | None = None
        if o.value is not None:
            val_eff = float(o.value)
        elif o.censor_rule == "above" and o.censor_threshold is not None:
            val_eff = float(o.censor_threshold)
        elif o.censor_rule == "below" and o.censor_threshold is not None:
            val_eff = float(o.censor_threshold)
        if val_eff is None:
            continue
        cat = cat_map.get(o.item_id, "")
        if cat:
            obs_cats.add(cat)
        if cat == "vital" and o.item_id != "body_temperature" and (now_h - o.t_h) > 12.0:
            continue
        prev_t = latest_ts.get(o.item_id)
        if prev_t is None or o.t_h >= prev_t:
            latest_ts[o.item_id] = o.t_h
            latest_val[o.item_id] = val_eff
    return latest_val, obs_cats


def _vital_instability_severity(obs_map: dict[str, float]) -> float:
    """観測済みバイタルサイン・灌流指標から連続的な急性循環不全・低酸素・意識障害赤線スコア (>= 0.0) を算出する：
    安定バイタル（例：BP 130/76, HR 78, RR 16, SpO2 98%, GCS 15）では厳密に 0.0、
    ショック・低酸素・頻呼吸・意識変容・高乳酸血症では滑らかに上昇する。
    """
    s = 0.0
    if obs_map.get("shock", 0.0) >= 0.5:
        s += 2.50
    if "systolic_blood_pressure" in obs_map:
        s += max(0.0, (96.0 - obs_map["systolic_blood_pressure"]) / 13.0)
    if "mean_arterial_pressure" in obs_map:
        s += max(0.0, (68.0 - obs_map["mean_arterial_pressure"]) / 10.0)
    if "oxygen_saturation" in obs_map:
        s += max(0.0, (93.0 - obs_map["oxygen_saturation"]) / 3.5)
    if "respiratory_rate" in obs_map:
        s += max(0.0, (obs_map["respiratory_rate"] - 22.0) / 5.0)
    if "heart_rate" in obs_map:
        s += max(0.0, (obs_map["heart_rate"] - 112.0) / 18.0)
    if "serum_lactate" in obs_map:
        s += max(0.0, (obs_map["serum_lactate"] - 2.2) / 1.2)
    if "glasgow_coma_scale" in obs_map:
        s += max(0.0, (14.0 - obs_map["glasgow_coma_scale"]) / 1.5)
    return float(s)


def _unobserved_triage_fractions(obs_map: dict[str, float], obs_cats: set[str]) -> tuple[float, float]:
    """未観測のベッドサイド主要4バイタル割合 `frac_unobs_vitals` ∈ [0, 1] と、
    未観測の初期迅速3系統精査（全身炎症血液パネル / 尿・血液ガス灌流 / 画像・迅速病原）割合 `frac_unobs_workup` ∈ [0, 1] を返す。
    """
    has_bp = ("systolic_blood_pressure" in obs_map) or ("mean_arterial_pressure" in obs_map)
    has_spo2 = "oxygen_saturation" in obs_map
    has_rr = "respiratory_rate" in obs_map
    has_hr = "heart_rate" in obs_map
    n_obs_v = int(has_bp) + int(has_spo2) + int(has_rr) + int(has_hr)
    frac_unobs_vitals = (4 - n_obs_v) / 4.0

    has_inflam_blood = any(
        k in obs_map
        for k in (
            "serum_crp",
            "serum_procalcitonin",
            "white_blood_cell_count",
            "neutrophil_fraction",
            "absolute_neutrophil_count",
        )
    ) or any(c.startswith("lab") for c in obs_cats)
    has_urine_or_poct = (
        ("urinalysis" in obs_cats)
        or ("blood_gas" in obs_cats)
        or ("serum_lactate" in obs_map)
    )
    has_focal_modality = bool(
        obs_cats & {"imaging", "microbiology_rapid", "microbiology_presentation", "csf", "other_fluid"}
    )
    n_obs_w = int(has_inflam_blood) + int(has_urine_or_poct) + int(has_focal_modality)
    frac_unobs_workup = (3 - n_obs_w) / 3.0
    return float(frac_unobs_vitals), float(frac_unobs_workup)


def _derive_procedure_anatomical_targets(
    cards: dict[str, DiseaseCard],
    vocab: Vocab | None = None,
) -> dict[str, frozenset[str]]:
    """从疾病卡物理定义（`action_effects` 根治机械减压动作 + `focal_readouts` 高特异解剖影像项）自动推导每项侵入性操作的解剖靶点集合（零硬编码动作/项目映射）。"""
    v = vocab or load_v6_vocab()
    out: dict[str, frozenset[str]] = {}
    for aid, aspec in V6_ACTIONS.items():
        if not aspec.is_invasive:
            continue
        primary_cards = [
            c for c in cards.values()
            if aid in c.action_effects and c.action_effects[aid].residual_drive <= 0.20
        ]
        if not primary_cards:
            continue
        img_targets: set[str] = set()
        for c in primary_cards:
            for iid, fr in c.focal_readouts.items():
                if iid in v.items and v.items[iid].category == "imaging" and (fr.p_present or 0.0) >= 0.80:
                    img_targets.add(iid)
        if img_targets:
            out[aid] = frozenset(img_targets)
    return out


_NON_LOCALIZING_CONSTITUTIONAL_IDS: frozenset[str] = frozenset((
    "fever_history",
    "chills_rigors",
    "fatigue_malaise",
    "anorexia_poor_oral_intake",
    "nausea",
    "vomiting",
    "shock",
    "diastolic_blood_pressure",
    "blood_culture_positivity",
    "gram_negative_bacteremia",
))


_CACHED_ITEM_CATEGORIES: dict[str, str] = {}


def _get_item_category_map() -> dict[str, str]:
    if not _CACHED_ITEM_CATEGORIES:
        v = load_v6_vocab()
        for iid, it in v.items.items():
            _CACHED_ITEM_CATEGORIES[iid] = it.category
    return _CACHED_ITEM_CATEGORIES


_LOCALIZING_EXAM_AND_FLUID_CATS: frozenset[str] = frozenset((
    "physical",
    "physical_exam",
    "sign",
    "urinalysis",
    "imaging",
    "microbiology_rapid",
    "microbiology_presentation",
    "csf",
    "other_fluid",
))


def _is_hemodynamically_unstable(patient: V6Patient, now_h: float) -> bool:
    """判定当前时刻患者是否处于急性血流动力学失代偿/敗血症性ショック（需紧急复苏与减压抢救）：
    `shock >= 0.5`、`SBP < 90 mmHg`、`MAP < 65 mmHg` 或 `serum_lactate >= 4.0 mmol/L`。
    """
    latest: dict[str, tuple[float, float]] = {}
    for o in patient.observations:
        if o.t_h > now_h + 1e-9 or o.value is None:
            continue
        if o.item_id in ("shock", "systolic_blood_pressure", "mean_arterial_pressure", "serum_lactate"):
            prev = latest.get(o.item_id)
            if prev is None or o.t_h >= prev[0]:
                latest[o.item_id] = (o.t_h, float(o.value))
    if "shock" in latest and latest["shock"][1] >= 0.5:
        return True
    if "systolic_blood_pressure" in latest and latest["systolic_blood_pressure"][1] < 90.0:
        return True
    if "mean_arterial_pressure" in latest and latest["mean_arterial_pressure"][1] < 65.0:
        return True
    if "serum_lactate" in latest and latest["serum_lactate"][1] >= 4.0:
        return True
    return False


def _procedure_anatomical_availability(
    proc_id: str,
    card: DiseaseCard,
    patient: V6Patient,
    target_map: dict[str, frozenset[str]],
    all_cards: dict[str, DiseaseCard] | None = None,
    fit_gain_vs_healthy: dict[str, float] | None = None,
    has_failed_24h_abx: bool = False,
) -> float:
    """计算侵入性机械减压动作 `proc_id` 在当前已观察解剖证据下的因果可及有效系数 η ∈ [0, 1]：
    - 对应解剖影像靶点已确认阳性 (`= 1`，如 `biliary_duct_dilation=1` / `hydronephrosis=1` / `gallbladder_wall_thickening=1`) -> η = 1.0；
    - 对应解剖影像靶点已检查且阴性 (`= 0`) -> η = 0.0（无机械梗阻空做 ERCP/插支架的物理收益为 0）；
    - 对应解剖影像尚未检查：
      * 仅认真正的局灶查体/体液定位所见（`physical` / `urinalysis` 等，严禁把非特异全身酶学 `lab_other` 如轻度 `serum_lipase` 当作胆管扩张解剖证据）；
      * 若患者处于急性ショック失代偿 (`_is_hemodynamically_unstable`) 或 >=20h 先行抗菌薬治疗失败 (`has_failed_24h_abx`) 且具脏器定位/黄疸表现，赋予紧急抢救可及率 η = 0.88；
      * 若血流动力学稳定且尚未做靶点影像（无论该卡是否有抗菌薬稳定手段，如无热黄疸未查超声前），保持审慎先验 η ∈ {0.04, 0.16}，避免未查超声盲上侵入性 ERCP/支架，同时自然涌现靶点影像的高 Decision-Flip EVOI。
    """
    targets = target_map.get(proc_id, frozenset())
    if not targets:
        return 1.0
    now_h = patient.current_time_h()
    obs_polarities: list[float] = []
    for o in patient.observations:
        if o.t_h <= now_h + 1e-9 and o.item_id in targets and o.value is not None:
            obs_polarities.append(1.0 if float(o.value) >= 0.5 else 0.0)
    if obs_polarities:
        return 1.0 if any(v >= 0.5 for v in obs_polarities) else 0.0

    cat_map = _get_item_category_map()
    gh = fit_gain_vs_healthy or {}
    other_cards = [
        c for c in (all_cards.values() if all_cards else ())
        if c.parent_group != card.parent_group
    ]
    has_organ_focal_evidence = False
    has_icteric_cholestasis = False
    for o in patient.observations:
        if o.t_h > now_h + 1e-9 or o.item_id in _NON_LOCALIZING_CONSTITUTIONAL_IDS:
            continue
        if o.item_id == "jaundice" and (o.value or 0.0) >= 0.5:
            has_icteric_cholestasis = True
        elif o.item_id == "serum_bilirubin_total" and (o.value or 0.0) >= 2.5:
            has_icteric_cholestasis = True
        ocat = cat_map.get(o.item_id, "")
        if ocat not in _LOCALIZING_EXAM_AND_FLUID_CATS:
            continue
        fr = card.focal_readouts.get(o.item_id)
        if fr is None:
            continue
        if fr.kind == "binary" and (o.value or 0.0) >= 0.5 and (fr.p_present or 0.0) >= 0.30:
            p_own = float(fr.p_present or 0.0)
            if other_cards:
                other_ps = [
                    float(oc.focal_readouts[o.item_id].p_present)
                    for oc in other_cards
                    if o.item_id in oc.focal_readouts and oc.focal_readouts[o.item_id].p_present is not None
                ]
                max_other = max(other_ps, default=0.02)
                mean_other = (sum(other_ps) / len(other_cards)) if other_ps else 0.01
                if p_own < 2.3 * max(mean_other, 0.35 * max_other, 0.04):
                    continue
            has_organ_focal_evidence = True
            break
        if fr.kind != "binary" and gh.get(o.item_id, 0.0) > 0.50:
            if other_cards and any(o.item_id in oc.focal_readouts for oc in other_cards):
                continue
            has_organ_focal_evidence = True
            break

    has_stabilizing_abx = any(
        aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS and eff.residual_drive < 0.75
        for aid, eff in card.action_effects.items()
    )
    own_ch = card.mechanism_box.max_channel_drives() if card.mechanism_box is not None else {}
    has_competing_non_surgical_etiology = bool(patient.exposures)
    if (not has_competing_non_surgical_etiology) and all_cards:
        for oc in all_cards.values():
            if oc.disease_id == card.disease_id:
                continue
            oc_eff = oc.action_effects.get(proc_id)
            if oc_eff is not None and oc_eff.residual_drive < 0.90:
                continue
            oc_ch = oc.mechanism_box.max_channel_drives() if oc.mechanism_box is not None else {}
            if any(
                own_ch.get(ch_k, 0.0) > 0.35 and oc_ch.get(ch_k, 0.0) > 0.35
                for ch_k in ("biliary_stasis", "hepatocyte_necrosis", "alveolar_shunt")
            ):
                has_competing_non_surgical_etiology = True
                break
    if (not has_stabilizing_abx) and (not has_competing_non_surgical_etiology):
        return 1.0

    is_urgent_rescue = _is_hemodynamically_unstable(patient, now_h) or has_failed_24h_abx
    biliary_shock_localized = (
        is_urgent_rescue
        and has_icteric_cholestasis
        and ("biliary_duct_dilation" in targets or "gallbladder_wall_thickening" in targets)
    )
    if is_urgent_rescue and (has_organ_focal_evidence or biliary_shock_localized):
        return 0.88
    if has_organ_focal_evidence:
        return 0.08
    return 0.04


def _corticosteroid_etiologic_availability(
    card: DiseaseCard,
    patient: V6Patient,
    target_map: dict[str, frozenset[str]],
) -> float:
    """全身ステロイド投与 (`start_corticosteroids`) の病因根拠・画像精査結合係数 η_cs ∈ [0, 1]：
    - 一次治療アクションである高奏効機械的減圧（`is_invasive`, `p_effective >= 0.80`）や `stop_suspected_drug` が存在するカードにおいて、
      `start_corticosteroids` が少数派の二次的・救済的病因（`p_effective < 0.45`、例：閉塞性黄疸中の稀な自己免疫性胆管炎や難治性DILI）である場合：
      * 対応する解剖学的画像ターゲットが未検査の間（結石・憩室等の機械的閉塞が未除外の段階）では盲目的ステロイド投与を避け η_cs = 0.15 とする；
      * `stop_suspected_drug` が一次治療のカードで被疑薬がまだ中止されていない段階では η_cs = 0.25 とし、中止後の遷延例では η_cs = 1.0 を保つ。
    - 一次炎症・ウイルス病態（`p_effective >= 0.50`）では η_cs = 1.0 を保つ。
    """
    cs_eff = card.action_effects.get("start_corticosteroids")
    if cs_eff is None:
        return 0.0
    if cs_eff.p_effective >= 0.50:
        return 1.0
    now_h = patient.current_time_h()
    done_aids = {a.action_id for a in patient.actions if a.t_h <= now_h + 1e-9}
    for other_aid, other_eff in card.action_effects.items():
        if other_aid == "start_corticosteroids":
            continue
        if other_eff.p_effective >= 0.80 and other_eff.residual_drive <= 0.15:
            if other_aid in V6_ACTIONS and V6_ACTIONS[other_aid].is_invasive:
                t_imgs = target_map.get(other_aid, frozenset())
                if t_imgs and not any(
                    o.t_h <= now_h + 1e-9 and o.item_id in t_imgs and o.value is not None
                    for o in patient.observations
                ):
                    return 0.15
                if other_aid not in done_aids:
                    return 0.35
            elif other_aid == "stop_suspected_drug" and "stop_suspected_drug" not in done_aids:
                if any(e.stop_h is None or e.stop_h > now_h for e in patient.exposures):
                    return 0.25
    return 1.0


def _build_candidate_strategies(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary | None = None,
) -> list[StrategySpec]:
    """根据名单中疾病的解除动作、动作类属包含关系（Action Subsumption）与病人当前状态，生成合法的单步动作与互补组合动作。"""
    already_done = {a.action_id for a in patient.actions}
    now_h = patient.current_time_h()
    has_active_drug = any(e.stop_h is None or e.stop_h > now_h for e in patient.exposures)

    # 类属上位动作包含（Action Ontology Subsumption）：
    # 1. 具体机械引流动作（ERCP / 胆嚢摘出・PTGBD / 尿路閉塞解除）已执行时，自动包含上位通用动作 source_control_drainage；
    # 2. 具体抗菌薬子类（start_betalactam_antibiotics / start_atypical_coverage 等）已在场且对当前存活细菌性疾病后验有效 (>= 0.45) 时，
    #    自动包含上位通用动作 start_antibiotics（若先行窄谱药已临床失败 < 0.45，则保留 start_antibiotics 供广谱升级）。
    for done_aid in list(already_done):
        pspec = V6_ACTIONS.get(done_aid)
        if pspec is not None and pspec.parent_action_id == "source_control_drainage":
            already_done.add("source_control_drainage")

    done_specific_abx = [
        a for a in already_done
        if a in V6_ACTIONS and V6_ACTIONS[a].parent_action_id == "start_antibiotics"
    ]
    if done_specific_abx and posterior is not None:
        top_hyp = getattr(posterior, "top_hypothesis", "") or ""
        pair_fits_map = getattr(posterior, "pair_fits", None) or {}
        top_pair_prob = float((getattr(posterior, "primary_Plus_coinfection_belief", None) or {}).get(top_hyp, 0.0))
        top_pair_eff = pair_fits_map[top_hyp].action_efficacy_post if (top_hyp in pair_fits_map and top_pair_prob >= 0.45) else {}

        bact_mass = 0.0
        covered_eff_mass = 0.0
        for did, card in cards.items():
            if not getattr(card, "pathogen_distribution", None):
                continue
            w_d = float(posterior.marginal_disease_presence.get(did, posterior.disease_post.get(did, 0.0)))
            bact_mass += w_d
            fit = posterior.fits.get(did)
            is_cov_eff = False
            for da in done_specific_abx:
                eff = card.action_effects.get(da)
                if eff is not None and eff.residual_drive < 0.85:
                    p_single = float(fit.action_efficacy_post.get(da, eff.p_effective)) if fit is not None else eff.p_effective
                    p_worked = max(p_single, float(top_pair_eff.get(da, 0.0)))
                    if p_worked >= 0.45:
                        is_cov_eff = True
                        break
            if is_cov_eff:
                covered_eff_mass += w_d
        if bact_mass > 1e-6 and (covered_eff_mass / bact_mass) >= 0.75:
            already_done.add("start_antibiotics")
            # 若当前在场有效抗菌薬分子已高水平覆盖存活细菌谱，任何增量菌群覆盖 < 15% 的同位抗菌薬子类（如对非闭塞性腎盂腎炎在有效 TAZ/PIPC 之上再叠非定型カバー）一并归入已满足
            active_mols: list[str] = []
            for act_ev in patient.actions:
                if act_ev.t_h <= now_h + 1e-9 and act_ev.action_id in done_specific_abx:
                    for ag in resolve_agents_from_action(act_ev.action_id, getattr(act_ev, "source_text", "")):
                        if ag not in active_mols:
                            active_mols.append(ag)
            if active_mols:
                for cand_abx, cspec in V6_ACTIONS.items():
                    if cspec.parent_action_id != "start_antibiotics" or cand_abx in already_done:
                        continue
                    rep_agents = [ag for ag, sp in ANTIMICROBIAL_AGENTS.items() if sp.parent_action_id == cand_abx]
                    if not rep_agents:
                        continue
                    exp_inc_cov = 0.0
                    for did, card in cards.items():
                        pp = (posterior.fits[did].pathogen_post if did in posterior.fits else None) or getattr(card, "pathogen_distribution", {})
                        if not pp:
                            continue
                        w_d = float(posterior.marginal_disease_presence.get(did, posterior.disease_post.get(did, 0.0))) / bact_mass
                        cur_c = compute_regimen_coverage(pp, tuple(active_mols))
                        best_add = max(compute_regimen_coverage(pp, tuple(active_mols) + (ra,)) for ra in rep_agents)
                        exp_inc_cov += w_d * max(0.0, best_add - cur_c)
                    if exp_inc_cov < 0.15:
                        already_done.add(cand_abx)

    relevant_aids: set[str] = set()
    for card in cards.values():
        for aid, eff in card.action_effects.items():
            if eff.residual_drive < 0.95:
                relevant_aids.add(aid)

    strategies: list[StrategySpec] = [
        StrategySpec(
            strategy_id="wait_and_observe",
            action_ids=(),
            label_ja="経過観察（新規介入なし）",
            label_en="Watchful waiting (no new intervention)",
            harm_cost=0.0,
        )
    ]

    valid_singles: list[str] = []
    for aid in sorted(relevant_aids):
        if aid in already_done:
            continue
        if aid == "stop_suspected_drug" and not has_active_drug:
            continue
        spec = V6_ACTIONS[aid]
        valid_singles.append(aid)
        strategies.append(
            StrategySpec(
                strategy_id=aid,
                action_ids=(aid,),
                label_ja=spec.name_ja,
                label_en=spec.name_en,
                harm_cost=spec.harm_cost,
            )
        )

    # 临床常见的两条互补联合覆盖牌（例如重症肺炎未分清定型 vs レジオネラ时 β-ラクタム + 非定型カバー；閉塞性感染の抗菌薬 + ドレナージ）
    combo_pairs = (
        ("start_betalactam_antibiotics", "start_atypical_coverage"),
        ("start_antibiotics", "ercp_biliary_drainage"),
        ("start_betalactam_antibiotics", "ercp_biliary_drainage"),
        ("start_antibiotics", "cholecystectomy_or_gallbladder_drainage"),
        ("start_betalactam_antibiotics", "cholecystectomy_or_gallbladder_drainage"),
        ("start_antibiotics", "urinary_obstruction_relief"),
        ("start_betalactam_antibiotics", "urinary_obstruction_relief"),
    )
    valid_set = set(valid_singles)
    for a1, a2 in combo_pairs:
        if a1 in valid_set and a2 in valid_set:
            s1, s2 = V6_ACTIONS[a1], V6_ACTIONS[a2]
            strategies.append(
                StrategySpec(
                    strategy_id=f"{a1}+{a2}",
                    action_ids=(a1, a2),
                    label_ja=f"{s1.name_ja} ＋ {s2.name_ja}",
                    label_en=f"{s1.name_en} + {s2.name_en}",
                    harm_cost=round(s1.harm_cost + s2.harm_cost, 4),
                )
            )

    return strategies


def _organ_burden_and_redline(
    u_channels: np.ndarray,
    idx_now: int,
    idx_48h: int,
) -> tuple[np.ndarray, np.ndarray]:
    """从疾病神经网络盒输出的 [now, now+72h] 真实上游 6 通道活性 (G, 6, T) + `shock_domino` 器官神经网络盒计算每个网格点 g 的：
    1. 72h 平均生理器官负荷 burden_72h (G,)
    2. 48h 是否仍处于高危失控火势/ショック红线 danger_48h (G,) float {0, 1}
    """
    u_future = u_channels[:, :, idx_now:]  # (G, 6, T_fut)
    il6 = u_future[:, 0, :]
    ifna = u_future[:, 1, :]
    nec = u_future[:, 2, :]
    bil = u_future[:, 3, :]
    alv = u_future[:, 4, :]

    shock = compute_hypoperfusion_shock(u_future)  # (G, T_fut)

    # 诊断中立的全身生理损伤速率
    inst_burden = (
        1.15 * il6
        + 0.30 * ifna
        + 1.30 * nec
        + 1.40 * bil
        + 1.45 * alv
        + 4.50 * shock
    )
    mean_burden_72h = np.mean(inst_burden, axis=-1)

    rel_48 = min(max(idx_48h - idx_now, 0), inst_burden.shape[-1] - 1)
    b_48 = inst_burden[:, rel_48]
    shk_48 = shock[:, rel_48]
    is_redline = ((b_48 >= REDLINE_THRESHOLD_48H) | (shk_48 >= 0.20)).astype(np.float64)
    return mean_burden_72h, is_redline


def _estimate_systemic_inflammatory_score(patient: V6Patient) -> tuple[float, bool]:
    """診断中立な全身炎症活性スコア [0, 1]（体温 / Body temperature, CRP, プロカルシトニン / Procalcitonin, 白血球数 / WBC）
    および清潔尿所見（尿定性・尿沈渣陰性）の有無を観測値から算出する。
    """
    now_h = patient.current_time_h()
    latest: dict[str, tuple[float, float]] = {}
    bin_obs: dict[str, float] = {}
    for o in patient.observations:
        if o.t_h > now_h + 1e-9:
            continue
        val_eff: float | None = None
        if o.value is not None:
            val_eff = float(o.value)
        elif o.censor_rule == "above" and o.censor_threshold is not None:
            val_eff = float(o.censor_threshold)
        if val_eff is not None:
            prev = latest.get(o.item_id)
            if prev is None or o.t_h >= prev[0]:
                latest[o.item_id] = (o.t_h, val_eff)
            bin_obs[o.item_id] = max(bin_obs.get(o.item_id, 0.0), val_eff)

    p_gain = max(float(getattr(patient.modifiers, "pyrexia_gain", 1.0)), 0.50)
    if "body_temperature" in latest:
        raw_t = latest["body_temperature"][1]
        eff_t = 36.8 + max(0.0, raw_t - 36.8) / p_gain if raw_t > 36.8 else raw_t
        s_tmp = float(np.clip((eff_t - 37.7) / 1.6, 0.0, 1.0))
    else:
        s_tmp = 0.0
    s_crp = np.clip((latest["serum_crp"][1] - 15.0) / 100.0, 0.0, 1.0) if "serum_crp" in latest else 0.0
    s_pct = np.clip((latest["serum_procalcitonin"][1] - 0.25) / 1.75, 0.0, 1.0) if "serum_procalcitonin" in latest else 0.0
    s_wbc = np.clip((latest["white_blood_cell_count"][1] - 10.5) / 7.5, 0.0, 1.0) if "white_blood_cell_count" in latest else 0.0
    s_neu = np.clip((latest["neutrophil_fraction"][1] - 78.0) / 12.0, 0.0, 1.0) if "neutrophil_fraction" in latest else 0.0

    inflam_score = float(
        np.clip(
            0.50 * max(s_crp, s_pct)
            + 0.35 * max(s_tmp, s_wbc)
            + 0.25 * max(min(s_crp, max(s_tmp, s_wbc)), 0.6 * s_neu),
            0.0,
            1.0,
        )
    )

    # 尿定性・尿沈渣が既に採取され全て陰性/正常であるか
    urine_checked = any(
        k in latest for k in ("urine_wbc_per_hpf", "urine_leukocyte_esterase_positivity", "urine_nitrite_positivity")
    )
    urine_positive = (
        ("urine_wbc_per_hpf" in latest and latest["urine_wbc_per_hpf"][1] > 8.0)
        or bin_obs.get("urine_leukocyte_esterase_positivity", 0.0) >= 0.5
        or bin_obs.get("urine_nitrite_positivity", 0.0) >= 0.5
    )
    clean_urine_observed = bool(urine_checked and not urine_positive)
    return inflam_score, clean_urine_observed


def _evaluate_two_stage_culture_pomdp(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    recommended_strategy: StrategySpec | None,
    active_dids: tuple[str, ...],
    belief_w: np.ndarray,
    loss_uncontrolled_by_d: np.ndarray,
    min_abx_controlled_loss_by_d: np.ndarray,
    p_work_rec_by_d: np.ndarray,
    coinf_pairs: list[tuple[str, str, float]] | None = None,
    single_hyp_weights: dict[str, float] | None = None,
    extra_regimen_has_abx: bool = False,
    extra_regimen_abx_harm: float = 0.0,
) -> tuple[tuple[str, ...], dict[str, tuple[float, float]]]:
    """2段階（0h -> 48h）POMDP + 活菌殺菌物理モデルによる培養検体採取タイミングの純粋数理創発。

    - 活菌培養（血液培養陽性 / Blood culture positivity、尿培養陽性 / Urine culture positivity）は成熟に
      TAU_CULTURE_H = 36.0h を要するため 0h の初期経験的治療選択は変えないが、48h 第2段階意思決定
      （1-p_eff の初期治療不応・耐性菌分岐における感受性標的レスキュー vs 盲目的広域エスカレーション、および
      p_eff 奏効分岐における広域レジメンの標的狭域化デエスカレーション）に直接寄与する。
    - 全身抗菌薬が体内に投与された後に検体を採取すると、生体内殺菌によりベースライン p0 を超える活菌回収感度が
      POST_ABX_VIABILITY_FACTOR = 0.20 に減衰する（投与前採取は感度係数 1.0 を保持）。
    """
    now_h = patient.current_time_h()
    already_observed = {
        o.item_id
        for o in patient.observations
        if o.t_h <= now_h + 1e-9 and (o.value is not None or o.censor_rule is not None)
    }

    prior_abx_active = any(
        a.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS and a.t_h <= now_h + 1e-9 for a in patient.actions
    )
    rec_aids = recommended_strategy.action_ids if recommended_strategy is not None else ()
    strat_has_abx = any(aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS for aid in rec_aids) or extra_regimen_has_abx
    abx_harm_0h = sum(V6_ACTIONS[aid].harm_cost for aid in rec_aids if aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS)
    if abx_harm_0h <= 0.0 and extra_regimen_abx_harm > 0.0:
        abx_harm_0h = extra_regimen_abx_harm

    v_pre = POST_ABX_VIABILITY_FACTOR if prior_abx_active else 1.0
    v_post = POST_ABX_VIABILITY_FACTOR if (prior_abx_active or strat_has_abx) else 1.0

    prim_coinf_u = getattr(posterior, "primary_Plus_coinfection_belief", None) or {}
    unk_val = (
        prim_coinf_u["__unknown__"]
        if (coinf_pairs and "__unknown__" in prim_coinf_u)
        else posterior.full_belief_with_unknown.get("__unknown__", 0.05)
    )
    p_unk = min(max(float(unk_val), 0.0), 0.85)
    inflam_score, clean_urine_observed = _estimate_systemic_inflammatory_score(patient)
    latest_cx_obs, _ = _collect_latest_obs_map(patient, now_h)
    vital_sev_cx = _vital_instability_severity(latest_cx_obs)
    sepsis_drive = min(1.0, max(inflam_score, 0.75 * min(vital_sev_cx, 1.35)))
    p_unk_bact = 0.55 * sepsis_drive

    # 尿培養産生カード群に属さない他臓器特異的陽性所見が既に確認されているかをカードの focal_readouts 行列から純粋導出
    from .physiology import CONSTITUTIONAL_INFLAMMATORY_ITEMS

    urinary_cx_cards = [
        c
        for c in cards.values()
        if (fr_u := c.focal_readouts.get("urine_culture_positivity")) is not None
        and (fr_u.p_present or 0.0) >= 0.30
    ]
    has_extra_urinary_anchor = False
    for o in patient.observations:
        if o.t_h <= now_h + 1e-9 and o.value is not None and float(o.value) >= 0.5:
            iid = o.item_id
            if iid in CONSTITUTIONAL_INFLAMMATORY_ITEMS:
                continue
            max_any_p = max(
                (
                    float(c.focal_readouts[iid].p_present)
                    for c in cards.values()
                    if iid in c.focal_readouts and c.focal_readouts[iid].p_present is not None
                ),
                default=0.0,
            )
            max_uri_p = max(
                (
                    float(c.focal_readouts[iid].p_present)
                    for c in urinary_cx_cards
                    if iid in c.focal_readouts and c.focal_readouts[iid].p_present is not None
                ),
                default=0.0,
            )
            if max_any_p >= 0.30 and max_uri_p < 0.10:
                has_extra_urinary_anchor = True
                break

    did_to_idx = {d: i for i, d in enumerate(active_dids)}

    # 構築 0h -> 48h 完全仮説配列（単一疾患 + 重複感染ペア + 未知オープンワールド疾患 __unknown__）
    hyp_weights_list: list[float] = []
    hyp_p_work_list: list[float] = []
    hyp_bact_hazard_list: list[float] = []
    hyp_dids_list: list[tuple[str, ...]] = []

    if coinf_pairs and single_hyp_weights is not None:
        tot_in = sum(single_hyp_weights.get(d, 0.0) for d in active_dids) + sum(pw for _, _, pw in coinf_pairs)
        scale_in = (1.0 - p_unk) / max(tot_in, 1e-12)
        for i, d in enumerate(active_dids):
            w_d = single_hyp_weights.get(d, 0.0) * scale_in
            if w_d > 1e-9:
                hyp_weights_list.append(w_d)
                hyp_p_work_list.append(float(p_work_rec_by_d[i]))
                hyp_bact_hazard_list.append(max(0.0, float(loss_uncontrolled_by_d[i] - min_abx_controlled_loss_by_d[i])))
                hyp_dids_list.append((d,))
        for da, db, pw in coinf_pairs:
            w_p = pw * scale_in
            if w_p > 1e-9 and da in did_to_idx and db in did_to_idx:
                ia, ib = did_to_idx[da], did_to_idx[db]
                haz_a = max(0.0, float(loss_uncontrolled_by_d[ia] - min_abx_controlled_loss_by_d[ia]))
                haz_b = max(0.0, float(loss_uncontrolled_by_d[ib] - min_abx_controlled_loss_by_d[ib]))
                # 重複感染では細菌性火勢を持つ側の制御確率が 48h 細菌難治リスクを支配する
                if haz_a + haz_b > 1e-6:
                    pw_comb = (haz_a * float(p_work_rec_by_d[ia]) + haz_b * float(p_work_rec_by_d[ib])) / (haz_a + haz_b)
                else:
                    pw_comb = float(p_work_rec_by_d[ia]) * float(p_work_rec_by_d[ib])
                hyp_weights_list.append(w_p)
                hyp_p_work_list.append(pw_comb)
                hyp_bact_hazard_list.append(haz_a + haz_b)
                hyp_dids_list.append((da, db))
    else:
        for i, d in enumerate(active_dids):
            hyp_weights_list.append((1.0 - p_unk) * float(belief_w[i]))
            hyp_p_work_list.append(float(p_work_rec_by_d[i]))
            hyp_bact_hazard_list.append(max(0.0, float(loss_uncontrolled_by_d[i] - min_abx_controlled_loss_by_d[i])))
            hyp_dids_list.append((d,))

    # オープンワールド未知疾患スロット __unknown__
    hyp_weights_list.append(p_unk)
    hyp_p_work_list.append(0.65 if strat_has_abx else 0.0)
    hyp_bact_hazard_list.append(2.20 * p_unk_bact)
    hyp_dids_list.append(())

    w_h = np.asarray(hyp_weights_list, dtype=np.float64)
    w_h /= max(float(np.sum(w_h)), 1e-12)
    p_work_h = np.asarray(hyp_p_work_list, dtype=np.float64)
    bact_hazard_h = np.asarray(hyp_bact_hazard_list, dtype=np.float64)

    w_ref = w_h * (1.0 - p_work_h)
    w_resp = w_h * p_work_h
    p_ref_tot = float(np.sum(w_ref))
    p_resp_tot = float(np.sum(w_resp))

    culture_evoi_48h: dict[str, tuple[float, float]] = {}
    scored_pre: list[tuple[float, float, str]] = []

    for q in VIABLE_CULTURE_ITEMS:
        if q in already_observed or recommended_strategy is None:
            culture_evoi_48h[q] = (0.0, 0.0)
            continue

        p0 = DEFAULT_CULTURE_BASELINE_P0.get(q, 0.01)
        p_org_list: list[float] = []
        for dids_tuple in hyp_dids_list:
            if not dids_tuple:
                # __unknown__ open-world hypothesis
                if q == "blood_culture_positivity":
                    p_org_list.append(0.38 * p_unk_bact)
                else:
                    u_gate = 0.15 if clean_urine_observed else 1.0
                    p_org_list.append(0.22 * p_unk_bact * u_gate)
            else:
                p_not_grown = 1.0
                for d in dids_tuple:
                    fr = cards[d].focal_readouts.get(q)
                    p_raw = float(fr.p_present) if (fr is not None and fr.p_present is not None) else p0
                    p_d_org = max(0.0, min(p_raw - p0, 0.96))
                    p_not_grown *= (1.0 - p_d_org)
                p_org_list.append(1.0 - p_not_grown)
        p_org_h = np.asarray(p_org_list, dtype=np.float64)
        if q == "blood_culture_positivity" and strat_has_abx and sepsis_drive >= 0.45:
            # 高熱・高CRP/PCT または敗血症性ショックバイタルで全身抗菌薬を開始する際、非菌血症性カードが症候群上位であっても、
            # 臨床症候群重複や細菌重複感染による潜在菌血症リスクフロアが存在し、抗菌薬投与後の殺菌減衰前に採血する価値が創発する
            occult_bact_floor = 0.24 * sepsis_drive
            p_org_h = np.maximum(p_org_h, occult_bact_floor)
            bact_hazard_eff = np.maximum(bact_hazard_h, 1.85 * sepsis_drive)
            p_work_eff = np.minimum(p_work_h, 1.0 - 0.14 * sepsis_drive)
            w_ref_q = w_h * (1.0 - p_work_eff)
            w_resp_q = w_h * p_work_eff
        elif (
            q == "urine_culture_positivity"
            and strat_has_abx
            and sepsis_drive >= 0.50
            and (not clean_urine_observed)
            and (not has_extra_urinary_anchor)
        ):
            # 感染巣未局在の敗血症・敗血症性ショック（尿定性未施行かつ他臓器局在所見なし）で広域抗菌薬を即時投与する際、
            # 潜在性尿路性敗血症 (Urosepsis) の起因菌同定感度は抗菌薬の尿中濃縮殺菌により投与後急減するため、投与前尿培養採取が創発する
            occult_uro_floor = 0.26 * sepsis_drive
            p_org_h = np.maximum(p_org_h, occult_uro_floor)
            bact_hazard_eff = np.maximum(bact_hazard_h, 1.85 * sepsis_drive)
            p_work_eff = np.minimum(p_work_h, 1.0 - 0.14 * sepsis_drive)
            w_ref_q = w_h * (1.0 - p_work_eff)
            w_resp_q = w_h * p_work_eff
        else:
            bact_hazard_eff = bact_hazard_h
            w_ref_q = w_ref
            w_resp_q = w_resp
        p_ref_q = float(np.sum(w_ref_q))
        p_resp_q = float(np.sum(w_resp_q))

        def _stage2_expected_loss(viability: float | None) -> float:
            # A. 48h 初期治療不応分岐 (1 - p_eff)
            if p_ref_q <= 1e-9:
                loss_ref = 0.0
            elif viability is None:
                l_hold = float(np.sum(w_ref_q * bact_hazard_eff))
                l_blind = float(np.sum(w_ref_q * (1.0 - P_BLIND_RESCUE_48H) * bact_hazard_eff)) + p_ref_q * HARM_BLIND_ESCALATION_48H
                loss_ref = min(l_hold, l_blind)
            else:
                p_true_pos = np.clip(viability * p_org_h, 0.0, 0.97)
                p_contam_pos = (1.0 - p_true_pos) * p0
                p_pos = p_true_pos + p_contam_pos
                p_neg = np.maximum(1.0 - p_pos, 0.0)

                w_ref_true = w_ref_q * p_true_pos
                w_ref_contam = w_ref_q * p_contam_pos
                w_ref_pos = w_ref_true + w_ref_contam
                p_rp = float(np.sum(w_ref_pos))
                if p_rp > 1e-12:
                    lh_p = float(np.sum(w_ref_pos * bact_hazard_eff))
                    lb_p = float(np.sum(w_ref_pos * (1.0 - P_BLIND_RESCUE_48H) * bact_hazard_eff)) + p_rp * HARM_BLIND_ESCALATION_48H
                    lt_p = (
                        float(np.sum(w_ref_true * (1.0 - P_TARGETED_RESCUE_48H) * bact_hazard_eff + w_ref_contam * bact_hazard_eff))
                        + p_rp * HARM_TARGETED_RESCUE_48H
                    )
                    loss_rp = min(lh_p, lb_p, lt_p)
                else:
                    loss_rp = 0.0

                w_ref_neg = w_ref_q * p_neg
                p_rn = float(np.sum(w_ref_neg))
                if p_rn > 1e-12:
                    lh_n = float(np.sum(w_ref_neg * bact_hazard_eff))
                    lb_n = float(np.sum(w_ref_neg * (1.0 - P_BLIND_RESCUE_48H) * bact_hazard_eff)) + p_rn * HARM_BLIND_ESCALATION_48H
                    loss_rn = min(lh_n, lb_n)
                else:
                    loss_rn = 0.0
                loss_ref = loss_rp + loss_rn

            # B. 48h 奏効分岐 (p_eff) における広域抗菌薬デエスカレーション判断
            broad_cont = BROAD_CONT_HARM_FRAC_48H * abx_harm_0h
            if p_resp_q <= 1e-9 or broad_cont <= 1e-9:
                loss_resp = 0.0
            elif viability is None:
                loss_resp = p_resp_q * broad_cont
            else:
                p_true_pos = np.clip(viability * p_org_h, 0.0, 0.97)
                p_contam_pos = (1.0 - p_true_pos) * p0
                p_pos = p_true_pos + p_contam_pos
                p_neg = np.maximum(1.0 - p_pos, 0.0)

                p_sp = float(np.sum(w_resp_q * p_pos))
                p_sn = float(np.sum(w_resp_q * p_neg))
                contam_mass_resp = float(np.sum(w_resp_q * p_contam_pos))

                l_keep_pos = p_sp * broad_cont
                l_deesc_pos = p_sp * NARROW_CONT_HARM_48H + contam_mass_resp * CONTAMINANT_DEESC_PENALTY_48H
                loss_resp = min(l_keep_pos, l_deesc_pos) + p_sn * broad_cont

            return loss_ref + loss_resp

        loss_no_culture = _stage2_expected_loss(None)
        gross_pre = max(0.0, loss_no_culture - _stage2_expected_loss(v_pre))
        gross_post = max(0.0, loss_no_culture - _stage2_expected_loss(v_post))
        net_pre = round(gross_pre - C_SPECIMEN, 4)
        net_post = round(gross_post - C_SPECIMEN, 4)
        culture_evoi_48h[q] = (net_pre, net_post)

        if net_pre > 0.0 and (net_pre - net_post) > 1e-4:
            scored_pre.append((net_pre - net_post, net_pre, q))

    scored_pre.sort(key=lambda t: (-t[0], -t[1]))
    pre_specimens = tuple(t[2] for t in scored_pre)
    return pre_specimens, culture_evoi_48h


def _format_clinical_sequence_ja_en(
    status: str,
    recommended_strategy: StrategySpec | None,
    pre_action_specimens: tuple[str, ...],
    recommended_regimen: RegimenEvaluation | None = None,
) -> str:
    """検体採取順序と初期治療（具名抗菌薬レジメン創発時は具体的薬剤名＋想定菌カバー率）を統合した日英バイリンガル臨床手順ラベルを生成する。"""
    if status == "abstain_expand_list" or recommended_strategy is None:
        return "特異的治療保留・鑑別リスト拡大 (Abstain & expand differential list)"
    if recommended_regimen is not None:
        act_str = (
            f"{recommended_regimen.label_ja} / {recommended_regimen.label_en} "
            f"[想定菌カバー率 / Expected coverage {recommended_regimen.expected_microbial_coverage:.1%}]"
        )
    else:
        act_str = f"{recommended_strategy.label_ja} ({recommended_strategy.label_en})"
    if not pre_action_specimens:
        return act_str
    spec_parts = [
        f"{SPECIMEN_LABELS_JA_EN[q][0]} ({SPECIMEN_LABELS_JA_EN[q][1]})"
        if q in SPECIMEN_LABELS_JA_EN
        else q
        for q in pre_action_specimens
    ]
    return f"1. 抗菌薬投与前検体採取: {' ＋ '.join(spec_parts)} -> 2. 治療開始: {act_str}"


@dataclass(frozen=True)
class _CandidateRegimenSpec:
    regimen_id: str
    agent_ids: tuple[str, ...]
    companion_action_ids: tuple[str, ...]
    parent_strategy_id: str
    label_ja: str
    label_en: str
    abx_harm_cost: float
    total_harm_cost: float


def _build_candidate_regimens(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    include_procedures: bool = True,
    allowed_procedures: tuple[str, ...] | None = None,
) -> list[_CandidateRegimenSpec]:
    """疾患特化フィルタ無しで、全9単剤・標準的な定型＋非定型2剤併用・解剖学的ソースコントロール併用レジメンを体系的に生成する。"""
    candidates: list[_CandidateRegimenSpec] = []

    # 1. 全 9 単剤レジメン
    for aid, spec in ANTIMICROBIAL_AGENTS.items():
        candidates.append(
            _CandidateRegimenSpec(
                regimen_id=aid,
                agent_ids=(aid,),
                companion_action_ids=(),
                parent_strategy_id=spec.parent_action_id,
                label_ja=spec.name_ja,
                label_en=spec.name_en,
                abx_harm_cost=spec.stewardship_harm,
                total_harm_cost=round(spec.stewardship_harm, 4),
            )
        )

    # 2. 定型 β-ラクタム系 ＋ 非定型カバー併用レジメン
    dual_abx_pairs = (
        ("ceftriaxone", "azithromycin"),
        ("ampicillin_sulbactam", "azithromycin"),
        ("piperacillin_tazobactam", "azithromycin"),
        ("ceftriaxone", "levofloxacin"),
        ("cefepime", "levofloxacin"),
    )
    for a1, a2 in dual_abx_pairs:
        if a1 in ANTIMICROBIAL_AGENTS and a2 in ANTIMICROBIAL_AGENTS:
            s1, s2 = ANTIMICROBIAL_AGENTS[a1], ANTIMICROBIAL_AGENTS[a2]
            sh = round(s1.stewardship_harm + s2.stewardship_harm + DUAL_ABX_POLYPHARMACY_HARM, 4)
            candidates.append(
                _CandidateRegimenSpec(
                    regimen_id=f"{a1}+{a2}",
                    agent_ids=(a1, a2),
                    companion_action_ids=(),
                    parent_strategy_id="start_betalactam_antibiotics+start_atypical_coverage",
                    label_ja=f"{s1.name_ja} ＋ {s2.name_ja}",
                    label_en=f"{s1.name_en} + {s2.name_en}",
                    abx_harm_cost=sh,
                    total_harm_cost=sh,
                )
            )

    # 3. 感染巣ドレナージ・閉塞解除（ERCP / PTGBD・胆嚢摘出 / 尿管ステント）との併用レジメン
    if include_procedures:
        already_done = {a.action_id for a in patient.actions}
        proc_pool = allowed_procedures if allowed_procedures is not None else SOURCE_CONTROL_PROCEDURES
        relevant_procs: list[str] = []
        for proc_id in proc_pool:
            if proc_id in already_done or proc_id not in V6_ACTIONS:
                continue
            if any(
                proc_id in c.action_effects and c.action_effects[proc_id].residual_drive < 0.95
                for c in cards.values()
            ):
                relevant_procs.append(proc_id)

        systemic_for_proc = (
            "cefazolin",
            "ampicillin_sulbactam",
            "cefmetazole",
            "ceftriaxone",
            "cefepime",
            "piperacillin_tazobactam",
            "meropenem",
            "levofloxacin",
        )
        for proc_id in relevant_procs:
            pspec = V6_ACTIONS[proc_id]
            for aid in systemic_for_proc:
                if aid not in ANTIMICROBIAL_AGENTS:
                    continue
                aspec = ANTIMICROBIAL_AGENTS[aid]
                # 当該ドレナージ手技が有効なカードの少なくとも1枚で、当該抗菌薬クラス自体も有効な殺菌作用を持つ組合せのみ生成
                if not any(
                    proc_id in c.action_effects
                    and c.action_effects[proc_id].residual_drive < 0.95
                    and aspec.parent_action_id in c.action_effects
                    and c.action_effects[aspec.parent_action_id].residual_drive < 0.95
                    for c in cards.values()
                ):
                    continue
                candidates.append(
                    _CandidateRegimenSpec(
                        regimen_id=f"{aid}+{proc_id}",
                        agent_ids=(aid,),
                        companion_action_ids=(proc_id,),
                        parent_strategy_id=f"start_antibiotics+{proc_id}",
                        label_ja=f"{aspec.name_ja} ＋ {pspec.name_ja}",
                        label_en=f"{aspec.name_en} + {pspec.name_en}",
                        abx_harm_cost=aspec.stewardship_harm,
                        total_harm_cost=round(aspec.stewardship_harm + pspec.harm_cost, 4),
                    )
                )

    return candidates


def _resolve_card_pathogen_post(
    card: DiseaseCard,
    patient: V6Patient,
    posterior: PosteriorSummary,
    pan_susceptible_override: bool = False,
    isolated_group: str | None = None,
) -> dict[str, float]:
    """カード `card` のベイズ更新済み 8 菌群事後分布を取得する。"""
    prior_dist = getattr(card, "pathogen_distribution", None) or {}
    if not prior_dist:
        return {}
    if isolated_group is not None and isolated_group in MICROBE_GROUP_IDS:
        return {m: (1.0 if m == isolated_group else 0.0) for m in MICROBE_GROUP_IDS}

    fit = posterior.fits.get(card.disease_id)
    if not pan_susceptible_override and fit is not None:
        fit_pp = getattr(fit, "pathogen_post", None)
        if fit_pp:
            return dict(fit_pp)

    failed_agents: list[str] = []
    if fit is not None:
        resolved_map = getattr(fit, "resolved_action_agents", None) or {}
        for act_id, p_eff_post in fit.action_efficacy_post.items():
            if p_eff_post < 0.25:
                for ag in resolved_map.get(act_id, ()):
                    if ag not in failed_agents:
                        failed_agents.append(ag)
    if not failed_agents:
        for act in patient.actions:
            if fit is not None and fit.action_efficacy_post.get(act.action_id, 1.0) < 0.25:
                for ag in resolve_agents_from_action(act.action_id, act.source_text):
                    if ag not in failed_agents:
                        failed_agents.append(ag)

    return _call_infer_pathogen_posterior(
        prior_dist,
        patient.observations,
        failed_agent_ids=tuple(failed_agents),
        pan_susceptible_isolated=pan_susceptible_override,
        context_flags=_extract_patient_context_flags(patient),
    )


def _select_ref_antimicrobial_action(card: DiseaseCard) -> str | None:
    for aid in ("start_antibiotics", "start_betalactam_antibiotics", "start_atypical_coverage"):
        eff = card.action_effects.get(aid)
        if eff is not None and eff.residual_drive < 0.999:
            return aid
    return None


def _class_anatomical_delivery(
    card: DiseaseCard,
    parent_action_ids: frozenset[str],
    default_anat: float,
    prior_dist: dict[str, float],
) -> float:
    """レジメンに含まれる薬理クラス `parent_action_ids`（β-ラクタム系 / 非定型カバー）が当該疾患カードの病巣へ到達・殺菌する解剖学的上限を算出する。"""
    if not prior_dist:
        return 0.0
    best_class_avail = 0.0
    for paid in parent_action_ids:
        eff = card.action_effects.get(paid)
        if eff is None or eff.residual_drive >= 0.999:
            continue
        class_agents = [ag for ag, sp in ANTIMICROBIAL_AGENTS.items() if sp.parent_action_id == paid]
        max_class_cov = max(
            (compute_regimen_coverage(prior_dist, (ag,)) for ag in class_agents),
            default=0.85,
        )
        if max_class_cov <= 0.05:
            continue
        # start_antibiotics と同等の残存駆動（<= 0.08）を持つ殺菌クラスは解剖学的天井まで到達；高残存駆動クラス（例：定型肺炎に対する非定型単剤）は実効殺菌率を減衰
        ref_aid = _select_ref_antimicrobial_action(card)
        ref_res = card.action_effects[ref_aid].residual_drive if ref_aid else eff.residual_drive
        res_ratio = max(0.0, (1.0 - eff.residual_drive) / max(1.0 - ref_res, 1e-6))
        avail = float(np.clip((eff.p_effective / max(max_class_cov, 0.80)) * res_ratio, 0.0, 1.0))
        best_class_avail = max(best_class_avail, avail)
    if best_class_avail <= 0.0 and "start_antibiotics" in card.action_effects and not (
        {"start_betalactam_antibiotics", "start_atypical_coverage"} & set(card.action_effects.keys())
    ):
        return default_anat
    return min(best_class_avail, 1.0)


def _compute_confirmed_susceptible_coverage(
    pathogen_post: dict[str, float],
    agent_ids: tuple[str, ...],
) -> float:
    """培養・薬剤感受性試験で pan-susceptible 株が確認された場合の被覆率：
    自然耐性（intrinsic spectrum < PAN_SUSCEPTIBLE_INTRINSIC_THR）はそのまま維持し、
    本来の抗菌活性クラス（spectrum >= PAN_SUSCEPTIBLE_INTRINSIC_THR）は確認済感受性 0.98 として評価する。
    """
    if not pathogen_post:
        return 0.0
    reg_spec = compute_regimen_spectrum(agent_ids)
    total = 0.0
    for m in MICROBE_GROUP_IDS:
        s_val = reg_spec[m]
        s_conf = max(s_val, PAN_SUSCEPTIBLE_CONFIRMED_COV) if s_val >= PAN_SUSCEPTIBLE_INTRINSIC_THR else s_val
        total += float(pathogen_post.get(m, 0.0)) * s_conf
    return float(total)


def evaluate_antimicrobial_regimens_poker(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    dt_h: float = DEFAULT_DT_H,
    pan_susceptible_confirmed: bool = False,
    isolated_group: str | None = None,
    include_procedures: bool = True,
    allowed_procedures: tuple[str, ...] | None = None,
    ast_profile: ASTSusceptibilityProfile | None = None,
) -> tuple[RegimenEvaluation, ...]:
    """8菌群スペクトラム被覆率 × 72h神経生理軌道（0h殺菌 vs 34h臨床再評価レスキュー）＋ 48hショック赤線 ＋ 生態学的stewardship_harm
    から具体的な抗菌薬レジメン（単剤・併用・ドレナージ併用）をゼロパッチで順位付けする。
    """
    active_dids, belief_w, coinf_pairs, single_hyp_weights = _resolve_belief_and_coinfection(cards, posterior)
    if not any(bool(getattr(cards[d], "pathogen_distribution", None)) for d in active_dids):
        return ()

    eff_pan_susc = pan_susceptible_confirmed or bool(ast_profile and ast_profile.esbl_ruled_out)
    ast_susc_set = frozenset(ast_profile.confirmed_susceptible_agents) if ast_profile else frozenset()
    ast_res_set = frozenset(ast_profile.confirmed_resistant_agents) if ast_profile else frozenset()
    proc_target_map = _derive_procedure_anatomical_targets(cards)

    candidates = _build_candidate_regimens(
        cards,
        patient,
        include_procedures=include_procedures,
        allowed_procedures=allowed_procedures,
    )
    if not candidates:
        return ()

    now_h = patient.current_time_h()
    eval_patient = patient
    if eff_pan_susc and any(a.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS for a in patient.actions):
        # 48h 培養判明後の狭域化（De-escalation）評価：先行経験的抗菌薬を候補薬へ切り替えた際の再燃リスクを比較
        eval_patient = V6Patient(
            case_id=patient.case_id,
            observations=patient.observations,
            exposures=patient.exposures,
            actions=tuple(a for a in patient.actions if a.action_id not in SYSTEMIC_ANTIMICROBIAL_ACTIONS),
            modifiers=patient.modifiers,
            now_h=now_h,
            unmapped=patient.unmapped,
        )

    t_grid_h, dt_eff = build_adaptive_time_grid(cards, eval_patient, base_dt_h=dt_h, horizon_extra_h=HORIZON_H)
    t_begin = float(t_grid_h[0])
    idx_now = int(np.clip(round((now_h - t_begin) / dt_eff), 0, len(t_grid_h) - 1))
    idx_48h = int(np.clip(round((now_h + 48.0 - t_begin) / dt_eff), 0, len(t_grid_h) - 1))

    n_d = len(active_dids)
    n_r = len(candidates)

    # 各疾患 d について必要な軌道を事前一括計算（25レジメン評価を < 15ms で完了させる）
    pathogen_posts: dict[str, dict[str, float]] = {}
    failed_agent_mult_by_d: dict[str, dict[str, float]] = {}
    anat_avail_by_d: dict[str, float] = {}
    b_un_by_d: dict[str, float] = {}
    r_un_by_d: dict[str, float] = {}
    b_abx0_by_d: dict[str, float] = {}
    r_abx0_by_d: dict[str, float] = {}
    b_abx24_by_d: dict[str, float] = {}
    r_abx24_by_d: dict[str, float] = {}

    # ドレナージ併用ごとの事前計算キャッシュ: (did, proc_id) -> (p_proc, b_p_abx0, r_p_abx0, b_p_unsterilized, r_p_unsterilized)
    proc_traj_cache: dict[tuple[str, str], tuple[float, float, float, float, float]] = {}
    relevant_procs_in_cands = sorted({c.companion_action_ids[0] for c in candidates if c.companion_action_ids})

    need_map = bool(coinf_pairs)
    u_map_un: dict[str, np.ndarray] = {}
    u_map_abx0: dict[str, np.ndarray] = {}
    u_map_abx24: dict[str, np.ndarray] = {}

    # 未被覆分岐（1 - p_cov）：培養成熟前ステージ1（~55% 期間）の未制御生理負荷（48h De-escalation 安定時は 22% 再燃振幅）
    uncovered_window_frac = 0.22 if eff_pan_susc else 0.55

    for did in active_dids:
        card = cards[did]
        fit = posterior.fits[did]
        grid_w = np.exp(fit.log_post_grid)
        grid_w /= np.sum(grid_w)
        m_idx = fit.map_index

        # 同一宿主内で既に投与され臨床的に不応（action_efficacy_post < 0.25）と判明した抗菌薬は当該株に対し耐性が実証済み
        ag_mult: dict[str, float] = {}
        res_ag_map = getattr(fit, "resolved_action_agents", None) or {}
        for act_id, p_eff_post in fit.action_efficacy_post.items():
            if p_eff_post < 0.25:
                ags = res_ag_map.get(act_id) or ()
                if not ags:
                    for ev in patient.actions:
                        if ev.action_id == act_id:
                            ags = ags + resolve_agents_from_action(ev.action_id, ev.source_text)
                for ag in ags:
                    if ag in ast_susc_set:
                        continue
                    ag_mult[ag] = min(ag_mult.get(ag, 1.0), float(p_eff_post))
        failed_agent_mult_by_d[did] = ag_mult

        pp = _resolve_card_pathogen_post(
            card,
            patient,
            posterior,
            pan_susceptible_override=eff_pan_susc,
            isolated_group=isolated_group,
        )
        pathogen_posts[did] = pp

        u_wait, _ = compute_card_channels_batch(card, eval_patient, fit.grid, t_grid_h)
        bw, rw = _organ_burden_and_redline(u_wait, idx_now, idx_48h)
        ew_bw = float(np.sum(grid_w * bw))
        ew_rw = float(np.sum(grid_w * rw))
        b_un_by_d[did] = ew_bw
        r_un_by_d[did] = ew_rw
        if need_map:
            u_map_un[did] = u_wait[m_idx : m_idx + 1]

        ref_aid = _select_ref_antimicrobial_action(card)
        if ref_aid is None or not pp:
            anat_avail_by_d[did] = 0.0
            b_abx0_by_d[did] = ew_bw
            r_abx0_by_d[did] = ew_rw
            b_abx24_by_d[did] = ew_bw
            r_abx24_by_d[did] = ew_rw
            if need_map:
                u_map_abx0[did] = u_map_un[did]
                u_map_abx24[did] = u_map_un[did]
        else:
            prior_dist = getattr(card, "pathogen_distribution", {}) or pp
            max_single_cov = max(
                (compute_regimen_coverage(prior_dist, (ag,)) for ag in ANTIMICROBIAL_AGENTS),
                default=0.90,
            )
            eff_ref = card.action_effects[ref_aid]
            anat_avail_by_d[did] = float(np.clip(eff_ref.p_effective / max(max_single_cov, 0.85), 0.25, 1.0))

            u0, _ = compute_card_channels_batch(
                card,
                eval_patient,
                fit.grid,
                t_grid_h,
                extra_actions=(V6ActionEvent(ref_aid, now_h),),
                extra_actions_effective=True,
            )
            b0, r0 = _organ_burden_and_redline(u0, idx_now, idx_48h)
            ew_b0 = float(np.sum(grid_w * b0))
            ew_r0 = float(np.sum(grid_w * r0))

            ew_b_miss = ew_b0 + uncovered_window_frac * max(0.0, ew_bw - ew_b0)
            ew_r_miss = ew_r0 + uncovered_window_frac * max(0.0, ew_rw - ew_r0)

            b_abx0_by_d[did] = ew_b0
            r_abx0_by_d[did] = ew_r0
            b_abx24_by_d[did] = ew_b_miss
            r_abx24_by_d[did] = ew_r_miss
            if need_map:
                u_map_abx0[did] = u0[m_idx : m_idx + 1]
                u_map_abx24[did] = u0[m_idx : m_idx + 1] + uncovered_window_frac * np.maximum(
                    u_map_un[did] - u0[m_idx : m_idx + 1], 0.0
                )

        for proc_id in relevant_procs_in_cands:
            peff_spec = card.action_effects.get(proc_id)
            if peff_spec is None or peff_spec.residual_drive >= 0.999:
                proc_traj_cache[(did, proc_id)] = (0.0, b_abx0_by_d[did], r_abx0_by_d[did], b_abx24_by_d[did], r_abx24_by_d[did])
                continue
            ev_proc = (V6ActionEvent(proc_id, now_h),)
            if ref_aid is not None and pp:
                up0, _ = compute_card_channels_batch(
                    card,
                    eval_patient,
                    fit.grid,
                    t_grid_h,
                    extra_actions=ev_proc + (V6ActionEvent(ref_aid, now_h),),
                    extra_actions_effective=True,
                )
            else:
                up0, _ = compute_card_channels_batch(
                    card, eval_patient, fit.grid, t_grid_h, extra_actions=ev_proc, extra_actions_effective=True
                )
            bp0, rp0 = _organ_burden_and_redline(up0, idx_now, idx_48h)
            ew_bp0 = float(np.sum(grid_w * bp0))
            ew_rp0 = float(np.sum(grid_w * rp0))
            if pp and ref_aid is not None:
                # 機械的ドレナージは閉塞うっ滞を解除するが、起因菌が抗菌薬非感受性 (1 - p_cov) の場合、
                # 既に血中・組織へ播種された全身細菌増殖・エンドトキシン血症成分（および先行抗菌薬不応の難治性組織感染）は残存する
                breakthrough_septic = 0.24 if ag_mult else 0.0
                f_septic_b = float(0.055 + breakthrough_septic + np.clip((ew_bw - 2.20) / 3.5, 0.0, 0.42))
                f_septic_r = float((0.15 if ag_mult else 0.0) + np.clip((ew_bw - 2.20) / 3.5, 0.0, 0.42))
                ew_bp_miss = ew_bp0 + f_septic_b * max(0.0, ew_bw - ew_bp0)
                ew_rp_miss = ew_rp0 + f_septic_r * max(0.0, ew_rw - ew_rp0)
            else:
                ew_bp_miss = ew_bp0
                ew_rp_miss = ew_rp0
            has_failed_abx_d = any(
                act.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS
                and (now_h - act.t_h) >= 20.0
                and float(fit.action_efficacy_post.get(act.action_id, 1.0)) < 0.25
                for act in patient.actions
            )
            anat_eta_proc = _procedure_anatomical_availability(
                proc_id,
                card,
                patient,
                proc_target_map,
                all_cards=cards,
                fit_gain_vs_healthy=getattr(fit, "item_gain_vs_healthy", None),
                has_failed_24h_abx=has_failed_abx_d,
            )
            proc_traj_cache[(did, proc_id)] = (
                peff_spec.p_effective * anat_eta_proc,
                ew_bp0,
                ew_rp0,
                ew_bp_miss,
                ew_rp_miss,
            )

    reg_burden_mat = np.zeros((n_d, n_r), dtype=np.float64)
    reg_redline_mat = np.zeros((n_d, n_r), dtype=np.float64)
    reg_cov_mat = np.zeros((n_d, n_r), dtype=np.float64)
    reg_pkill_mat = np.zeros((n_d, n_r), dtype=np.float64)

    for d_idx, did in enumerate(active_dids):
        card = cards[did]
        pp = pathogen_posts[did]
        ag_mult = failed_agent_mult_by_d[did]
        prior_dist = getattr(card, "pathogen_distribution", {}) or pp
        anat_base = anat_avail_by_d[did]
        b_un, r_un = b_un_by_d[did], r_un_by_d[did]
        b0, r0 = b_abx0_by_d[did], r_abx0_by_d[did]
        b24, r24 = b_abx24_by_d[did], r_abx24_by_d[did]

        for r_idx, cand in enumerate(candidates):
            parent_classes = frozenset(
                ANTIMICROBIAL_AGENTS[ag].parent_action_id for ag in cand.agent_ids if ag in ANTIMICROBIAL_AGENTS
            )
            anat = _class_anatomical_delivery(card, parent_classes, anat_base, prior_dist) if pp else 0.0

            if not pp or anat <= 0.0:
                p_cov = 0.0
            elif eff_pan_susc:
                p_cov = _compute_confirmed_susceptible_coverage(pp, cand.agent_ids)
                if any(ag in ast_susc_set for ag in cand.agent_ids) and p_cov >= 0.30:
                    p_cov = max(p_cov, PAN_SUSCEPTIBLE_CONFIRMED_COV)
                if all(ag in ast_res_set for ag in cand.agent_ids):
                    p_cov *= 0.05
                for ag in cand.agent_ids:
                    if ag in ag_mult and len(cand.agent_ids) == 1:
                        p_cov *= ag_mult[ag]
            else:
                eff_cov = 0.0
                for m in MICROBE_GROUP_IDS:
                    surv = 1.0
                    for ag in cand.agent_ids:
                        sp = ANTIMICROBIAL_AGENTS[ag]
                        ag_anat = _class_anatomical_delivery(
                            card, frozenset((sp.parent_action_id,)), anat_base, prior_dist
                        )
                        host_mult = ag_mult.get(ag, 1.0)
                        ag_spec_cov = float(sp.spectrum.get(m, 0.0))
                        if ag in ast_susc_set and ag_spec_cov >= 0.30:
                            ag_spec_cov = max(ag_spec_cov, PAN_SUSCEPTIBLE_CONFIRMED_COV)
                        elif ag in ast_res_set:
                            ag_spec_cov *= 0.05
                        surv *= 1.0 - ag_spec_cov * host_mult * (1.0 if ag_anat > 0.05 else 0.0)
                    eff_cov += float(pp.get(m, 0.0)) * (1.0 - surv)
                p_cov = eff_cov
            reg_cov_mat[d_idx, r_idx] = p_cov

            b_hit_no_proc = anat * b0 + (1.0 - anat) * b_un
            r_hit_no_proc = anat * r0 + (1.0 - anat) * r_un
            b_miss_no_proc = anat_base * b24 + (1.0 - anat_base) * b_un
            r_miss_no_proc = anat_base * r24 + (1.0 - anat_base) * r_un

            if not cand.companion_action_ids:
                reg_pkill_mat[d_idx, r_idx] = min(0.99, p_cov * anat)
                if not pp or anat_base <= 0.0:
                    reg_burden_mat[d_idx, r_idx] = b_un
                    reg_redline_mat[d_idx, r_idx] = r_un
                else:
                    reg_burden_mat[d_idx, r_idx] = p_cov * b_hit_no_proc + (1.0 - p_cov) * b_miss_no_proc
                    reg_redline_mat[d_idx, r_idx] = p_cov * r_hit_no_proc + (1.0 - p_cov) * r_miss_no_proc
            else:
                proc_id = cand.companion_action_ids[0]
                p_proc, bp0, rp0, bp24, rp24 = proc_traj_cache[(did, proc_id)]
                p_abx_eff = p_cov * (1.0 if anat > 0.05 else 0.0)
                reg_pkill_mat[d_idx, r_idx] = min(0.99, 1.0 - (1.0 - p_proc) * (1.0 - p_abx_eff * anat))
                b_when_proc = p_abx_eff * bp0 + (1.0 - p_abx_eff) * bp24
                r_when_proc = p_abx_eff * rp0 + (1.0 - p_abx_eff) * rp24
                b_when_no_proc = (
                    (p_abx_eff * b_hit_no_proc + (1.0 - p_abx_eff) * b_miss_no_proc)
                    if (pp and anat_base > 0.0)
                    else b_un
                )
                r_when_no_proc = (
                    (p_abx_eff * r_hit_no_proc + (1.0 - p_abx_eff) * r_miss_no_proc)
                    if (pp and anat_base > 0.0)
                    else r_un
                )
                reg_burden_mat[d_idx, r_idx] = p_proc * b_when_proc + (1.0 - p_proc) * b_when_no_proc
                reg_redline_mat[d_idx, r_idx] = p_proc * r_when_proc + (1.0 - p_proc) * r_when_no_proc

    # 多病重複感染ペア（例：bacterial_pneumonia+viral_pneumonia）の u_a + u_b 加算軌道評価
    did_to_idx = {d: i for i, d in enumerate(active_dids)}
    pair_reg_b: np.ndarray | None = None
    pair_reg_r: np.ndarray | None = None
    norm_s_w: np.ndarray | None = None
    norm_p_w: np.ndarray | None = None
    if coinf_pairs and single_hyp_weights is not None:
        s_vec = np.asarray([single_hyp_weights.get(d, 0.0) for d in active_dids], dtype=np.float64)
        p_vec = np.asarray([pw for _, _, pw in coinf_pairs], dtype=np.float64)
        tot_h = float(np.sum(s_vec) + np.sum(p_vec))
        if tot_h > 1e-9:
            norm_s_w = s_vec / tot_h
            norm_p_w = p_vec / tot_h
            n_p = len(coinf_pairs)
            pair_reg_b = np.zeros((n_p, n_r), dtype=np.float64)
            pair_reg_r = np.zeros((n_p, n_r), dtype=np.float64)
            for p_idx, (da, db, _) in enumerate(coinf_pairs):
                ia, ib = did_to_idx[da], did_to_idx[db]
                ua0, ua24 = u_map_abx0[da], u_map_abx24[da]
                ub0, ub24 = u_map_abx0[db], u_map_abx24[db]
                u_4 = np.clip(
                    np.concatenate((ua0 + ub0, ua0 + ub24, ua24 + ub0, ua24 + ub24), axis=0),
                    0.0,
                    3.0,
                )
                b_4, r_4 = _organ_burden_and_redline(u_4, idx_now, idx_48h)
                for r_idx in range(n_r):
                    pa = float(reg_pkill_mat[ia, r_idx])
                    pb = float(reg_pkill_mat[ib, r_idx])
                    probs_4 = np.asarray(
                        (pa * pb, pa * (1.0 - pb), (1.0 - pa) * pb, (1.0 - pa) * (1.0 - pb)),
                        dtype=np.float64,
                    )
                    pair_reg_b[p_idx, r_idx] = float(np.sum(probs_4 * b_4))
                    pair_reg_r[p_idx, r_idx] = float(np.sum(probs_4 * r_4))

    # 細菌性カード群に対する重み付き期待微生物カバー率の分母
    bact_mask = np.asarray([1.0 if pathogen_posts[d] else 0.0 for d in active_dids], dtype=np.float64)
    bact_w_sum = float(np.sum(belief_w * bact_mask))

    out_evals: list[RegimenEvaluation] = []
    for r_idx, cand in enumerate(candidates):
        if pair_reg_b is not None and pair_reg_r is not None and norm_s_w is not None and norm_p_w is not None:
            exp_b = float(np.sum(norm_s_w * reg_burden_mat[:, r_idx]) + np.sum(norm_p_w * pair_reg_b[:, r_idx]))
            exp_r = float(np.sum(norm_s_w * reg_redline_mat[:, r_idx]) + np.sum(norm_p_w * pair_reg_r[:, r_idx]))
        else:
            exp_b = float(np.sum(belief_w * reg_burden_mat[:, r_idx]))
            exp_r = float(np.sum(belief_w * reg_redline_mat[:, r_idx]))
        tot_loss = exp_b + REDLINE_PENALTY_WEIGHT * exp_r + cand.total_harm_cost
        exp_cov = (
            float(np.sum(belief_w * bact_mask * reg_cov_mat[:, r_idx])) / bact_w_sum
            if bact_w_sum > 1e-9
            else 0.0
        )
        cov_by_d = {d: round(float(reg_cov_mat[i, r_idx]), 4) for i, d in enumerate(active_dids)}
        out_evals.append(
            RegimenEvaluation(
                regimen_id=cand.regimen_id,
                agent_ids=cand.agent_ids,
                companion_action_ids=cand.companion_action_ids,
                parent_strategy_id=cand.parent_strategy_id,
                label_ja=cand.label_ja,
                label_en=cand.label_en,
                expected_microbial_coverage=round(exp_cov, 4),
                total_loss_72h=round(tot_loss, 4),
                expected_organ_burden_72h=round(exp_b, 4),
                p_redline_danger_48h=round(exp_r, 4),
                harm_cost=cand.total_harm_cost,
                coverage_by_disease=cov_by_d,
            )
        )

    out_evals.sort(key=lambda e: (e.total_loss_72h, e.harm_cost, -e.expected_microbial_coverage))
    return tuple(out_evals)


def recommend_culture_guided_regimen(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    pan_susceptible_isolated: bool = True,
    isolated_group: str | None = None,
    dt_h: float = DEFAULT_DT_H,
    ast_profile: ASTSusceptibilityProfile | None = None,
) -> RegimenEvaluation | None:
    """48h 培養・薬剤感受性判明後の標的狭域化（De-escalation）または標的抗菌薬選択を純粋な期待損失最小化で導出する。"""
    ranked_deesc = evaluate_antimicrobial_regimens_poker(
        cards,
        patient,
        posterior,
        dt_h=dt_h,
        pan_susceptible_confirmed=pan_susceptible_isolated,
        isolated_group=isolated_group,
        include_procedures=False,
        ast_profile=ast_profile,
    )
    if not ranked_deesc:
        return None
    # 培養・感受性確定後の標的デエスカレーション：
    # 耐性変異株（pan_susceptible=False かつ具体的な AST 感受性確認薬が存在する場合）では、未測定薬への盲目的外挿を避け AST 感受性確認済かつ実効被覆 >= 0.80 の狭域薬を優先する
    high_cov = [r for r in ranked_deesc if r.expected_microbial_coverage >= 0.80]
    if (
        high_cov
        and (not pan_susceptible_isolated)
        and ast_profile is not None
        and ast_profile.confirmed_susceptible_agents
    ):
        susc_confirmed = [
            r
            for r in high_cov
            if all(ag in ast_profile.confirmed_susceptible_agents for ag in r.agent_ids)
        ]
        if susc_confirmed:
            return susc_confirmed[0]
    if high_cov:
        return high_cov[0]
    viable = [r for r in ranked_deesc if r.expected_microbial_coverage >= 0.45]
    return viable[0] if viable else ranked_deesc[0]


def _resolve_belief_and_coinfection(
    cards: dict[str, DiseaseCard],
    posterior: PosteriorSummary,
) -> tuple[tuple[str, ...], np.ndarray, list[tuple[str, str, float]], dict[str, float] | None]:
    """`PosteriorSummary` から生存疾患リスト・限界存在重み・重複感染ペア重みを抽出する
    （単体テストで `posterior.disease_post` が手動上書きされた場合も完全互換）。
    """
    in_deck_full = {d: float(p) for d, p in posterior.full_belief_with_unknown.items() if d in cards}
    sum_in_full = sum(in_deck_full.values())
    manual_override = False
    if sum_in_full > 1e-9:
        for d, p_post in posterior.disease_post.items():
            if d in in_deck_full and abs(float(p_post) - in_deck_full[d] / sum_in_full) > 1e-2:
                manual_override = True
                break

    marg = getattr(posterior, "marginal_disease_presence", None)
    coinf_raw = getattr(posterior, "coinfection_post", None) or {}
    prim_plus_coinf = getattr(posterior, "primary_Plus_coinfection_belief", None) or {}
    top_hyp = getattr(posterior, "top_hypothesis", "") or ""

    coinf_pairs: list[tuple[str, str, float]] = []
    if not manual_override and coinf_raw:
        source_map = prim_plus_coinf if prim_plus_coinf else coinf_raw
        # オッカムの剃刀：重複感染ペアが単一疾患仮説を上回って top_hypothesis または coinfection_identified となった場合のみ多病重畳モードを有効化
        if ("+" in top_hyp) or (getattr(posterior, "verdict", "") == "coinfection_identified"):
            for k, prob in sorted(source_map.items(), key=lambda kv: -float(kv[1])):
                if "+" in k and float(prob) >= 0.10:
                    parts = k.split("+")
                    if len(parts) == 2 and parts[0] in cards and parts[1] in cards:
                        coinf_pairs.append((parts[0], parts[1], float(prob)))

    if not manual_override and marg and coinf_pairs:
        presence_map = {d: float(marg.get(d, 0.0)) for d in cards}
    else:
        presence_map = {d: float(posterior.disease_post.get(d, 0.0)) for d in cards}

    active_set = {d for d, p in presence_map.items() if p >= 0.005}
    for da, db, _ in coinf_pairs:
        active_set.add(da)
        active_set.add(db)

    if not active_set:
        top_d = max(presence_map, key=presence_map.get)
        active_dids = (top_d,)
    else:
        active_dids = tuple(sorted(active_set, key=lambda d: (-presence_map.get(d, 0.0), d)))

    raw_w = np.asarray([max(presence_map.get(d, 0.0), 1e-6) for d in active_dids], dtype=np.float64)
    belief_w = raw_w / np.sum(raw_w)

    single_hyp_weights: dict[str, float] | None = None
    if coinf_pairs and prim_plus_coinf:
        single_hyp_weights = {d: float(prim_plus_coinf.get(d, 0.0)) for d in active_dids}

    return active_dids, belief_w, coinf_pairs, single_hyp_weights


def evaluate_actions_poker(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    dt_h: float = DEFAULT_DT_H,
) -> PokerDecisionReport:
    """拿着当前整手疾病后验分布（含多病叠加假说），往后推演 72 小时评估每个候选出牌策略与给药前活菌培养顺序。"""
    now_h = patient.current_time_h()
    strategies = _build_candidate_strategies(cards, patient, posterior=posterior)
    proc_target_map = _derive_procedure_anatomical_targets(cards)

    in_deck_full_chk = {d: float(p) for d, p in posterior.full_belief_with_unknown.items() if d in cards}
    sum_in_full_chk = sum(in_deck_full_chk.values())
    is_manual_override = False
    if sum_in_full_chk > 1e-9:
        for d, p_post in posterior.disease_post.items():
            if d in in_deck_full_chk and abs(float(p_post) - in_deck_full_chk[d] / sum_in_full_chk) > 1e-2:
                is_manual_override = True
                break

    active_dids, belief_w, coinf_pairs, single_hyp_weights = _resolve_belief_and_coinfection(cards, posterior)

    t_grid_h, dt_eff = build_adaptive_time_grid(cards, patient, base_dt_h=dt_h, horizon_extra_h=HORIZON_H)
    t_begin = float(t_grid_h[0])
    idx_now = int(np.clip(round((now_h - t_begin) / dt_eff), 0, len(t_grid_h) - 1))
    idx_48h = int(np.clip(round((now_h + 48.0 - t_begin) / dt_eff), 0, len(t_grid_h) - 1))

    n_d = len(active_dids)
    n_s = len(strategies)
    burden_mat = np.zeros((n_d, n_s), dtype=np.float64)
    redline_mat = np.zeros((n_d, n_s), dtype=np.float64)
    burden_confirmed_mat = np.zeros((n_d, n_s), dtype=np.float64)
    redline_confirmed_mat = np.zeros((n_d, n_s), dtype=np.float64)
    p_work_mat = np.zeros((n_d, n_s), dtype=np.float64)
    loss_uncontrolled_by_d = np.zeros(n_d, dtype=np.float64)
    min_abx_controlled_loss_by_d = np.zeros(n_d, dtype=np.float64)
    part_b_by_d: dict[str, np.ndarray] = {}
    part_r_by_d: dict[str, np.ndarray] = {}
    particle_shock_now_by_d: dict[str, np.ndarray] = {}
    particle_alv_now_by_d: dict[str, np.ndarray] = {}
    card_exp_shock_now = np.zeros(n_d, dtype=np.float64)
    card_exp_alv_now = np.zeros(n_d, dtype=np.float64)

    need_map_channels = bool(coinf_pairs)
    u_wait_map: dict[str, np.ndarray] = {}
    u_eff_map: dict[tuple[str, int], np.ndarray] = {}

    for d_idx, did in enumerate(active_dids):
        card = cards[did]
        fit = posterior.fits[did]
        grid_w = np.exp(fit.log_post_grid)
        grid_w /= np.sum(grid_w)
        g_len_d = len(grid_w)

        # 基线（不加新动作）
        u_wait, _ = compute_card_channels_batch(card, patient, fit.grid, t_grid_h)
        b_wait, r_wait = _organ_burden_and_redline(u_wait, idx_now, idx_48h)
        shk_now_vec = compute_hypoperfusion_shock(u_wait[:, :, idx_now : idx_now + 1])[:, 0]
        alv_now_vec = u_wait[:, 4, idx_now]
        particle_shock_now_by_d[did] = shk_now_vec
        particle_alv_now_by_d[did] = alv_now_vec
        card_exp_shock_now[d_idx] = float(np.sum(grid_w * shk_now_vec))
        card_exp_alv_now[d_idx] = float(np.sum(grid_w * alv_now_vec))

        ew_burden_wait = float(np.sum(grid_w * b_wait))
        ew_red_wait = float(np.sum(grid_w * r_wait))
        uncontrolled_phys = ew_burden_wait + REDLINE_PENALTY_WEIGHT * ew_red_wait
        loss_uncontrolled_by_d[d_idx] = uncontrolled_phys
        best_abx_phys = uncontrolled_phys
        part_b_d = np.zeros((g_len_d, n_s), dtype=np.float64)
        part_r_d = np.zeros((g_len_d, n_s), dtype=np.float64)

        if need_map_channels:
            m_idx = fit.map_index
            u_wait_map[did] = u_wait[m_idx : m_idx + 1]

        is_bact_card = bool(getattr(card, "pathogen_distribution", None))
        has_active_effective_abx = any(
            act.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS
            and float(fit.action_efficacy_post.get(act.action_id, 0.80)) >= 0.40
            for act in patient.actions
        )
        has_failed_24h_abx = any(
            act.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS
            and (now_h - act.t_h) >= 20.0
            and float(fit.action_efficacy_post.get(act.action_id, 1.0)) < 0.25
            for act in patient.actions
        )
        card_has_drainage = any(
            aid in V6_ACTIONS and V6_ACTIONS[aid].is_invasive and eff.residual_drive < 0.50
            for aid, eff in card.action_effects.items()
        )
        already_drained = any(
            act.action_id in V6_ACTIONS and V6_ACTIONS[act.action_id].is_invasive for act in patient.actions
        )
        single_eff_cache: dict[str, tuple[float, float]] = {}
        single_eff_vec_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}

        def _eff_p_for_action(aid: str, confirmed_anat: bool = False) -> float:
            p_raw = card.action_effects[aid].p_effective
            if aid == "start_corticosteroids" and not confirmed_anat:
                return p_raw * _corticosteroid_etiologic_availability(card, patient, proc_target_map)
            if confirmed_anat or aid not in V6_ACTIONS or not V6_ACTIONS[aid].is_invasive:
                return p_raw
            eta = _procedure_anatomical_availability(
                aid,
                card,
                patient,
                proc_target_map,
                all_cards=cards,
                fit_gain_vs_healthy=getattr(fit, "item_gain_vs_healthy", None),
                has_failed_24h_abx=has_failed_24h_abx,
            )
            return p_raw * eta

        for s_idx, strat in enumerate(strategies):
            if not strat.action_ids:
                burden_mat[d_idx, s_idx] = ew_burden_wait
                redline_mat[d_idx, s_idx] = ew_red_wait
                burden_confirmed_mat[d_idx, s_idx] = ew_burden_wait
                redline_confirmed_mat[d_idx, s_idx] = ew_red_wait
                part_b_d[:, s_idx] = b_wait
                part_r_d[:, s_idx] = r_wait
                if need_map_channels:
                    u_eff_map[(did, s_idx)] = u_wait_map[did]
                continue

            # 统计该策略中对本疾病真正有作用的动作；按各自 p_effective（及机械引流解剖靶点因果系数 η）加权生效 vs 未生效分支
            rel_aids = [aid for aid in strat.action_ids if aid in card.action_effects and card.action_effects[aid].residual_drive < 0.999]
            if not rel_aids:
                burden_mat[d_idx, s_idx] = ew_burden_wait
                redline_mat[d_idx, s_idx] = ew_red_wait
                burden_confirmed_mat[d_idx, s_idx] = ew_burden_wait
                redline_confirmed_mat[d_idx, s_idx] = ew_red_wait
                part_b_d[:, s_idx] = b_wait
                part_r_d[:, s_idx] = r_wait
                if need_map_channels:
                    u_eff_map[(did, s_idx)] = u_wait_map[did]
                continue

            events = tuple(V6ActionEvent(aid, now_h) for aid in rel_aids)
            u_eff, _ = compute_card_channels_batch(
                card, patient, fit.grid, t_grid_h, extra_actions=events, extra_actions_effective=True
            )
            b_eff, r_eff = _organ_burden_and_redline(u_eff, idx_now, idx_48h)
            b_eff_vec = b_eff.copy()
            r_eff_vec = r_eff.copy()
            ew_b_eff = float(np.sum(grid_w * b_eff))
            ew_r_eff = float(np.sum(grid_w * r_eff))

            strat_has_proc = any(V6_ACTIONS[aid].is_invasive for aid in strat.action_ids if aid in V6_ACTIONS)
            strat_has_abx = any(aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS for aid in strat.action_ids)
            if is_bact_card and strat_has_proc and (not strat_has_abx) and (not has_active_effective_abx):
                ew_b_eff = ew_b_eff + 0.42 * max(0.0, ew_burden_wait - ew_b_eff)
                ew_r_eff = ew_r_eff + 0.38 * max(0.0, ew_red_wait - ew_r_eff)
                b_eff_vec = b_eff_vec + 0.42 * np.maximum(0.0, b_wait - b_eff_vec)
                r_eff_vec = r_eff_vec + 0.38 * np.maximum(0.0, r_wait - r_eff_vec)
            elif (
                is_bact_card
                and has_failed_24h_abx
                and card_has_drainage
                and (not already_drained)
                and (not strat_has_proc)
            ):
                ew_b_eff = ew_b_eff + 0.52 * max(0.0, ew_burden_wait - ew_b_eff)
                ew_r_eff = ew_r_eff + 0.45 * max(0.0, ew_red_wait - ew_r_eff)
                b_eff_vec = b_eff_vec + 0.52 * np.maximum(0.0, b_wait - b_eff_vec)
                r_eff_vec = r_eff_vec + 0.45 * np.maximum(0.0, r_wait - r_eff_vec)

            if len(strat.action_ids) == 1:
                single_eff_cache[strat.action_ids[0]] = (ew_b_eff, ew_r_eff)
                single_eff_vec_cache[strat.action_ids[0]] = (b_eff_vec, r_eff_vec)
                if strat.action_ids[0] in SYSTEMIC_ANTIMICROBIAL_ACTIONS:
                    best_abx_phys = min(best_abx_phys, ew_b_eff + REDLINE_PENALTY_WEIGHT * ew_r_eff)

            # 抗菌薬＋感染巣ドレナージ併用の場合は独立2分岐（両方奏効 / 片方奏効 / 両方不応）を厳密評価
            if len(rel_aids) == 2 and strat_has_proc and strat_has_abx:
                a1, a2 = rel_aids[0], rel_aids[1]
                b1, r1 = single_eff_cache.get(a1, (ew_burden_wait, ew_red_wait))
                b2, r2 = single_eff_cache.get(a2, (ew_burden_wait, ew_red_wait))
                bv1, rv1 = single_eff_vec_cache.get(a1, (b_wait, r_wait))
                bv2, rv2 = single_eff_vec_cache.get(a2, (b_wait, r_wait))
                for is_conf, b_target, r_target in (
                    (False, burden_mat, redline_mat),
                    (True, burden_confirmed_mat, redline_confirmed_mat),
                ):
                    p1 = _eff_p_for_action(a1, confirmed_anat=is_conf)
                    p2 = _eff_p_for_action(a2, confirmed_anat=is_conf)
                    if not is_conf:
                        p_work_mat[d_idx, s_idx] = 1.0 - (1.0 - p1) * (1.0 - p2)
                        part_b_d[:, s_idx] = (
                            p1 * p2 * b_eff_vec
                            + p1 * (1.0 - p2) * bv1
                            + (1.0 - p1) * p2 * bv2
                            + (1.0 - p1) * (1.0 - p2) * b_wait
                        )
                        part_r_d[:, s_idx] = (
                            p1 * p2 * r_eff_vec
                            + p1 * (1.0 - p2) * rv1
                            + (1.0 - p1) * p2 * rv2
                            + (1.0 - p1) * (1.0 - p2) * r_wait
                        )
                    b_target[d_idx, s_idx] = (
                        p1 * p2 * ew_b_eff
                        + p1 * (1.0 - p2) * b1
                        + (1.0 - p1) * p2 * b2
                        + (1.0 - p1) * (1.0 - p2) * ew_burden_wait
                    )
                    r_target[d_idx, s_idx] = (
                        p1 * p2 * ew_r_eff
                        + p1 * (1.0 - p2) * r1
                        + (1.0 - p1) * p2 * r2
                        + (1.0 - p1) * (1.0 - p2) * ew_red_wait
                    )
            else:
                best_aid = rel_aids[0] if len(rel_aids) == 1 else min(rel_aids, key=lambda a: card.action_effects[a].residual_drive)
                p_work = _eff_p_for_action(best_aid, confirmed_anat=False)
                p_work_conf = _eff_p_for_action(best_aid, confirmed_anat=True)

                p_work_mat[d_idx, s_idx] = p_work
                part_b_d[:, s_idx] = p_work * b_eff_vec + (1.0 - p_work) * b_wait
                part_r_d[:, s_idx] = p_work * r_eff_vec + (1.0 - p_work) * r_wait
                burden_mat[d_idx, s_idx] = p_work * ew_b_eff + (1.0 - p_work) * ew_burden_wait
                redline_mat[d_idx, s_idx] = p_work * ew_r_eff + (1.0 - p_work) * ew_red_wait
                burden_confirmed_mat[d_idx, s_idx] = p_work_conf * ew_b_eff + (1.0 - p_work_conf) * ew_burden_wait
                redline_confirmed_mat[d_idx, s_idx] = p_work_conf * ew_r_eff + (1.0 - p_work_conf) * ew_red_wait
            if need_map_channels:
                m_idx = fit.map_index
                u_eff_map[(did, s_idx)] = u_eff[m_idx : m_idx + 1]

        part_b_by_d[did] = part_b_d
        part_r_by_d[did] = part_r_d
        min_abx_controlled_loss_by_d[d_idx] = best_abx_phys

    # 未カバー細菌感染に対する全身ステロイド単独免疫抑制リスク（有効抗菌薬未投与のまま細菌感染確率が残存している場合の敗血症増悪ハザード）
    uncov_bact_mass = 0.0
    for i, d in enumerate(active_dids):
        if bool(getattr(cards[d], "pathogen_distribution", None)):
            f_d = posterior.fits[d]
            cov_already = any(
                act.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS
                and float(f_d.action_efficacy_post.get(act.action_id, 0.80)) >= 0.40
                for act in patient.actions
            )
            if not cov_already:
                uncov_bact_mass += float(belief_w[i])

    harm_vec = np.asarray(
        [
            s.harm_cost + (0.35 * uncov_bact_mass if ("start_corticosteroids" in s.action_ids and uncov_bact_mass > 0.15) else 0.0)
            for s in strategies
        ],
        dtype=np.float64,
    )
    # 单病×单策略的完整损失矩阵（含动作自身创伤代价），供 EVOI 一步矩阵乘复用！
    card_loss_matrix = burden_mat + REDLINE_PENALTY_WEIGHT * redline_mat + harm_vec[None, :]  # (D, S)
    card_loss_confirmed = burden_confirmed_mat + REDLINE_PENALTY_WEIGHT * redline_confirmed_mat + harm_vec[None, :]
    particle_loss_by_d: dict[str, np.ndarray] = {
        did: part_b_by_d[did] + REDLINE_PENALTY_WEIGHT * part_r_by_d[did] + harm_vec[None, :]
        for did in active_dids
    }

    did_to_idx = {d: i for i, d in enumerate(active_dids)}

    # 若存在活跃的多病叠加假说（如 bacterial_pneumonia+viral_pneumonia），用真实的通道相加 u_a + u_b 计算合并生理负荷与 48h 红线
    pair_burden_mat: np.ndarray | None = None
    pair_redline_mat: np.ndarray | None = None
    norm_single_w: np.ndarray | None = None
    norm_pair_w: np.ndarray | None = None
    if coinf_pairs and single_hyp_weights is not None:
        s_vec = np.asarray([single_hyp_weights.get(d, 0.0) for d in active_dids], dtype=np.float64)
        p_vec = np.asarray([pw for _, _, pw in coinf_pairs], dtype=np.float64)
        tot_hyp = float(np.sum(s_vec) + np.sum(p_vec))
        if tot_hyp > 1e-9:
            norm_single_w = s_vec / tot_hyp
            norm_pair_w = p_vec / tot_hyp
            n_p = len(coinf_pairs)
            pair_burden_mat = np.zeros((n_p, n_s), dtype=np.float64)
            pair_redline_mat = np.zeros((n_p, n_s), dtype=np.float64)
            for p_idx, (da, db, _) in enumerate(coinf_pairs):
                ia, ib = did_to_idx[da], did_to_idx[db]
                uw_a, uw_b = u_wait_map[da], u_wait_map[db]
                for s_idx in range(n_s):
                    pa, pb = float(p_work_mat[ia, s_idx]), float(p_work_mat[ib, s_idx])
                    ue_a, ue_b = u_eff_map[(da, s_idx)], u_eff_map[(db, s_idx)]
                    u_4 = np.clip(
                        np.concatenate(
                            (ue_a + ue_b, ue_a + uw_b, uw_a + ue_b, uw_a + uw_b),
                            axis=0,
                        ),
                        0.0,
                        3.0,
                    )
                    b_4, r_4 = _organ_burden_and_redline(u_4, idx_now, idx_48h)
                    branch_probs = np.asarray(
                        (pa * pb, pa * (1.0 - pb), (1.0 - pa) * pb, (1.0 - pa) * (1.0 - pb)),
                        dtype=np.float64,
                    )
                    pair_burden_mat[p_idx, s_idx] = float(np.sum(branch_probs * b_4))
                    pair_redline_mat[p_idx, s_idx] = float(np.sum(branch_probs * r_4))

    evals: list[ActionEvaluation] = []
    for s_idx, strat in enumerate(strategies):
        if pair_burden_mat is not None and pair_redline_mat is not None and norm_single_w is not None and norm_pair_w is not None:
            exp_b = float(np.sum(norm_single_w * burden_mat[:, s_idx]) + np.sum(norm_pair_w * pair_burden_mat[:, s_idx]))
            exp_r = float(np.sum(norm_single_w * redline_mat[:, s_idx]) + np.sum(norm_pair_w * pair_redline_mat[:, s_idx]))
            tot_l = exp_b + REDLINE_PENALTY_WEIGHT * exp_r + strat.harm_cost
        else:
            exp_b = float(np.sum(belief_w * burden_mat[:, s_idx]))
            exp_r = float(np.sum(belief_w * redline_mat[:, s_idx]))
            tot_l = float(np.sum(belief_w * card_loss_matrix[:, s_idx]))
        by_d = {d: round(float(card_loss_matrix[i, s_idx]), 3) for i, d in enumerate(active_dids)}
        if pair_burden_mat is not None and pair_redline_mat is not None:
            for p_idx, (da, db, _) in enumerate(coinf_pairs):
                pl = float(pair_burden_mat[p_idx, s_idx] + REDLINE_PENALTY_WEIGHT * pair_redline_mat[p_idx, s_idx] + strat.harm_cost)
                by_d[f"{da}+{db}"] = round(pl, 3)
        evals.append(
            ActionEvaluation(
                strategy_id=strat.strategy_id,
                label_ja=strat.label_ja,
                label_en=strat.label_en,
                total_loss_72h=round(tot_l, 4),
                expected_organ_burden_72h=round(exp_b, 4),
                p_redline_danger_48h=round(exp_r, 4),
                harm_cost=strat.harm_cost,
                loss_by_disease=by_d,
            )
        )

    wait_loss = evals[0].total_loss_72h
    ranked = tuple(sorted(evals, key=lambda e: e.total_loss_72h))
    best_eval = ranked[0]
    best_strat = next(s for s in strategies if s.strategy_id == best_eval.strategy_id)
    best_s_idx = next(i for i, s in enumerate(strategies) if s.strategy_id == best_eval.strategy_id)
    gain_vs_wait = round(wait_loss - best_eval.total_loss_72h, 4)

    latest_obs_now, obs_cats_now = _collect_latest_obs_map(patient, now_h)
    vital_sev_now = _vital_instability_severity(latest_obs_now)
    frac_unobs_vitals, frac_unobs_workup = _unobserved_triage_fractions(latest_obs_now, obs_cats_now)
    inflam_now, _ = _estimate_systemic_inflammatory_score(patient)
    prim_u_map = getattr(posterior, "primary_Plus_coinfection_belief", None) or posterior.full_belief_with_unknown
    p_unk_eff = 0.0 if is_manual_override else min(max(float(prim_u_map.get("__unknown__", 0.0)), 0.0), 0.85)
    exp_shock_now = float(np.sum(belief_w * card_exp_shock_now))
    exp_alv_now = float(np.sum(belief_w * card_exp_alv_now))
    hourly_delay_hazard = float(
        1.85 * vital_sev_now
        + 2.40 * exp_shock_now
        + 0.70 * max(0.0, exp_alv_now - 0.35)
        + 0.60 * inflam_now
        + 0.22 * evals[0].p_redline_danger_48h * (1.0 - p_unk_eff)
    )

    if posterior.verdict == "expand_list":
        _, cx_evoi = _evaluate_two_stage_culture_pomdp(
            cards,
            patient,
            posterior,
            None,
            active_dids,
            belief_w,
            loss_uncontrolled_by_d,
            min_abx_controlled_loss_by_d,
            np.zeros(n_d, dtype=np.float64),
            coinf_pairs=coinf_pairs,
            single_hyp_weights=single_hyp_weights,
        )
        return PokerDecisionReport(
            status="abstain_expand_list",
            recommended_strategy=None,
            ranked_strategies=ranked,
            expected_gain_vs_wait=gain_vs_wait,
            rationale_cn="当前名单内疾病均不能合理解释全部异常所见（expand_list），拒绝按名单内假设拍板特异性治疗，请先扩展鉴别名单。",
            card_loss_matrix=card_loss_matrix,
            active_disease_ids=active_dids,
            active_belief_weights=belief_w,
            pre_action_specimens=(),
            culture_evoi_48h=cx_evoi,
            clinical_sequence_ja_en=_format_clinical_sequence_ja_en("abstain_expand_list", None, ()),
            card_loss_matrix_confirmed_anat=card_loss_confirmed,
            procedure_anatomical_targets=proc_target_map,
            particle_loss_by_disease=particle_loss_by_d,
            particle_shock_now_by_disease=particle_shock_now_by_d,
            particle_alv_now_by_disease=particle_alv_now_by_d,
            hourly_delay_hazard=hourly_delay_hazard,
            manual_belief_override=is_manual_override,
        )

    if best_strat.strategy_id == "wait_and_observe" or gain_vs_wait <= 0.03:
        wait_strat = strategies[0]
        pre_specs, cx_evoi = _evaluate_two_stage_culture_pomdp(
            cards,
            patient,
            posterior,
            wait_strat,
            active_dids,
            belief_w,
            loss_uncontrolled_by_d,
            min_abx_controlled_loss_by_d,
            p_work_mat[:, 0],
            coinf_pairs=coinf_pairs,
            single_hyp_weights=single_hyp_weights,
        )
        return PokerDecisionReport(
            status="watchful_waiting",
            recommended_strategy=wait_strat,
            ranked_strategies=ranked,
            expected_gain_vs_wait=0.0,
            rationale_cn="整手底牌推演 72 小时：任何新增干预的预期获益均不足以抵消其创伤/副作用代价，建议严密观察或先做高价值检查。",
            card_loss_matrix=card_loss_matrix,
            active_disease_ids=active_dids,
            active_belief_weights=belief_w,
            pre_action_specimens=pre_specs,
            culture_evoi_48h=cx_evoi,
            clinical_sequence_ja_en=_format_clinical_sequence_ja_en("watchful_waiting", wait_strat, pre_specs),
            card_loss_matrix_confirmed_anat=card_loss_confirmed,
            procedure_anatomical_targets=proc_target_map,
            particle_loss_by_disease=particle_loss_by_d,
            particle_shock_now_by_disease=particle_shock_now_by_d,
            particle_alv_now_by_disease=particle_alv_now_by_d,
            hourly_delay_hazard=hourly_delay_hazard,
            manual_belief_override=is_manual_override,
        )

    # 連続時間 POMDP 最適停止問題 Defer(Δτ, X_fast) vs ActNow(best_strat)：
    # 診断未確定 (verdict == "split") かつ被疑薬中止 (stop_suspected_drug 単独) 以外の全身薬物/侵襲介入を開始する前に、
    # 完全情報期待価値 (Bayesian Decision EVPI) と短時間待機生理ハザード (ΔL_delay = h * Δτ + c) を比較する：
    # - Stage-A (Δτ ≈ 0.05h = 3分): ドアトリアージで主要バイタルおよび検査・画像ワークアップがともに未取得
    # - Stage-B (Δτ ≈ 0.55h * frac_unobs_workup): バイタル安定かつ全身炎症赤線未確認で迅速血液・尿・画像精査待ち
    if (
        not is_manual_override
        and posterior.verdict == "split"
        and best_strat.action_ids != ("stop_suspected_drug",)
    ):
        is_door_triage_stage = (frac_unobs_vitals >= 0.50) and (frac_unobs_workup >= 0.90)
        is_stable_workup_stage = (
            (not is_door_triage_stage)
            and (frac_unobs_workup >= 0.55)
            and (vital_sev_now < 0.35)
            and (inflam_now < 0.45)
        )
        if is_door_triage_stage:
            tau_defer_h = 0.05
            c_defer = 0.004
        elif is_stable_workup_stage:
            tau_defer_h = 0.55 * frac_unobs_workup
            c_defer = 0.015 * frac_unobs_workup
        else:
            tau_defer_h = 0.0
            c_defer = 0.0

        if tau_defer_h > 1e-4:
            # カード損失行列 card_loss_matrix (未確認) vs card_loss_confirmed (解剖確認後) から決定理論的 EVPI を厳密算出
            in_deck_regret = np.maximum(0.0, card_loss_matrix[:, best_s_idx] - np.min(card_loss_confirmed, axis=1))
            evpi_in_deck = (1.0 - p_unk_eff) * float(np.sum(belief_w * in_deck_regret))
            sepsis_drive_now = min(1.0, max(inflam_now, 0.75 * min(vital_sev_now, 1.35)))
            p_unk_non_bact = p_unk_eff * max(0.15, 1.0 - 0.65 * sepsis_drive_now)
            evpi_open = p_unk_non_bact * float(best_strat.harm_cost)
            evpi_total = evpi_in_deck + evpi_open

            if is_door_triage_stage:
                capturable_frac = 0.80 * frac_unobs_vitals
            else:
                capturable_frac = 0.65 * frac_unobs_workup * max(0.0, 1.0 - 0.85 * sepsis_drive_now)

            expected_workup_saving = capturable_frac * evpi_total
            delay_loss = hourly_delay_hazard * tau_defer_h + c_defer
            net_defer_adv = expected_workup_saving - delay_loss

            if net_defer_adv > 0.015:
                wait_strat = strategies[0]
                if is_door_triage_stage:
                    defer_seq = (
                        "経験的抗菌薬投与を一時保留（Δτ≈3分）：まずベッドサイドバイタルサイン"
                        "（収縮期血圧 / Systolic BP、経皮的酸素飽和度 / SpO2、呼吸数 / Respiratory rate、"
                        "心拍数 / Heart rate、意識レベル / GCS）および身体診察を即時測定し再評価 "
                        "(Defer empiric antimicrobials ~3 min: measure bedside vitals & focused exam first)"
                    )
                else:
                    defer_seq = (
                        "バイタルサイン安定につき経験的抗菌薬投与を一時保留（Δτ≈30分）：迅速初期精査"
                        "（血算 / CBC、CRP、尿定性・尿沈渣 / Urinalysis、胸部・腹部画像 / Bedside imaging 等）"
                        "を確認後に治療決定 (Vitals stable — defer empiric antimicrobials ~30 min pending rapid diagnostic workup)"
                    )
                return PokerDecisionReport(
                    status="defer_for_rapid_workup",
                    recommended_strategy=wait_strat,
                    ranked_strategies=ranked,
                    expected_gain_vs_wait=0.0,
                    rationale_cn=(
                        f"双钟 POMDP 最优停顿（Defer Δτ={tau_defer_h * 60.0:.0f}min）："
                        f"迅速分诊/精查预期决策信息收益 EVPI_capturable（{expected_workup_saving:.3f}）"
                        f"大于短时等待生理延迟代价（{delay_loss:.3f}），暂缓盲目经验性给药，先完成床旁快速评估。"
                    ),
                    card_loss_matrix=card_loss_matrix,
                    active_disease_ids=active_dids,
                    active_belief_weights=belief_w,
                    pre_action_specimens=(),
                    culture_evoi_48h={},
                    clinical_sequence_ja_en=defer_seq,
                    card_loss_matrix_confirmed_anat=card_loss_confirmed,
                    procedure_anatomical_targets=proc_target_map,
                    particle_loss_by_disease=particle_loss_by_d,
                    particle_shock_now_by_disease=particle_shock_now_by_d,
                    particle_alv_now_by_disease=particle_alv_now_by_d,
                    defer_horizon_h=round(tau_defer_h, 4),
                    defer_net_advantage=round(net_defer_adv, 4),
                    hourly_delay_hazard=hourly_delay_hazard,
                    manual_belief_override=is_manual_override,
                )

    # 細菌感染症かつ抗菌薬（または細菌感染巣ドレナージ）が推奨される場合、具名抗菌薬レジメンと 48h De-escalation プレビューを導出
    bact_belief_mass = sum(
        float(belief_w[i]) for i, d in enumerate(active_dids) if getattr(cards[d], "pathogen_distribution", None)
    )
    wants_antimicrobial_regimen = (
        bact_belief_mass >= 0.20
        and (
            any(aid in SYSTEMIC_ANTIMICROBIAL_ACTIONS for aid in best_strat.action_ids)
            or any(aid in SOURCE_CONTROL_PROCEDURES for aid in best_strat.action_ids)
        )
    )
    ranked_regs: tuple[RegimenEvaluation, ...] = ()
    rec_reg: RegimenEvaluation | None = None
    deesc_prev: RegimenEvaluation | None = None
    if wants_antimicrobial_regimen:
        strat_procs = tuple(aid for aid in best_strat.action_ids if aid in SOURCE_CONTROL_PROCEDURES)
        ranked_regs = evaluate_antimicrobial_regimens_poker(
            cards,
            patient,
            posterior,
            dt_h=dt_h,
            include_procedures=bool(strat_procs),
            allowed_procedures=strat_procs,
        )
        if ranked_regs:
            # best_strat の薬理クラス構造（単系統 vs 定型＋非定型2系統）およびドレナージ併用に整合する具名分子レジメンを最優先で具現化
            strat_specific_abx = frozenset(
                aid
                for aid in best_strat.action_ids
                if aid in ("start_betalactam_antibiotics", "start_atypical_coverage")
            )
            if strat_specific_abx == frozenset(("start_betalactam_antibiotics", "start_atypical_coverage")):
                matching = [
                    r
                    for r in ranked_regs
                    if r.companion_action_ids == strat_procs
                    and r.parent_strategy_id == "start_betalactam_antibiotics+start_atypical_coverage"
                ]
            elif strat_specific_abx == frozenset(("start_atypical_coverage",)):
                matching = [
                    r
                    for r in ranked_regs
                    if r.companion_action_ids == strat_procs
                    and r.parent_strategy_id == "start_atypical_coverage"
                    and len(r.agent_ids) == 1
                ]
            elif strat_specific_abx == frozenset(("start_betalactam_antibiotics",)):
                matching = [
                    r
                    for r in ranked_regs
                    if r.companion_action_ids == strat_procs
                    and len(r.agent_ids) == 1
                    and ANTIMICROBIAL_AGENTS[r.agent_ids[0]].parent_action_id == "start_betalactam_antibiotics"
                ]
            else:
                matching = [
                    r
                    for r in ranked_regs
                    if r.companion_action_ids == strat_procs and len(r.agent_ids) == 1
                ]
            if not matching and strat_procs:
                matching = [r for r in ranked_regs if r.companion_action_ids == strat_procs]
            rec_reg = matching[0] if matching else ranked_regs[0]
            deesc_prev = recommend_culture_guided_regimen(
                cards, patient, posterior, pan_susceptible_isolated=True, dt_h=dt_h
            )

    reg_has_abx = bool(rec_reg is not None and rec_reg.agent_ids)
    reg_abx_harm = (
        sum(ANTIMICROBIAL_AGENTS[ag].stewardship_harm for ag in rec_reg.agent_ids if ag in ANTIMICROBIAL_AGENTS)
        if rec_reg is not None
        else 0.0
    )

    pre_specs, cx_evoi = _evaluate_two_stage_culture_pomdp(
        cards,
        patient,
        posterior,
        best_strat,
        active_dids,
        belief_w,
        loss_uncontrolled_by_d,
        min_abx_controlled_loss_by_d,
        p_work_mat[:, best_s_idx],
        coinf_pairs=coinf_pairs,
        single_hyp_weights=single_hyp_weights,
        extra_regimen_has_abx=reg_has_abx,
        extra_regimen_abx_harm=reg_abx_harm,
    )
    seq_str = _format_clinical_sequence_ja_en("recommend_action", best_strat, pre_specs, recommended_regimen=rec_reg)
    reg_note = (
        f"；具名抗菌薬創発：{rec_reg.label_ja} / {rec_reg.label_en}（想定菌カバー率 {rec_reg.expected_microbial_coverage:.1%}）"
        if rec_reg is not None
        else ""
    )
    cx_note = (
        f"；2段階(0h->48h)活菌殺菌モデルにより給薬前検体採取を先行（{seq_str}）"
        if pre_specs
        else ""
    )
    return PokerDecisionReport(
        status="recommend_action",
        recommended_strategy=best_strat,
        ranked_strategies=ranked,
        expected_gain_vs_wait=gain_vs_wait,
        rationale_cn=(
            f"整手底牌 72h 推演最优出牌：{best_strat.label_ja} / {best_strat.label_en}"
            f"（48h 危重红线风险 {evals[0].p_redline_danger_48h:.0%} -> {best_eval.p_redline_danger_48h:.0%}，"
            f"扣除动作代价后净期望损失下降 {gain_vs_wait:.2f}）{reg_note}{cx_note}。"
        ),
        card_loss_matrix=card_loss_matrix,
        active_disease_ids=active_dids,
        active_belief_weights=belief_w,
        pre_action_specimens=pre_specs,
        culture_evoi_48h=cx_evoi,
        clinical_sequence_ja_en=seq_str,
        recommended_regimen=rec_reg,
        ranked_regimens=ranked_regs,
        deescalation_preview_48h=deesc_prev,
        card_loss_matrix_confirmed_anat=card_loss_confirmed,
        procedure_anatomical_targets=proc_target_map,
        particle_loss_by_disease=particle_loss_by_d,
        particle_shock_now_by_disease=particle_shock_now_by_d,
        particle_alv_now_by_disease=particle_alv_now_by_d,
        hourly_delay_hazard=hourly_delay_hazard,
        manual_belief_override=is_manual_override,
    )


def _shannon_entropy(w: np.ndarray) -> float:
    p = w[w > 1e-12]
    return float(-np.sum(p * np.log(p)))


def rank_next_tests_poker(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    decision: PokerDecisionReport,
    vocab: Vocab | None = None,
    top_k: int = 8,
    *,
    _history_only: bool = False,
) -> list[TestEVOI]:
    """按打牌 AI 的【1步出牌改变价值 + 2步精查路由 Bellman EVOI】统一排序下一项检查与口頭問診（問診 / Anamnesis），并同时报告传统香农熵减作对比。"""
    if vocab is None:
        vocab = load_v6_vocab()
    active_dids = decision.active_disease_ids
    b = decision.active_belief_weights  # (D,)
    loss_mat = decision.card_loss_matrix  # (D, S)
    n_d, n_s = loss_mat.shape

    if n_s == 0 or n_d == 0:
        return []

    # 找回原始策略顺序以对应 loss_mat 的列索引
    strategies = _build_candidate_strategies(cards, patient, posterior=posterior)
    loss_mat_conf = (
        decision.card_loss_matrix_confirmed_anat
        if decision.card_loss_matrix_confirmed_anat is not None
        else loss_mat
    )
    proc_target_map = decision.procedure_anatomical_targets or _derive_procedure_anatomical_targets(cards, vocab)
    strat_idx_by_id = {s.strategy_id: idx for idx, s in enumerate(strategies)}

    cur_expected_losses = b @ loss_mat  # (S,)
    cur_best_s = int(np.argmin(cur_expected_losses))
    cur_min_loss = float(cur_expected_losses[cur_best_s])
    ent_now = _shannon_entropy(b)

    now_h = patient.current_time_h()
    already_observed_binary = {
        o.item_id
        for o in patient.observations
        if o.t_h <= now_h + 1e-9 and o.item_id in vocab.items and vocab.items[o.item_id].kind == "binary" and o.value is not None
    }
    recently_observed_cont = {
        o.item_id
        for o in patient.observations
        if o.item_id in vocab.items
        and vocab.items[o.item_id].kind == "continuous"
        and abs(o.t_h - now_h) <= 6.0
    }

    # 若单一叶假说尚未获迅速病原学确认而占优 (>= 0.90)，在二值病原/局灶检查评估中保留同父组兄弟亚型的症候群重叠先验容量，
    # 使能翻转窄谱单药 vs 双覆盖的病因学确认检查（如 レジオネラ尿中抗原 / legionella_urinary_antigen）从纯贝叶斯期望损失中自然涌现正 EVOI。
    has_rapid_confirm = any(
        o.item_id in vocab.items
        and vocab.items[o.item_id].category == "microbiology_rapid"
        and (o.value or 0.0) >= 0.5
        for o in patient.observations
    )
    eval_dids = list(active_dids)
    eval_b = b.copy()
    eval_loss_mat = loss_mat
    eval_loss_conf = loss_mat_conf
    if not has_rapid_confirm and float(np.max(b)) >= 0.90:
        top_active_d = active_dids[int(np.argmax(b))]
        top_pg = cards[top_active_d].parent_group
        siblings = [d for d in sorted(cards.keys()) if cards[d].parent_group == top_pg and d not in eval_dids]
        if siblings:
            # 为被剪枝的同父组兄弟卡构造轻量级策略损失近似（基于其 action_effects 残余驱动下降比例缩放）
            sib_rows: list[np.ndarray] = []
            ref_wait = float(loss_mat[int(np.argmax(b)), 0])
            for sd in siblings:
                sc = cards[sd]
                row = np.empty(n_s, dtype=np.float64)
                for s_i, st in enumerate(strategies):
                    if not st.action_ids:
                        row[s_i] = ref_wait
                        continue
                    rel = [sc.action_effects[a] for a in st.action_ids if a in sc.action_effects and sc.action_effects[a].residual_drive < 0.999]
                    if not rel:
                        row[s_i] = ref_wait + st.harm_cost
                    else:
                        best_e = min(rel, key=lambda e: e.residual_drive)
                        relieved_frac = best_e.p_effective * (1.0 - best_e.residual_drive)
                        row[s_i] = ref_wait * (1.0 - 0.82 * relieved_frac) + st.harm_cost
                sib_rows.append(row)
            eval_dids.extend(siblings)
            sib_w = np.full(len(siblings), 0.045, dtype=np.float64)
            eval_b = np.concatenate([b * (1.0 - float(np.sum(sib_w))), sib_w])
            eval_b /= np.sum(eval_b)
            sib_mat = np.stack(sib_rows, axis=0)
            eval_loss_mat = np.concatenate([loss_mat, sib_mat], axis=0)
            eval_loss_conf = np.concatenate([loss_mat_conf, sib_mat], axis=0)

    n_eval_d = len(eval_dids)
    ent_eval_now = _shannon_entropy(eval_b)
    cur_eval_losses = eval_b @ eval_loss_mat
    cur_eval_best_s = int(np.argmin(cur_eval_losses))
    cur_eval_min_loss = float(cur_eval_losses[cur_eval_best_s])

    # 计算当前患者后验推断的 6 条上游生理通道期望活性（供全牌堆 + open_world 通道匹配病原检验评估，零 has_liver_injury 硬编码）
    assay_target_channels = load_assay_target_channels()
    bar_u: dict[str, float] = {ch: 0.0 for ch in CHANNELS}
    for d_i, did in enumerate(active_dids):
        c_box = cards[did].mechanism_box
        if c_box is not None:
            mx = c_box.max_channel_drives()
            for ch, val in mx.items():
                bar_u[ch] = bar_u.get(ch, 0.0) + float(b[d_i]) * float(val)

    # 只推荐真正可即时开单/可查体的客观检查（影像、尿定性・尿沈渣、迅速抗原/PCR、髄液、身体診察所見）
    ORDERABLE_BINARY_CATS = {
        "microbiology_rapid",
        "microbiology_presentation",
        "urinalysis",
        "imaging",
        "csf",
        "other_fluid",
        "neuro",
        "physical",
        "physical_exam",
        "sign",
        "immunology",
    }
    candidate_binaries: set[str] = set()
    for d in eval_dids:
        for item_id in cards[d].focal_readouts:
            if (
                item_id not in already_observed_binary
                and item_id not in DELAYED_CULTURE_ITEM_IDS
                and vocab.items[item_id].kind == "binary"
                and vocab.items[item_id].category in ORDERABLE_BINARY_CATS
            ):
                candidate_binaries.add(item_id)

    for item_id, it in vocab.items.items():
        if it.category == "microbiology_rapid" and item_id not in already_observed_binary:
            candidate_binaries.add(item_id)

    results: list[TestEVOI] = []
    prim_u_for_test = getattr(posterior, "primary_Plus_coinfection_belief", None) or posterior.full_belief_with_unknown
    p_unk_now = (
        0.0
        if decision.manual_belief_override
        else max(float(prim_u_for_test.get("__unknown__", 0.05)), 0.03)
    )
    is_deferring = decision.status == "defer_for_rapid_workup"
    latest_obs_t, obs_cats_t = _collect_latest_obs_map(patient, now_h)
    vital_sev_t = _vital_instability_severity(latest_obs_t)
    frac_unobs_vitals_t, frac_unobs_workup_t = _unobserved_triage_fractions(latest_obs_t, obs_cats_t)
    inflam_t, _ = _estimate_systemic_inflammatory_score(patient)
    # 未測定の潜在ショック/低酸素粒子に対する検査結果待ち機会損失レート（バイタル測定後は frac_unobs_vitals_t = 0 で自動消滅）
    eff_wait_hazard = decision.hourly_delay_hazard + (0.20 * frac_unobs_vitals_t if is_deferring else 0.0)

    def _loss_mat_when_proc_ruled_out(base_mat: np.ndarray, ruled_out_procs: set[str]) -> np.ndarray:
        """当解剖影像检验回报阴性（= 0）排除了对应机械梗阻/病灶时，任何包含该侵入操作的策略其机械解除收益归零（但仍付创伤 harm_cost）。"""
        adj = base_mat.copy()
        for s_i, st in enumerate(strategies):
            if not any(p in ruled_out_procs for p in st.action_ids):
                continue
            rem_aids = tuple(a for a in st.action_ids if a not in ruled_out_procs)
            if not rem_aids:
                adj[:, s_i] = base_mat[:, 0] + st.harm_cost
            elif len(rem_aids) == 1 and rem_aids[0] in strat_idx_by_id:
                rem_idx = strat_idx_by_id[rem_aids[0]]
                extra_harm = st.harm_cost - strategies[rem_idx].harm_cost
                adj[:, s_i] = base_mat[:, rem_idx] + extra_harm
        return adj

    # 1. 局灶查体 / 影像 / 迅速抗原・PCR 等二值检查（全牌堆 + open_world 统一贝叶斯期望损失下降 + モダリティTAT・コスト控除）
    # 同时收集客観的局在精査（imaging / urinalysis / microbiology_rapid）の事前計算行列，供 2段階 Workup-Routing Bellman EVOI (< 0.2ms) 复用
    obj_workup_specs: list[tuple[str, np.ndarray, float, np.ndarray, np.ndarray, float]] = []
    ow_assay_specs: list[tuple[str, np.ndarray, np.ndarray, float]] = []
    eval_ch_by_d: dict[str, np.ndarray] = {}
    for ch in CHANNELS:
        eval_ch_by_d[ch] = np.asarray(
            [
                float(cards[d].mechanism_box.max_channel_drives().get(ch, 0.0))
                if cards[d].mechanism_box is not None
                else 0.0
                for d in eval_dids
            ],
            dtype=np.float64,
        )
    step2_defer_h = max(decision.defer_horizon_h, 0.30)

    for item_id in sorted(candidate_binaries):
        it = vocab.items[item_id]
        tau_it, c_it = get_modality_tat_and_cost(it)
        p0 = min(max(float(it.healthy_prevalence or 0.01), 0.003), 0.50)
        max_all_cards_p = max(
            (
                float(c.focal_readouts[item_id].p_present)
                for c in cards.values()
                if item_id in c.focal_readouts and c.focal_readouts[item_id].p_present is not None
            ),
            default=p0,
        )

        p_pos_given_d = np.empty(n_eval_d, dtype=np.float64)
        for i, d in enumerate(eval_dids):
            fr = cards[d].focal_readouts.get(item_id)
            p_raw = float(fr.p_present) if (fr is not None and fr.p_present is not None) else p0
            p_pos_given_d[i] = 0.96 * p_raw + 0.04 * min(max(p0, 0.18), 0.50)

        span_in_eval = float(np.max(p_pos_given_d) - np.min(p_pos_given_d)) if n_eval_d > 1 else 0.0

        # 全牌堆外病原学检验（全 10 张卡均未声称该病原，由 orderable_assays.json 的 target_channels 与当前患者激活生理通道纯贝叶斯耦合）
        if max_all_cards_p < 0.05 and item_id in assay_target_channels:
            t_chs = assay_target_channels[item_id]
            if it.category in ("imaging", "urinalysis", "microbiology_rapid") and t_chs:
                ch_mat_ow = np.stack([eval_ch_by_d[ch] for ch in t_chs], axis=0)  # (C_t, D_eval)
                s2_cost_ow = (
                    decision.hourly_delay_hazard * max(0.0, tau_it - step2_defer_h) + c_it
                    if is_deferring
                    else eff_wait_hazard * tau_it + c_it
                )
                ow_assay_specs.append((item_id, ch_mat_ow, p_pos_given_d, s2_cost_ow))
            if _history_only:
                continue
            ch_drive = max((bar_u.get(ch, 0.0) for ch in t_chs), default=0.0)
            if ch_drive < 0.35:
                continue
            w_out = min(max(p_unk_now, 0.18 * min(ch_drive / 0.85, 1.15)), 0.55)
            p_pos_unk = min(0.86 * min(ch_drive / 0.80, 1.0), 0.88)
            p_pos = w_out * p_pos_unk + (1.0 - w_out) * float(np.sum(eval_b * p_pos_given_d))
            p_flip = p_pos if (cur_best_s != 0 and not is_deferring) else (0.5 * p_pos if is_deferring else 0.0)
            misdirected_tx_loss = max(float(eval_loss_mat[:, 0].mean() - cur_eval_min_loss), 0.18) * 0.38
            evoi_gross = p_flip * misdirected_tx_loss
            extra_tau_ow = max(0.0, tau_it - decision.defer_horizon_h) if is_deferring else tau_it
            evoi = round(max(0.0, evoi_gross - eff_wait_hazard * extra_tau_ow - c_it) if evoi_gross > 1e-6 else 0.0, 4)
            ig = round(w_out * 0.45, 4)
            results.append(
                TestEVOI(
                    item_id=item_id,
                    name_ja=it.name_ja,
                    name_en=it.name_en,
                    evoi=evoi,
                    p_action_flip=round(p_flip, 4),
                    info_gain_nats=ig,
                    action_if_positive_or_high="abstain_expand_list",
                    action_if_negative_or_low="defer_for_rapid_workup" if is_deferring else strategies[cur_best_s].strategy_id,
                    tau_tat_h=tau_it,
                    c_acq=c_it,
                )
            )
            continue

        if span_in_eval < 0.10:
            continue

        coupled_procs = {pid for pid, tgts in proc_target_map.items() if item_id in tgts}
        if coupled_procs:
            mat_pos = eval_loss_conf
            mat_neg = _loss_mat_when_proc_ruled_out(eval_loss_mat, coupled_procs)
        else:
            mat_pos = eval_loss_mat
            mat_neg = eval_loss_mat

        if it.category in ("imaging", "urinalysis", "microbiology_rapid"):
            s2_cost = (
                decision.hourly_delay_hazard * max(0.0, tau_it - step2_defer_h) + c_it
                if is_deferring
                else eff_wait_hazard * tau_it + c_it
            )
            obj_workup_specs.append((item_id, p_pos_given_d, p0, mat_pos, mat_neg, s2_cost))

        if _history_only:
            continue

        p_pos = float(np.sum(eval_b * p_pos_given_d))
        p_neg = 1.0 - p_pos
        if p_pos <= 1e-6 or p_neg <= 1e-6:
            continue

        b_pos = (eval_b * p_pos_given_d) / p_pos
        b_neg = (eval_b * (1.0 - p_pos_given_d)) / p_neg

        losses_pos = b_pos @ mat_pos
        losses_neg = b_neg @ mat_neg
        best_s_pos = int(np.argmin(losses_pos))
        best_s_neg = int(np.argmin(losses_neg))

        ent_after = p_pos * _shannon_entropy(b_pos) + p_neg * _shannon_entropy(b_neg)
        ig = max(0.0, ent_eval_now - ent_after)

        if is_deferring:
            # Defer 最適停止中：陰性だけでは未精査患者への盲目的抗菌薬投与には転じず（defer 継続）、
            # 陽性によって臓器局在・病原体アンカーが得られた分岐（p_pos_open）でのみ標的治療を開始する価値を持つ
            p_pos_open = (1.0 - p_unk_now) * p_pos + p_unk_now * p0
            pos_act_gain = max(0.0, float(losses_pos[0] - losses_pos[best_s_pos]))
            loc_clarity = max(0.0, 1.0 - _shannon_entropy(b_pos) / max(ent_eval_now, 0.35))
            evoi_gross = p_pos_open * max(0.0, 0.42 * pos_act_gain * (0.35 + 0.65 * loc_clarity) - 0.5 * decision.defer_net_advantage)
            p_flip = p_pos_open if (evoi_gross > 1e-4 and best_s_pos != 0) else 0.0
            act_pos_str = strategies[best_s_pos].strategy_id if p_flip > 0.0 else "defer_for_rapid_workup"
            act_neg_str = "defer_for_rapid_workup"
        else:
            # 评估做该检查前当前最优策略在 (pos, neg) 真实分支下的基准损失，确保因果耦合下 EVOI >= 0 严格成立
            cur_loss_under_branches = (
                p_pos * float(losses_pos[cur_eval_best_s]) + p_neg * float(losses_neg[cur_eval_best_s])
            )
            post_expected_min_loss = p_pos * float(losses_pos[best_s_pos]) + p_neg * float(losses_neg[best_s_neg])
            evoi_gross = max(0.0, cur_loss_under_branches - post_expected_min_loss) * (1.0 - 0.5 * p_unk_now)
            p_flip = (p_pos if best_s_pos != cur_eval_best_s else 0.0) + (p_neg if best_s_neg != cur_eval_best_s else 0.0)
            act_pos_str = strategies[best_s_pos].strategy_id
            act_neg_str = strategies[best_s_neg].strategy_id

        extra_tau_it = max(0.0, tau_it - decision.defer_horizon_h) if is_deferring else tau_it
        evoi = max(0.0, evoi_gross - eff_wait_hazard * extra_tau_it - c_it) if evoi_gross > 1e-6 else 0.0
        if evoi <= 1e-6 and ig < 0.015:
            continue

        results.append(
            TestEVOI(
                item_id=item_id,
                name_ja=it.name_ja,
                name_en=it.name_en,
                evoi=round(evoi, 4),
                p_action_flip=round(p_flip, 4),
                info_gain_nats=round(ig, 4),
                action_if_positive_or_high=act_pos_str,
                action_if_negative_or_low=act_neg_str,
                tau_tat_h=tau_it,
                c_acq=c_it,
            )
        )

    # 2. ベッドサイド主要バイタルサイン・意識(GCS)・POCT・迅速連続血液/尿検査（カード内 `(onset, severity)` 粒子再重み付け EVOI + モダリティTAT・コスト）
    bp_already_obs = ("systolic_blood_pressure" in recently_observed_cont) or ("mean_arterial_pressure" in recently_observed_cont)
    key_rapid_labs = (
        "systolic_blood_pressure",
        "oxygen_saturation",
        "respiratory_rate",
        "heart_rate",
        "glasgow_coma_scale",
        "body_temperature",
        "serum_lactate",
        "urine_wbc_per_hpf",
        "serum_glucose",
        "serum_procalcitonin",
        "serum_crp",
        "white_blood_cell_count",
        "serum_alt",
        "serum_alkaline_phosphatase",
        "serum_bilirubin_total",
    )
    z_nodes_3 = np.asarray([-2.15, -1.05, 0.0, 1.05, 2.15], dtype=np.float64)
    z_weights_3 = np.asarray([0.055, 0.245, 0.400, 0.245, 0.055], dtype=np.float64)

    t_probe, _ = build_adaptive_time_grid(cards, patient, base_dt_h=DEFAULT_DT_H)
    unobs_labs = (
        ()
        if _history_only
        else tuple(
            k
            for k in key_rapid_labs
            if k not in recently_observed_cont
            and not (k == "systolic_blood_pressure" and bp_already_obs)
            and k in vocab.items
        )
    )
    if unobs_labs:
        from .fast_kernel import LatentGridSpec, simulate_card_batch

        sig_by_lab_d: dict[str, np.ndarray] = {k: np.zeros(n_d) for k in unobs_labs}
        fa_by_lab_d: dict[str, np.ndarray] = {k: np.ones(n_d) for k in unobs_labs}

        part_w_list: list[np.ndarray] = []
        part_d_list: list[np.ndarray] = []
        part_loss_list: list[np.ndarray] = []
        part_shk_list: list[np.ndarray] = []
        part_alv_list: list[np.ndarray] = []
        part_z_by_lab: dict[str, list[np.ndarray]] = {k: [] for k in unobs_labs}
        part_fa_by_lab: dict[str, list[np.ndarray]] = {k: [] for k in unobs_labs}

        for i, d in enumerate(active_dids):
            card = cards[d]
            fit = posterior.fits[d]
            gw_full = np.exp(fit.log_post_grid)
            gw_full /= np.sum(gw_full)
            g_full_len = len(gw_full)
            if len(t_probe) > 220 and g_full_len > 48:
                # 長期時系列（数ヶ月 DILI 等）でのみ重症度層化サブサンプリングを行い、各重症度階層の周辺確率質量を厳密保存しつつ高速化
                uniq_sevs = np.unique(fit.grid.severity)
                keep_indices: list[np.ndarray] = []
                keep_weights: list[np.ndarray] = []
                k_per_sev = max(6, 36 // max(len(uniq_sevs), 1))
                for sv in uniq_sevs:
                    sv_idx = np.where(np.abs(fit.grid.severity - sv) <= 1e-9)[0]
                    sv_mass = float(np.sum(gw_full[sv_idx]))
                    if sv_mass <= 1e-12:
                        continue
                    if len(sv_idx) > k_per_sev:
                        chosen = sv_idx[np.argsort(gw_full[sv_idx])[-k_per_sev:]]
                    else:
                        chosen = sv_idx
                    w_ch = gw_full[chosen]
                    w_ch = w_ch * (sv_mass / max(float(np.sum(w_ch)), 1e-15))
                    keep_indices.append(chosen)
                    keep_weights.append(w_ch)
                sub_idx = np.concatenate(keep_indices)
                gw = np.concatenate(keep_weights)
                gw /= max(float(np.sum(gw)), 1e-15)
            else:
                sub_idx = np.arange(g_full_len, dtype=np.int64)
                gw = gw_full
            g_len_i = len(sub_idx)
            act_mask_sub = (
                fit.grid.action_mask[sub_idx]
                if fit.grid.action_mask.shape[1] > 0
                else np.zeros((g_len_i, 0), dtype=bool)
            )
            sub_grid = LatentGridSpec(
                onset_h=fit.grid.onset_h[sub_idx],
                severity=fit.grid.severity[sub_idx],
                decay_or_plateau_h=fit.grid.decay_or_plateau_h[sub_idx],
                action_mask=act_mask_sub,
                relevant_actions=fit.grid.relevant_actions,
                prior_weights=gw,
            )

            part_w_list.append(float(b[i]) * gw)
            part_d_list.append(np.full(g_len_i, i, dtype=np.int64))
            p_loss_i = decision.particle_loss_by_disease.get(d)
            if p_loss_i is not None and p_loss_i.shape == (g_full_len, n_s):
                part_loss_list.append(p_loss_i[sub_idx])
            else:
                part_loss_list.append(np.repeat(loss_mat[i : i + 1, :], g_len_i, axis=0))
            shk_i = decision.particle_shock_now_by_disease.get(d)
            part_shk_list.append(shk_i[sub_idx] if (shk_i is not None and len(shk_i) == g_full_len) else np.zeros(g_len_i))
            alv_i = decision.particle_alv_now_by_disease.get(d)
            part_alv_list.append(alv_i[sub_idx] if (alv_i is not None and len(alv_i) == g_full_len) else np.zeros(g_len_i))
            shk_vec_i = part_shk_list[-1]

            trajs, _ = simulate_card_batch(card, patient, sub_grid, t_probe, vocab, only_items=unobs_labs)
            for k in unobs_labs:
                it = vocab.items[k]
                h_sig = it.healthy_sigma()
                vals_now = trajs[k][:, -1].copy()
                if k in BATHTUB_SPECS:
                    sig_by_lab_d[k][i] = max(BATHTUB_SPECS[k].spread_log_or_lin, h_sig)
                    fa_val = card.organ_bathtub_fraction_affected(k, is_vital=(it.category == "vital"))
                    fa_by_lab_d[k][i] = fa_val
                    fa_vec_i = np.full(g_len_i, fa_val, dtype=np.float64)
                else:
                    fr = card.focal_readouts.get(k)
                    if fr is not None and fr.peak_range is not None:
                        span = abs(it.transform(fr.peak_range.high) - it.transform(fr.peak_range.low))
                        sig_by_lab_d[k][i] = max(span / 3.0, 1.2 * h_sig)
                        fa_by_lab_d[k][i] = float(fr.fraction_affected)
                        fa_vec_i = np.full(g_len_i, float(fr.fraction_affected), dtype=np.float64)
                    elif k == "glasgow_coma_scale":
                        # 敗血症性・低灌流性脳症（qSOFA 意識変容）：重度低灌流粒子 (shock > 0.20) では大脳灌流低下により GCS 低下が生じ得る
                        vals_now = np.where(
                            shk_vec_i > 0.20,
                            14.5 - 3.8 * np.clip(shk_vec_i - 0.20, 0.0, 1.25),
                            vals_now,
                        )
                        sig_by_lab_d[k][i] = max(1.15, 1.5 * h_sig)
                        fa_by_lab_d[k][i] = 0.55
                        fa_vec_i = np.where(shk_vec_i > 0.20, 0.65, 0.10)
                    else:
                        sig_by_lab_d[k][i] = max(1.5 * h_sig, 0.35 if it.log_scale else h_sig)
                        fa_vec_i = np.ones(g_len_i, dtype=np.float64)

                z_vals = np.log(np.maximum(vals_now + it.log_offset, 1e-9)) if it.log_scale else vals_now
                part_z_by_lab[k].append(z_vals)
                part_fa_by_lab[k].append(fa_vec_i)

        w_part = np.concatenate(part_w_list, axis=0)
        w_part /= np.sum(w_part)
        part_d_idx = np.concatenate(part_d_list, axis=0)
        part_loss_mat = np.concatenate(part_loss_list, axis=0)  # (N_P, S)
        part_shk = np.concatenate(part_shk_list, axis=0)        # (N_P,)
        part_alv = np.concatenate(part_alv_list, axis=0)        # (N_P,)
        n_part = len(w_part)
        d_one_hot = np.zeros((n_part, n_d), dtype=np.float64)
        d_one_hot[np.arange(n_part), part_d_idx] = 1.0

        base_defer_saving = decision.defer_net_advantage + (
            decision.hourly_delay_hazard * max(decision.defer_horizon_h, 0.05) + 0.004
        )

        for k in unobs_labs:
            it = vocab.items[k]
            tau_k, c_k = get_modality_tat_and_cost(it)
            z_part = np.concatenate(part_z_by_lab[k], axis=0)   # (N_P,)
            fa_part = np.concatenate(part_fa_by_lab[k], axis=0) # (N_P,)
            sigs_d = sig_by_lab_d[k]                            # (D,)
            sig_part = sigs_d[part_d_idx]                       # (N_P,)
            ref_sig = float(np.min(sigs_d))
            if float(np.max(z_part) - np.min(z_part)) < 0.25 * ref_sig:
                continue

            y_samples = (z_part[:, None] + sig_part[:, None] * z_nodes_3[None, :]).ravel()  # (M,)
            sample_probs = (w_part[:, None] * z_weights_3[None, :]).ravel()                 # (M,)

            h_mid_z = it.healthy_mid_log()
            h_sig = max(it.healthy_sigma(), 1e-6)
            s_unk = 2.60 if it.log_scale else max(12.0 * h_sig, 1e-3)

            diff_story = (y_samples[:, None] - z_part[None, :]) / sig_part[None, :]
            pdf_story = np.exp(-0.5 * diff_story * diff_story) / sig_part[None, :]
            diff_healthy = (y_samples - h_mid_z) / h_sig
            pdf_healthy = np.exp(-0.5 * diff_healthy * diff_healthy) / h_sig
            diff_unk = (y_samples - h_mid_z) / s_unk
            pdf_unk = np.exp(-0.5 * diff_unk * diff_unk) / s_unk

            pdf_core = fa_part[None, :] * pdf_story + (1.0 - fa_part[None, :]) * pdf_healthy[:, None]
            lik = 0.95 * pdf_core + 0.05 * pdf_unk[:, None] + 1e-12

            unnorm_pw = lik * w_part[None, :]
            post_pw = unnorm_pw / np.sum(unnorm_pw, axis=-1, keepdims=True)  # (M, N_P)

            post_losses = post_pw @ part_loss_mat  # (M, S)
            post_b_d = post_pw @ d_one_hot         # (M, D)

            p_safe = np.maximum(post_b_d, 1e-12)
            ents = -np.sum(post_b_d * np.log(p_safe), axis=-1)
            ig = max(0.0, ent_now - float(np.sum(sample_probs * ents)))

            if not is_deferring:
                best_s = np.argmin(post_losses, axis=-1)
                min_losses = np.min(post_losses, axis=-1)
                exp_min_loss = float(np.sum(sample_probs * min_losses))
                evoi_gross = max(0.0, cur_min_loss - exp_min_loss) * (1.0 - 0.5 * p_unk_now)
                p_flip = float(np.sum(sample_probs * (best_s != cur_best_s)))

                idx_hi_p = int(np.argmax(z_part))
                idx_lo_p = int(np.argmin(z_part))
                y_hi = float(z_part[idx_hi_p] + 0.5 * sig_part[idx_hi_p])
                y_lo = float(z_part[idx_lo_p] - 0.5 * sig_part[idx_lo_p])

                def _best_strat_for_y(yv: float) -> str:
                    ds = (yv - z_part) / sig_part
                    ps = np.exp(-0.5 * ds * ds) / sig_part
                    ph = math.exp(-0.5 * (((yv - h_mid_z) / h_sig) ** 2)) / h_sig
                    pu = math.exp(-0.5 * (((yv - h_mid_z) / s_unk) ** 2)) / s_unk
                    lk = 0.95 * (fa_part * ps + (1.0 - fa_part) * ph) + 0.05 * pu + 1e-12
                    pw = (w_part * lk) / float(np.sum(w_part * lk))
                    return strategies[int(np.argmin(pw @ part_loss_mat))].strategy_id

                s_hi = _best_strat_for_y(y_hi)
                s_lo = _best_strat_for_y(y_lo)
            else:
                # Defer 最適停止中：粒子再重み付け + 観測されたバイタル/炎症赤線による Defer -> 即時治療転換価値を厳密評価
                raw_y = np.maximum(np.exp(y_samples) - it.log_offset, 0.0) if it.log_scale else y_samples
                delta_v = np.zeros_like(raw_y)
                delta_inf = np.zeros_like(raw_y)
                if k == "systolic_blood_pressure":
                    delta_v = np.maximum(0.0, (102.0 - raw_y) / 14.0)
                elif k == "oxygen_saturation":
                    delta_v = np.maximum(0.0, (93.0 - raw_y) / 3.5)
                elif k == "respiratory_rate":
                    delta_v = np.maximum(0.0, (raw_y - 22.0) / 5.0)
                elif k == "heart_rate":
                    delta_v = np.maximum(0.0, (raw_y - 110.0) / 18.0)
                elif k == "glasgow_coma_scale":
                    delta_v = np.maximum(0.0, (14.0 - raw_y) / 1.5)
                elif k == "serum_lactate":
                    delta_v = np.maximum(0.0, (raw_y - 2.2) / 1.2)
                elif k == "body_temperature":
                    delta_inf = 0.35 * np.clip((raw_y - 37.7) / 1.6, 0.0, 1.0)
                elif k == "serum_crp":
                    delta_inf = 0.60 * np.clip((raw_y - 15.0) / 85.0, 0.0, 1.0)
                elif k == "serum_procalcitonin":
                    delta_inf = 0.70 * np.clip((raw_y - 0.25) / 1.50, 0.0, 1.0)
                elif k == "white_blood_cell_count":
                    delta_inf = 0.50 * np.clip((raw_y - 10.5) / 6.5, 0.0, 1.0)
                elif k == "urine_wbc_per_hpf":
                    delta_inf = 0.65 * np.clip((raw_y - 10.0) / 35.0, 0.0, 1.0)

                post_shk_m = post_pw @ part_shk
                post_alv_m = post_pw @ part_alv
                inf_after = np.clip(inflam_t + delta_inf, 0.0, 1.0)
                post_h_m = (
                    1.85 * (vital_sev_t + delta_v)
                    + 2.40 * post_shk_m
                    + 0.70 * np.maximum(0.0, post_alv_m - 0.35)
                    + 0.60 * inf_after
                )
                # 異常赤線または明確な細菌性炎症アンカー判明後にさらに待機継続した場合の追加損失 vs 残存精査価値
                post_delay_m = post_h_m * 0.55 + 0.015
                rem_saving_m = base_defer_saving * np.maximum(0.10, 1.0 - 0.90 * inf_after)

                if n_s > 1:
                    intervene_losses = post_losses[:, 1:]
                    best_int_rel = np.argmin(intervene_losses, axis=-1)
                    min_int_loss = intervene_losses[np.arange(len(y_samples)), best_int_rel]
                    best_int_idx = best_int_rel + 1
                else:
                    min_int_loss = post_losses[:, 0]
                    best_int_idx = np.zeros(len(y_samples), dtype=np.int64)

                max_phys_rescue = np.maximum(0.0, post_losses[:, 0] - min_int_loss)
                urgent_vital_gain = np.maximum(0.0, post_delay_m - rem_saving_m)
                inflam_tx_unlock = np.where(
                    delta_inf >= 0.22,
                    np.maximum(0.0, 0.36 * max_phys_rescue * delta_inf - rem_saving_m),
                    0.0,
                )
                flip_gain_m = np.minimum(
                    np.maximum(urgent_vital_gain, inflam_tx_unlock),
                    np.maximum(max_phys_rescue, 0.25),
                )
                evoi_gross = float(np.sum(sample_probs * flip_gain_m))
                flipped_mask = flip_gain_m > 1e-4
                p_flip = float(np.sum(sample_probs * flipped_mask))

                if np.any(flipped_mask):
                    rep_int_s = strategies[int(best_int_idx[int(np.argmax(flip_gain_m))])].strategy_id
                else:
                    rep_int_s = "defer_for_rapid_workup"
                if k in ("systolic_blood_pressure", "oxygen_saturation", "glasgow_coma_scale"):
                    s_hi = "defer_for_rapid_workup"
                    s_lo = rep_int_s
                else:
                    s_hi = rep_int_s
                    s_lo = "defer_for_rapid_workup"

            extra_tau_k = max(0.0, tau_k - decision.defer_horizon_h) if is_deferring else tau_k
            evoi = max(0.0, evoi_gross - eff_wait_hazard * extra_tau_k - c_k) if evoi_gross > 1e-6 else 0.0
            if evoi <= 1e-6 and ig < 0.015:
                continue

            results.append(
                TestEVOI(
                    item_id=k,
                    name_ja=it.name_ja,
                    name_en=it.name_en,
                    evoi=round(evoi, 4),
                    p_action_flip=round(p_flip, 4),
                    info_gain_nats=round(ig, 4),
                    action_if_positive_or_high=s_hi,
                    action_if_negative_or_low=s_lo,
                    tau_tat_h=tau_k,
                    c_acq=c_k,
                )
            )

    # 3. 能動的問診 POMDP（Active History-Taking: 1-Step Decision-Flip + 2-Step Workup-Routing Bellman EVOI + Sensorium Filter）
    ref_ent_routing = max(ent_eval_now, 0.35)
    step2_defer_adv = 0.5 * decision.defer_net_advantage * (0.45 if frac_unobs_vitals_t >= 0.50 else 1.0)

    def _best_objective_workup_evoi(b_vec: np.ndarray) -> tuple[float, str, str]:
        """任意の疾患信念ベクトル `b_vec` における最良客観的局在精査（画像 / 尿定性・尿沈渣 / 迅速病原抗原・PCR）の期待情報価値 `V_obj(b_vec)` を純粋行列演算 (< 0.2ms) で算出する。"""
        best_v = 0.0
        best_oid = ""
        best_strat = "defer_for_rapid_workup" if is_deferring else strategies[int(np.argmin(b_vec @ eval_loss_mat))].strategy_id
        s0_b = int(np.argmin(b_vec @ eval_loss_mat))

        for oid, p_vec_m, p0_m, m_pos, m_neg, s2_cost_m in obj_workup_specs:
            w_p = b_vec * p_vec_m
            pp_m = float(np.sum(w_p))
            pn_m = 1.0 - pp_m
            if pp_m <= 1e-6 or pn_m <= 1e-6:
                continue
            bp_m = w_p / pp_m
            lp_m = bp_m @ m_pos
            sp_m = int(np.argmin(lp_m))
            if is_deferring:
                pp_open = (1.0 - p_unk_now) * pp_m + p_unk_now * p0_m
                pos_gain = max(0.0, float(lp_m[0] - lp_m[sp_m]))
                clarity = max(0.0, 1.0 - _shannon_entropy(bp_m) / ref_ent_routing)
                gross_m = pp_open * max(0.0, 0.42 * pos_gain * (0.35 + 0.65 * clarity) - step2_defer_adv)
            else:
                bn_m = (b_vec - w_p) / pn_m
                ln_m = bn_m @ m_neg
                sn_m = int(np.argmin(ln_m))
                cur_br_loss = pp_m * float(lp_m[s0_b]) + pn_m * float(ln_m[s0_b])
                post_min_loss = pp_m * float(lp_m[sp_m]) + pn_m * float(ln_m[sn_m])
                gross_m = max(0.0, cur_br_loss - post_min_loss) * (1.0 - 0.5 * p_unk_now)
            net_m = max(0.0, gross_m - s2_cost_m)
            if net_m > best_v:
                best_v = net_m
                best_oid = oid
                best_strat = strategies[sp_m].strategy_id if sp_m != 0 else best_strat

        if ow_assay_specs:
            b_min_loss = float(np.min(b_vec @ eval_loss_mat))
            mis_loss = max(float(eval_loss_mat[:, 0].mean() - b_min_loss), 0.18) * 0.38
            for oid_ow, ch_mat_ow, p_vec_ow, s2_cost_ow in ow_assay_specs:
                ch_drv = float(np.max(ch_mat_ow @ b_vec))
                if ch_drv < 0.35:
                    continue
                w_out_b = min(max(p_unk_now, 0.18 * min(ch_drv / 0.85, 1.15)), 0.55)
                p_unk_b = min(0.86 * min(ch_drv / 0.80, 1.0), 0.88)
                pp_ow = w_out_b * p_unk_b + (1.0 - w_out_b) * float(np.sum(b_vec * p_vec_ow))
                pf_ow = pp_ow if (s0_b != 0 and not is_deferring) else (0.5 * pp_ow if is_deferring else 0.0)
                net_ow = max(0.0, pf_ow * mis_loss - s2_cost_ow)
                if net_ow > best_v:
                    best_v = net_ow
                    best_oid = oid_ow
                    best_strat = "abstain_expand_list"

        return best_v, best_oid, best_strat

    v_obj_now, best_obj_now, _ = _best_objective_workup_evoi(eval_b)
    routing_scale = 0.82 * (1.0 - 0.35 * frac_unobs_vitals_t)
    r_sens = _get_patient_sensorium_reliability(patient, now_h)
    tau_hx, c_hx = TAU_ANAMNESIS_H, C_ANAMNESIS
    extra_tau_hx = max(0.0, tau_hx - decision.defer_horizon_h) if is_deferring else tau_hx
    hx_cost = eff_wait_hazard * extra_tau_hx + c_hx
    history_branch_by_id: dict[str, str] = {}
    eval_parent_groups = sorted({cards[d].parent_group for d in eval_dids})

    def _append_history_probe(
        probe_id: str,
        label_ja: str,
        label_en: str,
        p_pos_q: float,
        b_pos_q: np.ndarray,
        b_neg_q: np.ndarray,
        branch_tag: str,
        *,
        mat_pos_1step: np.ndarray | None = None,
        mat_neg_1step: np.ndarray | None = None,
        extra_1step_gain: float = 0.0,
        override_pos_action: str | None = None,
        allow_1step_while_deferring: bool = False,
    ) -> None:
        p_neg_q = 1.0 - p_pos_q
        if p_pos_q <= 1e-6 or p_neg_q <= 1e-6:
            return

        ent_after_q = p_pos_q * _shannon_entropy(b_pos_q) + p_neg_q * _shannon_entropy(b_neg_q)
        ig_q = max(0.0, ent_eval_now - ent_after_q)

        mp_1 = mat_pos_1step if mat_pos_1step is not None else eval_loss_mat
        mn_1 = mat_neg_1step if mat_neg_1step is not None else eval_loss_mat
        lp_1 = b_pos_q @ mp_1
        ln_1 = b_neg_q @ mn_1
        sp_1 = int(np.argmin(lp_1))
        sn_1 = int(np.argmin(ln_1))

        if (not is_deferring) or allow_1step_while_deferring:
            if not is_deferring:
                cur_br_1 = p_pos_q * float(lp_1[cur_eval_best_s]) + p_neg_q * float(ln_1[cur_eval_best_s])
                post_min_1 = p_pos_q * float(lp_1[sp_1]) + p_neg_q * float(ln_1[sn_1])
                base_1step = max(0.0, cur_br_1 - post_min_1) * (1.0 - 0.5 * p_unk_now)
            else:
                base_1step = 0.0
            evoi_1step_gross = max(base_1step, extra_1step_gain)
        else:
            evoi_1step_gross = extra_1step_gain

        v_pos_obj, oid_pos_obj, strat_pos_obj = _best_objective_workup_evoi(b_pos_q)
        v_neg_obj, oid_neg_obj, strat_neg_obj = _best_objective_workup_evoi(b_neg_q)
        routing_gain_2step = max(0.0, p_pos_q * v_pos_obj + p_neg_q * v_neg_obj - v_obj_now) * routing_scale

        total_gross = max(evoi_1step_gross, routing_gain_2step)
        evoi_q = max(0.0, total_gross - hx_cost) if total_gross > 1e-6 else 0.0
        if evoi_q <= 1e-6 and ig_q < 0.015:
            return

        if evoi_1step_gross >= routing_gain_2step and evoi_1step_gross > 1e-5:
            act_pos_q = override_pos_action if override_pos_action is not None else strategies[sp_1].strategy_id
            act_neg_q = "defer_for_rapid_workup" if is_deferring else strategies[sn_1].strategy_id
            cur_ref_act = "defer_for_rapid_workup" if is_deferring else strategies[cur_eval_best_s].strategy_id
            p_flip_q = (p_pos_q if act_pos_q != cur_ref_act else 0.0) + (p_neg_q if act_neg_q != cur_ref_act else 0.0)
        else:
            act_pos_q = override_pos_action or (strat_pos_obj if v_pos_obj > 1e-4 else ("defer_for_rapid_workup" if is_deferring else strategies[sp_1].strategy_id))
            act_neg_q = strat_neg_obj if (v_neg_obj > 1e-4 and oid_neg_obj != oid_pos_obj) else ("defer_for_rapid_workup" if is_deferring else strategies[sn_1].strategy_id)
            if evoi_q <= 1e-6:
                p_flip_q = 0.0
            else:
                pos_routed = v_pos_obj > 1e-4 and (oid_pos_obj != best_obj_now or v_pos_obj > v_obj_now + 0.008)
                neg_routed = v_neg_obj > 1e-4 and oid_neg_obj != best_obj_now and oid_neg_obj != oid_pos_obj
                p_flip_q = (p_pos_q if pos_routed else 0.0) + (p_neg_q if neg_routed else 0.0)

        history_branch_by_id[probe_id] = branch_tag
        results.append(
            TestEVOI(
                item_id=probe_id,
                name_ja=label_ja,
                name_en=label_en,
                evoi=round(evoi_q, 4),
                p_action_flip=round(min(max(p_flip_q, 0.0), 1.0), 4),
                info_gain_nats=round(ig_q, 4),
                action_if_positive_or_high=act_pos_q,
                action_if_negative_or_low=act_neg_q,
                tau_tat_h=tau_hx,
                c_acq=c_hx,
            )
        )

    # (a) 局所・臓器チャネル症状の問診 (`category == "symptom"` + Sensorium Filter `r_sens`)
    candidate_symptoms: set[str] = set()
    for d in eval_dids:
        for item_id in cards[d].focal_readouts:
            if (
                item_id not in already_observed_binary
                and item_id in vocab.items
                and vocab.items[item_id].kind == "binary"
                and vocab.items[item_id].category == "symptom"
            ):
                candidate_symptoms.add(item_id)

    for sym_id in sorted(candidate_symptoms):
        it_s = vocab.items[sym_id]
        p0_s = min(max(float(it_s.healthy_prevalence or 0.01), 0.003), 0.50)
        p_true_vec = np.empty(n_eval_d, dtype=np.float64)
        for i, d in enumerate(eval_dids):
            fr = cards[d].focal_readouts.get(sym_id)
            p_true_vec[i] = float(fr.p_present) if (fr is not None and fr.p_present is not None) else p0_s

        p_rep_vec = r_sens * p_true_vec + (1.0 - r_sens) * p0_s
        p_pos_sym_d = 0.96 * p_rep_vec + 0.04 * min(max(p0_s, 0.18), 0.50)
        if n_eval_d <= 1 or float(np.max(p_pos_sym_d) - np.min(p_pos_sym_d)) < 0.08:
            continue

        p_pos_s = float(np.sum(eval_b * p_pos_sym_d))
        p_neg_s = 1.0 - p_pos_s
        if p_pos_s <= 1e-6 or p_neg_s <= 1e-6:
            continue
        b_pos_s = (eval_b * p_pos_sym_d) / p_pos_s
        b_neg_s = (eval_b * (1.0 - p_pos_sym_d)) / p_neg_s

        pg_vals = [
            max(float(p_true_vec[i]) for i, d in enumerate(eval_dids) if cards[d].parent_group == pg)
            for pg in eval_parent_groups
        ]
        pg_scores = sorted(zip(pg_vals, eval_parent_groups))
        if len(pg_scores) >= 3 and pg_scores[0][0] >= 0.25 and (pg_scores[-1][0] - pg_scores[0][0]) < 0.45:
            sym_branch = "history_branch:constitutional"
        else:
            sym_branch = f"history_branch:{pg_scores[-1][1]}"

        _append_history_probe(sym_id, it_s.name_ja, it_s.name_en, p_pos_s, b_pos_s, b_neg_s, sym_branch)

    # (b) 上流宿主・デバイス・曝露背景の問診 (`category == "context"` 事前オッズシフト + 抗菌薬耐性スペクトラム転換)
    base_ctx_flags = _extract_patient_context_flags(patient, now_h)
    bact_eval_indices = [i for i, d in enumerate(eval_dids) if bool(getattr(cards[d], "pathogen_distribution", None))]
    base_pp_by_i: dict[int, dict[str, float]] = {}
    if bact_eval_indices:
        for i in bact_eval_indices:
            d = eval_dids[i]
            base_pp_by_i[i] = _resolve_card_pathogen_post(cards[d], patient, posterior)

    for ctx_id, it_c in sorted(vocab.items.items()):
        if it_c.category != "context" or ctx_id in already_observed_binary:
            continue
        rr_vec = np.asarray([_card_context_prior_rr(cards[d], ctx_id) for d in eval_dids], dtype=np.float64)
        span_rr = float(np.max(rr_vec) - np.min(rr_vec)) if n_eval_d > 1 else 0.0
        is_amr_ctx = (ctx_id in _RESISTANCE_SHIFTING_CONTEXT_ITEMS) and bool(bact_eval_indices)
        if span_rr < 0.65 and not is_amr_ctx:
            continue

        p_acute = min(max(3.0 * float(it_c.healthy_prevalence or 0.01), 0.02), 0.25)
        p_c_given_d = (p_acute * rr_vec) / (1.0 - p_acute + p_acute * rr_vec)
        delta_pos = np.clip(np.log(np.maximum(p_c_given_d, 1e-9) / p_acute), -0.55, 1.25)
        delta_neg = np.clip(np.log(np.maximum(1.0 - p_c_given_d, 1e-9) / (1.0 - p_acute)), -0.45, 0.25)

        age_ctx_mult = 1.0 + 1.15 * max(0.0, ((patient.age_years or 50.0) - 60.0) / 25.0)
        p_ed_prior = min(max(p_acute * 1.85 * age_ctx_mult, 0.045), 0.28)
        p_ed_given_d = (p_ed_prior * rr_vec) / (1.0 - p_ed_prior + p_ed_prior * rr_vec)
        p_pos_c = (1.0 - p_unk_now) * float(np.sum(eval_b * p_ed_given_d)) + p_unk_now * p_ed_prior
        p_neg_c = 1.0 - p_pos_c
        if p_pos_c <= 1e-6 or p_neg_c <= 1e-6:
            continue
        b_pos_c = eval_b * np.exp(delta_pos)
        b_pos_c /= np.sum(b_pos_c)
        b_neg_c = eval_b * np.exp(delta_neg)
        b_neg_c /= np.sum(b_neg_c)

        amr_gain = 0.0
        amr_override_act: str | None = None
        if is_amr_ctx:
            bact_mass_pos = sum(float(b_pos_c[i]) for i in bact_eval_indices)
            if bact_mass_pos >= 0.20:
                pos_ctx_flags = {**base_ctx_flags, ctx_id: 1.0}
                pos_pp_by_i: dict[int, dict[str, float]] = {}
                for i in bact_eval_indices:
                    d = eval_dids[i]
                    pos_pp_by_i[i] = _call_infer_pathogen_posterior(
                        cards[d].pathogen_distribution,
                        patient.observations,
                        context_flags=pos_ctx_flags,
                    )
                agent_keys = tuple(ANTIMICROBIAL_AGENTS.keys())
                loss_ag_neg = np.zeros(len(agent_keys), dtype=np.float64)
                loss_ag_pos = np.zeros(len(agent_keys), dtype=np.float64)
                for a_idx, ag in enumerate(agent_keys):
                    sh = ANTIMICROBIAL_AGENTS[ag].stewardship_harm
                    l_neg_sum = sh
                    l_pos_sum = sh
                    for i in bact_eval_indices:
                        l_wait_i = float(eval_loss_mat[i, 0])
                        l_hit_i = min(float(np.min(eval_loss_mat[i])), l_wait_i)
                        gap_i = max(0.0, l_wait_i - l_hit_i)
                        cov_base = compute_regimen_coverage(base_pp_by_i[i], (ag,))
                        cov_pos = compute_regimen_coverage(pos_pp_by_i[i], (ag,))
                        l_neg_sum += float(b_neg_c[i]) * (l_hit_i + 0.55 * (1.0 - cov_base) * gap_i)
                        l_pos_sum += float(b_pos_c[i]) * (l_hit_i + 0.55 * (1.0 - cov_pos) * gap_i)
                    loss_ag_neg[a_idx] = l_neg_sum
                    loss_ag_pos[a_idx] = l_pos_sum
                best_ag_neg_idx = int(np.argmin(loss_ag_neg))
                best_ag_pos_idx = int(np.argmin(loss_ag_pos))
                if best_ag_pos_idx != best_ag_neg_idx:
                    raw_amr_save = max(0.0, float(loss_ag_pos[best_ag_neg_idx] - loss_ag_pos[best_ag_pos_idx]))
                    amr_scale = (0.35 * (1.0 - 0.5 * frac_unobs_vitals_t)) if is_deferring else (1.0 - 0.5 * p_unk_now)
                    amr_gain = p_pos_c * raw_amr_save * amr_scale
                    if not is_deferring and amr_gain > 1e-4:
                        amr_override_act = ANTIMICROBIAL_AGENTS[agent_keys[best_ag_pos_idx]].parent_action_id

        if span_rr >= 0.65:
            best_ctx_pg = max(
                eval_parent_groups,
                key=lambda pg: max(float(rr_vec[i]) for i, d in enumerate(eval_dids) if cards[d].parent_group == pg),
            )
            ctx_branch = f"history_branch:context:{best_ctx_pg}"
        else:
            ctx_branch = "history_branch:context:amr_spectrum"

        _append_history_probe(
            ctx_id,
            it_c.name_ja,
            it_c.name_en,
            p_pos_c,
            b_pos_c,
            b_neg_c,
            ctx_branch,
            extra_1step_gain=amr_gain,
            override_pos_action=amr_override_act,
        )

    # (c) メタ問診 `"history_drug_exposure"`（服薬歴・新規薬剤/サプリメント曝露の問診）
    has_stop_done = any(a.action_id == "stop_suspected_drug" for a in patient.actions)
    exp_mask = np.asarray([1.0 if cards[d].driver_mode == "exposure" else 0.0 for d in eval_dids], dtype=np.float64)
    if (
        (not patient.exposures)
        and (not has_stop_done)
        and (not bool(getattr(patient, "exposure_inquired", False)))
        and float(np.sum(exp_mask)) > 0.5
    ):
        mass_exp = float(np.sum(eval_b * exp_mask))
        hep_drive = float(bar_u.get("hepatocyte_necrosis", 0.0) + bar_u.get("biliary_stasis", 0.0))
        p_exp_pos = float(
            np.clip(
                0.85 * mass_exp + 0.04 + 0.10 * min(hep_drive, 1.5) * (mass_exp / max(mass_exp + 0.08, 1e-6)),
                0.04,
                0.78,
            )
        )
        b_exp_pos = eval_b * np.where(exp_mask > 0.5, 1.0 / 0.35, 1.0)
        b_exp_pos /= np.sum(b_exp_pos)
        b_exp_neg = eval_b * np.where(exp_mask > 0.5, 0.10 / 0.35, 1.0)
        b_exp_neg /= np.sum(b_exp_neg)

        harm_stop = V6_ACTIONS["stop_suspected_drug"].harm_cost
        stop_loss_col = np.empty(n_eval_d, dtype=np.float64)
        for i, d in enumerate(eval_dids):
            l_wait_d = float(eval_loss_mat[i, 0])
            eff_st = cards[d].action_effects.get("stop_suspected_drug")
            if eff_st is not None and eff_st.residual_drive < 0.999:
                rel_f = eff_st.p_effective * (1.0 - eff_st.residual_drive)
                stop_loss_col[i] = l_wait_d * (1.0 - 0.68 * rel_f) + harm_stop
            else:
                stop_loss_col[i] = l_wait_d + harm_stop

        loss_stop_under_pos = float(b_exp_pos @ stop_loss_col)
        ref_loss_under_pos = float((b_exp_pos @ eval_loss_mat)[0 if is_deferring else cur_eval_best_s])
        exp_evidence_gain = max(
            (
                max(0.0, float(posterior.fits[d].log_bf_vs_unknown))
                for d in eval_dids
                if cards[d].driver_mode == "exposure" and d in posterior.fits
            ),
            default=0.0,
        )
        organ_injury_gate = float(np.clip(exp_evidence_gain / 1.25, 0.08, 1.0))
        vital_gate_scale = 0.28 if (is_deferring and frac_unobs_vitals_t >= 0.50) else 1.0
        unlock_stop_gain = (
            p_exp_pos
            * max(0.0, ref_loss_under_pos - loss_stop_under_pos)
            * (1.0 - 0.5 * p_unk_now)
            * organ_injury_gate
            * vital_gate_scale
        )
        ja_exp, en_exp = META_HISTORY_PROBES["history_drug_exposure"]
        _append_history_probe(
            "history_drug_exposure",
            ja_exp,
            en_exp,
            p_exp_pos,
            b_exp_pos,
            b_exp_neg,
            "history_branch:stop_suspected_drug",
            extra_1step_gain=unlock_stop_gain,
            override_pos_action="stop_suspected_drug" if unlock_stop_gain > 1e-4 else None,
            allow_1step_while_deferring=True,
        )

    # (d) メタ問診 `"history_symptom_onset"`（発症時期・症状経過速度の問診：急性発症 vs 亜急性/遷延粒子分割）
    if getattr(patient, "reported_onset_h", None) is None and not bool(getattr(patient, "onset_inquired", False)):
        p_acute_vec = np.empty(n_eval_d, dtype=np.float64)
        mat_acute_1s = eval_loss_mat.copy()
        mat_sub_1s = eval_loss_mat.copy()
        earliest_exp_st = min((e.start_h for e in patient.exposures), default=None)

        for i, d in enumerate(eval_dids):
            card_d = cards[d]
            fit_d = posterior.fits.get(d)
            if fit_d is not None:
                gw_d = np.exp(fit_d.log_post_grid)
                gw_d /= np.sum(gw_d)
                if card_d.driver_mode == "exposure":
                    if earliest_exp_st is not None:
                        dur_h = np.maximum(now_h - (earliest_exp_st + fit_d.grid.onset_h), 0.0)
                    else:
                        dur_h = np.maximum(now_h + np.abs(fit_d.grid.onset_h), 0.0)
                else:
                    dur_h = np.maximum(now_h - fit_d.grid.onset_h, 0.0)
                p_ac_part = 1.0 / (1.0 + np.exp(np.clip((dur_h - 84.0) / 24.0, -40.0, 40.0)))
                p_acute_vec[i] = float(np.clip(np.sum(gw_d * p_ac_part), 0.03, 0.97))

                pl_d = decision.particle_loss_by_disease.get(d)
                if pl_d is not None and pl_d.shape == (len(gw_d), n_s):
                    w_ac = gw_d * p_ac_part
                    s_ac = float(np.sum(w_ac))
                    if s_ac > 1e-12:
                        mat_acute_1s[i] = (w_ac / s_ac) @ pl_d
                    w_sb = gw_d * (1.0 - p_ac_part)
                    s_sb = float(np.sum(w_sb))
                    if s_sb > 1e-12:
                        mat_sub_1s[i] = (w_sb / s_sb) @ pl_d
            else:
                dur_mid = (
                    card_d.onset_window_h.mid(log=True)
                    if card_d.driver_mode == "exposure"
                    else abs(card_d.onset_window_h.mid())
                )
                exp_arg = min(max((dur_mid - 84.0) / 36.0, -40.0), 40.0)
                p_acute_vec[i] = float(np.clip(1.0 / (1.0 + math.exp(exp_arg)), 0.05, 0.95))

        p_ac_tot = float(np.sum(eval_b * p_acute_vec))
        p_sb_tot = 1.0 - p_ac_tot
        if p_ac_tot > 1e-6 and p_sb_tot > 1e-6:
            b_acute = (eval_b * p_acute_vec) / p_ac_tot
            b_sub = (eval_b * (1.0 - p_acute_vec)) / p_sb_tot
            ja_on, en_on = META_HISTORY_PROBES["history_symptom_onset"]
            _append_history_probe(
                "history_symptom_onset",
                ja_on,
                en_on,
                p_ac_tot,
                b_acute,
                b_sub,
                "history_branch:temporal_onset",
                mat_pos_1step=mat_acute_1s,
                mat_neg_1step=mat_sub_1s,
            )

    # 主排序键：单检查边际 EVOI；当一次性开单组合面板 (top_k > 1) 时，采用次模贪心面板选择（Submodular Greedy Panel Selection）：
    # - 循環血圧・酸素化・換気・心拍・意識レベルの各ベッドサイドバイタルは互いに直交する生理不全軸を探査するため相互減衰させず、
    # - 同一臓器・同一治療転換ブランチを重複探査する客観検査には限界効用逓減 (0.42^n) を課し、
    # - 口頭問診プローブ (`history_branch:*`) には混合パネル内で `0.35^n_same_branch * 0.65^n_total_hist` を課し、問診・バイタル・客観精査の均衡バンドルを創発させる。
    results.sort(key=lambda r: (-r.evoi, r.tau_tat_h, -r.p_action_flip, -r.info_gain_nats))
    if top_k <= 1 or len(results) <= 1:
        return results[:top_k]

    cur_strat_id = "defer_for_rapid_workup" if is_deferring else strategies[cur_best_s].strategy_id

    def _submodular_branch_key(cand: TestEVOI) -> str:
        if cand.item_id in history_branch_by_id:
            return history_branch_by_id[cand.item_id]
        it_c = vocab.items.get(cand.item_id)
        if it_c is not None and it_c.category in ("vital", "neuro"):
            if cand.item_id in ("systolic_blood_pressure", "mean_arterial_pressure", "diastolic_blood_pressure"):
                return "vital_axis:bp"
            return f"vital_axis:{cand.item_id}"
        alt_strats = [
            s for s in (cand.action_if_positive_or_high, cand.action_if_negative_or_low) if s != cur_strat_id
        ]
        return alt_strats[0] if alt_strats else ""

    selected: list[TestEVOI] = []
    remaining = list(results)
    flip_branch_counts: dict[str, int] = {}
    n_total_hist_selected = 0

    while remaining and len(selected) < top_k:
        best_idx = 0
        best_key = (-1.0, -1.0, -1.0, 0.0)
        for idx, cand in enumerate(remaining):
            branch_key = _submodular_branch_key(cand)
            n_prior = flip_branch_counts.get(branch_key, 0) if branch_key else 0
            is_hist = cand.item_id in history_branch_by_id
            if is_hist:
                atten = (0.35 ** n_prior) * (1.0 if _history_only else (0.65 ** n_total_hist_selected))
            else:
                atten = (0.42 ** n_prior) if n_prior > 0 else 1.0
            marg_evoi = cand.evoi * atten
            ig_score = cand.info_gain_nats * atten if is_hist else cand.info_gain_nats
            key = (round(marg_evoi, 6), round(cand.p_action_flip * atten, 6), round(ig_score, 6), -cand.tau_tat_h)
            if key > best_key:
                best_key = key
                best_idx = idx
        chosen = remaining.pop(best_idx)
        selected.append(chosen)
        fb = _submodular_branch_key(chosen)
        if fb:
            flip_branch_counts[fb] = flip_branch_counts.get(fb, 0) + 1
        if chosen.item_id in history_branch_by_id:
            n_total_hist_selected += 1

    return selected


def rank_next_history_questions_poker(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    posterior: PosteriorSummary,
    decision: PokerDecisionReport,
    vocab: Vocab | None = None,
    top_k: int = 5,
) -> list[TestEVOI]:
    """統一 POMDP エンジン（1-step 出牌転換 + 2-step 精査ルーティング Bellman EVOI + Sensorium Filter）を用い、
    次に聴取すべき口頭問診プローブ（`symptom`, `context`, `history_drug_exposure`, `history_symptom_onset`）の上位 `top_k` 件を返す。
    """
    return rank_next_tests_poker(
        cards,
        patient,
        posterior,
        decision,
        vocab=vocab,
        top_k=top_k,
        _history_only=True,
    )
