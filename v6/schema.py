"""V6 数据结构：事件驱动的薄疾病卡（DiseaseCard）、封闭医生动作卡（ActionSpec）、统一病人时间线（V6Patient）。"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vocab.vocab import Item, Vocab, load_vocab
from engine.adapter import load_case as load_legacy_case
from engine.schema import KNOWN_ACTIONS as ENGINE_KNOWN_ACTIONS

from .boxes import BoxFormatError, DiseaseMechanismBox
from .physiology import (
    BATHTUB_SPECS,
    CHANNELS,
    CONSTITUTIONAL_INFLAMMATORY_ITEMS,
    HostModifiers,
    age_resting_renal_capacity,
    geriatric_pyrexia_gain,
)

ORDERABLE_ASSAYS_PATH: Path = Path(__file__).resolve().parent / "orderable_assays.json"


def load_assay_target_channels() -> dict[str, tuple[str, ...]]:
    """从 `v6/orderable_assays.json` 读取每项快速病原/血清学检验所探查的上游生理通道元数据（零硬编码映射）。"""
    out: dict[str, tuple[str, ...]] = {}
    if ORDERABLE_ASSAYS_PATH.exists():
        ext = json.loads(ORDERABLE_ASSAYS_PATH.read_text(encoding="utf-8"))
        for raw in ext.get("items", []):
            tchs = tuple(str(c) for c in (raw.get("target_channels") or ()) if str(c) in CHANNELS)
            if tchs:
                out[str(raw["id"])] = tchs
    return out


def channel_organ_fraction_affected(
    ch_max: dict[str, float],
    item_id: str,
    is_vital: bool = False,
) -> float:
    """按上游 6 通道最大驱动强度连续计算器官浴缸项的受累率 `fraction_affected`：
    - 原发主导器官驱动 (`d_rel >= 0.55`) 保持高受累率（化验 `0.96`，生命体征 `0.78`）；
    - 轻度反应性跨器官波及 (`0.02 < d_rel < 0.55`，如胆囊炎轻微 Hartmann 袋反应性胆汁淤积、肺炎轻度反应性肝酶) 平滑降至偶发受累 (`0.32~0.65`)，
      使反应性波及在出现时能被解释，而在未波及（指标正常）时不遭受 96% 强制异常惩罚。
    """
    il6 = float(ch_max.get("il6_push", 0.0))
    ifna = float(ch_max.get("ifna_brake", 0.0))
    nec = float(ch_max.get("hepatocyte_necrosis", 0.0))
    bil = float(ch_max.get("biliary_stasis", 0.0))
    alv = float(ch_max.get("alveolar_shunt", 0.0))
    shk = max(float(ch_max.get("direct_shock", 0.0)), 0.75 * max(0.0, il6 - 1.15), 0.75 * max(0.0, alv - 1.35))

    if item_id in (
        "serum_crp",
        "serum_procalcitonin",
        "serum_ferritin",
        "white_blood_cell_count",
        "absolute_neutrophil_count",
        "neutrophil_fraction",
        "body_temperature",
        "serum_albumin",
    ):
        d_rel = max(il6, ifna)
    elif item_id in ("serum_alt", "serum_ast"):
        d_rel = max(nec, 0.60 * bil, 0.40 * shk)
    elif item_id in ("serum_alkaline_phosphatase", "serum_gamma_glutamyl_transferase"):
        d_rel = max(bil, 0.55 * nec)
    elif item_id in ("serum_bilirubin_total", "serum_bilirubin_direct"):
        d_rel = max(bil, 0.70 * nec)
    elif item_id == "prothrombin_time_inr":
        d_rel = max(nec, 0.75 * bil, 0.80 * shk)
    elif item_id in ("oxygen_saturation", "arterial_pao2", "pao2_fio2_ratio"):
        d_rel = alv
    elif item_id == "respiratory_rate":
        d_rel = max(alv, 0.70 * il6, 0.70 * shk)
    elif item_id == "serum_ldh":
        d_rel = max(nec, alv, shk, 0.50 * il6)
    else:
        d_rel = max(shk, 0.65 * il6 if item_id == "heart_rate" else 0.0)

    ratio = min(max(d_rel / 0.85, 0.0), 1.0)
    if is_vital:
        return float(0.35 + 0.43 * ratio)
    return float(0.26 + 0.70 * (ratio ** 1.25))


def load_v6_vocab() -> Vocab:
    """加载基础封闭词表 `vocab/core_vocab.json` (277 项) 并叠加 V6 床旁快速检验词表 `v6/orderable_assays.json` (4 项)，不修改原词表文件。"""
    v = load_vocab()
    if ORDERABLE_ASSAYS_PATH.exists():
        ext = json.loads(ORDERABLE_ASSAYS_PATH.read_text(encoding="utf-8"))
        for raw in ext.get("items", []):
            it = Item(
                id=raw["id"],
                name_en=raw.get("name_en", raw["id"]),
                name_ja=raw.get("name_ja", raw["id"]),
                category=raw["category"],
                kind=raw["kind"],
                unit=raw.get("unit"),
                log_scale=bool(raw.get("log_scale", False)),
                healthy_range=tuple(raw["healthy_range"]) if raw.get("healthy_range") else None,
                healthy_prevalence=raw.get("healthy_prevalence"),
                uln=raw.get("uln"),
                lln=raw.get("lln"),
                aliases=tuple(raw.get("aliases") or ()),
                parent=raw.get("parent"),
                source=raw.get("source", "v6_orderable_assays"),
            )
            v.items[it.id] = it
            for a in it.aliases:
                v.alias_to_item[a] = it.id
    return v

DRIVER_MODES = ("persistent_lesion", "exposure", "self_limited")
FORBIDDEN_CARD_KEYS = {"first_line", "preferred", "recommended_treatment", "gold_standard"}

MICROBE_GROUP_IDS: tuple[str, ...] = (
    "gpc_streptococci_mssa",
    "enterococcus_faecalis",
    "oral_biliary_anaerobes",
    "respiratory_gnr_haemophilus_moraxella",
    "enteric_gnr_susceptible",
    "enteric_gnr_esbl_ampc",
    "nonfermenter_pseudomonas",
    "atypical_intracellular",
)

MICROBE_GROUP_LABELS: dict[str, tuple[str, str]] = {
    "gpc_streptococci_mssa": ("肺炎球菌・連鎖球菌・MSSA", "S. pneumoniae, streptococci & MSSA"),
    "enterococcus_faecalis": ("腸球菌", "Enterococcus spp."),
    "oral_biliary_anaerobes": ("嫌気性菌（Bacteroides・口腔嫌気性菌）", "Enteric & oral anaerobes"),
    "respiratory_gnr_haemophilus_moraxella": ("インフルエンザ菌・モラクセラ", "H. influenzae & M. catarrhalis"),
    "enteric_gnr_susceptible": (
        "感受性腸内細菌目（大腸菌・クレブシエラ等）",
        "Susceptible Enterobacterales (E. coli, Klebsiella, etc.)",
    ),
    "enteric_gnr_esbl_ampc": ("ESBL・AmpC産生耐性腸内細菌目", "ESBL or AmpC-producing Enterobacterales"),
    "nonfermenter_pseudomonas": ("緑膿菌等ブドウ糖非発酵菌", "Pseudomonas aeruginosa & non-fermenters"),
    "atypical_intracellular": (
        "非定型細胞内病原体（レジオネラ・マイコプラズマ等）",
        "Atypical intracellular pathogens (Legionella, Mycoplasma, etc.)",
    ),
}


def _validate_pathogen_distribution(raw_pdist: Any, where: str) -> dict[str, float]:
    """校验教科书病原菌群分布：空字典代表非细菌性疾病；非空时键必须属于封闭 8 菌群、值在 [0,1] 且总和为 1.0 ± 1e-3。"""
    if raw_pdist is None:
        return {}
    if not isinstance(raw_pdist, dict):
        raise ValueError(f"{where}: pathogen_distribution must be a JSON object/dict, got {type(raw_pdist).__name__}")
    if not raw_pdist:
        return {}
    allowed = set(MICROBE_GROUP_IDS)
    parsed: dict[str, float] = {}
    for k, v in raw_pdist.items():
        ks = str(k)
        if ks not in allowed:
            raise ValueError(f"{where}: unknown microbe group {ks!r}; valid: {list(MICROBE_GROUP_IDS)}")
        fv = float(v)
        if not math.isfinite(fv) or not (0.0 <= fv <= 1.0):
            raise ValueError(f"{where}: probability for {ks!r} must be in [0.0, 1.0], got {v!r}")
        parsed[ks] = fv
    total = sum(parsed.values())
    if abs(total - 1.0) > 1e-3:
        raise ValueError(f"{where}: non-empty pathogen_distribution must sum to 1.0 ± 1e-3, got {total:.6f}")
    return parsed


def _validate_context_priors(
    raw_cp: Any,
    where: str,
    vocab: Vocab | None = None,
) -> dict[str, float]:
    """Validate optional upstream host/device/exposure `context_priors` dict (keys in `category == 'context'`, values finite floats in `[0.20, 10.0]`)."""
    if raw_cp is None:
        return {}
    if not isinstance(raw_cp, dict):
        raise ValueError(f"{where}: context_priors must be a JSON object/dict, got {type(raw_cp).__name__}")
    parsed: dict[str, float] = {}
    for k, v in raw_cp.items():
        ks = str(k)
        if vocab is not None:
            if ks not in vocab.items:
                raise ValueError(f"{where}: unknown context item {ks!r} not in vocab")
            if vocab.items[ks].category != "context":
                raise ValueError(
                    f"{where}: item {ks!r} has category {vocab.items[ks].category!r}, expected 'context'"
                )
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{where}: multiplier for {ks!r} must be a finite float in [0.20, 10.0], got {v!r}")
        fv = float(v)
        if not math.isfinite(fv) or not (0.20 <= fv <= 10.0):
            raise ValueError(f"{where}: multiplier for {ks!r} must be in [0.20, 10.0], got {v!r}")
        parsed[ks] = fv
    return parsed


@dataclass(frozen=True)
class ActionSpec:
    action_id: str
    name_ja: str
    name_en: str
    harm_cost: float       # 侵入性/副作用/医疗负担代价（无量纲：0.05 极低风险药物 ~ 0.90 大手术）
    is_invasive: bool = False
    parent_action_id: str | None = None  # 类属上位动作（如具体抗菌薬子类归属 start_antibiotics，具体机械引流归属 source_control_drainage）


# 封闭动作表：与 engine.schema.KNOWN_ACTIONS 完全对齐，外加ステロイド/免疫抑制（供成人Still病/自己免疫鉴别）
V6_ACTIONS: dict[str, ActionSpec] = {
    "stop_suspected_drug": ActionSpec(
        "stop_suspected_drug", "被疑薬の中止", "Stop suspected drug", harm_cost=0.06, is_invasive=False
    ),
    "start_antibiotics": ActionSpec(
        "start_antibiotics", "広域・有効抗菌薬の開始", "Start effective antibiotics", harm_cost=0.12, is_invasive=False
    ),
    "start_betalactam_antibiotics": ActionSpec(
        "start_betalactam_antibiotics",
        "β-ラクタム系抗菌薬の開始",
        "Start beta-lactam antibiotics",
        harm_cost=0.11,
        is_invasive=False,
        parent_action_id="start_antibiotics",
    ),
    "start_atypical_coverage": ActionSpec(
        "start_atypical_coverage",
        "非定型カバー抗菌薬（マクロライド・キノロン等）の開始",
        "Start atypical-coverage antibiotics (macrolide / fluoroquinolone / tetracycline)",
        harm_cost=0.12,
        is_invasive=False,
        parent_action_id="start_antibiotics",
    ),
    "start_anti_pneumocystis_therapy": ActionSpec(
        "start_anti_pneumocystis_therapy",
        "ST合剤の開始",
        "Start TMP-SMX (anti-Pneumocystis therapy)",
        harm_cost=0.22,
        is_invasive=False,
        parent_action_id="start_antibiotics",
    ),
    "start_antivirals": ActionSpec(
        "start_antivirals", "抗ウイルス薬の開始", "Start antivirals", harm_cost=0.10, is_invasive=False
    ),
    "start_corticosteroids": ActionSpec(
        "start_corticosteroids", "全身ステロイド投与の開始", "Start systemic corticosteroids", harm_cost=0.28, is_invasive=False
    ),
    "ercp_biliary_drainage": ActionSpec(
        "ercp_biliary_drainage",
        "ERCP・胆道ドレナージ",
        "ERCP or biliary drainage",
        harm_cost=0.58,
        is_invasive=True,
        parent_action_id="source_control_drainage",
    ),
    "cholecystectomy_or_gallbladder_drainage": ActionSpec(
        "cholecystectomy_or_gallbladder_drainage",
        "胆嚢摘出・胆嚢ドレナージ（PTGBD）",
        "Cholecystectomy or gallbladder drainage",
        harm_cost=0.52,
        is_invasive=True,
        parent_action_id="source_control_drainage",
    ),
    "source_control_drainage": ActionSpec(
        "source_control_drainage",
        "感染巣ドレナージ・デブリードマン",
        "Abscess drainage or surgical source control",
        harm_cost=0.55,
        is_invasive=True,
    ),
    "urinary_obstruction_relief": ActionSpec(
        "urinary_obstruction_relief",
        "尿路閉塞の解除（尿管ステント・腎瘻）",
        "Relief of urinary obstruction (ureteral stent / nephrostomy)",
        harm_cost=0.46,
        is_invasive=True,
        parent_action_id="source_control_drainage",
    ),
    "valve_surgery": ActionSpec(
        "valve_surgery", "弁手術", "Cardiac valve surgery", harm_cost=0.92, is_invasive=True
    ),
}


# 自然な薬理クラス・手技同義語 -> V6 閉鎖アクションID 正規化辞書（盲検症例構造化での同義語表記ゆれを吸収）
V6_ACTION_ALIASES: dict[str, str] = {
    "start_macrolide_or_fluoroquinolone": "start_atypical_coverage",
    "start_macrolide": "start_atypical_coverage",
    "start_fluoroquinolone": "start_atypical_coverage",
    "start_tetracycline": "start_atypical_coverage",
    "start_doxycycline": "start_atypical_coverage",
    "start_azithromycin": "start_atypical_coverage",
    "start_levofloxacin": "start_atypical_coverage",
    "start_atypical_antibiotics": "start_atypical_coverage",
    "start_beta_lactam": "start_betalactam_antibiotics",
    "start_betalactam": "start_betalactam_antibiotics",
    "start_beta_lactam_antibiotics": "start_betalactam_antibiotics",
    "start_cephalosporin": "start_betalactam_antibiotics",
    "start_penicillin": "start_betalactam_antibiotics",
    "start_carbapenem": "start_betalactam_antibiotics",
    "start_broad_spectrum_antibiotics": "start_antibiotics",
    "start_empiric_antibiotics": "start_antibiotics",
    "antibiotic_therapy": "start_antibiotics",
    "start_tmp_smx": "start_anti_pneumocystis_therapy",
    "start_cotrimoxazole": "start_anti_pneumocystis_therapy",
    "start_antiviral": "start_antivirals",
    "start_antiviral_therapy": "start_antivirals",
    "start_steroids": "start_corticosteroids",
    "start_systemic_corticosteroids": "start_corticosteroids",
    "corticosteroid_therapy": "start_corticosteroids",
    "discontinue_suspected_drug": "stop_suspected_drug",
    "stop_offending_drug": "stop_suspected_drug",
    "drug_cessation": "stop_suspected_drug",
    "withdraw_suspected_drug": "stop_suspected_drug",
    "ercp": "ercp_biliary_drainage",
    "biliary_drainage": "ercp_biliary_drainage",
    "enbd": "ercp_biliary_drainage",
    "ebs": "ercp_biliary_drainage",
    "cholecystectomy": "cholecystectomy_or_gallbladder_drainage",
    "ptgbd": "cholecystectomy_or_gallbladder_drainage",
    "gallbladder_drainage": "cholecystectomy_or_gallbladder_drainage",
    "percutaneous_cholecystostomy": "cholecystectomy_or_gallbladder_drainage",
    "ureteral_stent": "urinary_obstruction_relief",
    "nephrostomy": "urinary_obstruction_relief",
    "percutaneous_nephrostomy": "urinary_obstruction_relief",
    "urinary_decompression": "urinary_obstruction_relief",
    "abscess_drainage": "source_control_drainage",
    "thoracentesis_or_chest_tube": "source_control_drainage",
    "surgical_debridement": "source_control_drainage",
    "drainage": "source_control_drainage",
    "cardiac_valve_surgery": "valve_surgery",
    "valve_replacement": "valve_surgery",
}


def resolve_v6_action_id(raw_action_id: str | None) -> str | None:
    """生の `action_id` 文字列を正規の `V6_ACTIONS` キーへ解決する（未知の場合は None）。"""
    if not raw_action_id:
        return None
    norm = str(raw_action_id).strip().lower()
    if norm in V6_ACTIONS:
        return norm
    return V6_ACTION_ALIASES.get(norm)


@dataclass(frozen=True)
class RangeH:
    low: float
    high: float

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError(f"Range low {self.low} > high {self.high}")

    def mid(self, log: bool = False) -> float:
        if log and self.low > 0.0:
            return math.sqrt(self.low * self.high)
        return 0.5 * (self.low + self.high)

    def grid(self, n: int, log: bool = False) -> tuple[float, ...]:
        if n <= 1 or abs(self.high - self.low) < 1e-9:
            return (self.mid(log=log),)
        if log and self.low > 0.0:
            lo, hi = math.log(self.low), math.log(self.high)
            return tuple(math.exp(lo + (hi - lo) * i / (n - 1)) for i in range(n))
        return tuple(self.low + (self.high - self.low) * i / (n - 1) for i in range(n))


def _parse_range(val: Any, field_name: str) -> RangeH:
    if isinstance(val, (int, float)):
        return RangeH(float(val), float(val))
    if isinstance(val, (list, tuple)) and len(val) == 2:
        return RangeH(float(val[0]), float(val[1]))
    raise ValueError(f"{field_name} must be [low, high] or scalar, got {val!r}")


@dataclass(frozen=True)
class ActionEffect:
    """动作对上游病灶驱动力的作用（含未生效/耐药分支概率 p_effective）。"""

    action_id: str
    residual_drive: float  # 生效后剩余驱动力比例：0.0 = 完全解除，0.35 = 压掉 65%，1.0 = 完全无效
    p_effective: float = 0.90
    lag_h: float = 0.0

    def __post_init__(self) -> None:
        if self.action_id not in V6_ACTIONS:
            raise ValueError(f"Unknown action_id {self.action_id!r}")
        if not (0.0 <= self.residual_drive <= 1.0):
            raise ValueError(f"{self.action_id}: residual_drive must be in [0, 1], got {self.residual_drive}")
        if not (0.0 < self.p_effective <= 1.0):
            raise ValueError(f"{self.action_id}: p_effective must be in (0, 1], got {self.p_effective}")


@dataclass(frozen=True)
class FocalReadout:
    """不走公共浴缸的局灶体征、特异影像、症状或局部化验项。"""

    item_id: str
    kind: str  # "binary" | "continuous_up" | "continuous_down"
    p_present: float | None = None
    peak_range: RangeH | None = None
    fraction_affected: float = 1.0
    half_life_h: float = 24.0
    lag_h: float = 0.0

    def __post_init__(self) -> None:
        if self.kind == "binary":
            if self.p_present is None or not (0.0 < self.p_present < 1.0):
                raise ValueError(f"{self.item_id}: binary FocalReadout requires p_present in (0, 1)")
        elif self.kind in ("continuous_up", "continuous_down"):
            if self.peak_range is None:
                raise ValueError(f"{self.item_id}: {self.kind} requires peak_range")
            if not (0.0 < self.fraction_affected <= 1.0):
                raise ValueError(f"{self.item_id}: fraction_affected must be in (0, 1]")
        else:
            raise ValueError(f"{self.item_id}: invalid focal kind {self.kind!r}")


@dataclass(frozen=True)
class DiseaseCard:
    disease_id: str
    parent_group: str
    name_ja: str
    name_en: str
    vocab_version: str
    distilled_from: str
    driver_mode: str
    onset_window_h: RangeH           # persistent_lesion / self_limited 为相对就诊 t=0 的起病小时；exposure 为暴露后潜伏小时
    ramp_up_h: RangeH
    fire_decay_hl_h: RangeH          # 解除或自限后【上游病灶之火】熄灭的半衰期（下游化验按各自器官浴缸半衰期排空）
    plateau_h: RangeH | None = None  # self_limited 必填
    carryover_h: RangeH = RangeH(4.0, 24.0)  # exposure 停药后的残余惯性
    mechanism_box: DiseaseMechanismBox | None = None
    channel_drives: dict[str, RangeH] = field(default_factory=dict)
    action_effects: dict[str, ActionEffect] = field(default_factory=dict)
    focal_readouts: dict[str, FocalReadout] = field(default_factory=dict)
    unaffected: frozenset[str] = field(default_factory=frozenset)
    mechanism_summary: str = ""
    pathogen_distribution: dict[str, float] = field(default_factory=dict)
    context_priors: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.mechanism_box is None:
            compiled = DiseaseMechanismBox.from_simple_channel_ranges(
                {k: (v.low, v.high) for k, v in self.channel_drives.items()}
            )
            object.__setattr__(self, "mechanism_box", compiled)
        validated_pdist = _validate_pathogen_distribution(
            self.pathogen_distribution, f"{self.disease_id}.pathogen_distribution"
        )
        object.__setattr__(self, "pathogen_distribution", validated_pdist)
        validated_cp = _validate_context_priors(
            self.context_priors, f"{self.disease_id}.context_priors"
        )
        object.__setattr__(self, "context_priors", validated_cp)

    def context_prior_multiplier(self, item_id: str) -> float:
        """上流宿主背景・デバイス・曝露コンテキスト (Upstream host/device/exposure context) に対する事前オッズ倍率 RR を返す（未指定時は中立 1.0）。"""
        return float(self.context_priors.get(item_id, 1.0))

    def active_bathtub_items(self) -> frozenset[str]:
        """根据这张疾病卡神经网络盒激活的上游通道，自动推导哪些器官浴缸项受该病影响。"""
        assert self.mechanism_box is not None
        ch = self.mechanism_box.max_channel_drives()
        il6 = ch.get("il6_push", 0.0)
        ifna = ch.get("ifna_brake", 0.0)
        nec = ch.get("hepatocyte_necrosis", 0.0)
        bil = ch.get("biliary_stasis", 0.0)
        alv = ch.get("alveolar_shunt", 0.0)
        shk = ch.get("direct_shock", 0.0) or (1.0 if il6 > 1.0 or alv > 1.2 else 0.0)

        claimed: set[str] = set()
        if il6 > 0.02 or ifna > 0.02:
            claimed.update((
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
            ))
        if nec > 0.02 or bil > 0.02:
            claimed.update((
                "serum_alt",
                "serum_ast",
                "serum_ldh",
                "serum_ferritin",
            ))
        if bil > 0.15 or nec > 0.85:
            claimed.update((
                "serum_alkaline_phosphatase",
                "serum_gamma_glutamyl_transferase",
            ))
        if bil > 0.35 or nec > 0.85:
            claimed.update((
                "serum_bilirubin_total",
                "serum_bilirubin_direct",
            ))
        if nec > 0.35 or bil > 0.50:
            claimed.add("prothrombin_time_inr")
        if alv > 0.02:
            claimed.update((
                "oxygen_saturation",
                "arterial_pao2",
                "pao2_fio2_ratio",
                "respiratory_rate",
                "serum_ldh",
            ))
        if shk > 0.15:
            claimed.update((
                "heart_rate",
                "systolic_blood_pressure",
                "mean_arterial_pressure",
                "serum_lactate",
                "serum_creatinine",
                "blood_urea_nitrogen",
                "platelet_count",
                "prothrombin_time_inr",
                "serum_ldh",
            ))
        return frozenset(claimed)

    def active_systemic_coupled_items(self) -> frozenset[str]:
        """返回由上游 6 通道直接物理激发的公共非浴缸耦合读数（`diastolic_blood_pressure`、`shock`、重度肝壊死/重度肝内胆汁うっ滞 `gallbladder_wall_thickening`、およびサイトカイン随伴症状）。"""
        assert self.mechanism_box is not None
        ch = self.mechanism_box.max_channel_drives()
        il6 = ch.get("il6_push", 0.0)
        ifna = ch.get("ifna_brake", 0.0)
        nec = ch.get("hepatocyte_necrosis", 0.0)
        bil = ch.get("biliary_stasis", 0.0)
        alv = ch.get("alveolar_shunt", 0.0)
        shk = ch.get("direct_shock", 0.0) or (1.0 if il6 > 1.33 or alv > 1.53 or nec > 1.84 else 0.0)
        out: set[str] = set()
        if shk > 0.02 or il6 > 0.02:
            out.add("diastolic_blood_pressure")
        if shk > 0.02:
            out.add("shock")
        if nec > 0.85 or bil > 0.95:
            out.add("gallbladder_wall_thickening")
        if il6 > 0.02 or ifna > 0.02:
            out.update(CONSTITUTIONAL_INFLAMMATORY_ITEMS)
        return frozenset(out)

    def organ_bathtub_fraction_affected(self, item_id: str, is_vital: bool = False) -> float:
        assert self.mechanism_box is not None
        return channel_organ_fraction_affected(self.mechanism_box.max_channel_drives(), item_id, is_vital=is_vital)


def load_disease_card(path: str | Path, vocab: Vocab) -> DiseaseCard:
    """加载并严格校验疾病卡（强制要求神经网络权重盒 mechanism_box、报名表答全卷合同与禁止治疗偏好标签）。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    forbidden_hit = FORBIDDEN_CARD_KEYS & set(raw.keys())
    if forbidden_hit:
        raise ValueError(f"{path}: forbidden preference keys {sorted(forbidden_hit)}")

    disease_id = str(raw["disease_id"])
    name_ja = str(raw["name_ja"]).strip()
    name_en = str(raw["name_en"]).strip()
    if not name_ja or not name_en:
        raise ValueError(f"{disease_id}: both name_ja and name_en are required")

    driver_mode = str(raw["driver_mode"])
    if driver_mode not in DRIVER_MODES:
        raise ValueError(f"{disease_id}: driver_mode {driver_mode!r} not in {DRIVER_MODES}")

    timing = raw["timing_hours"]
    onset_key = "onset_lag_h" if driver_mode == "exposure" else "onset_window_h"
    onset_window_h = _parse_range(timing[onset_key], onset_key)
    ramp_up_h = _parse_range(timing["ramp_up_h"], "ramp_up_h")
    fire_decay_hl_h = _parse_range(timing["fire_decay_hl_h"], "fire_decay_hl_h")
    plateau_h = _parse_range(timing["plateau_h"], "plateau_h") if "plateau_h" in timing and timing["plateau_h"] is not None else None
    if driver_mode == "self_limited" and plateau_h is None:
        raise ValueError(f"{disease_id}: self_limited card requires timing_hours.plateau_h")
    carryover_h = _parse_range(timing.get("carryover_h", [4.0, 24.0]), "carryover_h")

    if "mechanism_box" not in raw:
        raise BoxFormatError(
            f"{disease_id} ({path}): missing required neural weight-space 'mechanism_box' (form='nn')"
        )
    mechanism_box = DiseaseMechanismBox.from_json(raw["mechanism_box"], where=f"{disease_id}.mechanism_box")
    max_ch = mechanism_box.max_channel_drives()
    channel_drives = {ch: RangeH(0.0, round(val, 4)) for ch, val in max_ch.items()}

    action_effects: dict[str, ActionEffect] = {}
    for act_id, spec in (raw.get("action_effects") or {}).items():
        action_effects[act_id] = ActionEffect(
            action_id=act_id,
            residual_drive=float(spec["residual_drive"]),
            p_effective=float(spec.get("p_effective", 0.90)),
            lag_h=float(spec.get("lag_h", 0.0)),
        )

    pathogen_distribution = _validate_pathogen_distribution(
        raw.get("pathogen_distribution"), f"{disease_id}.pathogen_distribution"
    )
    context_priors = _validate_context_priors(
        raw.get("context_priors"), f"{disease_id}.context_priors", vocab=vocab
    )

    v_ext_ids = set()
    if ORDERABLE_ASSAYS_PATH.exists():
        v_ext_ids = {r["id"] for r in json.loads(ORDERABLE_ASSAYS_PATH.read_text(encoding="utf-8")).get("items", [])}

    focal_readouts: dict[str, FocalReadout] = {}
    for item_id, fraw in (raw.get("focal_readouts") or {}).items():
        if item_id not in vocab.items:
            if item_id in v_ext_ids:
                continue
            raise ValueError(f"{disease_id}: focal_readout {item_id!r} not in vocab")
        if item_id in BATHTUB_SPECS:
            raise ValueError(
                f"{disease_id}: {item_id!r} is governed by the locked organ bathtub layer; drive it via mechanism_box instead of focal_readouts"
            )
        v_item = vocab.items[item_id]
        kind = str(fraw["kind"])
        if v_item.kind == "binary" and kind != "binary":
            raise ValueError(f"{disease_id}: vocab binary item {item_id!r} must use focal kind 'binary'")
        if v_item.kind == "continuous" and kind not in ("continuous_up", "continuous_down"):
            raise ValueError(f"{disease_id}: vocab continuous item {item_id!r} must use 'continuous_up' or 'continuous_down'")
        focal_readouts[item_id] = FocalReadout(
            item_id=item_id,
            kind=kind,
            p_present=float(fraw["p_present"]) if "p_present" in fraw and fraw["p_present"] is not None else None,
            peak_range=_parse_range(fraw["peak_range"], f"{item_id}.peak_range") if "peak_range" in fraw and fraw["peak_range"] is not None else None,
            fraction_affected=float(fraw.get("fraction_affected", 1.0)),
            half_life_h=float(fraw.get("half_life_h", 24.0)),
            lag_h=float(fraw.get("lag_h", 0.0)),
        )

    unaffected_raw = {u for u in (raw.get("unaffected") or []) if (u in vocab.items or u not in v_ext_ids)}
    unknown_unaff = unaffected_raw - set(vocab.items.keys())
    if unknown_unaff:
        raise ValueError(f"{disease_id}: unknown items in unaffected: {sorted(unknown_unaff)[:5]}")

    overlap_focal = set(focal_readouts.keys()) & unaffected_raw
    if overlap_focal:
        raise ValueError(f"{disease_id}: items in both focal_readouts and unaffected: {sorted(overlap_focal)}")

    # 报名表答全卷校验：非浴缸词表项必须全部在 focal_readouts ∪ unaffected 中表态！
    non_bathtub_vocab = set(vocab.items.keys()) - set(BATHTUB_SPECS.keys())
    covered_non_bathtub = set(focal_readouts.keys()) | (unaffected_raw - set(BATHTUB_SPECS.keys()))
    missing_items = non_bathtub_vocab - covered_non_bathtub
    if missing_items:
        raise ValueError(
            f"{disease_id}: registration contract violated — {len(missing_items)} non-bathtub vocab items missing (e.g. {sorted(missing_items)[:8]})"
        )

    return DiseaseCard(
        disease_id=disease_id,
        parent_group=str(raw.get("parent_group") or disease_id),
        name_ja=name_ja,
        name_en=name_en,
        vocab_version=str(raw.get("vocab_version", vocab.version)),
        distilled_from=str(raw.get("distilled_from", "")),
        driver_mode=driver_mode,
        onset_window_h=onset_window_h,
        ramp_up_h=ramp_up_h,
        fire_decay_hl_h=fire_decay_hl_h,
        plateau_h=plateau_h,
        carryover_h=carryover_h,
        mechanism_box=mechanism_box,
        channel_drives=channel_drives,
        action_effects=action_effects,
        focal_readouts=focal_readouts,
        unaffected=frozenset(unaffected_raw - set(BATHTUB_SPECS.keys())),
        mechanism_summary=str(raw.get("mechanism_summary", "")),
        pathogen_distribution=pathogen_distribution,
        context_priors=context_priors,
    )


