"""Thin glue: the checkups (``likelihood``), the diseases (``disease``) and the background / treatment timetables
as what ``laplace`` takes.  No reading of the convention is made here; every number comes from those modules.

- ``Findings`` is a ``laplace.Likelihood``: the case's readings (observation, case hour, raw value, unit), the
  state asked for at t - delay_h (``likelihood.state_time``); logp and ∂logp/∂y from ``likelihood.loglik`` times
  ``Prediction.slope``; the curvature rows R = sqrt(I_m) × slope under an explicit, mandatory curvature mode:
  ``CURVATURE_EXPECTED_FISHER`` (写法约定 t6q 12.1 第 3 条 line 924, 12.2 第 2 条 lines 951, 959, and old Laplace path:
  binary 1/(p(1-p)); ordinal Σ_k P_k (d ln P_k/dη)²; uncensored normal (g'/s)² + 2 (s'/s)²; uncensored student_t
  (ν+1)/(ν+3) (g'/s)² + 2ν/(ν+3) (s'/s)²; "<x" / ">x" (f dz/dμ)² / (F (1 - F))) or ``CURVATURE_POSITIVE_OBSERVED``
  (写法约定 t6q 12.2 第 2 条 lines 957-962: uncensored continuous student_t uses positive-part observed information
  max(0, (ν+1)/(ν+r²)² [(ν-r²)(g'/s)² + 4ν r (g'/s)(s'/s) + 2ν r² (s'/s)²]) with r = (g(y) - g(μ))/s, taking exact
  limit I_m = 0 when ``on: log`` with ``resolution`` has reading y <= 0 per line 960, while all other
  observation/reading kinds share the exact expected-Fisher code path).  A reading whose prediction cannot be
  computed makes logp -inf and is named in ``problems``.  A reading with ``resolution`` gets the information of the
  unrounded value (with the line 960 I_m = 0 limit when ``on: log`` and y <= 0 under ``CURVATURE_POSITIVE_OBSERVED``).
- ``Onsets`` is a ``laplace.Hypothesis``: one onset per (disease, label); the onset's actions are the disease's
  on_onset, its local inputs (time since onset = 0 with slope 1, intensity = ξ) those its system reads.  A disease
  with fluxes joins the system at its onset (b6 第 13 条): each onset carries ``disease.compiled_for`` of the
  instances with fluxes active once it has acted (instances at one time act by name), and ``integrate_sens`` swaps
  to it there.  A disease with neural blocks is refused by name (b6 第 8 条: not compiled yet).
  The prior per onset: ln λ_h(P_pre(t)) from ``disease.onset_log_rate`` (its own derivative; the second by a
  central difference of that derivative) plus ln p(ξ) of the intensity distribution (closed form), plus
  ln Δt_pres (``presentation_window_h`` of model_config.yaml, t6h 7.1 and 0.1) plus
  ln p_lag(Δt = presented_at - t) of the disease's onset_lag_h (lognormal, closed form): 写法约定 t5e 7.1 puts the
  lag into the onset time's prior ("起病与就诊呈现的联合先验密度为瞬时发生率 λ_h(P_pre(t_onset)) 与滞后先验密度
  p_lag(t0 - t_onset) 之积", Gemini 12-14 16:27), so ``lag`` is on by default (``lag=False`` leaves it out, for
  tests).  The rate's term is the rate alone (q4 12-14, 7.1 now: 「不减 −∫_{t_from}^{t_onset} λ_{d,h}(s) ds
  生存项」); ``disease.onset_log_density`` (b6, with the survival term) is no longer used here.  Diseases not in a
  hypothesis get no factor (7.1, q4 第 2 条: 「不乘其余未列之病的 ∏_{d∉H} exp(−∫λ_{d,h} ds)」); a disease that appears
  m_d times in one hypothesis takes off ln(m_d!) (``log_symmetry``, t6d 7.1).
- Background and treatment: ``laplace.walk(c, ..., inputs0=treatment.after_presentation(c_all, sch, plan, t0),
  changes=plan.changes(c_all, t0, t_end))`` with ``c = hypothesis.c`` (the system before any onset) and
  ``c_all = hypothesis.system_all()`` (every instance's fluxes in): inputs only a disease's fluxes read are held until
  its onset.  Case clock (presentation = 0 h); ``Findings`` takes ``inputs_at(t)`` on ``c``.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from . import disease as D, integrate_sens, laplace, likelihood as lk
from .integrate_sens import DIFF

CURVATURE_EXPECTED_FISHER = "expected_fisher"
CURVATURE_POSITIVE_OBSERVED = "positive_observed"
_CURVATURE_MODES: tuple[str, str] = (
    CURVATURE_EXPECTED_FISHER,
    CURVATURE_POSITIVE_OBSERVED,
)

WEIGHT_MODE_OLD = "old"
WEIGHT_MODE_S12 = "s12"
_WEIGHT_MODES: tuple[str, str] = (
    WEIGHT_MODE_OLD,
    WEIGHT_MODE_S12,
)
SERIES_CORR_FLOOR_KEY = "series_corr_floor"
SERIES_CORR_TAU_H_KEY = "series_corr_tau_h"
SERIES_RIDGE = 1.0e-9

SURPRISE_EPS_KEY = "surprise_eps"
SURPRISE_WIDE_LOG_SD_KEY = "surprise_wide_log_sd"
SURPRISE_WIDE_LIN_MULT_KEY = "surprise_wide_lin_mult"

# 所见读到未编入 c.inputs 的外部输入（bg.* / input.*）时的停名常量与异常（全仓只在这一处定义）。
OBS_INPUT_UNDECLARED = "OBS_INPUT_UNDECLARED"

# 临时读法（卡 2a / 卡 2b）：时刻不明所见的等权混合打分只在新路（s12）实现；
# 旧路（--search old / weight_mode='old'）没有这条写法，碰到时刻不明所见一律按 FINDING_TIME_UNKNOWN_NOT_BUILT 停（退出码 7，全仓只在这一处定义，别处一律引用，与 ask 既有退出码 0/1/3/4/5/6 区分），不丢弃、不设跳过开关。
FINDING_TIME_UNKNOWN_NOT_BUILT = "FINDING_TIME_UNKNOWN_NOT_BUILT"
EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT = 7


class UnknownFindingTimeNotBuilt(ValueError):
    """旧路（old 开关）不支持时刻不明的所见，按名停下。"""

    def __init__(self, items: Sequence[tuple[int, str]]):
        pairs = tuple((int(idx), str(oid)) for idx, oid in items)
        if not pairs:
            raise ValueError("UnknownFindingTimeNotBuilt 至少要有一条 (index, observation_id)")
        self.stop_name: str = FINDING_TIME_UNKNOWN_NOT_BUILT
        self.items: tuple[tuple[int, str], ...] = pairs
        words = "\n".join(
            f"{FINDING_TIME_UNKNOWN_NOT_BUILT}：findings[{idx}]（第 {idx + 1} 条所见）{oid}："
            "旧路（--search old / weight_mode='old'）不支持时刻不明的所见（请改走新路 --search s12；不跳过、不丢弃）"
            for idx, oid in pairs
        )
        super().__init__(words)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stop_name": self.stop_name,
            "items": [{"index": idx, "observation_id": oid} for idx, oid in self.items],
        }


def check_known_finding_times(items: Sequence[Any]) -> None:
    """旧路入口校验：遇到时刻不明（``t is None``）一律按 ``FINDING_TIME_UNKNOWN_NOT_BUILT`` 停。"""
    unknown: list[tuple[int, str]] = []
    for pos, item in enumerate(items):
        if hasattr(item, "observation_id") and hasattr(item, "t_h"):
            if item.t_h is None:
                idx = int(getattr(item, "index", pos))
                unknown.append((idx, str(item.observation_id)))
        else:
            o, t_val = item[0], item[1]
            if t_val is None:
                oid = getattr(o, "id", None)
                unknown.append((pos, str(oid) if oid is not None else str(o)))
    if unknown:
        raise UnknownFindingTimeNotBuilt(unknown)


class UndeclaredObsInput(ValueError):
    """所见读了不在编译后 ``c.inputs`` 里的外部输入（``bg.*`` / ``input.*``）。"""

    def __init__(self, items: Sequence[tuple[str, str]]):
        pairs = tuple((str(oid), str(name)) for oid, name in items)
        if not pairs:
            raise ValueError("UndeclaredObsInput 至少要有一条 (observation_id, name)")
        self.stop_name: str = OBS_INPUT_UNDECLARED
        self.items: tuple[tuple[str, str], ...] = pairs
        words = "\n".join(
            f"{OBS_INPUT_UNDECLARED}：所见 {oid} 读外部输入 {name}，它不在编译后的 c.inputs 里（没有通路读它）"
            for oid, name in pairs
        )
        super().__init__(words)


def check_obs_inputs(c, observations: Sequence[Any]) -> None:
    """判法只看所见 ``Observation.names()`` 里的名字以 ``bg.`` 或 ``input.`` 开头且不在 ``c.inputs``。"""
    # 临时读法（卡 15）：所见读到不在编译后 c.inputs 里的 bg.* / input.* 外部输入时，证据路与第一层统一按 OBS_INPUT_UNDECLARED 停。
    declared = set(c.inputs)
    bad: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for o in observations:
        for name in o.names():
            if (name.startswith("bg.") or name.startswith("input.")) and name not in declared:
                pair = (str(o.id), str(name))
                if pair not in seen:
                    seen.add(pair)
                    bad.append(pair)
    if bad:
        raise UndeclaredObsInput(bad)


def _check_curvature_mode(mode: str) -> str:
    if not isinstance(mode, str) or mode not in _CURVATURE_MODES:
        raise ValueError(
            f"曲率口径只认 {CURVATURE_EXPECTED_FISHER!r} / {CURVATURE_POSITIVE_OBSERVED!r}，读到 {mode!r}"
        )
    return mode


def _check_weight_mode(weight_mode: str) -> str:
    if not isinstance(weight_mode, str) or weight_mode not in _WEIGHT_MODES:
        raise ValueError(
            f"证据权开关只认 {WEIGHT_MODE_OLD!r} / {WEIGHT_MODE_S12!r}，读到 {weight_mode!r}"
        )
    return weight_mode


def _read_series_weight_params(config: Any) -> tuple[float, float]:
    if config is None:
        raise ValueError(
            f"weight_mode={WEIGHT_MODE_S12!r} 必须传入 config（自 inference_config 读 "
            f"{SERIES_CORR_FLOOR_KEY} 与 {SERIES_CORR_TAU_H_KEY}，不设默认值）"
        )
    inf = getattr(config, "inference", None)
    if not isinstance(inf, Mapping):
        raise TypeError(f"config.inference 须为映射，读到 {type(config).__name__}")
    if SERIES_CORR_FLOOR_KEY not in inf:
        raise KeyError(f"config.inference 缺键 {SERIES_CORR_FLOOR_KEY!r}")
    if SERIES_CORR_TAU_H_KEY not in inf:
        raise KeyError(f"config.inference 缺键 {SERIES_CORR_TAU_H_KEY!r}")
    raw_rho = inf[SERIES_CORR_FLOOR_KEY]
    raw_tau = inf[SERIES_CORR_TAU_H_KEY]
    if not (isinstance(raw_rho, (int, float)) and not isinstance(raw_rho, bool)):
        raise ValueError(f"{SERIES_CORR_FLOOR_KEY} 须为实数（0.0 <= p < 1.0），读到 {raw_rho!r}")
    if not (isinstance(raw_tau, (int, float)) and not isinstance(raw_tau, bool)):
        raise ValueError(f"{SERIES_CORR_TAU_H_KEY} 须为有限正实数（> 0），读到 {raw_tau!r}")
    rho = float(raw_rho)
    tau = float(raw_tau)
    if not (math.isfinite(rho) and 0.0 <= rho < 1.0):
        raise ValueError(f"{SERIES_CORR_FLOOR_KEY} 须满足 0.0 <= p < 1.0，读到 {raw_rho!r}")
    if not (math.isfinite(tau) and tau > 0.0):
        raise ValueError(f"{SERIES_CORR_TAU_H_KEY} 须为有限正实数（> 0），读到 {raw_tau!r}")
    return rho, tau


def _read_surprise_mixture_params(config: Any) -> tuple[float, float, float]:
    if config is None:
        raise ValueError(
            f"weight_mode={WEIGHT_MODE_S12!r} 必须传入 config（自 inference_config 读 "
            f"{SURPRISE_EPS_KEY}、{SURPRISE_WIDE_LOG_SD_KEY} 与 {SURPRISE_WIDE_LIN_MULT_KEY}，不设默认值）"
        )
    inf = getattr(config, "inference", None)
    if not isinstance(inf, Mapping):
        raise TypeError(f"config.inference 须为映射，读到 {type(config).__name__}")
    for key in (SURPRISE_EPS_KEY, SURPRISE_WIDE_LOG_SD_KEY, SURPRISE_WIDE_LIN_MULT_KEY):
        if key not in inf:
            raise KeyError(f"config.inference 缺键 {key!r}")
    raw_eps = inf[SURPRISE_EPS_KEY]
    raw_log_sd = inf[SURPRISE_WIDE_LOG_SD_KEY]
    raw_lin_mult = inf[SURPRISE_WIDE_LIN_MULT_KEY]
    if isinstance(raw_eps, bool) or not isinstance(raw_eps, (int, float)):
        raise ValueError(f"{SURPRISE_EPS_KEY} 须为实数（0.0 <= eps < 1.0），读到 {raw_eps!r}")
    if isinstance(raw_log_sd, bool) or not isinstance(raw_log_sd, (int, float)):
        raise ValueError(f"{SURPRISE_WIDE_LOG_SD_KEY} 须为有限正实数（> 0），读到 {raw_log_sd!r}")
    if isinstance(raw_lin_mult, bool) or not isinstance(raw_lin_mult, (int, float)):
        raise ValueError(f"{SURPRISE_WIDE_LIN_MULT_KEY} 须为有限正实数（> 0），读到 {raw_lin_mult!r}")
    eps = float(raw_eps)
    log_sd = float(raw_log_sd)
    lin_mult = float(raw_lin_mult)
    if not (math.isfinite(eps) and 0.0 <= eps < 1.0):
        raise ValueError(f"{SURPRISE_EPS_KEY} 须满足 0.0 <= eps < 1.0，读到 {raw_eps!r}")
    if not (math.isfinite(log_sd) and log_sd > 0.0):
        raise ValueError(f"{SURPRISE_WIDE_LOG_SD_KEY} 须为有限正实数（> 0），读到 {raw_log_sd!r}")
    if not (math.isfinite(lin_mult) and lin_mult > 0.0):
        raise ValueError(f"{SURPRISE_WIDE_LIN_MULT_KEY} 须为有限正实数（> 0），读到 {raw_lin_mult!r}")
    return eps, log_sd, lin_mult


def _state_at_t0(c, at_t0: Any, inputs_at: Callable[[float], Mapping[str, Any]]) -> lk.State:
    if isinstance(at_t0, lk.State):
        if at_t0.c is not c:
            raise ValueError("at_t0 的编译系统与 Findings.c 不一致")
        return at_t0
    if hasattr(at_t0, "y") and hasattr(at_t0, "present"):
        raw_y, raw_pr = at_t0.y, at_t0.present
    elif isinstance(at_t0, tuple) and len(at_t0) == 2:
        raw_y, raw_pr = at_t0
    else:
        raise TypeError(
            f"at_t0 须为含 (y, present) 的状态点（如 PreBase.at_t0）、(y, present) 二元组或 likelihood.State，"
            f"读到 {type(at_t0).__name__}"
        )
    pr = np.asarray(raw_pr, dtype=bool)
    y_arr = np.asarray(raw_y, dtype=float)
    if y_arr.shape != (c.n,) or pr.shape != (c.n,):
        raise ValueError(f"at_t0 的 (y, present) 形状须为 ({c.n},)，读到 {y_arr.shape} 与 {pr.shape}")
    y_clean = np.where(pr, y_arr, 0.0)
    # 临时读法：约定第 9 节细则 2（815 行）写宽分布中心 mu0 取病前就诊当刻基准状态 mu_pre(t0)（z = 0）处的该检查预测值，
    # 未明写求该预测值所用的外部输入；此处取 Findings 在 t0（病例时钟 0.0 h）读所见用的同一套输入 inputs_at(0.0)。
    return lk.State(c, y_clean, pr, input_vector(c, inputs_at(0.0)), slopes=False, t=0.0)


def _compute_wide_centers(
    c,
    items: Sequence[tuple[Any, float | None, lk.Reading]],
    at_t0: Any,
    inputs_at: Callable[[float], Mapping[str, Any]],
) -> tuple[tuple[float | None, ...], tuple[tuple[str, str | None] | None, ...]]:
    st_t0 = _state_at_t0(c, at_t0, inputs_at)
    mu0_list: list[float | None] = []
    meta_list: list[tuple[str, str | None] | None] = []
    for o, _, _ in items:
        if o.kind != "continuous":
            mu0_list.append(None)
            meta_list.append(None)
            continue
        try:
            raw_mu0, _ = lk.location(o, st_t0, slopes=False)
        except lk._Stop as exc:
            # 临时读法：约定第 9 节细则 2（816 行）只规定了 on: log 且 mu0 <= 0 或非有限时跳过宽尾并计数，
            # 未写 mu0 在 t0 处因代数量/式子越界而算不出，或 on: linear 的 mu0 非有限时如何处理；
            # 此处为避免无病基线 t0 处某项式子越界而中止在患病轨迹上可算的病例，同样对该条读数跳过宽尾（等价 eps = 0、gamma = 1.0），
            # 并按原因单独计入 surprise_wide_uncomputable_count / surprise_wide_uncomputable_items 写进结果文件，不静默吞掉。
            mu0_list.append(None)
            meta_list.append(("t0_uncomputable", str(exc)))
            continue
        mf = float(raw_mu0)
        if o.noise.on == "log":
            if not (math.isfinite(mf) and mf > 0.0):
                mu0_list.append(None)
                meta_list.append(("log_nonpos_or_nonfinite", None))
            else:
                mu0_list.append(mf)
                meta_list.append(None)
        else:
            if not math.isfinite(mf):
                mu0_list.append(None)
                meta_list.append(("linear_nonfinite", f"{o.id}: on: linear 在 t0 处预测值 mu0 = {mf!r} 非有限"))
            else:
                mu0_list.append(mf)
                meta_list.append(None)
    return tuple(mu0_list), tuple(meta_list)


def _validate_given_mu0(
    items: Sequence[tuple[Any, float | None, lk.Reading]],
    mu0: Sequence[float | None],
    _wide_skip_meta: Sequence[tuple[str, str | None] | None] | None = None,
) -> tuple[tuple[float | None, ...], tuple[tuple[str, str | None] | None, ...]]:
    if isinstance(mu0, (str, bytes)) or not isinstance(mu0, Sequence):
        raise TypeError(f"mu0 须为长度与 readings 一致的序列，读到 {type(mu0).__name__}")
    if len(mu0) != len(items):
        raise ValueError(f"mu0 长度须与所见条数一致（{len(items)}），读到 {len(mu0)}")
    if _wide_skip_meta is not None and len(_wide_skip_meta) != len(items):
        raise ValueError(f"_wide_skip_meta 长度须与所见条数一致（{len(items)}），读到 {len(_wide_skip_meta)}")
    mu0_list: list[float | None] = []
    meta_list: list[tuple[str, str | None] | None] = []
    for idx, ((o, _, _), m_val) in enumerate(zip(items, mu0)):
        meta_i = None if _wide_skip_meta is None else _wide_skip_meta[idx]
        if o.kind != "continuous":
            if m_val is not None:
                raise ValueError(f"{o.id}: 非连续所见的 mu0 须为 None，读到 {m_val!r}")
            mu0_list.append(None)
            meta_list.append(None)
            continue
        if m_val is None:
            mu0_list.append(None)
            if meta_i is not None:
                meta_list.append(meta_i)
            elif o.noise.on == "log":
                meta_list.append(("log_nonpos_or_nonfinite", None))
            else:
                # 临时读法：调用方直接向 Findings 传入预计算的 mu0 序列且对 on: linear 条目显式传 None（跳过宽尾）而未附内部原因元信息时，
                # 归入 t0 不可算 / linear 非有限跳过清单计数，不静默漏计。
                meta_list.append(("linear_nonfinite", f"{o.id}: 调用方显式传入 mu0=None 跳过宽尾"))
            continue
        if isinstance(m_val, bool) or not isinstance(m_val, (int, float)):
            raise ValueError(f"{o.id}: 连续所见的 mu0 须为实数或 None，读到 {m_val!r}")
        mf = float(m_val)
        if o.noise.on == "log":
            if not (math.isfinite(mf) and mf > 0.0):
                mu0_list.append(None)
                meta_list.append(meta_i if meta_i is not None else ("log_nonpos_or_nonfinite", None))
            else:
                mu0_list.append(mf)
                meta_list.append(None)
        else:
            if not math.isfinite(mf):
                mu0_list.append(None)
                meta_list.append(
                    meta_i
                    if meta_i is not None
                    else ("linear_nonfinite", f"{o.id}: on: linear 的 mu0 = {mf!r} 非有限")
                )
            else:
                mu0_list.append(mf)
                meta_list.append(None)
    return tuple(mu0_list), tuple(meta_list)


def _summarize_wide_skip_meta(
    items: Sequence[tuple[Any, float | None, lk.Reading]],
    meta_seq: Sequence[tuple[str, str | None] | None],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[dict[str, Any], ...]]:
    skipped_log_ids: list[str] = []
    uncomp_ids: list[str] = []
    uncomp_items: list[dict[str, Any]] = []
    for idx, ((o, _, _), meta) in enumerate(zip(items, meta_seq)):
        if meta is None:
            continue
        kind, reason = meta
        oid = str(o.id)
        if kind == "log_nonpos_or_nonfinite":
            skipped_log_ids.append(oid)
        else:
            uncomp_ids.append(oid)
            uncomp_items.append({
                "index": idx,
                "observation_id": oid,
                "kind": str(kind),
                "reason": reason,
            })
    return tuple(skipped_log_ids), tuple(uncomp_ids), tuple(uncomp_items)


def compute_series_weights(
    obs_times: Sequence[tuple[str, float | None]],
    rho_inf: float,
    tau_h: float,
) -> tuple[np.ndarray, dict[str, dict[str, Any]]]:
    """写法约定 t6r 第 9 节细则 7（832-835 行）：按 ``observation_id`` 分串计算复合似然证据权 w_m 与每项 (n, n_eff, weight)。

    - n = 1：直接取 w_m = 1.0（n_eff = 1.0）；
    - n >= 2：R_ii = 1.0；i != j 时若两条均带时刻，R_ij = rho_inf + (1 - rho_inf) * exp(-|t_i - t_j| / tau_h)
      （t_i, t_j 为状态读取时刻）；若其中至少一条时刻不明（含两条均时刻不明），R_ij = rho_inf；
      n_eff = 1^T (R + 1e-9 I)^{-1} 1，串内每条 w_m = n_eff / n。
    """
    if not (isinstance(rho_inf, (int, float)) and not isinstance(rho_inf, bool)
            and math.isfinite(float(rho_inf)) and 0.0 <= float(rho_inf) < 1.0):
        raise ValueError(f"rho_inf 须满足 0.0 <= p < 1.0，读到 {rho_inf!r}")
    if not (isinstance(tau_h, (int, float)) and not isinstance(tau_h, bool)
            and math.isfinite(float(tau_h)) and float(tau_h) > 0.0):
        raise ValueError(f"tau_h 须为有限正实数（> 0），读到 {tau_h!r}")
    rho = float(rho_inf)
    tau = float(tau_h)

    m_count = len(obs_times)
    weights = np.ones(m_count, dtype=float)
    groups: dict[str, list[int]] = {}
    times_list: list[float | None] = []
    for idx, (oid, ts) in enumerate(obs_times):
        if ts is None:
            times_list.append(None)
        else:
            if isinstance(ts, bool) or not isinstance(ts, (int, float)):
                raise ValueError(f"{oid}: 状态读取时刻须为有限实数或 None，读到 {ts!r}")
            tf = float(ts)
            if not math.isfinite(tf):
                raise ValueError(f"{oid}: 状态读取时刻须为有限实数或 None，读到 {ts!r}")
            times_list.append(tf)
        groups.setdefault(str(oid), []).append(idx)

    series: dict[str, dict[str, Any]] = {}
    for oid, idxs in groups.items():
        n = len(idxs)
        if n == 1:
            n_eff = 1.0
            w = 1.0
        else:
            group_ts = [times_list[i] for i in idxs]
            if all(t is not None for t in group_ts):
                t_arr = np.array(group_ts, dtype=float)
                dt = np.abs(t_arr[:, None] - t_arr[None, :])
                R = rho + (1.0 - rho) * np.exp(-dt / tau)
                np.fill_diagonal(R, 1.0)
            else:
                R = np.full((n, n), rho, dtype=float)
                for a in range(n):
                    R[a, a] = 1.0
                    ta = group_ts[a]
                    if ta is None:
                        continue
                    for b in range(a + 1, n):
                        tb = group_ts[b]
                        if tb is not None:
                            rab = rho + (1.0 - rho) * math.exp(-abs(ta - tb) / tau)
                            R[a, b] = rab
                            R[b, a] = rab
            M_reg = R + SERIES_RIDGE * np.eye(n, dtype=float)
            L = np.linalg.cholesky(M_reg)
            y = np.linalg.solve(L, np.ones(n, dtype=float))
            n_eff = float(y @ y)
            w = n_eff / float(n)
            for i in idxs:
                weights[i] = w
        series[oid] = {"n": n, "n_eff": n_eff, "weight": w}
    return weights, series



def log_symmetry(disease_ids) -> float:
    """Σ_d ln(m_d!) over one unordered hypothesis' disease ids, m_d how often disease d appears in it (7.1, q6 第 1 条:
    「若同一个 disease_id 在同一无序假设中出现 m_d ≥ 2 次 … 减去对称因子 Σ_d ln(m_d!)」); 0.0 when none repeats."""
    counts: dict[str, int] = {}
    for did in disease_ids:
        counts[did] = counts.get(did, 0) + 1
    return float(sum(math.lgamma(m + 1) for m in counts.values() if m > 1))


def input_vector(c, given: Mapping[str, Any]) -> np.ndarray:
    """An inputs mapping (value, or (value, slope per hour) from now) as the value vector in ``c.inputs`` order."""
    out = np.zeros(len(c.inputs))
    for j, name in enumerate(c.inputs):
        v = given.get(name, 0.0)
        out[j] = v[0] if isinstance(v, tuple) else v
    return out


def fisher(o, pred: lk.Prediction, r: lk.Reading) -> float:
    """Fisher information of one reading about the predicted value (mu / p / eta)."""
    if o.kind == "binary":
        p = pred.value
        return 1.0 / (p * (1.0 - p))
    if o.kind == "ordinal":
        total = 0.0
        for k in range(len(o.levels)):
            lp, d = lk.level_loglik(o, pred.value, k)
            total += math.exp(lp) * d * d
        return total
    mu, dist = pred.value, lk._dist(o.noise)
    if r.kind in ("below", "above"):
        z, dz = lk._z(o, r.value, mu)
        F = float(dist.cdf(z))
        return float(dist.pdf(z) * dz) ** 2 / (F * (1.0 - F))
    s, ds = lk._sigma(o, mu)
    dg = 1.0 / mu if o.noise.on == "log" else 1.0
    if o.noise.family == "student_t":
        nu = o.noise.df
        return (nu + 1.0) / (nu + 3.0) * (dg / s) ** 2 + 2.0 * nu / (nu + 3.0) * (ds / s) ** 2
    return (dg / s) ** 2 + 2.0 * (ds / s) ** 2


def _student_t_observed_scalar_raw(nu: float, res: float, a: float, b: float) -> float:
    """Raw scalar observed information (before ``max(0, ·)``, 写法约定 t6q 12.2 第 2 条 line 961):
    ``(nu + 1) / (nu + r^2)^2 * [(nu - r^2) a^2 + 4 nu r a b + 2 nu r^2 b^2]`` for finite ``res``."""
    if not (math.isfinite(res) and math.isfinite(a) and math.isfinite(b)):
        return math.nan
    r2 = res * res
    nr2 = nu + r2
    denom = nr2 * nr2
    if math.isfinite(denom):
        a2, b2 = a * a, b * b
        if not (math.isfinite(a2) and math.isfinite(b2)):
            return math.nan
        return ((nu + 1.0) / denom) * ((nu - r2) * a2 + 4.0 * nu * res * a * b + 2.0 * nu * r2 * b2)
    # |res| > ~1e77 where (nu + r^2)^2 overflows float64: factor out r^4 via u = 1 / res (exact algebraic identity).
    u = 1.0 / res
    u2 = u * u
    du = 1.0 + nu * u2
    a2, b2 = a * a, b * b
    if not (math.isfinite(a2) and math.isfinite(b2)):
        return math.nan
    bracket_scaled = (nu * u2 - 1.0) * a2 + (4.0 * nu * u) * (a * b) + (2.0 * nu) * b2
    return (((nu + 1.0) * u) / (du * du)) * (bracket_scaled * u)


def student_t_observed_info_raw(o, pred: lk.Prediction, r: lk.Reading) -> float:
    """Uncensored continuous ``student_t`` observed scalar information about ``mu`` before ``max(0, ·)``
    (写法约定 t6q 12.2 第 2 条 lines 960-962, unrounded continuous formula whether or not ``o.resolution`` is set).
    When ``o.noise.on == "log"``, ``o.resolution is not None`` and finite ``r.value <= 0`` (with finite ``mu > 0``),
    returns the exact ``s' = 0, r -> -inf`` limit ``0.0`` per line 960 (so ``max(0.0, raw) == 0.0``); ``mu <= 0`` or
    ``on: log`` without ``resolution`` and ``r.value <= 0`` returns ``nan``."""
    if o.kind != "continuous" or o.noise.family != "student_t":
        raise ValueError(f"{o.id}: student_t_observed_info_raw 只用于连续 student_t 检查")
    if r.kind != "value":
        raise ValueError(f"{o.id}: 未删失连续检查读数要是具体数值")
    mu = pred.value
    s, ds = lk._sigma(o, mu)
    y = float(r.value)
    if o.noise.on == "log" and o.resolution is not None and math.isfinite(y) and y <= 0.0:
        if not (math.isfinite(mu) and mu > 0.0 and math.isfinite(s) and s > 0.0 and math.isfinite(ds)):
            return math.nan
        return 0.0
    res = (lk._g(o, y) - lk._g(o, mu)) / s
    if not math.isfinite(res):
        return math.nan
    dg = 1.0 / mu if o.noise.on == "log" else 1.0
    return _student_t_observed_scalar_raw(float(o.noise.df), res, dg / s, ds / s)


def student_t_positive_observed_is_zero(o, pred: lk.Prediction, r: lk.Reading) -> bool:
    """Whether an uncensored continuous ``student_t`` reading has positive-part observed information ``I_m == 0``
    (写法约定 t6q 12.2 第 2 条 lines 960-961, inspecting ``I_m`` itself rather than ``pred.slope``, including both
    ``max(0, raw) == 0`` outliers and line 960 ``on: log`` + ``resolution`` readings with ``y <= 0``; False when
    ``I_m`` is non-finite)."""
    if o.kind != "continuous" or o.noise.family != "student_t" or r.kind != "value":
        return False
    log = o.noise.on == "log"
    mu = pred.value
    s, ds = lk._sigma(o, mu)
    y = float(r.value)
    if log and o.resolution is not None and math.isfinite(y) and y <= 0.0:
        return bool(math.isfinite(mu) and mu > 0.0 and math.isfinite(s) and s > 0.0 and math.isfinite(ds))
    res = (lk._g(o, y) - lk._g(o, mu)) / s
    if not math.isfinite(res):
        return False
    nu = float(o.noise.df)
    if not log:
        raw = _student_t_observed_scalar_raw(nu, res, 1.0 / s, ds / s)
        return bool(math.isfinite(raw) and not (raw > 0.0))
    q, w = 1.0 / mu / s, ds / s
    if math.isfinite(q * q) and math.isfinite(w * w):
        raw = _student_t_observed_scalar_raw(nu, res, q, w)
        if math.isfinite(raw):
            return not (raw > 0.0)
    raw_g = _student_t_observed_scalar_raw(nu, res, 1.0 / s, ds * mu / s)
    return bool(math.isfinite(raw_g) and not (raw_g > 0.0))


def information_row(o, pred: lk.Prediction, r: lk.Reading, slope: np.ndarray, mode: str) -> np.ndarray:
    """R = sqrt(I_m) × slope (d predicted value / d cells): the reading's curvature row under ``mode``
    (``CURVATURE_EXPECTED_FISHER`` or ``CURVATURE_POSITIVE_OBSERVED``, mandatory with no default;
    写法约定 t6q 12.1 line 924 & 12.2 lines 951, 957-962).

    A continuous reading on the log scale informs g = ln mu; about mu its information carries g'² = 1/mu² (a value:
    c (g'/s)²; a "<x" / ">x": (f dz/dmu)² / (F (1 - F)), dz/dmu ∝ 1/mu).  A point of the fit that predicts a value near
    0 (a log-stored cell walked far down and read back through exp(...)) makes that square leave the floating-point
    range (Python raises OverflowError on it; a 0 in F (1 - F) raises ZeroDivisionError), while R itself, the
    information about g times dg/d cells = slope / mu, is an ordinary number.  Where the information about mu is a
    number, R is formed on the mu scale.  Where it is not, nothing is squared on the scale of mu: the information
    about g (for "<x" / ">x" the ratio f / sqrt(F (1 - F)) taken from the log density and the log tails) times
    g' · slope, with the reciprocal of mu meeting the slope first."""
    _check_curvature_mode(mode)
    if (
        mode == CURVATURE_POSITIVE_OBSERVED
        and o.kind == "continuous"
        and r.kind not in ("below", "above")
        and o.noise.family == "student_t"
    ):
        if r.kind != "value":
            raise ValueError(f"{o.id}: 连续检查的读数要一个数、<数 或 >数")
        slope_arr = np.asarray(slope, dtype=float)
        log = o.noise.on == "log"
        mu = pred.value
        s, ds = lk._sigma(o, mu)
        y = float(r.value)
        # 约定 t6q 12.2 第 2 条 960 行：on: log 带 resolution 的观测出现有效读数 y <= 0 时，
        # 按 s' = 0、r -> -inf 的精确极限取 I_m = 0，即全零行 R_m = 0，不判 SLOPES_NONFINITE；
        # 若预测值 mu <= 0（或 mu / s / slope 非有限）或 on: log 不带 resolution 而 y <= 0，仍返回 NaN 行交由主轴件按场景 D 处理。
        if log and o.resolution is not None and math.isfinite(y) and y <= 0.0:
            if not (
                math.isfinite(mu)
                and mu > 0.0
                and math.isfinite(s)
                and s > 0.0
                and math.isfinite(ds)
                and np.all(np.isfinite(slope_arr))
            ):
                return np.full(slope_arr.shape, math.nan, dtype=float)
            return np.zeros(slope_arr.shape, dtype=float)
        res = (lk._g(o, y) - lk._g(o, mu)) / s
        if not math.isfinite(res):
            return np.full(slope_arr.shape, math.nan, dtype=float)
        nu = float(o.noise.df)
        if not log:
            raw = _student_t_observed_scalar_raw(nu, res, 1.0 / s, ds / s)
            if not math.isfinite(raw):
                return np.full(slope_arr.shape, math.nan, dtype=float)
            info = raw if raw > 0.0 else 0.0
            return math.sqrt(info) * slope
        q, w = 1.0 / mu / s, ds / s
        if math.isfinite(q * q) and math.isfinite(w * w):
            raw = _student_t_observed_scalar_raw(nu, res, q, w)
            if math.isfinite(raw):
                info = raw if raw > 0.0 else 0.0
                return math.sqrt(info) * slope
        raw_g = _student_t_observed_scalar_raw(nu, res, 1.0 / s, ds * mu / s)
        if not math.isfinite(raw_g):
            return np.full(slope_arr.shape, math.nan, dtype=float)
        info_g = raw_g if raw_g > 0.0 else 0.0
        return math.sqrt(info_g) * (slope_arr / mu)
    if o.kind != "continuous":
        return math.sqrt(fisher(o, pred, r)) * slope
    log = o.noise.on == "log"
    mu, dist = pred.value, lk._dist(o.noise)
    s, ds = lk._sigma(o, mu)
    if r.kind in ("below", "above"):
        z, dz = lk._z(o, r.value, mu)
        F = float(dist.cdf(z))
        num, den = float(dist.pdf(z) * dz), F * (1.0 - F)
        if den > 0.0 and math.isfinite(num * num / den):
            return math.sqrt(fisher(o, pred, r)) * slope
        ds_g = ds * mu if log else ds                             # ds/dg = ds/dmu · dmu/dg
        dz_g = -1.0 / s - z * ds_g / s
        ratio = math.exp(float(dist.logpdf(z)) - 0.5 * (float(dist.logcdf(z)) + float(dist.logsf(z))))
        return ratio * abs(dz_g) * (np.asarray(slope, dtype=float) / mu if log else np.asarray(slope, dtype=float))
    if not log:
        return math.sqrt(fisher(o, pred, r)) * slope
    q, w = 1.0 / mu / s, ds / s
    if math.isfinite(q * q) and math.isfinite(w * w):
        return math.sqrt(fisher(o, pred, r)) * slope
    if o.noise.family == "student_t":
        nu = o.noise.df
        info_g = (nu + 1.0) / (nu + 3.0) * (1.0 / s) ** 2 + 2.0 * nu / (nu + 3.0) * (ds * mu / s) ** 2
    else:
        info_g = (1.0 / s) ** 2 + 2.0 * (ds * mu / s) ** 2
    return math.sqrt(info_g) * (np.asarray(slope, dtype=float) / mu)


def _normalize_eval_times(T: Sequence[float]) -> tuple[float, ...]:
    cleaned: list[float] = []
    for raw_t in T:
        if isinstance(raw_t, bool) or not isinstance(raw_t, (int, float)):
            raise ValueError(f"评价时刻集合 T 元素须为有限实数，读到 {raw_t!r}")
        tf = float(raw_t)
        if not math.isfinite(tf):
            raise ValueError(f"评价时刻集合 T 元素须为有限实数，读到 {raw_t!r}")
        cleaned.append(tf)
    if not cleaned:
        raise ValueError("评价时刻集合 T 不能为空（无带时刻所见时取 (0.0,)）")
    return tuple(sorted(set(cleaned)))


class Findings:
    """``laplace.Likelihood`` from the checkup files and a case's readings; also a ``posterior.Split``: ``labels`` (one
    per reading, observation id @ case hour, in the readings' order), ``each`` (every reading's own log-likelihood in
    one call, values only) and ``subset`` (some of the readings, seen on the same ``times`` and ``T``).  ``times`` given:
    the state times asked for (must hold the readings' own and ``T`` when unknown-time findings are present); None:
    the required state times.  ``T`` explicitly carries the evaluation timestamp set for unknown-time findings
    (写法约定 t6r 第 9 节细则 5 第 2 款, lines 828-830; invariant across ``subset`` / LOO per 12.4 line 1067).
    ``weight_mode`` is mandatory with no default: ``WEIGHT_MODE_S12`` computes 写法约定 t6r 第 9 节细则 7 repeated-reading
    weights from ``config`` and scores unknown-time findings across ``T``; ``WEIGHT_MODE_OLD`` stops by name on
    unknown-time findings and leaves timed readings unweighted bit-for-bit."""

    def __init__(
        self,
        c,
        readings: Sequence[tuple[Any, float | None, Any, str | None]],
        inputs_at: Callable[[float], Mapping[str, Any]] | None = None,
        times: Sequence[float] | None = None,
        *,
        weight_mode: str,
        config: Any | None = None,
        T: Sequence[float] | None = None,
        at_t0: Any | None = None,
        mu0: Sequence[float | None] | None = None,
        _wide_skip_meta: Sequence[tuple[str, str | None] | None] | None = None,
    ):
        self.weight_mode = _check_weight_mode(weight_mode)
        self._config = config
        if self.weight_mode == WEIGHT_MODE_S12:
            rho_inf, tau_h = _read_series_weight_params(config)
            eps, wide_log_sd, wide_lin_mult = _read_surprise_mixture_params(config)
        self.c, self.readings = c, list(readings)
        if self.weight_mode == WEIGHT_MODE_OLD:
            check_known_finding_times(self.readings)
        check_obs_inputs(self.c, [o for o, _, _, _ in self.readings])
        if self.weight_mode == WEIGHT_MODE_S12:
            if at_t0 is None and mu0 is None:
                raise ValueError(
                    f"weight_mode={WEIGHT_MODE_S12!r} 必须显式传入 at_t0（mu_pre(t0) 状态）或已算好的 mu0，不设默认值"
                )
            if at_t0 is not None and mu0 is not None:
                raise ValueError("Findings 不能同时传入 at_t0 与 mu0")
        items_list: list[tuple[Any, float | None, lk.Reading]] = []
        for o, t, raw, unit in self.readings:
            if t is None:
                ts_val: float | None = None
            else:
                if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(float(t)):
                    raise ValueError(f"{getattr(o, 'id', o)}: 所见时刻须为有限实数或 None，读到 {t!r}")
                ts_val = lk.state_time(o, float(t))
            items_list.append((o, ts_val, lk.reading(o, raw, unit)))
        self.items = items_list
        own_timed = sorted({float(ts) for _, ts, _ in self.items if ts is not None})
        self._has_unknown: bool = any(ts is None for _, ts, _ in self.items)
        self.T: tuple[float, ...] = (
            (tuple(own_timed) if own_timed else (0.0,)) if T is None else _normalize_eval_times(T)
        )
        needed_times = sorted(set(own_timed) | (set(self.T) if self._has_unknown else set()))
        self.times = tuple(needed_times) if times is None else tuple(times)
        missing = [t for t in needed_times if t not in self.times]
        if missing:
            raise ValueError(f"times 里没有这些所见的时刻：{missing}")
        self.inputs_at = inputs_at or (lambda t: {})
        if self.weight_mode == WEIGHT_MODE_S12:
            self.weights, self.series = compute_series_weights(
                [(str(o.id), (None if ts is None else float(ts))) for o, ts, _ in self.items],
                rho_inf=rho_inf,
                tau_h=tau_h,
            )
            self._sqrt_weights = np.sqrt(self.weights)
            self.surprise_eps: float = eps
            self.surprise_wide_log_sd: float | None = wide_log_sd
            self.surprise_wide_lin_mult: float | None = wide_lin_mult
            if at_t0 is not None:
                self.mu0, self._wide_skip_meta = _compute_wide_centers(self.c, self.items, at_t0, self.inputs_at)
            else:
                assert mu0 is not None
                self.mu0, self._wide_skip_meta = _validate_given_mu0(self.items, mu0, _wide_skip_meta)
            skipped_ids, uncomp_ids, uncomp_items = _summarize_wide_skip_meta(self.items, self._wide_skip_meta)
            self.surprise_wide_skipped_count: int = len(skipped_ids)
            self.surprise_wide_skipped_observation_ids: tuple[str, ...] = skipped_ids
            self.surprise_wide_uncomputable_count: int = len(uncomp_ids)
            self.surprise_wide_uncomputable_observation_ids: tuple[str, ...] = uncomp_ids
            self.surprise_wide_uncomputable_items: tuple[dict[str, Any], ...] = uncomp_items
        else:
            self.weights = np.ones(len(self.items), dtype=float)
            self._sqrt_weights = np.ones(len(self.items), dtype=float)
            groups_old: dict[str, int] = {}
            for o, _, _ in self.items:
                oid = str(o.id)
                groups_old[oid] = groups_old.get(oid, 0) + 1
            self.series = {
                oid: {"n": cnt, "n_eff": float(cnt), "weight": 1.0}
                for oid, cnt in groups_old.items()
            }
            self.surprise_eps = 0.0
            self.surprise_wide_log_sd = None
            self.surprise_wide_lin_mult = None
            self.mu0 = (None,) * len(self.items)
            self._wide_skip_meta = (None,) * len(self.items)
            self.surprise_wide_skipped_count = 0
            self.surprise_wide_skipped_observation_ids = ()
            self.surprise_wide_uncomputable_count = 0
            self.surprise_wide_uncomputable_observation_ids = ()
            self.surprise_wide_uncomputable_items = ()
        # 临时读法：带时刻所见标签沿用 "{o.id} @ {t:g} h"；时刻不明所见无数值采样时刻，写作 "{o.id} @ 时刻不明"。
        self.labels = [
            f"{o.id} @ 时刻不明" if t is None else f"{o.id} @ {t:g} h"
            for o, t, _, _ in self.readings
        ]
        self.problems: list[str] = []
        self.last_pos_obs_zero_curv_count: int = 0
        self.last_pos_obs_nonpositive_log_reading_count: int = 0

    def read(self, ys: np.ndarray, present: np.ndarray, mode: str, slopes: bool = True):
        """(each reading's log-likelihood (-inf where its prediction fails), their (weighted on s12) sum in time order,
        grad, rows); ``mode`` is mandatory (``CURVATURE_EXPECTED_FISHER`` or ``CURVATURE_POSITIVE_OBSERVED``);
        without ``slopes`` the grad and rows stay empty."""
        _check_curvature_mode(mode)
        n = self.c.n
        grad, rows, each = np.zeros((len(self.times), n)), [[] for _ in self.times], np.full(len(self.items), -math.inf)
        total = 0.0
        self.problems = []
        track_pos_obs = bool(slopes and mode == CURVATURE_POSITIVE_OBSERVED)
        zero_curv_cnt = 0
        nonpos_log_cnt = 0
        use_s12 = self.weight_mode == WEIGHT_MODE_S12
        if not self._has_unknown:
            for k, t in enumerate(self.times):
                mine = [i for i, (_, ts, _) in enumerate(self.items) if ts == t]
                if not mine:
                    continue
                st = lk.State(self.c, ys[k], present[k], input_vector(self.c, self.inputs_at(t)), slopes=slopes, t=t)
                for i in mine:
                    o, _, r = self.items[i]
                    pred = lk.predict(o, st)
                    if not pred.ok:
                        self.problems.append(f"{o.id} @ {t:g} h: {pred.problem}")
                        continue
                    # 临时读法：约定第 9 节细则 2（813-818 行）与细则 7（835 行）下，read 返回的首项 each[i] 保留新路单条未加权混合对数似然 ell_m
                    # （供 finding_logliks 的 ln_p_0 / ln_p_star 及 each() 读取），总分 total 累加 w_m * ell_m，梯度累加 w_m * gamma_m * d_model * slope，
                    # 两种曲率口径的行均乘 sqrt(w_m * gamma_m)；old 开关下不加宽尾、不乘权，逐位不变。
                    if use_s12:
                        assert self.surprise_wide_log_sd is not None and self.surprise_wide_lin_mult is not None
                        value, d_mix, gamma = lk.loglik_mix(
                            o,
                            pred,
                            r,
                            self.surprise_eps,
                            self.mu0[i],
                            self.surprise_wide_log_sd,
                            self.surprise_wide_lin_mult,
                        )
                        each[i] = value
                        w = float(self.weights[i])
                        total += w * value
                        if slopes:
                            slope = np.asarray(pred.slope, dtype=float)      # (n,): over the cells (likelihood's one shape)
                            if (
                                gamma == 0.0
                                and math.isfinite(value)
                                and np.all(np.isfinite(slope))
                                and lk.loglik(o, pred, r)[0] == -math.inf
                            ):
                                row = np.zeros(n, dtype=float)
                            else:
                                grad[k] += (w * d_mix) * slope
                                row_scale = float(self._sqrt_weights[i]) if gamma == 1.0 else math.sqrt(max(0.0, w * gamma))
                                row = row_scale * information_row(o, pred, r, slope, mode)
                            rows[k].append(row)
                    else:
                        value, d = lk.loglik(o, pred, r)
                        each[i] = value
                        total += value
                        if slopes:
                            slope = np.asarray(pred.slope, dtype=float)      # (n,): over the cells (likelihood's one shape)
                            grad[k] += d * slope
                            row = information_row(o, pred, r, slope, mode)
                            rows[k].append(row)
                    if slopes and track_pos_obs and o.kind == "continuous" and o.noise.family == "student_t" and r.kind == "value":
                        if student_t_positive_observed_is_zero(o, pred, r):
                            zero_curv_cnt += 1
                            if (
                                o.noise.on == "log"
                                and o.resolution is not None
                                and math.isfinite(float(r.value))
                                and float(r.value) <= 0.0
                                and np.all(np.isfinite(row))
                            ):
                                nonpos_log_cnt += 1
            if track_pos_obs:
                self.last_pos_obs_zero_curv_count = zero_curv_cnt
                self.last_pos_obs_nonpositive_log_reading_count = nonpos_log_cnt
            return each, total, grad, rows

        assert self.surprise_wide_log_sd is not None and self.surprise_wide_lin_mult is not None
        t_slots = [self.times.index(tk) for tk in self.T]
        state_cache: dict[int, lk.State] = {}

        def _state_at_slot(slot_idx: int) -> lk.State:
            st_cached = state_cache.get(slot_idx)
            if st_cached is None:
                t_val = self.times[slot_idx]
                st_cached = lk.State(
                    self.c,
                    ys[slot_idx],
                    present[slot_idx],
                    input_vector(self.c, self.inputs_at(t_val)),
                    slopes=slopes,
                    t=t_val,
                )
                state_cache[slot_idx] = st_cached
            return st_cached

        for k, t in enumerate(self.times):
            mine = [i for i, (_, ts, _) in enumerate(self.items) if ts is not None and ts == t]
            if not mine:
                continue
            st = _state_at_slot(k)
            for i in mine:
                o, _, r = self.items[i]
                pred = lk.predict(o, st)
                if not pred.ok:
                    self.problems.append(f"{o.id} @ {t:g} h: {pred.problem}")
                    continue
                value, d_mix, gamma = lk.loglik_mix(
                    o,
                    pred,
                    r,
                    self.surprise_eps,
                    self.mu0[i],
                    self.surprise_wide_log_sd,
                    self.surprise_wide_lin_mult,
                )
                each[i] = value
                w = float(self.weights[i])
                total += w * value
                if slopes:
                    slope = np.asarray(pred.slope, dtype=float)
                    if (
                        gamma == 0.0
                        and math.isfinite(value)
                        and np.all(np.isfinite(slope))
                        and lk.loglik(o, pred, r)[0] == -math.inf
                    ):
                        row = np.zeros(n, dtype=float)
                    else:
                        grad[k] += (w * d_mix) * slope
                        row_scale = float(self._sqrt_weights[i]) if gamma == 1.0 else math.sqrt(max(0.0, w * gamma))
                        row = row_scale * information_row(o, pred, r, slope, mode)
                    rows[k].append(row)
                if slopes and track_pos_obs and o.kind == "continuous" and o.noise.family == "student_t" and r.kind == "value":
                    if student_t_positive_observed_is_zero(o, pred, r):
                        zero_curv_cnt += 1
                        if (
                            o.noise.on == "log"
                            and o.resolution is not None
                            and math.isfinite(float(r.value))
                            and float(r.value) <= 0.0
                            and np.all(np.isfinite(row))
                        ):
                            nonpos_log_cnt += 1

        K = len(self.T)
        log_K = math.log(float(K))
        for i, (o, ts, r) in enumerate(self.items):
            if ts is not None:
                continue
            preds_k: list[lk.Prediction] = []
            failed_pred = False
            for tk, slot_k in zip(self.T, t_slots):
                st_k = _state_at_slot(slot_k)
                pred_k = lk.predict(o, st_k)
                if not pred_k.ok:
                    # 临时读法：约定第 9 节细则 5 第 2 款（829 行）在 T 全部 K 个时点上等权平均，未单列某时点预测算不出时能否跳过；
                    # 按不丢时点、不改分母 K 读作整条读数失效，记入 self.problems 且 each[i] 保持 -inf。
                    self.problems.append(f"{o.id} @ 时刻不明 (t={tk:g} h): {pred_k.problem}")
                    failed_pred = True
                    break
                preds_k.append(pred_k)
            if failed_pred:
                continue

            mu0_i = self.mu0[i]
            w = float(self.weights[i])
            if K == 1:
                pred_0 = preds_k[0]
                slot_0 = t_slots[0]
                value, d_mix_0, gamma_0 = lk.loglik_mix(
                    o,
                    pred_0,
                    r,
                    self.surprise_eps,
                    mu0_i,
                    self.surprise_wide_log_sd,
                    self.surprise_wide_lin_mult,
                )
                each[i] = value
                total += w * value
                if slopes:
                    slope_0 = np.asarray(pred_0.slope, dtype=float)
                    if (
                        gamma_0 == 0.0
                        and math.isfinite(value)
                        and np.all(np.isfinite(slope_0))
                        and lk.loglik(o, pred_0, r)[0] == -math.inf
                    ):
                        row_0 = np.zeros(n, dtype=float)
                    else:
                        grad[slot_0] += (w * d_mix_0) * slope_0
                        row_scale_0 = (
                            float(self._sqrt_weights[i])
                            if gamma_0 == 1.0
                            else math.sqrt(max(0.0, w * gamma_0))
                        )
                        row_0 = row_scale_0 * information_row(o, pred_0, r, slope_0, mode)
                    rows[slot_0].append(row_0)
                    if track_pos_obs and o.kind == "continuous" and o.noise.family == "student_t" and r.kind == "value":
                        if student_t_positive_observed_is_zero(o, pred_0, r):
                            zero_curv_cnt += 1
                            if (
                                o.noise.on == "log"
                                and o.resolution is not None
                                and math.isfinite(float(r.value))
                                and float(r.value) <= 0.0
                                and np.all(np.isfinite(row_0))
                            ):
                                nonpos_log_cnt += 1
                continue

            mix_active = o.kind == "continuous" and mu0_i is not None and self.surprise_eps > 0.0
            vals_k: list[float] = []
            model_vals_k: list[float] = []
            ds_k: list[float] = []
            for pred_k in preds_k:
                mv_k, d_k = lk.loglik(o, pred_k, r)
                mv_f = float(mv_k)
                model_vals_k.append(mv_f)
                ds_k.append(float(d_k))
                if mix_active:
                    vm_k, _, _ = lk.loglik_mix(
                        o,
                        pred_k,
                        r,
                        self.surprise_eps,
                        mu0_i,
                        self.surprise_wide_log_sd,
                        self.surprise_wide_lin_mult,
                    )
                    vals_k.append(float(vm_k))
                else:
                    vals_k.append(mv_f)

            if any(math.isnan(v) or math.isnan(mv) for v, mv in zip(vals_k, model_vals_k)):
                value = math.nan
                omegas = [math.nan] * K
            else:
                max_v = max(vals_k)
                if max_v == -math.inf:
                    value = -math.inf
                    omegas = [(1.0 - self.surprise_eps) / float(K) if mix_active else 1.0 / float(K)] * K
                elif max_v == math.inf:
                    value = math.inf
                    omegas = [math.nan] * K
                else:
                    exps = [math.exp(v - max_v) for v in vals_k]
                    sum_exps = float(math.fsum(exps))
                    ln_sum_mix = max_v + math.log(sum_exps)
                    value = ln_sum_mix - log_K
                    if not mix_active:
                        omegas = [e / sum_exps for e in exps]
                    else:
                        ln_1m_eps = math.log1p(-self.surprise_eps)
                        omegas = [
                            0.0 if mv == -math.inf else math.exp(ln_1m_eps + mv - ln_sum_mix)
                            for mv in model_vals_k
                        ]

            each[i] = value
            total += w * value
            if slopes:
                all_zero_pos_curv = True
                all_rows_finite = True
                for slot_k, pred_k, mv_k, d_k, omega_k in zip(t_slots, preds_k, model_vals_k, ds_k, omegas):
                    slope_k = np.asarray(pred_k.slope, dtype=float)
                    if mv_k == -math.inf and math.isfinite(value) and omega_k == 0.0 and np.all(np.isfinite(slope_k)):
                        # 临时读法：当某时点 p_{m,k}^{model} = 0（ln p_{m,k}^{model} = -inf）而总混合似然有限且状态导数有限时，
                        # 按 ((1 - eps) / sum_j p_{m,j}^{mix}) grad p_{m,k}^{model} -> 0 的精确极限取该时点梯度贡献 0 与全零曲率行，避免 0 * inf = NaN。
                        row_k = np.zeros(n, dtype=float)
                    else:
                        grad[slot_k] += (w * omega_k * d_k) * slope_k
                        scale_k = math.nan if math.isnan(omega_k) else math.sqrt(max(0.0, w * omega_k))
                        row_k = scale_k * information_row(o, pred_k, r, slope_k, mode)
                    rows[slot_k].append(row_k)
                    if track_pos_obs and o.kind == "continuous" and o.noise.family == "student_t" and r.kind == "value":
                        if not student_t_positive_observed_is_zero(o, pred_k, r):
                            all_zero_pos_curv = False
                        if not np.all(np.isfinite(row_k)):
                            all_rows_finite = False
                # 临时读法：约定 12.2 第 2 条（977、984 行）终点零曲率 student_t 条数与非正对数读数计数按「所见条数」计（每条最多计 1）：
                # 时刻不明未删失 student_t 所见在 T 全部时点正部观测信息均为 0（整条曲率清零）时 pos_obs_zero_curv_count += 1；
                # on: log 带 resolution 且 y <= 0 且各时点曲率行均有限时 pos_obs_nonpositive_log_reading_count += 1。
                if track_pos_obs and o.kind == "continuous" and o.noise.family == "student_t" and r.kind == "value":
                    if all_zero_pos_curv:
                        zero_curv_cnt += 1
                        if (
                            o.noise.on == "log"
                            and o.resolution is not None
                            and math.isfinite(float(r.value))
                            and float(r.value) <= 0.0
                            and all_rows_finite
                        ):
                            nonpos_log_cnt += 1

        if track_pos_obs:
            self.last_pos_obs_zero_curv_count = zero_curv_cnt
            self.last_pos_obs_nonpositive_log_reading_count = nonpos_log_cnt
        return each, total, grad, rows

    def __call__(self, ys: np.ndarray, present: np.ndarray) -> laplace.Reading:
        _, total, grad, rows = self.read(ys, present, CURVATURE_EXPECTED_FISHER)
        logp = -math.inf if self.problems else total
        return laplace.Reading(logp, grad, [np.array(r, dtype=float).reshape(-1, self.c.n) for r in rows])

    def each(self, ys: np.ndarray, present: np.ndarray) -> np.ndarray:
        """Every reading's own log-likelihood at one course, in the readings' order (values only, no slopes)."""
        return self.read(ys, present, CURVATURE_EXPECTED_FISHER, slopes=False)[0]

    def value(self, ys: np.ndarray, present: np.ndarray) -> float:
        """log p(findings | course) as ``__call__`` gives it, without slopes."""
        _, total, _, _ = self.read(ys, present, CURVATURE_EXPECTED_FISHER, slopes=False)
        return -math.inf if self.problems else total

    def subset(self, keep: Sequence[int]) -> "Findings":
        if self.weight_mode == WEIGHT_MODE_S12:
            return Findings(
                self.c,
                [self.readings[i] for i in keep],
                self.inputs_at,
                self.times,
                weight_mode=self.weight_mode,
                config=self._config,
                T=self.T,
                mu0=[self.mu0[i] for i in keep],
                _wide_skip_meta=[self._wide_skip_meta[i] for i in keep],
            )
        return Findings(
            self.c,
            [self.readings[i] for i in keep],
            self.inputs_at,
            self.times,
            weight_mode=self.weight_mode,
            config=self._config,
            T=self.T,
        )


def onset_time_prior(hz: D.Hazard, tr: D.Trajectory, offset: float = 0.0
                     ) -> Callable[[float], tuple[float, float, float]]:
    """t (fit clock) -> (ln λ_h(P_pre(t)), d/dt, -d²/dt²): the onset time's rate term (写法约定 7.1, q4 12-14: no
    survival term, so no t_from); the trajectory's clock is t + offset.  Before the trajectory's first sample P_pre is
    held at that sample (7.1, q4 第 4 条: 「在 [t_start,d, t_traj_start) 段保持 P_pre(t_traj_start) 不变，不报错」):
    the value there, slopes 0.  After its last sample: -inf (the fit counts the trial as failed)."""
    lo, hi = float(tr.t[0]), float(tr.t[-1])

    def prior(t: float) -> tuple[float, float, float]:
        s = t + offset
        if s < lo:
            return D.onset_log_rate(hz, tr, lo)[0], 0.0, 0.0
        if not s <= hi:
            return -math.inf, 0.0, 0.0
        value, d = D.onset_log_rate(hz, tr, s)
        h = DIFF * max(1.0, abs(s))
        a, b = max(lo, s - h), min(hi, s + h)
        d2 = (D.onset_log_rate(hz, tr, b)[1] - D.onset_log_rate(hz, tr, a)[1]) / (b - a)
        return value, d, -d2
    return prior


def intensity_prior(d: D.Disease, xi: float) -> tuple[float, float, float]:
    """(ln p(ξ), d/dξ, -d²/dξ²) of the disease's intensity distribution (7.1: normal or student_t)."""
    it = d.intensity
    z = (xi - it.mean) / it.sd
    if it.family == "normal":
        return it.logpdf(xi), -z / it.sd, 1.0 / it.sd ** 2
    nu = it.df
    return it.logpdf(xi), -(nu + 1.0) * z / (it.sd * (nu + z * z)), (nu + 1.0) * (nu - z * z) / (it.sd ** 2 * (nu + z * z) ** 2)


def lag_prior(d: D.Disease, dt: float) -> tuple[float, float, float]:
    """(ln p(Δt), d/dΔt, -d²/dΔt²) of the disease's onset_lag_h (7.1: lognormal(median_h, log_sd)); Δt <= 0: -inf."""
    if not dt > 0:
        return -math.inf, 0.0, 0.0
    s, z = d.lag.log_sd, math.log(dt) - math.log(d.lag.median_h)
    value = -math.log(dt) - math.log(s * math.sqrt(2.0 * math.pi)) - z * z / (2.0 * s * s)
    return value, -(1.0 + z / (s * s)) / dt, (1.0 / (s * s) - 1.0 - z / (s * s)) / (dt * dt)


class Onsets:
    """``laplace.Hypothesis``: onsets of listed disease instances, each with its own time prior.

    ``c`` is the system before any onset (``disease.compiled_for(dm, ())``).  ``lag`` (on by default, 7.1): also
    multiply in the onset_lag_h density of Δt = ``presented_at`` - t (case clock: presentation = 0 h); an onset at or
    after presentation has prior -inf (see the module text)."""

    def __init__(self, dm: D.DiseaseModel, c, instances: Sequence[tuple[str, str]],
                 time_priors: Sequence[Callable[[float], tuple[float, float, float]]],
                 lag: bool = True, presented_at: float = 0.0):
        self.dm, self.c = dm, c
        self.instances = tuple(instances)
        self.names = tuple(label or did for did, label in self.instances)
        self.time_priors = tuple(time_priors)
        self.lag, self.presented_at = lag, float(presented_at)
        self.log_symmetry = log_symmetry(did for did, _ in self.instances)
        self.problems: list[str] = []
        for did, _ in self.instances:
            d = dm.diseases.get(did)
            if d is None:
                self.problems.append(f"没有病 {did}")
            elif d.intensity.sd == 0:
                self.problems.append(f"{did}：强度分布 sd = 0，没有密度")
            elif lag and d.lag.log_sd == 0:
                self.problems.append(f"{did}：onset_lag_h 的 log_sd = 0，没有密度（lag 开着）")
        self.problems += [f"实例名 {n} 用了两次；同一个病起两次要给两个 label" for n in sorted(set(self.names))
                          if self.names.count(n) > 1]

    def flowing(self) -> list[int]:
        """Instances whose disease has fluxes (they change the system at their onset)."""
        return [k for k, (did, _) in enumerate(self.instances) if self.dm.diseases[did].fluxes]

    def system_all(self):
        """Every instance's fluxes in: its inputs are every input any system of a walk reads."""
        return D.compiled_for(self.dm, tuple(D.Onset(self.instances[k][0], 0.0, 0.0, self.names[k])
                                             for k in self.flowing()))

    def onsets(self, events: np.ndarray) -> tuple[integrate_sens.Onset, ...]:
        K = len(self.instances)
        t = [float(events[2 * k]) for k in range(K)]
        flowing = set(self.flowing())
        order = sorted(range(K), key=lambda k: (t[k], self.names[k], k))
        systems: dict[int, object] = {}
        active: tuple[D.Onset, ...] = ()
        for k in order:
            if k in flowing:
                active += (D.Onset(self.instances[k][0], t[k], float(events[2 * k + 1]), self.names[k]),)
                systems[k] = D.compiled_for(self.dm, active)
        out = []
        for k, (did, _) in enumerate(self.instances):
            xi, name = float(events[2 * k + 1]), self.names[k]
            reads = systems[k].inputs if k in systems else ()
            local = {D.local(D.LOCAL_TIME, name): (0.0, 1.0), D.local(D.LOCAL_INTENSITY, name): xi}
            inputs = {n: v for n, v in local.items() if n in reads}
            d_inputs = {n: (1.0, 0.0) for n in inputs if n.startswith(D.LOCAL_INTENSITY)}
            out.append(integrate_sens.Onset(t[k], xi, self.dm.diseases[did].on_onset, inputs=inputs, d_inputs=d_inputs,
                                            name=name, system=systems.get(k)))
        return tuple(out)

    def onset_log_prior(self, k: int, t: float) -> tuple[float, float, float]:
        """(ln p(instance k's onset at t), d/dt, -d²/dt²): its time prior times the presentation window Δt_pres
        (``presentation_window_h``, read from model_config.yaml: t6h 7.1 ln(Δt_pres · λ_h), 0.1) times the onset_lag_h density (7.1) when the lag is on; the
        onset-time part of ``log_prior`` (the intensity's and the symmetry's are the rest)."""
        lt, dt, it = self.time_priors[k](t)
        lt = lt + math.log(self.dm.model.config.model["presentation_window_h"])
        if self.lag:
            ll, dl, il = lag_prior(self.dm.diseases[self.instances[k][0]], self.presented_at - t)
            lt, dt, it = lt + ll, dt - dl, it + il       # Δt = presented_at - t: d/dt = -d/dΔt, d²/dt² = d²/dΔt²
        return lt, dt, it

    def log_mass(self, k: int, lo: float) -> float:
        """log ∫_lo^presented_at p(instance k's onset at t) dt of ``onset_log_prior`` (DESIGN §6: m_H of the pairs'
        bound, the mass of the prior the evidence integrates over a walk starting at ``lo``; the intensity prior is a
        normalised density and adds nothing)."""
        from .hypotheses import onset_log_mass
        return onset_log_mass(lambda t: self.onset_log_prior(k, t)[0], lo, self.presented_at)

    def log_prior(self, events: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        K = len(self.instances)
        g, info, total = np.zeros(2 * K), np.zeros((2 * K, 2 * K)), 0.0
        for k, (did, _) in enumerate(self.instances):
            d, t = self.dm.diseases[did], float(events[2 * k])
            lt, dt, it = self.onset_log_prior(k, t)
            lx, dx, ix = intensity_prior(d, float(events[2 * k + 1]))
            total += lt + lx
            g[2 * k], g[2 * k + 1] = dt, dx
            info[2 * k, 2 * k], info[2 * k + 1, 2 * k + 1] = it, ix
        return total - self.log_symmetry, g, info
