"""V6 第一性原理抗菌薬薬理学・スペクトラム被覆率・ベイズ起炎菌事後推論モジュール
（First-Principles Antimicrobial Pharmacology & Bayesian Pathogen Posterior）。

設計原則（ゼロパッチ規律 / Strict Zero-Patch Principle）：
1. 疾患名や薬剤名に対する `if disease == ...: pick drug` のようなハードコード分岐・推奨ラベル（`first_line` 等）を一切持たない。
2. 全ての抗菌薬（抗菌薬 / Antimicrobial agents）は、客観的な 8 菌群に対する抗菌活性ベクトル `spectrum`（MIC・組織移行性に基づく有効率）と
   生態学的耐性誘導・副作用コスト `stewardship_harm`（狭域 -> 広域カルバペネム）のみで定義される。
3. 疾患カード側が持つ解剖学的起炎菌事前分布 `pathogen_distribution` に対し、迅速抗原検査・グラム染色菌血症所見・先行抗菌薬の 48h 治療不応を
   ベイズ更新（`infer_pathogen_posterior`）することで、狭域薬の不応による耐性菌群（腸球菌・嫌気性菌・ESBL/AmpC 等）へのシフトや、
   培養感受性確定後の狭域薬（セファゾリン / Cefazolin 等）への De-escalation が純粋な期待損失最小化から自然に創発する。
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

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

MICROBE_GROUPS: dict[str, tuple[str, str]] = {
    "gpc_streptococci_mssa": (
        "肺炎球菌・連鎖球菌・MSSA",
        "S. pneumoniae, streptococci & MSSA",
    ),
    "enterococcus_faecalis": (
        "腸球菌（Enterococcus属）",
        "Enterococcus spp. (E. faecalis)",
    ),
    "oral_biliary_anaerobes": (
        "嫌気性菌（Bacteroides・口腔内嫌気性菌）",
        "Enteric & oral anaerobes (Bacteroides spp.)",
    ),
    "respiratory_gnr_haemophilus_moraxella": (
        "呼吸器グラム陰性菌（インフルエンザ菌・モラクセラ）",
        "H. influenzae & M. catarrhalis",
    ),
    "enteric_gnr_susceptible": (
        "感受性腸内細菌目（大腸菌 E. coli・クレブシエラ Klebsiella等）",
        "Susceptible Enterobacterales (E. coli, Klebsiella)",
    ),
    "enteric_gnr_esbl_ampc": (
        "ESBL・AmpC産生耐性腸内細菌目",
        "ESBL or AmpC Enterobacterales",
    ),
    "nonfermenter_pseudomonas": (
        "緑膿菌等ブドウ糖非発酵菌",
        "Pseudomonas aeruginosa & non-fermenters",
    ),
    "atypical_intracellular": (
        "非定型細胞内病原体（レジオネラ・マイコプラズマ等）",
        "Atypical intracellular pathogens (Legionella, Mycoplasma)",
    ),
}


@dataclass(frozen=True)
class AntimicrobialAgentSpec:
    agent_id: str
    name_ja: str
    name_en: str
    short_code: str
    parent_action_id: str  # "start_betalactam_antibiotics" | "start_atypical_coverage"
    stewardship_harm: float
    spectrum: dict[str, float]


ANTIMICROBIAL_AGENTS: dict[str, AntimicrobialAgentSpec] = {
    "benzylpenicillin": AntimicrobialAgentSpec(
        agent_id="benzylpenicillin",
        name_ja="ベンジルペニシリン・アンピシリン（ペニシリン系：PCG/ABPC）",
        name_en="Benzylpenicillin or ampicillin (narrow-spectrum penicillin, PCG/ABPC)",
        short_code="PCG/ABPC",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.072,
        spectrum={
            "gpc_streptococci_mssa": 0.74,
            "enterococcus_faecalis": 0.85,
            "oral_biliary_anaerobes": 0.50,
            "respiratory_gnr_haemophilus_moraxella": 0.22,
            "enteric_gnr_susceptible": 0.08,
            "enteric_gnr_esbl_ampc": 0.00,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.00,
        },
    ),
    "cefazolin": AntimicrobialAgentSpec(
        agent_id="cefazolin",
        name_ja="セファゾリン（第1世代セフェム：CEZ）",
        name_en="Cefazolin (1st-gen cephalosporin, CEZ)",
        short_code="CEZ",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.082,
        spectrum={
            "gpc_streptococci_mssa": 0.92,
            "enterococcus_faecalis": 0.00,
            "oral_biliary_anaerobes": 0.05,
            "respiratory_gnr_haemophilus_moraxella": 0.25,
            "enteric_gnr_susceptible": 0.78,
            "enteric_gnr_esbl_ampc": 0.00,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.00,
        },
    ),
    "ampicillin_sulbactam": AntimicrobialAgentSpec(
        agent_id="ampicillin_sulbactam",
        name_ja="スルバクタム・アンピシリン（SBT/ABPC）",
        name_en="Ampicillin-sulbactam (SBT/ABPC)",
        short_code="SBT/ABPC",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.104,
        spectrum={
            "gpc_streptococci_mssa": 0.95,
            "enterococcus_faecalis": 0.94,
            "oral_biliary_anaerobes": 0.90,
            "respiratory_gnr_haemophilus_moraxella": 0.90,
            "enteric_gnr_susceptible": 0.72,
            "enteric_gnr_esbl_ampc": 0.08,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.00,
        },
    ),
    "cefmetazole": AntimicrobialAgentSpec(
        agent_id="cefmetazole",
        name_ja="セフメタゾール（セファマイシン系：CMZ）",
        name_en="Cefmetazole (cephamycin, CMZ)",
        short_code="CMZ",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.105,
        spectrum={
            "gpc_streptococci_mssa": 0.76,
            "enterococcus_faecalis": 0.00,
            "oral_biliary_anaerobes": 0.88,
            "respiratory_gnr_haemophilus_moraxella": 0.80,
            "enteric_gnr_susceptible": 0.94,
            "enteric_gnr_esbl_ampc": 0.78,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.00,
        },
    ),
    "ceftriaxone": AntimicrobialAgentSpec(
        agent_id="ceftriaxone",
        name_ja="セフトリアキソン（第3世代セフェム：CTRX）",
        name_en="Ceftriaxone (3rd-gen cephalosporin, CTRX)",
        short_code="CTRX",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.106,
        spectrum={
            "gpc_streptococci_mssa": 0.96,
            "enterococcus_faecalis": 0.00,
            "oral_biliary_anaerobes": 0.25,
            "respiratory_gnr_haemophilus_moraxella": 0.97,
            "enteric_gnr_susceptible": 0.95,
            "enteric_gnr_esbl_ampc": 0.03,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.00,
        },
    ),
    "cefepime": AntimicrobialAgentSpec(
        agent_id="cefepime",
        name_ja="セフェピム（第4世代セフェム：CFPM）",
        name_en="Cefepime (4th-gen cephalosporin, CFPM)",
        short_code="CFPM",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.135,
        spectrum={
            "gpc_streptococci_mssa": 0.95,
            "enterococcus_faecalis": 0.00,
            "oral_biliary_anaerobes": 0.15,
            "respiratory_gnr_haemophilus_moraxella": 0.97,
            "enteric_gnr_susceptible": 0.97,
            "enteric_gnr_esbl_ampc": 0.55,
            "nonfermenter_pseudomonas": 0.88,
            "atypical_intracellular": 0.00,
        },
    ),
    "piperacillin_tazobactam": AntimicrobialAgentSpec(
        agent_id="piperacillin_tazobactam",
        name_ja="タゾバクタム・ピペラシリン（広域ペニシリン配合剤：TAZ/PIPC）",
        name_en="Piperacillin-tazobactam (TAZ/PIPC)",
        short_code="TAZ/PIPC",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.144,
        spectrum={
            "gpc_streptococci_mssa": 0.95,
            "enterococcus_faecalis": 0.95,
            "oral_biliary_anaerobes": 0.96,
            "respiratory_gnr_haemophilus_moraxella": 0.97,
            "enteric_gnr_susceptible": 0.96,
            "enteric_gnr_esbl_ampc": 0.68,
            "nonfermenter_pseudomonas": 0.90,
            "atypical_intracellular": 0.00,
        },
    ),
    "meropenem": AntimicrobialAgentSpec(
        agent_id="meropenem",
        name_ja="メロペネム（カルバペネム系：MEPM）",
        name_en="Meropenem (carbapenem, MEPM)",
        short_code="MEPM",
        parent_action_id="start_betalactam_antibiotics",
        stewardship_harm=0.185,
        spectrum={
            "gpc_streptococci_mssa": 0.96,
            "enterococcus_faecalis": 0.55,
            "oral_biliary_anaerobes": 0.98,
            "respiratory_gnr_haemophilus_moraxella": 0.99,
            "enteric_gnr_susceptible": 0.99,
            "enteric_gnr_esbl_ampc": 0.98,
            "nonfermenter_pseudomonas": 0.92,
            "atypical_intracellular": 0.00,
        },
    ),
    "azithromycin": AntimicrobialAgentSpec(
        agent_id="azithromycin",
        name_ja="アジスロマイシン（マクロライド系：AZM）",
        name_en="Azithromycin (macrolide, AZM)",
        short_code="AZM",
        parent_action_id="start_atypical_coverage",
        stewardship_harm=0.095,
        spectrum={
            "gpc_streptococci_mssa": 0.35,
            "enterococcus_faecalis": 0.00,
            "oral_biliary_anaerobes": 0.00,
            "respiratory_gnr_haemophilus_moraxella": 0.60,
            "enteric_gnr_susceptible": 0.00,
            "enteric_gnr_esbl_ampc": 0.00,
            "nonfermenter_pseudomonas": 0.00,
            "atypical_intracellular": 0.93,
        },
    ),
    "levofloxacin": AntimicrobialAgentSpec(
        agent_id="levofloxacin",
        name_ja="レボフロキサシン・ラスクフロキサシン（ニューキノロン系：LVFX/LSFX）",
        name_en="Levofloxacin / respiratory fluoroquinolone (LVFX/LSFX)",
        short_code="LVFX",
        parent_action_id="start_atypical_coverage",
        stewardship_harm=0.126,
        spectrum={
            "gpc_streptococci_mssa": 0.90,
            "enterococcus_faecalis": 0.30,
            "oral_biliary_anaerobes": 0.15,
            "respiratory_gnr_haemophilus_moraxella": 0.96,
            "enteric_gnr_susceptible": 0.74,
            "enteric_gnr_esbl_ampc": 0.25,
            "nonfermenter_pseudomonas": 0.70,
            "atypical_intracellular": 0.97,
        },
    ),
}

_AGENT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("cefazolin", re.compile(r"\b(?:cefazolin|cephazolin|cez)\b", re.IGNORECASE)),
    (
        "ampicillin_sulbactam",
        re.compile(
            r"\b(?:ampicillin[-/\s]+sulbactam|sulbactam[-/\s]+ampicillin|amoxicillin[-/\s]+clavulanate|sbt/abpc|unasyn)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "benzylpenicillin",
        re.compile(
            r"\b(?:benzylpenicillin|penicillin\s*g|penicillin(?![-/\s]*(?:ase|amine))|ampicillin(?![-/\s]*sulbactam)|amoxicillin(?![-/\s]*clavulanate)|pcg)\b",
            re.IGNORECASE,
        ),
    ),
    ("cefmetazole", re.compile(r"\b(?:cefmetazole|cmz)\b", re.IGNORECASE)),
    ("ceftriaxone", re.compile(r"\b(?:ceftriaxone|cefotaxime|ctrx)\b", re.IGNORECASE)),
    ("cefepime", re.compile(r"\b(?:cefepime|cfpm)\b", re.IGNORECASE)),
    (
        "piperacillin_tazobactam",
        re.compile(
            r"\b(?:piperacillin[-/\s]+tazobactam|tazobactam[-/\s]+piperacillin|piperacillin|tazobactam|taz/pipc|pip/tazo)\b",
            re.IGNORECASE,
        ),
    ),
    ("meropenem", re.compile(r"\b(?:meropenem|imipenem|doripenem|ertapenem|mepm)\b", re.IGNORECASE)),
    ("azithromycin", re.compile(r"\b(?:azithromycin|clarithromycin|erythromycin|azm|cam)\b", re.IGNORECASE)),
    (
        "levofloxacin",
        re.compile(
            r"\b(?:levofloxacin|lascufloxacin|moxifloxacin|garenoxacin|ciprofloxacin|lvfx|lsfx|mxfx)\b",
            re.IGNORECASE,
        ),
    ),
)

_REPLACED_WITH_RE = re.compile(
    r"(?<!de-)(?<!de)\b(?:was\s+replaced\s+(?:with|by)|switched\s+to|escalated\s+to)\s+([^.;]+)",
    re.IGNORECASE,
)
_DEESCALATED_TO_RE = re.compile(
    r"^(.+?)\b(?:was\s+de-?escalated\s+to|later\s+de-?escalated\s+to)\b",
    re.IGNORECASE,
)


def compute_regimen_spectrum(agent_ids: Sequence[str]) -> dict[str, float]:
    """複数抗菌薬併用時の 8 菌群に対する Noisy-OR 被覆スペクトラム `1 - prod_a (1 - S[a, m])` を計算する。"""
    valid = [ANTIMICROBIAL_AGENTS[a] for a in agent_ids if a in ANTIMICROBIAL_AGENTS]
    if not valid:
        return {m: 0.0 for m in MICROBE_GROUP_IDS}
    out: dict[str, float] = {}
    for m in MICROBE_GROUP_IDS:
        surv = 1.0
        for spec in valid:
            surv *= 1.0 - float(spec.spectrum.get(m, 0.0))
        out[m] = 1.0 - surv
    return out


def compute_regimen_coverage(pathogen_post: dict[str, float], agent_ids: Sequence[str]) -> float:
    """起炎菌分布 `pathogen_post` に対する抗菌薬レジメン `agent_ids` の期待微生物学的カバー率 ∈ [0, 1] を計算する。"""
    if not pathogen_post:
        return 0.0
    reg_spec = compute_regimen_spectrum(agent_ids)
    return float(sum(float(pathogen_post.get(m, 0.0)) * reg_spec[m] for m in MICROBE_GROUP_IDS))


def resolve_agents_from_action(action_id: str, source_text: str = "") -> tuple[str, ...]:
    """症例原文 `source_text` から具体的な一般名・略号を解析し、`action_id` クラスと整合する `agent_id` タプルを返す。"""
    if action_id not in ("start_antibiotics", "start_betalactam_antibiotics", "start_atypical_coverage"):
        return ()
    text = (source_text or "").strip()
    if not text:
        return ()

    # 「A was de-escalated to B」では初期投与薬 A を抽出し、「A was replaced with B」では新規開始薬 B を優先
    m_deesc = _DEESCALATED_TO_RE.search(text)
    if m_deesc:
        focus_text = m_deesc.group(1)
    else:
        m_rep = _REPLACED_WITH_RE.search(text)
        focus_text = m_rep.group(1) if m_rep else text

    hits: list[tuple[int, str]] = []
    for aid, pat in _AGENT_PATTERNS:
        spec = ANTIMICROBIAL_AGENTS[aid]
        if action_id != "start_antibiotics" and spec.parent_action_id != action_id:
            continue
        m = pat.search(focus_text)
        if m:
            hits.append((m.start(), aid))

    if not hits and focus_text != text:
        for aid, pat in _AGENT_PATTERNS:
            spec = ANTIMICROBIAL_AGENTS[aid]
            if action_id != "start_antibiotics" and spec.parent_action_id != action_id:
                continue
            m = pat.search(text)
            if m:
                hits.append((m.start(), aid))

    hits.sort(key=lambda t: t[0])
    return tuple(aid for _, aid in hits)


def routine_culturable_fraction(pathogen_dist: dict[str, float] | None) -> float:
    """標準一般血液培養ボトル（好気・嫌気液体培地）で発育可能な細胞外・通性細菌群の事前質量合計を返す。
    非定型細胞内病原体（`atypical_intracellular`: レジオネラ・マイコプラズマ等、BCYE等の特殊培地必須）およびウイルス（空辞書）は 0.0。
    """
    if not pathogen_dist:
        return 0.0
    return float(sum(max(float(v), 0.0) for g, v in pathogen_dist.items() if g != "atypical_intracellular"))


_RESISTANCE_CONTEXT_KEYS: frozenset[str] = frozenset((
    "recent_antibiotic_exposure",
    "indwelling_urinary_catheter_present",
    "recent_surgery_instrumentation",
    "central_venous_catheter_present",
    "immunosuppression",
    "solid_organ_transplant",
))


def infer_pathogen_posterior(
    pathogen_prior: dict[str, float],
    observations: Sequence[Any],
    failed_agent_ids: Sequence[str] = (),
    pan_susceptible_isolated: bool = False,
    context_flags: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """解剖学的起炎菌事前分布 `pathogen_prior` を、宿主デバイス・抗菌薬曝露背景 (`context_flags`)・迅速抗原・グラム陰性菌血症・先行薬48h治療不応・感受性確定でベイズ更新する。"""
    if not pathogen_prior:
        return {}
    prior_total = sum(max(float(v), 0.0) for v in pathogen_prior.values())
    if prior_total <= 1e-12:
        return {}

    p_anat: dict[str, float] = {m: max(float(pathogen_prior.get(m, 0.0)), 0.0) / prior_total for m in MICROBE_GROUP_IDS}
    w: dict[str, float] = dict(p_anat)

    # 同一検査の複数記録および観測列内の宿主コンテキスト項目を統合
    assay_polarity: dict[str, float] = {}
    eff_ctx: dict[str, float] = {}
    for obs in observations:
        iid = getattr(obs, "item_id", "")
        val = getattr(obs, "value", None)
        if val is None:
            continue
        if iid in _RESISTANCE_CONTEXT_KEYS:
            pol_c = 1.0 if float(val) >= 0.5 else 0.0
            prev_c = eff_ctx.get(iid)
            eff_ctx[iid] = max(prev_c, pol_c) if prev_c is not None else pol_c
            continue
        if iid not in (
            "pneumococcal_rapid_antigen",
            "legionella_urinary_antigen",
            "gram_negative_bacteremia",
            "blood_culture_positivity",
        ):
            continue
        pol = 1.0 if float(val) >= 0.5 else 0.0
        prev = assay_polarity.get(iid)
        assay_polarity[iid] = max(prev, pol) if prev is not None else pol

    if context_flags is not None:
        for ck, cv in context_flags.items():
            cks = str(ck)
            if cks in _RESISTANCE_CONTEXT_KEYS and cv is not None:
                eff_ctx[cks] = float(cv)

    # 0. 上流宿主・デバイス・先行抗菌薬曝露履歴による耐性菌スペクトラム事前ドリフト（解剖学的存在確率 p > 0.005 の菌群のみ）
    if eff_ctx.get("recent_antibiotic_exposure", 0.0) >= 0.5:
        # 最近の抗菌薬使用 / Recent antibiotic exposure -> ESBL/AmpC産生耐性腸内細菌目・緑膿菌等ブドウ糖非発酵菌・腸球菌へ 1.85x シフト
        for m in ("enteric_gnr_esbl_ampc", "nonfermenter_pseudomonas", "enterococcus_faecalis"):
            if p_anat[m] > 0.005:
                w[m] *= 1.85

    if (
        eff_ctx.get("indwelling_urinary_catheter_present", 0.0) >= 0.5
        or eff_ctx.get("recent_surgery_instrumentation", 0.0) >= 0.5
        or eff_ctx.get("central_venous_catheter_present", 0.0) >= 0.5
    ):
        # 尿道カテーテル留置 / 最近の手術・器具操作 / 中心静脈カテーテル留置 -> 緑膿菌・腸球菌・ESBL/AmpC へ 1.65x シフト
        for m in ("nonfermenter_pseudomonas", "enterococcus_faecalis", "enteric_gnr_esbl_ampc"):
            if p_anat[m] > 0.005:
                w[m] *= 1.65

    if (
        eff_ctx.get("immunosuppression", 0.0) >= 0.5
        or eff_ctx.get("solid_organ_transplant", 0.0) >= 0.5
    ):
        # 免疫抑制状態 / 固形臓器移植後 -> 緑膿菌・非定型細胞内病原体・ESBL/AmpC へ 1.45x シフト
        for m in ("nonfermenter_pseudomonas", "atypical_intracellular", "enteric_gnr_esbl_ampc"):
            if p_anat[m] > 0.005:
                w[m] *= 1.45

    # 1. 尿中肺炎球菌抗原・喀痰双球菌 / Pneumococcal rapid antigen
    if "pneumococcal_rapid_antigen" in assay_polarity:
        if assay_polarity["pneumococcal_rapid_antigen"] >= 0.5:
            for m in MICROBE_GROUP_IDS:
                w[m] *= 0.72 if m == "gpc_streptococci_mssa" else 0.02
        else:
            for m in MICROBE_GROUP_IDS:
                w[m] *= 0.45 if m == "gpc_streptococci_mssa" else 0.98

    # 2. 尿中レジオネラ抗原 / Legionella urinary antigen
    if "legionella_urinary_antigen" in assay_polarity:
        if assay_polarity["legionella_urinary_antigen"] >= 0.5:
            for m in MICROBE_GROUP_IDS:
                w[m] *= 0.86 if m == "atypical_intracellular" else 0.01
        else:
            for m in MICROBE_GROUP_IDS:
                w[m] *= 0.14 if m == "atypical_intracellular" else 0.99

    # 3. 一般血液培養発育とグラム染色（非定型細胞内病原体は一般血液培養で発育不能；GNR陰性かつ血液培養陽性はグラム陽性球菌/嫌気性菌を強く支持）
    if assay_polarity.get("blood_culture_positivity", 0.0) >= 0.5:
        w["atypical_intracellular"] *= 0.005
        if "gram_negative_bacteremia" in assay_polarity and assay_polarity["gram_negative_bacteremia"] < 0.5:
            for gnr_g in ("enteric_gnr_susceptible", "enteric_gnr_esbl_ampc", "nonfermenter_pseudomonas", "respiratory_gnr_haemophilus_moraxella"):
                w[gnr_g] *= 0.04
    if "gram_negative_bacteremia" in assay_polarity:
        if assay_polarity["gram_negative_bacteremia"] >= 0.5:
            gnr_lik = {
                "enteric_gnr_susceptible": 0.95,
                "enteric_gnr_esbl_ampc": 0.95,
                "nonfermenter_pseudomonas": 0.90,
                "respiratory_gnr_haemophilus_moraxella": 0.35,
                "oral_biliary_anaerobes": 0.12,
                "gpc_streptococci_mssa": 0.01,
                "enterococcus_faecalis": 0.01,
                "atypical_intracellular": 0.005,
            }
            for m in MICROBE_GROUP_IDS:
                w[m] *= gnr_lik[m]

    # 4. 先行抗菌薬レジメンの治療不応（耐性菌・スペクトラム外菌群へのベイズシフト）
    if failed_agent_ids:
        reg_spec = compute_regimen_spectrum(failed_agent_ids)
        for m in MICROBE_GROUP_IDS:
            w[m] *= 0.12 + 0.88 * (1.0 - reg_spec[m])

    # 5. 培養感受性確定（pan-susceptible / 非ESBL感受性株の同定 -> ESBL/AmpC・緑膿菌を棄却）
    if pan_susceptible_isolated:
        w["enteric_gnr_esbl_ampc"] = 0.0
        w["nonfermenter_pseudomonas"] = 0.0

    z = sum(w.values())
    if z <= 1e-15:
        return {m: max(float(pathogen_prior.get(m, 0.0)), 0.0) / prior_total for m in MICROBE_GROUP_IDS}
    return {m: float(w[m] / z) for m in MICROBE_GROUP_IDS}


@dataclass(frozen=True)
class ASTSusceptibilityProfile:
    """培養＋薬剤感受性試験（Antimicrobial Susceptibility Testing, AST）から抽出された第一原理スペクトラム制約。"""

    has_ast: bool = False
    pan_susceptible: bool = False
    esbl_ruled_out: bool = False
    confirmed_susceptible_agents: tuple[str, ...] = ()
    confirmed_resistant_agents: tuple[str, ...] = ()
    isolated_group: str | None = None
    has_pneumo_blood: bool = False


_PAN_SUSC_DIRECT_RE = re.compile(
    r"\b(?:non-esbl|non-extended-spectrum|pan-susceptible|multisusceptible|susceptible\s+to\s+all)\b",
    re.IGNORECASE,
)
_ESBL_POS_RE = re.compile(
    r"\b(?:esbl-producing|esbl\s+positive|extended-spectrum\s+beta-lactamase|ampc-producing|carbapenem-resistant)\b",
    re.IGNORECASE,
)
_AST_DRUG_ALIASES: tuple[tuple[str, tuple[str, ...], bool], ...] = (
    # (regex_token, mapped ANTIMICROBIAL_AGENTS ids, implies_narrow_beta_lactam_pan_susc)
    (r"benzylpenicillin|penicillin\s*g|penicillin(?![-/\s]*(?:ase|amine))", ("benzylpenicillin", "ampicillin_sulbactam"), True),
    (r"ampicillin(?![-/\s]*sulbactam)|amoxicillin(?![-/\s]*clavulanate)", ("cefazolin", "ampicillin_sulbactam"), True),
    (r"cefazolin|cephazolin|cephalexin", ("cefazolin",), True),
    (r"ampicillin[-/\s]+sulbactam|unasyn|amoxicillin[-/\s]+clavulanate", ("ampicillin_sulbactam",), False),
    (r"cefmetazole", ("cefmetazole",), False),
    (r"ceftriaxone|cefotaxime|ceftazidime", ("ceftriaxone",), False),
    (r"cefepime", ("cefepime",), False),
    (r"piperacillin[-/\s]+tazobactam|piperacillin", ("piperacillin_tazobactam",), False),
    (r"meropenem|imipenem|ertapenem", ("meropenem",), False),
    (r"azithromycin|clarithromycin", ("azithromycin",), False),
    (r"levofloxacin|ciprofloxacin|moxifloxacin", ("levofloxacin",), False),
)


def parse_ast_susceptibility_profile(text: str) -> ASTSusceptibilityProfile:
    """培養感受性報告テキストから β-ラクタマーゼ階層（Bush-Jacoby-Medeiros 階層）に基づく感受性・耐性プロファイルを抽出する。"""
    raw = (text or "").strip()
    if not raw:
        return ASTSusceptibilityProfile()

    has_esbl = bool(_ESBL_POS_RE.search(raw))
    pan_susc = bool(_PAN_SUSC_DIRECT_RE.search(raw)) and not has_esbl
    susc_set: list[str] = []
    res_set: list[str] = []

    # 1. ハイフン結合型（例: "ampicillin-susceptible", "ampicillin-resistant", "ceftriaxone-sensitive"）
    for tok_pat, mapped_aids, is_narrow_bl in _AST_DRUG_ALIASES:
        if re.search(rf"\b(?:{tok_pat})[-\s]+(?:susceptible|sensitive)\b", raw, re.IGNORECASE):
            for a in mapped_aids:
                if a not in susc_set:
                    susc_set.append(a)
            if is_narrow_bl and not has_esbl:
                pan_susc = True
        if re.search(rf"\b(?:{tok_pat})[-\s]+resistant\b", raw, re.IGNORECASE):
            for a in mapped_aids:
                if a not in res_set:
                    res_set.append(a)

    # 2. 句構造型（例: "resistant to ampicillin, but susceptible to ceftriaxone; sensitive to azithromycin"）
    split_pat = (
        r"[;。\n]|\.\s+|,?\s*\b(?:and|but|while|whereas|yet)\s+"
        r"(?=(?:was\s+|were\s+|remained\s+|still\s+)?(?:resistant|susceptible|sensitive)\b)"
    )
    for clause in re.split(split_pat, raw, flags=re.IGNORECASE):
        m_res = re.search(
            r"\bresistant\s+to\s+((?:(?!\b(?:susceptible|sensitive)\s+to\b)[^.;])+)",
            clause,
            re.IGNORECASE,
        )
        if m_res:
            seg = m_res.group(1)
            for tok_pat, mapped_aids, _ in _AST_DRUG_ALIASES:
                if re.search(rf"\b(?:{tok_pat})\b", seg, re.IGNORECASE):
                    for a in mapped_aids:
                        if a not in res_set:
                            res_set.append(a)
        m_susc = re.search(
            r"\b(?:susceptible|sensitive)\s+to\s+((?:(?!\bresistant\s+to\b)[^.;])+)",
            clause,
            re.IGNORECASE,
        )
        if m_susc:
            seg = m_susc.group(1)
            for tok_pat, mapped_aids, is_narrow_bl in _AST_DRUG_ALIASES:
                if re.search(rf"\b(?:{tok_pat})\b", seg, re.IGNORECASE):
                    for a in mapped_aids:
                        if a not in susc_set:
                            susc_set.append(a)
                    if is_narrow_bl and not has_esbl:
                        pan_susc = True

    if res_set:
        pan_susc = False
    susc_clean = tuple(a for a in susc_set if a not in res_set)
    res_clean = tuple(res_set)
    esbl_ruled_out = (not has_esbl) and (pan_susc or ("ceftriaxone" in susc_clean) or ("cefazolin" in susc_clean))
    has_ast = bool(pan_susc or susc_clean or res_clean)
    return ASTSusceptibilityProfile(
        has_ast=has_ast,
        pan_susceptible=pan_susc,
        esbl_ruled_out=esbl_ruled_out,
        confirmed_susceptible_agents=susc_clean,
        confirmed_resistant_agents=res_clean,
    )