def load_all_cards(cards_dir: str | Path, vocab: Vocab | None = None) -> dict[str, DiseaseCard]:
    v = vocab or load_v6_vocab()
    out: dict[str, DiseaseCard] = {}
    for p in sorted(Path(cards_dir).glob("*.json")):
        card = load_disease_card(p, v)
        out[card.disease_id] = card
    return out


# ---------------------------------------------------------------- 病人时间线（统一按小时）


@dataclass(frozen=True)
class V6Observation:
    item_id: str
    t_h: float
    value: float | None = None
    censor_rule: str | None = None  # None | "above" | "below"
    censor_threshold: float | None = None
    source_text: str = ""


@dataclass(frozen=True)
class V6Exposure:
    drug: str
    start_h: float
    stop_h: float | None = None
    source_text: str = ""


@dataclass(frozen=True)
class V6ActionEvent:
    action_id: str
    t_h: float
    source_text: str = ""


@dataclass(frozen=True)
class V6Patient:
    case_id: str
    observations: tuple[V6Observation, ...]
    exposures: tuple[V6Exposure, ...] = ()
    actions: tuple[V6ActionEvent, ...] = ()
    modifiers: HostModifiers = HostModifiers()
    now_h: float | None = None
    unmapped: tuple[tuple[str, Any, float], ...] = ()
    age_years: float | None = None
    reported_onset_h: float | None = None
    onset_inquired: bool = False
    exposure_inquired: bool = False

    def __post_init__(self) -> None:
        if self.reported_onset_h is not None:
            ro_f = float(self.reported_onset_h)
            if not math.isfinite(ro_f):
                raise ValueError(f"reported_onset_h must be finite, got {self.reported_onset_h!r}")
            object.__setattr__(self, "reported_onset_h", ro_f)
        object.__setattr__(self, "onset_inquired", bool(self.onset_inquired))
        object.__setattr__(self, "exposure_inquired", bool(self.exposure_inquired))
        has_ctx_obs = bool(
            self.observations
            and any(
                o.item_id in (_ESRD_CONTEXT_TOKENS | _CKD_CONTEXT_TOKENS | _DECOMP_CIRRHOSIS_TOKENS | _CIRRHOSIS_CONTEXT_TOKENS)
                and o.value is not None
                and float(o.value) >= 0.5
                for o in self.observations
            )
        )
        if self.modifiers == HostModifiers() and (has_ctx_obs or self.age_years is not None):
            object.__setattr__(
                self,
                "modifiers",
                derive_host_modifiers_from_context(self.observations, age_years=self.age_years),
            )
        elif self.age_years is not None and self.modifiers.age_years is None:
            pg = (
                geriatric_pyrexia_gain(self.age_years)
                if (self.modifiers.pyrexia_gain is None or abs(float(self.modifiers.pyrexia_gain) - 1.0) < 1e-9)
                else self.modifiers.pyrexia_gain
            )
            rc = (
                min(self.modifiers.renal_capacity, age_resting_renal_capacity(self.age_years))
                if abs(self.modifiers.renal_capacity - 1.0) < 1e-9
                else self.modifiers.renal_capacity
            )
            object.__setattr__(
                self,
                "modifiers",
                HostModifiers(
                    liver_capacity=self.modifiers.liver_capacity,
                    renal_capacity=rc,
                    tocilizumab_block=self.modifiers.tocilizumab_block,
                    antipyretic_block=self.modifiers.antipyretic_block,
                    z_amplitude=self.modifiers.z_amplitude,
                    age_years=float(self.age_years),
                    pyrexia_gain=pg,
                ),
            )
        elif self.age_years is None and self.modifiers.age_years is not None:
            object.__setattr__(self, "age_years", self.modifiers.age_years)

    def current_time_h(self) -> float:
        if self.now_h is not None:
            return self.now_h
        times = [o.t_h for o in self.observations] + [a.t_h for a in self.actions]
        return max(times) if times else 0.0

    def truncated(self, cutoff_h: float) -> V6Patient:
        obs = tuple(o for o in self.observations if o.t_h <= cutoff_h + 1e-9)
        acts = tuple(a for a in self.actions if a.t_h <= cutoff_h + 1e-9)
        exps = tuple(
            V6Exposure(
                e.drug,
                e.start_h,
                e.stop_h if (e.stop_h is not None and e.stop_h <= cutoff_h + 1e-9) else None,
                e.source_text,
            )
            for e in self.exposures
            if e.start_h <= cutoff_h + 1e-9
        )
        ro_trunc = (
            self.reported_onset_h
            if (self.reported_onset_h is not None and self.reported_onset_h <= cutoff_h + 1e-9)
            else None
        )
        return V6Patient(
            case_id=self.case_id,
            observations=obs,
            exposures=exps,
            actions=acts,
            modifiers=self.modifiers,
            now_h=cutoff_h,
            unmapped=tuple(u for u in self.unmapped if u[2] <= cutoff_h + 1e-9),
            age_years=self.age_years,
            reported_onset_h=ro_trunc,
            onset_inquired=self.onset_inquired,
            exposure_inquired=self.exposure_inquired,
        )


