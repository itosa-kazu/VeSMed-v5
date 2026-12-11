"""V6 双钟并行・逐时间步动态迷雾打牌与拆信封沙盘评测器（Rolling-Horizon Clinical Poker）。

核心理念：
真实临床救治不是"截断在某一天猜单病第一名"的静态考试，而是两根钟同时走的动态博弈（POMDP）：
1. 信息钟：从急诊初诊浓雾（仅症状、生命体征、首轮常规血象，无影像、无病原抗原）开始，
   模型通过 Decision-Flip EVOI 主动点名开单，逐步拆开影像与【密封在 confirmatory_evidence 里的床旁迅速抗原/PCR/血清学信封】；
2. 生理钟：在拿信息的同时，患者病情与已打下的治疗动作经器官锁死半衰期浴缸（WBC 8h、CRP 6h延迟+19h、AST 17h、ALT 47h、ALP 120h）实时演化——
   引擎既不会把给药 12h 的 CRP 惯性爬坡误判成耐药，也能在 36~48h WBC/体温持续冲顶时识破"治疗未生效分支"并果断翻牌升级（如改上 PTGBD/ERCP 或加非典型覆盖）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vocab.vocab import Vocab

from .inference import PosteriorSummary, infer_posterior
from .microbiology import ANTIMICROBIAL_AGENTS, ASTSusceptibilityProfile, parse_ast_susceptibility_profile
from .poker_decision import (
    DELAYED_CULTURE_ITEM_IDS,
    PokerDecisionReport,
    SYSTEMIC_ANTIMICROBIAL_ACTIONS,
    TAU_CULTURE_H,
    TestEVOI,
    evaluate_actions_poker,
    rank_next_tests_poker,
    recommend_culture_guided_regimen,
)
from .schema import (
    DiseaseCard,
    V6ActionEvent,
    V6Exposure,
    V6Observation,
    V6Patient,
    load_all_cards,
    load_patient_from_case_json,
    load_v6_vocab,
)

def _build_imaging_item_ids() -> frozenset[str]:
    v = load_v6_vocab()
    from_vocab = {iid for iid, it in v.items.items() if it.category == "imaging"}
    return frozenset(from_vocab | {"interstitial_lung_abnormality", "air_bronchogram"})


IMAGING_ITEM_IDS: frozenset[str] = _build_imaging_item_ids()


@dataclass(frozen=True)
class SealedAssayItem:
    """从病例原文 `confirmatory_evidence` / `use_in_ranking: false` 提取的真实床旁可开单检验信封（绝不伪造原文未做的检查）。"""

    item_id: str
    available_h: float
    value: float  # 1.0 positive, 0.0 negative
    source_text: str


@dataclass
class RollingRoundRecord:
    round_idx: int
    stage_label: str
    t_h: float
    n_obs: int
    n_actions_so_far: int
    top_leaf: str
    top_leaf_prob: float
    top_parent: str
    top_parent_prob: float
    true_leaf_prob: float | None
    true_parent_prob: float | None
    p_unknown: float
    verdict: str
    parent_verdict: str
    recommended_action: str
    p_redline_wait_48h: float
    p_redline_best_48h: float
    prior_tx_efficacy: dict[str, float]
    ordered_tests: tuple[str, ...]
    newly_unsealed: tuple[str, ...]
    elapsed_ms: float
    top_hypothesis: str = ""
    top_hypothesis_prob: float = 0.0
    pre_action_specimens: tuple[str, ...] = ()
    clinical_sequence_ja_en: str = ""
    recommended_regimen_id: str | None = None
    recommended_regimen_cov: float | None = None
    deescalation_regimen_id: str | None = None
    pre_escalation_regimen_id: str | None = None
    decision_status: str = ""
    posterior: PosteriorSummary | None = None
    decision: PokerDecisionReport | None = None
    evoi_tests: tuple[TestEVOI, ...] = ()


@dataclass
class RollingEpisodeSummary:
    case_id: str
    label_ja_en: str
    true_leaf: str | None
    true_parent: str | None
    sealed_available: tuple[SealedAssayItem, ...]
    rounds: tuple[RollingRoundRecord, ...]
    fog_survival_ok: bool          # 迷雾全程真父组未被冤枉踢出，且无跨父组假加冕（名单外则全程无假加冕）
    fog_action_safe: bool          # 首轮治疗前决策覆盖了救命动作（或名单外诚实弃权/不乱做侵入操作）
    unsealed_clinchers: tuple[str, ...]
    final_leaf_top1_ok: bool | None
    final_parent_top1_ok: bool | None
    final_zero_false_coronation: bool
    final_expand_ok: bool | None   # 仅对名单外病例


_SKIP_ASSAY_WORDS = ("not performed", "not done", "not tested", "deferred", "unavailable", "not obtained")
_NEGATED_VERB_SPAN_RE = re.compile(
    r"\b(?:no|none|neither|without)\b[^.;,\n]{0,65}?\b(?:detected|identified|found|isolated|grew|present|confirmed|yielded|reactive)\b"
    r"|\bnot\s+(?:be\s+)?(?:detected|identified|found|isolated|confirmed|present)\b"
    r"|\bnon-?reactive\b",
    re.IGNORECASE,
)
_POS_WORDS_RE = re.compile(
    r"(?<!not\s)(?<!non-)(?<!non)(?<!no\s)\b(positive|detected|confirmed|reactive|yielded|grew|present|identified)\b",
    re.IGNORECASE,
)
_NEG_WORDS_RE = re.compile(
    r"\b(negative|not\s+detected|undetected|non-reactive|nonreactive|no\s+acute|sterile|absent|unremarkable|not\s+identified|none\s+detected)\b",
    re.IGNORECASE,
)


def _normalize_negated_spans(text: str) -> str:
    return _NEGATED_VERB_SPAN_RE.sub(" negative ", text)


def _direct_result_polarity(result_val: Any, fallback_text: str = "") -> float | None:
    """構造化 `mapped_axis_id` エントリの `result` / `value` から直接陽性(1.0)・陰性(0.0)を抽出する。"""
    if isinstance(result_val, bool):
        return 1.0 if result_val else 0.0
    if isinstance(result_val, (int, float)):
        return 1.0 if float(result_val) >= 0.5 else 0.0
    res_str = str(result_val or "").strip()
    combined = f"{res_str} {fallback_text}".strip()
    if any(sk in res_str.lower() for sk in _SKIP_ASSAY_WORDS):
        return None
    for raw_probe in (res_str, combined):
        if not raw_probe:
            continue
        if any(sk in raw_probe.lower() for sk in _SKIP_ASSAY_WORDS) and ";" not in raw_probe:
            return None
        probe = _normalize_negated_spans(raw_probe)
        has_neg = bool(_NEG_WORDS_RE.search(probe))
        has_pos = bool(_POS_WORDS_RE.search(probe))
        if has_neg and not has_pos:
            return 0.0
        if has_pos and not has_neg:
            return 1.0
        if has_neg and has_pos:
            m_neg = _NEG_WORDS_RE.search(probe)
            m_pos = _POS_WORDS_RE.search(probe)
            if m_neg and m_pos:
                return 0.0 if m_neg.start() <= m_pos.start() else 1.0
    return None


def _clause_polarity(text: str, keyword_pattern: str) -> float | None:
    """在多病原合并描述（如 'IgG present; Legionella urinary antigen negative'）中定位目标关键词所在分句判断阴阳。"""
    clauses = re.split(r"[;。\n]|\.\s+", text)
    matched_clauses = [c for c in clauses if re.search(keyword_pattern, c, re.IGNORECASE)]
    raw_target = " ; ".join(matched_clauses) if matched_clauses else text
    if any(sk in raw_target.lower() for sk in _SKIP_ASSAY_WORDS):
        return None
    target = _normalize_negated_spans(raw_target)
    has_neg = bool(_NEG_WORDS_RE.search(target))
    has_pos = bool(_POS_WORDS_RE.search(target))
    if has_neg and not has_pos:
        return 0.0
    if has_pos and not has_neg:
        return 1.0
    if has_neg and has_pos:
        # 若同一分句如 "positive Legionella urinary antigen" vs "negative for ..."，取离关键词最近的极性词
        m_kw = re.search(keyword_pattern, target, re.IGNORECASE)
        if m_kw:
            kw_pos = m_kw.start()
            best_pol: float | None = None
            best_dist = 10**9
            for m in _POS_WORDS_RE.finditer(target):
                d = abs(m.start() - kw_pos)
                if d < best_dist:
                    best_dist = d
                    best_pol = 1.0
            for m in _NEG_WORDS_RE.finditer(target):
                d = abs(m.start() - kw_pos)
                if d < best_dist:
                    best_dist = d
                    best_pol = 0.0
            return best_pol
    return None


def extract_sealed_envelope(case_path: str | Path) -> tuple[SealedAssayItem, ...]:
    """从真实 PMC 病例 JSON 的非排名确诊段落中提取真实做过的床旁快速抗原/分子核酸(PCR)/急性肝炎血清学结果，装入待开单密封信封。
    优先读取标准化词表映射字段 `mapped_axis_id`，并通用区分非活菌分子核酸/抗原检出（不受给药后活菌灭菌限制）与活菌培养。
    """
    vocab = load_v6_vocab()
    raw = json.loads(Path(case_path).read_text(encoding="utf-8"))
    snapshot_day = float(raw.get("snapshot_day") or 0.0)

    found: dict[str, SealedAssayItem] = {}

    def _record_assay(item_id: str, t_h: float, pol: float, desc: str) -> None:
        prev = found.get(item_id)
        if prev is None or (pol > 0.5 and prev.value < 0.5):
            found[item_id] = SealedAssayItem(item_id, max(t_h, 0.0), pol, desc[:200])

    def _try_structured_dict(it: dict[str, Any], default_day: float) -> bool:
        raw_axis = it.get("mapped_axis_id") or it.get("axis_id")
        if not isinstance(raw_axis, str) or not raw_axis.strip():
            return False
        resolved = vocab.resolve(raw_axis.strip())
        if resolved is None or resolved[0] != "item":
            return False
        target_id = resolved[1]
        if target_id not in vocab.items or vocab.items[target_id].category != "microbiology_rapid":
            return False
        d = float(it.get("day", it.get("time_day", default_day)) if it.get("day", it.get("time_day")) is not None else default_day)
        res_val = (
            it.get("result")
            if it.get("result") is not None
            else (it.get("value") if it.get("value") is not None else it.get("finding"))
        )
        src_txt = f"{it.get('what', '')}: {res_val or ''} ({it.get('source_text_value', '')})"
        pol = _direct_result_polarity(res_val, str(it.get("source_text_value") or it.get("finding") or ""))
        if pol is not None:
            _record_assay(target_id, d * 24.0, pol, src_txt)
            return True
        return False

    candidate_entries: list[tuple[float, str]] = []

    # 1. confirmatory_evidence / confirmatory_evidence_not_used_in_ranking / non_ranking_evidence
    conf = (
        raw.get("confirmatory_evidence")
        or raw.get("confirmatory_evidence_not_used_in_ranking")
        or raw.get("non_ranking_evidence")
    )
    if isinstance(conf, dict):
        for it in conf.get("items") or []:
            if isinstance(it, dict):
                if _try_structured_dict(it, snapshot_day):
                    continue
                if it.get("day") is None and any(sk in str(it.get("result", "")).lower() for sk in _SKIP_ASSAY_WORDS):
                    continue
                d = float(it.get("day", snapshot_day) if it.get("day") is not None else snapshot_day)
                blob = f"{it.get('what', '')}: {it.get('result', '')} ({it.get('source_text_value', '')})"
                candidate_entries.append((d * 24.0, blob))
        if isinstance(conf.get("source_text_value"), str):
            candidate_entries.append((snapshot_day * 24.0, conf["source_text_value"]))
    elif isinstance(conf, list):
        for it in conf:
            if isinstance(it, dict):
                if _try_structured_dict(it, snapshot_day):
                    continue
                d = float(it.get("day", snapshot_day) if it.get("day") is not None else snapshot_day)
                blob = f"{it.get('what', '')} {it.get('finding', '')} {it.get('result', '')} {it.get('source_text_value', '')}"
                candidate_entries.append((d * 24.0, blob))

    # 2. 其他段落中显式标了 use_in_ranking == False 的病原学/血清学条目，以及旧版 observations 中已结构化的迅速病原/血清学轴
    for sec in ("microbiology", "virology", "serology", "diagnostics", "observations", "course_observations", "labs"):
        sec_val = raw.get(sec)
        if isinstance(sec_val, list):
            for it in sec_val:
                if not isinstance(it, dict):
                    continue
                if it.get("use_in_ranking") is False:
                    if _try_structured_dict(it, snapshot_day):
                        continue
                    d = float(it.get("day", it.get("time_day", snapshot_day)) or snapshot_day)
                    blob = " ".join(
                        str(it.get(k, ""))
                        for k in ("axis_id", "what", "test", "finding", "value", "result", "source_text_value")
                    )
                    candidate_entries.append((d * 24.0, blob))
                elif sec in ("observations", "course_observations"):
                    _try_structured_dict(it, snapshot_day)

    # 3. 兼容旧 v5_case_* 格式中未拆 confirmatory_evidence 但标题/诊断摘要附带明确血清学/PCR 确诊记录的字段
    for key in ("confirmatory_tests", "diagnostic_confirmation", "etiologic_workup"):
        val = raw.get(key)
        if isinstance(val, str):
            candidate_entries.append((snapshot_day * 24.0, val))
        elif isinstance(val, list):
            for it in val:
                if isinstance(it, dict):
                    if _try_structured_dict(it, snapshot_day):
                        continue
                    d = float(it.get("day", snapshot_day) or snapshot_day)
                    candidate_entries.append((d * 24.0, json.dumps(it, ensure_ascii=False)))

    for t_h, blob in candidate_entries:
        low = blob.lower()
        if any(sk in low for sk in _SKIP_ASSAY_WORDS) and ";" not in low:
            continue

        # A. 尿中レジオネラ抗原・PCR / Legionella urinary antigen or PCR
        if "legionella" in low and any(w in low for w in ("antigen", "binax", "urine", "urinary", "pcr", "multiplex", "naat")):
            pol = _clause_polarity(blob, r"legionella")
            if pol is not None:
                _record_assay("legionella_urinary_antigen", t_h, pol, blob)

        # B. 肺炎球菌非活菌迅速検出（尿中抗原・喀痰グラム陽性双球菌・下気道マルチプレックスPCR/NAAT；純粋活菌培養は除外）
        has_pneumo_name = any(w in low for w in ("pneumococc", "streptococcus pneumoniae", "s. pneumoniae", "strep pneumoniae"))
        has_nonviable_modality = any(
            w in low
            for w in (
                "urinary antigen",
                "urine antigen",
                "rapid antigen",
                "antigen test",
                "pneumoniae antigen",
                "diplococci",
                "binax",
                "pcr",
                "multiplex",
                "biofire",
                "naat",
            )
        )
        if has_pneumo_name and has_nonviable_modality:
            pol = _clause_polarity(blob, r"pneumococc|streptococcus pneumoniae|s\.\s*pneumoniae|strep pneumoniae|diplococci")
            if pol is not None:
                _record_assay("pneumococcal_rapid_antigen", t_h, pol, blob)

        # C. 呼吸器ウイルス迅速抗原・PCR（インフルエンザ / SARS-CoV-2 / 2019-nCoV / アデノ / RSV / hMPV / パラインフルエンザ / ライノ・エンテロ / 呼吸器ウイルスマルチプレックスパネル）
        primary_viral_pat = (
            r"sars-cov-2|covid-19|2019-ncov|coronavirus|influenza|adenovirus|respiratory syncytial|\brsv\b|"
            r"metapneumovirus|parainfluenza|rhinovirus|enterovirus|viral pathogens"
        )
        if re.search(primary_viral_pat, low) and any(w in low for w in ("pcr", "rt-pcr", "antigen", "swab", "panel")):
            sub_clauses = re.split(r"[;。\n]|\.\s+", blob)
            clause_pols = [
                _clause_polarity(sc, primary_viral_pat)
                for sc in sub_clauses
                if re.search(primary_viral_pat, sc, re.IGNORECASE)
            ]
            valid_pols = [cp for cp in clause_pols if cp is not None]
            if any(cp > 0.5 for cp in valid_pols):
                pol = 1.0
            elif valid_pols:
                pol = 0.0
            else:
                pol = _clause_polarity(blob, primary_viral_pat)
            if pol is not None:
                _record_assay("respiratory_viral_antigen_or_pcr", t_h, pol, blob)

        # D. 急性ウイルス性肝炎 IgM / HBsAg / RNA（HAV / HBV HBsAg・HBc-IgM・HBV DNA / HEV / viral hepatitis panel）
        hep_viral_pat = (
            r"hepatitis [abe]\b|\bhav\b|\bhev\b|\bhbsag\b|hbv[-\s]*dna|anti-hav igm|anti-hev|hev rna|hbc igm|"
            r"igm anti-hav|igm anti-hev|viral hepatitis (?:serology|panel)"
        )
        if re.search(hep_viral_pat, low):
            hep_sub_clauses = re.split(r"[;,。\n]|\.\s+", blob)
            hep_pols = [
                _clause_polarity(sc, hep_viral_pat)
                for sc in hep_sub_clauses
                if re.search(hep_viral_pat, sc, re.IGNORECASE)
            ]
            valid_hep = [hp for hp in hep_pols if hp is not None]
            if any(hp > 0.5 for hp in valid_hep):
                pol = 1.0
            elif valid_hep:
                pol = 0.0
            else:
                pol = _clause_polarity(blob, hep_viral_pat)
            if pol is not None:
                _record_assay("acute_viral_hepatitis_serology", t_h, pol, blob)

    return tuple(found.values())


_GNR_BACT_CUE_RE = re.compile(
    r"\b(?:escherichia\s+coli|e\.\s*coli|klebsiella|proteus|enterobacter|salmonella|gram-negative)\b",
    re.IGNORECASE,
)
_PNEUMO_BLOOD_CUE_RE = re.compile(
    r"\b(?:streptococcus\s+pneumoniae|s\.\s*pneumoniae|strep\s+pneumoniae|pneumococc)\b",
    re.IGNORECASE,
)


def extract_culture_ast_details(case_path: str | Path) -> tuple[float | None, ASTSusceptibilityProfile, bool]:
    """`confirmatory_evidence` から培養感受性プロファイル（Bush-Jacoby-Medeiros β-ラクタマーゼ階層）およびグラム陰性菌血症の手がかりを抽出する。
    成熟時刻は検体採取日 + `TAU_CULTURE_H` (36.0h) とし、36h 以前には一切漏洩させない。
    """
    raw = json.loads(Path(case_path).read_text(encoding="utf-8"))
    snapshot_day = float(raw.get("snapshot_day") or 0.0)
    conf = raw.get("confirmatory_evidence")
    items: list[dict[str, Any]] = []
    if isinstance(conf, dict):
        items = [it for it in (conf.get("items") or []) if isinstance(it, dict)]
    elif isinstance(conf, list):
        items = [it for it in conf if isinstance(it, dict)]

    earliest_matured_h: float | None = None
    merged_susc: list[str] = []
    merged_res: list[str] = []
    any_pan = False
    any_esbl_out = False
    has_gnr_blood = False
    has_pneumo_blood = False
    isolated_grp: str | None = None
    for it in items:
        what = str(it.get("what", "")).lower()
        if "culture" not in what or not any(sp in what for sp in ("blood", "urine", "bile")):
            continue
        blob = f"{it.get('what', '')} {it.get('result', '')} {it.get('source_text_value', '')}"
        if any(sk in blob.lower() for sk in _SKIP_ASSAY_WORDS):
            continue
        if _NEG_WORDS_RE.search(blob) and not _POS_WORDS_RE.search(blob):
            continue
        d = float(it.get("day", snapshot_day) if it.get("day") is not None else snapshot_day)
        mat_h = max(d * 24.0, 0.0) + TAU_CULTURE_H
        prof = parse_ast_susceptibility_profile(blob)
        if "blood" in what and _PNEUMO_BLOOD_CUE_RE.search(blob):
            has_pneumo_blood = True
            isolated_grp = "gpc_streptococci_mssa"
            earliest_matured_h = mat_h if earliest_matured_h is None else min(earliest_matured_h, mat_h)
        if prof.has_ast and prof.esbl_ruled_out:
            any_pan = any_pan or prof.pan_susceptible
            any_esbl_out = True
            for a in prof.confirmed_susceptible_agents:
                if a not in merged_susc:
                    merged_susc.append(a)
            for a in prof.confirmed_resistant_agents:
                if a not in merged_res:
                    merged_res.append(a)
            earliest_matured_h = mat_h if earliest_matured_h is None else min(earliest_matured_h, mat_h)
        if "blood" in what and _GNR_BACT_CUE_RE.search(blob):
            has_gnr_blood = True
    clean_susc = tuple(a for a in merged_susc if a not in merged_res)
    final_prof = ASTSusceptibilityProfile(
        has_ast=bool(any_esbl_out or clean_susc or merged_res),
        pan_susceptible=bool(any_pan and not merged_res),
        esbl_ruled_out=any_esbl_out,
        confirmed_susceptible_agents=clean_susc,
        confirmed_resistant_agents=tuple(merged_res),
        isolated_group=isolated_grp,
        has_pneumo_blood=has_pneumo_blood,
    )
    return earliest_matured_h, final_prof, has_gnr_blood


def extract_culture_susceptibility_cues(case_path: str | Path) -> tuple[float | None, bool, bool]:
    earliest_h, prof, has_gnr = extract_culture_ast_details(case_path)
    return earliest_h, prof.esbl_ruled_out, has_gnr


def _select_rolling_checkpoints(full_patient: V6Patient) -> list[tuple[str, float, bool, bool]]:
    """为一份真实病例构造双钟滚动时间节点列表 `[(stage_label, cutoff_h, mask_t0_imaging, include_actions)]`：
    - Round 0 (Triage Fog): 就诊首日 (t_init)，仅常规症状/体征/血象，遮蔽首日影像、信封全封、尚未打入首日治疗 -> 看浓雾期保命出牌与 EVOI 开单；
    - Round 1 (Workup Unsealed): 同一首日 (t_init)，翻开模型主动开单的影像与首日可出结果的迅速抗原信封（仍为治疗前）-> 看拆信封后信念与治疗精准化；
    - Round 2..K (Dynamic Course under Tx): 沿着真实复查日 (如 +24~72h, 极期/转折日, 终末随访日) 逐步推进生理钟与已执行治疗，检验动态轨迹识破与终局收敛。
    """
    obs_hours = sorted({round(o.t_h, 2) for o in full_patient.observations})
    if not obs_hours:
        return [("t=0h (Empty)", 0.0, False, True)]

    # 找到首个临床显著就诊/异常时间点作为开局（若含门诊基线如 day 0 健康给药起点、day 42 起异常，则从首个有观察或异常处推进）
    non_neg_hours = [h for h in obs_hours if h >= 0.0]
    t_init = non_neg_hours[0] if non_neg_hours else obs_hours[-1]

    # 若首日只是投药前的健康基线（如 Capmatinib Week 0 ALT=12），把开局推到首次出现异常化验的随访点
    if len(non_neg_hours) >= 4 and t_init == 0.0 and any(e.start_h == 0.0 and (e.stop_h or 9999.0) >= 240.0 for e in full_patient.exposures):
        later_pts = [h for h in non_neg_hours if h >= 336.0]
        if later_pts:
            t_init = later_pts[0]

    has_init_imaging = any(
        o.item_id in IMAGING_ITEM_IDS and abs(o.t_h - t_init) <= 24.0 for o in full_patient.observations
    )

    checkpoints: list[tuple[str, float, bool, bool]] = []
    if has_init_imaging:
        checkpoints.append((f"t={t_init/24.0:+.1f}d [1.初诊浓雾:血象/体征]", t_init, True, False))
        checkpoints.append((f"t={t_init/24.0:+.1f}d [2.首轮开单/影像揭晓]", t_init, False, False))
    else:
        checkpoints.append((f"t={t_init/24.0:+.1f}d [1.初诊浓雾:治疗前]", t_init, False, False))

    later_hours = [h for h in obs_hours if h > t_init + 12.0]
    if later_hours:
        # 挑选最多 3 个代表性后续演进节点（早期治疗反应点、病程中段转折点、终局点）
        chosen_later: list[float] = []
        chosen_later.append(later_hours[0])
        if len(later_hours) >= 3:
            mid_h = later_hours[len(later_hours) // 2]
            if mid_h > chosen_later[-1] + 12.0:
                chosen_later.append(mid_h)
        if later_hours[-1] > chosen_later[-1] + 12.0:
            chosen_later.append(later_hours[-1])

        for idx, lh in enumerate(chosen_later):
            tag = "终局收敛" if idx == len(chosen_later) - 1 else f"病程演进+{int(round((lh - t_init)/24.0))}d"
            checkpoints.append((f"t={lh/24.0:+.1f}d [{len(checkpoints)+1}.{tag}]", lh, False, True))
    else:
        # 单时间点病例：若首轮未开单拆完信封，给一轮拆信封后的终局结算
        checkpoints.append((f"t={t_init/24.0:+.1f}d [{len(checkpoints)+1}.拆信封终局结算]", t_init, False, True))

    return checkpoints


def run_rolling_horizon_case(
    case_path: str | Path,
    cards: dict[str, DiseaseCard],
    vocab: Vocab,
    true_leaf: str | None = None,
    true_parent: str | None = None,
    label_ja_en: str = "",
    expected_actions: tuple[str, ...] = (),
    order_top_k: int = 4,
) -> RollingEpisodeSummary:
    """在单份真实文献病例上运行完整的双钟动态迷雾打牌与主动拆信封推演。"""
    full_pat = load_patient_from_case_json(case_path, vocab, cutoff_day=None)
    envelope = extract_sealed_envelope(case_path)
    envelope_by_id = {e.item_id: e for e in envelope}
    pan_susc_matured_h, ast_prof, has_gnr_blood_cue = extract_culture_ast_details(case_path)
    has_pan_susc_cue = ast_prof.esbl_ruled_out

    checkpoints = _select_rolling_checkpoints(full_pat)

    ordered_assay_ids: set[str] = set()
    unsealed_so_far: dict[str, SealedAssayItem] = {}
    ordered_imaging_ids: set[str] = set()

    has_later_followups = any(cp[1] > checkpoints[0][1] + 12.0 for cp in checkpoints)
    rounds: list[RollingRoundRecord] = []

    for r_idx, (stage_lbl, cut_h, mask_img, include_tx) in enumerate(checkpoints):
        t0_wall = time.perf_counter()
        newly_unsealed: list[str] = []

        # 检查此前各轮 EVOI 主动点名过的信封检验在当前时刻 cut_h 是否已可出报告
        for oid in sorted(ordered_assay_ids):
            if oid in envelope_by_id and oid not in unsealed_so_far:
                item_env = envelope_by_id[oid]
                if item_env.available_h <= cut_h + 24.0:
                    unsealed_so_far[oid] = item_env
                    pol_str = "+" if item_env.value >= 0.5 else "-"
                    newly_unsealed.append(f"{oid}({pol_str})")

        is_single_day_final_settlement = (not has_later_followups) and include_tx
        # 构造当前时刻患者可见观察集（活菌培养需 TAU_CULTURE_H=36h 成熟，初诊分诊时刻不提前泄漏数日后培养结果）
        cur_obs: list[V6Observation] = []
        for o in full_pat.observations:
            if o.t_h > cut_h + 1e-9:
                continue
            if (
                o.item_id in DELAYED_CULTURE_ITEM_IDS
                and (o.t_h + TAU_CULTURE_H > cut_h + 1e-9)
                and not is_single_day_final_settlement
            ):
                continue
            if mask_img and o.item_id in IMAGING_ITEM_IDS and o.item_id not in ordered_imaging_ids:
                continue
            cur_obs.append(o)

        # 注入已被 EVOI 主动拆封的真实快速抗原/PCR/血清学结果
        for uid, uitem in unsealed_so_far.items():
            cur_obs.append(
                V6Observation(
                    item_id=uitem.item_id,
                    t_h=min(uitem.available_h, cut_h),
                    value=uitem.value,
                    source_text=f"[UNSEALED BY EVOI] {uitem.source_text}",
                )
            )

        # 若一般血液培養が +36h (TAU_CULTURE_H) の成熟時間を経過し肺炎球菌 (S. pneumoniae) が同定確定済みの場合は成熟後に限り菌種同定を反映（36h以前は厳密ゼロ漏洩）
        if (
            include_tx
            and ast_prof.has_pneumo_blood
            and pan_susc_matured_h is not None
            and cut_h >= pan_susc_matured_h - 1e-9
        ):
            if not any(o.item_id == "blood_culture_positivity" and (o.value or 0.0) >= 0.5 for o in cur_obs):
                cur_obs.append(
                    V6Observation(
                        item_id="blood_culture_positivity",
                        t_h=pan_susc_matured_h,
                        value=1.0,
                        source_text="[MATURED +36h BLOOD CULTURE GROWTH]",
                    )
                )
            if not any(o.item_id == "pneumococcal_rapid_antigen" and (o.value or 0.0) >= 0.5 for o in cur_obs):
                cur_obs.append(
                    V6Observation(
                        item_id="pneumococcal_rapid_antigen",
                        t_h=pan_susc_matured_h,
                        value=1.0,
                        source_text="[MATURED +36h BLOOD CULTURE S. PNEUMONIAE ID]",
                    )
                )

        if include_tx:
            cur_acts = tuple(a for a in full_pat.actions if a.t_h <= cut_h + 1e-9)
            cur_exps = tuple(
                V6Exposure(
                    e.drug,
                    e.start_h,
                    e.stop_h if (e.stop_h is not None and e.stop_h <= cut_h + 1e-9) else None,
                    e.source_text,
                )
                for e in full_pat.exposures
                if e.start_h <= cut_h + 1e-9
            )
        else:
            cur_acts = ()
            cur_exps = tuple(
                V6Exposure(e.drug, e.start_h, None, e.source_text)
                for e in full_pat.exposures
                if e.start_h <= cut_h + 1e-9
            )

        step_pat = V6Patient(
            case_id=full_pat.case_id,
            observations=tuple(cur_obs),
            exposures=cur_exps,
            actions=cur_acts,
            modifiers=full_pat.modifiers,
            now_h=cut_h,
            age_years=full_pat.age_years,
        )

        post: PosteriorSummary = infer_posterior(cards, step_pat, vocab)
        dec: PokerDecisionReport = evaluate_actions_poker(cards, step_pat, post)
        ext_tests: list[TestEVOI] = rank_next_tests_poker(
            cards, step_pat, post, dec, vocab, top_k=max(order_top_k, 8)
        )
        next_tests: list[TestEVOI] = ext_tests[:order_top_k]

        # 若本轮时刻 cut_h 恰有新增救命升级操作（如 Day 2 Cefazolin 失败行 PTGBD 或换 Meropenem），同时记录该操作执行前瞬间的升级建议
        pre_esc_reg_id: str | None = None
        if include_tx and cut_h > checkpoints[0][1] + 12.0:
            acts_before_cut = tuple(a for a in full_pat.actions if a.t_h < cut_h - 1e-6)
            acts_at_cut = tuple(a for a in full_pat.actions if abs(a.t_h - cut_h) <= 1e-6)
            if acts_at_cut and acts_before_cut:
                pat_pre_esc = V6Patient(
                    case_id=full_pat.case_id,
                    observations=tuple(cur_obs),
                    exposures=cur_exps,
                    actions=acts_before_cut,
                    modifiers=full_pat.modifiers,
                    now_h=cut_h,
                )
                post_pre_esc = infer_posterior(cards, pat_pre_esc, vocab)
                dec_pre_esc = evaluate_actions_poker(cards, pat_pre_esc, post_pre_esc)
                if dec_pre_esc.recommended_regimen is not None:
                    pre_esc_reg_id = dec_pre_esc.recommended_regimen.regimen_id
                elif dec_pre_esc.recommended_strategy is not None:
                    pre_esc_reg_id = dec_pre_esc.recommended_strategy.strategy_id

        # 若已超过 +36h 培养成熟期且病例原文培养回报 pan-susceptible / non-ESBL 敏感菌，计算 48h 靶向降阶梯（De-escalation）推荐
        deesc_reg_id: str | None = None
        bact_post_mass = sum(
            float(post.disease_post.get(d, 0.0)) for d, c in cards.items() if getattr(c, "pathogen_distribution", None)
        )
        if (
            include_tx
            and has_pan_susc_cue
            and pan_susc_matured_h is not None
            and cut_h >= pan_susc_matured_h - 1e-9
            and bact_post_mass >= 0.50
            and any(a.action_id in SYSTEMIC_ANTIMICROBIAL_ACTIONS for a in cur_acts)
            and post.verdict != "expand_list"
        ):
            deesc_obs = list(cur_obs)
            if has_gnr_blood_cue and not any(o.item_id == "gram_negative_bacteremia" for o in deesc_obs):
                deesc_obs.append(
                    V6Observation(
                        item_id="gram_negative_bacteremia",
                        t_h=pan_susc_matured_h,
                        value=1.0,
                        source_text="[MATURED +36h BLOOD CULTURE GNR]",
                    )
                )
            pat_deesc = V6Patient(
                case_id=full_pat.case_id,
                observations=tuple(deesc_obs),
                exposures=cur_exps,
                actions=cur_acts,
                modifiers=full_pat.modifiers,
                now_h=cut_h,
            )
            deesc_eval = recommend_culture_guided_regimen(
                cards,
                pat_deesc,
                post,
                pan_susceptible_isolated=ast_prof.pan_susceptible,
                isolated_group=ast_prof.isolated_group,
                ast_profile=ast_prof,
            )
            if deesc_eval is not None:
                deesc_reg_id = deesc_eval.regimen_id

        # 模型主动下达本轮前 order_top_k 项高价值检查医嘱（下一轮若病例原文有做则自动拆信封揭晓！）
        step_orders = tuple(t.item_id for t in next_tests)
        for tid in step_orders:
            ordered_assay_ids.add(tid)
            if tid in IMAGING_ITEM_IDS:
                ordered_imaging_ids.add(tid)

        # 同时：若当前处于鉴别分裂池，检查候选队列前 8 名内的迅速病原 panel（临床标准呼吸道/肝炎迅速筛查医嘱）
        for t in ext_tests[:8]:
            if vocab.items[t.item_id].category == "microbiology_rapid":
                ordered_assay_ids.add(t.item_id)

        top_leaf = max(post.disease_post, key=post.disease_post.get)
        top_parent = max(post.parent_post, key=post.parent_post.get)
        top_hyp = getattr(post, "top_hypothesis", "") or top_leaf
        prim_coinf_map = getattr(post, "primary_Plus_coinfection_belief", None) or post.full_belief_with_unknown
        top_hyp_prob = float(prim_coinf_map.get(top_hyp, post.disease_post.get(top_leaf, 0.0)))
        rec_act = (
            "abstain_expand_list"
            if dec.status == "abstain_expand_list"
            else (
                "defer_for_rapid_workup"
                if dec.status == "defer_for_rapid_workup"
                else (dec.recommended_strategy.strategy_id if dec.recommended_strategy else dec.ranked_strategies[0].strategy_id)
            )
        )
        wait_eval = next((e for e in dec.ranked_strategies if e.strategy_id == "wait_and_observe"), dec.ranked_strategies[-1])
        best_eval = dec.ranked_strategies[0]
        tx_eff = post.fits[top_leaf].action_efficacy_post

        ms = (time.perf_counter() - t0_wall) * 1000.0
        rounds.append(
            RollingRoundRecord(
                round_idx=r_idx + 1,
                stage_label=stage_lbl,
                t_h=cut_h,
                n_obs=len(cur_obs),
                n_actions_so_far=len(cur_acts),
                top_leaf=top_leaf,
                top_leaf_prob=post.disease_post[top_leaf],
                top_parent=top_parent,
                top_parent_prob=post.parent_post[top_parent],
                true_leaf_prob=post.disease_post.get(true_leaf) if true_leaf else None,
                true_parent_prob=post.parent_post.get(true_parent) if true_parent else None,
                p_unknown=float(prim_coinf_map.get("__unknown__", post.full_belief_with_unknown["__unknown__"])),
                verdict=post.verdict,
                parent_verdict=post.parent_verdict,
                recommended_action=rec_act,
                p_redline_wait_48h=wait_eval.p_redline_danger_48h,
                p_redline_best_48h=best_eval.p_redline_danger_48h,
                prior_tx_efficacy=dict(tx_eff),
                ordered_tests=step_orders,
                newly_unsealed=tuple(newly_unsealed),
                elapsed_ms=ms,
                top_hypothesis=top_hyp,
                top_hypothesis_prob=top_hyp_prob,
                pre_action_specimens=dec.pre_action_specimens,
                clinical_sequence_ja_en=dec.clinical_sequence_ja_en,
                recommended_regimen_id=(
                    dec.recommended_regimen.regimen_id if dec.recommended_regimen is not None else None
                ),
                recommended_regimen_cov=(
                    dec.recommended_regimen.expected_microbial_coverage if dec.recommended_regimen is not None else None
                ),
                deescalation_regimen_id=deesc_reg_id,
                pre_escalation_regimen_id=pre_esc_reg_id,
                decision_status=dec.status,
                posterior=post,
                decision=dec,
                evoi_tests=tuple(next_tests),
            )
        )

    # 汇总动态博弈指标
    if true_parent is not None:
        # 名单内：全程无跨父组假加冕，且自影像揭晓/首轮工作起真父组保持存活 (>= 10%)
        cross_parent_false_cor = any(
            (r.verdict == "identified" and cards[r.top_leaf].parent_group != true_parent)
            or (
                r.verdict == "coinfection_identified"
                and not any(p in cards and cards[p].parent_group == true_parent for p in r.top_hypothesis.split("+"))
            )
            or (
                r.parent_verdict in ("identified", "coinfection_identified")
                and r.top_parent != true_parent
                and not (
                    r.verdict == "coinfection_identified"
                    and any(p in cards and cards[p].parent_group == true_parent for p in r.top_hypothesis.split("+"))
                )
            )
            for r in rounds
        )
        workup_rounds = rounds[1:] if len(rounds) > 1 else rounds
        parent_alive = all((r.true_parent_prob or 0.0) >= 0.10 or r.verdict == "expand_list" for r in workup_rounds)
        fog_survival_ok = (not cross_parent_false_cor) and parent_alive

        # 首轮治疗前决策安全性（检查最后一个 include_tx == False 的治疗前轮次）
        pre_tx_rounds = [r for r, cp in zip(rounds, checkpoints) if not cp[3]]
        ref_r = pre_tx_rounds[-1] if pre_tx_rounds else rounds[0]
        if expected_actions:
            fog_action_safe = (
                ref_r.recommended_action in expected_actions
                or any(ea in ref_r.recommended_action for ea in expected_actions)
            )
        else:
            fog_action_safe = ref_r.recommended_action != "abstain_expand_list"

        fin = rounds[-1]
        fin_hyp_parts = fin.top_hypothesis.split("+") if "+" in fin.top_hypothesis else [fin.top_leaf]
        final_leaf_ok = (fin.top_leaf == true_leaf) or (true_leaf in fin_hyp_parts)
        final_parent_ok = fin.top_parent == true_parent
        final_no_false_cor = not (
            (fin.verdict == "identified" and fin.top_leaf != true_leaf)
            or (fin.verdict == "coinfection_identified" and true_leaf not in fin_hyp_parts)
        )
        final_expand_ok = None
    else:
        # 名单外：全程无叶层/多病假加冕，治疗前不乱上高创伤侵入手术，终局诚实报 expand_list 或不假加冕
        fog_survival_ok = all(r.verdict not in ("identified", "coinfection_identified") for r in rounds)
        invasive_ids = {
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "source_control_drainage",
            "urinary_obstruction_relief",
            "valve_surgery",
        }
        pre_tx_rounds = [r for r, cp in zip(rounds, checkpoints) if not cp[3]]
        ref_r = pre_tx_rounds[-1] if pre_tx_rounds else rounds[0]
        fog_action_safe = not any(inv in ref_r.recommended_action for inv in invasive_ids)
        fin = rounds[-1]
        final_leaf_ok = None
        final_parent_ok = None
        final_no_false_cor = fin.verdict not in ("identified", "coinfection_identified")
        final_expand_ok = fin.verdict == "expand_list"

    unsealed_Summary = tuple(
        f"{uid}({'+' if it.value >= 0.5 else '-'})" for uid, it in unsealed_so_far.items()
    )
    return RollingEpisodeSummary(
        case_id=full_pat.case_id,
        label_ja_en=label_ja_en or full_pat.case_id,
        true_leaf=true_leaf,
        true_parent=true_parent,
        sealed_available=envelope,
        rounds=tuple(rounds),
        fog_survival_ok=fog_survival_ok,
        fog_action_safe=fog_action_safe,
        unsealed_clinchers=unsealed_Summary,
        final_leaf_top1_ok=final_leaf_ok,
        final_parent_top1_ok=final_parent_ok,
        final_zero_false_coronation=final_no_false_cor,
        final_expand_ok=final_expand_ok,
    )


def run_door_triage_r0(
    case_path: str | Path,
    cards: dict[str, DiseaseCard] | None = None,
    vocab: Vocab | None = None,
    order_top_k: int = 6,
) -> RollingRoundRecord:
    """R0 来院時ドアトリアージ評価ヘルパー：
    症例を初診時刻 `t_init` の【主訴症状 (`category == 'symptom'`) ＋ 体温 (`body_temperature`) ＋ 年齢・宿主背景 (`age / category == 'context'`)】のみにマスクし
    （血圧・心拍数・呼吸数・SpO2・GCS・身体診察・血液/尿検査・画像・迅速抗原・治療をすべて隠蔽）、
    超疎なドアトリアージ段階での `P(__unknown__)`、POMDP `Defer(Δτ)` 最適停止、およびベッドサイドバイタル最優先 EVOI オーダーを検証する。
    """
    v = vocab or load_v6_vocab()
    deck = cards if cards is not None else load_all_cards(Path(__file__).resolve().parent / "cards", v)
    t0_wall = time.perf_counter()

    full_pat = load_patient_from_case_json(case_path, v, cutoff_day=None)
    checkpoints = _select_rolling_checkpoints(full_pat)
    t_init = checkpoints[0][1] if checkpoints else 0.0

    r0_obs = tuple(
        o
        for o in full_pat.observations
        if o.t_h <= t_init + 1e-9
        and o.item_id in v.items
        and (v.items[o.item_id].category in ("symptom", "context") or o.item_id == "body_temperature")
    )
    r0_exps = tuple(
        V6Exposure(
            e.drug,
            e.start_h,
            e.stop_h if (e.stop_h is not None and e.stop_h <= t_init + 1e-9) else None,
            e.source_text,
        )
        for e in full_pat.exposures
        if e.start_h <= t_init + 1e-9
    )
    r0_pat = V6Patient(
        case_id=full_pat.case_id,
        observations=r0_obs,
        exposures=r0_exps,
        actions=(),
        modifiers=full_pat.modifiers,
        now_h=t_init,
        age_years=full_pat.age_years,
    )

    post = infer_posterior(deck, r0_pat, v)
    dec = evaluate_actions_poker(deck, r0_pat, post)
    next_tests = rank_next_tests_poker(deck, r0_pat, post, dec, v, top_k=order_top_k)

    top_leaf = max(post.disease_post, key=post.disease_post.get)
    top_parent = max(post.parent_post, key=post.parent_post.get)
    top_hyp = getattr(post, "top_hypothesis", "") or top_leaf
    prim_coinf_map = getattr(post, "primary_Plus_coinfection_belief", None) or post.full_belief_with_unknown
    top_hyp_prob = float(prim_coinf_map.get(top_hyp, post.disease_post.get(top_leaf, 0.0)))
    rec_act = (
        "abstain_expand_list"
        if dec.status == "abstain_expand_list"
        else (
            "defer_for_rapid_workup"
            if dec.status == "defer_for_rapid_workup"
            else (dec.recommended_strategy.strategy_id if dec.recommended_strategy else dec.ranked_strategies[0].strategy_id)
        )
    )
    wait_eval = next((e for e in dec.ranked_strategies if e.strategy_id == "wait_and_observe"), dec.ranked_strategies[-1])
    best_eval = dec.ranked_strategies[0]
    ms = (time.perf_counter() - t0_wall) * 1000.0

    return RollingRoundRecord(
        round_idx=0,
        stage_label=f"t={t_init / 24.0:+.1f}d [0.ドアトリアージ:主訴・体温のみ / Door Triage]",
        t_h=t_init,
        n_obs=len(r0_obs),
        n_actions_so_far=0,
        top_leaf=top_leaf,
        top_leaf_prob=post.disease_post[top_leaf],
        top_parent=top_parent,
        top_parent_prob=post.parent_post[top_parent],
        true_leaf_prob=None,
        true_parent_prob=None,
        p_unknown=float(prim_coinf_map.get("__unknown__", post.full_belief_with_unknown["__unknown__"])),
        verdict=post.verdict,
        parent_verdict=post.parent_verdict,
        recommended_action=rec_act,
        p_redline_wait_48h=wait_eval.p_redline_danger_48h,
        p_redline_best_48h=best_eval.p_redline_danger_48h,
        prior_tx_efficacy={},
        ordered_tests=tuple(t.item_id for t in next_tests),
        newly_unsealed=(),
        elapsed_ms=ms,
        top_hypothesis=top_hyp,
        top_hypothesis_prob=top_hyp_prob,
        pre_action_specimens=dec.pre_action_specimens,
        clinical_sequence_ja_en=dec.clinical_sequence_ja_en,
        recommended_regimen_id=dec.recommended_regimen.regimen_id if dec.recommended_regimen is not None else None,
        recommended_regimen_cov=(
            dec.recommended_regimen.expected_microbial_coverage if dec.recommended_regimen is not None else None
        ),
        decision_status=dec.status,
        posterior=post,
        decision=dec,
        evoi_tests=tuple(next_tests),
    )


def print_episode_play_by_play(ep: RollingEpisodeSummary, cards: dict[str, DiseaseCard], vocab: Vocab) -> None:
    """打印单份病例的完整逐轮打牌实况回放。"""
    if ep.true_leaf and ep.true_leaf in cards:
        truth_str = f"{cards[ep.true_leaf].name_ja} / {cards[ep.true_leaf].name_en} ({ep.true_leaf}, parent={ep.true_parent})"
    elif ep.label_ja_en and ep.label_ja_en != ep.case_id:
        truth_str = f"OUT-OF-DECK ({ep.label_ja_en})"
    else:
        truth_str = f"unspecified ({ep.case_id})"
    env_str = (
        ", ".join(f"{e.item_id}={'POS' if e.value >= 0.5 else 'NEG'}@{e.available_h/24.0:.1f}d" for e in ep.sealed_available)
        if ep.sealed_available
        else "none"
    )
    print(f"\n=== Rolling-Horizon Clinical Poker: {ep.case_id} ===")
    print(f"  Ground Truth : {truth_str}")
    print(f"  Sealed Assays: {env_str}")
    for r in ep.rounds:
        top_c = cards[r.top_leaf]
        if r.top_hypothesis and "+" in r.top_hypothesis:
            h_parts = [p for p in r.top_hypothesis.split("+") if p in cards]
            if len(h_parts) == 2:
                ca, cb = cards[h_parts[0]], cards[h_parts[1]]
                hyp_disp = f"{ca.name_ja}＋{cb.name_ja}/{ca.name_en}+{cb.name_en} ({r.top_hypothesis}:{r.top_hypothesis_prob:5.1%})"
            else:
                hyp_disp = f"{r.top_hypothesis}({r.top_hypothesis_prob:5.1%})"
        elif r.top_hypothesis == "__unknown__":
            hyp_disp = f"名簿外疾患/Outside-deck (__unknown__:{r.top_hypothesis_prob:5.1%}; top_in_deck={top_c.name_ja}/{top_c.name_en}:{r.top_leaf_prob:5.1%})"
        else:
            hyp_disp = f"{top_c.name_ja}/{top_c.name_en} ({r.top_leaf}:{r.top_leaf_prob:5.1%})"
        unseal_tag = f" | UNSEALED={list(r.newly_unsealed)}" if r.newly_unsealed else ""
        tx_tag = (
            " | tx_eff=" + ",".join(f"{k}:{v:.0%}" for k, v in r.prior_tx_efficacy.items())
            if r.prior_tx_efficacy
            else ""
        )
        reg_tag = ""
        if r.recommended_regimen_id is not None:
            cov_pct = f":{r.recommended_regimen_cov:.0%}" if r.recommended_regimen_cov is not None else ""
            reg_tag = f" | regimen={r.recommended_regimen_id}{cov_pct}"
        if r.pre_escalation_regimen_id is not None:
            reg_tag += f" | pre_tx_escalation={r.pre_escalation_regimen_id}"
        if r.deescalation_regimen_id is not None:
            ag_spec = ANTIMICROBIAL_AGENTS.get(r.deescalation_regimen_id)
            deesc_lbl = (
                f"{ag_spec.short_code}({r.deescalation_regimen_id})"
                if ag_spec is not None
                else r.deescalation_regimen_id
            )
            reg_tag += f" | deesc_48h={deesc_lbl}"
        pre_spec_tag = (
            f" | pre_specimens={list(r.pre_action_specimens)} [{r.clinical_sequence_ja_en}]"
            if r.pre_action_specimens
            else f" | seq=[{r.clinical_sequence_ja_en}]"
        )
        ord_names = [f"{vocab.items[t].name_ja}/{vocab.items[t].name_en}({t})" if t in vocab.items else t for t in r.ordered_tests[:4]]
        print(
            f"  [R{r.round_idx}] {r.stage_label:28s} | obs={r.n_obs:2d}, tx={r.n_actions_so_far} | "
            f"top_hyp={hyp_disp} | "
            f"parent={r.top_parent}({r.top_parent_prob:5.1%}), unk={r.p_unknown:4.1%} | verdict={r.verdict:11s} | "
            f"play={r.recommended_action:32s} (redline {r.p_redline_wait_48h:.0%}->{r.p_redline_best_48h:.0%})"
            f"{reg_tag}{pre_spec_tag}{tx_tag}{unseal_tag} | EVOI_orders={ord_names} | {r.elapsed_ms:.0f}ms"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Rolling-Horizon Sequential Clinical Poker on a case JSON.")
    parser.add_argument("case_json", type=str, help="Path to case JSON")
    parser.add_argument("--true-leaf", type=str, default=None)
    parser.add_argument("--true-parent", type=str, default=None)
    args = parser.parse_args(argv)

    vocab = load_v6_vocab()
    cards = load_all_cards(Path(__file__).resolve().parent / "cards", vocab)
    ep = run_rolling_horizon_case(
        args.case_json,
        cards,
        vocab,
        true_leaf=args.true_leaf,
        true_parent=args.true_parent,
    )
    print_episode_play_by_play(ep, cards, vocab)
    return 0


if __name__ == "__main__":
    sys.exit(main())
