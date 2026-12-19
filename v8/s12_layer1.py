"""写法约定 t6r 12.1 第 2 条（920–926 行）与 12.3 路 B 第一款（1035 行）：逐条所见理论噪声峰值 ell_max、无前推未加权观测残差 r_m、
10 个生理/区室块递归归属（排除 rx.*、00 与 11）以及按 M_all 序列权 w_m^all 加权的高残差均摊块和 block_sums。

本文件不执行任何 ODE 前推，所有数值门槛由调用方自 model_config.yaml 的 inference_config 读入。
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence

import numpy as np

from . import laplace_glue, likelihood, model_config, observe, schema

# 约定 12.1 第 2 条（908–910 行）：严格按 model/patient_schema/ 文件名划分的 10 个生理与病理区室块。
BLOCKS_10: tuple[str, ...] = (
    "01_inflammation_immune.yaml",
    "02_respiratory.yaml",
    "03_cardiovascular.yaml",
    "04_hepatobiliary_gi.yaml",
    "05_renal_electrolyte_acidbase.yaml",
    "06_hematology_coagulation.yaml",
    "07_endocrine_metabolism_msk.yaml",
    "08_neuro_neuromuscular_psych.yaml",
    "09_skin_mucosa_connective.yaml",
    "10_compartment_pathogens_lesions.yaml",
)
BLOCKS_10_SET: frozenset[str] = frozenset(BLOCKS_10)

# 约定 12.1 第 2 条（910 行）：不归入任何异常块的两个 patient_schema 文件。
EXCLUDED_SCHEMA_FILES: frozenset[str] = frozenset({
    "00_population_axes.yaml",
    "11_therapeutics_pk.yaml",
})

ITEM_THRESHOLD_KEY = "dual_skip_high_residual_item_nats"
_UNSET = object()


def _json_num(v: float | None) -> float | None:
    if v is None:
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _nonneg_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) >= 0.0):
        raise ValueError(f"{key} 须为有限非负实数（>= 0），读到 {v!r}")
    return float(v)


def ell_max(
    obs: observe.Observation,
    reading: likelihood.Reading,
    *,
    config: Any | None = None,
    mu0: float | None | object = _UNSET,
    eps: float | None = None,
    wide_log_sd: float | None = None,
    wide_lin_mult: float | None = None,
) -> float:
    """约定 t6r 12.1 第 2 条（920–922 行）：该条所见在最优预测下的理论噪声峰值 ell_m^max。

    - 未删失连续量数值读数（含带 resolution 的）：取 mu = y_m 处的混合宽尾对数似然
      ln[(1 - eps) p_model(y_m | mu = y_m) + eps p_wide(y_m)]；
    - 连续量单侧删失读数（"<x" / ">x"）：取区间概率上确界 ln 1 = 0.0（见下方第十九问认可注释）；
    - 二分类（第 9 节 819 行）：阳性取 ln p_max，阴性取 ln(1 - p_min)；
    - 有序等级（第 9 节 820 行）：首末档上确界为 1（ln 1 = 0.0），中间档在两相邻切点中点 (c_{k-1} + c_k) / 2 处取到。
    """
    rd = reading if isinstance(reading, likelihood.Reading) else likelihood.reading(obs, reading)

    if obs.kind == "binary":
        if rd.kind == "yes":
            with np.errstate(divide="ignore"):
                return float(np.log(obs.p_max))
        if rd.kind == "no":
            with np.errstate(divide="ignore"):
                return float(np.log1p(-obs.p_min))
        raise ValueError(f"{obs.id}: 二值所见的读数须为 yes / no，读到 {rd.kind!r}")

    if obs.kind == "ordinal":
        if rd.kind != "level" or rd.level not in obs.levels:
            raise ValueError(f"{obs.id}: 有序所见等级须在 {obs.levels!r} 内，读到 {rd!r}")
        k = obs.levels.index(rd.level)
        last = len(obs.levels) - 1
        if k == 0 or k == last:
            return 0.0
        eta_mid = 0.5 * (float(obs.cutpoints[k - 1]) + float(obs.cutpoints[k]))
        return float(likelihood.level_loglik(obs, eta_mid, k)[0])

    if obs.kind == "continuous":
        if rd.kind in ("below", "above"):
            # 第十九问认可：约定 12.1 第 2 条（922 行）单侧截断 "<x" / ">x" 取单侧累积概率理论上确界 ln 1 = 0.0，保证 r_m >= 0，
            # 并在 analyze_layer1 / audit_residuals 中按 censored_ell_max_sup_zero_count 单独计数。
            return 0.0
        if rd.kind != "value" or rd.value is None:
            raise ValueError(f"{obs.id}: 连续量读数须为 value / below / above，读到 {rd!r}")
        y = float(rd.value)
        if not math.isfinite(y):
            raise ValueError(f"{obs.id}: 连续量读数须为有限实数，读到 {rd.value!r}")
        if obs.noise.on == "log" and not (y > 0.0):
            # 第十九问认可：约定 12.1 第 2 条（922 行）on: log 带 resolution 且区间右界 y_m + r/2 > 0 的 y_m <= 0 读数取 0.0，
            # 否则密度/概率恒为 0 取 -inf，并按 nonpositive_log_reading_count 计数。
            if obs.resolution is not None and (y + 0.5 * float(obs.resolution)) > 0.0:
                return 0.0
            return -math.inf
        if eps is None and wide_log_sd is None and wide_lin_mult is None:
            eps_f, log_sd_f, lin_mult_f = laplace_glue._read_surprise_mixture_params(config)
        elif eps is not None and wide_log_sd is not None and wide_lin_mult is not None:
            if config is not None:
                raise ValueError("ell_max 不能同时传入 config 与显式 (eps, wide_log_sd, wide_lin_mult)")
            eps_f, log_sd_f, lin_mult_f = eps, wide_log_sd, wide_lin_mult
        else:
            raise ValueError("ell_max 显式传宽尾参数时须同时传 eps、wide_log_sd 与 wide_lin_mult（或直接传 config）")
        if mu0 is _UNSET:
            raise ValueError(f"{obs.id}: 未删失连续量 ell_max 须显式传入宽分布中心 mu0（跳过宽尾传 None），不设默认值")
        # 约定 t6r 12.1 第 2 条（922 行）：未删失连续量取 mu = y_m 处的混合宽尾对数似然（带 scale_rel 或 on: log + resolution 时亦严格取 mu = y_m，不另寻峰）。
        pred_opt = likelihood.Prediction("continuous", y, None)
        return float(likelihood.loglik_mix(obs, pred_opt, rd, eps_f, mu0, log_sd_f, lin_mult_f)[0])

    raise ValueError(f"{obs.id}: 未知检查种类 {obs.kind!r}")


def _build_state(
    c: Any,
    y_vec: np.ndarray,
    pr: np.ndarray,
    given_in: Mapping[str, Any],
    ts: float,
    observation_id: str = "(未指明)",
) -> likelihood.State:
    """Construct a slope-free ``likelihood.State`` on ``c.inputs``; stop by ``OBS_INPUT_UNDECLARED`` if ``given_in``
    carries undeclared inputs outside ``c.inputs``."""
    # 临时读法（卡 15）：第一层删掉把不在 c.inputs 里的外部输入补进 State 的分支，改成与证据路一样抛 OBS_INPUT_UNDECLARED 按名停。
    in_vec = laplace_glue.input_vector(c, given_in)
    st = likelihood.State(c, y_vec, pr, in_vec, slopes=False, t=ts)
    extra_names = [k for k in given_in if k not in st.input and k not in st.cell and k not in st.derived]
    if extra_names:
        raise laplace_glue.UndeclaredObsInput([(observation_id, str(k)) for k in extra_names])
    return st


def _resolve_state_at(
    c: Any,
    inputs_at: Any,
    states: Any,
    slot_of: Mapping[float, int],
    ts: float,
    observation_id: str = "(未指明)",
) -> likelihood.State:
    """Read or construct a slope-free ``likelihood.State`` at state-reading time ``ts`` (12.1 第 1 条 903 行)."""
    if isinstance(states, tuple) and len(states) == 2:
        ys, present = states
        if ts not in slot_of:
            raise KeyError(f"states 元组里没有状态读取时刻 t_m = {ts!r}")
        k = slot_of[ts]
        pr = np.asarray(present[k], dtype=bool)
        y_vec = np.where(pr, np.asarray(ys[k], dtype=float), 0.0)
        return _build_state(c, y_vec, pr, inputs_at(ts), ts, observation_id=observation_id)

    if hasattr(states, "point") and callable(states.point):
        raw = states.point(ts)
    elif hasattr(states, "p_h0") and callable(states.p_h0):
        raw = states.p_h0(ts)
    elif isinstance(states, Mapping):
        if ts not in states:
            raise KeyError(f"states 映射里缺少状态读取时刻 t_m = {ts!r}")
        raw = states[ts]
    elif callable(states):
        raw = states(ts)
    else:
        raise TypeError(f"不支持的 states 类型 {type(states).__name__}")

    if isinstance(raw, likelihood.State):
        return raw
    pr = np.asarray(raw.present, dtype=bool)
    y_vec = np.where(pr, np.asarray(raw.y, dtype=float), 0.0)
    return _build_state(c, y_vec, pr, inputs_at(ts), ts, observation_id=observation_id)


def _eval_findings_detail(
    findings: laplace_glue.Findings,
    states: Any,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Compute (r_vec, ell_max_vec, ll_vec, diag_counts) across ``findings.items`` without any ODE or slope evaluation."""
    w_mode = getattr(findings, "weight_mode", None)
    if w_mode == laplace_glue.WEIGHT_MODE_OLD:
        raw_readings = getattr(findings, "readings", None)
        if raw_readings is not None:
            laplace_glue.check_known_finding_times(raw_readings)
        laplace_glue.check_known_finding_times(findings.items)
        use_mix = False
        eps_f, log_sd_f, lin_mult_f = 0.0, 1.0, 1.0
        mu0_seq: Sequence[float | None] = (None,) * len(findings.items)
    elif w_mode == laplace_glue.WEIGHT_MODE_S12:
        use_mix = True
        eps_raw = getattr(findings, "surprise_eps", None)
        log_sd_raw = getattr(findings, "surprise_wide_log_sd", None)
        lin_mult_raw = getattr(findings, "surprise_wide_lin_mult", None)
        mu0_raw = getattr(findings, "mu0", None)
        if eps_raw is None or log_sd_raw is None or lin_mult_raw is None or mu0_raw is None:
            raise ValueError("WEIGHT_MODE_S12 的 Findings 缺少宽尾混合参数或 mu0")
        if len(mu0_raw) != len(findings.items):
            raise ValueError(f"findings.mu0 长度（{len(mu0_raw)}）与 findings.items 长度（{len(findings.items)}）不一致")
        eps_f = float(eps_raw)
        log_sd_f = float(log_sd_raw)
        lin_mult_f = float(lin_mult_raw)
        mu0_seq = mu0_raw
    else:
        raise ValueError(
            f"findings.weight_mode 只认 {laplace_glue.WEIGHT_MODE_OLD!r} / {laplace_glue.WEIGHT_MODE_S12!r}，"
            f"读到 {w_mode!r}"
        )

    m_total = len(findings.items)
    if m_total == 0:
        empty = np.zeros(0, dtype=float)
        return empty, empty.copy(), empty.copy(), {
            "negative_residual_count": 0,
            "negative_residual_scale_rel_count": 0,
            "negative_residual_log_resolution_count": 0,
            "negative_residual_other_count": 0,
            "negative_residual_ids": (),
            "censored_ell_max_sup_zero_count": 0,
            "censored_ell_max_sup_zero_ids": (),
            "nonpositive_log_reading_count": 0,
        }

    laplace_glue.check_obs_inputs(findings.c, [obs for obs, _, _ in findings.items])
    slot_of = {float(t): k for k, t in enumerate(findings.times)}
    st_cache: dict[float, likelihood.State] = {}
    raw_T = getattr(findings, "T", None)
    if raw_T is not None:
        eval_T = tuple(float(t) for t in raw_T)
        if not eval_T:
            raise ValueError("findings.T 不能为空（无带时刻所见时取 (0.0,)）")
    else:
        timed_ts = sorted({float(ts) for _, ts, _ in findings.items if ts is not None})
        eval_T = tuple(timed_ts) if timed_ts else (0.0,)

    def _get_state(tf: float, oid: str) -> likelihood.State:
        st_cached = st_cache.get(tf)
        if st_cached is None:
            st_cached = _resolve_state_at(findings.c, findings.inputs_at, states, slot_of, tf, observation_id=oid)
            st_cache[tf] = st_cached
        return st_cached

    r_out = np.empty(m_total, dtype=float)
    emax_out = np.empty(m_total, dtype=float)
    ll_out = np.empty(m_total, dtype=float)

    neg_ids: list[str] = []
    neg_scale_rel = 0
    neg_log_res = 0
    neg_other = 0
    cens_ids: list[str] = []
    nonpos_log_cnt = 0

    for idx, (obs, ts, rd) in enumerate(findings.items):
        if obs.kind == "continuous" and rd.kind in ("below", "above"):
            cens_ids.append(obs.id)
        elif obs.kind == "continuous" and rd.kind == "value" and obs.noise.on == "log" and not (float(rd.value) > 0.0):
            nonpos_log_cnt += 1

        mu0_i = mu0_seq[idx]
        emax = ell_max(
            obs,
            rd,
            mu0=mu0_i,
            eps=eps_f,
            wide_log_sd=log_sd_f,
            wide_lin_mult=lin_mult_f,
        )
        where_label = f"{obs.id} @ 时刻不明" if ts is None else f"{obs.id} @ {float(ts):g} h"
        if not math.isfinite(emax):
            raise ValueError(f"{where_label}: 理论噪声峰值 ell_max = {emax!r} 非有限，无法计算残差")

        if ts is not None:
            tf = float(ts)
            st = _get_state(tf, obs.id)
            pred = likelihood.predict(obs, st, slopes=False)
            if not pred.ok:
                raise ValueError(f"{obs.id} @ {tf:g} h: 预测算不出来：{pred.problem}")
            if use_mix:
                ll, _, _ = likelihood.loglik_mix(obs, pred, rd, eps_f, mu0_i, log_sd_f, lin_mult_f)
            else:
                ll, _ = likelihood.loglik(obs, pred, rd)
            ll_f = float(ll)
            if math.isnan(ll_f) or ll_f == math.inf:
                raise ValueError(f"{obs.id} @ {tf:g} h: 对数似然 ln p = {ll_f!r} 非法")
        else:
            vals_k: list[float] = []
            for tk in eval_T:
                st_k = _get_state(tk, obs.id)
                pred_k = likelihood.predict(obs, st_k, slopes=False)
                if not pred_k.ok:
                    raise ValueError(f"{obs.id} @ 时刻不明 (t={tk:g} h): 预测算不出来：{pred_k.problem}")
                ll_k, _, _ = likelihood.loglik_mix(obs, pred_k, rd, eps_f, mu0_i, log_sd_f, lin_mult_f)
                ll_kf = float(ll_k)
                if math.isnan(ll_kf) or ll_kf == math.inf:
                    raise ValueError(f"{obs.id} @ 时刻不明 (t={tk:g} h): 对数似然 ln p = {ll_kf!r} 非法")
                vals_k.append(ll_kf)
            if len(vals_k) == 1:
                ll_f = vals_k[0]
            else:
                max_v = max(vals_k)
                if max_v == -math.inf:
                    ll_f = -math.inf
                else:
                    ll_f = (
                        max_v
                        + math.log(float(math.fsum(math.exp(v - max_v) for v in vals_k)))
                        - math.log(float(len(vals_k)))
                    )

        # 约定 12.1 第 2 条（906 行）：r_m = ell_m^max - ln p(y_m | P(t_m))。
        # 第十九问认可：连续量带 scale_rel（噪声宽度随 mu 变）或 on: log + resolution（对数尺度四舍五入区间几何中点异于 y_m）时，
        # mu = y_m 处的密度/区间概率未必是全局对 mu 的上确界，r_m 可能略小于 0；此处严禁夹断为 0，原样保留并分类计数、按 id 列出。
        rm = float(emax - ll_f)
        if rm < 0.0:
            neg_ids.append(obs.id)
            if obs.kind == "continuous" and obs.noise is not None and obs.noise.on == "linear" and obs.noise.scale_rel:
                neg_scale_rel += 1
            elif obs.kind == "continuous" and obs.noise is not None and obs.noise.on == "log" and obs.resolution is not None:
                neg_log_res += 1
            else:
                neg_other += 1

        emax_out[idx] = emax
        ll_out[idx] = ll_f
        r_out[idx] = rm

    diag = {
        "negative_residual_count": len(neg_ids),
        "negative_residual_scale_rel_count": neg_scale_rel,
        "negative_residual_log_resolution_count": neg_log_res,
        "negative_residual_other_count": neg_other,
        "negative_residual_ids": tuple(neg_ids),
        "censored_ell_max_sup_zero_count": len(cens_ids),
        "censored_ell_max_sup_zero_ids": tuple(cens_ids),
        "nonpositive_log_reading_count": nonpos_log_cnt,
    }
    return r_out, emax_out, ll_out, diag


