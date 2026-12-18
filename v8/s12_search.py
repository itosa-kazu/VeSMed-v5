"""写法约定 12.4 第 1、2、4 条（1031–1035、1039–1044 行）：
- 必精算基础集合（1031 行）：仅背景无急性病 H0 = ()（调 12.2 第 2 条）与名单外兜底 _unlisted_disease（即使 12.1 全格失效亦送 12.2 第 3 条）；
- 单病精算次序与三条同时满足的停止判据（1032–1035 行）、上限 single_max_refined 与有效候选耗尽必停、各条首次满足位置与数值记录；
- 失败分项核算：12.1 全格失效（L1 = -inf）不进排序且不阻挡第三款，12.2 failed_physical_boundary 不进 E_max、不进后验分母；
- 精确集合 H_exact 上的后验归一化（1040 行）：构造与 v8.hypotheses.Search 同形状结果，直通 v8.posterior.{posterior, by_disease}；
- 含病假设起病滞后与强度报法（1041–1043 行，H0 不报）：标准化求积节点权重 p_n 换回原物理量 (Delta t_lag, xi) 后的离散加权分位数
  q05 / q50 / q95（不插值）与代表节点 (Delta t_lag*, xi*)；
- 四项审计指标（1044 行）：(1) 精算单病/两病数与停因；(2) 未精算最高粗分与已精算最优粗分之差及全格失效名单；
  (3) 最优假设 H* 代表轨迹上的 max_m r_m(H*) 与 r_m > audit_high_residual_nats 清单（仅所见 id、时刻与残差数）；
  (4) 两病对 ESS、加批与失效粒子计数结构（两病未搭留空注明）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import time
from typing import Any, Callable, Collection, Mapping, Sequence

import numpy as np

from . import (
    disease as D,
    hypotheses,
    laplace_glue,
    model_config,
    posterior,
    s12_axis,
    s12_base,
    s12_layer1,
    s12_single,
    s12_sweep,
)

UNLISTED_DISEASE_ID = s12_single.UNLISTED_DISEASE_ID
DUAL_NOT_BUILT = "两病未搭"

STOP_THREE_CRITERIA = "three_criteria"
STOP_MAX_REFINED = "max_refined"
STOP_CANDIDATES_EXHAUSTED = "candidates_exhausted"

CLAUSE_MIN_REFINED = "min_refined"
CLAUSE_CONSECUTIVE_GAP = "consecutive_evidence_gap"
CLAUSE_COARSE_GAP = "coarse_gap"
CLAUSE_ORDER: tuple[str, str, str] = (
    CLAUSE_MIN_REFINED,
    CLAUSE_CONSECUTIVE_GAP,
    CLAUSE_COARSE_GAP,
)

QUANTILE_PROBS: tuple[float, float, float] = (0.05, 0.50, 0.95)

def _json_num(v: float | None) -> float | None:
    if v is None:
        return None
    return s12_axis._json_num(v)


_json_array = s12_axis._json_array


def _label_key(key: hypotheses.Key) -> str:
    return "+".join(key) if key else "()"


# ---------------------------------------------- config reading (0.1 strict) ---

@dataclass(frozen=True)
class _SearchConfig:
    single_min_refined: int
    single_max_refined: int
    single_stop_consecutive: int
    single_stop_evidence_gap_nats: float
    single_stop_coarse_gap_nats: float
    audit_high_residual_nats: float


def _pos_int(section: Mapping[str, Any], key: str) -> int:
    v = section[key]
    if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
        raise ValueError(f"{key} 须为正整数（int >= 1），读到 {v!r}")
    return int(v)


def _pos_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) > 0.0):
        raise ValueError(f"{key} 须为有限正实数（> 0），读到 {v!r}")
    return float(v)


def _read_search_config(config: model_config.Config) -> _SearchConfig:
    """约定 0.1（35–38 行）与 12.4 导语（1029 行）：全部门槛与容量数严格自 inference_config 读取，不补缺省值。"""
    inf = config.inference
    min_ref = _pos_int(inf, "single_min_refined")
    max_ref = _pos_int(inf, "single_max_refined")
    if max_ref < min_ref:
        raise ValueError(f"single_max_refined 须 >= single_min_refined，读到 {max_ref} < {min_ref}")
    return _SearchConfig(
        single_min_refined=min_ref,
        single_max_refined=max_ref,
        single_stop_consecutive=_pos_int(inf, "single_stop_consecutive"),
        single_stop_evidence_gap_nats=_pos_real(inf, "single_stop_evidence_gap_nats"),
        single_stop_coarse_gap_nats=_pos_real(inf, "single_stop_coarse_gap_nats"),
        audit_high_residual_nats=_pos_real(inf, "audit_high_residual_nats"),
    )


# --------------------------- coordinate conversion & discrete quantiles ---

def lag_and_intensity_from_std(
    median_h: float,
    log_sd: float,
    mean: float,
    sd: float,
    u_tilde: float,
    xi_tilde: float,
) -> tuple[float, float]:
    """约定 12.2 第 1 条（937 行）：由标准化求积节点坐标 (u~, xi~) 换回物理起病滞后 Delta t_lag（小时）与连续强度 xi。"""
    med_f = float(median_h)
    lsd_f = float(log_sd)
    mean_f = float(mean)
    sd_f = float(sd)
    u_f = float(u_tilde)
    xi_f = float(xi_tilde)
    if not (med_f > 0.0 and math.isfinite(med_f) and lsd_f > 0.0 and math.isfinite(lsd_f)):
        raise ValueError(f"onset_lag_h 参数须满足有限正数，读到 median_h={median_h!r}, log_sd={log_sd!r}")
    if not (math.isfinite(mean_f) and sd_f > 0.0 and math.isfinite(sd_f)):
        raise ValueError(f"intensity 参数须满足有限 mean 与正 sd，读到 mean={mean!r}, sd={sd!r}")
    if not (math.isfinite(u_f) and math.isfinite(xi_f)):
        raise ValueError(f"标准化节点坐标须有限，读到 u~={u_tilde!r}, xi~={xi_tilde!r}")
    lag_h = med_f * math.exp(lsd_f * u_f)
    xi = mean_f + sd_f * xi_f
    return float(lag_h), float(xi)


def weighted_quantiles(
    values: Sequence[float] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    probs: Sequence[float] = QUANTILE_PROBS,
) -> tuple[float, ...]:
    """约定 12.4 第 4 条（1042 行）：在给定粒子/求积节点表 (值, 权重) 上计算离散加权分位数（不插值外推）。

    将正权重有效节点按物理量升序排列（物理值并列时保原始顺序），对每个分位点 0 < q <= 1 取首个使归一化累积权重
    sum_{k <= j} p_{(k)} >= q 成立的节点物理值（以 math.fsum(w[:j+1]) / math.fsum(w) 精确比值判断，零人工容差）。
    """
    if len(values) != len(weights):
        raise ValueError(f"values 与 weights 长度须一致，读到 {len(values)} 与 {len(weights)}")
    q_list: list[float] = []
    for q in probs:
        if isinstance(q, bool) or not isinstance(q, (int, float)) or not (0.0 < float(q) <= 1.0 and math.isfinite(float(q))):
            raise ValueError(f"分位概率 q 须满足 0 < q <= 1，读到 {q!r}")
        q_list.append(float(q))

    positive_pairs: list[tuple[float, int, float]] = []
    for idx, (v, w) in enumerate(zip(values, weights)):
        if isinstance(v, bool) or isinstance(w, bool):
            raise ValueError("values 与 weights 元素不得为布尔值")
        vf = float(v)
        wf = float(w)
        if not math.isfinite(vf):
            raise ValueError(f"第 {idx} 个粒子物理值非有限：{v!r}")
        if not (math.isfinite(wf) and wf >= 0.0):
            raise ValueError(f"第 {idx} 个粒子权重须为有限非负实数：{w!r}")
        if wf > 0.0:
            positive_pairs.append((vf, idx, wf))

    if not positive_pairs:
        raise ValueError("有效粒子正权重总和为 0，无法计算离散分位数")

    positive_pairs.sort(key=lambda item: (item[0], item[1]))
    sorted_vals = [item[0] for item in positive_pairs]
    sorted_wts = [item[2] for item in positive_pairs]
    total_w = float(math.fsum(sorted_wts))
    if not (total_w > 0.0 and math.isfinite(total_w)):
        raise ValueError(f"粒子总权重非有限正数：{total_w!r}")

    n_pos = len(sorted_vals)
    prefix_cums: list[float] = []
    for j in range(n_pos):
        if j == n_pos - 1:
            prefix_cums.append(1.0)
        else:
            prefix_cums.append(float(math.fsum(sorted_wts[: j + 1]) / total_w))

    out: list[float] = []
    for qf in q_list:
        picked = sorted_vals[-1]
        for val_j, cum_j in zip(sorted_vals, prefix_cums):
            if cum_j >= qf:
                picked = val_j
                break
        out.append(float(picked))
    return tuple(out)


def weighted_quantile(
    values: Sequence[float] | np.ndarray,
    weights: Sequence[float] | np.ndarray,
    q: float,
) -> float:
    """约定 12.4 第 4 条（1042 行）：单个分位概率 q 的离散加权分位数（不插值）。"""
    return weighted_quantiles(values, weights, (q,))[0]


@dataclass(frozen=True)
class InstanceEstimate:
    """约定 12.4 第 4 条（1041–1043 行）：含病假设内单个病实例的起病滞后（小时）与连续强度分位数及代表节点值。"""
    disease_id: str
    valid_nodes: int
    lag_q05_h: float
    lag_q50_h: float
    lag_q95_h: float
    lag_representative_h: float
    xi_q05: float
    xi_q50: float
    xi_q95: float
    xi_representative: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "disease_id": self.disease_id,
            "valid_nodes": int(self.valid_nodes),
            "lag_h": {
                "q05": _json_num(self.lag_q05_h),
                "q50": _json_num(self.lag_q50_h),
                "q95": _json_num(self.lag_q95_h),
                "representative": _json_num(self.lag_representative_h),
            },
            "intensity": {
                "q05": _json_num(self.xi_q05),
                "q50": _json_num(self.xi_q50),
                "q95": _json_num(self.xi_q95),
                "representative": _json_num(self.xi_representative),
            },
        }


def single_posterior_weights(
    nodes: Sequence[s12_single.PartitionNode],
) -> tuple[tuple[s12_single.PartitionNode, ...], np.ndarray]:
    """约定 12.4 第 4 条（1041 行）：单病各有效分区求积节点的归一化后验权重 p_n ∝ area_n * exp(ln pi~_marg(n))。"""
    valid_nodes = tuple(
        nd for nd in nodes if bool(nd.valid) and math.isfinite(float(nd.ln_pi_marg)) and float(nd.area) > 0.0
    )
    if not valid_nodes:
        raise ValueError("单病无有效求积节点，无法归一化节点后验权重")
    log_w = [math.log(float(nd.area)) + float(nd.ln_pi_marg) for nd in valid_nodes]
    top = max(log_w)
    unnorm = [math.exp(lw - top) for lw in log_w]
    denom = float(math.fsum(unnorm))
    weights = np.array([w / denom for w in unnorm], dtype=float)
    return valid_nodes, weights


def report_single_onset_intensity(
    disease_obj: D.Disease,
    single_res: s12_single.SingleResult,
) -> InstanceEstimate:
    """约定 12.4 第 4 条（1041–1043 行）：对已精算且出有限证据的单病假设，由分区求积节点计算起病滞后与强度的
    q05 / q50 / q95 与代表节点 (Delta t_lag*, xi*)。"""
    if single_res.failed_physical_boundary or not math.isfinite(float(single_res.evidence)):
        raise ValueError(f"{single_res.disease_id}: 单病未产出有限精确证据，不能生成起病滞后与强度后验")
    if single_res.representative_node is None:
        raise ValueError(f"{single_res.disease_id}: 缺少代表求积节点 representative_node")

    valid_nodes, p_n = single_posterior_weights(single_res.nodes)
    med_h = disease_obj.lag.median_h
    lsd = disease_obj.lag.log_sd
    xi_mean = disease_obj.intensity.mean
    xi_sd = disease_obj.intensity.sd

    lags: list[float] = []
    xis: list[float] = []
    for nd in valid_nodes:
        lag_i, xi_i = lag_and_intensity_from_std(med_h, lsd, xi_mean, xi_sd, nd.u, nd.xi)
        lags.append(lag_i)
        xis.append(xi_i)

    rep_nd = single_res.representative_node
    rep_lag, rep_xi = lag_and_intensity_from_std(med_h, lsd, xi_mean, xi_sd, rep_nd.u, rep_nd.xi)
    lag_q05, lag_q50, lag_q95 = weighted_quantiles(lags, p_n, QUANTILE_PROBS)
    xi_q05, xi_q50, xi_q95 = weighted_quantiles(xis, p_n, QUANTILE_PROBS)

    return InstanceEstimate(
        disease_id=disease_obj.disease_id,
        valid_nodes=len(valid_nodes),
        lag_q05_h=lag_q05,
        lag_q50_h=lag_q50,
        lag_q95_h=lag_q95,
        lag_representative_h=rep_lag,
        xi_q05=xi_q05,
        xi_q50=xi_q50,
        xi_q95=xi_q95,
        xi_representative=rep_xi,
    )


# ------------------------------------ outcomes, stopping & audit structures ---

@dataclass(frozen=True)
class H0Outcome:
    """轻量 H0 精算结果包装（供给定数值表测试与真实 NodeResult 统一接入）。"""
    valid: bool
    evidence: float
    trajectory: s12_axis.NodeTrajectory | None = None
    walks: int = 0
    failure_reason: str | None = None


@dataclass(frozen=True)
class SingleOutcome:
    """轻量单病精算结果包装（供给定 (粗分, 证据) 序列测试与真实 SingleResult 统一接入）。"""
    disease_id: str
    evidence: float
    failed_physical_boundary: bool = False
    representative_trajectory: s12_axis.NodeTrajectory | None = None
    walks: int = 0


@dataclass
class ClauseStatus:
    """单病停止判据单款的首次满足记录与停时状态（12.4 第 2 条 1033–1035 行）。"""
    clause: str
    first_met_step: int | None = None
    first_met_disease: str | None = None
    first_met_numbers: dict[str, Any] | None = None
    met_at_stop: bool = False
    numbers_at_stop: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause": self.clause,
            "first_met_step": self.first_met_step,
            "first_met_disease": self.first_met_disease,
            "first_met_numbers": (
                None
                if self.first_met_numbers is None
                else {
                    k: (_json_num(v) if (v is None or isinstance(v, float)) else v)
                    for k, v in self.first_met_numbers.items()
                }
            ),
            "met_at_stop": bool(self.met_at_stop),
            "numbers_at_stop": {
                k: (_json_num(v) if (v is None or isinstance(v, float)) else v)
                for k, v in self.numbers_at_stop.items()
            },
        }


@dataclass(frozen=True)
class SingleStopDetail:
    """单病精算停法完整账本：最终触发原因、停在第几个单病、哪一款先满足及当时各项数值。"""
    stopped_by: str
    stopped_at_step: int
    stopped_at_disease: str | None
    first_met_order: tuple[str, ...]
    clauses: Mapping[str, ClauseStatus]
    stop_text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stopped_by": self.stopped_by,
            "stopped_at_step": int(self.stopped_at_step),
            "stopped_at_disease": self.stopped_at_disease,
            "first_met_order": list(self.first_met_order),
            "clauses": {k: self.clauses[k].to_dict() for k in CLAUSE_ORDER},
            "stop_text": self.stop_text,
        }


@dataclass(frozen=True)
class DualPairAudit:
    """约定 12.4 第 4 条审计 (4)（1044 行）：单个已精算两病对的 ESS、加批与失效粒子计数结构（预搭供两病件填入）。"""
    key: tuple[str, str]
    ess: float
    adapted_second_batch: bool
    total_particles: int
    invalid_particles: int
    invalid_by_reason: Mapping[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pair": _label_key(self.key),
            "ess": _json_num(self.ess),
            "adapted_second_batch": bool(self.adapted_second_batch),
            "total_particles": int(self.total_particles),
            "invalid_particles": int(self.invalid_particles),
            "invalid_by_reason": {str(k): int(v) for k, v in self.invalid_by_reason.items()},
        }


@dataclass(frozen=True)
class AuditReport:
    """约定 12.4 第 4 条（1044 行）每份病例末尾固定输出的四项审计指标。"""
    single_refined_count: int
    single_exact_finite_count: int
    single_failed_physical_boundary_count: int
    dual_refined_count: int
    single_stop_detail: SingleStopDetail
    dual_stop_reason: str
    single_max_refined_coarse: float
    single_max_unrefined_coarse: float
    single_unrefined_minus_refined: float | None
    single_refined_minus_unrefined: float | None
    single_unrefined_valid_count: int
    single_coarse_all_failed: tuple[str, ...]
    best_key: hypotheses.Key | None
    audit_high_residual_nats: float
    max_residual_nats: float | None
    high_residuals: tuple[dict[str, Any], ...]
    dual_pairs: tuple[DualPairAudit, ...] = ()
    dual_status: str = DUAL_NOT_BUILT

    def to_dict(self) -> dict[str, Any]:
        return {
            "item1_refinement_and_stop": {
                "single_refined_count": int(self.single_refined_count),
                "single_exact_finite_count": int(self.single_exact_finite_count),
                "single_failed_physical_boundary_count": int(self.single_failed_physical_boundary_count),
                "dual_refined_count": int(self.dual_refined_count),
                "single_stop_reason": self.single_stop_detail.stop_text,
                "single_stop_detail": self.single_stop_detail.to_dict(),
                "dual_stop_reason": self.dual_stop_reason,
                "note": self.dual_status,
            },
            "item2_coarse_gap": {
                "single_max_refined_coarse": _json_num(self.single_max_refined_coarse),
                "single_max_refined_coarse_is_neg_inf": not math.isfinite(self.single_max_refined_coarse),
                "single_max_unrefined_coarse": _json_num(self.single_max_unrefined_coarse),
                "single_max_unrefined_coarse_is_neg_inf": not math.isfinite(self.single_max_unrefined_coarse),
                "single_unrefined_minus_refined": _json_num(self.single_unrefined_minus_refined),
                "single_refined_minus_unrefined": _json_num(self.single_refined_minus_unrefined),
                "single_unrefined_valid_count": int(self.single_unrefined_valid_count),
                "single_coarse_all_failed_count": len(self.single_coarse_all_failed),
                "single_coarse_all_failed": list(self.single_coarse_all_failed),
                "dual": {
                    "status": self.dual_status,
                    "max_refined_coarse": None,
                    "max_unrefined_coarse": None,
                    "unrefined_minus_refined": None,
                    "refined_minus_unrefined": None,
                },
            },
            "item3_best_trajectory_residuals": {
                "best_hypothesis": None if self.best_key is None else _label_key(self.best_key),
                "threshold_nats": _json_num(self.audit_high_residual_nats),
                "max_residual_nats": _json_num(self.max_residual_nats),
                "high_residual_count": len(self.high_residuals),
                "high_residuals": [
                    {
                        "observation_id": str(it["observation_id"]),
                        "t_h": _json_num(it["t_h"]),
                        "residual_nats": _json_num(it["residual_nats"]),
                    }
                    for it in self.high_residuals
                ],
            },
            "item4_dual_is": {
                "status": self.dual_status,
                "pairs": [p.to_dict() for p in self.dual_pairs],
            },
        }


# ------------------------------- compact node-level JSON summaries (no trajectories) ---

def summarize_h0(
    h0: s12_axis.NodeResult | H0Outcome,
    elapsed_s: float | None = None,
) -> dict[str, Any]:
    """输出 H0 节点级精确指标与计数（不含整条状态轨迹或 H_ax / A 矩阵，避免撑大 result.json）。"""
    elapsed_val = _json_num(elapsed_s)
    if isinstance(h0, s12_axis.NodeResult):
        st = h0.stats
        act = h0.active
        ok = bool(h0.valid)
        return {
            "valid": ok,
            "status": h0.status,
            "evidence": _json_num(h0.ln_z_nl) if ok else None,
            "elapsed_s": elapsed_val,
            "t_init_h": _json_num(h0.t_init),
            "f0": _json_num(h0.f0),
            "delta_act": _json_num(h0.delta_act),
            "ln_z_lin": _json_num(h0.ln_z_lin),
            "f_star": _json_num(h0.f_star),
            "ln_z_nl": _json_num(h0.ln_z_nl),
            "grad_norm": _json_num(h0.grad_norm),
            "q_rem_star": _json_num(st.get("q_rem_star")) if ok else None,
            "stop_reason": st.get("stop_reason") if ok else None,
            "phase1_steps": int(st["phase1_steps"]) if (ok and st.get("phase1_steps") is not None) else None,
            "phase2_steps": int(st["phase2_steps"]) if (ok and st.get("phase2_steps") is not None) else None,
            "stop_stage": str(st["stop_stage"]) if (ok and st.get("stop_stage") is not None) else None,
            "switch_round": int(st["switch_round"]) if (ok and st.get("switch_round") is not None) else None,
            "max_step_norm": _json_num(st.get("max_step_norm")) if ok else None,
            "pos_obs_zero_curv_count": (
                int(st["pos_obs_zero_curv_count"])
                if (ok and st.get("pos_obs_zero_curv_count") is not None)
                else None
            ),
            "d_ax": 0 if act is None else int(act.d_ax),
            "active_axes": [] if act is None else list(act.axes),
            "z_star": _json_array(h0.z_star),
            "counts": {
                "gn_steps": int(st.get("gn_steps", 0)),
                "gn_rounds_entered": int(st.get("gn_rounds_entered", 0)),
                "backtracks": int(st.get("backtracks", 0)),
                "line_search_trials": int(st.get("line_search_trials", 0)),
                "sens_walks": int(st.get("sens_walks", 0)),
                "value_walks": int(st.get("value_walks", 0)),
                "ode_steps_accepted": int(st.get("ode_steps_accepted", 0)),
                "ode_steps_rejected": int(st.get("ode_steps_rejected", 0)),
                "pos_obs_nonpositive_log_reading_count": int(st.get("pos_obs_nonpositive_log_reading_count", 0)),
                "trial_failures": dict(st.get("trial_failures") or {}),
                "failure_reason": st.get("failure_reason"),
            },
        }
    return {
        "valid": bool(h0.valid),
        "status": "ok" if h0.valid else "trial_invalid",
        "evidence": _json_num(h0.evidence) if h0.valid else None,
        "elapsed_s": elapsed_val,
        "counts": {"walks": int(h0.walks), "failure_reason": h0.failure_reason},
    }


def summarize_single(
    sr: s12_single.SingleResult | SingleOutcome,
    coarse_l1: float,
    elapsed_s: float | None = None,
) -> dict[str, Any]:
    """输出单个已精算单病的节点级求积数与计数（不含 representative_trajectory 状态矩阵）。"""
    elapsed_val = _json_num(elapsed_s)
    if isinstance(sr, s12_single.SingleResult):
        act = sr.active_axes
        return {
            "disease_id": sr.disease_id,
            "coarse_l1": _json_num(coarse_l1),
            "coarse_l1_is_neg_inf": not math.isfinite(coarse_l1),
            "evidence": None if sr.failed_physical_boundary else _json_num(sr.evidence),
            "elapsed_s": elapsed_val,
            "e2_diagnostic": _json_num(sr.e2_diagnostic),
            "failed_physical_boundary": bool(sr.failed_physical_boundary),
            "delta_bar": _json_num(sr.delta_bar),
            "covered_level1_area": _json_num(sr.covered_level1_area),
            "partition_area": _json_num(sr.partition_area),
            "d_ax": 0 if act is None else int(act.d_ax),
            "active_axes": [] if act is None else list(act.axes),
            "reference_node_index": sr.reference_node_index,
            "representative_node_index": sr.representative_node_index,
            "representative_z_star": _json_array(sr.representative_z_star),
            "r_indices": list(sr.r_indices),
            "r_ok_indices": list(sr.r_ok_indices),
            "r_diagnostics": [d.to_dict() for d in sr.r_diagnostics],
            "nodes": [nd.to_dict() for nd in sr.nodes],
            "tail_cells": [
                {
                    "a": int(pt.a),
                    "b": int(pt.b),
                    "u_tilde": _json_num(pt.u),
                    "xi_tilde": _json_num(pt.xi),
                    "area": _json_num(pt.area),
                    "ell": _json_num(pt.ell),
                }
                for pt in sr.tail_cells
            ],
            "counts": dict(sr.counts),
        }
    return {
        "disease_id": sr.disease_id,
        "coarse_l1": _json_num(coarse_l1),
        "coarse_l1_is_neg_inf": not math.isfinite(coarse_l1),
        "evidence": None if sr.failed_physical_boundary else _json_num(sr.evidence),
        "elapsed_s": elapsed_val,
        "failed_physical_boundary": bool(sr.failed_physical_boundary),
        "nodes": [],
        "counts": {"ode_walks": int(sr.walks), "failed_physical_boundary": bool(sr.failed_physical_boundary)},
    }


@dataclass
class SingleSearchResult:
    """约定 12.4 第 1、2、4 条单病精算编排、精确集后验、起病滞后/强度报法与四项审计汇总。"""
    search: hypotheses.Search
    posterior: posterior.Posterior
    by_disease: dict[str, float]
    h0: s12_axis.NodeResult | H0Outcome
    h0_evidence: float
    h0_failed: bool
    coarse_l1: dict[str, float]
    s1_order: tuple[str, ...]
    single_results: dict[str, s12_single.SingleResult | SingleOutcome]
    e_max: float
    best_key: hypotheses.Key | None
    coarse_all_failed: tuple[str, ...]
    failed_physical_boundary: tuple[str, ...]
    unrefined_valid: tuple[str, ...]
    stop_detail: SingleStopDetail
    onset_and_intensity: dict[hypotheses.Key, tuple[InstanceEstimate, ...]]
    audit: AuditReport
    counts: dict[str, int]
    h0_seconds: float = 0.0
    single_seconds: dict[str, float] = field(default_factory=dict)

    def summary_single_search(self) -> dict[str, Any]:
        return {
            "order_refined": list(self.s1_order),
            "refined_count": len(self.s1_order),
            "e_max": _json_num(self.e_max),
            "best_hypothesis": None if self.best_key is None else _label_key(self.best_key),
            "coarse_all_failed_count": len(self.coarse_all_failed),
            "coarse_all_failed": list(self.coarse_all_failed),
            "failed_physical_boundary_count": len(self.failed_physical_boundary),
            "failed_physical_boundary": list(self.failed_physical_boundary),
            "unrefined_valid_count": len(self.unrefined_valid),
            "unrefined_valid": list(self.unrefined_valid),
            "stop_reason": self.stop_detail.stop_text,
            "stop_detail": self.stop_detail.to_dict(),
            "diseases": {
                did: summarize_single(
                    self.single_results[did],
                    self.coarse_l1[did],
                    elapsed_s=self.single_seconds.get(did),
                )
                for did in self.s1_order
            },
        }

    def summary_posterior(self) -> dict[str, Any]:
        return {
            "exact_hypotheses_count": len(self.posterior.probs),
            "ranked": [[_label_key(k), float(p)] for k, p in self.posterior.ranked()],
            "log_evidence": {_label_key(k): _json_num(v) for k, v in self.posterior.log_evidence.items()},
            "by_disease": {did: float(p) for did, p in self.by_disease.items()},
            "catchall": _json_num(self.posterior.catchall),
            "unassessed": [_label_key(k) for k in self.posterior.unassessed],
            "notes": list(self.posterior.notes),
        }

    def summary_onset_and_intensity(self) -> dict[str, Any]:
        return {
            _label_key(k): [est.to_dict() for est in insts]
            for k, insts in self.onset_and_intensity.items()
        }


# ------------------------------------ core 12.4 search & audit formatting ---

def _fmt_num(v: float | None) -> str:
    if v is None:
        return "无"
    f = float(v)
    if f == -math.inf:
        return "-inf"
    if f == math.inf:
        return "+inf"
    if math.isnan(f):
        return "nan"
    return f"{f:.6g}"


def _format_stop_text(
    stopped_by: str,
    step: int,
    did: str | None,
    first_met_order: Sequence[str],
    clauses: Mapping[str, ClauseStatus],
    cfg: _SearchConfig,
) -> str:
    head_map = {
        STOP_THREE_CRITERIA: f"三条停止判据同时满足（停在第 {step} 个精算单病 {did}）",
        STOP_MAX_REFINED: f"达到单病精算上限 single_max_refined = {cfg.single_max_refined}（停在第 {step} 个精算单病 {did}）",
        STOP_CANDIDATES_EXHAUSTED: (
            "有效粗分单病候选耗尽（0 个可精算单病）"
            if step == 0
            else f"有效粗分单病候选耗尽（共精算 {step} 个单病，末个 {did}）"
        ),
    }
    clause_labels = {
        CLAUSE_MIN_REFINED: "第一款(S1>=single_min_refined)",
        CLAUSE_CONSECUTIVE_GAP: "第二款(连续新精算<E_max-gap)",
        CLAUSE_COARSE_GAP: "第三款(剩余最高粗分<已精算最高粗分-coarse_gap)",
    }

    parts = [head_map[stopped_by]]
    if first_met_order:
        seq_words: list[str] = []
        for rank_idx, cname in enumerate(first_met_order, 1):
            cs = clauses[cname]
            fn = cs.first_met_numbers or {}
            if cname == CLAUSE_MIN_REFINED:
                detail = f"|S1|={fn.get('s1_count')}/{fn.get('single_min_refined')}"
            elif cname == CLAUSE_CONSECUTIVE_GAP:
                detail = (
                    f"连续={fn.get('consecutive_low')}/{fn.get('single_stop_consecutive')}, "
                    f"E={_fmt_num(fn.get('last_evidence'))}, E_max={_fmt_num(fn.get('e_max'))}, "
                    f"门槛={_fmt_num(fn.get('evidence_threshold'))}"
                )
            else:
                detail = (
                    f"未精算最高L1={_fmt_num(fn.get('max_l1_unrefined'))}, "
                    f"已精算最高L1={_fmt_num(fn.get('max_l1_refined'))}, "
                    f"门槛={_fmt_num(fn.get('coarse_threshold'))}"
                )
            seq_words.append(
                f"第{rank_idx}先满足 {clause_labels[cname]}（在第 {cs.first_met_step} 个 {cs.first_met_disease}：{detail}）"
            )
        parts.append("各款首次满足次序：" + "；".join(seq_words))
    else:
        parts.append("各款首次满足次序：三条判据均未满足")

    unmet_words: list[str] = []
    for cname in CLAUSE_ORDER:
        cs = clauses[cname]
        if not cs.met_at_stop:
            an = cs.numbers_at_stop
            if cname == CLAUSE_MIN_REFINED:
                unmet_words.append(f"{clause_labels[cname]}未满足(|S1|={an.get('s1_count')}<{cfg.single_min_refined})")
            elif cname == CLAUSE_CONSECUTIVE_GAP:
                unmet_words.append(
                    f"{clause_labels[cname]}未满足(连续={an.get('consecutive_low')}<{cfg.single_stop_consecutive}, "
                    f"E_max={_fmt_num(an.get('e_max'))})"
                )
            else:
                unmet_words.append(
                    f"{clause_labels[cname]}未满足(未精算最高L1={_fmt_num(an.get('max_l1_unrefined'))}, "
                    f"已精算最高L1={_fmt_num(an.get('max_l1_refined'))}, gap={cfg.single_stop_coarse_gap_nats:g})"
                )
    if unmet_words:
        parts.append("停时未满足款：" + "；".join(unmet_words))
    return "。".join(parts)


def _extract_outcome_walks(sr: s12_single.SingleResult | SingleOutcome) -> int:
    if isinstance(sr, s12_single.SingleResult):
        return int(sr.counts.get("ode_walks", 0))
    return int(sr.walks)


def _extract_rep_trajectory(sr: s12_single.SingleResult | SingleOutcome) -> s12_axis.NodeTrajectory | None:
    return sr.representative_trajectory


def run_single_search(
    *,
    h0: s12_axis.NodeResult | H0Outcome,
    coarse_l1: Mapping[str, float],
    eval_single: Callable[[str], s12_single.SingleResult | SingleOutcome],
    config: model_config.Config,
    catchall_ids: Collection[str] = (),
    diseases: Mapping[str, D.Disease] | None = None,
    findings: laplace_glue.Findings | None = None,
    h0_seconds: float = 0.0,
) -> SingleSearchResult:
    """约定 12.4 第 1、2、4 条核心单病搜索、停止判据、精确后验、分位数报法与四项审计（既接真实 12.2 求积，亦接给定数值序列测试）。"""
    t_start = time.perf_counter()
    cfg = _read_search_config(config)

    l1_table: dict[str, float] = {}
    for did, raw_l1 in coarse_l1.items():
        if isinstance(raw_l1, bool) or not isinstance(raw_l1, (int, float)):
            raise ValueError(f"{did}: 粗分 L1 须为实数，读到 {raw_l1!r}")
        val = float(raw_l1)
        if math.isnan(val) or val == math.inf:
            raise ValueError(f"{did}: 粗分 L1 只能是有限实数或 -inf，读到 {raw_l1!r}")
        l1_table[str(did)] = val

    catchall_set: set[str] = {str(x) for x in catchall_ids}
    if diseases is not None:
        for did, d_obj in diseases.items():
            if d_obj.catchall:
                catchall_set.add(did)
    if UNLISTED_DISEASE_ID in l1_table:
        catchall_set.add(UNLISTED_DISEASE_ID)

    # 约定 12.1 第 3 条（930 行）与 12.4 第 2 条（1032、1035 行）：全格失效（L1 = -inf）单病按名列出并计数。
    coarse_all_failed = tuple(sorted(did for did, v in l1_table.items() if not math.isfinite(v)))

    # 约定 12.4 第 1 条（1031 行）：H0 与 _unlisted_disease（若存在）组成必精算基础集合。
    # 第十九问认可：_unlisted_disease 先于其余按 L1 排序的单病必算并立即计入 S1 与 E_max（不放到停后补算，以免越过 single_max_refined
    # 或停后刷新 E_max）；因其非按 L1 降序抽出的候选流，不计入 12.4 第 2 条第二款「连续 single_stop_consecutive 个新精算单病」的连败计数。
    mandatory_unlisted = [did for did in sorted(l1_table) if did in catchall_set]

    # 第十九问认可：约定 12.4 第 2 条（1032 行）对 L1(d) > -inf 的候选单病按 L1 降序排列，若 L1 逐位相等则按 disease_id 字典序升序破平并计数。
    ranked_candidates = sorted(
        (did for did, v in l1_table.items() if did not in catchall_set and math.isfinite(v)),
        key=lambda did: (-l1_table[did], did),
    )
    coarse_l1_tie_break_count = sum(
        1
        for i in range(len(ranked_candidates) - 1)
        if l1_table[ranked_candidates[i]] == l1_table[ranked_candidates[i + 1]]
    )

    if isinstance(h0, s12_axis.NodeResult):
        h0_valid = bool(h0.valid) and math.isfinite(float(h0.ln_z_nl))
        h0_ev = float(h0.ln_z_nl) if h0_valid else -math.inf
        h0_traj = h0.trajectory
        h0_walks = int(h0.stats.get("sens_walks", 0)) + int(h0.stats.get("value_walks", 0))
        h0_fail_reason = str(h0.stats.get("failure_reason") or "H0_INVALID") if not h0_valid else None
    else:
        h0_valid = bool(h0.valid) and math.isfinite(float(h0.evidence))
        h0_ev = float(h0.evidence) if h0_valid else -math.inf
        h0_traj = h0.trajectory
        h0_walks = int(h0.walks)
        h0_fail_reason = str(h0.failure_reason or "H0_INVALID") if not h0_valid else None

    # 第十九问认可：若 H0 在 12.2 第 2 条返回 valid=False 或非有限证据，不吞错，将其在 Search.records 中标 failed 并列入 unassessed，
    # 不进 E_max 与后验分母，同时按 h0_failed_count 单独计数。
    h0_failed = not h0_valid
    h0_failed_count = 1 if h0_failed else 0
    e_max = h0_ev if h0_valid else -math.inf

    s1_list: list[str] = []
    s1_set: set[str] = set()
    single_results: dict[str, s12_single.SingleResult | SingleOutcome] = {}
    single_seconds: dict[str, float] = {}
    failed_boundary_list: list[str] = []
    consecutive_low = 0

    unlisted_refined_before_ranked_count = 0
    unlisted_excluded_from_consecutive_count = 0
    unlisted_coarse_all_failed_refined_count = 0
    failed_physical_boundary_in_s1_count = 0
    failed_physical_boundary_consecutive_reset_count = 0
    stop_check_with_finite_emax_count = 0
    stop_check_without_finite_emax_count = 0

    clauses: dict[str, ClauseStatus] = {c: ClauseStatus(clause=c) for c in CLAUSE_ORDER}
    first_met_order: list[str] = []

    def evaluate_clauses(step_idx: int, cur_did: str | None, last_ev: float | None) -> tuple[bool, bool, bool]:
        nonlocal stop_check_with_finite_emax_count, stop_check_without_finite_emax_count
        s1_n = len(s1_list)
        if math.isfinite(e_max):
            stop_check_with_finite_emax_count += 1
        else:
            stop_check_without_finite_emax_count += 1

        max_in = max((l1_table[d] for d in s1_list if math.isfinite(l1_table[d])), default=-math.inf)
        max_out = max((l1_table[d] for d in l1_table if d not in s1_set and math.isfinite(l1_table[d])), default=-math.inf)

        c1 = s1_n >= cfg.single_min_refined
        # 第十九问认可：约定 12.4 第 2 条第二款（1034 行）中的 E_max 取检查停法当刻已精算假设（含 H0、_unlisted_disease 与当前刚精算完单病）
        # 的最高有限证据（因 single_stop_evidence_gap_nats > 0 且 E_max 单调不减，任何刷新 E_max 的单病必不满足 < E_max - gap，
        # 故与逐拍更新 E_max 后累加连败计数严格等价；当尚无任何有限证据即 E_max = -inf 时判第二款未满足，绝不误停）。
        ev_thresh = (e_max - cfg.single_stop_evidence_gap_nats) if math.isfinite(e_max) else -math.inf
        c2 = math.isfinite(e_max) and (consecutive_low >= cfg.single_stop_consecutive)
        coarse_thresh = (max_in - cfg.single_stop_coarse_gap_nats) if math.isfinite(max_in) else -math.inf
        c3 = math.isfinite(max_in) and (max_out < coarse_thresh)

        n1 = {"s1_count": s1_n, "single_min_refined": cfg.single_min_refined}
        n2 = {
            "consecutive_low": consecutive_low,
            "single_stop_consecutive": cfg.single_stop_consecutive,
            "last_evidence": last_ev,
            "e_max": e_max,
            "evidence_gap_nats": cfg.single_stop_evidence_gap_nats,
            "evidence_threshold": ev_thresh,
        }
        n3 = {
            "max_l1_unrefined": max_out,
            "max_l1_refined": max_in,
            "coarse_gap_nats": cfg.single_stop_coarse_gap_nats,
            "coarse_threshold": coarse_thresh,
        }

        for cname, flag, nums in (
            (CLAUSE_MIN_REFINED, c1, n1),
            (CLAUSE_CONSECUTIVE_GAP, c2, n2),
            (CLAUSE_COARSE_GAP, c3, n3),
        ):
            cs = clauses[cname]
            cs.met_at_stop = flag
            cs.numbers_at_stop = nums
            if flag and cs.first_met_step is None and step_idx > 0:
                cs.first_met_step = step_idx
                cs.first_met_disease = cur_did
                cs.first_met_numbers = dict(nums)
                first_met_order.append(cname)
        return c1, c2, c3

    stopped_by: str | None = None
    stopped_at_step = 0
    stopped_at_disease: str | None = None

    for u_id in mandatory_unlisted:
        t0_u = time.perf_counter()
        sr_u = eval_single(u_id)
        single_seconds[u_id] = time.perf_counter() - t0_u
        single_results[u_id] = sr_u
        s1_list.append(u_id)
        s1_set.add(u_id)
        unlisted_refined_before_ranked_count += 1
        unlisted_excluded_from_consecutive_count += 1
        if not math.isfinite(l1_table[u_id]):
            unlisted_coarse_all_failed_refined_count += 1

        u_failed = bool(sr_u.failed_physical_boundary) or not math.isfinite(float(sr_u.evidence))
        if u_failed:
            failed_boundary_list.append(u_id)
            failed_physical_boundary_in_s1_count += 1
            last_ev_u = -math.inf
        else:
            last_ev_u = float(sr_u.evidence)
            if last_ev_u > e_max:
                e_max = last_ev_u

        evaluate_clauses(len(s1_list), u_id, last_ev_u)
        if not ranked_candidates:
            stopped_by = STOP_CANDIDATES_EXHAUSTED
            stopped_at_step = len(s1_list)
            stopped_at_disease = u_id
            break
        if len(s1_list) >= cfg.single_max_refined:
            stopped_by = STOP_MAX_REFINED
            stopped_at_step = len(s1_list)
            stopped_at_disease = u_id
            break

    if stopped_by is None:
        if not ranked_candidates:
            evaluate_clauses(0, None, None)
            stopped_by = STOP_CANDIDATES_EXHAUSTED
            stopped_at_step = len(s1_list)
            stopped_at_disease = None
        else:
            for idx_cand, did in enumerate(ranked_candidates):
                t0_d = time.perf_counter()
                sr_d = eval_single(did)
                single_seconds[did] = time.perf_counter() - t0_d
                single_results[did] = sr_d
                s1_list.append(did)
                s1_set.add(did)

                d_failed = bool(sr_d.failed_physical_boundary) or not math.isfinite(float(sr_d.evidence))
                if d_failed:
                    # 第十九问认可：单病求积返回 failed_physical_boundary 时，该病已完成 12.2 单病求积，计入已精算集合 S1 的个数
                    # （从剩余未精算集合 d not in S1 移除并计入 single_max_refined 预算），但按约定 12.2 第 3/5 条与 12.4 第 4 条
                    # 不进 H_exact、不进 E_max、不进后验分母；因其证据未知而非证实低证据，不计为连败项并将 consecutive_low 重置为 0。
                    failed_boundary_list.append(did)
                    failed_physical_boundary_in_s1_count += 1
                    failed_physical_boundary_consecutive_reset_count += 1
                    consecutive_low = 0
                    last_ev_d = -math.inf
                else:
                    last_ev_d = float(sr_d.evidence)
                    if last_ev_d > e_max:
                        e_max = last_ev_d
                    if math.isfinite(e_max) and (last_ev_d < e_max - cfg.single_stop_evidence_gap_nats):
                        consecutive_low += 1
                    else:
                        consecutive_low = 0

                c1, c2, c3 = evaluate_clauses(len(s1_list), did, last_ev_d)
                if c1 and c2 and c3:
                    stopped_by = STOP_THREE_CRITERIA
                    stopped_at_step = len(s1_list)
                    stopped_at_disease = did
                    break
                if len(s1_list) >= cfg.single_max_refined:
                    stopped_by = STOP_MAX_REFINED
                    stopped_at_step = len(s1_list)
                    stopped_at_disease = did
                    break
                if idx_cand == len(ranked_candidates) - 1:
                    stopped_by = STOP_CANDIDATES_EXHAUSTED
                    stopped_at_step = len(s1_list)
                    stopped_at_disease = did
                    break

    assert stopped_by is not None
    stop_text = _format_stop_text(stopped_by, stopped_at_step, stopped_at_disease, first_met_order, clauses, cfg)
    stop_detail = SingleStopDetail(
        stopped_by=stopped_by,
        stopped_at_step=stopped_at_step,
        stopped_at_disease=stopped_at_disease,
        first_met_order=tuple(first_met_order),
        clauses=clauses,
        stop_text=stop_text,
    )

    unrefined_valid = tuple(did for did in ranked_candidates if did not in s1_set)
    failed_boundary_tuple = tuple(failed_boundary_list)
    failed_boundary_set = set(failed_boundary_tuple)

    # 约定 12.4 第 4 条（1040 行）：构造 hypotheses.Search（仅 H_exact 标 level="full" 进入后验分母；未精算有效粗分标 level="approx"；
    # 失败项标 level="failed" 列入 unassessed）。
    records: dict[hypotheses.Key, hypotheses.Record] = {}
    order_keys: list[hypotheses.Key] = [()]
    total_walks = h0_walks

    if h0_valid:
        records[()] = hypotheses.Record(
            key=(),
            catchall=False,
            log_mass=0.0,
            level="full",
            log_evidence=h0_ev,
            walks={"12.2 主轴边际化": h0_walks},
            seconds={"12.2 主轴边际化": float(h0_seconds)},
            why=["12.2 第 2 条 H0 精确边际化"],
        )
    else:
        records[()] = hypotheses.Record(
            key=(),
            catchall=False,
            log_mass=0.0,
            level="failed",
            log_evidence=None,
            walks={"12.2 主轴边际化": h0_walks},
            seconds={"12.2 主轴边际化": float(h0_seconds)},
            why=[f"12.2 第 2 条 H0 边际化未出有限证据：{h0_fail_reason}"],
        )

    for did in s1_list:
        key_d: hypotheses.Key = (did,)
        order_keys.append(key_d)
        sr = single_results[did]
        w_d = _extract_outcome_walks(sr)
        total_walks += w_d
        l1_val = l1_table[did]
        approx_val = l1_val if math.isfinite(l1_val) else None
        is_catch = did in catchall_set
        if did in failed_boundary_set:
            records[key_d] = hypotheses.Record(
                key=key_d,
                catchall=is_catch,
                log_mass=0.0,
                level="failed",
                approx=approx_val,
                approx_how="12.1 粗求积",
                log_evidence=None,
                walks={"12.2 单病求积": w_d},
                seconds={"12.2 单病求积": single_seconds.get(did, 0.0)},
                why=["12.2 第 3 条单病求积 failed_physical_boundary（不进 E_max 与后验分母）"],
            )
        else:
            records[key_d] = hypotheses.Record(
                key=key_d,
                catchall=is_catch,
                log_mass=0.0,
                level="full",
                approx=approx_val,
                approx_how="12.1 粗求积",
                log_evidence=float(sr.evidence),
                walks={"12.2 单病求积": w_d},
                seconds={"12.2 单病求积": single_seconds.get(did, 0.0)},
                why=["12.2 第 3 条单病分级分区求积完成"],
            )

    for did in unrefined_valid:
        key_d = (did,)
        records[key_d] = hypotheses.Record(
            key=key_d,
            catchall=(did in catchall_set),
            log_mass=0.0,
            level="approx",
            approx=l1_table[did],
            approx_how="12.1 粗求积",
            log_evidence=None,
            why=["12.4 第 2 条单病停法触发前未轮到精算（粗分不进后验分母）"],
        )

    for did in coarse_all_failed:
        if did in s1_set:
            continue
        key_d = (did,)
        records[key_d] = hypotheses.Record(
            key=key_d,
            catchall=(did in catchall_set),
            log_mass=0.0,
            level="failed",
            approx=None,
            approx_how="12.1 粗求积",
            log_evidence=None,
            why=["12.1 第 3 条一级粗求积全格失效（L1 = -inf，不进单病精算排序）"],
        )

    unassessed_keys = [k for k, r in records.items() if r.level == "failed"]
    search_obj = hypotheses.Search(
        records=records,
        order=order_keys,
        omitted=0.0,
        unassessed=unassessed_keys,
        stop=stop_text,
        log_sat=None,
        offset=None,
        tol=0.0,
        walks=total_walks,
        seconds=time.perf_counter() - t_start + float(h0_seconds),
        late=[],
    )

    post = posterior.posterior(search_obj)
    by_dis = posterior.by_disease(post)

    # 约定 12.4 第 4 条（1041–1043 行）：每个已精算且出有限证据的含病假设报告起病滞后与强度分位数及代表节点（H0 不报）。
    onset_and_intensity: dict[hypotheses.Key, tuple[InstanceEstimate, ...]] = {}
    if diseases is not None:
        for did in s1_list:
            if did in failed_boundary_set or did not in diseases:
                continue
            sr_item = single_results[did]
            if isinstance(sr_item, s12_single.SingleResult):
                onset_and_intensity[(did,)] = (report_single_onset_intensity(diseases[did], sr_item),)

    # 约定 12.4 第 4 条（1044 行）：选最优精算假设 H* 并构建四项审计报告。
    exact_ev = search_obj.full()
    audit_best_hypothesis_tie_count = 0
    audit_no_exact_hypothesis_count = 0
    audit_empty_findings_count = 0
    audit_h_star_neg_res_count = 0

    if exact_ev:
        best_ev_val = max(exact_ev.values())
        tied_best = sorted(k for k, v in exact_ev.items() if v == best_ev_val)
        # 第十九问认可：最优精算假设 H* 若最高精确对数证据逐位并列，按假设键 Key 升序（() 先于 (did,)，同 Posterior.ranked()）破平并计数。
        if len(tied_best) >= 2:
            audit_best_hypothesis_tie_count = 1
        best_key: hypotheses.Key | None = tied_best[0]
    else:
        best_key = None
        audit_no_exact_hypothesis_count = 1

    max_ref_l1 = max((l1_table[d] for d in s1_list if math.isfinite(l1_table[d])), default=-math.inf)
    max_unref_l1 = max((l1_table[d] for d in l1_table if d not in s1_set and math.isfinite(l1_table[d])), default=-math.inf)
    if math.isfinite(max_ref_l1):
        unref_minus_ref: float | None = max_unref_l1 - max_ref_l1
        ref_minus_unref: float | None = max_ref_l1 - max_unref_l1
    else:
        unref_minus_ref = None
        ref_minus_unref = None

    max_res_nats: float | None = None
    high_res_items: list[dict[str, Any]] = []
    if findings is not None:
        if len(findings.items) == 0:
            audit_empty_findings_count = 1
        elif best_key is not None:
            rep_traj = h0_traj if best_key == () else _extract_rep_trajectory(single_results[best_key[0]])
            if rep_traj is not None:
                r_star = s12_layer1.residuals(findings, rep_traj)
                audit_h_star_neg_res_count = int(sum(1 for rv in r_star.tolist() if float(rv) < 0.0))
                max_res_nats = float(np.max(r_star))
                for m_idx, ((obs_m, ts_m, _), rv) in enumerate(zip(findings.items, r_star.tolist())):
                    rf = float(rv)
                    if rf > cfg.audit_high_residual_nats:
                        # 临时读法：约定 12.4 第 4 条审计 (3)（1059 行）规定高残差清单报「所见 id、时刻与残差数」；
                        # 时刻不明所见无单一状态时刻，此处及 to_dict 中 t_h 记 JSON null（None）。
                        high_res_items.append({
                            "observation_id": obs_m.id,
                            "t_h": None if ts_m is None else float(ts_m),
                            "residual_nats": rf,
                        })

    exact_single_count = sum(1 for d in s1_list if d not in failed_boundary_set)
    audit = AuditReport(
        single_refined_count=len(s1_list),
        single_exact_finite_count=exact_single_count,
        single_failed_physical_boundary_count=len(failed_boundary_tuple),
        dual_refined_count=0,
        single_stop_detail=stop_detail,
        dual_stop_reason=DUAL_NOT_BUILT,
        single_max_refined_coarse=max_ref_l1,
        single_max_unrefined_coarse=max_unref_l1,
        single_unrefined_minus_refined=unref_minus_ref,
        single_refined_minus_unrefined=ref_minus_unref,
        single_unrefined_valid_count=len(unrefined_valid),
        single_coarse_all_failed=coarse_all_failed,
        best_key=best_key,
        audit_high_residual_nats=cfg.audit_high_residual_nats,
        max_residual_nats=max_res_nats,
        high_residuals=tuple(high_res_items),
        dual_pairs=(),
        dual_status=DUAL_NOT_BUILT,
    )

    pos_obs_nonpos_total = (
        int(h0.stats.get("pos_obs_nonpositive_log_reading_count", 0)) if isinstance(h0, s12_axis.NodeResult) else 0
    ) + sum(
        int(sr.counts.get("pos_obs_nonpositive_log_reading_count", 0))
        for sr in single_results.values()
        if isinstance(sr, s12_single.SingleResult)
    )

    counts = {
        "h0_failed_count": h0_failed_count,
        "single_candidates_total": len(l1_table),
        "single_coarse_all_failed_count": len(coarse_all_failed),
        "single_refined_count": len(s1_list),
        "single_exact_finite_count": exact_single_count,
        "failed_physical_boundary_count": len(failed_boundary_tuple),
        "failed_physical_boundary_in_s1_count": failed_physical_boundary_in_s1_count,
        "failed_physical_boundary_consecutive_reset_count": failed_physical_boundary_consecutive_reset_count,
        "single_unrefined_valid_count": len(unrefined_valid),
        "exact_hypotheses_count": len(exact_ev),
        "unassessed_hypotheses_count": len(unassessed_keys),
        "unlisted_refined_before_ranked_count": unlisted_refined_before_ranked_count,
        "unlisted_excluded_from_consecutive_count": unlisted_excluded_from_consecutive_count,
        "unlisted_coarse_all_failed_refined_count": unlisted_coarse_all_failed_refined_count,
        "coarse_l1_tie_break_count": coarse_l1_tie_break_count,
        "stop_check_with_finite_emax_count": stop_check_with_finite_emax_count,
        "stop_check_without_finite_emax_count": stop_check_without_finite_emax_count,
        "audit_best_hypothesis_tie_count": audit_best_hypothesis_tie_count,
        "audit_no_exact_hypothesis_count": audit_no_exact_hypothesis_count,
        "audit_empty_findings_count": audit_empty_findings_count,
        "audit_h_star_negative_residual_count": audit_h_star_neg_res_count,
        "audit_high_residual_count": len(high_res_items),
        "pos_obs_nonpositive_log_reading_count": pos_obs_nonpos_total,
        "ode_walks_12_2_total": total_walks,
    }

    return SingleSearchResult(
        search=search_obj,
        posterior=post,
        by_disease=by_dis,
        h0=h0,
        h0_evidence=h0_ev,
        h0_failed=h0_failed,
        coarse_l1=l1_table,
        s1_order=tuple(s1_list),
        single_results=single_results,
        e_max=e_max,
        best_key=best_key,
        coarse_all_failed=coarse_all_failed,
        failed_physical_boundary=failed_boundary_tuple,
        unrefined_valid=unrefined_valid,
        stop_detail=stop_detail,
        onset_and_intensity=onset_and_intensity,
        audit=audit,
        counts=counts,
        h0_seconds=float(h0_seconds),
        single_seconds=dict(single_seconds),
    )


def search_singles(
    dm: D.DiseaseModel,
    base: s12_base.PreBase,
    sweep_res: s12_sweep.SweepResult,
    readings: laplace_glue.Findings | Sequence[tuple[Any, float, Any, str | None]],
    config: model_config.Config,
) -> SingleSearchResult:
    """约定 12.4 第 1、2、4 条在真实模型病例上的完整执行入口：
    先按 12.2 第 2 条算 H0，再按 12.4 次序与停法逐个调用 12.2 第 3 条 evaluate_single，输出精确集后验、滞后/强度分位数与四项审计。"""
    _read_search_config(config)
    findings = (
        readings
        if isinstance(readings, laplace_glue.Findings)
        else s12_axis.make_findings(base, readings, config=config)
    )

    t0_h0 = time.perf_counter()
    h0_res = s12_axis.marginalize_h0(base, dm, config, findings)
    h0_sec = time.perf_counter() - t0_h0

    coarse_l1 = {did: float(ds.l1) for did, ds in sweep_res.diseases.items()}
    catchall_ids = {did for did, d_obj in dm.diseases.items() if d_obj.catchall or did == UNLISTED_DISEASE_ID}

    def _eval_one(did: str) -> s12_single.SingleResult:
        return s12_single.evaluate_single(
            dm,
            base,
            sweep_res.diseases[did],
            findings,
            sweep_res.m_coarse,
            config,
        )

    return run_single_search(
        h0=h0_res,
        coarse_l1=coarse_l1,
        eval_single=_eval_one,
        config=config,
        catchall_ids=catchall_ids,
        diseases=dm.diseases,
        findings=findings,
        h0_seconds=h0_sec,
    )