_ESRD_CONTEXT_TOKENS: frozenset[str] = frozenset((
    "hemodialysis_access_present",
    "end_stage_renal_disease",
    "esrd",
    "maintenance_hemodialysis",
    "chronic_hemodialysis",
    "hemodialysis_dependent",
))
_CKD_CONTEXT_TOKENS: frozenset[str] = frozenset((
    "chronic_kidney_disease",
    "ckd",
    "chronic_renal_failure",
    "chronic_renal_insufficiency",
))
_DECOMP_CIRRHOSIS_TOKENS: frozenset[str] = frozenset((
    "decompensated_cirrhosis",
    "child_pugh_c_cirrhosis",
))
_CIRRHOSIS_CONTEXT_TOKENS: frozenset[str] = frozenset((
    "cirrhosis",
    "compensated_cirrhosis",
    "liver_cirrhosis",
    "chronic_liver_disease",
    "hepatic_cirrhosis",
))


def _extract_patient_age_years(
    raw_case: dict[str, Any] | None = None,
    raw_modifiers: dict[str, Any] | None = None,
) -> float | None:
    """症例JSONの `demographics.age` / `patient.age` / `age` / `modifiers.age` から年齢（歳）を安全に抽出する。"""
    import re

    candidates: list[Any] = []
    if isinstance(raw_case, dict):
        for blk_key in ("demographics", "patient", "patient_demographics"):
            blk = raw_case.get(blk_key)
            if isinstance(blk, dict):
                candidates.extend((blk.get("age"), blk.get("age_years")))
        candidates.extend((raw_case.get("age"), raw_case.get("age_years")))
    if isinstance(raw_modifiers, dict):
        candidates.extend((raw_modifiers.get("age"), raw_modifiers.get("age_years")))

    for val in candidates:
        if val is None or isinstance(val, bool):
            continue
        if isinstance(val, (int, float)):
            af = float(val)
            if math.isfinite(af) and 0.0 <= af <= 130.0:
                return af
        elif isinstance(val, str):
            m = re.match(r"^\s*(\d+(?:\.\d+)?)", val)
            if m:
                af = float(m.group(1))
                if 0.0 <= af <= 130.0:
                    return af
    return None