def residuals(findings: laplace_glue.Findings, states: Any) -> np.ndarray:
    """约定 12.1 第 2 条（905–907 行）、12.3 第 1 条（1005 行）与 12.4 第 4 条（1044 行）：
    在给定状态序列/代表轨迹 ``states`` 上逐条计算 r_m = ell_m^max - ln p(y_m | P(t_m))（t_m = t_obs - delay_h）。"""
    r_out, _, _, _ = _eval_findings_detail(findings, states)
    return r_out


def _unwrap_model(model: Any) -> Any:
    if hasattr(model, "model") and hasattr(model, "ds"):
        return model.model
    return model


def _expand_obs_blocks(model: Any, obs: observe.Observation) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """约定 12.1 第 2 条（908–911 行）与第 4 节（378 行）：递归展开 reads / expr / terms 引用的 derived（含小网络 as: derived）
    到底层状态格，排除 rx.* 以及 00_population_axes.yaml / 11_therapeutics_pk.yaml，返回 (10 块中的归属文件名元组, 未落入 00-11 的非 rx 格元组)。"""
    m = _unwrap_model(model)
    s = m.loaded.schema
    cells_map = s.cells
    alg = getattr(m.loaded, "algebra", None) or getattr(m.loaded.fluxes, "algebra", None)
    derived_entries = alg.derived.entries if alg is not None else {}
    nn_derived_reads: dict[str, list[str]] = {}
    if alg is not None:
        for blk in alg.neural.blocks:
            in_names = [p.name for p in blk.input_reads()]
            for out_spec in blk.outputs:
                if out_spec.as_ == "derived":
                    gate_names = [p.name for g in out_spec.gates for p in g.parts]
                    nn_derived_reads[out_spec.var] = in_names + gate_names

    non_rx_cells: set[str] = set()
    unopened: set[str] = set()
    seen: set[str] = set()
    todo = list(obs.names())
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        if name in cells_map:
            if not name.startswith("rx."):
                non_rx_cells.add(name)
        elif name in derived_entries:
            todo.extend(sub for sub, kind in derived_entries[name].kinds if kind in ("cell", "derived"))
        elif name in nn_derived_reads:
            todo.extend(nn_derived_reads[name])
        elif not (name.startswith("bg.") or name.startswith("input.")):
            unopened.add(name)

    if unopened:
        raise ValueError(f"{obs.id}: 归块展开遇到无法识别的引用名 {sorted(unopened)!r}")

    hit_blocks: set[str] = set()
    unmapped_cells: list[str] = []
    for cname in sorted(non_rx_cells):
        cell = cells_map[cname]
        norm_file = cell.place.file.replace("\\", "/")
        base_file = norm_file.rsplit("/", 1)[-1]
        if schema.in_schema_dir(norm_file) and base_file in BLOCKS_10_SET:
            hit_blocks.add(base_file)
        elif schema.in_schema_dir(norm_file) and base_file in EXCLUDED_SCHEMA_FILES:
            continue
        else:
            # 第十九问认可：约定 12.1 第 2 条（908–910 行）固定按 model/patient_schema/ 下 01–10 共 10 个文件名归块、00 与 11 不归块；
            # 若小型玩具测试模型把非 rx.* 状态格写在其他文件名（如 patient_schema/cells.yaml），不捏造第 11 个块名，
            # 仅不归入 01–10 任一块，并在 analyze_layer1 中按 unmapped_schema_cell_reads_count 单独计数列出。
            unmapped_cells.append(cname)

    ordered = tuple(b for b in BLOCKS_10 if b in hit_blocks)
    return ordered, tuple(unmapped_cells)


