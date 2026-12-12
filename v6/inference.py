"""V6 贝叶斯轨迹推理与校准拒答层（只划掉不加冕：叶层 + 父层 + 双病叠加 + 器官耦合开放世界槽位）。

核心原理（第一性原理数学涌现，零临床 if-else 补丁）：
1. 器官耦合的开放世界人体基线 (`compute_open_world_organ_loglik`)：
   未知疾病（`__unknown__`）与名单内疾病住在同一具人体（`organ_faucets.json` + 锁死半衰期浴缸）中。
   因此单纯的全身性 IL-6 発熱・炎症反応（発熱 / Fever + 白血球増多 / Leukocytosis + CRP高値 / Elevated CRP）在缺乏局灶解剖影像与病原学证据前，
   不再相对 `__unknown__` 白赚 +15 nats 而草率加冕肺炎（Pneumonia）；一旦局灶证据（胸部画像コンソリデーション / Pulmonary consolidation、
   胆管拡張 / Biliary duct dilation、胆嚢壁肥厚 / Gallbladder wall thickening、尿中レジオネラ抗原 / Legionella urinary antigen、
   膿尿・尿培養 / Pyuria or urine culture 等）到位，对应疾病卡立即获得 +2.5 ~ +6 nats 净优势并收敛至 `identified`。
2. 轨迹级有界意外惩罚：未知/合并症宽尾分布 `comp_unknown` 同时具备宽水平方差与宽形状偏离方差，
   且每项似然与 `p_unknown` 以 ε=0.05 混合 -> 数学上保证任何单一项异常轨迹（如合并未控糖尿病血糖 515->198）
   相对 `p_unknown` 最多扣 |ln(0.05)| ≈ 3.0 nats，并自动归入 `residual_items`。
3. 可加性多病叠加（Additive Multi-Disease Superposition `{A + B}`）：
   当单卡存在互补的未解释残余异常所见时，自动评估上游 6 通道相加 (`u_a + u_b` 经 `organ_faucets.json`) + 局灶二值项 Noisy-OR +
   局灶连续项变换空间偏移相加，并施加奥卡姆剃刀先验惩罚 `LOG_COINFECTION_PRIOR_PENALTY = ln(0.035)`。
   单病足够解释时由奥卡姆先验压制双病；真正合并感染（如 ウイルス性肺炎 / Viral pneumonia + 細菌性肺炎 / Bacterial pneumonia）时自然涌现 `coinfection_identified`。
4. 治疗未生效分支边际化：对病例中已发生的治疗自动按 `p_effective` 边际化【生效 vs 未生效(耐药/引流前)】。
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np

from vocab.vocab import Item, Vocab

from .fast_kernel import (
    DEFAULT_DT_H,
    LatentGridSpec,
    build_latent_grid,
    compute_card_channels_batch,
    simulate_card_batch,
)
from .microbiology import (
    ANTIMICROBIAL_AGENTS,
    compute_regimen_coverage,
    infer_pathogen_posterior,
    resolve_agents_from_action,
    routine_culturable_fraction,
)
from .open_world import compute_open_world_organ_loglik
from .physiology import (
    BATHTUB_SPECS,
    CHANNELS,
    CONSTITUTIONAL_INFLAMMATORY_ITEMS,
    apply_steroid_demargination_to_trajectories,
    compute_action_physiological_effects,
    compute_organ_trajectories,
    compute_systemic_coupled_readouts,
    exact_bathtub_integrate,
    patient_sensorium_reliability,
)
from .schema import DiseaseCard, FocalReadout, V6Patient, channel_organ_fraction_affected

EPS_OUTLIER: float = 0.05
LOG_EPS_OUTLIER: float = math.log(EPS_OUTLIER)
LOG_One_MINUS_EPS: float = math.log(1.0 - EPS_OUTLIER)
AR_JIT_TAU_H: float = 24.0
AR_DEV_TAU_H: float = 120.0
AR_UNK_DEV_TAU_H: float = 72.0
LOG2PI: float = math.log(2.0 * math.pi)
PRIOR_UNKNOWN_MASS: float = 0.20  # 牌堆外"鬼牌（名单外疾病家族）"与 4 个已知父家族均等对齐的开放世界先验 (1 / (4 + 1) = 0.20)
LOG_COINFECTION_PRIOR_PENALTY: float = math.log(0.035)  # 奥卡姆剃刀：双病并发相对单病的先验惩罚 (~ -3.35 nats)
IDENTIFIED_MIN_OPEN_LOG_BF: float = 1.40  # 单病或父组加冕 identified 需相对开放世界人体基线具备真实局灶区分度

STRUCTURAL_BINARY_CATS: frozenset[str] = frozenset({
    "imaging",
    "csf",
    "microbiology_presentation",
    "microbiology_rapid",
    "other_fluid",
    "neuro",
})
OBJECTIVE_ORGAN_ANCHOR_CATS: frozenset[str] = STRUCTURAL_BINARY_CATS | frozenset({"urinalysis"})
CORE_ORGAN_LAB_CATS: frozenset[str] = frozenset({
    "lab_liver",
    "lab_inflammation",
    "blood_gas",
    "csf",
    "lab_other",
})
LOG_STRUCTURAL_VIOLATION_DISCOUNT: float = -3.20  # 结构性契约违背（核心标志物否定 / 未解释异常超载 / 低解释度核心轨迹失配）在开放世界信念中的对数折减


def _is_high_specificity_structural_binary(it_meta: Item) -> bool:
    """判定二值所见是否属于高特异度解剖/病原学/罕见床旁体征（健康人群基线率极低，未声称且自身无局灶器质性锚定时构成结构性矛盾）：
    - 器质性影像 / 髄液 / 微生物学 / 体腔液 / 客观神经学缺损 (`STRUCTURAL_BINARY_CATS`) 且基线率 `p0 <= 0.02`；
    - 极高特异度罕见床旁体征 (`physical` / `physical_exam` / `sign`) 且基线率 `p0 <= 0.005`（与 `_binary_noise_params` 的高特异层一致）。
    """
    if it_meta.kind != "binary":
        return False
    p0_raw = float(it_meta.healthy_prevalence or 0.01)
    if it_meta.category in STRUCTURAL_BINARY_CATS and p0_raw <= 0.02:
        return True
    if it_meta.category in ("physical", "physical_exam", "sign") and p0_raw <= 0.005:
        return True
    if it_meta.category == "symptom" and p0_raw <= 0.0025:
        return True
    return False


def _logsumexp(arr: np.ndarray, axis: int = -1) -> np.ndarray:
    m = np.max(arr, axis=axis, keepdims=True)
    return (m + np.log(np.sum(np.exp(arr - m), axis=axis, keepdims=True))).squeeze(axis)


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


@dataclass(frozen=True)
class GaussianCovBlock:
    chol: np.ndarray       # (M, M) lower-triangular Cholesky
    inv_chol: np.ndarray   # (M, M) L^{-1}，让批量残差打分变成一次矩阵乘法 L^{-1} @ R
    logdet: float


def _build_cov_block(
    t_h: np.ndarray,
    s_off: float,
    s_dev: float,
    s_jit: float,
    dev_tau_h: float = AR_DEV_TAU_H,
    extra_diag_var: np.ndarray | None = None,
) -> GaussianCovBlock:
    m = len(t_h)
    dt = np.abs(t_h[:, None] - t_h[None, :])
    cov = (
        (s_off ** 2) * np.ones((m, m), dtype=np.float64)
        + (s_dev ** 2) * np.exp(-dt / dev_tau_h)
        + (s_jit ** 2) * np.exp(-dt / AR_JIT_TAU_H)
        + 1e-7 * np.eye(m, dtype=np.float64)
    )
    if extra_diag_var is not None:
        cov += np.diag(np.asarray(extra_diag_var, dtype=np.float64))
    chol = np.linalg.cholesky(cov)
    inv_chol = np.linalg.solve(chol, np.eye(m, dtype=np.float64))
    logdet = float(2.0 * np.sum(np.log(np.diag(chol))))
    return GaussianCovBlock(chol=chol, inv_chol=inv_chol, logdet=logdet)


INNOV_OUTLIER_EPS: float = 0.035
INNOV_OUTLIER_TAU: float = 6.5
INNOV_RECOVERY_TAU: float = 2.1
LOG_ONE_MINUS_INNOV_EPS: float = math.log(1.0 - INNOV_OUTLIER_EPS)
LOG_INNOV_EPS_OVER_TAU: float = math.log(INNOV_OUTLIER_EPS / INNOV_OUTLIER_TAU)
LOG_INNOV_EPS_OVER_REC_TAU: float = math.log(INNOV_OUTLIER_EPS / INNOV_RECOVERY_TAU)


def _score_block_batch(
    y_vec: np.ndarray,
    mu_batch: np.ndarray,
    cov: GaussianCovBlock,
    h_mid: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """给定观测 y_vec (M,) 与批量预测均值 mu_batch (G, M)，一次矩阵乘算出 (logpdf(G,), z2_per_df(G,))。

    对 M >= 2 的多时间点纵向序列，在精确归一化 Cholesky 因果新息空间 white = L^{-1}(y - μ) 上：
    - 第 0 维 z_0（整体疾病基线/水平）保持严格高斯 N(0, 1)，且 z2 检验量同时保留持久水平偏移 0.70·z_0^2（防多时间点采样稀释严重水平失配）；
    - 后续因果步进新息 z_1..z_{M-1} 采用非对称方向感知混合新息密度：
      * 背离健康基线方向的一过性冲高（如 ICU 激素致某日 WBC 尖峰、术中乳酸尖峰）保留宽尾 τ = 6.5 有界意外保护；
      * 朝向健康基线方向的快速排空恢复（`|y_k - h_mid| + 0.15 < |μ_k - h_mid|`，如治疗起效后 プロカルシトニン / PCT 快速归零）采用紧致恢复尾 τ_rec = 2.6，
        使快速恢复在因果方向上奖励治疗起效分支而非拉平耐药失控分支。
    """
    m = len(y_vec)
    diff = y_vec[None, :] - mu_batch  # (G, M)
    white = diff @ cov.inv_chol.T     # (G, M)
    if m < 2:
        quad = np.sum(white * white, axis=-1)  # (G,)
        logpdf = -0.5 * (m * LOG2PI + cov.logdet + quad)
        return logpdf, quad / max(m, 1)

    z0_sq = white[:, 0] * white[:, 0]
    zk_sq = white[:, 1:] * white[:, 1:]  # (G, M-1)
    if h_mid is not None:
        # 因果非对称排空判据：仅当观测 y_k 显著向健康基线回落，而模型预测 μ_k 却持续高位停滞/上升（如未起效耐药分支 eff=False）时，
        # 撤除 6.5σ 外れ値保护并启用紧致恢复尾 τ_rec = 2.1；若模型自身已在向健康方向消退（eff=True），则个体更快排空（如 CRRT/肾排泄差异）保留宽尾保护。
        y_dist_cur = np.abs(y_vec[None, 1:] - h_mid)
        y_dist_prev = np.abs(y_vec[None, :-1] - h_mid)
        mu_dist_cur = np.abs(mu_batch[:, 1:] - h_mid)
        mu_dist_prev = np.abs(mu_batch[:, :-1] - h_mid)
        obs_normalizing = (y_dist_cur + 0.15 < mu_dist_cur) & (y_dist_cur + 0.10 < y_dist_prev)
        pred_non_resolving = mu_dist_cur >= (mu_dist_prev - 0.08)
        contradicts_persistence = obs_normalizing & pred_non_resolving
        tau_sq = np.where(
            contradicts_persistence,
            INNOV_RECOVERY_TAU * INNOV_RECOVERY_TAU,
            INNOV_OUTLIER_TAU * INNOV_OUTLIER_TAU,
        )
        log_eps_over_tau = np.where(contradicts_persistence, LOG_INNOV_EPS_OVER_REC_TAU, LOG_INNOV_EPS_OVER_TAU)
        log_mix_k = np.logaddexp(
            LOG_ONE_MINUS_INNOV_EPS - 0.5 * zk_sq,
            log_eps_over_tau - 0.5 * (zk_sq / tau_sq),
        )
    else:
        log_mix_k = np.logaddexp(
            LOG_ONE_MINUS_INNOV_EPS - 0.5 * zk_sq,
            LOG_INNOV_EPS_OVER_TAU - 0.5 * (zk_sq / (INNOV_OUTLIER_TAU * INNOV_OUTLIER_TAU)),
        )
    eff_zk_sq = -2.0 * log_mix_k  # 等效有界卡方新息贡献 >= 0
    eff_quad = z0_sq + np.sum(eff_zk_sq, axis=-1)
    logpdf = -0.5 * (m * LOG2PI + cov.logdet + z0_sq) + np.sum(log_mix_k, axis=-1)
    z2_metric = np.maximum(eff_quad / max(m, 1), 0.70 * z0_sq)
    return logpdf, z2_metric


def _binary_noise_params(it: Item) -> tuple[float, float, float]:
    """返回二值所见的 (p0, q_unk, eps_mix)：
    床旁非特异听诊/查体（如 肺ラ音 / crackles, category == 'physical' 且 p0 >= 0.015）在急性期住院患者中存在一定偶发背景率；
    器质性影像、微生物学与特异性查体体征（p0 <= 0.01，如 筋力低下 / muscle_weakness、関節腫脹 / joint_swelling 等）保持高特异度 ε=0.04。
    """
    p0 = min(max(float(it.healthy_prevalence or 0.01), 0.002), 0.50)
    if it.category in ("physical", "physical_exam", "sign") and p0 >= 0.015:
        q_unk = min(max(p0, 0.25), 0.50)
        eps_mix = 0.14
    else:
        q_unk = min(max(p0, 0.18), 0.50)
        eps_mix = 0.04
    return p0, q_unk, eps_mix


@dataclass(frozen=True)
class PreparedItemEvidence:
    item_id: str
    kind: str  # "continuous" | "binary" | "censored"
    t_h: np.ndarray
    y_trans: np.ndarray          # continuous 为 transform 后数值；binary 为 0/1；censored 为阈值 transform 值
    censor_rules: tuple[str, ...] = ()
    cov_healthy: GaussianCovBlock | None = None
    cov_unknown: GaussianCovBlock | None = None
    cov_story_default: GaussianCovBlock | None = None
    log_p_healthy: float = 0.0
    log_p_unknown: float = 0.0
    is_markedly_abnormal: bool = False
    obs_weights: np.ndarray | None = None


def prepare_patient_evidence(patient: V6Patient, vocab: Vocab) -> dict[str, list[PreparedItemEvidence]]:
    """按词表项把病人观察整理成去重后的连续轨迹块、截断块与二值块，并预分解与疾病无关的协方差矩阵。"""
    cont_pts: dict[str, dict[int, float]] = {}
    censor_pts: dict[str, list[tuple[float, str, float]]] = {}
    bin_pts: dict[str, dict[int, float]] = {}

    for o in patient.observations:
        if o.item_id not in vocab.items:
            continue
        it = vocab.items[o.item_id]
        if o.censor_rule is not None and o.censor_threshold is not None:
            censor_pts.setdefault(o.item_id, []).append((o.t_h, o.censor_rule, float(o.censor_threshold)))
        elif it.kind == "continuous" and o.value is not None:
            hour_bucket = int(round(o.t_h))
            cont_pts.setdefault(o.item_id, {})[hour_bucket] = float(o.value)
        elif it.kind == "binary" and o.value is not None:
            day_bucket = int(round(o.t_h / 24.0))
            prev = bin_pts.setdefault(o.item_id, {}).get(day_bucket)
            val = 1.0 if o.value >= 0.5 else 0.0
            bin_pts[o.item_id][day_bucket] = max(prev, val) if prev is not None else val

    prepared: dict[str, list[PreparedItemEvidence]] = {}

    # 若宿主存在慢性腎予備能/肝予備能低下 (HostModifiers)，计算无急性病驱动 (U=0) 时的宿主静息器官基线稳态，
    # 使慢性維持透析基线 Cr/BUN 等由宿主慢性排泄底子对全体疾病卡与 U_open 统一中立解释，绝不伪装成新发败血症性 ATN。
    has_chronic_renal_mod = patient.modifiers.renal_capacity < 0.99
    has_chronic_liver_mod = patient.modifiers.liver_capacity < 0.99
    host_rest_steady: dict[str, float] = {}
    if has_chronic_renal_mod or has_chronic_liver_mod:
        zero_u_rest = np.zeros((len(CHANNELS), 24), dtype=np.float64)
        rest_trajs = compute_organ_trajectories(zero_u_rest, dt_h=2.0, modifiers=patient.modifiers)
        host_rest_steady = {k: float(v[-1]) for k, v in rest_trajs.items()}

    # 1. 连续数值轨迹块
    for item_id, bucket_map in cont_pts.items():
        it = vocab.items[item_id]
        sorted_hours = sorted(bucket_map.keys())
        t_arr = np.asarray(sorted_hours, dtype=np.float64)
        y_arr = np.asarray([it.transform(bucket_map[h]) for h in sorted_hours], dtype=np.float64)

        h_mid = it.healthy_mid_log()
        h_sig = it.healthy_sigma()

        # 临床参考上限/下限 (ULN/LLN) 连续边界平滑：当词表 ULN 宽于 healthy_range[1]（如血小板 healthy_range=[150,350], ULN=450）
        # 且观测位于上侧正常/临界区时，令 ULN 对应 ~2σ，防止 451 × 10^9/L (1.002×ULN) 被误判为 4σ 器质性剧变，同时保持下侧血小板减少灵敏度不变。
        if it.uln is not None and float(np.min(y_arr)) > h_mid:
            z_uln = it.transform(float(it.uln))
            if z_uln > h_mid + 2.0 * h_sig:
                h_sig = max(h_sig, 0.5 * (z_uln - h_mid))
        elif it.lln is not None and float(np.max(y_arr)) < h_mid:
            z_lln = it.transform(float(it.lln))
            if z_lln < h_mid - 2.0 * h_sig:
                h_sig = max(h_sig, 0.5 * (h_mid - z_lln))

        if has_chronic_renal_mod and item_id in ("serum_creatinine", "blood_urea_nitrogen") and item_id in host_rest_steady:
            h_mid = it.transform(host_rest_steady[item_id])
            if item_id == "serum_creatinine":
                h_sig = max(BATHTUB_SPECS[item_id].spread_log_or_lin / max(patient.modifiers.renal_capacity, 0.12), h_sig)
            else:
                h_sig = max(BATHTUB_SPECS[item_id].spread_log_or_lin / math.sqrt(max(patient.modifiers.renal_capacity, 0.08)), h_sig)

        s_jit = 0.14 if it.log_scale else 0.25 * h_sig
        s_unk = 2.60 if it.log_scale else max(12.0 * it.healthy_sigma(), 3.0 * h_sig, 1e-3)

        cov_h = _build_cov_block(t_arr, s_off=h_sig, s_dev=0.50 * h_sig, s_jit=s_jit)
        cov_u = _build_cov_block(t_arr, s_off=s_unk, s_dev=0.75 * s_unk, s_jit=s_jit, dev_tau_h=AR_UNK_DEV_TAU_H)

        if item_id in BATHTUB_SPECS:
            base_sp = BATHTUB_SPECS[item_id].spread_log_or_lin
            if has_chronic_renal_mod and item_id == "serum_creatinine":
                base_sp = base_sp / max(patient.modifiers.renal_capacity, 0.12)
            elif has_chronic_renal_mod and item_id == "blood_urea_nitrogen":
                base_sp = base_sp / math.sqrt(max(patient.modifiers.renal_capacity, 0.08))
            s_story = max(base_sp, h_sig)
        else:
            s_story = max(1.5 * h_sig, 0.35 if it.log_scale else h_sig)

        # Rocke-Lorenzato 二成分分析/生理誤差則（仅在多时间点纵向序列 M >= 2 时激活基线-峰值跨区容差）：
        # 1) 线性生命体征/血常规（体温/乳酸/WBC）在跨时刻演化时的步进波动与 s_story 成比例；
        # 2) 低基线对数指标（如 CRP: basal=1.0 而健康上限 ULN=5.0，ln(ULN/basal) > s_story）在接近健康基线低值区受加性背景波动主导，
        #    而高基线酶学指标（如 ALP/ALT/AST: ln(ULN/basal) <= s_story）无额外膨胀，高值区亦完全退化为原乘性对数误差。
        s_jit_story = s_jit
        floor_var: np.ndarray | None = None
        if len(t_arr) >= 2:
            if not it.log_scale:
                s_jit_story = max(s_jit, 0.40 * s_story)
            elif it.healthy_range is not None:
                h_lo = max(float(it.healthy_range[0]), 1e-4)
                h_hi = max(float(it.healthy_range[1]), h_lo * 1.5)
                basal_ref = BATHTUB_SPECS[item_id].basal if item_id in BATHTUB_SPECS else math.sqrt(h_lo * h_hi)
                healthy_gap = max(math.log(max(h_hi / max(basal_ref, 1e-4), 1.0)) - s_story, 0.0)
                eff_low_gap = max(1.25 * healthy_gap, 0.85)
                raw_vals = np.asarray([max(bucket_map[h], 1e-6) for h in sorted_hours], dtype=np.float64)
                d_floor = eff_low_gap * (2.0 * h_hi) / np.maximum(raw_vals + h_hi, 2.0 * h_hi)
                floor_var = d_floor * d_floor

        cov_s = _build_cov_block(t_arr, s_off=s_story, s_dev=0.55 * s_story, s_jit=s_jit_story, extra_diag_var=floor_var)

        h_mu_batch = np.full((1, len(t_arr)), h_mid, dtype=np.float64)
        lp_h_arr, z2_h_arr = _score_block_batch(y_arr, h_mu_batch, cov_h)
        lp_u_arr, _ = _score_block_batch(y_arr, h_mu_batch, cov_u)
        lp_h = float(lp_h_arr[0])
        lp_u = float(lp_u_arr[0])
        is_abn = False if it.category == "context" else ((lp_h - lp_u < -1.8) or (float(z2_h_arr[0]) > 5.5))

        prepared.setdefault(item_id, []).append(
            PreparedItemEvidence(
                item_id=item_id,
                kind="continuous",
                t_h=t_arr,
                y_trans=y_arr,
                cov_healthy=cov_h,
                cov_unknown=cov_u,
                cov_story_default=cov_s,
                log_p_healthy=lp_h,
                log_p_unknown=lp_u,
                is_markedly_abnormal=is_abn,
            )
        )

    # 2. 截断/定性连续项（仅保留附近 ±8h 内无精确数值的记录）
    for item_id, c_list in censor_pts.items():
        it = vocab.items[item_id]
        if it.kind != "continuous":
            continue
        existing_hours = set(cont_pts.get(item_id, {}).keys())
        kept = [
            (th, rule, thr)
            for (th, rule, thr) in c_list
            if not any(abs(th - eh) <= 8.0 for eh in existing_hours)
        ]
        if not kept:
            continue
        t_arr = np.asarray([k[0] for k in kept], dtype=np.float64)
        y_thr = np.asarray([it.transform(k[2]) for k in kept], dtype=np.float64)
        rules = tuple(k[1] for k in kept)
        h_mid = it.healthy_mid_log()
        h_sig = it.healthy_sigma()
        s_unk = 2.60 if it.log_scale else max(12.0 * h_sig, 1e-3)

        lp_h = 0.0
        lp_u = 0.0
        for thr_z, rule in zip(y_thr, rules):
            if rule == "above":
                lp_h += float(_norm_logcdf(-thr_z, -h_mid, h_sig * 1.15))
                lp_u += float(_norm_logcdf(-thr_z, -h_mid, s_unk))
            else:
                lp_h += float(_norm_logcdf(thr_z, h_mid, h_sig * 1.15))
                lp_u += float(_norm_logcdf(thr_z, h_mid, s_unk))
        prepared.setdefault(item_id, []).append(
            PreparedItemEvidence(
                item_id=item_id,
                kind="censored",
                t_h=t_arr,
                y_trans=y_thr,
                censor_rules=rules,
                log_p_healthy=lp_h,
                log_p_unknown=lp_u,
                is_markedly_abnormal=False if it.category == "context" else (lp_h - lp_u < -1.5),
            )
        )

    # 3. 二值体征 / 症状 / 影像块（含同一病灶跨日持续存在的指数马尔可夫创新权重 w_k = 1 - exp(-Δt_k / τ_persist)，极性翻转时 w_k = 1.0）
    for item_id, day_map in bin_pts.items():
        it = vocab.items[item_id]
        sorted_days = sorted(day_map.keys())
        t_arr = np.asarray([d * 24.0 for d in sorted_days], dtype=np.float64)
        y_arr = np.asarray([day_map[d] for d in sorted_days], dtype=np.float64)
        tau_persist_h = 240.0 if it.category in STRUCTURAL_BINARY_CATS else 96.0
        w_arr = np.ones(len(t_arr), dtype=np.float64)
        for k_idx in range(1, len(t_arr)):
            if (y_arr[k_idx] > 0.5) and (y_arr[k_idx - 1] > 0.5):
                dt_k = max(float(t_arr[k_idx] - t_arr[k_idx - 1]), 0.0)
                w_arr[k_idx] = max(0.05, 1.0 - math.exp(-dt_k / tau_persist_h))
        p0, q_unk, _ = _binary_noise_params(it)
        lp_h = float(np.sum(w_arr * np.where(y_arr > 0.5, math.log(p0), math.log(1.0 - p0))))
        lp_u = float(np.sum(w_arr * np.where(y_arr > 0.5, math.log(q_unk), math.log(1.0 - q_unk))))
        is_abn = False if it.category == "context" else bool(np.any(y_arr > 0.5) and p0 <= 0.05)
        prepared.setdefault(item_id, []).append(
            PreparedItemEvidence(
                item_id=item_id,
                kind="binary",
                t_h=t_arr,
                y_trans=y_arr,
                log_p_healthy=lp_h,
                log_p_unknown=lp_u,
                is_markedly_abnormal=is_abn,
                obs_weights=w_arr,
            )
        )

    return prepared


@dataclass
class CardFitDetail:
    disease_id: str
    log_marginal_lik: float
    log_bf_vs_unknown: float
    grid: LatentGridSpec
    log_post_grid: np.ndarray         # (G,) 归一化对数后验
    map_index: int
    passes_fit: bool
    fit_fail_reasons: tuple[str, ...]
    item_log_bf: dict[str, float]     # 每项相对 flat unknown 宽尾的对数 Bayes factor (严格满足 >= ln(0.05))
    claimed_z2: dict[str, float]      # 声称连续项在 MAP 处的标准化残差均方
    residual_items: tuple[str, ...]   # 患者显著异常、但本疾病卡解释不了的残余所见（交前台/触发扩名单或双病叠加）
    action_efficacy_post: dict[str, float] = field(default_factory=dict)  # 推断该病人身上已用治疗实际起效的后验概率
    explained_pos_gain: float = 0.0
    unexplained_abn_penalty: float = 0.0
    grid_log_lik: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float64))
    pathogen_post: dict[str, float] = field(default_factory=dict)  # 贝叶斯更新后的 8 菌群起炎菌后验分布
    resolved_action_agents: dict[str, tuple[str, ...]] = field(default_factory=dict)  # 已发生治疗解析出的具体抗菌薬分子
    mol_p_eff_by_action: dict[str, float] = field(default_factory=dict)
    item_gain_vs_healthy: dict[str, float] = field(default_factory=dict)  # 每项相对健康静息分布的对数似然净增益
    has_focal_organ_anchor: bool = False  # 是否已观察到该疾病卡声明的目标脏器/病因特异性阳性锚定（未锚定前不得加冕 identified）
    has_parent_organ_anchor: bool = False  # 是否已观察到该父器官家族的特异性阳性定位锚定


CardFitResult = CardFitDetail


@dataclass
class CoinfectionPairFit:
    pair_id: str
    disease_a: str
    disease_b: str
    log_marginal_lik: float
    log_bf_vs_unknown: float
    passes_fit: bool
    fit_fail_reasons: tuple[str, ...]
    residual_items: tuple[str, ...]
    action_efficacy_post: dict[str, float] = field(default_factory=dict)
    unexplained_abn_penalty: float = 0.0


@dataclass
class PosteriorSummary:
    verdict: str                      # "identified" | "coinfection_identified" | "split" | "expand_list"
    parent_verdict: str               # "identified" | "coinfection_identified" | "split" | "expand_list"
    disease_post: dict[str, float]    # 名单内单病归一化后验（供单卡排名展示与向后兼容）
    full_belief_with_unknown: dict[str, float]  # 含 "__unknown__" 鬼牌槽位的单病完整信念分布
    parent_post: dict[str, float]
    passing_parent_post: dict[str, float]
    log_lik_unknown: float
    fits: dict[str, CardFitDetail]
    top_residuals: tuple[str, ...]
    elapsed_ms: float = 0.0
    coinfection_post: dict[str, float] = field(default_factory=dict)
    primary_Plus_coinfection_belief: dict[str, float] = field(default_factory=dict)
    top_hypothesis: str = ""
    marginal_disease_presence: dict[str, float] = field(default_factory=dict)
    pair_fits: dict[str, CoinfectionPairFit] = field(default_factory=dict)

    @property
    def primary_plus_coinfection_belief(self) -> dict[str, float]:
        return self.primary_Plus_coinfection_belief


def extract_patient_context_flags(
    patient: V6Patient,
    vocab: Vocab | None = None,
) -> dict[str, float]:
    """現在時刻 `now_h` までに観測された上流 `category == 'context'` 項目（陽性 1.0 / 明示陰性 0.0）を重複排除して抽出する。"""
    now_h = patient.current_time_h()
    flags: dict[str, float] = {}
    for o in patient.observations:
        if o.t_h > now_h + 1e-9 or o.value is None:
            continue
        if vocab is not None:
            if o.item_id not in vocab.items or vocab.items[o.item_id].category != "context":
                continue
        val = 1.0 if float(o.value) >= 0.5 else 0.0
        prev = flags.get(o.item_id)
        flags[o.item_id] = max(prev, val) if prev is not None else val
    return flags


def compute_context_prior_log_shifts(
    cards: Mapping[str, DiseaseCard],
    patient: V6Patient,
    vocab: Vocab,
) -> dict[str, float]:
    """観測済み上流宿主背景・デバイス・曝露コンテキスト項目 (C -> D) から各疾患カードの対数事前オッズシフト `delta_ctx[d] ∈ [-0.80, 1.50]` を算出する。"""
    ctx_obs = extract_patient_context_flags(patient, vocab)
    if not ctx_obs:
        return {d: 0.0 for d in cards}

    shifts: dict[str, float] = {}
    for did, card in cards.items():
        acc = 0.0
        for cid, y_c in ctx_obs.items():
            it = vocab.items.get(cid)
            if it is None or it.category != "context":
                continue
            p_acute = min(max(3.0 * float(it.healthy_prevalence or 0.01), 0.02), 0.25)
            rr = min(max(float(card.context_prior_multiplier(cid)), 0.20), 10.0)
            if abs(rr - 1.0) <= 1e-12:
                continue
            p_c_given_d = (p_acute * rr) / (1.0 - p_acute + p_acute * rr)
            if y_c >= 0.5:
                delta = min(max(math.log(max(p_c_given_d, 1e-12) / p_acute), -0.55), 1.25)
            else:
                delta = min(
                    max(math.log(max(1.0 - p_c_given_d, 1e-12) / max(1.0 - p_acute, 1e-12)), -0.45),
                    0.25,
                )
            acc += delta
        shifts[did] = float(min(max(acc, -0.80), 1.50))
    return shifts


def score_single_card(
    card: DiseaseCard,
    patient: V6Patient,
    vocab: Vocab,
    prepared: dict[str, list[PreparedItemEvidence]],
    t_grid_h: np.ndarray,
    dt_h: float = DEFAULT_DT_H,
    log_lik_open_world: float | None = None,
    non_localizing_structural_items: frozenset[str] = frozenset(),
) -> CardFitDetail:
    """对单张疾病卡完成向量化轨迹生成、逐项有界意外打分、治疗起效后验推断、起炎菌贝叶斯后验更新与防假加冕检验。"""
    grid = build_latent_grid(card, patient)
    pathogen_dist: dict[str, float] = dict(getattr(card, "pathogen_distribution", {}) or {})
    now_h = patient.current_time_h()
    ctx_flags = extract_patient_context_flags(patient, vocab)
    r_sens = patient_sensorium_reliability(patient.observations, age_years=patient.age_years, now_h=now_h)
    resolved_action_agents: dict[str, tuple[str, ...]] = {}
    for act in sorted(patient.actions, key=lambda a: a.t_h):
        if act.t_h > now_h + 1e-9:
            continue
        ag = resolve_agents_from_action(act.action_id, getattr(act, "source_text", ""))
        if ag:
            prev_ag = resolved_action_agents.get(act.action_id, ())
            resolved_action_agents[act.action_id] = tuple(dict.fromkeys(prev_ag + ag))

    mol_p_eff_by_action: dict[str, float] = {}
    if pathogen_dist and grid.relevant_actions:
        obs_pathogen_post = infer_pathogen_posterior(pathogen_dist, patient.observations, context_flags=ctx_flags)
        best_broad_cov = max(
            (compute_regimen_coverage(obs_pathogen_post, (aid,)) for aid in ANTIMICROBIAL_AGENTS),
            default=0.85,
        )
        w_adj = grid.prior_weights.copy()
        changed_w = False
        for a_idx, rel_act in enumerate(grid.relevant_actions[:2]):
            eff = card.action_effects[rel_act.action_id]
            if eff.p_effective >= 0.98:
                continue
            act_agents = resolve_agents_from_action(rel_act.action_id, getattr(rel_act, "source_text", ""))
            if not act_agents:
                continue
            ref_eff = card.action_effects.get("start_antibiotics", eff)
            ref_p = max(
                eff.p_effective,
                ref_eff.p_effective if ref_eff.residual_drive < 0.999 else eff.p_effective,
            )
            anatomical_factor = min(1.0, ref_p / max(best_broad_cov, 0.85))
            p_mol = min(max(anatomical_factor * compute_regimen_coverage(obs_pathogen_post, act_agents), 0.02), 0.99)
            mol_p_eff_by_action[rel_act.action_id] = p_mol
            mask_col = grid.action_mask[:, a_idx]
            w_adj[mask_col] *= p_mol / max(eff.p_effective, 1e-9)
            w_adj[~mask_col] *= (1.0 - p_mol) / max(1.0 - eff.p_effective, 1e-9)
            changed_w = True
        if changed_w and float(np.sum(w_adj)) > 1e-15:
            w_adj /= np.sum(w_adj)
            grid = LatentGridSpec(
                onset_h=grid.onset_h,
                severity=grid.severity,
                decay_or_plateau_h=grid.decay_or_plateau_h,
                action_mask=grid.action_mask,
                relevant_actions=grid.relevant_actions,
                prior_weights=w_adj,
            )

    g_len = len(grid.onset_h)

    if not prepared:
        log_prior = np.log(np.maximum(grid.prior_weights, 1e-15))
        init_pathogen_post = (
            infer_pathogen_posterior(pathogen_dist, patient.observations, context_flags=ctx_flags)
            if pathogen_dist
            else {}
        )
        return CardFitDetail(
            disease_id=card.disease_id,
            log_marginal_lik=0.0,
            log_bf_vs_unknown=0.0,
            grid=grid,
            log_post_grid=log_prior,
            map_index=int(np.argmax(log_prior)),
            passes_fit=False,
            fit_fail_reasons=("no_observations",),
            item_log_bf={},
            claimed_z2={},
            residual_items=(),
            pathogen_post=init_pathogen_post,
            resolved_action_agents=resolved_action_agents,
            mol_p_eff_by_action=mol_p_eff_by_action,
        )

    active_bathtubs = card.active_bathtub_items()
    active_sys_items = card.active_systemic_coupled_items()
    has_ercp_tx = any(a.action_id == "ercp_biliary_drainage" and a.t_h <= now_h + 1e-9 for a in patient.actions)
    has_steroid_tx = any(a.action_id == "start_corticosteroids" and a.t_h <= now_h + 1e-9 for a in patient.actions)
    iatrogenic_items: set[str] = set()
    if has_ercp_tx:
        iatrogenic_items.update(("serum_amylase", "serum_lipase"))
    if has_steroid_tx:
        iatrogenic_items.update((
            "white_blood_cell_count",
            "neutrophil_fraction",
            "absolute_neutrophil_count",
            "lymphocyte_fraction",
            "absolute_lymphocyte_count",
        ))

    claimed_obs_items = tuple(
        k
        for k in prepared
        if vocab.items[k].category != "context"
        and ((k in active_bathtubs) or (k in active_sys_items) or (k in card.focal_readouts) or (k in iatrogenic_items))
    )
    trajs, _ = (
        simulate_card_batch(card, patient, grid, t_grid_h, vocab, only_items=claimed_obs_items)
        if claimed_obs_items
        else ({}, np.zeros((g_len, len(t_grid_h)), dtype=np.float64))
    )

    total_log_lik_grid = np.zeros(g_len, dtype=np.float64)
    total_log_flat_unk = 0.0

    per_item_core_ll: dict[str, np.ndarray] = {}
    per_item_bounded_ll: dict[str, np.ndarray] = {}
    per_item_unk_ll: dict[str, float] = {}
    per_item_healthy_ll: dict[str, float] = {}
    per_item_z2_grid: dict[str, np.ndarray] = {}
    negated_hallmarks: list[str] = []

    card_culturable_frac = routine_culturable_fraction(pathogen_dist)
    fastidious_blood_cx_contradiction = False
    t0_grid = float(t_grid_h[0])

    for item_id, blocks in prepared.items():
        it: Item = vocab.items[item_id]
        is_claimed_bathtub = item_id in active_bathtubs
        is_claimed_sys = item_id in active_sys_items
        is_claimed_iatro = item_id in iatrogenic_items
        focal = card.focal_readouts.get(item_id)
        if item_id == "blood_culture_positivity" and card_culturable_frac < 0.05 and any(
            float(np.max(b.y_trans)) > 0.5 for b in blocks
        ):
            # 標準一般血液培養ボトル発育則：非定型細胞内病原体（レジオネラ等）やウイルス・非感染性疾患は一般血液培養ボトルで発育不能
            focal = None
            fastidious_blood_cx_contradiction = True
        is_claimed = is_claimed_bathtub or is_claimed_sys or is_claimed_iatro or (focal is not None)
        traj_item = trajs.get(item_id) if is_claimed else None
        h_mid_item = it.healthy_mid_log() if it.kind == "continuous" else None

        item_core_acc = np.zeros(g_len, dtype=np.float64)
        item_bounded_acc = np.zeros(g_len, dtype=np.float64)
        item_unk_acc = 0.0
        item_healthy_acc = 0.0

        for blk in blocks:
            item_unk_acc += blk.log_p_unknown
            item_healthy_acc += blk.log_p_healthy if it.category != "context" else blk.log_p_unknown
            if traj_item is not None:
                pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, traj_item.shape[-1] - 1.000001)
                idx0 = np.floor(pos).astype(np.int64)
                frac = (pos - idx0)[None, :]  # (1, M)
                pred_raw = (1.0 - frac) * traj_item[:, idx0] + frac * traj_item[:, idx0 + 1]  # (G, M)
            else:
                pred_raw = None

            if blk.kind == "continuous":
                assert blk.cov_story_default is not None and blk.cov_healthy is not None
                if not is_claimed or pred_raw is None:
                    ll_core = np.full(g_len, blk.log_p_healthy, dtype=np.float64)
                else:
                    if it.log_scale:
                        mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9))
                    else:
                        mu_pred = pred_raw
                    cov_s = blk.cov_story_default
                    if has_ercp_tx and item_id in ("serum_amylase", "serum_lipase"):
                        s_ercp = max(0.75, 1.5 * it.healthy_sigma())
                        cov_s = _build_cov_block(blk.t_h, s_off=s_ercp, s_dev=0.60 * s_ercp, s_jit=0.22)
                    elif focal is not None and focal.peak_range is not None and item_id != "diastolic_blood_pressure":
                        span = abs(it.transform(focal.peak_range.high) - it.transform(focal.peak_range.low))
                        s_focal = max(span / 3.0, 1.2 * it.healthy_sigma())
                        s_jit = 0.14 if it.log_scale else 0.25 * it.healthy_sigma()
                        if len(blk.t_h) >= 2 and not it.log_scale:
                            s_jit = max(s_jit, 0.40 * s_focal)
                        cov_s = _build_cov_block(blk.t_h, s_off=s_focal, s_dev=0.55 * s_focal, s_jit=s_jit)

                    ll_story, z2_story = _score_block_batch(blk.y_trans, mu_pred, cov_s, h_mid=h_mid_item)
                    if has_ercp_tx and item_id in ("serum_amylase", "serum_lipase"):
                        fa = max(float(focal.fraction_affected) if focal is not None else 0.0, 0.55)
                    elif has_steroid_tx and item_id in (
                        "white_blood_cell_count",
                        "neutrophil_fraction",
                        "absolute_neutrophil_count",
                    ):
                        fa = max(card.organ_bathtub_fraction_affected(item_id, is_vital=False), 0.80)
                    elif item_id in BATHTUB_SPECS:
                        fa = card.organ_bathtub_fraction_affected(item_id, is_vital=(it.category == "vital"))
                    elif item_id == "diastolic_blood_pressure":
                        fa = 0.78
                    elif focal is not None:
                        fa = float(focal.fraction_affected)
                    elif has_steroid_tx and item_id in ("lymphocyte_fraction", "absolute_lymphocyte_count"):
                        fa = 0.75
                    else:
                        fa = 0.78 if it.category == "vital" else 0.96
                    if fa >= 0.999:
                        ll_core = ll_story
                    else:
                        ll_core = np.logaddexp(
                            math.log(fa) + ll_story,
                            math.log(1.0 - fa) + blk.log_p_healthy,
                        )
                    per_item_z2_grid[item_id] = z2_story

                # 报名表合同第 2 条严格定理形式：(1 - ε)·p_core + ε·p_unknown (保证单条目惩罚 >= ln(0.05))
                ll_bounded = np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)

            elif blk.kind == "censored":
                if not is_claimed or pred_raw is None:
                    ll_core = np.full(g_len, blk.log_p_healthy, dtype=np.float64)
                else:
                    if it.log_scale:
                        mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9))
                    else:
                        mu_pred = pred_raw
                    sig = (BATHTUB_SPECS[item_id].spread_log_or_lin if item_id in BATHTUB_SPECS else 1.5 * it.healthy_sigma())
                    ll_c = np.zeros(g_len, dtype=np.float64)
                    for m_idx, (thr_z, rule) in enumerate(zip(blk.y_trans, blk.censor_rules)):
                        if rule == "above":
                            ll_c += _norm_logcdf(-thr_z, -mu_pred[:, m_idx], sig)
                        else:
                            ll_c += _norm_logcdf(thr_z, mu_pred[:, m_idx], sig)
                    ll_core = ll_c
                ll_bounded = np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)

            else:  # binary
                w_vec = blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans)
                w_row = w_vec[None, :]
                if it.category == "context":
                    # 上流宿主背景・デバイス・曝露リスク因子 (C -> D) は下流所見尤度から厳密に因果分離（100% 中立：log_bf_open を一切膨張させない）
                    ll_core = np.full(g_len, blk.log_p_unknown, dtype=np.float64)
                    ll_bounded = np.full(g_len, blk.log_p_unknown, dtype=np.float64)
                else:
                    p0_raw = float(it.healthy_prevalence or 0.01)
                    _, q_unk, eps_bin = _binary_noise_params(it)
                    p_s = min(max(p0_raw, 0.005), 0.985)
                    if pred_raw is None:
                        p_m = (1.0 - eps_bin) * p_s + eps_bin * q_unk
                        val_core = float(np.sum(w_vec * np.where(blk.y_trans > 0.5, math.log(p_s), math.log(1.0 - p_s))))
                        val_bnd = float(np.sum(w_vec * np.where(blk.y_trans > 0.5, math.log(p_m), math.log(1.0 - p_m))))
                        ll_core = np.full(g_len, val_core, dtype=np.float64)
                        ll_bounded = np.full(g_len, val_bnd, dtype=np.float64)
                    else:
                        p_true = np.clip(pred_raw, 0.005, 0.985)  # (G, M)
                        if it.category == "symptom" and r_sens < 1.0 - 1e-12:
                            p_mat = np.clip(r_sens * p_true + (1.0 - r_sens) * p_s, 0.005, 0.985)
                        else:
                            p_mat = p_true
                        y_row = blk.y_trans[None, :]
                        ll_core = np.sum(w_row * np.where(y_row > 0.5, np.log(p_mat), np.log(1.0 - p_mat)), axis=-1)
                        p_mix = (1.0 - eps_bin) * p_mat + eps_bin * q_unk
                        ll_bounded = np.sum(w_row * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)

                    hallmark_thr = 0.80 if it.category == "microbiology_rapid" else 0.85
                    if (
                        focal is not None
                        and focal.p_present is not None
                        and focal.p_present >= hallmark_thr
                        and it.category in ("imaging", "csf", "microbiology_presentation", "microbiology_rapid", "other_fluid")
                    ):
                        if np.all(blk.y_trans < 0.5):
                            negated_hallmarks.append(item_id)

            item_core_acc += ll_core
            item_bounded_acc += ll_bounded

        per_item_core_ll[item_id] = item_core_acc
        per_item_bounded_ll[item_id] = item_bounded_acc
        per_item_unk_ll[item_id] = item_unk_acc
        per_item_healthy_ll[item_id] = item_healthy_acc
        total_log_lik_grid += item_bounded_acc
        total_log_flat_unk += item_unk_acc

    log_prior = np.log(np.maximum(grid.prior_weights, 1e-15))
    exposure_prior_penalty = 0.0
    if (
        card.driver_mode == "exposure"
        and not patient.exposures
        and not any(a.action_id == "stop_suspected_drug" for a in patient.actions)
    ):
        exposure_prior_penalty = math.log(0.10) if getattr(patient, "exposure_inquired", False) else math.log(0.35)

    log_joint = log_prior + total_log_lik_grid
    log_marginal = float(_logsumexp(log_joint, axis=0)) + exposure_prior_penalty
    log_post_grid = (log_prior + total_log_lik_grid) - float(_logsumexp(log_joint, axis=0))
    map_idx = int(np.argmax(log_post_grid))
    ref_unk_ll = log_lik_open_world if log_lik_open_world is not None else total_log_flat_unk
    log_bf_open = log_marginal - ref_unk_ll
    log_bf_flat = log_marginal - total_log_flat_unk

    post_w = np.exp(log_post_grid)
    act_eff_post: dict[str, float] = {}
    for a_idx, act in enumerate(grid.relevant_actions):
        act_eff_post[act.action_id] = float(np.sum(post_w[grid.action_mask[:, a_idx]]))

    failed_agents: list[str] = []
    for aid, p_worked in act_eff_post.items():
        if p_worked < 0.25 and aid in resolved_action_agents:
            for ag in resolved_action_agents[aid]:
                if ag not in failed_agents:
                    failed_agents.append(ag)
    pathogen_post = (
        infer_pathogen_posterior(
            pathogen_dist,
            patient.observations,
            failed_agent_ids=tuple(failed_agents),
            context_flags=ctx_flags,
        )
        if pathogen_dist
        else {}
    )

    item_log_bf: dict[str, float] = {}
    item_gain_vs_healthy: dict[str, float] = {}
    claimed_z2_map: dict[str, float] = {}
    residuals: list[str] = []
    unclaimed_residuals: list[str] = []
    explained_pos_gain = 0.0
    bounded_pos_gain = 0.0
    unexplained_abn_penalty = 0.0
    severe_claimed_mismatch: list[str] = []
    own_structural_pos = 0
    unclaimed_structural_pos: list[str] = []
    low_prob_spillover_structural_pos: list[str] = []
    liver_abn_pos = False
    pos_imaging_or_rapid_anchor = False
    pos_objective_organ_anchor = False
    pos_specific_focal_exam = False

    card_declares_imaging_hallmark = any(
        fid in vocab.items
        and vocab.items[fid].category == "imaging"
        and fid not in non_localizing_structural_items
        and (fr.p_present or 0.0) >= 0.80
        for fid, fr in card.focal_readouts.items()
    )

    abn_count = sum(1 for blks in prepared.values() if any(b.is_markedly_abnormal for b in blks))

    for item_id, blocks in prepared.items():
        it_meta = vocab.items[item_id]
        bf_item = float(per_item_bounded_ll[item_id][map_idx] - per_item_unk_ll[item_id])
        core_bf_item = float(per_item_core_ll[item_id][map_idx] - per_item_unk_ll[item_id])
        gain_vs_h = float(per_item_bounded_ll[item_id][map_idx] - per_item_healthy_ll[item_id])
        item_log_bf[item_id] = round(bf_item, 3)
        item_gain_vs_healthy[item_id] = round(gain_vs_h, 3)

        if item_id in per_item_z2_grid and it_meta.category in CORE_ORGAN_LAB_CATS:
            z2_val = float(per_item_z2_grid[item_id][map_idx])
            claimed_z2_map[item_id] = round(z2_val, 3)
            z2_thr = 10.5 if it_meta.category == "lab_other" else 8.5
            if core_bf_item < -2.2 and z2_val > z2_thr:
                severe_claimed_mismatch.append(item_id)

        is_abn = any(b.is_markedly_abnormal for b in blocks)
        eff_focal_own = (
            None
            if (it_meta.category == "context" or (item_id == "blood_culture_positivity" and card_culturable_frac < 0.05))
            else card.focal_readouts.get(item_id)
        )
        is_item_claimed = it_meta.category != "context" and (
            (item_id in active_bathtubs)
            or (item_id in active_sys_items)
            or (item_id in iatrogenic_items)
            or (eff_focal_own is not None)
        )
        # 仅在与 unexplained_abn_penalty 完全一致的 per_item_unk_ll 对数尺度上累加真正异常/病理激活项的正向解释增益
        if is_item_claimed and (is_abn or gain_vs_h > 0.50) and bf_item > 0.20:
            explained_pos_gain += bf_item
            bounded_pos_gain += min(bf_item, 6.0)
        if is_abn and it_meta.category == "lab_liver" and gain_vs_h > 0.45 and bf_item > 0.20:
            liver_abn_pos = True

        if it_meta.kind == "binary" and any(float(np.max(b.y_trans)) > 0.5 for b in blocks):
            p0_struct = float(it_meta.healthy_prevalence or 0.01)
            fr_own = eff_focal_own
            if (
                it_meta.category in STRUCTURAL_BINARY_CATS
                and is_item_claimed
                and item_id not in non_localizing_structural_items
                and p0_struct <= 0.03
                and (fr_own is not None and (fr_own.p_present or 0.0) >= 0.45)
            ):
                own_structural_pos += 1
                pos_objective_organ_anchor = True
                if it_meta.category in ("imaging", "microbiology_rapid", "csf", "other_fluid"):
                    pos_imaging_or_rapid_anchor = True
            elif (
                it_meta.category == "urinalysis"
                and item_id not in non_localizing_structural_items
                and fr_own is not None
                and (fr_own.p_present or 0.0) >= 0.45
            ):
                pos_objective_organ_anchor = True
            elif (
                it_meta.category in ("physical", "physical_exam", "sign")
                and p0_struct <= 0.005
                and item_id not in non_localizing_structural_items
                and fr_own is not None
                and (fr_own.p_present or 0.0) >= 0.45
            ):
                pos_specific_focal_exam = True
            elif (not is_item_claimed) and _is_high_specificity_structural_binary(it_meta):
                unclaimed_structural_pos.append(item_id)
            elif (
                fr_own is not None
                and (fr_own.p_present or 0.0) < 0.20
                and it_meta.category in STRUCTURAL_BINARY_CATS
                and p0_struct <= 0.005
                and item_id not in non_localizing_structural_items
            ):
                low_prob_spillover_structural_pos.append(item_id)
        elif (
            it_meta.kind == "continuous"
            and is_abn
            and it_meta.category in OBJECTIVE_ORGAN_ANCHOR_CATS
            and item_id not in non_localizing_structural_items
        ):
            fr_own_c = card.focal_readouts.get(item_id)
            if fr_own_c is not None and fr_own_c.fraction_affected >= 0.60 and gain_vs_h > 0.40 and bf_item > 0.20:
                pos_objective_organ_anchor = True

        if is_abn and core_bf_item < -1.15:
            residuals.append(item_id)
            if not is_item_claimed:
                unclaimed_residuals.append(item_id)
                unexplained_abn_penalty += min(abs(core_bf_item), 4.0)
            else:
                unexplained_abn_penalty += 0.25 * min(abs(core_bf_item), 4.0)

    if card.driver_mode == "exposure":
        has_drug_ctx = bool(patient.exposures) or any(a.action_id == "stop_suspected_drug" for a in patient.actions)
        has_focal_organ_anchor = has_drug_ctx and liver_abn_pos
        has_parent_organ_anchor = has_focal_organ_anchor
        if has_focal_organ_anchor:
            own_structural_pos = max(own_structural_pos, 1)
    elif card_declares_imaging_hallmark:
        has_focal_organ_anchor = pos_imaging_or_rapid_anchor
        has_parent_organ_anchor = pos_imaging_or_rapid_anchor or pos_objective_organ_anchor
    else:
        has_focal_organ_anchor = pos_objective_organ_anchor or pos_specific_focal_exam
        has_parent_organ_anchor = has_focal_organ_anchor
        if has_focal_organ_anchor:
            own_structural_pos = max(own_structural_pos, 1)

    if own_structural_pos == 0 and low_prob_spillover_structural_pos:
        for sp_iid in low_prob_spillover_structural_pos:
            if sp_iid not in unclaimed_structural_pos:
                unclaimed_structural_pos.append(sp_iid)

    # 严格履行 AGENTS.md 报名表合同第 2 条与"只划掉不加冕"无锚定结构矛盾律：
    # - 若本假说已有自身高特异器质性/病原学阳性锚定 (own_structural_pos >= 1)，1-2 项局部波及/合并症所见在强正向轨迹支撑下进 residual_items，绝不硬布尔一票否决；
    # - 若本假说自身毫无器质性/病原学阳性锚定 (own_structural_pos == 0，仅靠通用下游炎症/肝酶搭便车)，却遗留高特异器质性病灶阳性无法解释，则禁止假加冕。
    fail_reasons: list[str] = []
    min_flat_bf_needed = 2.0 if abn_count >= 2 else 0.8
    if log_bf_flat < min_flat_bf_needed and (log_lik_open_world is None or log_bf_open < 1.5):
        fail_reasons.append(f"weak_vs_unknown(logBF_flat={log_bf_flat:.2f}<{min_flat_bf_needed})")
    elif log_lik_open_world is not None and abn_count >= 2 and log_bf_open < -0.90:
        fail_reasons.append(f"worse_than_open_organ(logBF={log_bf_open:.2f}<-0.90)")
    if len(severe_claimed_mismatch) > 0 and (10.0 * len(severe_claimed_mismatch)) > explained_pos_gain:
        fail_reasons.append(f"claimed_trajectory_mismatch({','.join(severe_claimed_mismatch[:3])})")
    if negated_hallmarks:
        fail_reasons.append(f"negated_hallmark({','.join(negated_hallmarks[:2])})")
    if fastidious_blood_cx_contradiction:
        fail_reasons.append("fastidious_blood_culture_contradiction(blood_culture_positivity)")
    if (
        (unclaimed_structural_pos and own_structural_pos == 0)
        or len(unclaimed_structural_pos) >= 3
        or (
            len(unclaimed_structural_pos) == 2
            and (own_structural_pos < 2 or explained_pos_gain < 28.0 or log_bf_open < 8.0)
        )
    ):
        fail_reasons.append(f"unanchored_structural_finding({','.join(unclaimed_structural_pos[:2])})")
    if len(unclaimed_residuals) >= 2 and unexplained_abn_penalty >= 0.62 * max(explained_pos_gain, 1.2):
        fail_reasons.append(f"unexplained_abnormalities({','.join(unclaimed_residuals[:4])})")

    return CardFitDetail(
        disease_id=card.disease_id,
        log_marginal_lik=log_marginal,
        log_bf_vs_unknown=log_bf_open,
        grid=grid,
        log_post_grid=log_post_grid,
        map_index=map_idx,
        passes_fit=(len(fail_reasons) == 0),
        fit_fail_reasons=tuple(fail_reasons),
        item_log_bf=item_log_bf,
        claimed_z2=claimed_z2_map,
        residual_items=tuple(sorted(residuals)),
        action_efficacy_post=act_eff_post,
        explained_pos_gain=explained_pos_gain,
        unexplained_abn_penalty=unexplained_abn_penalty,
        grid_log_lik=total_log_lik_grid + exposure_prior_penalty,
        pathogen_post=pathogen_post,
        resolved_action_agents=resolved_action_agents,
        mol_p_eff_by_action=mol_p_eff_by_action,
        item_gain_vs_healthy=item_gain_vs_healthy,
        has_focal_organ_anchor=has_focal_organ_anchor,
        has_parent_organ_anchor=has_parent_organ_anchor,
    )


def _subset_latent_grid(card: DiseaseCard, fit: CardFitDetail) -> tuple[LatentGridSpec, float, np.ndarray]:
    """从单卡后验中提取代表性子网格（<= 6 点），显式纳入【已发生治疗全部起效 (`all_eff`) + 中高严重度/慢消退】代表分支：
    防止单卡因无法单独解释双病叠加炎症而被迫塌缩到耐药分支 (`action_mask=False`) 后，在双病联合评估中人为丢失高先验治疗起效分支。
    """
    grid = fit.grid
    chosen: list[int] = [fit.map_index]

    if grid.action_mask.shape[1] > 0:
        all_eff_indices = np.where(np.all(grid.action_mask, axis=1))[0]
        if len(all_eff_indices) > 0:
            for target_sev in (1.15, 1.55, 0.85):
                if len(chosen) >= 4:
                    break
                sev_sub = all_eff_indices[np.abs(grid.severity[all_eff_indices] - target_sev) < 0.05]
                if len(sev_sub) > 0:
                    best_eff_idx = int(sev_sub[int(np.argmax(fit.log_post_grid[sev_sub]))])
                    if best_eff_idx not in chosen:
                        chosen.append(best_eff_idx)
                    if len(chosen) < 4 and target_sev in (1.15, 1.55):
                        max_hl = float(np.max(grid.decay_or_plateau_h[sev_sub]))
                        slow_sub = sev_sub[np.abs(grid.decay_or_plateau_h[sev_sub] - max_hl) < 1e-6]
                        slow_best = int(slow_sub[int(np.argmax(fit.log_post_grid[slow_sub]))])
                        if slow_best not in chosen:
                            chosen.append(slow_best)

    for target_sev in (0.85, 1.15, 1.55, 2.15, 0.55):
        if len(chosen) >= 6:
            break
        mask = np.where(np.abs(grid.severity - target_sev) < 0.05)[0]
        if len(mask) > 0:
            best_post_idx = int(mask[int(np.argmax(fit.log_post_grid[mask]))])
            if best_post_idx not in chosen:
                chosen.append(best_post_idx)
            if len(chosen) < 6 and target_sev == 0.85:
                mid_onset = card.onset_window_h.mid()
                mid_idx = int(mask[int(np.argmin(np.abs(grid.onset_h[mask] - mid_onset)))])
                if mid_idx not in chosen:
                    chosen.append(mid_idx)

    idx = np.asarray(chosen, dtype=np.int64)
    # 计算每个代表格点所处的治疗生效/未生效分支真实先验概率（防子网格归一化白赚耐药分支概率）
    act_probs = np.ones(len(idx), dtype=np.float64)
    for k, act in enumerate(grid.relevant_actions[:2]):
        pe = fit.mol_p_eff_by_action.get(act.action_id, card.action_effects[act.action_id].p_effective)
        if card.action_effects[act.action_id].p_effective < 0.98:
            flags = grid.action_mask[idx, k]
            act_probs *= np.where(flags, pe, 1.0 - pe)

    sev_w = np.asarray([math.exp(-0.5 * ((math.log(float(s)) / 0.65) ** 2)) for s in grid.severity[idx]], dtype=np.float64)
    sev_w /= np.sum(sev_w)
    eff_w = sev_w * act_probs
    total_mass = float(np.sum(eff_w))
    w_norm = eff_w / max(total_mass, 1e-15)
    log_branch_mass = math.log(max(total_mass, 1e-15))

    act_mask = grid.action_mask[idx] if grid.action_mask.shape[1] > 0 else np.zeros((len(idx), 0), dtype=bool)
    return (
        LatentGridSpec(
            onset_h=grid.onset_h[idx],
            severity=grid.severity[idx],
            decay_or_plateau_h=grid.decay_or_plateau_h[idx],
            action_mask=act_mask,
            relevant_actions=grid.relevant_actions,
            prior_weights=w_norm,
        ),
        log_branch_mass,
        idx,
    )


def _focal_unclipped_binary_resp(
    card: DiseaseCard,
    fire: np.ndarray,
    item_id: str,
    p0: float,
    dt_h: float,
    is_imaging: bool = False,
    t_h: np.ndarray | None = None,
    t_inv_drain: float | None = None,
) -> np.ndarray:
    """计算单卡在给定 fire(M, T) 上对局灶二值项的未截断激发概率轨迹（unaffected 时恒等于 p0，保证 Noisy-OR 精确恒等性）。"""
    m_len, t_len = fire.shape
    fr: FocalReadout | None = card.focal_readouts.get(item_id)
    if fr is None or fr.p_present is None:
        return np.full((m_len, t_len), p0, dtype=np.float64)
    is_drained_closed_coll = (
        is_imaging
        and t_inv_drain is not None
        and t_h is not None
        and item_id in ("pleural_effusion", "perinephric_collection", "intra_abdominal_abscess_collection")
    )
    if is_drained_closed_coll:
        has_ign = np.maximum.accumulate(fire, axis=1) > 0.25
        local_coll_drive = np.where(has_ign & (t_h[None, :] <= t_inv_drain + 1e-9), np.maximum(fire, 0.95), fire)
        f_resp = exact_bathtub_integrate(
            local_coll_drive, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(m_len)
        )
    else:
        f_resp = exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(m_len))
    if is_imaging:
        pre_drain_hl = 480.0 if is_drained_closed_coll else 192.0
        decay_slow = 0.5 ** (dt_h / pre_drain_hl)
        decay_drain = 0.5 ** (dt_h / 18.0)
        f_env = f_resp.copy()
        if t_inv_drain is None or t_h is None:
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
            f_resp = np.concatenate([np.zeros((m_len, steps)), f_resp[:, : t_len - steps]], axis=-1)
    return p0 + (float(fr.p_present) - p0) * np.clip(f_resp, 0.0, 1.0)


def _focal_continuous_z_shift(
    card: DiseaseCard,
    fire: np.ndarray,
    severity: np.ndarray,
    v_item: Item,
    h_mid_z: float,
    dt_h: float,
) -> np.ndarray:
    """计算单卡在变换空间中相对健康中位数 h_mid_z 的连续局灶项偏移量 Δz(M, T)。"""
    m_len, t_len = fire.shape
    fr: FocalReadout | None = card.focal_readouts.get(item_id := v_item.id)
    if fr is None or fr.peak_range is None:
        return np.zeros((m_len, t_len), dtype=np.float64)
    f_resp = exact_bathtub_integrate(fire, dt_h=dt_h, half_life_h=max(fr.half_life_h, 4.0), c0=np.zeros(m_len))
    peak_mid = fr.peak_range.mid(log=v_item.log_scale)
    peak_z = v_item.transform(peak_mid)
    return severity[:, None] * f_resp * (peak_z - h_mid_z)


def score_coinfection_pair(
    key_a: str,
    card_a: DiseaseCard,
    fit_a: CardFitDetail,
    key_b: str,
    card_b: DiseaseCard,
    fit_b: CardFitDetail,
    patient: V6Patient,
    vocab: Vocab,
    prepared: dict[str, list[PreparedItemEvidence]],
    t_grid_h: np.ndarray,
    dt_h: float,
    log_lik_open_world: float,
    non_localizing_structural_items: frozenset[str] = frozenset(),
) -> CoinfectionPairFit:
    """评估无序双病叠加假说 `{key_a + key_b}`（上游 6 通道相加经 `organ_faucets.json` + 二值局灶 Noisy-OR + 连续局灶偏移相加）。"""
    pair_id = f"{key_a}+{key_b}"
    sub_a, log_mass_a, idx_a = _subset_latent_grid(card_a, fit_a)
    sub_b, log_mass_b, idx_b = _subset_latent_grid(card_b, fit_b)
    u_a, fire_a = compute_card_channels_batch(card_a, patient, sub_a, t_grid_h)  # (Ma, 6, T), (Ma, T)
    u_b, fire_b = compute_card_channels_batch(card_b, patient, sub_b, t_grid_h)  # (Mb, 6, T), (Mb, T)

    ma, _, t_len = u_a.shape
    mb = u_b.shape[0]
    g_ab = ma * mb

    u_ab = np.clip((u_a[:, None, :, :] + u_b[None, :, :, :]).reshape(g_ab, u_a.shape[1], t_len), 0.0, 3.0)
    w_ab = (sub_a.prior_weights[:, None] * sub_b.prior_weights[None, :]).reshape(g_ab)
    w_ab /= np.sum(w_ab)

    obs_bathtubs = tuple(k for k in prepared if k in BATHTUB_SPECS)
    trajs_ab: dict[str, np.ndarray] = {}
    if obs_bathtubs:
        trajs_ab.update(
            compute_organ_trajectories(
                u_ab,
                dt_h=dt_h,
                modifiers=patient.modifiers,
                only_items=obs_bathtubs,
            )
        )

    now_h_ab = patient.current_time_h()
    r_sens_ab = patient_sensorium_reliability(patient.observations, age_years=patient.age_years, now_h=now_h_ab)
    act_tuples_ab = tuple((a.action_id, a.t_h) for a in patient.actions if a.t_h <= now_h_ab + 1e-9)
    act_fx_ab = compute_action_physiological_effects(act_tuples_ab, t_grid_h, dt_h)
    has_ercp_ab = "ercp_papillary_pulse" in act_fx_ab
    has_steroid_ab = "steroid_demargination_env" in act_fx_ab
    iatrogenic_ab: set[str] = set()
    if has_ercp_ab:
        iatrogenic_ab.update(("serum_amylase", "serum_lipase"))
    if has_steroid_ab:
        iatrogenic_ab.update((
            "white_blood_cell_count",
            "neutrophil_fraction",
            "absolute_neutrophil_count",
            "lymphocyte_fraction",
            "absolute_lymphocyte_count",
        ))
        apply_steroid_demargination_to_trajectories(trajs_ab, act_fx_ab)

    sys_ab = (
        compute_systemic_coupled_readouts(u_ab, dt_h=dt_h)
        if (
            set(prepared.keys())
            & ({"diastolic_blood_pressure", "shock", "gallbladder_wall_thickening"} | set(CONSTITUTIONAL_INFLAMMATORY_ITEMS))
        )
        else None
    )
    active_sys_ab = card_a.active_systemic_coupled_items() | card_b.active_systemic_coupled_items()
    assert card_a.mechanism_box is not None and card_b.mechanism_box is not None
    ch_a = card_a.mechanism_box.max_channel_drives()
    ch_b = card_b.mechanism_box.max_channel_drives()
    ch_ab_max = {c: ch_a.get(c, 0.0) + ch_b.get(c, 0.0) for c in set(ch_a) | set(ch_b)}
    pair_is_cytokine = max(float(ch_ab_max.get("il6_push", 0.0)), float(ch_ab_max.get("ifna_brake", 0.0))) > 0.25

    pair_drain_times = [
        a.t_h
        for a in patient.actions
        if a.t_h <= now_h_ab + 1e-9
        and a.action_id in (
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "urinary_obstruction_relief",
            "source_control_drainage",
        )
    ]
    pair_t_inv_drain = min(pair_drain_times) if pair_drain_times else None
    pair_culturable_frac = max(
        routine_culturable_fraction(getattr(card_a, "pathogen_distribution", None)),
        routine_culturable_fraction(getattr(card_b, "pathogen_distribution", None)),
    )
    pair_fastidious_blood_cx = False
    for item_id in prepared:
        if item_id in BATHTUB_SPECS:
            continue
        if item_id == "diastolic_blood_pressure" and sys_ab is not None and (
            "diastolic_blood_pressure" in active_sys_ab
            or "diastolic_blood_pressure" in card_a.focal_readouts
            or "diastolic_blood_pressure" in card_b.focal_readouts
        ):
            trajs_ab["diastolic_blood_pressure"] = sys_ab["diastolic_blood_pressure"]
            continue
        if item_id == "shock" and sys_ab is not None:
            trajs_ab["shock"] = np.clip(sys_ab["shock"], 0.005, 0.96)
            continue
        v_item = vocab.items[item_id]
        if v_item.kind == "binary":
            p0 = float(v_item.healthy_prevalence or 0.01)
            if item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS and sys_ab is not None and pair_is_cytokine:
                trajs_ab[item_id] = np.clip(p0 + (1.0 - p0) * sys_ab[f"{item_id}_excess"], 0.005, 0.97)
                continue
            if item_id == "blood_culture_positivity" and pair_culturable_frac < 0.05 and any(
                float(np.max(b.y_trans)) > 0.5 for b in prepared[item_id]
            ):
                pair_fastidious_blood_cx = True
                trajs_ab[item_id] = np.full((g_ab, t_len), min(max(p0, 0.005), 0.985), dtype=np.float64)
                continue
            is_img_item = v_item.category == "imaging"
            pa = _focal_unclipped_binary_resp(
                card_a, fire_a, item_id, p0, dt_h, is_imaging=is_img_item, t_h=t_grid_h, t_inv_drain=pair_t_inv_drain
            )  # (Ma, T)
            pb = _focal_unclipped_binary_resp(
                card_b, fire_b, item_id, p0, dt_h, is_imaging=is_img_item, t_h=t_grid_h, t_inv_drain=pair_t_inv_drain
            )  # (Mb, T)
            denom = max(1.0 - p0, 0.5)
            p_comb = (1.0 - ((1.0 - pa[:, None, :]) * (1.0 - pb[None, :, :]) / denom)).reshape(g_ab, t_len)
            if item_id in CONSTITUTIONAL_INFLAMMATORY_ITEMS and sys_ab is not None:
                p_comb = 1.0 - (1.0 - np.clip(p_comb, 0.0, 0.99)) * (1.0 - sys_ab[f"{item_id}_excess"])
                trajs_ab[item_id] = np.clip(p_comb, 0.005, 0.97)
                continue
            if item_id == "gallbladder_wall_thickening" and sys_ab is not None:
                p_comb = 1.0 - (1.0 - np.clip(p_comb, 0.0, 0.99)) * (1.0 - sys_ab["gallbladder_wall_thickening_reactive"])
            trajs_ab[item_id] = np.clip(p_comb, 0.03, 0.97)
        elif v_item.kind == "continuous":
            h_mid_z = v_item.healthy_mid_log()
            dza = _focal_continuous_z_shift(card_a, fire_a, sub_a.severity, v_item, h_mid_z, dt_h)
            dzb = _focal_continuous_z_shift(card_b, fire_b, sub_b.severity, v_item, h_mid_z, dt_h)
            z_ab = (h_mid_z + dza[:, None, :] + dzb[None, :, :]).reshape(g_ab, t_len)
            if item_id == "serum_amylase" and "serum_amylase_log_delta" in act_fx_ab:
                z_ab = z_ab + act_fx_ab["serum_amylase_log_delta"][None, :]
            elif item_id == "serum_lipase" and "serum_lipase_log_delta" in act_fx_ab:
                z_ab = z_ab + act_fx_ab["serum_lipase_log_delta"][None, :]
            elif item_id == "lymphocyte_fraction" and "lym_frac_delta" in act_fx_ab:
                z_ab = np.clip(z_ab + act_fx_ab["lym_frac_delta"][None, :], 2.0, 95.0)
            elif item_id == "absolute_lymphocyte_count" and "alc_delta" in act_fx_ab:
                z_ab = np.clip(z_ab + act_fx_ab["alc_delta"][None, :], 0.12, 20.0)
            if v_item.log_scale:
                trajs_ab[item_id] = np.maximum(np.exp(z_ab) - v_item.log_offset, 1e-6)
            else:
                trajs_ab[item_id] = z_ab

    active_bathtubs_ab = card_a.active_bathtub_items() | card_b.active_bathtub_items()

    total_ll_grid = np.zeros(g_ab, dtype=np.float64)
    total_log_flat_unk = 0.0
    per_item_core_ll: dict[str, np.ndarray] = {}
    per_item_bounded_ll: dict[str, np.ndarray] = {}
    per_item_unk_ll: dict[str, float] = {}
    per_item_healthy_ll: dict[str, float] = {}
    per_item_z2_grid: dict[str, np.ndarray] = {}
    negated_hallmarks: list[str] = []
    t0_grid = float(t_grid_h[0])

    for item_id, blocks in prepared.items():
        it = vocab.items[item_id]
        traj_item = trajs_ab[item_id]
        fa_focal = card_a.focal_readouts.get(item_id)
        fb_focal = card_b.focal_readouts.get(item_id)
        is_claimed = (
            (item_id in active_bathtubs_ab)
            or (item_id in active_sys_ab)
            or (item_id in iatrogenic_ab)
            or (fa_focal is not None)
            or (fb_focal is not None)
        )
        h_mid_item = it.healthy_mid_log() if it.kind == "continuous" else None

        item_core_acc = np.zeros(g_ab, dtype=np.float64)
        item_bounded_acc = np.zeros(g_ab, dtype=np.float64)
        item_unk_acc = 0.0
        item_healthy_acc = 0.0

        for blk in blocks:
            item_unk_acc += blk.log_p_unknown
            item_healthy_acc += blk.log_p_healthy if it.category != "context" else blk.log_p_unknown
            pos = np.clip((blk.t_h - t0_grid) / dt_h, 0.0, traj_item.shape[-1] - 1.000001)
            idx0 = np.floor(pos).astype(np.int64)
            frac = (pos - idx0)[None, :]
            pred_raw = (1.0 - frac) * traj_item[:, idx0] + frac * traj_item[:, idx0 + 1]

            if blk.kind == "continuous":
                assert blk.cov_story_default is not None
                mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9)) if it.log_scale else pred_raw
                if not is_claimed:
                    ll_core = np.full(g_ab, blk.log_p_healthy, dtype=np.float64)
                else:
                    cov_s = blk.cov_story_default
                    focals_present = [
                        f for f in (fa_focal, fb_focal)
                        if f is not None and f.peak_range is not None and item_id != "diastolic_blood_pressure"
                    ]
                    if focals_present:
                        spans = [
                            abs(it.transform(f.peak_range.high) - it.transform(f.peak_range.low))  # type: ignore[union-attr]
                            for f in focals_present
                        ]
                        s_focal = max(max(spans) / 3.0, 1.2 * it.healthy_sigma())
                        s_jit = 0.14 if it.log_scale else 0.25 * it.healthy_sigma()
                        if len(blk.t_h) >= 2 and not it.log_scale:
                            s_jit = max(s_jit, 0.40 * s_focal)
                        cov_s = _build_cov_block(blk.t_h, s_off=s_focal, s_dev=0.55 * s_focal, s_jit=s_jit)

                    ll_story, z2_story = _score_block_batch(blk.y_trans, mu_pred, cov_s, h_mid=h_mid_item)
                    if item_id in BATHTUB_SPECS:
                        fa = channel_organ_fraction_affected(ch_ab_max, item_id, is_vital=(it.category == "vital"))
                    elif item_id == "diastolic_blood_pressure":
                        fa = 0.78
                    elif fa_focal is not None and fb_focal is not None:
                        fa = 1.0 - (1.0 - float(fa_focal.fraction_affected)) * (1.0 - float(fb_focal.fraction_affected))
                    elif fa_focal is not None:
                        fa = float(fa_focal.fraction_affected)
                    elif fb_focal is not None:
                        fa = float(fb_focal.fraction_affected)
                    else:
                        fa = 0.78 if it.category == "vital" else 0.96

                    if fa >= 0.999:
                        ll_core = ll_story
                    else:
                        ll_core = np.logaddexp(math.log(fa) + ll_story, math.log(1.0 - fa) + blk.log_p_healthy)
                    per_item_z2_grid[item_id] = z2_story
                ll_bounded = np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)

            elif blk.kind == "censored":
                mu_pred = np.log(np.maximum(pred_raw + it.log_offset, 1e-9)) if it.log_scale else pred_raw
                sig = BATHTUB_SPECS[item_id].spread_log_or_lin if item_id in BATHTUB_SPECS else 1.5 * it.healthy_sigma()
                ll_c = np.zeros(g_ab, dtype=np.float64)
                for m_idx, (thr_z, rule) in enumerate(zip(blk.y_trans, blk.censor_rules)):
                    if not is_claimed:
                        ll_c = np.full(g_ab, blk.log_p_healthy, dtype=np.float64)
                        break
                    if rule == "above":
                        ll_c += _norm_logcdf(-thr_z, -mu_pred[:, m_idx], sig)
                    else:
                        ll_c += _norm_logcdf(thr_z, mu_pred[:, m_idx], sig)
                ll_core = ll_c
                ll_bounded = np.logaddexp(LOG_One_MINUS_EPS + ll_core, LOG_EPS_OUTLIER + blk.log_p_unknown)

            else:
                w_vec_ab = blk.obs_weights if blk.obs_weights is not None else np.ones_like(blk.y_trans)
                w_row_ab = w_vec_ab[None, :]
                if it.category == "context":
                    ll_core = np.full(g_ab, blk.log_p_unknown, dtype=np.float64)
                    ll_bounded = np.full(g_ab, blk.log_p_unknown, dtype=np.float64)
                else:
                    p0_raw_ab = float(it.healthy_prevalence or 0.01)
                    p0_s_ab = min(max(p0_raw_ab, 0.005), 0.985)
                    _, q_unk, eps_bin = _binary_noise_params(it)
                    p_true_ab = np.clip(pred_raw, 0.005, 0.985)
                    if it.category == "symptom" and r_sens_ab < 1.0 - 1e-12:
                        p_mat = np.clip(r_sens_ab * p_true_ab + (1.0 - r_sens_ab) * p0_s_ab, 0.005, 0.985)
                    else:
                        p_mat = p_true_ab
                    y_row = blk.y_trans[None, :]
                    ll_core = np.sum(w_row_ab * np.where(y_row > 0.5, np.log(p_mat), np.log(1.0 - p_mat)), axis=-1)
                    p_mix = (1.0 - eps_bin) * p_mat + eps_bin * q_unk
                    ll_bounded = np.sum(w_row_ab * np.where(y_row > 0.5, np.log(p_mix), np.log(1.0 - p_mix)), axis=-1)

                    hallmark_thr = 0.80 if it.category == "microbiology_rapid" else 0.85
                    max_p_pres = max(
                        float(fa_focal.p_present) if (fa_focal and fa_focal.p_present is not None) else 0.0,
                        float(fb_focal.p_present) if (fb_focal and fb_focal.p_present is not None) else 0.0,
                    )
                    if (
                        max_p_pres >= hallmark_thr
                        and it.category in ("imaging", "csf", "microbiology_presentation", "microbiology_rapid", "other_fluid")
                        and np.all(blk.y_trans < 0.5)
                    ):
                        negated_hallmarks.append(item_id)

            item_core_acc += ll_core
            item_bounded_acc += ll_bounded

        per_item_core_ll[item_id] = item_core_acc
        per_item_bounded_ll[item_id] = item_bounded_acc
        per_item_unk_ll[item_id] = item_unk_acc
        per_item_healthy_ll[item_id] = item_healthy_acc
        total_ll_grid += item_bounded_acc
        total_log_flat_unk += item_unk_acc

    exp_pen = 0.0
    no_drug_ctx = not patient.exposures and not any(a.action_id == "stop_suspected_drug" for a in patient.actions)
    if no_drug_ctx:
        single_exp_pen = math.log(0.10) if getattr(patient, "exposure_inquired", False) else math.log(0.35)
        if card_a.driver_mode == "exposure":
            exp_pen += single_exp_pen
        if card_b.driver_mode == "exposure":
            exp_pen += single_exp_pen

    log_prior = np.log(np.maximum(w_ab, 1e-15))
    log_joint = log_prior + total_ll_grid
    log_norm_joint = float(_logsumexp(log_joint, axis=0))
    raw_pair_marg = log_norm_joint + exp_pen + log_mass_a + log_mass_b
    # 含严重度与治疗分支真实连续先验密度的贝叶斯协同上界（零 1.6x 人工放大）：
    # - 第二张卡无增益时 bayesian_synergy <= 0，严格不超单卡边际似然；
    # - 双病在中位严重度 (sev ≈ 1.0) 下自然合成高炎症，相对单卡强拉极端 3.0x 严重度尾部的真实先验增益完整保留。
    def _grid_continuous_log_prior(card_c: DiseaseCard, fit_c: CardFitDetail, g_c: LatentGridSpec) -> np.ndarray:
        lp_s = -0.5 * ((np.log(np.maximum(g_c.severity, 1e-6)) / 0.65) ** 2)
        lp_act = np.zeros(len(g_c.severity), dtype=np.float64)
        for k_c, act_c in enumerate(g_c.relevant_actions[:2]):
            pe_c = fit_c.mol_p_eff_by_action.get(act_c.action_id, card_c.action_effects[act_c.action_id].p_effective)
            if card_c.action_effects[act_c.action_id].p_effective < 0.98:
                fl_c = g_c.action_mask[:, k_c]
                lp_act += np.where(fl_c, math.log(max(pe_c, 1e-9)), math.log(max(1.0 - pe_c, 1e-9)))
        return lp_s + lp_act

    def _timing_volume_penalty(fit_c: CardFitDetail) -> float:
        gc = fit_c.grid
        m_idx = fit_c.map_index
        same_sev = np.abs(gc.severity - gc.severity[m_idx]) < 0.05
        if gc.action_mask.shape[1] > 0:
            same_act = np.all(gc.action_mask == gc.action_mask[m_idx : m_idx + 1, :], axis=1)
            mask = same_sev & same_act
        else:
            mask = same_sev
        sub_ll = fit_c.grid_log_lik[mask]
        if len(sub_ll) <= 1:
            return 0.0
        sub_pw = gc.prior_weights[mask]
        sub_pw = sub_pw / max(float(np.sum(sub_pw)), 1e-15)
        cond_marg = float(_logsumexp(np.log(np.maximum(sub_pw, 1e-15)) + sub_ll, axis=0))
        return max(0.0, float(np.max(sub_ll)) - cond_marg)

    lp_cont_sub_a = _grid_continuous_log_prior(card_a, fit_a, sub_a)
    lp_cont_sub_b = _grid_continuous_log_prior(card_b, fit_b, sub_b)
    lp_cont_ab = (lp_cont_sub_a[:, None] + lp_cont_sub_b[None, :]).reshape(g_ab)
    peak_joint_ab = float(np.max(total_ll_grid + lp_cont_ab)) + exp_pen
    peak_joint_a = float(np.max(fit_a.grid_log_lik + _grid_continuous_log_prior(card_a, fit_a, fit_a.grid)))
    peak_joint_b = float(np.max(fit_b.grid_log_lik + _grid_continuous_log_prior(card_b, fit_b, fit_b.grid)))
    bayesian_synergy = peak_joint_ab - max(peak_joint_a, peak_joint_b)
    base_best_marg = max(fit_a.log_marginal_lik, fit_b.log_marginal_lik)
    if bayesian_synergy <= 0.0:
        log_marginal = min(raw_pair_marg, base_best_marg + bayesian_synergy)
    else:
        log_marginal = raw_pair_marg
    map_idx = int(np.argmax(log_joint))
    log_bf_open = log_marginal - log_lik_open_world
    log_bf_flat = log_marginal - total_log_flat_unk

    post_w_ab = np.exp(log_joint - log_norm_joint).reshape(ma, mb)
    marg_w_a = np.sum(post_w_ab, axis=1)
    marg_w_b = np.sum(post_w_ab, axis=0)
    pair_act_eff: dict[str, float] = {}
    for k_idx, act in enumerate(sub_a.relevant_actions):
        p_ea = float(np.sum(marg_w_a[sub_a.action_mask[:, k_idx]]))
        pair_act_eff[act.action_id] = max(pair_act_eff.get(act.action_id, 0.0), p_ea)
    for k_idx, act in enumerate(sub_b.relevant_actions):
        p_eb = float(np.sum(marg_w_b[sub_b.action_mask[:, k_idx]]))
        pair_act_eff[act.action_id] = max(pair_act_eff.get(act.action_id, 0.0), p_eb)

    residuals: list[str] = []
    unclaimed_residuals: list[str] = []
    explained_pos_gain = 0.0
    bounded_pos_gain = 0.0
    unexplained_abn_penalty = 0.0
    severe_claimed_mismatch: list[str] = []
    own_structural_pos = 0
    unclaimed_structural_pos: list[str] = []
    grounded_a = bool(patient.exposures) if card_a.driver_mode == "exposure" else False
    grounded_b = bool(patient.exposures) if card_b.driver_mode == "exposure" else False
    liver_abn_pos = False
    abn_count = sum(1 for blks in prepared.values() if any(b.is_markedly_abnormal for b in blks))

    for item_id, blocks in prepared.items():
        it_meta = vocab.items[item_id]
        bf_item = float(per_item_bounded_ll[item_id][map_idx] - per_item_unk_ll[item_id])
        core_bf_item = float(per_item_core_ll[item_id][map_idx] - per_item_unk_ll[item_id])
        gain_vs_h = float(per_item_bounded_ll[item_id][map_idx] - per_item_healthy_ll[item_id])
        if item_id in per_item_z2_grid and it_meta.category in CORE_ORGAN_LAB_CATS:
            z2_val = float(per_item_z2_grid[item_id][map_idx])
            z2_thr = 10.5 if it_meta.category == "lab_other" else 8.5
            if core_bf_item < -2.2 and z2_val > z2_thr:
                severe_claimed_mismatch.append(item_id)
        is_abn = any(b.is_markedly_abnormal for b in blocks)
        is_blood_cx_unclaim = item_id == "blood_culture_positivity" and pair_culturable_frac < 0.05
        is_item_claimed = (not is_blood_cx_unclaim) and (
            (item_id in active_bathtubs_ab)
            or (item_id in active_sys_ab)
            or (item_id in iatrogenic_ab)
            or (item_id in card_a.focal_readouts)
            or (item_id in card_b.focal_readouts)
        )
        if is_item_claimed and (is_abn or gain_vs_h > 0.50) and bf_item > 0.20:
            explained_pos_gain += bf_item
            bounded_pos_gain += min(bf_item, 6.0)
        if is_abn and it_meta.category == "lab_liver" and gain_vs_h > 0.45 and bf_item > 0.20:
            liver_abn_pos = True
        if (
            is_abn
            and item_id not in non_localizing_structural_items
            and it_meta.category in OBJECTIVE_ORGAN_ANCHOR_CATS
            and gain_vs_h > 0.40
            and bf_item > 0.20
        ):
            fa_anc = card_a.focal_readouts.get(item_id)
            fb_anc = card_b.focal_readouts.get(item_id)
            if fa_anc is not None and (
                (fa_anc.kind == "binary" and (fa_anc.p_present or 0.0) >= 0.45)
                or (fa_anc.kind != "binary" and fa_anc.fraction_affected >= 0.60)
            ):
                grounded_a = True
            if fb_anc is not None and (
                (fb_anc.kind == "binary" and (fb_anc.p_present or 0.0) >= 0.45)
                or (fb_anc.kind != "binary" and fb_anc.fraction_affected >= 0.60)
            ):
                grounded_b = True
        if it_meta.kind == "binary" and any(float(np.max(b.y_trans)) > 0.5 for b in blocks):
            p0_struct = float(it_meta.healthy_prevalence or 0.01)
            fa_o = card_a.focal_readouts.get(item_id)
            fb_o = card_b.focal_readouts.get(item_id)
            if (
                it_meta.category in STRUCTURAL_BINARY_CATS
                and is_item_claimed
                and item_id not in non_localizing_structural_items
                and p0_struct <= 0.03
                and (
                    (fa_o is not None and (fa_o.p_present or 0.0) >= 0.45)
                    or (fb_o is not None and (fb_o.p_present or 0.0) >= 0.45)
                )
            ):
                own_structural_pos += 1
            elif (not is_item_claimed) and _is_high_specificity_structural_binary(it_meta):
                unclaimed_structural_pos.append(item_id)
        if is_abn and core_bf_item < -1.15:
            residuals.append(item_id)
            if not is_item_claimed:
                unclaimed_residuals.append(item_id)
                unexplained_abn_penalty += min(abs(core_bf_item), 4.0)
            else:
                unexplained_abn_penalty += 0.25 * min(abs(core_bf_item), 4.0)

    grounded_a = grounded_a and fit_a.has_focal_organ_anchor
    grounded_b = grounded_b and fit_b.has_focal_organ_anchor
    if card_a.driver_mode == "exposure":
        grounded_a = fit_a.has_focal_organ_anchor and liver_abn_pos
    if card_b.driver_mode == "exposure":
        grounded_b = fit_b.has_focal_organ_anchor and liver_abn_pos
    pair_organ_grounded = grounded_a and grounded_b

    fail_reasons: list[str] = []
    min_flat_bf_needed = 2.0 if abn_count >= 2 else 0.8
    if log_bf_flat < min_flat_bf_needed and log_bf_open < 1.5:
        fail_reasons.append(f"weak_vs_unknown(logBF_flat={log_bf_flat:.2f}<{min_flat_bf_needed})")
    elif abn_count >= 2 and log_bf_open < -0.90:
        fail_reasons.append(f"worse_than_open_organ(logBF={log_bf_open:.2f}<-0.90)")
    if len(severe_claimed_mismatch) > 0 and (10.0 * len(severe_claimed_mismatch)) > explained_pos_gain:
        fail_reasons.append(f"claimed_trajectory_mismatch({','.join(severe_claimed_mismatch[:3])})")
    if negated_hallmarks:
        fail_reasons.append(f"negated_hallmark({','.join(negated_hallmarks[:2])})")
    if pair_fastidious_blood_cx:
        fail_reasons.append("fastidious_blood_culture_contradiction(blood_culture_positivity)")
    if not pair_organ_grounded:
        fail_reasons.append("unanchored_coinfection_no_focal_support")
    if (unclaimed_structural_pos and own_structural_pos == 0) or len(unclaimed_structural_pos) >= 2:
        fail_reasons.append(f"unanchored_structural_finding({','.join(unclaimed_structural_pos[:2])})")
    if len(unclaimed_residuals) >= 2 and unexplained_abn_penalty >= 0.62 * max(bounded_pos_gain, 1.2):
        fail_reasons.append(f"unexplained_abnormalities({','.join(unclaimed_residuals[:4])})")

    return CoinfectionPairFit(
        pair_id=pair_id,
        disease_a=key_a,
        disease_b=key_b,
        log_marginal_lik=log_marginal,
        log_bf_vs_unknown=log_bf_open,
        passes_fit=(len(fail_reasons) == 0),
        fit_fail_reasons=tuple(fail_reasons),
        residual_items=tuple(sorted(residuals)),
        action_efficacy_post=pair_act_eff,
        unexplained_abn_penalty=unexplained_abn_penalty,
    )


def _select_candidate_coinfection_pairs(
    cards: dict[str, DiseaseCard],
    fits: dict[str, CardFitDetail],
    prepared: dict[str, list[PreparedItemEvidence]],
    vocab: Vocab | None = None,
    non_localizing_structural_items: frozenset[str] = frozenset(),
    has_active_exposure: bool = False,
) -> list[tuple[str, str]]:
    """无硬编码地选出存在互补未解释异常所见、具备客观局灶解剖/病原学支撑且互不帕累托支配的双病候选对 `(d_a, d_b)` (`d_a < d_b`)。"""
    eligible = [
        d
        for d, f in fits.items()
        if f.explained_pos_gain > 0.3 and not any(r.startswith("negated_hallmark") for r in f.fit_fail_reasons)
    ]
    if len(eligible) < 2:
        return []

    abn_items = [iid for iid, blks in prepared.items() if any(b.is_markedly_abnormal for b in blks)]
    if len(abn_items) < 2:
        return []

    eligible_sorted = sorted(eligible, key=lambda d: -fits[d].log_marginal_lik)
    top_pool = list(eligible_sorted[:5])
    top_residuals_union: set[str] = set()
    for d in top_pool:
        top_residuals_union.update(fits[d].residual_items)

    for d in eligible_sorted[5:]:
        if any(fits[d].item_log_bf.get(r, 0.0) > 0.25 for r in top_residuals_union):
            top_pool.append(d)
            if len(top_pool) >= 7:
                break

    claimed_by_card: dict[str, frozenset[str]] = {
        d: cards[d].active_bathtub_items() | cards[d].active_systemic_coupled_items() | frozenset(cards[d].focal_readouts.keys())
        for d in top_pool
    }

    def _has_objective_organ_anchor(d_id: str) -> bool:
        return fits[d_id].has_focal_organ_anchor

    organ_anchored: dict[str, bool] = {d: _has_objective_organ_anchor(d) for d in top_pool}

    pairs: list[tuple[float, str, str]] = []
    sorted_pool = sorted(top_pool)
    for i, da in enumerate(sorted_pool):
        res_a = set(fits[da].residual_items)
        bf_a = fits[da].item_log_bf
        gh_a = fits[da].item_gain_vs_healthy
        for db in sorted_pool[i + 1 :]:
            res_b = set(fits[db].residual_items)
            # 双病叠加互补条件：至少一张卡必须覆盖对方遗留的残余异常所见（连续贝叶斯协同上界 base_best_marg + bayesian_synergy 已严格消除子集网格体积虚增）
            if not ((claimed_by_card[db] & res_a) or (claimed_by_card[da] & res_b)):
                continue
            # 帕累托互补拯救条件：两张卡必须在至少各一项真正偏离健康的异常所见上（gain_vs_healthy > 0.35）拯救对方解释欠佳的短板
            # （对方 bf < 0.35 或相对对方净优势 >= 1.25 nats），杜绝在已被单卡充分解释（bf >= 0.35）的共线炎症浴缸上微调搭便车
            bf_b = fits[db].item_log_bf
            gh_b = fits[db].item_gain_vs_healthy
            a_has_unique_edge = any(
                gh_a.get(k, 0.0) > 0.35
                and bf_a.get(k, 0.0) > 0.20
                and (bf_a.get(k, 0.0) - bf_b.get(k, 0.0)) >= 0.45
                and (bf_b.get(k, 0.0) < 0.35 or (bf_a.get(k, 0.0) - bf_b.get(k, 0.0)) >= 1.25)
                for k in abn_items
            )
            b_has_unique_edge = any(
                gh_b.get(k, 0.0) > 0.35
                and bf_b.get(k, 0.0) > 0.20
                and (bf_b.get(k, 0.0) - bf_a.get(k, 0.0)) >= 0.45
                and (bf_a.get(k, 0.0) < 0.35 or (bf_b.get(k, 0.0) - bf_a.get(k, 0.0)) >= 1.25)
                for k in abn_items
            )
            if not (a_has_unique_edge and b_has_unique_edge):
                continue

            # 跨器官/跨病因可辨识性：
            # - 跨父组并发：两张卡必须各自在对方未声称的领域内具有真正高于健康基线的异常解释（gh > 0.50 且相对对方净赚 >= 0.60），
            #   且各自独占局灶所见的净似然贡献必须为正（防止无热、无压痛时跨器官强挂第二感染卡）；
            # - 同父组并发：正交病因（不同 driver_mode 或菌群余弦 < 0.50）要求至少一方正向解释对方未声称异常所见。
            ca, cb = cards[da], cards[db]
            if ca.parent_group != cb.parent_group:
                if not (organ_anchored[da] and organ_anchored[db]):
                    continue
                def _is_organ_specific_abn(target_card: DiseaseCard, k_id: str) -> bool:
                    if vocab is not None and k_id in vocab.items and vocab.items[k_id].category == "symptom":
                        return False
                    fr_t = target_card.focal_readouts.get(k_id)
                    if fr_t is None:
                        return False
                    other_fam_cards = [oc for oc in cards.values() if oc.parent_group != target_card.parent_group]
                    if not other_fam_cards:
                        return True
                    if fr_t.kind == "binary" and fr_t.p_present is not None:
                        p_t = float(fr_t.p_present)
                        other_ps = [
                            float(oc.focal_readouts[k_id].p_present)
                            for oc in other_fam_cards
                            if k_id in oc.focal_readouts and oc.focal_readouts[k_id].p_present is not None
                        ]
                        max_o = max(other_ps, default=0.01)
                        mean_o = (sum(other_ps) / len(other_fam_cards)) if other_ps else 0.01
                        return p_t >= 2.6 * max(mean_o, 0.45 * max_o, 0.04)
                    return not any(k_id in oc.focal_readouts for oc in other_fam_cards)

                a_explains_unclaimed_of_b = any(
                    (k not in claimed_by_card[db])
                    and _is_organ_specific_abn(ca, k)
                    and bf_a.get(k, 0.0) > 0.35
                    and gh_a.get(k, 0.0) > 0.50
                    and (bf_a.get(k, 0.0) - bf_b.get(k, 0.0)) >= 0.60
                    for k in abn_items
                )
                b_explains_unclaimed_of_a = any(
                    (k not in claimed_by_card[da])
                    and _is_organ_specific_abn(cb, k)
                    and bf_b.get(k, 0.0) > 0.35
                    and gh_b.get(k, 0.0) > 0.50
                    and (bf_b.get(k, 0.0) - bf_a.get(k, 0.0)) >= 0.60
                    for k in abn_items
                )
                uniq_focal_a = [k for k in prepared if k in ca.focal_readouts and k not in cb.focal_readouts]
                uniq_focal_b = [k for k in prepared if k in cb.focal_readouts and k not in ca.focal_readouts]
                net_focal_a = sum(bf_a.get(k, 0.0) - bf_b.get(k, 0.0) for k in uniq_focal_a)
                net_focal_b = sum(bf_b.get(k, 0.0) - bf_a.get(k, 0.0) for k in uniq_focal_b)
                domain_distinct_ok = (
                    a_explains_unclaimed_of_b
                    and b_explains_unclaimed_of_a
                    and net_focal_a > 0.40
                    and net_focal_b > 0.40
                )
            else:
                if not (organ_anchored[da] and organ_anchored[db]):
                    continue
                # 同一父臓器内の2亜型重複感染は、共通炎症浴槽および全身サイトカイン随伴症状の減衰差だけでなく各亜型が非浴槽局所所見（迅速抗原・培養・特徴画像・局所症状）で相手の未説明短板を救済する場合のみ識別可能
                sys_non_focal = frozenset(BATHTUB_SPECS.keys()) | frozenset(CONSTITUTIONAL_INFLAMMATORY_ITEMS) | {
                    "diastolic_blood_pressure",
                    "shock",
                }
                a_focal_edge = any(
                    (k not in sys_non_focal)
                    and gh_a.get(k, 0.0) > 0.35
                    and bf_a.get(k, 0.0) > 0.20
                    and (bf_a.get(k, 0.0) - bf_b.get(k, 0.0)) >= 0.45
                    and (bf_b.get(k, 0.0) < 0.35 or (bf_a.get(k, 0.0) - bf_b.get(k, 0.0)) >= 1.25)
                    for k in abn_items
                )
                b_focal_edge = any(
                    (k not in sys_non_focal)
                    and gh_b.get(k, 0.0) > 0.35
                    and bf_b.get(k, 0.0) > 0.20
                    and (bf_b.get(k, 0.0) - bf_a.get(k, 0.0)) >= 0.45
                    and (bf_a.get(k, 0.0) < 0.35 or (bf_b.get(k, 0.0) - bf_a.get(k, 0.0)) >= 1.25)
                    for k in abn_items
                )
                if not (a_focal_edge and b_focal_edge):
                    continue
                a_explains_unclaimed_of_b = any(
                    (k not in claimed_by_card[db]) and gh_a.get(k, 0.0) > 0.35 and bf_a.get(k, 0.0) > 0.25
                    for k in abn_items
                )
                b_explains_unclaimed_of_a = any(
                    (k not in claimed_by_card[da]) and gh_b.get(k, 0.0) > 0.35 and bf_b.get(k, 0.0) > 0.25
                    for k in abn_items
                )
                pa, pb = ca.pathogen_distribution, cb.pathogen_distribution
                orthogonal_microbes = False
                if pa and pb:
                    dot_p = sum(pa.get(g, 0.0) * pb.get(g, 0.0) for g in pa)
                    norm_a = math.sqrt(sum(v * v for v in pa.values()))
                    norm_b = math.sqrt(sum(v * v for v in pb.values()))
                    cos_p = dot_p / max(norm_a * norm_b, 1e-9)
                    orthogonal_microbes = cos_p < 0.50
                distinct_driver = ca.driver_mode != cb.driver_mode
                if distinct_driver or orthogonal_microbes:
                    domain_distinct_ok = a_explains_unclaimed_of_b or b_explains_unclaimed_of_a
                else:
                    domain_distinct_ok = a_explains_unclaimed_of_b and b_explains_unclaimed_of_a
            if domain_distinct_ok:
                score_hint = fits[da].log_marginal_lik + fits[db].log_marginal_lik
                pairs.append((score_hint, da, db))

    pairs.sort(key=lambda t: -t[0])
    return [(da, db) for _, da, db in pairs[:12]]


def build_adaptive_time_grid(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    base_dt_h: float = DEFAULT_DT_H,
    horizon_extra_h: float = 0.0,
) -> tuple[np.ndarray, float]:
    """自适应多尺度时间轴：
    - 常规急性病程（<= 45 天）保持 2.0h 高分辨率；
    - 跨月慢性/亚急性病程（如数月潜伏期 DILI）自动追溯至最早给药/观察起点（最远 -3600h = 150 天）并自适应放宽步长至 4h~6h。
    """
    min_onset = (
        min(c.onset_window_h.low for c in cards.values() if c.driver_mode != "exposure")
        if any(c.driver_mode != "exposure" for c in cards.values())
        else -168.0
    )
    obs_times = [o.t_h for o in patient.observations if o.t_h >= -3600.0]
    exp_starts = [e.start_h for e in patient.exposures if e.start_h >= -3600.0]
    ro_val = getattr(patient, "reported_onset_h", None)
    ro_times = [float(ro_val)] if (ro_val is not None and math.isfinite(float(ro_val)) and float(ro_val) >= -3600.0) else []
    min_clin = min(obs_times + exp_starts + ro_times) if (obs_times or exp_starts or ro_times) else -240.0
    t_begin = max(min(min_onset, min_clin, -168.0) - 24.0, -3600.0)
    t_end = max(patient.current_time_h(), max((o.t_h for o in patient.observations), default=0.0)) + horizon_extra_h + base_dt_h
    span_h = max(t_end - t_begin, 24.0)
    if span_h > 2160.0:
        dt_eff = max(base_dt_h, 6.0)
    elif span_h > 1080.0:
        dt_eff = max(base_dt_h, 4.0)
    else:
        dt_eff = base_dt_h
    t_grid_h = np.arange(t_begin, t_end + dt_eff, dt_eff, dtype=np.float64)
    return t_grid_h, dt_eff


def infer_posterior(
    cards: dict[str, DiseaseCard],
    patient: V6Patient,
    vocab: Vocab,
    dt_h: float = DEFAULT_DT_H,
) -> PosteriorSummary:
    """运行完整名单推理，输出叶层后验、父层后验、器官耦合开放世界槽位、双病叠加后验与判决。"""
    import time

    t_start_wall = time.perf_counter()
    if not cards:
        raise ValueError("cards dictionary cannot be empty")

    prepared = prepare_patient_evidence(patient, vocab)
    t_grid_h, dt_eff = build_adaptive_time_grid(cards, patient, base_dt_h=dt_h)

    log_lik_flat_unknown = sum(b.log_p_unknown for blks in prepared.values() for b in blks)
    if prepared:
        log_lik_open_organ = compute_open_world_organ_loglik(patient, vocab, prepared, t_grid_h, dt_eff)
        log_lik_unknown = float(
            np.logaddexp(math.log(0.95) + log_lik_open_organ, math.log(0.05) + log_lik_flat_unknown)
        )
    else:
        log_lik_unknown = 0.0

    # 识别跨 >= 2 个父器官家族共有的全身性血行/非定位客观项（如全身菌血症、グラム陰性桿菌菌血症、暗色尿、発熱性蛋白尿等），使其不充当单一特定脏器的局部解剖锚点
    struct_item_parents: dict[str, set[str]] = {}
    for c_obj in cards.values():
        for fid, fr in c_obj.focal_readouts.items():
            if fid not in vocab.items:
                continue
            fcat = vocab.items[fid].category
            if fcat in OBJECTIVE_ORGAN_ANCHOR_CATS and (
                (fr.kind == "binary" and (fr.p_present or 0.0) >= 0.15)
                or (fr.kind != "binary" and fr.fraction_affected >= 0.25)
            ):
                struct_item_parents.setdefault(fid, set()).add(c_obj.parent_group)
            elif fcat in ("physical", "physical_exam", "sign") and (fr.p_present or 0.0) >= 0.45:
                struct_item_parents.setdefault(fid, set()).add(c_obj.parent_group)
    non_localizing_struct = frozenset(fid for fid, pgs in struct_item_parents.items() if len(pgs) >= 2)

    fits: dict[str, CardFitDetail] = {}
    for did, card in cards.items():
        fits[did] = score_single_card(
            card,
            patient,
            vocab,
            prepared,
            t_grid_h,
            dt_h=dt_eff,
            log_lik_open_world=log_lik_unknown,
            non_localizing_structural_items=non_localizing_struct,
        )

    dids = list(cards.keys())
    n_cards = len(dids)
    log_margs = np.asarray([fits[d].log_marginal_lik for d in dids], dtype=np.float64)

    # 树形父组平衡先验 P(parent) 均等、组内亚型叶均分父组先验 P(d) ∝ K_{parent(d)}^{-1}：
    # 严格保证细分某个父组的临床亚型（如将尿路感染拆分为非闭塞性与闭塞性两片叶）不会凭空倍增该器官家族在未局灶化发热中的总先验权重
    pg_counts: dict[str, int] = {}
    for d in dids:
        pg = cards[d].parent_group
        pg_counts[pg] = pg_counts.get(pg, 0) + 1
    raw_tree_priors = np.asarray([1.0 / float(pg_counts[cards[d].parent_group]) for d in dids], dtype=np.float64)
    raw_tree_priors /= np.sum(raw_tree_priors)
    log_tree_priors = np.log(raw_tree_priors)

    # 上流宿主・デバイス・曝露コンテキスト (C -> D) 事前配分（名簿内事前質量 1.0 - PRIOR_UNKNOWN_MASS = 0.80 を厳密保存し、名簿外 __unknown__ を一切浸食しない）
    ctx_log_shifts = compute_context_prior_log_shifts(cards, patient, vocab)
    ctx_shift_vec = np.asarray([ctx_log_shifts.get(d, 0.0) for d in dids], dtype=np.float64)
    raw_card_priors = raw_tree_priors * np.exp(ctx_shift_vec)
    raw_card_priors /= np.sum(raw_card_priors)
    log_in_deck_priors = np.log(np.maximum(raw_card_priors, 1e-15))

    def _structural_log_discount(reasons: tuple[str, ...], pos_gain: float, unexp_pen: float = 0.0) -> float:
        """将假设自声明结构契约的违背（核心标志物否定 / 未解释异常超载 / 无锚定器质性矛盾 / 低解释度轨迹失配）按有界幅度耦合入归一化后验（消除对连续异常的二次加倍惩罚）。"""
        disc = 0.0
        for r in reasons:
            if (
                r.startswith("unexplained_abnormalities")
                or r.startswith("negated_hallmark")
                or r.startswith("unanchored_structural_finding")
                or r.startswith("unanchored_coinfection_no_focal_support")
                or r.startswith("fastidious_blood_culture_contradiction")
            ):
                disc += LOG_STRUCTURAL_VIOLATION_DISCOUNT
            elif r.startswith("claimed_trajectory_mismatch") and pos_gain < 15.0:
                disc += LOG_STRUCTURAL_VIOLATION_DISCOUNT
        return disc

    single_struct_disc = np.asarray(
        [
            _structural_log_discount(fits[d].fit_fail_reasons, fits[d].explained_pos_gain, fits[d].unexplained_abn_penalty)
            for d in dids
        ],
        dtype=np.float64,
    )

    # 1. 名单内单病相对后验（与 full_belief / unified_belief 保持严格结构折减一致性）
    in_deck_log_joints = log_margs + single_struct_disc + log_in_deck_priors
    log_norm_in_deck = float(_logsumexp(in_deck_log_joints, axis=0))
    in_deck_probs = np.exp(in_deck_log_joints - log_norm_in_deck)
    disease_post = {d: float(p) for d, p in zip(dids, in_deck_probs)}

    # 2. 单病 + "__unknown__"（器官耦合开放世界鬼牌）信念分布（下流所見 Y に対するオープンワールド確率保存を守りつつ名簿内に C -> D 事前配分を適用）
    log_prior_cards_tree = math.log(1.0 - PRIOR_UNKNOWN_MASS) + log_tree_priors
    log_prior_cards_vec = math.log(1.0 - PRIOR_UNKNOWN_MASS) + log_in_deck_priors
    log_prior_unk = math.log(PRIOR_UNKNOWN_MASS)
    neutral_single_and_unk_joints = np.append(
        log_margs + single_struct_disc + log_prior_cards_tree,
        log_lik_unknown + log_prior_unk,
    )
    p_unk_single = float(
        np.exp((log_lik_unknown + log_prior_unk) - float(_logsumexp(neutral_single_and_unk_joints, axis=0)))
    )
    in_deck_single_mass = max(0.0, 1.0 - p_unk_single)
    full_belief = {d: float(in_deck_single_mass * p) for d, p in zip(dids, in_deck_probs)}
    full_belief["__unknown__"] = p_unk_single

    # 3. 评估互补双病叠加假说 `{d_a + d_b}`（零硬编码配对 + 局灶解剖/病原学可辨识性 + 奥卡姆先验惩罚）
    pair_fits: dict[str, CoinfectionPairFit] = {}
    if prepared:
        for da, db in _select_candidate_coinfection_pairs(
            cards,
            fits,
            prepared,
            vocab=vocab,
            non_localizing_structural_items=non_localizing_struct,
            has_active_exposure=bool(patient.exposures),
        ):
            pf = score_coinfection_pair(
                da,
                cards[da],
                fits[da],
                db,
                cards[db],
                fits[db],
                patient,
                vocab,
                prepared,
                t_grid_h,
                dt_h=dt_eff,
                log_lik_open_world=log_lik_unknown,
                non_localizing_structural_items=non_localizing_struct,
            )
            pair_fits[pf.pair_id] = pf

    card_tree_prior_map = {d: float(lp) for d, lp in zip(dids, log_prior_cards_tree)}
    card_log_prior_map = {d: float(lp) for d, lp in zip(dids, log_prior_cards_vec)}
    card_disc_map = {d: float(sd) for d, sd in zip(dids, single_struct_disc)}
    indeck_hyp_keys: list[str] = list(dids)
    indeck_ctx_joints: list[float] = [
        float(fits[d].log_marginal_lik + card_disc_map[d] + card_log_prior_map[d]) for d in dids
    ]
    neutral_hyp_joints: list[float] = [
        float(fits[d].log_marginal_lik + card_disc_map[d] + card_tree_prior_map[d]) for d in dids
    ]
    for pid, pf in pair_fits.items():
        indeck_hyp_keys.append(pid)
        pair_ctx_lp = 0.5 * (card_log_prior_map[pf.disease_a] + card_log_prior_map[pf.disease_b])
        pair_tree_lp = 0.5 * (card_tree_prior_map[pf.disease_a] + card_tree_prior_map[pf.disease_b])
        pair_pos_gain = fits[pf.disease_a].explained_pos_gain + fits[pf.disease_b].explained_pos_gain
        pair_disc = _structural_log_discount(pf.fit_fail_reasons, pair_pos_gain, pf.unexplained_abn_penalty)
        indeck_ctx_joints.append(float(pf.log_marginal_lik + pair_disc + pair_ctx_lp + LOG_COINFECTION_PRIOR_PENALTY))
        neutral_hyp_joints.append(float(pf.log_marginal_lik + pair_disc + pair_tree_lp + LOG_COINFECTION_PRIOR_PENALTY))
    neutral_hyp_joints.append(float(log_lik_unknown + log_prior_unk))

    neutral_hyp_arr = np.asarray(neutral_hyp_joints, dtype=np.float64)
    p_unk_unified_conserved = float(
        np.exp(neutral_hyp_arr[-1] - float(_logsumexp(neutral_hyp_arr, axis=0)))
    )
    indeck_ctx_arr = np.asarray(indeck_ctx_joints, dtype=np.float64)
    indeck_ctx_probs = np.exp(indeck_ctx_arr - float(_logsumexp(indeck_ctx_arr, axis=0)))
    indeck_unified_mass = max(0.0, 1.0 - p_unk_unified_conserved)
    unified_belief: dict[str, float] = {
        k: float(indeck_unified_mass * p) for k, p in zip(indeck_hyp_keys, indeck_ctx_probs)
    }
    unified_belief["__unknown__"] = p_unk_unified_conserved

    coinfection_post = {
        pid: unified_belief[pid]
        for pid in sorted(pair_fits.keys(), key=lambda k: -unified_belief[k])
    }
    top_hypothesis = max(unified_belief.keys(), key=lambda k: unified_belief[k])

    # 名单内假说下每张疾病卡的边际在场概率 P(d active | in-deck)（单发或作为双病之一同时激活）
    in_deck_mass = max(1.0 - unified_belief["__unknown__"], 1e-12)
    marginal_presence: dict[str, float] = {}
    for d in dids:
        active_p = unified_belief[d]
        for pid, pf in pair_fits.items():
            if pf.disease_a == d or pf.disease_b == d:
                active_p += unified_belief[pid]
        marginal_presence[d] = float(min(max(active_p / in_deck_mass, 0.0), 1.0))

    # 4. 父组聚合（在包含 __unknown__ 的完整开放世界概率空间上统计各父组真实信念质量，防未做局灶检查前虚报 99.9% 父组确信）
    all_parent_groups = {cards[d].parent_group for d in dids}
    parent_post: dict[str, float] = {pg: 0.0 for pg in all_parent_groups}
    passing_parent_post: dict[str, float] = {pg: 0.0 for pg in all_parent_groups}

    for d in dids:
        pg = cards[d].parent_group
        p_d = unified_belief[d]
        parent_post[pg] += p_d
        if (
            fits[d].passes_fit
            and fits[d].has_parent_organ_anchor
            and fits[d].log_bf_vs_unknown >= IDENTIFIED_MIN_OPEN_LOG_BF
        ):
            passing_parent_post[pg] += p_d

    for pid, pf in pair_fits.items():
        p_ab = unified_belief[pid]
        pg_a = cards[pf.disease_a].parent_group
        pg_b = cards[pf.disease_b].parent_group
        for pg in {pg_a, pg_b}:
            parent_post[pg] += p_ab
            if pf.passes_fit and pf.log_bf_vs_unknown >= IDENTIFIED_MIN_OPEN_LOG_BF:
                passing_parent_post[pg] += p_ab

    any_single_passes = any(f.passes_fit for f in fits.values())
    any_pair_passes = any(pf.passes_fit for pf in pair_fits.values())
    any_passes = any_single_passes or any_pair_passes
    p_unk_unified = unified_belief["__unknown__"]

    top_did = max(dids, key=lambda d: disease_post[d])
    top_single_open_prob = full_belief[top_did]

    if not any_passes or p_unk_unified >= 0.55:
        verdict = "expand_list"
        parent_verdict = "expand_list"
    elif top_hypothesis in pair_fits:
        pf_top = pair_fits[top_hypothesis]
        if (
            pf_top.passes_fit
            and fits[pf_top.disease_a].has_focal_organ_anchor
            and fits[pf_top.disease_b].has_focal_organ_anchor
            and pf_top.log_bf_vs_unknown >= IDENTIFIED_MIN_OPEN_LOG_BF
            and unified_belief[top_hypothesis] >= 0.80
            and p_unk_unified < 0.20
        ):
            verdict = "coinfection_identified"
        else:
            verdict = "split"

        pg_a = cards[pf_top.disease_a].parent_group
        pg_b = cards[pf_top.disease_b].parent_group
        top_pg = max(parent_post.keys(), key=lambda g: parent_post[g])
        if pg_a == pg_b and passing_parent_post.get(top_pg, 0.0) >= 0.88 and p_unk_unified < 0.20:
            parent_verdict = "identified"
        elif verdict == "coinfection_identified" and pg_a != pg_b:
            parent_verdict = "coinfection_identified"
        else:
            parent_verdict = "split"
    else:
        if (
            fits[top_did].passes_fit
            and fits[top_did].has_focal_organ_anchor
            and fits[top_did].log_bf_vs_unknown >= IDENTIFIED_MIN_OPEN_LOG_BF
            and unified_belief[top_did] >= 0.85
            and top_single_open_prob >= 0.88
            and p_unk_unified < 0.20
        ):
            verdict = "identified"
        else:
            verdict = "split"

        top_pg = max(parent_post.keys(), key=lambda g: parent_post[g])
        if passing_parent_post.get(top_pg, 0.0) >= 0.88 and p_unk_unified < 0.20:
            parent_verdict = "identified"
        else:
            parent_verdict = "split"

    top_residuals = (
        pair_fits[top_hypothesis].residual_items
        if top_hypothesis in pair_fits
        else fits[top_did].residual_items
    )

    elapsed_ms = (time.perf_counter() - t_start_wall) * 1000.0
    return PosteriorSummary(
        verdict=verdict,
        parent_verdict=parent_verdict,
        disease_post=disease_post,
        full_belief_with_unknown=full_belief,
        parent_post=parent_post,
        passing_parent_post=passing_parent_post,
        log_lik_unknown=log_lik_unknown,
        fits=fits,
        top_residuals=top_residuals,
        elapsed_ms=elapsed_ms,
        coinfection_post=coinfection_post,
        primary_Plus_coinfection_belief=unified_belief,
        top_hypothesis=top_hypothesis,
        marginal_disease_presence=marginal_presence,
        pair_fits=pair_fits,
    )