def derive_host_modifiers_from_context(
    observations: tuple[V6Observation, ...],
    vocab: Vocab | None = None,
    unmapped_axes: tuple[str, ...] = (),
    raw_modifiers: dict[str, Any] | None = None,
    raw_case: dict[str, Any] | None = None,
    age_years: float | None = None,
) -> HostModifiers:
    """从病例基线宿主背景（`category == 'context'` 词表项、`demographics.age`、显式 `modifiers` 或基线慢性肾/肝病背景轴）因果投射 `HostModifiers`：
    - 透析用バスキュラーアクセス / Hemodialysis access (`hemodialysis_access_present = 1`, 基线存在) -> `renal_capacity = 0.08` (维持血液透析慢性排泄底子)；
    - 慢性腎臓病 / Chronic kidney disease (`chronic_kidney_disease`) -> `renal_capacity = 0.42`；
    - 肝硬変 / Cirrhosis (`cirrhosis` / `decompensated_cirrhosis`) -> `liver_capacity = 2/3` 或 `1/3`；
    - 高齢者生理投射 (`demographics.age >= 65`) -> 視床下部発熱応答ゲイン `pyrexia_gain` 滑らか鈍麻 + 生理的安静時 `renal_capacity` 微調整。
    """
    liver_cap = 1.0
    renal_cap = 1.0
    toci_blk = 0.0
    apyr_blk = 0.0
    explicit_pyrexia_gain: float | None = None
    resolved_age = age_years if age_years is not None else _extract_patient_age_years(raw_case, raw_modifiers)

    if isinstance(raw_modifiers, dict):
        if "liver_capacity" in raw_modifiers and raw_modifiers["liver_capacity"] is not None:
            liver_cap = min(liver_cap, float(raw_modifiers["liver_capacity"]))
        if "renal_capacity" in raw_modifiers and raw_modifiers["renal_capacity"] is not None:
            renal_cap = min(renal_cap, float(raw_modifiers["renal_capacity"]))
        if "tocilizumab_block" in raw_modifiers and raw_modifiers["tocilizumab_block"] is not None:
            toci_blk = max(toci_blk, float(raw_modifiers["tocilizumab_block"]))
        if "antipyretic_block" in raw_modifiers and raw_modifiers["antipyretic_block"] is not None:
            apyr_blk = max(apyr_blk, float(raw_modifiers["antipyretic_block"]))
        if "pyrexia_gain" in raw_modifiers and raw_modifiers["pyrexia_gain"] is not None:
            explicit_pyrexia_gain = float(raw_modifiers["pyrexia_gain"])

        liver_grade = str((raw_modifiers.get("liver") or {}).get("grade", "none")).lower() if isinstance(raw_modifiers.get("liver"), dict) else ""
        liver_map = {
            "cirrhosis_compensated": 2.0 / 3.0,
            "compensated_cirrhosis": 2.0 / 3.0,
            "cirrhosis": 2.0 / 3.0,
            "cirrhosis_decompensated": 1.0 / 3.0,
            "decompensated_cirrhosis": 1.0 / 3.0,
            "acute_liver_failure": 0.0,
        }
        if liver_grade in liver_map:
            liver_cap = min(liver_cap, liver_map[liver_grade])

        renal_grade = str((raw_modifiers.get("renal") or {}).get("grade", "none")).lower() if isinstance(raw_modifiers.get("renal"), dict) else ""
        renal_map = {
            "ckd": 0.42,
            "ckd_moderate": 0.48,
            "ckd_severe": 0.25,
            "esrd": 0.08,
            "hemodialysis": 0.08,
            "maintenance_hemodialysis": 0.08,
        }
        if renal_grade in renal_map:
            renal_cap = min(renal_cap, renal_map[renal_grade])

        if isinstance(raw_modifiers.get("tocilizumab"), dict) and raw_modifiers["tocilizumab"].get("on") is True:
            toci_blk = 1.0

    obs_ts = [o.t_h for o in observations]
    baseline_cutoff_h = max(0.0, min(obs_ts)) + 1e-9 if obs_ts else 0.0
    for o in observations:
        if o.t_h > baseline_cutoff_h or o.value is None or float(o.value) < 0.5:
            continue
        if vocab is not None and o.item_id in vocab.items and vocab.items[o.item_id].category != "context":
            continue
        tok = o.item_id.strip().lower()
        if tok in _ESRD_CONTEXT_TOKENS:
            renal_cap = min(renal_cap, 0.08)
        elif tok in _CKD_CONTEXT_TOKENS:
            renal_cap = min(renal_cap, 0.42)
        elif tok in _DECOMP_CIRRHOSIS_TOKENS:
            liver_cap = min(liver_cap, 1.0 / 3.0)
        elif tok in _CIRRHOSIS_CONTEXT_TOKENS:
            liver_cap = min(liver_cap, 2.0 / 3.0)

    positive_ctx_tokens: set[str] = set()
    if isinstance(raw_case, dict):
        for sec in ("context_observations", "observations", "presenting_symptoms", "additional_presentation_evidence"):
            sec_list = raw_case.get(sec)
            if not isinstance(sec_list, list):
                continue
            for entry in sec_list:
                if not isinstance(entry, dict) or entry.get("use_in_ranking") is False:
                    continue
                d_val = float(entry.get("day", entry.get("time_day", 0.0)) or 0.0)
                if d_val * 24.0 > baseline_cutoff_h:
                    continue
                ax = str(entry.get("axis_id") or entry.get("mapped_axis_id") or "").strip().lower()
                val = entry.get("value")
                is_pos = (val is True) or (isinstance(val, (int, float)) and float(val) >= 0.5) or (
                    isinstance(val, str) and val.strip().lower() in ("present", "positive", "yes", "true")
                )
                if ax and is_pos:
                    positive_ctx_tokens.add(ax)
    elif unmapped_axes:
        positive_ctx_tokens.update(str(a).strip().lower() for a in unmapped_axes)

    for tok in positive_ctx_tokens:
        if tok in _ESRD_CONTEXT_TOKENS:
            renal_cap = min(renal_cap, 0.08)
        elif tok in _CKD_CONTEXT_TOKENS:
            renal_cap = min(renal_cap, 0.42)
        elif tok in _DECOMP_CIRRHOSIS_TOKENS:
            liver_cap = min(liver_cap, 1.0 / 3.0)
        elif tok in _CIRRHOSIS_CONTEXT_TOKENS:
            liver_cap = min(liver_cap, 2.0 / 3.0)

    if resolved_age is not None:
        renal_cap = min(renal_cap, age_resting_renal_capacity(resolved_age))
    eff_pyrexia_gain = (
        explicit_pyrexia_gain if explicit_pyrexia_gain is not None else geriatric_pyrexia_gain(resolved_age)
    )

    return HostModifiers(
        liver_capacity=min(max(liver_cap, 0.0), 1.0),
        renal_capacity=min(max(renal_cap, 0.05), 1.5),
        tocilizumab_block=min(max(toci_blk, 0.0), 1.0),
        antipyretic_block=min(max(apyr_blk, 0.0), 1.0),
        age_years=resolved_age,
        pyrexia_gain=min(max(eff_pyrexia_gain, 0.50), 1.25),
    )