def blocks(model: Any, obs: observe.Observation) -> tuple[str, ...]:
    """约定 12.1 第 2 条（908–911 行）：返回单条检查 ``obs`` 所读非 rx.* 底层状态格落入 01–10 生理/区室块的不重复文件名元组。"""
    mapped, _ = _expand_obs_blocks(model, obs)
    return mapped


def block_sums(
    r: Sequence[float] | np.ndarray,
    B: Sequence[Sequence[str]],
    only_above: float,
    weights: Sequence[float] | np.ndarray,
) -> dict[str, float]:
    """约定 t6r 12.1 第 2 条（920–922、926 行）与 12.3 路 B 第一款（1035 行）：
    对每条满足未加权单条 r_m > only_above 且 B_m >= 1 的所见，将 w_m^all * r_m / B_m 均摊累加进所属各块（B_m = 0 不计入任何块）。"""
    if not (isinstance(only_above, (int, float)) and not isinstance(only_above, bool) and math.isfinite(float(only_above))):
        raise ValueError(f"only_above 须为有限实数，读到 {only_above!r}")
    thresh = float(only_above)

    r_arr = np.asarray(r, dtype=float)
    if r_arr.ndim != 1:
        raise ValueError(f"r 须为一维序列，读到形状 {r_arr.shape}")
    if len(r_arr) != len(B):
        raise ValueError(f"r 与 B 长度须一致，读到 {len(r_arr)} 与 {len(B)}")
    if np.any(np.isnan(r_arr)):
        raise ValueError("残差向量 r 含 NaN")

    if weights is None or isinstance(weights, bool):
        raise ValueError(f"weights 须为一维有限正实数序列，读到 {weights!r}")
    w_arr = np.asarray(weights, dtype=float)
    if w_arr.ndim != 1:
        raise ValueError(f"weights 须为一维序列，读到形状 {w_arr.shape}")
    if len(w_arr) != len(r_arr):
        raise ValueError(f"weights 与 r 长度须一致，读到 {len(w_arr)} 与 {len(r_arr)}")
    if not np.all(np.isfinite(w_arr)) or np.any(w_arr <= 0.0):
        raise ValueError("证据权向量 weights 须为有限正实数")

    b_dedup: list[tuple[str, ...]] = [tuple(dict.fromkeys(str(blk) for blk in bm)) for bm in B]
    seen_blocks = [blk for bm in b_dedup for blk in bm]
    if not seen_blocks or all(blk in BLOCKS_10_SET for blk in seen_blocks):
        keys: tuple[str, ...] = BLOCKS_10
    elif any(blk in BLOCKS_10_SET for blk in seen_blocks):
        extras = tuple(dict.fromkeys(blk for blk in seen_blocks if blk not in BLOCKS_10_SET))
        keys = BLOCKS_10 + extras
    else:
        keys = tuple(dict.fromkeys(seen_blocks))

    buckets: dict[str, list[float]] = {k: [] for k in keys}
    for rm_val, wm_val, bm in zip(r_arr.tolist(), w_arr.tolist(), b_dedup):
        rf = float(rm_val)
        wf = float(wm_val)
        if len(bm) >= 1 and rf > thresh:
            share = (wf * rf) / len(bm)
            for blk in bm:
                buckets[blk].append(share)

    return {
        k: (math.inf if any(not math.isfinite(v) for v in vals) else float(math.fsum(vals)))
        for k, vals in buckets.items()
    }


