"""VeSMed V7 通用两阶段倒推诊断引擎（面向 2,000–20,000 病的粗筛 + 细算 + 开放世界拒答 + 计时埋点）。

对齐 v7/SPEC.md 第 6 节与第九节第 4 条：
1. 彻底移除按 6 条通道写死的门槛，全部候选由「正着跑状态线与读数块 -> 混合观测似然 -> 排序」涌现；
2. 两阶段粗筛-细算：
   - 阶段 1（CoarseScreener）：为每张病块构建 3 时间窗（0–24h, 24–96h, 96–336h）稀疏生理指纹倒排索引，
     在线单次向量化检索对 2,000–20,000 病在数毫秒内筛出 Top-K；
   - 阶段 2（Fine Forward + Bounded Mixture Likelihood）：仅对 Top-K 候选展开 (onset_h × severity × host_z) 网格
     跑完整状态线递推，用 (μ, p) 混合观测似然加有界宽尾打分，并与开放世界零模型 __unknown__ 归一化比较；
3. 内置粗筛漏真率量化函数 `measure_coarse_miss_rate`，以及分阶段耗时埋点 `timing_ms`（粗筛/细算前向/似然/总计）。
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from v6.schema import V6Patient
from vocab.vocab import Item, Vocab

from .engine_blocks import (
    DEFAULT_DT_H,
    DiseaseBlock,
    TreatmentEvent,
    V7System,
)
from .engine_forward import CompiledMechanismBank, ForwardOutput, forward_simulate

EPS_OUTLIER: float = 0.05
PRIOR_UNKNOWN_MASS: float = 0.20
LOG2PI: float = math.log(2.0 * math.pi)
COARSE_WINDOWS_H: tuple[tuple[float, float], ...] = (
    (0.0, 24.0),
    (24.0, 96.0),
    (96.0, 336.0),
)


def _logsumexp(arr: np.ndarray) -> float:
    m = float(np.max(arr))
    return m + math.log(float(np.sum(np.exp(arr - m))))


def _item_sigma(it: Item) -> float:
    if it.healthy_range is None:
        return 0.5 if it.log_scale else 1.0
    return max(float(it.healthy_sigma()), 0.15 if it.log_scale else 1e-4)


def extract_patient_static_features(patient: V6Patient, n_in: int = 7, host_z: float = 0.0) -> np.ndarray:
    """将患者人口学与基础慢病标志编码为长度 <= 8 的基础特征向量（不含临床规则分支）。"""
    vec = np.zeros(n_in, dtype=np.float64)
    age = float(patient.age_years) if patient.age_years is not None else 45.0
    vec[0] = np.clip((age - 45.0) / 40.0, -1.5, 2.0)
    # 慢病保留槽位（从现有宿主修饰器线性映射到 [0, 1]；新病例可由独立编码器直传）
    if n_in > 2:
        vec[2] = float(np.clip(1.0 - patient.modifiers.liver_capacity, 0.0, 1.0))
    if n_in > 3:
        vec[3] = float(np.clip(1.0 - patient.modifiers.renal_capacity, 0.0, 1.0))
    if n_in >= 1:
        vec[-1] = float(host_z)
    return vec


def map_v6_actions_to_v7_treatments(patient: V6Patient) -> tuple[TreatmentEvent, ...]:
    """将病例中的动作统一转换为 V7 的带时刻脉冲/阶跃 TreatmentEvent（零病名特判）。"""
    out: list[TreatmentEvent] = []
    for act in patient.actions:
        aid = act.action_id
        if aid in (
            "start_antibiotics",
            "start_betalactam_antibiotics",
            "start_atypical_coverage",
            "start_antivirals",
            "stop_suspected_drug",
        ):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=0))
        elif aid in (
            "ercp_biliary_drainage",
            "cholecystectomy_or_gallbladder_drainage",
            "source_control_drainage",
            "urinary_obstruction_relief",
            "valve_surgery",
        ):
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="etio", channel_idx=1))
            if aid == "ercp_biliary_drainage":
                out.append(TreatmentEvent(aid + "_pulse", act.t_h, None, waveform="pulse", dose_scale=1.0, target="readout", channel_idx=1, pulse_duration_h=36.0))
        elif aid == "start_corticosteroids":
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=0))
            out.append(TreatmentEvent(aid + "_readout", act.t_h, None, waveform="step", dose_scale=1.0, target="readout", channel_idx=0))
        else:
            out.append(TreatmentEvent(aid, act.t_h, None, waveform="step", dose_scale=1.0, target="phys", channel_idx=1))
    return tuple(out)


# ---------------------------------------------------------------------------
# 1. 阶段 1 粗筛：面向 2,000–20,000 病的 3 时间窗稀疏生理指纹倒排索引
# ---------------------------------------------------------------------------


@dataclass
class CoarseScreener:
    """稀疏倒排指纹粗筛器：对 N=2,000..20,000 病在线毫秒级筛出 Top-K。"""

    disease_ids: tuple[str, ...]
    # 连续项倒排索引：item_id -> (disease_idx: int32(E,), win_idx: int8(E,), z_shift_norm: float32(E,))
    cont_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]
    # 二值项倒排索引：item_id -> (disease_idx: int32(E,), win_idx: int8(E,), p_act: float32(E,))
    bin_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]
    n_windows: int = 3
    build_ms: float = 0.0

    @staticmethod
    def build(
        system: V7System,
        vocab: Vocab,
        *,
        fast_sparse_approx: bool | None = None,
        max_items_per_disease_window: int = 20,
    ) -> "CoarseScreener":
        """构建全部病块的 3 时间窗稀疏生理指纹。
        - 对中小规模（<= 200 病，或显式 fast_sparse_approx=False）：对每张病块跑一次真实单格点前向；
        - 对大规模（> 200 病，如 2,000 / 20,000 病）：基于每张病块 write_drive_slots 触及的局部机制与读数子图
          快速提取稀疏指纹（保持与真块相同的非零密度与结构），秒级完成建索引。
        """
        t0 = time.perf_counter()
        dids = tuple(sorted(system.disease_blocks.keys()))
        n_dis = len(dids)
        use_fast = (n_dis > 200) if fast_sparse_approx is None else fast_sparse_approx

        cont_lists: dict[str, list[tuple[int, int, float]]] = {}
        bin_lists: dict[str, list[tuple[int, int, float]]] = {}

        if not use_fast:
            compiled = CompiledMechanismBank.compile(system.mechanism_block.subblocks, system.manual.dt_h)
            t_h = np.arange(0.0, 336.0 + 1e-6, system.manual.dt_h, dtype=np.float64)
            pat_feat = np.zeros((1, system.patient_block.s0_net.n_in), dtype=np.float64)
            onset_arr = np.zeros(1, dtype=np.float64)
            sev_arr = np.ones(1, dtype=np.float64)
            win_masks = [(t_h >= w0) & (t_h <= w1) for w0, w1 in COARSE_WINDOWS_H]

            for d_idx, did in enumerate(dids):
                db = system.disease_blocks[did]
                fw = forward_simulate(
                    manual=system.manual,
                    patient_block=system.patient_block,
                    mechanism_block=system.mechanism_block,
                    readout_block=system.readout_block,
                    diseases=(db,),
                    vocab=vocab,
                    t_h=t_h,
                    patient_features=pat_feat,
                    onset_h_per_disease=(onset_arr,),
                    severity_per_disease=(sev_arr,),
                    use_batched_mech=True,
                    compiled_mech=compiled,
                )
                for w_i, w_mask in enumerate(win_masks):
                    if not np.any(w_mask):
                        continue
                    cont_cands: list[tuple[float, str, float]] = []
                    for iid, exp_arr in fw.readout_expected.items():
                        it = vocab.items[iid]
                        sig = _item_sigma(it)
                        base_z = it.transform(float(fw.personal_baselines[iid][0]))
                        vals = exp_arr[0, w_mask]
                        z_vals = np.log(np.maximum(vals + it.log_offset, 1e-9)) if it.log_scale else vals
                        delta_norm = float(np.mean(z_vals - base_z) / sig)
                        if abs(delta_norm) >= 0.05:
                            cont_cands.append((abs(delta_norm), iid, delta_norm))
                    cont_cands.sort(key=lambda x: -x[0])
                    for _mag, iid, dn in cont_cands[:max_items_per_disease_window]:
                        cont_lists.setdefault(iid, []).append((d_idx, w_i, dn))

                    for iid, p_arr in fw.readout_p.items():
                        it = vocab.items[iid]
                        if it.kind != "binary":
                            continue
                        p_win = float(np.max(p_arr[0, w_mask]))
                        p0 = float(it.healthy_prevalence or 0.01)
                        if p_win > p0 + 0.05:
                            bin_lists.setdefault(iid, []).append((d_idx, w_i, p_win))
        else:
            # 大规模快速局部子图建索引：预建 slot -> readout_heads 映射，每张病块只求值自身触及的读数头与局部头
            slot_to_heads: dict[int, list[str]] = {}
            for iid, rh in system.readout_block.heads.items():
                for sl in rh.read_slots:
                    slot_to_heads.setdefault(sl, []).append(iid)

            # 3 个时间窗代表 tau_log 与中度病灶状态
            win_tau = (math.log1p(12.0 / 24.0), math.log1p(60.0 / 24.0), math.log1p(180.0 / 24.0))
            h_zero = np.zeros((3, system.manual.h_dim), dtype=np.float64)

            for d_idx, did in enumerate(dids):
                db = system.disease_blocks[did]
                # 一次前向求病块在 3 窗口的代表推力 Δu (3, len(write_drive_slots))
                x_d = np.zeros((3, db.core_net.n_in), dtype=np.float64)
                x_d[:, 0] = (0.6, 1.0, 0.7)
                x_d[:, 1] = (0.2, 0.6, 0.8)
                x_d[:, 2] = 1.0  # severity = 1.0
                x_d[:, 3] = win_tau
                out_d = db.core_net.forward(x_d, h_zero)
                du_w = np.clip(out_d[:, 2:], 0.0, 4.0)  # (3, W)
                slot_val = {sl: du_w[:, j] for j, sl in enumerate(db.write_drive_slots)}

                touched_heads: set[str] = set()
                for sl in db.write_drive_slots:
                    touched_heads.update(slot_to_heads.get(sl, ()))

                for iid in touched_heads:
                    rh = system.readout_block.heads[iid]
                    it = vocab.items[iid]
                    x_r = np.zeros((3, rh.net.n_in), dtype=np.float64)
                    for j, sl in enumerate(rh.read_slots):
                        if sl in slot_val:
                            x_r[:, j] = slot_val[sl]
                    out_r = rh.net.forward(x_r, h_zero)
                    if it.kind == "continuous":
                        sig = _item_sigma(it)
                        for w_i in range(3):
                            dn = float(out_r[w_i, 0] / sig)
                            if abs(dn) >= 0.05:
                                cont_lists.setdefault(iid, []).append((d_idx, w_i, dn))
                    else:
                        p0 = float(it.healthy_prevalence or 0.01)
                        for w_i in range(3):
                            pv = float(1.0 / (1.0 + math.exp(-float(np.clip(out_r[w_i, 0], -20.0, 20.0)))))
                            if pv > p0 + 0.05:
                                bin_lists.setdefault(iid, []).append((d_idx, w_i, pv))

                for fiid, fh in db.focal_heads.items():
                    if fh.kind == "binary":
                        x_f = x_d[:, :4]
                        out_f = fh.net.forward(x_f, h_zero)[:, 0]
                        for w_i in range(3):
                            pv = float(1.0 / (1.0 + math.exp(-float(np.clip(out_f[w_i], -20.0, 20.0)))))
                            if pv > 0.10:
                                bin_lists.setdefault(fiid, []).append((d_idx, w_i, pv))

        cont_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        for iid, triples in cont_lists.items():
            cont_index[iid] = (
                np.asarray([t[0] for t in triples], dtype=np.int32),
                np.asarray([t[1] for t in triples], dtype=np.int8),
                np.asarray([t[2] for t in triples], dtype=np.float32),
            )
        bin_index: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        for iid, triples in bin_lists.items():
            bin_index[iid] = (
                np.asarray([t[0] for t in triples], dtype=np.int32),
                np.asarray([t[1] for t in triples], dtype=np.int8),
                np.asarray([t[2] for t in triples], dtype=np.float32),
            )

        return CoarseScreener(
            disease_ids=dids,
            cont_index=cont_index,
            bin_index=bin_index,
            n_windows=len(COARSE_WINDOWS_H),
            build_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    def screen(
        self,
        patient: V6Patient,
        vocab: Vocab,
        *,
        top_k: int = 32,
        return_all_scores: bool = False,
    ) -> tuple[tuple[str, ...], np.ndarray | None, float]:
        """对全部 N 个候选病执行稀疏倒排粗筛，返回 (top_k_disease_ids, all_scores_or_None, coarse_ms)。"""
        t0 = time.perf_counter()
        n_dis = len(self.disease_ids)
        if n_dis == 0:
            return (), np.zeros(0, dtype=np.float32) if return_all_scores else None, 0.0

        scores = np.zeros((n_dis, self.n_windows), dtype=np.float32)

        # 按词表项汇总患者已观测异常（连续项取标准化偏移均值，二值项取最大激活值）
        cont_obs: dict[str, list[float]] = {}
        bin_obs: dict[str, float] = {}
        for obs in patient.observations:
            if obs.value is None or obs.censor_rule is not None:
                continue
            it = vocab.items.get(obs.item_id)
            if it is None:
                continue
            val = float(obs.value)
            if not math.isfinite(val):
                continue
            if it.kind == "continuous":
                sig = _item_sigma(it)
                z_dev = (it.transform(val) - it.healthy_mid_log()) / sig
                cont_obs.setdefault(obs.item_id, []).append(float(np.clip(z_dev, -8.0, 8.0)))
            elif it.kind == "binary":
                bval = 1.0 if val >= 0.5 else 0.0
                prev = bin_obs.get(obs.item_id)
                bin_obs[obs.item_id] = max(prev, bval) if prev is not None else bval

        # 稀疏倒排向量累加（每条已观测项只碰该项的非零病块）
        for iid, devs in cont_obs.items():
            entry = self.cont_index.get(iid)
            if entry is None:
                continue
            obs_dev = float(np.mean(devs))
            if abs(obs_dev) < 0.25:
                continue
            d_idx, w_idx, fp_dev = entry
            # 同向加分（幅度相近加分更高），反向轻度有界折减
            sim = np.clip(obs_dev * fp_dev, -2.0, 6.0) - 0.15 * np.minimum(np.abs(obs_dev - fp_dev), 6.0)
            np.add.at(scores, (d_idx, w_idx), sim.astype(np.float32))

        for iid, bval in bin_obs.items():
            entry = self.bin_index.get(iid)
            if entry is None:
                continue
            d_idx, w_idx, p_act = entry
            if bval >= 0.5:
                contrib = np.log(np.clip(p_act / 0.05, 0.2, 20.0)).astype(np.float32)
            else:
                contrib = np.log(np.clip(1.0 - p_act, 0.15, 1.0)).astype(np.float32)
            np.add.at(scores, (d_idx, w_idx), contrib)

        best_per_dis = np.max(scores, axis=1)  # (N,)
        k_eff = min(max(1, top_k), n_dis)
        if k_eff < n_dis:
            part_idx = np.argpartition(-best_per_dis, k_eff - 1)[:k_eff]
            order = part_idx[np.argsort(-best_per_dis[part_idx], kind="stable")]
        else:
            order = np.argsort(-best_per_dis, kind="stable")

        top_ids = tuple(self.disease_ids[int(i)] for i in order)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return top_ids, (best_per_dis if return_all_scores else None), round(elapsed_ms, 3)


def measure_coarse_miss_rate(
    screener: CoarseScreener,
    cases_with_truth: Sequence[tuple[V6Patient, str]],
    vocab: Vocab,
    k_values: Sequence[int] = (16, 32, 64),
) -> dict[str, Any]:
    """按 v7/SPEC.md 第 6.2 节公式量化粗筛漏真率 MissRate(K) 与真病粗筛排名。"""
    id_to_idx = {did: i for i, did in enumerate(screener.disease_ids)}
    ranks: list[int] = []
    per_case: list[dict[str, Any]] = []
    for pat, true_did in cases_with_truth:
        if true_did not in id_to_idx:
            continue
        _top, scores, ms = screener.screen(pat, vocab, top_k=len(screener.disease_ids), return_all_scores=True)
        assert scores is not None
        t_idx = id_to_idx[true_did]
        t_score = float(scores[t_idx])
        rank_1based = int(np.sum(scores > t_score)) + 1
        ranks.append(rank_1based)
        per_case.append({
            "case_id": pat.case_id,
            "true_disease_id": true_did,
            "coarse_rank": rank_1based,
            "coarse_score": round(t_score, 4),
            "coarse_ms": ms,
        })

    n_eval = len(ranks)
    miss_rates = {
        f"miss_rate_top_{k}": (sum(1 for r in ranks if r > k) / n_eval) if n_eval > 0 else None
        for k in k_values
    }
    return {
        "n_cases_evaluated": n_eval,
        "median_coarse_rank": float(np.median(ranks)) if ranks else None,
        "max_coarse_rank": int(max(ranks)) if ranks else None,
        "miss_rates": miss_rates,
        "per_case": per_case,
    }


# ---------------------------------------------------------------------------
# 2. 阶段 2 细算：通用候选前向 + 有界混合似然 + 开放世界拒答 + 计时埋点
# ---------------------------------------------------------------------------


@dataclass
class V7InferenceResult:
    case_id: str
    verdict: str                                 # "identified" | "split" | "expand_list"
    top_disease: str
    top_disease_prob: float
    p_unknown: float
    log_bf_top_vs_unknown: float
    coarse_candidates: tuple[str, ...]
    posterior: dict[str, float]                  # 包含 "__unknown__"
    log_marginal_liks: dict[str, float]
    log_lik_unknown: float
    timing_ms: dict[str, float]                  # {"coarse_ms", "fine_forward_ms", "likelihood_ms", "unknown_ms", "total_ms"}
    predicted_future_labs: dict[tuple[str, float], float] = field(default_factory=dict)


def _score_forward_against_observations(
    fw: ForwardOutput,
    patient: V6Patient,
    vocab: Vocab,
) -> np.ndarray:
    """给定前向轨迹输出 fw (G 格点)，计算每个格点的有界混合对数似然 log_lik (G,)。"""
    g_len = fw.state_history.shape[0]
    t_h = fw.t_h
    total_ll = np.zeros(g_len, dtype=np.float64)

    for obs in patient.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None:
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        t_idx = int(np.argmin(np.abs(t_h - obs.t_h)))

        if it.kind == "continuous":
            if obs.item_id not in fw.readout_mu:
                continue
            y_z = it.transform(val)
            mu_orig = fw.readout_mu[obs.item_id][:, t_idx]            # (G,)
            p_aff = fw.readout_p[obs.item_id][:, t_idx]               # (G,)
            base_orig = fw.personal_baselines[obs.item_id]            # (G,)

            mu_z = np.log(np.maximum(mu_orig + it.log_offset, 1e-9)) if it.log_scale else mu_orig
            base_z = np.log(np.maximum(base_orig + it.log_offset, 1e-9)) if it.log_scale else base_orig

            sig_base = _item_sigma(it)
            sig_aff = 1.6 * sig_base
            sig_out = 6.0 * sig_base

            lp_aff = -0.5 * (LOG2PI + 2.0 * math.log(sig_aff) + ((y_z - mu_z) / sig_aff) ** 2)
            lp_base = -0.5 * (LOG2PI + 2.0 * math.log(sig_base) + ((y_z - base_z) / sig_base) ** 2)
            lp_out = -0.5 * (LOG2PI + 2.0 * math.log(sig_out) + ((y_z - base_z) / sig_out) ** 2)

            # 稳定混合对数似然：(1-eps)[p*N_aff + (1-p)*N_base] + eps*N_out
            a1 = math.log(1.0 - EPS_OUTLIER) + np.log(np.clip(p_aff, 1e-6, 1.0)) + lp_aff
            a2 = math.log(1.0 - EPS_OUTLIER) + np.log(np.clip(1.0 - p_aff, 1e-6, 1.0)) + lp_base
            a3 = math.log(EPS_OUTLIER) + lp_out
            m = np.maximum(np.maximum(a1, a2), a3)
            total_ll += m + np.log(np.exp(a1 - m) + np.exp(a2 - m) + np.exp(a3 - m))

        elif it.kind == "binary":
            p_arr = fw.readout_p.get(obs.item_id)
            if p_arr is None:
                p_cur = np.full(g_len, min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50), dtype=np.float64)
            else:
                p_cur = p_arr[:, t_idx]
            y_bin = 1.0 if val >= 0.5 else 0.0
            prob_core = y_bin * p_cur + (1.0 - y_bin) * (1.0 - p_cur)
            prob_mix = (1.0 - EPS_OUTLIER) * np.clip(prob_core, 1e-6, 1.0) + 0.5 * EPS_OUTLIER
            total_ll += np.log(prob_mix)

    return total_ll


def _score_open_world_unknown(
    patient: V6Patient,
    vocab: Vocab,
    explicit_baseline_labs: Mapping[str, float] | None = None,
) -> float:
    """开放世界零模型 __unknown__ 的对称有界宽尾对数似然（零通道写死门槛）。"""
    total_ll = 0.0
    for obs in patient.observations:
        if obs.value is None or obs.censor_rule is not None:
            continue
        it = vocab.items.get(obs.item_id)
        if it is None:
            continue
        val = float(obs.value)
        if not math.isfinite(val):
            continue
        if it.kind == "continuous":
            y_z = it.transform(val)
            base_z = (
                it.transform(float(explicit_baseline_labs[obs.item_id]))
                if (explicit_baseline_labs is not None and obs.item_id in explicit_baseline_labs)
                else it.healthy_mid_log()
            )
            sig_base = _item_sigma(it)
            sig_unk = 3.5 * sig_base
            lp_base = -0.5 * (LOG2PI + 2.0 * math.log(sig_base) + ((y_z - base_z) / sig_base) ** 2)
            lp_unk = -0.5 * (LOG2PI + 2.0 * math.log(sig_unk) + ((y_z - base_z) / sig_unk) ** 2)
            m = max(lp_base, lp_unk)
            total_ll += math.log(0.5) + m + math.log(math.exp(lp_base - m) + math.exp(lp_unk - m))
        elif it.kind == "binary":
            p0 = min(max(float(it.healthy_prevalence or 0.01), 0.005), 0.50)
            q_unk = max(p0, 0.22)
            y_bin = 1.0 if val >= 0.5 else 0.0
            prob = y_bin * q_unk + (1.0 - y_bin) * (1.0 - q_unk)
            total_ll += math.log(max(prob, 1e-6))
    return float(total_ll)


def infer_v7(
    system: V7System,
    patient: V6Patient,
    vocab: Vocab,
    *,
    screener: CoarseScreener | None = None,
    compiled_mech: CompiledMechanismBank | None = None,
    top_k_coarse: int = 32,
    top_k_fine: int = 8,
    onset_grid_h: Sequence[float] = (-96.0, -48.0, -24.0, -6.0),
    severity_grid: Sequence[float] = (0.6, 1.0, 1.6),
    host_z_grid: Sequence[float] = (-0.75, 0.0, 0.75),
    explicit_baseline_labs: Mapping[str, float] | None = None,
    forecast_targets: Sequence[tuple[str, float]] = (),
    enable_feedback: bool = True,
    use_batched_mech: bool = True,
    mech_dtype: str | None = None,
) -> V7InferenceResult:
    """通用两阶段倒推诊断：阶段 1 稀疏粗筛 -> 阶段 2 Top-K 状态线递推细算（中网格预筛 + 全网格精算）-> 开放世界归一化与未来预测。"""
    t_total0 = time.perf_counter()

    # 阶段 1：粗筛
    scr = screener if screener is not None else CoarseScreener.build(system, vocab)
    top_candidates, _, coarse_ms = scr.screen(patient, vocab, top_k=top_k_coarse, return_all_scores=False)

    # 构建离散候选隐变量笛卡尔积网格 (onset × severity × host_z)
    on_arr = np.asarray(onset_grid_h, dtype=np.float64)
    sv_arr = np.asarray(severity_grid, dtype=np.float64)
    hz_arr = np.asarray(host_z_grid, dtype=np.float64)
    mesh_on, mesh_sv, mesh_hz = np.meshgrid(on_arr, sv_arr, hz_arr, indexing="ij")
    flat_on = mesh_on.ravel()
    flat_sv = mesh_sv.ravel()
    flat_hz = mesh_hz.ravel()
    g_len = len(flat_on)

    # 统一时间轴覆盖最早起病至最晚观测/预测视野
    obs_ts = [o.t_h for o in patient.observations] or [0.0]
    fc_ts = [d * 24.0 for _iid, d in forecast_targets]
    min_t = min(float(np.min(flat_on)), min(obs_ts), 0.0)
    max_t = max(max(obs_ts), max(fc_ts) if fc_ts else 0.0, patient.current_time_h())
    dt_h = system.manual.dt_h
    t_start = math.floor(min_t / dt_h) * dt_h
    t_end = math.ceil(max_t / dt_h) * dt_h + dt_h
    t_h = np.arange(t_start, t_end + 1e-6, dt_h, dtype=np.float64)

    # 患者基础特征矩阵 (G, n_pat_in)
    n_pat_in = system.patient_block.s0_net.n_in
    pat_feats = np.stack(
        [extract_patient_static_features(patient, n_in=n_pat_in, host_z=float(hz)) for hz in flat_hz],
        axis=0,
    )
    treatments = map_v6_actions_to_v7_treatments(patient)

    obs_item_ids = {o.item_id for o in patient.observations if o.item_id in vocab.items}
    fc_item_ids = {iid for iid, _day in forecast_targets if iid in vocab.items}
    needed_items = tuple(sorted(obs_item_ids | fc_item_ids))
    obs_only_items = tuple(sorted(obs_item_ids))

    # 预编译机制块（在全部 Top-K 候选中共享）；大状态线 (D >= 256) 默认在机制块 MLP 内部走 float32 SIMD 加速，
    # 状态线累加、读数块与似然仍全程保持 float64。
    active_sbs = system.mechanism_block.active_subblocks(enable_feedback=enable_feedback)
    bank = compiled_mech if (compiled_mech is not None or not use_batched_mech) else CompiledMechanismBank.compile(active_sbs, dt_h)
    eff_mech_dtype = mech_dtype if mech_dtype is not None else ("float32" if system.manual.state_dim >= 256 else "float64")

    # 阶段 2：若粗筛候选多于 top_k_fine，先对全部粗筛候选跑紧凑中网格（onset 3 点 × severity 2 点 × host_z=0，G=6），
    # 再对胜出的 top_k_fine 跑全量细网格 (4×3×3=36)，既保证 2,000–20,000 病规模下的毫秒级细算，又保留全部粗筛候选进入后验。
    log_marginals: dict[str, float] = {}
    cand_forecasts: dict[str, dict[tuple[str, float], float]] = {}
    fine_forward_s = 0.0
    likelihood_s = 0.0

    use_two_step_fine = (top_k_fine > 0) and (len(top_candidates) > top_k_fine) and (g_len > 6)
    if use_two_step_fine:
        med_on_vals = (float(on_arr[0]), float(on_arr[len(on_arr) // 2]), float(on_arr[-1])) if len(on_arr) >= 3 else tuple(float(v) for v in on_arr)
        med_sv_vals = (float(sv_arr[0]), float(sv_arr[-1])) if len(sv_arr) >= 2 else tuple(float(v) for v in sv_arr)
        m_on, m_sv = np.meshgrid(np.asarray(med_on_vals, dtype=np.float64), np.asarray(med_sv_vals, dtype=np.float64), indexing="ij")
        med_flat_on = m_on.ravel()
        med_flat_sv = m_sv.ravel()
        g_med = len(med_flat_on)
        med_pat_feats = np.repeat(extract_patient_static_features(patient, n_in=n_pat_in, host_z=0.0)[None, :], g_med, axis=0)

        for did in top_candidates:
            db = system.disease_blocks[did]
            tf0 = time.perf_counter()
            fw_med = forward_simulate(
                manual=system.manual,
                patient_block=system.patient_block,
                mechanism_block=system.mechanism_block,
                readout_block=system.readout_block,
                diseases=(db,),
                vocab=vocab,
                t_h=t_h,
                patient_features=med_pat_feats,
                onset_h_per_disease=(med_flat_on,),
                severity_per_disease=(med_flat_sv,),
                treatments=treatments,
                explicit_baseline_labs=explicit_baseline_labs,
                only_readout_items=obs_only_items,
                enable_feedback=enable_feedback,
                use_batched_mech=use_batched_mech,
                compiled_mech=bank,
                mech_dtype=eff_mech_dtype,
            )
            fine_forward_s += time.perf_counter() - tf0
            tl0 = time.perf_counter()
            ll_med = _score_forward_against_observations(fw_med, patient, vocab)
            log_marginals[did] = float(_logsumexp(ll_med) - math.log(g_med))
            likelihood_s += time.perf_counter() - tl0

        fine_candidates = [
            d for d, _ in sorted(log_marginals.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k_fine]
        ]
    else:
        fine_candidates = list(top_candidates)

    for did in fine_candidates:
        db = system.disease_blocks[did]
        tf0 = time.perf_counter()
        fw = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feats,
            onset_h_per_disease=(flat_on,),
            severity_per_disease=(flat_sv,),
            treatments=treatments,
            explicit_baseline_labs=explicit_baseline_labs,
            only_readout_items=needed_items,
            enable_feedback=enable_feedback,
            use_batched_mech=use_batched_mech,
            compiled_mech=bank,
            mech_dtype=eff_mech_dtype,
        )
        fine_forward_s += time.perf_counter() - tf0

        tl0 = time.perf_counter()
        ll_grid = _score_forward_against_observations(fw, patient, vocab)  # (G,)
        log_marg = _logsumexp(ll_grid) - math.log(g_len)
        log_marginals[did] = float(log_marg)

        if forecast_targets:
            w = np.exp(ll_grid - float(np.max(ll_grid)))
            w /= max(float(np.sum(w)), 1e-12)
            fc_map: dict[tuple[str, float], float] = {}
            for iid, day in forecast_targets:
                if iid in fw.readout_expected:
                    t_idx = int(np.argmin(np.abs(t_h - day * 24.0)))
                    it = vocab.items[iid]
                    vals = fw.readout_expected[iid][:, t_idx]
                    if it.log_scale:
                        z_avg = float(np.dot(w, np.log(np.maximum(vals + it.log_offset, 1e-9))))
                        fc_map[(iid, day)] = float(it.untransform(z_avg))
                    else:
                        fc_map[(iid, day)] = float(np.dot(w, vals))
            cand_forecasts[did] = fc_map
        likelihood_s += time.perf_counter() - tl0

    # 开放世界零模型 __unknown__
    tu0 = time.perf_counter()
    ll_unk = _score_open_world_unknown(patient, vocab, explicit_baseline_labs=explicit_baseline_labs)
    unknown_ms = (time.perf_counter() - tu0) * 1000.0

    # 归一化开放世界后验
    n_cands = max(len(top_candidates), 1)
    log_prior_each = math.log((1.0 - PRIOR_UNKNOWN_MASS) / n_cands)
    log_prior_unk = math.log(PRIOR_UNKNOWN_MASS)

    keys = list(top_candidates) + ["__unknown__"]
    joints = np.asarray(
        [log_marginals[d] + log_prior_each for d in top_candidates] + [ll_unk + log_prior_unk],
        dtype=np.float64,
    )
    lse = _logsumexp(joints)
    probs = np.exp(joints - lse)
    posterior = {k: float(p) for k, p in zip(keys, probs)}

    p_unk = posterior["__unknown__"]
    top_did = max(top_candidates, key=lambda d: posterior[d]) if top_candidates else "__unknown__"
    top_prob = posterior.get(top_did, 0.0)
    log_bf = (log_marginals[top_did] - ll_unk) if top_candidates else -999.0

    if p_unk >= 0.50 or log_bf < 1.40:
        verdict = "expand_list"
    elif top_prob >= 0.85 and p_unk < 0.20:
        verdict = "identified"
    else:
        verdict = "split"

    # 后验加权未来化验预测
    pred_future: dict[tuple[str, float], float] = {}
    if forecast_targets and cand_forecasts:
        for iid, day in forecast_targets:
            it = vocab.items.get(iid)
            if it is None or it.kind != "continuous":
                continue
            z_mix = 0.0
            w_sum = 0.0
            for d in top_candidates:
                if (iid, day) in cand_forecasts.get(d, {}):
                    wd = posterior[d]
                    z_mix += wd * it.transform(cand_forecasts[d][(iid, day)])
                    w_sum += wd
            base_z = (
                it.transform(float(explicit_baseline_labs[iid]))
                if (explicit_baseline_labs is not None and iid in explicit_baseline_labs)
                else it.healthy_mid_log()
            )
            z_mix += p_unk * base_z
            w_sum += p_unk
            if w_sum > 1e-12:
                pred_future[(iid, day)] = float(it.untransform(z_mix / w_sum))

    total_ms = (time.perf_counter() - t_total0) * 1000.0
    return V7InferenceResult(
        case_id=patient.case_id,
        verdict=verdict,
        top_disease=top_did,
        top_disease_prob=top_prob,
        p_unknown=p_unk,
        log_bf_top_vs_unknown=round(log_bf, 4),
        coarse_candidates=top_candidates,
        posterior=posterior,
        log_marginal_liks=log_marginals,
        log_lik_unknown=float(ll_unk),
        timing_ms={
            "coarse_ms": round(coarse_ms, 3),
            "fine_forward_ms": round(fine_forward_s * 1000.0, 3),
            "likelihood_ms": round(likelihood_s * 1000.0, 3),
            "unknown_ms": round(unknown_ms, 3),
            "total_ms": round(total_ms, 3),
        },
        predicted_future_labs=pred_future,
    )