def load_patient_from_case_json(
    path: str | Path,
    vocab: Vocab | None = None,
    cutoff_day: float | None = None,
) -> V6Patient:
    """兼容加载两类真实文献病例：
    1. research/liver_slice/cases、research/infection_family/cases(_blind2) 等多指标按天轨迹病例；
    2. experiments/crp_greybox/corpus/ 下的按小时序列 CRP + 用药修饰病例。
    """
    v = vocab or load_v6_vocab()
    p_path = Path(path)
    raw = json.loads(p_path.read_text(encoding="utf-8"))

    # 格式 B：CRP greybox 小时级语料（含 crp_series）
    if "crp_series" in raw and isinstance(raw["crp_series"], list):
        # 将第一条 CRP 记录的时刻对齐为就诊原点 t_h = 0.0（保留相对起病偏移供核查，不泄漏真值）
        pts = sorted(raw["crp_series"], key=lambda r: float(r["hours_since_onset"]))
        t_ref = float(pts[0]["hours_since_onset"]) if pts else 0.0
        obs_list: list[V6Observation] = []
        for pt in pts:
            th = float(pt["hours_since_onset"]) - t_ref
            if cutoff_day is not None and th > cutoff_day * 24.0 + 1e-9:
                continue
            obs_list.append(
                V6Observation(
                    item_id="serum_crp",
                    t_h=th,
                    value=float(pt["mg_per_L"]),
                    source_text=f"{pt.get('raw_value')} {pt.get('raw_unit')} @ {pt.get('location', '')}",
                )
            )
        acts_list: list[V6ActionEvent] = []
        toci_on = bool((raw.get("modifiers") or {}).get("tocilizumab", {}).get("on") is True)
        for tr in raw.get("treatments") or []:
            st = tr.get("start_hours_since_onset")
            if st is None:
                continue
            th = float(st) - t_ref
            if cutoff_day is not None and th > cutoff_day * 24.0 + 1e-9:
                continue
            kind = str(tr.get("kind", ""))
            if kind == "antibiotic":
                acts_list.append(V6ActionEvent("start_antibiotics", th, str(tr.get("name_en", ""))))
            elif kind == "antiviral":
                acts_list.append(V6ActionEvent("start_antivirals", th, str(tr.get("name_en", ""))))
            elif kind == "steroid":
                acts_list.append(V6ActionEvent("start_corticosteroids", th, str(tr.get("name_en", ""))))
            elif kind == "tocilizumab" and th <= 0.0:
                toci_on = True

        liver_grade = str((raw.get("modifiers") or {}).get("liver", {}).get("grade", "none"))
        liver_map = {
            "none": 1.0,
            "not_mentioned": 1.0,
            "cirrhosis_compensated": 2.0 / 3.0,
            "cirrhosis_decompensated": 1.0 / 3.0,
            "acute_liver_failure": 0.0,
        }
        age_crp = _extract_patient_age_years(raw, raw.get("modifiers") if isinstance(raw.get("modifiers"), dict) else None)
        mods = HostModifiers(
            liver_capacity=liver_map.get(liver_grade, 1.0),
            tocilizumab_block=1.0 if toci_on else 0.0,
            age_years=age_crp,
        )
        now_h = cutoff_day * 24.0 if cutoff_day is not None else (max(o.t_h for o in obs_list) if obs_list else 0.0)
        return V6Patient(
            case_id=str(raw.get("case_id") or p_path.stem),
            observations=tuple(obs_list),
            actions=tuple(acts_list),
            modifiers=mods,
            now_h=now_h,
            age_years=age_crp,
        )

    # 格式 A：多指标按天病例（通过 engine.adapter.load_case 走统一词表与单位换算）
    legacy = load_legacy_case(p_path, v, now_day=cutoff_day)
    v6_obs: list[V6Observation] = []
    for o in legacy.observations:
        th = float(o.day) * 24.0
        if o.censor is not None:
            c_rule, c_thr = o.censor
            v6_obs.append(
                V6Observation(
                    item_id=o.item,
                    t_h=th,
                    value=None,
                    censor_rule=str(c_rule),
                    censor_threshold=float(c_thr),
                    source_text=o.source_text,
                )
            )
        else:
            v6_obs.append(
                V6Observation(
                    item_id=o.item,
                    t_h=th,
                    value=float(o.value),
                    source_text=o.source_text,
                )
            )
    v6_exps = tuple(
        V6Exposure(
            drug=e.drug,
            start_h=float(e.start_day) * 24.0,
            stop_h=float(e.stop_day) * 24.0 if e.stop_day is not None else None,
            source_text=e.source_text,
        )
        for e in legacy.exposures
    )
    resolved_acts_list: list[V6ActionEvent] = []
    seen_act_keys: set[tuple[str, float, str]] = set()
    for a in legacy.actions:
        canon_aid = resolve_v6_action_id(a.action_id)
        if canon_aid is None:
            continue
        th_a = float(a.day) * 24.0
        stxt_a = str(a.source_text or "")
        dedup_k = (canon_aid, round(th_a, 4), stxt_a)
        if dedup_k not in seen_act_keys:
            seen_act_keys.add(dedup_k)
            resolved_acts_list.append(V6ActionEvent(action_id=canon_aid, t_h=th_a, source_text=stxt_a))
    v6_acts = tuple(resolved_acts_list)
    v6_unmapped = tuple((str(u), "", 0.0) for u in legacy.unmapped)
    derived_mods = derive_host_modifiers_from_context(
        tuple(v6_obs),
        vocab=v,
        unmapped_axes=tuple(str(u) for u in legacy.unmapped),
        raw_modifiers=raw.get("modifiers") if isinstance(raw.get("modifiers"), dict) else None,
        raw_case=raw,
    )
    raw_so = raw.get("symptom_onset_day")
    reported_onset_h: float | None = None
    onset_inquired = False
    if isinstance(raw_so, (int, float)) and not isinstance(raw_so, bool) and math.isfinite(float(raw_so)):
        ro_h = float(raw_so) * 24.0
        non_neg_obs_ts = [o.t_h for o in v6_obs if o.t_h >= -1e-9]
        first_non_neg_obs_h = (
            min(non_neg_obs_ts)
            if non_neg_obs_ts
            else (min(o.t_h for o in v6_obs) if v6_obs else 0.0)
        )
        if ro_h <= first_non_neg_obs_h + 1e-6:
            reported_onset_h = ro_h
            onset_inquired = True
    exposure_inquired = bool(v6_exps)

    pat = V6Patient(
        case_id=legacy.case_id,
        observations=tuple(v6_obs),
        exposures=v6_exps,
        actions=v6_acts,
        modifiers=derived_mods,
        now_h=float(legacy.now()) * 24.0,
        unmapped=v6_unmapped,
        age_years=derived_mods.age_years,
        reported_onset_h=reported_onset_h,
        onset_inquired=onset_inquired,
        exposure_inquired=exposure_inquired,
    )
    if cutoff_day is not None:
        return pat.truncated(float(cutoff_day) * 24.0)
    return pat