@dataclass(frozen=True)
class Layer1Report:
    """约定 12.1 第 2 条与 12.3 路 B 第一款在基准无病轨迹 P_H0 上的完整分解与计数报告（不含状态轨迹矩阵）。"""
    item_threshold_nats: float
    weights: np.ndarray
    series: dict[str, dict[str, Any]]
    r: np.ndarray
    ell_max: np.ndarray
    ln_p: np.ndarray
    B: tuple[tuple[str, ...], ...]
    sums: dict[str, float]
    zero_block_count: int
    zero_block_ids: tuple[str, ...]
    above_threshold_count: int
    negative_residual_count: int
    negative_residual_scale_rel_count: int
    negative_residual_log_resolution_count: int
    negative_residual_other_count: int
    negative_residual_ids: tuple[str, ...]
    censored_ell_max_sup_zero_count: int
    censored_ell_max_sup_zero_ids: tuple[str, ...]
    nonpositive_log_reading_count: int
    unmapped_schema_cell_reads_count: int
    unmapped_schema_cells: tuple[str, ...]
    items: tuple[dict[str, Any], ...]
    counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_threshold_nats": _json_num(self.item_threshold_nats),
            "findings_count": len(self.items),
            "observation_series": {
                oid: {
                    "n": int(st["n"]),
                    "n_eff": _json_num(float(st["n_eff"])),
                    "weight": _json_num(float(st["weight"])),
                }
                for oid, st in self.series.items()
            },
            "block_sums": {k: _json_num(v) for k, v in self.sums.items()},
            "zero_block_count": int(self.zero_block_count),
            "zero_block_observation_ids": list(self.zero_block_ids),
            "above_threshold_count": int(self.above_threshold_count),
            "negative_residual_count": int(self.negative_residual_count),
            "negative_residual_scale_rel_count": int(self.negative_residual_scale_rel_count),
            "negative_residual_log_resolution_count": int(self.negative_residual_log_resolution_count),
            "negative_residual_other_count": int(self.negative_residual_other_count),
            "negative_residual_observation_ids": list(self.negative_residual_ids),
            "censored_ell_max_sup_zero_count": int(self.censored_ell_max_sup_zero_count),
            "censored_ell_max_sup_zero_observation_ids": list(self.censored_ell_max_sup_zero_ids),
            "nonpositive_log_reading_count": int(self.nonpositive_log_reading_count),
            "unmapped_schema_cell_reads_count": int(self.unmapped_schema_cell_reads_count),
            "unmapped_schema_cells": list(self.unmapped_schema_cells),
            "findings": list(self.items),
            "counts": dict(self.counts),
        }


def analyze_layer1(
    model: Any,
    findings: laplace_glue.Findings,
    states: Any,
    config: model_config.Config,
) -> Layer1Report:
    """执行 12.1 第 2 条（920–926 行）与 12.3 路 B 第一款（1035 行）加权块和汇总，收集全部边界与临时读法计数。"""
    # 临时读法：analyze_layer1 是新路（12.1 第 2 条）专用入口，强制校验传入的 findings 为 WEIGHT_MODE_S12，防止误传 old 未加权所见。
    if findings.weight_mode != laplace_glue.WEIGHT_MODE_S12:
        raise ValueError(
            f"analyze_layer1 要求 findings 使用 weight_mode={laplace_glue.WEIGHT_MODE_S12!r}，读到 {findings.weight_mode!r}"
        )
    thresh = _nonneg_real(config.inference, ITEM_THRESHOLD_KEY)
    r_vec, emax_vec, ll_vec, diag = _eval_findings_detail(findings, states)
    w_vec = np.asarray(findings.weights, dtype=float).copy()
    series_out = {oid: dict(st) for oid, st in findings.series.items()}

    b_list: list[tuple[str, ...]] = []
    zero_ids: list[str] = []
    unmapped_cell_reads = 0
    unmapped_unique: set[str] = set()
    block_cache: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}

    for obs, _, _ in findings.items:
        cached = block_cache.get(obs.id)
        if cached is None:
            cached = _expand_obs_blocks(model, obs)
            block_cache[obs.id] = cached
        bm, unmapped = cached
        b_list.append(bm)
        if len(bm) == 0:
            zero_ids.append(obs.id)
        if unmapped:
            unmapped_cell_reads += len(unmapped)
            unmapped_unique.update(unmapped)

    b_tuple = tuple(b_list)
    sums = block_sums(r_vec, b_tuple, thresh, w_vec)
    above_cnt = int(sum(1 for rv in r_vec.tolist() if float(rv) > thresh))
    zero_above_skipped = int(sum(1 for rv, bm in zip(r_vec.tolist(), b_tuple) if float(rv) > thresh and len(bm) == 0))

    # 临时读法：结果文件第一层 layer1.findings 每条所见带 "weight"（w_m^all），layer1.observation_series 按 observation_id
    # 带 {"n": n, "n_eff": n_eff, "weight": w}；审计 (3) 的 high_residuals 按既有契约保持 {observation_id, t_h, residual_nats} 三键。
    items_out: list[dict[str, Any]] = []
    for idx, ((obs, ts, _), bm) in enumerate(zip(findings.items, b_tuple)):
        # 临时读法：约定 12.1 第 2 条（920 行）未单列结果文件第一层逐条明细中时刻不明所见的 t_h 字段写法；此处无单一状态时刻时记 JSON null（None）。
        items_out.append({
            "index": idx,
            "observation_id": obs.id,
            "t_h": _json_num(None if ts is None else float(ts)),
            "weight": _json_num(float(w_vec[idx])),
            "ell_max": _json_num(float(emax_vec[idx])),
            "ln_p": _json_num(float(ll_vec[idx])),
            "residual_nats": _json_num(float(r_vec[idx])),
            "blocks": list(bm),
            "block_count": len(bm),
        })

    counts = {
        "findings_total": len(items_out),
        "zero_block_findings": len(zero_ids),
        "zero_block_above_threshold_skipped": zero_above_skipped,
        "above_item_threshold_findings": above_cnt,
        "negative_residual_count": int(diag["negative_residual_count"]),
        "negative_residual_scale_rel_count": int(diag["negative_residual_scale_rel_count"]),
        "negative_residual_log_resolution_count": int(diag["negative_residual_log_resolution_count"]),
        "negative_residual_other_count": int(diag["negative_residual_other_count"]),
        "censored_ell_max_sup_zero_count": int(diag["censored_ell_max_sup_zero_count"]),
        "nonpositive_log_reading_count": int(diag["nonpositive_log_reading_count"]),
        "unmapped_schema_cell_reads_count": unmapped_cell_reads,
    }

    return Layer1Report(
        item_threshold_nats=thresh,
        weights=w_vec,
        series=series_out,
        r=r_vec,
        ell_max=emax_vec,
        ln_p=ll_vec,
        B=b_tuple,
        sums=sums,
        zero_block_count=len(zero_ids),
        zero_block_ids=tuple(zero_ids),
        above_threshold_count=above_cnt,
        negative_residual_count=int(diag["negative_residual_count"]),
        negative_residual_scale_rel_count=int(diag["negative_residual_scale_rel_count"]),
        negative_residual_log_resolution_count=int(diag["negative_residual_log_resolution_count"]),
        negative_residual_other_count=int(diag["negative_residual_other_count"]),
        negative_residual_ids=tuple(diag["negative_residual_ids"]),
        censored_ell_max_sup_zero_count=int(diag["censored_ell_max_sup_zero_count"]),
        censored_ell_max_sup_zero_ids=tuple(diag["censored_ell_max_sup_zero_ids"]),
        nonpositive_log_reading_count=int(diag["nonpositive_log_reading_count"]),
        unmapped_schema_cell_reads_count=unmapped_cell_reads,
        unmapped_schema_cells=tuple(sorted(unmapped_unique)),
        items=tuple(items_out),
        counts=counts,
    )
