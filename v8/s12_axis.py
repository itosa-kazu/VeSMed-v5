"""写法约定 t6q 12.2 第 2 条: active-axis selection, 0-step linear estimate, and two-stage fixed-step strictly
positive-definite Gauss-Newton marginalization ln Z_ax (shared by H0, single-disease and dual-disease nodes).

- State-reading times & forward horizon (9, 12.1 第 1 条 line 903, 12.2 第 2 条 line 942): every finding uses
  t_m = t_m^obs - delay_h_m; t_obs,min = min_m t_m (t0 = 0.0 when empty); t_obs,max = max(t0, max_m t_m).
  t_init = min({t0 - lag_i} U {max(t_traj_start, t_obs,min), t0}), and each forward walk runs to t_obs,max.
- Domain-preserving C¹ injection Φ and chain factor D_Φ (12.2 第 2 条 lines 942-948): P_pre(t; z) = Φ(μ_pre(t),
  J_ax(t) z) and D_Φ(t; z) = diag(d_Φ,1, ..., d_Φ,N_x) with non-positive exponents (exact μ_pre and J_ax at z = 0).
  Used at all three injection sites: t_init state & sensitivity S0 = D_Φ(t_init; z) J_ax,act(t_init); held findings
  earlier than t_traj_start (6.2); and propensity at t_onset,i with gradient (D_Φ(t_onset,i; z) J_ax,act(t_onset,i))ᵀ
  ∇ ln λ (line 964).  INIT_OUT_OF_DOMAIN remains only as a fallback check if μ itself is non-finite / out of 1.2.
- Base integrand and active axes (12.2 第 2 条 lines 949-951): ln π̃_0(n) = F_n(0) + Σ_i [ln N(ũ_i; 0, 1) +
  ln p_std_int,d_i(ξ̃_i)].  On the chosen reference trajectory (P_H0 for H0; caller-selected reference node for k >= 1),
  b = J_ax(t0)ᵀ g_obs and A = J_ax(t0)ᵀ H_obs J_ax(t0) (using expected-Fisher curvature rows, line 951) select axes with
  A_jj >= active_axis_min_info or |b_j| >= active_axis_min_grad.  For k >= 1, ``marginalize_node`` requires explicit
  ``active`` (passing None raises ``AxisStop(ACTIVE_AXES_REQUIRED)``); H0 allows ``active=None`` and selects on P_H0
  (LOO 12.4 第 5 条 lines 1050-1054).
- Two-stage fixed-step GN (12.2 第 2 条 lines 952-970): d_ax = 0 gives ln Z^NL = F(0)
  (``stop_reason == "no_active_axes"``, line 955).  For d_ax >= 1, up to ``ax_gn_steps`` total rounds from z = 0
  (lines 956, 963), each round uses 1 forward walk carrying d_ax sensitivity columns to form exact gradient g_ax
  (line 964) and both strictly positive-definite precision matrices H = I + Σ (R_m S_ax)ᵀ (R_m S_ax) >= I (omitting
  propensity's second derivative, lines 957-958): ``H_fisher`` (expected-Fisher rows for all observation classes,
  line 959) and ``H_pos`` (positive-part observed information rows for uncensored continuous ``student_t`` readings,
  taking exact I_m = 0 zero row when ``on: log`` with ``resolution`` has reading y <= 0, and expected-Fisher rows for
  all other classes, lines 960-962).  Initial stage is ``"fisher"`` (line 965): compute q_rem^Fisher = ½ g_axᵀ
  H_Fisher⁻¹ g_ax; if <= ``ax_gn_switch_q_nats``, irreversibly switch in-round to ``"positive_observed"`` reusing the
  round's state, S_ax and g_ax without re-walking ODE, else halve α = 1, 1/2, ... up to ``ax_gn_backtrack_max`` trials
  along H_Fisher⁻¹ g_ax.  In stage ``"positive_observed"`` (line 966, including the switch round): compute q_rem = ½
  g_axᵀ H_pos⁻¹ g_ax; if <= ``ax_gn_tol_nats``, early-stop immediately (``stop_reason == "q_rem_tol"``), else halve
  along H_pos⁻¹ g_ax.  Either stage stops with ``stop_reason == "not_improved"`` (``early_stopped == True``) if no
  halving trial improves F.  When all ``ax_gn_steps`` updates ran (``stop_reason == "max_steps"``, line 967), the
  endpoint sensitivity walk has already evaluated z*; regardless of stopping stage or reason, endpoint completion
  (lines 967-969; H0 evidence line 970) always uses ``H_pos(z*)`` for q_rem(z*), ½ ln det H_pos(z*), ln Z_ax^NL and
  ``NodeResult.H_ax``, and records ``phase1_steps``, ``phase2_steps``, ``stop_reason``, ``stop_stage``,
  ``switch_round``, ``q_rem_star``, ``max_step_norm``, and ``pos_obs_zero_curv_count``.
- Scenarios A-E & clock-shift rounding rule (2.4, 12.2 第 5 条 lines 994-998): scenarios A-D (lines 994-996) use
  ``ode_rtol_acute``, ``s12_tol.atol`` on the 20-year deterministic start, ``own_jacobian=True``, and one combined
  ``ode_max_steps_acute`` budget across pre-t0 and post-t0 segments (z = 0 failure -> ``trial_invalid``; trial failure
  -> halving backtrack; downstream rollout scenario E at line 998).  Age-to-case clock shifts in ``_pre_t0_schedule``
  clamp endpoint overshoots <= 16 ε_mach max(|t0_age|, |t_ev_age|, 1.0) to that endpoint and apply there, and raise
  ``AxisStop(CLOCK_SHIFT_OUT_OF_INTERVAL)`` on larger overshoots (line 997).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np
from scipy import stats

from . import background, disease as D, integrate_sens, laplace_glue, model_config, ode_halt, s12_base, s12_tol, treatment
from .flux_compile import HOURS_PER_YEAR
from .flux_schema import CLOCK
from .integrate import Change

PRES_WINDOW = "presentation_window_h"
RTOL_ACUTE = "ode_rtol_acute"
ATOL_ZERO = "ode_atol_zero"
MAX_STEPS_ACUTE = "ode_max_steps_acute"
MIN_INFO = "active_axis_min_info"
MIN_GRAD = "active_axis_min_grad"
GN_STEPS = "ax_gn_steps"
GN_SWITCH_Q_NATS = "ax_gn_switch_q_nats"
GN_TOL_NATS = "ax_gn_tol_nats"
GN_BACKTRACK_MAX = "ax_gn_backtrack_max"

STATUS_OK = "ok"
TRIAL_INVALID = "trial_invalid"

STAGE_FISHER = "fisher"
STAGE_POSITIVE_OBSERVED = "positive_observed"

STOP_Q_REM_TOL = "q_rem_tol"
STOP_NOT_IMPROVED = "not_improved"
STOP_MAX_STEPS = "max_steps"
STOP_NO_ACTIVE_AXES = "no_active_axes"

OUTCOME_ACCEPTED = "accepted"
OUTCOME_NOT_IMPROVED = "not_improved"
OUTCOME_INVALID = "invalid"

INIT_OUT_OF_DOMAIN = "INIT_OUT_OF_DOMAIN"
PROPENSITY_OUT_OF_DOMAIN = "PROPENSITY_OUT_OF_DOMAIN"
PROPENSITY_NONFINITE = "PROPENSITY_NONFINITE"
OBSERVATION_INVALID = "OBSERVATION_INVALID"
SLOPES_NONFINITE = "SLOPES_NONFINITE"

CLOCK_SHIFT_OUT_OF_INTERVAL = "CLOCK_SHIFT_OUT_OF_INTERVAL"
ACTIVE_AXES_REQUIRED = "ACTIVE_AXES_REQUIRED"

_CLOCK_SHIFT_EPS_MULT = 16.0
_EPS_MACH = float(np.finfo(float).eps)


class AxisStop(Exception):
    """Named case-level stop in 12.2 axis evaluation (never swallowed as trial_invalid)."""

    def __init__(self, name: str, detail: str):
        self.name = str(name)
        self.detail = str(detail)
        super().__init__(f"{self.name}: {self.detail}")


# ----------------------------------------------------------- json helpers ---

def _json_num(v: float) -> float | None:
    f = float(v)
    return f if math.isfinite(f) else None


def _json_array(a: np.ndarray) -> list[Any]:
    arr = np.asarray(a)
    if arr.dtype == bool:
        return arr.tolist()
    if arr.ndim == 0:
        return [_json_num(float(arr))]
    if arr.ndim == 1:
        return [_json_num(float(x)) for x in arr.tolist()]
    return [_json_array(sub) for sub in arr]


# --------------------------------------------------------- config reading ---

@dataclass(frozen=True)
class _AxisConfig:
    dt_pres: float
    rtol: float
    atol_zero: float
    max_steps: int
    min_info: float
    min_grad: float
    gn_steps: int
    gn_switch_q_nats: float
    gn_tol_nats: float
    gn_backtrack_max: int


def _pos_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) > 0.0):
        raise ValueError(f"{key} 要是有限正实数，读到 {v!r}")
    return float(v)


def _pos_int(section: Mapping[str, Any], key: str) -> int:
    v = section[key]
    if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
        raise ValueError(f"{key} 要是正整数（int >= 1），读到 {v!r}")
    return int(v)


def _read_threshold_cfg(config: model_config.Config) -> tuple[float, float]:
    inf = config.inference
    return _pos_real(inf, MIN_INFO), _pos_real(inf, MIN_GRAD)


def _read_config(config: model_config.Config) -> _AxisConfig:
    inf = config.inference
    mod = config.model
    return _AxisConfig(
        dt_pres=_pos_real(mod, PRES_WINDOW),
        rtol=_pos_real(inf, RTOL_ACUTE),
        atol_zero=_pos_real(inf, ATOL_ZERO),
        max_steps=_pos_int(inf, MAX_STEPS_ACUTE),
        min_info=_pos_real(inf, MIN_INFO),
        min_grad=_pos_real(inf, MIN_GRAD),
        gn_steps=_pos_int(inf, GN_STEPS),
        gn_switch_q_nats=_pos_real(inf, GN_SWITCH_Q_NATS),
        gn_tol_nats=_pos_real(inf, GN_TOL_NATS),
        gn_backtrack_max=_pos_int(inf, GN_BACKTRACK_MAX),
    )


# ------------------------------------------------------------ data types ---

@dataclass(frozen=True)
class Instance:
    """One disease instance of a hypothesis node in standardized coordinates (12.2 第 1 条)."""
    disease_id: str
    u_tilde: float
    xi_tilde: float

    def to_dict(self) -> dict[str, Any]:
        return {"disease_id": self.disease_id, "u_tilde": _json_num(self.u_tilde), "xi_tilde": _json_num(self.xi_tilde)}


@dataclass(frozen=True)
class ActiveAxes:
    """Selected active-axis subset and the t0 projected observation gradient b and curvature A (12.2 第 2 条)."""
    all_axes: tuple[str, ...]
    indices: tuple[int, ...]
    axes: tuple[str, ...]
    b: np.ndarray
    A: np.ndarray

    @property
    def d_ax(self) -> int:
        return len(self.indices)

    def to_dict(self) -> dict[str, Any]:
        return {
            "all_axes": list(self.all_axes),
            "indices": list(self.indices),
            "axes": list(self.axes),
            "d_ax": self.d_ax,
            "b": _json_array(self.b),
            "A": _json_array(self.A),
        }


@dataclass
class NodeTrajectory:
    """State course at the findings' state times on the case clock (nan where absent)."""
    t_init: float
    t_end: float
    times: np.ndarray
    y: np.ndarray
    present: np.ndarray

    def point(self, t: float) -> s12_base.Point:
        tf = float(t)
        matches = np.flatnonzero(self.times == tf)
        if not len(matches):
            raise KeyError(f"轨迹里没有时刻 t = {tf!r}")
        k = int(matches[0])
        return s12_base.Point(tf, self.y[k].copy(), self.present[k].copy(), None, False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "t_init": _json_num(self.t_init),
            "t_end": _json_num(self.t_end),
            "times": _json_array(self.times),
            "y": _json_array(self.y),
            "present": _json_array(self.present),
        }


@dataclass
class ZeroResult:
    """z_ax = 0 pure-state node evaluation for F_n(0) and ln π̃_0(n) (12.2 第 2 条 lines 949-950)."""
    valid: bool
    status: str
    t_init: float
    f0: float
    ln_std_prior: float
    ln_pi0: float
    trajectory: NodeTrajectory | None
    stats: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": bool(self.valid),
            "status": self.status,
            "t_init": _json_num(self.t_init),
            "f0": _json_num(self.f0),
            "ln_std_prior": _json_num(self.ln_std_prior),
            "ln_pi0": _json_num(self.ln_pi0),
            "trajectory": None if self.trajectory is None else self.trajectory.to_dict(),
            "stats": dict(self.stats),
        }


@dataclass(frozen=True)
class LinearEstimate:
    """0-step linear estimate Δ_ax^act, ln Z_ax^lin and ln π̃_lin (12.2 第 2 条 line 951)."""
    delta_act: float
    ln_z_lin: float
    ln_pi_lin: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "delta_act": _json_num(self.delta_act),
            "ln_z_lin": _json_num(self.ln_z_lin),
            "ln_pi_lin": _json_num(self.ln_pi_lin),
        }


@dataclass
class NodeResult:
    """Two-stage fixed-step GN active-axis marginalization output for one hypothesis node (12.2 第 2 条 lines 941-970)."""
    valid: bool
    status: str
    t_init: float
    f0: float
    ln_std_prior: float
    ln_pi0: float
    delta_act: float
    ln_z_lin: float
    ln_pi_lin: float
    f_star: float
    ln_z_nl: float
    ln_pi_marg: float
    active: ActiveAxes | None
    z_star: np.ndarray
    H_ax: np.ndarray
    g_ax: np.ndarray
    grad_norm: float
    rounds: list[dict[str, Any]]
    trajectory: NodeTrajectory | None
    stats: dict[str, Any]

    def z_full(self) -> np.ndarray:
        if self.active is None:
            return np.zeros(0, dtype=float)
        out = np.zeros(len(self.active.all_axes), dtype=float)
        if self.active.d_ax > 0 and len(self.z_star) == self.active.d_ax:
            out[list(self.active.indices)] = self.z_star
        return out

    def cov_cholesky(self) -> np.ndarray:
        """Lower-triangular L with L Lᵀ = H_ax(z*)⁻¹ (12.4 第 5 条 line 1047 posterior sampling;
        按 12.2 第 2 条第 3 款（967 行）读作 H_pos(z*))."""
        # 按 12.2 第 2 条第 3 款（967 行）读作 H_pos(z*)（主轴件交回的终点精度矩阵 self.H_ax 即 H_pos(z*)）
        d = self.H_ax.shape[0]
        if d == 0:
            return np.zeros((0, 0), dtype=float)
        R = np.linalg.cholesky(self.H_ax)
        inv_r = np.linalg.solve(R, np.eye(d, dtype=float))
        cov = inv_r.T @ inv_r
        cov = 0.5 * (cov + cov.T)
        return np.linalg.cholesky(cov)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": bool(self.valid),
            "status": self.status,
            "t_init": _json_num(self.t_init),
            "f0": _json_num(self.f0),
            "ln_std_prior": _json_num(self.ln_std_prior),
            "ln_pi0": _json_num(self.ln_pi0),
            "delta_act": _json_num(self.delta_act),
            "ln_z_lin": _json_num(self.ln_z_lin),
            "ln_pi_lin": _json_num(self.ln_pi_lin),
            "f_star": _json_num(self.f_star),
            "ln_z_nl": _json_num(self.ln_z_nl),
            "ln_pi_marg": _json_num(self.ln_pi_marg),
            "active": None if self.active is None else self.active.to_dict(),
            "z_star": _json_array(self.z_star),
            "H_ax": _json_array(self.H_ax),
            "g_ax": _json_array(self.g_ax),
            "grad_norm": _json_num(self.grad_norm),
            "rounds": list(self.rounds),
            "trajectory": None if self.trajectory is None else self.trajectory.to_dict(),
            "stats": dict(self.stats),
        }


# ------------------------------------------------- inputs & findings glue ---

def case_inputs_at(base: s12_base.PreBase, t: float) -> dict[str, Any]:
    """Inputs on ``base.c`` at case-clock hour ``t`` (6.2: held at t_traj_start before it; bg.* held at t0 after it)."""
    tf = float(t)
    if tf >= 0.0:
        return treatment.after_presentation(base.c, base.sch, base.plan, tf)
    tw = max(base.sch.t_start, base.t_end + tf)
    return base.sch.inputs_at(base.c, tw)


def make_findings(
    base: s12_base.PreBase,
    readings: Sequence[tuple[Any, float | None, Any, str | None]],
    config: model_config.Config | None = None,
    *,
    T: Sequence[float] | None = None,
) -> laplace_glue.Findings:
    """``laplace_glue.Findings`` wired to ``base``'s deterministic input schedule on the case clock (t6r 第 9 节细则 5/7)."""
    # 临时读法：make_findings 是新路（s12）专用入口，固定明写 weight_mode=WEIGHT_MODE_S12；
    # 调用方显式传 config 时读该 config，未显式传时读 pre_base 挂在 base.config 上的 Config（两者均无则报错停下，不留任何默认数）。
    cfg = base.config if config is None else config
    if cfg is None:
        raise ValueError("make_findings 缺少 Config（须传 config 或由 pre_base 在 base.config 上挂入 model_config.Config）")
    return laplace_glue.Findings(
        base.c,
        readings,
        inputs_at=lambda t: case_inputs_at(base, t),
        weight_mode=laplace_glue.WEIGHT_MODE_S12,
        config=cfg,
        T=T,
        at_t0=base.at_t0,
    )


def _obs_state_times(findings: laplace_glue.Findings) -> list[float]:
    """Sorted unique state-reading times needed to evaluate ``findings`` (9, 12.1 line 918, 12.2 line 957, 12.4 line 1067)."""
    # 临时读法：当评价集合含时刻不明所见（含留一法 / subset 后 Findings.T 保留原完整评价时刻网格，约定 12.4 第 5 条 1067 行）时，
    # 节点积分起止与状态切片输出覆盖 findings.T 全部时刻，确保每个 t_k in T 均有精确状态与前向灵敏度 S_ax(t_k)；无时刻不明所见时与改前逐位相同。
    timed = {float(ts) for _, ts, _ in findings.items if ts is not None}
    if any(ts is None for _, ts, _ in findings.items):
        timed |= {float(t) for t in findings.T}
    return sorted(timed)


def _obs_max_time(obs_ts: Sequence[float]) -> float:
    """12.1 第 1 条 line 903: t_obs,max = max(t0, max_m t_m) on the case clock (t0 = 0.0 when empty)."""
    return float(max(0.0, max(obs_ts))) if obs_ts else 0.0


def init_time(base: s12_base.PreBase, dm: D.DiseaseModel, instances: Sequence[Instance],
              findings: laplace_glue.Findings) -> float:
    """12.2 第 2 条 line 942: t_init = min({t0 - lag_i} U {max(t_traj_start, t_obs,min), t0}), t0 = 0.0."""
    obs_ts = _obs_state_times(findings)
    t_obs_min = obs_ts[0] if obs_ts else 0.0
    candidates = [max(base.t_traj_start, t_obs_min), 0.0]
    for inst in instances:
        if inst.disease_id not in dm.diseases:
            raise ValueError(f"没有病 {inst.disease_id!r}")
        d = dm.diseases[inst.disease_id]
        lag_h = d.lag.median_h * math.exp(d.lag.log_sd * float(inst.u_tilde))
        candidates.append(-lag_h)
    return float(min(candidates))


# ---------------------------------------------- standardized priors & pi0 ---

def std_prior_logpdf(dm: D.DiseaseModel, instances: Sequence[Instance]) -> float:
    """Σ_{i=1}^k [ln N(ũ_i; 0, 1) + ln p_std_int,d_i(ξ̃_i)] (12.2 第 1 条 lines 939-940; 0.0 for H0)."""
    total = 0.0
    for inst in instances:
        if inst.disease_id not in dm.diseases:
            raise ValueError(f"没有病 {inst.disease_id!r}")
        d = dm.diseases[inst.disease_id]
        u = float(inst.u_tilde)
        xt = float(inst.xi_tilde)
        ln_u = -0.5 * math.log(2.0 * math.pi) - 0.5 * u * u
        it = d.intensity
        if it.family == "normal":
            ln_xi = -0.5 * math.log(2.0 * math.pi) - 0.5 * xt * xt
        else:
            ln_xi = float(stats.t.logpdf(xt, df=it.df))
        total += ln_u + ln_xi
    return float(total)


def log_pi0(f0: float, dm: D.DiseaseModel, instances: Sequence[Instance]) -> float:
    """12.2 第 2 条 lines 949-950: ln π̃_0(n) = F_n(0) + Σ_i [ln N(ũ_i; 0, 1) + ln p_std_int,d_i(ξ̃_i)]."""
    prior = std_prior_logpdf(dm, instances)
    if not math.isfinite(float(f0)):
        return -math.inf
    return float(f0) + prior


# ---------------------------------------- active-axis filter & 0-step gain ---

def _quadratic_metrics(g: np.ndarray, H: np.ndarray) -> tuple[np.ndarray, float, float, float]:
    """Solve H dz = g via Cholesky of H >= I and return (dz, q_rem, half_logdet_H, gain) where
    q_rem = ½ gᵀ H⁻¹ g (12.2 第 2 条 lines 965-966), half_logdet_H = ½ ln det H, and gain = q_rem − half_logdet_H."""
    d = len(g)
    if d == 0:
        return np.zeros(0, dtype=float), 0.0, 0.0, 0.0
    H_sym = 0.5 * (H + H.T)
    L = np.linalg.cholesky(H_sym)
    y = np.linalg.solve(L, g)
    dz = np.linalg.solve(L.T, y)
    q_rem = 0.5 * float(y @ y)
    half_logdet = float(np.sum(np.log(np.diag(L))))
    gain = q_rem - half_logdet
    return dz, q_rem, half_logdet, gain


def _quadratic_closure(g: np.ndarray, H: np.ndarray) -> tuple[np.ndarray, float]:
    """Solve H dz = g and return (dz, ½ gᵀ H⁻¹ g − ½ ln det H) via Cholesky of H >= I."""
    dz, _, _, gain = _quadratic_metrics(g, H)
    return dz, gain


def delta_ax_gain(b_act: np.ndarray, A_act: np.ndarray) -> float:
    """12.2 第 2 条 line 951: Δ_ax^act = ½ bᵀ(I + A)⁻¹b − ½ ln det(I + A); 0.0 when d_ax = 0."""
    b = np.asarray(b_act, dtype=float)
    d = len(b)
    if d == 0:
        return 0.0
    A = np.asarray(A_act, dtype=float).reshape(d, d)
    _, gain = _quadratic_closure(b, np.eye(d, dtype=float) + A)
    return gain


def active_from_obs(J_t0: np.ndarray, all_axes: Sequence[str], g_obs: np.ndarray, H_obs: np.ndarray,
                    config: model_config.Config) -> ActiveAxes:
    """12.2 第 2 条 line 951: b = Jᵀ g_obs, A = Jᵀ H_obs J; active where A_jj >= min_info or |b_j| >= min_grad."""
    min_info, min_grad = _read_threshold_cfg(config)
    axes_tuple = tuple(all_axes)
    n_ax = len(axes_tuple)
    J = np.asarray(J_t0, dtype=float)
    n_cells = J.shape[0]
    if J.shape != (n_cells, n_ax):
        raise ValueError(f"J_t0 形状要是 ({n_cells}, {n_ax})，读到 {J.shape}")
    g = np.asarray(g_obs, dtype=float).reshape(n_cells)
    H = np.asarray(H_obs, dtype=float).reshape(n_cells, n_cells)
    b = J.T @ g
    A = J.T @ H @ J
    A = 0.5 * (A + A.T)
    diag = np.diag(A)
    picked = tuple(j for j in range(n_ax) if float(diag[j]) >= min_info or abs(float(b[j])) >= min_grad)
    return ActiveAxes(axes_tuple, picked, tuple(axes_tuple[j] for j in picked), b, A)


def _read_obs_on_trajectory(c, trajectory: NodeTrajectory, findings: laplace_glue.Findings
                            ) -> tuple[bool, float, np.ndarray, np.ndarray, str, list[str]]:
    """Evaluate ``findings`` on ``trajectory`` with expected-Fisher slopes (12.2 第 2 条 line 951):
    (ok, logp, g_obs_total, R_obs_all, reason, details)."""
    n = c.n
    T_f = len(findings.times)
    ys = np.zeros((T_f, n), dtype=float)
    pr = np.zeros((T_f, n), dtype=bool)
    slot_of = {float(t): k for k, t in enumerate(findings.times)}
    obs_ts = _obs_state_times(findings)
    for ts in obs_ts:
        pt = trajectory.point(ts)
        k = slot_of[ts]
        ys[k] = np.where(pt.present, pt.y, 0.0)
        pr[k] = pt.present
    _, total, grad, rows = findings.read(ys, pr, laplace_glue.CURVATURE_EXPECTED_FISHER, slopes=True)
    if findings.problems or not math.isfinite(float(total)):
        return (False, -math.inf, np.zeros(n), np.zeros((0, n)), OBSERVATION_INVALID,
                list(findings.problems) or [f"观测总对数似然非有限: {total!r}"])
    g_total = np.zeros(n, dtype=float)
    row_blocks: list[np.ndarray] = []
    for ts in obs_ts:
        k = slot_of[ts]
        if not np.all(np.isfinite(grad[k])):
            return False, -math.inf, np.zeros(n), np.zeros((0, n)), SLOPES_NONFINITE, ["观测梯度非有限"]
        g_total += grad[k]
        for r in rows[k]:
            arr = np.asarray(r, dtype=float).reshape(1, n)
            if not np.all(np.isfinite(arr)):
                return (
                    False,
                    -math.inf,
                    np.zeros(n),
                    np.zeros((0, n)),
                    SLOPES_NONFINITE,
                    ["观测 Fisher 曲率行非有限（expected_fisher）"],
                )
            row_blocks.append(arr)
    R_all = np.vstack(row_blocks) if row_blocks else np.zeros((0, n), dtype=float)
    if not np.all(np.isfinite(g_total)):
        return False, -math.inf, np.zeros(n), np.zeros((0, n)), SLOPES_NONFINITE, ["总观测梯度非有限"]
    return True, float(total), g_total, R_all, "", []


def select_active(base: s12_base.PreBase, trajectory: NodeTrajectory, findings: laplace_glue.Findings,
                  config: model_config.Config) -> ActiveAxes | None:
    """Select active axes on a given reference trajectory over ``findings`` (None when findings fail there)."""
    _read_threshold_cfg(config)
    ok, _, g_total, R_all, _, _ = _read_obs_on_trajectory(base.c, trajectory, findings)
    if not ok:
        return None
    return active_from_obs(base.at_t0.J, base.axes, g_total, R_all.T @ R_all, config)


def _h0_reference_trajectory(base: s12_base.PreBase, findings: laplace_glue.Findings) -> NodeTrajectory:
    """P_H0(t_m) from ``PreBase.p_h0`` across ``findings``'s state times (line 903, line 951, 12.4 line 1051)."""
    obs_ts = _obs_state_times(findings)
    t_obs_min = obs_ts[0] if obs_ts else 0.0
    t_init = float(min(max(base.t_traj_start, t_obs_min), 0.0))
    t_end = _obs_max_time(obs_ts)
    if not obs_ts:
        return NodeTrajectory(t_init, t_end, np.zeros(0, dtype=float),
                              np.zeros((0, base.c.n), dtype=float), np.zeros((0, base.c.n), dtype=bool))
    pts = [base.p_h0(ts) for ts in obs_ts]
    ys = np.stack([p.y.copy() for p in pts], axis=0)
    prs = np.stack([p.present.copy() for p in pts], axis=0)
    return NodeTrajectory(t_init, t_end, np.array(obs_ts, dtype=float), ys, prs)


def select_active_h0(base: s12_base.PreBase, findings: laplace_glue.Findings,
                     config: model_config.Config) -> ActiveAxes | None:
    """Select active axes for H0 on P_H0 over ``findings`` (12.2 第 2 条 line 951, 12.4 第 5 条 line 1051)."""
    _read_threshold_cfg(config)
    traj = _h0_reference_trajectory(base, findings)
    return select_active(base, traj, findings, config)


def linear_estimate(base: s12_base.PreBase, zero: ZeroResult, findings: laplace_glue.Findings,
                    active: ActiveAxes) -> LinearEstimate | None:
    """0-step linear estimate (Δ_ax^act, ln Z_ax^lin, ln π̃_lin) on a valid ``ZeroResult`` (zero extra ODEs)."""
    if not zero.valid or zero.trajectory is None:
        return None
    if active.d_ax == 0:
        return LinearEstimate(0.0, zero.f0, zero.ln_pi0)
    ok, _, g_total, R_all, _, _ = _read_obs_on_trajectory(base.c, zero.trajectory, findings)
    if not ok:
        return None
    J_act = base.at_t0.J[:, list(active.indices)]
    b_act = J_act.T @ g_total
    RJ = R_all @ J_act
    A_act = 0.5 * (RJ.T @ RJ + (RJ.T @ RJ).T)
    gain = delta_ax_gain(b_act, A_act)
    return LinearEstimate(gain, zero.f0 + gain, zero.ln_pi0 + gain)


# -------------------------------------------- node context & forward walk ---

def _normalize_active(base: s12_base.PreBase,
                      given: ActiveAxes | Sequence[int] | Sequence[str]) -> tuple[int, ...]:
    if isinstance(given, ActiveAxes):
        if tuple(given.all_axes) != tuple(base.axes):
            raise ValueError(f"ActiveAxes 的主轴表与 PreBase 不一致：{given.all_axes} vs {base.axes}")
        return tuple(int(i) for i in given.indices)
    name_to_idx = {a: i for i, a in enumerate(base.axes)}
    indices: list[int] = []
    for item in given:
        if isinstance(item, str):
            if item not in name_to_idx:
                raise ValueError(f"未知主轴名 {item!r}")
            idx = name_to_idx[item]
        elif isinstance(item, (int, np.integer)) and not isinstance(item, bool):
            idx = int(item)
            if not (0 <= idx < len(base.axes)):
                raise ValueError(f"主轴下标 {idx} 越界（共 {len(base.axes)} 条）")
        else:
            raise ValueError(f"活跃主轴项只收下标或名字，读到 {item!r}")
        if idx in indices:
            raise ValueError(f"活跃主轴重复：{base.axes[idx]!r}")
        indices.append(idx)
    return tuple(indices)


@dataclass
class _NodeContext:
    base: s12_base.PreBase
    dm: D.DiseaseModel
    cfg: _AxisConfig
    atol: np.ndarray
    instances: tuple[Instance, ...]
    ln_std_prior: float
    onset_times: tuple[float, ...]
    xis: tuple[float, ...]
    onset_points: tuple[s12_base.Point, ...]
    hazards: tuple[D.Hazard, ...]
    onset_inputs: tuple[dict[str, float], ...]
    disease_onsets: tuple[integrate_sens.Onset, ...]
    active_d_onsets: tuple[D.Onset, ...]
    c_all: Any
    findings: laplace_glue.Findings
    obs_times: tuple[float, ...]
    slot_of: dict[float, int]
    t_init: float
    t_stop: float
    pt_init: s12_base.Point


def _build_context(base: s12_base.PreBase, dm: D.DiseaseModel, config: model_config.Config,
                   instances: Sequence[Instance], findings: laplace_glue.Findings) -> _NodeContext:
    cfg = _read_config(config)
    y_ref, _, _, _, start_probs = s12_base.start_state(base.c, dm.model.loaded.schema)
    if start_probs:
        raise s12_base.BaseStop("setup", start_probs, None)
    atol = s12_tol.atol(base.c, y_ref, cfg.rtol, cfg.atol_zero)
    inst_tuple = tuple(instances)
    ln_prior = std_prior_logpdf(dm, inst_tuple)

    counts: dict[str, int] = {}
    for inst in inst_tuple:
        counts[inst.disease_id] = counts.get(inst.disease_id, 0) + 1
    seen: dict[str, int] = {}
    pairs: list[tuple[str, str]] = []
    onset_times: list[float] = []
    xis: list[float] = []
    onset_points: list[s12_base.Point] = []
    hazards: list[D.Hazard] = []
    onset_inputs: list[dict[str, float]] = []

    for inst in inst_tuple:
        did = inst.disease_id
        seen[did] = seen.get(did, 0) + 1
        label = f"{did}#{seen[did]}" if counts[did] > 1 else ""
        pairs.append((did, label))
        d = dm.diseases[did]
        lag_h = d.lag.median_h * math.exp(d.lag.log_sd * float(inst.u_tilde))
        t_on = -lag_h
        xi = d.intensity.mean + d.intensity.sd * float(inst.xi_tilde)
        onset_times.append(float(t_on))
        xis.append(float(xi))
        onset_points.append(base.mu_pre(float(t_on)))
        hz = D.Hazard(d, base.c.cells)
        hazards.append(hz)
        tw_on = max(base.sch.t_start, base.t_end + float(t_on))
        onset_inputs.append({
            n: (base.sch.ref_age + tw_on / HOURS_PER_YEAR if n == CLOCK else base.sch.value(n, tw_on))
            for n in hz.input_names()
        })

    if inst_tuple:
        hyp = laplace_glue.Onsets(dm, base.c, pairs, [lambda t: (0.0, 0.0, 0.0)] * len(inst_tuple),
                                  lag=False, presented_at=0.0)
        if hyp.problems:
            raise ValueError("；".join(hyp.problems))
        events = np.array([v for pair in zip(onset_times, xis) for v in pair], dtype=float)
        disease_onsets = hyp.onsets(events)
        c_all = hyp.system_all()
        active_d = tuple(D.Onset(did, onset_times[k], xis[k], label or did)
                         for k, (did, label) in enumerate(pairs))
    else:
        disease_onsets = ()
        c_all = base.c
        active_d = ()

    obs_ts = tuple(_obs_state_times(findings))
    t_obs_min = obs_ts[0] if obs_ts else 0.0
    t_init = float(min(onset_times + [max(base.t_traj_start, t_obs_min), 0.0]))
    pt_init = base.mu_pre(t_init)
    t_stop = _obs_max_time(obs_ts)
    slot_of = {float(t): k for k, t in enumerate(findings.times)}

    return _NodeContext(
        base=base,
        dm=dm,
        cfg=cfg,
        atol=atol,
        instances=inst_tuple,
        ln_std_prior=ln_prior,
        onset_times=tuple(onset_times),
        xis=tuple(xis),
        onset_points=tuple(onset_points),
        hazards=tuple(hazards),
        onset_inputs=tuple(onset_inputs),
        disease_onsets=disease_onsets,
        active_d_onsets=active_d,
        c_all=c_all,
        findings=findings,
        obs_times=obs_ts,
        slot_of=slot_of,
        t_init=t_init,
        t_stop=t_stop,
        pt_init=pt_init,
    )


@dataclass
class _EvalOut:
    ok: bool
    F: float
    g_ax: np.ndarray | None
    H_fisher: np.ndarray | None
    H_pos: np.ndarray | None
    g_obs: np.ndarray | None
    R_obs: np.ndarray | None
    trajectory: NodeTrajectory | None
    reason: str
    details: list[str]
    walk_record: dict[str, Any]
    obs_ll: np.ndarray | None = None
    pos_obs_nonpositive_log_reading_count: int = 0
    pos_obs_zero_curv_count: int | None = None


def _phi_inject(c: Any, mu: np.ndarray, present: np.ndarray, delta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """12.2 第 2 条 lines 942-948: domain-preserving C¹ injection P = Φ(μ, δ) and diagonal factor d_Φ = ∂P/∂δ."""
    n = c.n
    P = np.zeros(n, dtype=float)
    d_phi = np.zeros(n, dtype=float)
    scale = c.scale
    domain = c.domain
    with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
        for i in range(n):
            if not present[i]:
                continue
            m_i = float(mu[i])
            del_i = float(delta[i])
            if not math.isfinite(m_i):
                P[i] = m_i
                d_phi[i] = math.nan
                continue
            if not math.isfinite(del_i):
                P[i] = del_i
                d_phi[i] = math.nan
                continue
            if scale[i] != 0 or domain[i] == 0:
                P[i] = m_i + del_i
                d_phi[i] = 1.0
            elif domain[i] == 1:
                if m_i < 0.0:
                    P[i] = m_i
                    d_phi[i] = math.nan
                elif del_i >= 0.0:
                    P[i] = m_i + del_i
                    d_phi[i] = 1.0
                elif m_i > 0.0:
                    e = float(np.exp(del_i / m_i))
                    P[i] = m_i * e
                    d_phi[i] = e
                else:
                    P[i] = 0.0
                    d_phi[i] = 0.0
            elif domain[i] == 2:
                if m_i < 0.0 or m_i > 1.0:
                    P[i] = m_i
                    d_phi[i] = math.nan
                elif del_i == 0.0:
                    P[i] = m_i
                    d_phi[i] = 1.0
                elif del_i < 0.0:
                    if m_i > 0.0:
                        e = float(np.exp(del_i / m_i))
                        P[i] = m_i * e
                        d_phi[i] = e
                    else:
                        P[i] = 0.0
                        d_phi[i] = 0.0
                else:
                    if m_i < 1.0:
                        rem = 1.0 - m_i
                        e = float(np.exp(-del_i / rem))
                        P[i] = 1.0 - rem * e
                        d_phi[i] = e
                    else:
                        P[i] = 1.0
                        d_phi[i] = 0.0
            else:
                raise ValueError(f"未知 domain 编码 {int(domain[i])}")
    return P, d_phi


def _shift_event_time(t_ev_age: float, t0_age: float, t_lo: float, t_hi: float, event_desc: str) -> float:
    """12.2 第 5 条 line 997: shift age-clock event time to case clock [t_lo, t_hi]; clamp rounding within
    16 * eps_mach * max(|t0_age|, |t_ev_age|, 1.0), raise ``AxisStop(CLOCK_SHIFT_OUT_OF_INTERVAL)`` beyond."""
    ev_f = float(t_ev_age)
    t0_f = float(t0_age)
    t_case = float(ev_f - t0_f)
    tol = _CLOCK_SHIFT_EPS_MULT * _EPS_MACH * max(abs(t0_f), abs(ev_f), 1.0)
    if not (math.isfinite(t_case) and math.isfinite(tol)):
        raise AxisStop(
            CLOCK_SHIFT_OUT_OF_INTERVAL,
            f"事件 {event_desc}（年龄钟 {ev_f!r} h，t0 = {t0_f!r} h）换算值 {t_case!r} h 非有限"
            f"（区间端点 [{t_lo!r}, {t_hi!r}] h，超出量 inf，容许量 {tol!r} h）",
        )
    if t_case < t_lo:
        overshoot = float(t_lo - t_case)
        if overshoot <= tol:
            return float(t_lo)
        raise AxisStop(
            CLOCK_SHIFT_OUT_OF_INTERVAL,
            f"事件 {event_desc}（年龄钟 {ev_f!r} h）换算值 {t_case!r} h 越过前推区间左端点 {t_lo!r} h："
            f"超出量 {overshoot:.16g} h > 容许量 {tol:.16g} h（约定 12.2 第 5 条）",
        )
    if t_case > t_hi:
        overshoot = float(t_case - t_hi)
        if overshoot <= tol:
            return float(t_hi)
        raise AxisStop(
            CLOCK_SHIFT_OUT_OF_INTERVAL,
            f"事件 {event_desc}（年龄钟 {ev_f!r} h）换算值 {t_case!r} h 越过前推区间右端点 {t_hi!r} h："
            f"超出量 {overshoot:.16g} h > 容许量 {tol:.16g} h（约定 12.2 第 5 条）",
        )
    return t_case


def _pre_t0_schedule(ctx: _NodeContext, t_pre_end: float
                     ) -> tuple[dict[str, Any], tuple[Change, ...], tuple[integrate_sens.Onset, ...]]:
    """Inputs, changes and background + disease onsets on the case clock for [t_init, t_pre_end] (t_pre_end <= 0)."""
    base = ctx.base
    sch = base.sch
    c_all = ctx.c_all
    t_end = base.t_end
    t_init = ctx.t_init

    if t_init < base.t_traj_start:
        raw_start = sch.inputs_at(c_all, sch.t_start)
        inputs0 = {n: ((v[0], 0.0) if isinstance(v, tuple) else v) for n, v in raw_start.items()}
    else:
        inputs0 = sch.inputs_at(c_all, t_end + t_init)

    ch_list: list[Change] = []
    if t_init < base.t_traj_start < t_pre_end:
        raw_start = sch.inputs_at(c_all, sch.t_start)
        moving = {n: v for n, v in raw_start.items() if isinstance(v, tuple) and v[1] != 0.0}
        if moving:
            ch_list.append(Change(base.t_traj_start, inputs=moving))

    tw_a = max(sch.t_start, t_end + t_init)
    tw_b = t_end + t_pre_end
    if tw_b > tw_a:
        for ch in sch.changes(c_all, tw_a, tw_b):
            names = ", ".join(sorted(ch.inputs) or sorted(ch.seeds)) or "(空)"
            tc = _shift_event_time(ch.t, t_end, t_init, t_pre_end, f"输入跳变 {names}")
            ch_list.append(Change(tc, inputs=ch.inputs, seeds=ch.seeds))

    # Jumps at sch.t_start were applied to base.start; jumps at <= t_end + t_init were applied to mu_pre(t_init).
    tw_cut = max(sch.t_start, t_end + t_init)
    bg_jumps = []
    for idx_j, j in enumerate(sch.jumps):
        if j.t > tw_cut and j.t <= tw_b:
            tj = _shift_event_time(j.t, t_end, t_init, t_pre_end, f"背景事件 {j.trigger}")
            bg_jumps.append(integrate_sens.Onset(
                t=tj, xi=j.xi, actions=tuple(j.actions), trigger=j.trigger, name=f"{idx_j:06d}"
            ))
    all_onsets = tuple(bg_jumps) + ctx.disease_onsets
    return inputs0, tuple(ch_list), all_onsets


def _eval_point(ctx: _NodeContext, active_cols: tuple[int, ...], z: np.ndarray, want_sens: bool) -> _EvalOut:
    """Evaluate F(z) (and g_ax, H_fisher, H_pos when ``want_sens``) at z ∈ R^{d_ax} with one ode_max_steps_acute budget."""
    base = ctx.base
    c = base.c
    d_ax = len(active_cols)
    z_vec = np.asarray(z, dtype=float).reshape(d_ax)
    kind_label = "sens" if want_sens else "value"

    def fail(reason: str, details: list[str], acc: int, rej: int, segs: list[dict[str, Any]]) -> _EvalOut:
        rec = {"kind": kind_label, "accepted": acc, "rejected": rej, "segments": segs, "failure": reason}
        return _EvalOut(False, -math.inf, None, None, None, None, None, None, reason, details, rec)

    if not np.all(np.isfinite(z_vec)):
        return fail(INIT_OUT_OF_DOMAIN, ["主轴向量 z 含非有限数"], 0, 0, [])

    # 1. Propensity terms at each t_onset,i on P_pre(t_onset,i; z) = Φ(μ_pre(t_onset,i), J_ax(t_onset,i) z)
    log_prop = 0.0
    g_prop = np.zeros(d_ax, dtype=float)
    log_pres_scale = math.log(ctx.cfg.dt_pres) - math.log(HOURS_PER_YEAR)
    cols_list = list(active_cols)

    for i, inst in enumerate(ctx.instances):
        pt_on = ctx.onset_points[i]
        t_on = ctx.onset_times[i]
        J_on = pt_on.J[:, cols_list] if d_ax > 0 else np.zeros((c.n, 0), dtype=float)
        delta_on = J_on @ z_vec if d_ax > 0 else np.zeros(c.n, dtype=float)
        y_on, d_on = _phi_inject(c, pt_on.y, pt_on.present, delta_on)
        dom = background.outside(c, y_on, pt_on.present, f"t_onset = {t_on:.10g} h 的 P_pre")
        if dom:
            return fail(PROPENSITY_OUT_OF_DOMAIN, [p.text() for p in dom], 0, 0, [])
        ln_lam_yr, gy, _ = ctx.hazards[i].log_rate(y_on, pt_on.present, ctx.onset_inputs[i])
        term_val = float(ln_lam_yr) + log_pres_scale
        if not math.isfinite(term_val):
            return fail(PROPENSITY_NONFINITE, [f"{inst.disease_id} @ {t_on:.10g} h: propensity = {term_val!r}"],
                        0, 0, [])
        log_prop += term_val
        if want_sens:
            if not np.all(np.isfinite(gy)):
                return fail(PROPENSITY_NONFINITE, [f"{inst.disease_id} @ {t_on:.10g} h: propensity 梯度非有限"],
                            0, 0, [])
            if d_ax > 0:
                SJ_on = d_on[:, None] * J_on
                if not np.all(np.isfinite(SJ_on)):
                    return fail(PROPENSITY_NONFINITE,
                                [f"{inst.disease_id} @ {t_on:.10g} h: 主轴 propensity 链式导数非有限"], 0, 0, [])
                g_prop = g_prop + SJ_on.T @ gy
                if not np.all(np.isfinite(g_prop)):
                    return fail(PROPENSITY_NONFINITE, [f"{inst.disease_id} @ {t_on:.10g} h: 主轴 propensity 梯度非有限"],
                                0, 0, [])

    # 2. Initial state & sensitivity at t_init: P_pre = Φ(μ_pre(t_init), J_ax(t_init) z), S0 = D_Φ · J_ax,act(t_init)
    pt_init = ctx.pt_init
    present0 = pt_init.present.copy()
    J_init = pt_init.J[:, cols_list] if d_ax > 0 else np.zeros((c.n, 0), dtype=float)
    delta_init = J_init @ z_vec if d_ax > 0 else np.zeros(c.n, dtype=float)
    y0, d_init = _phi_inject(c, pt_init.y, present0, delta_init)
    dom_init = background.outside(c, y0, present0, f"t_init = {ctx.t_init:.10g} h 的 P_pre")
    if dom_init:
        return fail(INIT_OUT_OF_DOMAIN, [p.text() for p in dom_init], 0, 0, [])

    run_sens = bool(want_sens and d_ax > 0)
    S0 = (d_init[:, None] * J_init) if run_sens else None
    if S0 is not None and not np.all(np.isfinite(S0)):
        return fail(SLOPES_NONFINITE, ["t_init 处主轴起点灵敏度非有限"], 0, 0, [])

    # 3. Forward ODE walk from t_init to t_stop with one combined ode_max_steps_acute budget
    has_onset_at_init = any(on.t == ctx.t_init for on in ctx.disease_onsets)
    pre_init_set = {ts for ts in ctx.obs_times if ts < ctx.t_init or (ts == ctx.t_init and has_onset_at_init)}
    state_map: dict[float, tuple[np.ndarray, np.ndarray, np.ndarray | None]] = {}
    for ts in pre_init_set:
        state_map[ts] = (
            np.where(present0, y0, np.nan),
            present0.copy(),
            S0.copy() if S0 is not None else None,
        )
    rem_ts = [ts for ts in ctx.obs_times if ts not in pre_init_set]

    acc_total = 0
    rej_total = 0
    segments_log: list[dict[str, Any]] = []
    y_cur = y0
    present_cur = present0
    S_cur = S0

    if ctx.t_init < 0.0:
        t_pre_end = min(0.0, ctx.t_stop)
        outs_pre = [ts for ts in rem_ts if ctx.t_init <= ts < 0.0]
        inputs0_pre, changes_pre, onsets_pre = _pre_t0_schedule(ctx, t_pre_end)
        r1 = integrate_sens.run(
            c=c,
            y0=y_cur,
            present0=present_cur,
            t0=ctx.t_init,
            t_stop=t_pre_end,
            inputs0=inputs0_pre,
            changes=changes_pre,
            onsets=onsets_pre,
            S0=S_cur,
            t_out=outs_pre,
            rtol=ctx.cfg.rtol,
            atol=ctx.atol,
            linear=integrate_sens.LINEAR,
            sens=run_sens,
            rest=(ctx.t_init < base.t_traj_start),
            max_steps=ctx.cfg.max_steps,
            own_jacobian=True,
        )
        acc1, rej1 = int(r1.stats["steps"]), int(r1.stats["rejected"])
        acc_total += acc1
        rej_total += rej1
        segments_log.append({
            "segment": "pre_t0",
            "t0": _json_num(ctx.t_init),
            "t_stop": _json_num(t_pre_end),
            "accepted": acc1,
            "rejected": rej1,
            "halt": None if r1.halt is None else r1.halt.kind,
        })
        if r1.halt is not None or r1.stopped:
            kind = r1.halt.kind if r1.halt is not None else ode_halt.AT_BREAKPOINT
            return fail(kind, [p.text() for p in r1.stopped], acc_total, rej_total, segments_log)
        for idx_o, tt in enumerate(r1.t.tolist()):
            state_map[float(tt)] = (
                r1.y[idx_o].copy(),
                r1.present[idx_o].copy(),
                r1.S[idx_o, :, :d_ax].copy() if run_sens else None,
            )
        if 0.0 in rem_ts:
            state_map[0.0] = (
                r1.y_end.copy(),
                r1.present_end.copy(),
                r1.S_end[:, :d_ax].copy() if run_sens else None,
            )
        y_cur = np.where(r1.present_end, r1.y_end, 0.0)
        present_cur = r1.present_end.copy()
        S_cur = r1.S_end[:, :d_ax].copy() if run_sens else None

    if ctx.t_stop > 0.0 or ctx.t_init == 0.0:
        outs_post = [ts for ts in rem_ts if (ts >= 0.0 if ctx.t_init == 0.0 else ts > 0.0)]
        rem_budget = ctx.cfg.max_steps - (acc_total + rej_total)
        c_post = ctx.c_all
        inputs0_post = {
            **treatment.after_presentation(c_post, base.sch, base.plan, 0.0),
            **D.local_inputs(c_post, ctx.active_d_onsets, 0.0),
        }
        changes_post = base.plan.changes(c_post, 0.0, ctx.t_stop)
        r2 = integrate_sens.run(
            c=c_post,
            y0=y_cur,
            present0=present_cur,
            t0=0.0,
            t_stop=ctx.t_stop,
            inputs0=inputs0_post,
            changes=changes_post,
            onsets=(),
            S0=S_cur,
            t_out=outs_post,
            rtol=ctx.cfg.rtol,
            atol=ctx.atol,
            linear=integrate_sens.LINEAR,
            sens=run_sens,
            rest=False,
            max_steps=rem_budget,
            own_jacobian=True,
        )
        acc2, rej2 = int(r2.stats["steps"]), int(r2.stats["rejected"])
        acc_total += acc2
        rej_total += rej2
        segments_log.append({
            "segment": "post_t0",
            "t0": 0.0,
            "t_stop": _json_num(ctx.t_stop),
            "accepted": acc2,
            "rejected": rej2,
            "halt": None if r2.halt is None else r2.halt.kind,
        })
        if r2.halt is not None or r2.stopped:
            kind = r2.halt.kind if r2.halt is not None else ode_halt.AT_BREAKPOINT
            if r2.halt is not None and r2.halt.kind == ode_halt.ODE_MAX_STEPS:
                whole_halt = ode_halt.Halt(
                    ode_halt.ODE_MAX_STEPS, r2.halt.t, r2.halt.h,
                    acc_total, rej_total, ctx.cfg.max_steps, r2.halt.stiffest,
                )
                msgs = [ode_halt.max_steps_problem(c_post, whole_halt).text()]
            else:
                msgs = [p.text() for p in r2.stopped]
            return fail(kind, msgs, acc_total, rej_total, segments_log)
        for idx_o, tt in enumerate(r2.t.tolist()):
            state_map[float(tt)] = (
                r2.y[idx_o].copy(),
                r2.present[idx_o].copy(),
                r2.S[idx_o, :, :d_ax].copy() if run_sens else None,
            )

    # 4. Findings log-likelihood, gradient and Gauss-Newton curvature rows
    #    - expected-Fisher rows (12.2 第 2 条 lines 951, 959) are returned in R_obs for 0-step linear estimate Δ_ax^act &
    #      A_all, and assemble Stage 1's precision matrix H_fisher;
    #    - positive-part observed rows (12.2 第 2 条 lines 960-962) assemble Stage 2's and endpoint closure's precision
    #      matrix H_pos in the same loop over the same forward sensitivity S_t (zero extra ODEs, zero extra reads).
    n_obs_t = len(ctx.obs_times)
    if n_obs_t:
        y_traj = np.stack([state_map[ts][0] for ts in ctx.obs_times], axis=0)
        p_traj = np.stack([state_map[ts][1] for ts in ctx.obs_times], axis=0)
    else:
        y_traj = np.zeros((0, c.n), dtype=float)
        p_traj = np.zeros((0, c.n), dtype=bool)
    traj = NodeTrajectory(ctx.t_init, ctx.t_stop, np.array(ctx.obs_times, dtype=float), y_traj, p_traj)

    T_f = len(ctx.findings.times)
    ys_f = np.zeros((T_f, c.n), dtype=float)
    pr_f = np.zeros((T_f, c.n), dtype=bool)
    for idx_t, ts in enumerate(ctx.obs_times):
        k = ctx.slot_of[ts]
        ys_f[k] = np.where(p_traj[idx_t], y_traj[idx_t], 0.0)
        pr_f[k] = p_traj[idx_t]

    each_ll, total_ll, grad_t, rows_ef_t = ctx.findings.read(
        ys_f, pr_f, laplace_glue.CURVATURE_EXPECTED_FISHER, slopes=want_sens
    )
    if ctx.findings.problems or not math.isfinite(float(total_ll)):
        return fail(OBSERVATION_INVALID,
                    list(ctx.findings.problems) or [f"观测总对数似然非有限: {total_ll!r}"],
                    acc_total, rej_total, segments_log)

    prior_z = -0.5 * float(z_vec @ z_vec) if d_ax > 0 else 0.0
    F_val = float(total_ll) + log_prop + prior_z
    if not math.isfinite(F_val):
        return fail(OBSERVATION_INVALID, [f"条件对数被积函数 F(z) 非有限: {F_val!r}"],
                    acc_total, rej_total, segments_log)

    obs_ll_vec = np.asarray(each_ll, dtype=float).copy()
    walk_rec = {"kind": kind_label, "accepted": acc_total, "rejected": rej_total, "segments": segments_log,
                "failure": None}
    if not want_sens:
        return _EvalOut(True, F_val, None, None, None, None, None, traj, "", [], walk_rec, obs_ll=obs_ll_vec)

    _, _, _, rows_gn_t = ctx.findings.read(
        ys_f, pr_f, laplace_glue.CURVATURE_POSITIVE_OBSERVED, slopes=True
    )

    g_obs_total = np.zeros(c.n, dtype=float)
    ef_row_blocks: list[np.ndarray] = []
    g_ax = g_prop - z_vec
    H_fisher = np.eye(d_ax, dtype=float)
    H_pos = np.eye(d_ax, dtype=float)

    for ts in ctx.obs_times:
        k = ctx.slot_of[ts]
        gk = grad_t[k]
        if not np.all(np.isfinite(gk)):
            return fail(SLOPES_NONFINITE, ["观测梯度非有限"], acc_total, rej_total, segments_log)
        g_obs_total += gk
        S_t = state_map[ts][2]
        if d_ax > 0:
            if S_t is None or not np.all(np.isfinite(S_t)):
                return fail(SLOPES_NONFINITE, ["主轴前向灵敏度非有限"], acc_total, rej_total, segments_log)
            g_ax = g_ax + S_t.T @ gk
        if rows_ef_t[k]:
            rk_ef = np.asarray(rows_ef_t[k], dtype=float).reshape(-1, c.n)
            if not np.all(np.isfinite(rk_ef)):
                return fail(
                    SLOPES_NONFINITE,
                    ["观测 Fisher 曲率行非有限（expected_fisher）"],
                    acc_total,
                    rej_total,
                    segments_log,
                )
            ef_row_blocks.append(rk_ef)
            if d_ax > 0:
                RS_ef = rk_ef @ S_t
                H_fisher = H_fisher + RS_ef.T @ RS_ef
        if rows_gn_t[k]:
            rk_gn = np.asarray(rows_gn_t[k], dtype=float).reshape(-1, c.n)
            if not np.all(np.isfinite(rk_gn)):
                # 12.2 第 2 条 960-962 行与第 5 条场景 D 996 行：on: log 带 resolution 的 y <= 0 读数已由 information_row
                # 给出全零行；其余正部观测信息曲率行非有限（如预测值 mu <= 0 等）照场景 D 走 SLOPES_NONFINITE，标明 positive_observed。
                return fail(
                    SLOPES_NONFINITE,
                    ["观测正部曲率行非有限（positive_observed）"],
                    acc_total,
                    rej_total,
                    segments_log,
                )
            if d_ax > 0:
                RS_pos = rk_gn @ S_t
                H_pos = H_pos + RS_pos.T @ RS_pos

    H_fisher = 0.5 * (H_fisher + H_fisher.T)
    H_pos = 0.5 * (H_pos + H_pos.T)
    R_obs_all = np.vstack(ef_row_blocks) if ef_row_blocks else np.zeros((0, c.n), dtype=float)
    if not (
        np.all(np.isfinite(g_obs_total))
        and np.all(np.isfinite(g_ax))
        and np.all(np.isfinite(H_fisher))
        and np.all(np.isfinite(H_pos))
    ):
        return fail(SLOPES_NONFINITE, ["主轴梯度或精度矩阵非有限"], acc_total, rej_total, segments_log)

    return _EvalOut(
        True,
        F_val,
        g_ax,
        H_fisher,
        H_pos,
        g_obs_total,
        R_obs_all,
        traj,
        "",
        [],
        walk_rec,
        obs_ll=obs_ll_vec,
        pos_obs_nonpositive_log_reading_count=int(ctx.findings.last_pos_obs_nonpositive_log_reading_count),
        pos_obs_zero_curv_count=int(ctx.findings.last_pos_obs_zero_curv_count),
    )


def _format_finding_logliks(findings: laplace_glue.Findings,
                            ll_0: np.ndarray, ll_star: np.ndarray) -> list[dict[str, Any]]:
    """Per-finding log-likelihoods ln p(Y_m | P) at z = 0 and z* (with series weight) by index and ``observation_id``."""
    return [
        {
            "index": m,
            "observation_id": str(getattr(findings.items[m][0], "id", findings.items[m][0])),
            "weight": _json_num(float(findings.weights[m])),
            "ln_p_0": _json_num(float(ll_0[m])),
            "ln_p_star": _json_num(float(ll_star[m])),
        }
        for m in range(len(findings.items))
    ]


# ------------------------------------------------ public node evaluations ---

def eval_zero(base: s12_base.PreBase, dm: D.DiseaseModel, config: model_config.Config,
              instances: Sequence[Instance], findings: laplace_glue.Findings) -> ZeroResult:
    """Evaluate F_n(0) and ln π̃_0(n) via 1 pure-state walk at z_ax = 0 (12.2 第 2 条 lines 949-950, scenario D line 996)."""
    ctx = _build_context(base, dm, config, instances, findings)
    ev = _eval_point(ctx, (), np.zeros(0, dtype=float), False)
    walks = [ev.walk_record]
    acc = int(ev.walk_record["accepted"])
    rej = int(ev.walk_record["rejected"])
    if not ev.ok:
        stats_bad: dict[str, Any] = {
            "value_walks": 1,
            "ode_steps_accepted": acc,
            "ode_steps_rejected": rej,
            "walks": walks,
            "trial_failures": {ev.reason: 1},
            "failure_reason": ev.reason,
            "failure_detail": list(ev.details),
        }
        return ZeroResult(False, TRIAL_INVALID, ctx.t_init, -math.inf, ctx.ln_std_prior, -math.inf, None, stats_bad)

    stats_ok: dict[str, Any] = {
        "value_walks": 1,
        "ode_steps_accepted": acc,
        "ode_steps_rejected": rej,
        "walks": walks,
        "trial_failures": {},
        "failure_reason": None,
        "failure_detail": [],
    }
    return ZeroResult(True, STATUS_OK, ctx.t_init, ev.F, ctx.ln_std_prior, ev.F + ctx.ln_std_prior,
                      ev.trajectory, stats_ok)


def eval_at_z(base: s12_base.PreBase, dm: D.DiseaseModel, config: model_config.Config,
              instances: Sequence[Instance], findings: laplace_glue.Findings,
              active: ActiveAxes | Sequence[int] | Sequence[str], z: np.ndarray) -> float:
    """Pure-state conditional log-integrand F(z) at an explicit active-axis vector ``z`` (-inf if trial_invalid)."""
    ctx = _build_context(base, dm, config, instances, findings)
    cols = _normalize_active(base, active)
    ev = _eval_point(ctx, cols, np.asarray(z, dtype=float).reshape(len(cols)), False)
    return ev.F if ev.ok else -math.inf


def marginalize_node(base: s12_base.PreBase, dm: D.DiseaseModel, config: model_config.Config,
                     instances: Sequence[Instance], findings: laplace_glue.Findings,
                     active: ActiveAxes | Sequence[int] | Sequence[str] | None) -> NodeResult:
    """12.2 第 2 条 lines 941-970: active-axis marginalization ln Z_ax for one node (H0 when instances is empty)."""
    inst_tuple = tuple(instances)
    if active is None and inst_tuple:
        _read_config(config)
        dids = ", ".join(inst.disease_id for inst in inst_tuple)
        raise AxisStop(
            ACTIVE_AXES_REQUIRED,
            f"含病节点（k = {len(inst_tuple)}: {dids}）调用 marginalize_node 必须显式传入共用活跃主轴集合 active"
            "（约定 12.2 第 2 条 949-951 行：活跃主轴子集对本假设只定一次并全程共用，不在单节点内自选）",
        )
    ctx = _build_context(base, dm, config, inst_tuple, findings)

    walks: list[dict[str, Any]] = []
    trial_failures: dict[str, int] = {}
    sens_walks = 0
    value_walks = 0
    ode_acc = 0
    ode_rej = 0

    def record_walk(ev: _EvalOut, is_sens: bool) -> None:
        nonlocal sens_walks, value_walks, ode_acc, ode_rej
        walks.append(ev.walk_record)
        if is_sens:
            sens_walks += 1
        else:
            value_walks += 1
        ode_acc += int(ev.walk_record["accepted"])
        ode_rej += int(ev.walk_record["rejected"])
        if not ev.ok:
            trial_failures[ev.reason] = trial_failures.get(ev.reason, 0) + 1

    def invalid_result(act_obj: ActiveAxes | None, reason: str, details: list[str]) -> NodeResult:
        d = 0 if act_obj is None else act_obj.d_ax
        # 临时读法：约定 12.2 第 2 条 960、967 行仅定义有效终点 z* 上的诊断与按 960 行给全零行的读数计数；
        # 节点在 z = 0 失效（trial_invalid，无有效终点 z*）时，六项阶段诊断（phase1_steps、phase2_steps、stop_stage、
        # switch_round、max_step_norm、pos_obs_zero_curv_count）记 None，累加进单病/全局整型的
        # pos_obs_nonpositive_log_reading_count 记 0。
        st: dict[str, Any] = {
            "gn_steps": 0,
            "phase1_steps": None,
            "phase2_steps": None,
            "gn_rounds_entered": 0,
            "backtracks": 0,
            "line_search_trials": 0,
            "stop_reason": None,
            "stop_stage": None,
            "switch_round": None,
            "early_stopped": False,
            "final_sens_ran": False,
            "f0": None,
            "grad_norm_0": None,
            "f_star": None,
            "grad_norm_star": None,
            "q_rem_star": None,
            "half_logdet_H_star": None,
            "z_norm_star": None,
            "f_gain": None,
            "z_step_norm": None,
            "max_step_norm": None,
            "pos_obs_zero_curv_count": None,
            "finding_logliks": None,
            "rounds": [],
            "sens_walks": sens_walks,
            "value_walks": value_walks,
            "ode_steps_accepted": ode_acc,
            "ode_steps_rejected": ode_rej,
            "pos_obs_nonpositive_log_reading_count": 0,
            "walks": walks,
            "trial_failures": trial_failures,
            "failure_reason": reason,
            "failure_detail": list(details),
        }
        return NodeResult(
            valid=False,
            status=TRIAL_INVALID,
            t_init=ctx.t_init,
            f0=-math.inf,
            ln_std_prior=ctx.ln_std_prior,
            ln_pi0=-math.inf,
            delta_act=0.0,
            ln_z_lin=-math.inf,
            ln_pi_lin=-math.inf,
            f_star=-math.inf,
            ln_z_nl=-math.inf,
            ln_pi_marg=-math.inf,
            active=act_obj,
            z_star=np.zeros(d, dtype=float),
            H_ax=np.zeros((d, d), dtype=float),
            g_ax=np.zeros(d, dtype=float),
            grad_norm=0.0,
            rounds=[],
            trajectory=None,
            stats=st,
        )

    if active is None:
        # H0 (k = 0): 12.2 第 2 条 line 951 & 12.4 第 5 条 line 1051 select active axes on P_H0
        h0_traj = _h0_reference_trajectory(base, findings)
        ok_h0, _, g_h0, R_h0, rsn_h0, det_h0 = _read_obs_on_trajectory(base.c, h0_traj, findings)
        if not ok_h0:
            trial_failures[rsn_h0] = trial_failures.get(rsn_h0, 0) + 1
            return invalid_result(None, rsn_h0, det_h0)
        act_obj = active_from_obs(base.at_t0.J, base.axes, g_h0, R_h0.T @ R_h0, config)
        cols = act_obj.indices
    else:
        cols = _normalize_active(base, active)
        act_obj = active if isinstance(active, ActiveAxes) else None

    d_ax = len(cols)

    # d_ax = 0: ln Z_ax^lin = ln Z_ax^NL = F(0) (12.2 第 2 条 lines 951, 955)
    if d_ax == 0:
        ev0 = _eval_point(ctx, (), np.zeros(0, dtype=float), False)
        record_walk(ev0, False)
        if not ev0.ok or ev0.trajectory is None or ev0.obs_ll is None:
            return invalid_result(act_obj, ev0.reason, ev0.details)
        if act_obj is None:
            ok_s, _, g_s, R_s, rsn_s, det_s = _read_obs_on_trajectory(base.c, ev0.trajectory, findings)
            if not ok_s:
                trial_failures[rsn_s] = trial_failures.get(rsn_s, 0) + 1
                return invalid_result(None, rsn_s, det_s)
            b_all = base.at_t0.J.T @ g_s
            RJ_all = R_s @ base.at_t0.J
            A_all = 0.5 * (RJ_all.T @ RJ_all + (RJ_all.T @ RJ_all).T)
            act_obj = ActiveAxes(base.axes, (), (), b_all, A_all)
        f0 = ev0.F
        ln_pi0 = f0 + ctx.ln_std_prior
        finding_lls_0 = _format_finding_logliks(findings, ev0.obs_ll, ev0.obs_ll)
        # 临时读法：约定 12.2 第 2 条 955、960 行下 d_ax = 0 节点不进入两阶段步进、不构建 H_pos（未调用正部观测信息行），
        # 故 pos_obs_zero_curv_count 记 None，按 960 行实际给出全零行的读数计数 pos_obs_nonpositive_log_reading_count 记 0。
        st0: dict[str, Any] = {
            "gn_steps": 0,
            "phase1_steps": 0,
            "phase2_steps": 0,
            "gn_rounds_entered": 0,
            "backtracks": 0,
            "line_search_trials": 0,
            "stop_reason": STOP_NO_ACTIVE_AXES,
            "stop_stage": None,
            "switch_round": None,
            "early_stopped": False,
            "final_sens_ran": False,
            "f0": _json_num(f0),
            "grad_norm_0": 0.0,
            "f_star": _json_num(f0),
            "grad_norm_star": 0.0,
            "q_rem_star": 0.0,
            "half_logdet_H_star": 0.0,
            "z_norm_star": 0.0,
            "f_gain": 0.0,
            "z_step_norm": 0.0,
            "max_step_norm": 0.0,
            "pos_obs_zero_curv_count": None,
            "finding_logliks": finding_lls_0,
            "rounds": [],
            "sens_walks": sens_walks,
            "value_walks": value_walks,
            "ode_steps_accepted": ode_acc,
            "ode_steps_rejected": ode_rej,
            "pos_obs_nonpositive_log_reading_count": 0,
            "walks": walks,
            "trial_failures": trial_failures,
            "failure_reason": None,
            "failure_detail": [],
        }
        return NodeResult(
            valid=True,
            status=STATUS_OK,
            t_init=ctx.t_init,
            f0=f0,
            ln_std_prior=ctx.ln_std_prior,
            ln_pi0=ln_pi0,
            delta_act=0.0,
            ln_z_lin=f0,
            ln_pi_lin=ln_pi0,
            f_star=f0,
            ln_z_nl=f0,
            ln_pi_marg=ln_pi0,
            active=act_obj,
            z_star=np.zeros(0, dtype=float),
            H_ax=np.zeros((0, 0), dtype=float),
            g_ax=np.zeros(0, dtype=float),
            grad_norm=0.0,
            rounds=[],
            trajectory=ev0.trajectory,
            stats=st0,
        )

    # d_ax >= 1: two-stage fixed-step strictly positive-definite Gauss-Newton from z^(0) = 0 (12.2 第 2 条 lines 952-969)
    z_cur = np.zeros(d_ax, dtype=float)
    ev_cur = _eval_point(ctx, cols, z_cur, True)
    record_walk(ev_cur, True)
    if not ev_cur.ok:
        if act_obj is None:
            n_all = len(base.axes)
            act_obj = ActiveAxes(base.axes, cols, tuple(base.axes[j] for j in cols),
                                 np.zeros(n_all, dtype=float), np.zeros((n_all, n_all), dtype=float))
        return invalid_result(act_obj, ev_cur.reason, ev_cur.details)

    assert (ev_cur.g_obs is not None and ev_cur.R_obs is not None
            and ev_cur.g_ax is not None and ev_cur.obs_ll is not None)
    obs_ll_0 = ev_cur.obs_ll.copy()
    J_t0 = base.at_t0.J
    if act_obj is None:
        b_all = J_t0.T @ ev_cur.g_obs
        RJ_all = ev_cur.R_obs @ J_t0
        A_all = 0.5 * (RJ_all.T @ RJ_all + (RJ_all.T @ RJ_all).T)
        act_obj = ActiveAxes(base.axes, cols, tuple(base.axes[j] for j in cols), b_all, A_all)

    J_act = J_t0[:, list(cols)]
    b_act = J_act.T @ ev_cur.g_obs
    RJ_act = ev_cur.R_obs @ J_act
    A_act = 0.5 * (RJ_act.T @ RJ_act + (RJ_act.T @ RJ_act).T)
    delta_act = delta_ax_gain(b_act, A_act)

    f0 = ev_cur.F
    grad_norm_0 = float(np.linalg.norm(ev_cur.g_ax))
    ln_pi0 = f0 + ctx.ln_std_prior
    ln_z_lin = f0 + delta_act
    ln_pi_lin = ln_pi0 + delta_act

    max_rounds = ctx.cfg.gn_steps
    switch_q_nats = ctx.cfg.gn_switch_q_nats
    tol_nats = ctx.cfg.gn_tol_nats
    max_bt = ctx.cfg.gn_backtrack_max
    stage = STAGE_FISHER
    switch_round: int | None = None
    stage1_steps = 0
    stage2_steps = 0
    max_step_norm = 0.0
    gn_steps_taken = 0
    gn_rounds_entered = 0
    backtracks = 0
    line_search_trials = 0
    stop_reason = STOP_MAX_STEPS
    # 临时读法：约定 12.2 第 2 条 965-966 行未规定 q_rem 早停轮是否写入 rounds / gn_rounds_entered 及旧布尔键 early_stopped 的口径；
    # 此处将 early_stopped 严格定为 stop_reason == "not_improved"（不与 q_rem_tol 混在一个布尔里），并将触发 q_rem 早停的检查轮记入
    # rounds（trials=[], accepted_alpha=None）与 gn_rounds_entered，以保留该轮起点 q_rem_start 诊断并维持 len(rounds) == gn_rounds_entered。
    early_stopped = False
    final_sens_ran = False
    rounds: list[dict[str, Any]] = []

    for round_idx in range(max_rounds):
        gn_rounds_entered += 1
        assert (ev_cur.g_ax is not None and ev_cur.H_fisher is not None and ev_cur.H_pos is not None)
        f_round_start = ev_cur.F
        grad_round_start = float(np.linalg.norm(ev_cur.g_ax))
        z_norm_start = float(np.linalg.norm(z_cur))
        q_rem_fisher_start: float | None = None
        switched_this_round = False

        # 12.2 第 2 条第 1 款（965 行）：阶段 1（fisher）用 H_Fisher 算 q_rem^Fisher 并与 ax_gn_switch_q_nats 比较
        if stage == STAGE_FISHER:
            dz_f, q_rem_f, half_logdet_f, _ = _quadratic_metrics(ev_cur.g_ax, ev_cur.H_fisher)
            q_rem_fisher_start = q_rem_f
            if q_rem_f <= switch_q_nats:
                # 本轮不可逆切换至阶段 2（positive_observed），直接复用本轮状态、S_ax 与 g_ax 转入第 2 款，不重跑 ODE
                stage = STAGE_POSITIVE_OBSERVED
                switch_round = round_idx
                switched_this_round = True
            else:
                dz, q_rem_start, half_logdet_start = dz_f, q_rem_f, half_logdet_f

        # 12.2 第 2 条第 2 款（966 行）：阶段 2（positive_observed，含本轮刚切换者）用 H_pos 算 q_rem 并判 ax_gn_tol_nats 早停
        if stage == STAGE_POSITIVE_OBSERVED:
            dz, q_rem_start, half_logdet_start, _ = _quadratic_metrics(ev_cur.g_ax, ev_cur.H_pos)
            if q_rem_start <= tol_nats:
                rounds.append({
                    "round": round_idx,
                    "stage": stage,                       # 这一轮实际用来判停/定步的阶段
                    "switched": switched_this_round,      # 单向切换是否发生在这一轮
                    "q_rem_fisher_start": _json_num(q_rem_fisher_start) if q_rem_fisher_start is not None else None,
                    "f_start": _json_num(f_round_start),
                    "grad_norm_start": _json_num(grad_round_start),
                    "q_rem_start": _json_num(q_rem_start),              # 这一轮实际用来判停/定步的那个 H（此处 H_pos）口径
                    "half_logdet_H_start": _json_num(half_logdet_start),  # 这一轮实际用来判停/定步的那个 H（此处 H_pos）口径
                    "z_norm_start": _json_num(z_norm_start),
                    "trials": [],
                    "accepted_alpha": None,
                    "accepted_step_norm": None,
                })
                stop_reason = STOP_Q_REM_TOL
                break

        round_trials: list[dict[str, Any]] = []
        accepted_alpha: float | None = None
        accepted_step_norm: float | None = None
        for bt in range(max_bt):
            alpha = math.ldexp(1.0, -bt)
            step_vec = alpha * dz
            z_try = z_cur + step_vec
            line_search_trials += 1
            ev_try = _eval_point(ctx, cols, z_try, False)
            record_walk(ev_try, False)
            if not ev_try.ok:
                backtracks += 1
                round_trials.append({
                    "alpha": alpha,
                    "outcome": OUTCOME_INVALID,
                    "f_trial": None,
                    "failure_reason": ev_try.reason,
                    "failure_detail": str(ev_try.details[0]) if ev_try.details else None,
                })
                continue
            if not (ev_try.F > f_round_start):
                backtracks += 1
                round_trials.append({
                    "alpha": alpha,
                    "outcome": OUTCOME_NOT_IMPROVED,
                    "f_trial": _json_num(ev_try.F),
                    "failure_reason": None,
                    "failure_detail": None,
                })
                continue

            # Candidate z_try improved F in pure-state walk; evaluate sensitivities at z_try for next round / closure
            is_last_round = (round_idx == max_rounds - 1)
            ev_sens = _eval_point(ctx, cols, z_try, True)
            record_walk(ev_sens, True)
            if not ev_sens.ok:
                # 12.2 第 5 条 scenario D line 996: sensitivity failure on trial point triggers halving backtrack
                backtracks += 1
                round_trials.append({
                    "alpha": alpha,
                    "outcome": OUTCOME_INVALID,
                    "f_trial": _json_num(ev_try.F),
                    "failure_reason": ev_sens.reason,
                    "failure_detail": str(ev_sens.details[0]) if ev_sens.details else None,
                })
                continue

            round_trials.append({
                "alpha": alpha,
                "outcome": OUTCOME_ACCEPTED,
                "f_trial": _json_num(ev_sens.F),
                "failure_reason": None,
                "failure_detail": None,
            })
            accepted_alpha = alpha
            accepted_step_norm = float(np.linalg.norm(step_vec))
            if accepted_step_norm > max_step_norm:
                max_step_norm = accepted_step_norm
            z_cur = z_try
            ev_cur = ev_sens
            gn_steps_taken += 1
            if stage == STAGE_FISHER:
                stage1_steps += 1
            else:
                stage2_steps += 1
            if is_last_round:
                final_sens_ran = True
            break

        rounds.append({
            "round": round_idx,
            "stage": stage,                       # 这一轮实际用来判停/定步的阶段
            "switched": switched_this_round,      # 单向切换是否发生在这一轮
            "q_rem_fisher_start": _json_num(q_rem_fisher_start) if q_rem_fisher_start is not None else None,
            "f_start": _json_num(f_round_start),
            "grad_norm_start": _json_num(grad_round_start),
            "q_rem_start": _json_num(q_rem_start),              # 这一轮实际用来判停/定步的那个 H（阶段 1 为 H_Fisher，阶段 2 为 H_pos）口径
            "half_logdet_H_start": _json_num(half_logdet_start),  # 这一轮实际用来判停/定步的那个 H（阶段 1 为 H_Fisher，阶段 2 为 H_pos）口径
            "z_norm_start": _json_num(z_norm_start),
            "trials": round_trials,
            "accepted_alpha": accepted_alpha,
            "accepted_step_norm": _json_num(accepted_step_norm) if accepted_step_norm is not None else None,
        })
        if accepted_alpha is None:
            stop_reason = STOP_NOT_IMPROVED
            early_stopped = True
            break

    # 12.2 第 2 条第 3 款与终点二次配方（967-969 行）：无论步进停于哪一阶段或何种停因，终点一律用 H_pos(z*)
    assert (ev_cur.g_ax is not None and ev_cur.H_pos is not None
            and ev_cur.trajectory is not None and ev_cur.obs_ll is not None
            and ev_cur.pos_obs_zero_curv_count is not None)
    _, q_rem_star, half_logdet_star, end_quad = _quadratic_metrics(ev_cur.g_ax, ev_cur.H_pos)
    f_star = ev_cur.F
    ln_z_nl = f_star + end_quad
    ln_pi_marg = ln_z_nl + ctx.ln_std_prior
    grad_norm = float(np.linalg.norm(ev_cur.g_ax))
    z_norm_star = float(np.linalg.norm(z_cur))
    finding_lls = _format_finding_logliks(findings, obs_ll_0, ev_cur.obs_ll)

    st_done: dict[str, Any] = {
        "gn_steps": gn_steps_taken,
        "phase1_steps": stage1_steps,
        "phase2_steps": stage2_steps,
        "gn_rounds_entered": gn_rounds_entered,
        "backtracks": backtracks,
        "line_search_trials": line_search_trials,
        "stop_reason": stop_reason,
        "stop_stage": stage,
        "switch_round": switch_round,
        "early_stopped": early_stopped,
        "final_sens_ran": final_sens_ran,
        "f0": _json_num(f0),
        "grad_norm_0": _json_num(grad_norm_0),
        "f_star": _json_num(f_star),
        "grad_norm_star": _json_num(grad_norm),
        "q_rem_star": _json_num(q_rem_star),
        "half_logdet_H_star": _json_num(half_logdet_star),
        "z_norm_star": _json_num(z_norm_star),
        "f_gain": _json_num(f_star - f0),
        "z_step_norm": _json_num(z_norm_star),
        "max_step_norm": _json_num(max_step_norm),
        "pos_obs_zero_curv_count": int(ev_cur.pos_obs_zero_curv_count),
        "finding_logliks": finding_lls,
        "rounds": rounds,
        "sens_walks": sens_walks,
        "value_walks": value_walks,
        "ode_steps_accepted": ode_acc,
        "ode_steps_rejected": ode_rej,
        "pos_obs_nonpositive_log_reading_count": int(ev_cur.pos_obs_nonpositive_log_reading_count),
        "walks": walks,
        "trial_failures": trial_failures,
        "failure_reason": None,
        "failure_detail": [],
    }
    return NodeResult(
        valid=True,
        status=STATUS_OK,
        t_init=ctx.t_init,
        f0=f0,
        ln_std_prior=ctx.ln_std_prior,
        ln_pi0=ln_pi0,
        delta_act=delta_act,
        ln_z_lin=ln_z_lin,
        ln_pi_lin=ln_pi_lin,
        f_star=f_star,
        ln_z_nl=ln_z_nl,
        ln_pi_marg=ln_pi_marg,
        active=act_obj,
        z_star=z_cur.copy(),
        H_ax=ev_cur.H_pos.copy(),
        g_ax=ev_cur.g_ax.copy(),
        grad_norm=grad_norm,
        rounds=rounds,
        trajectory=ev_cur.trajectory,
        stats=st_done,
    )


def marginalize_h0(base: s12_base.PreBase, dm: D.DiseaseModel, config: model_config.Config,
                   findings: laplace_glue.Findings) -> NodeResult:
    """12.2 第 2 条 line 970: H0 = ∅ exact evidence E(H0) = ln Z_ax^NL(H0) and z* representative trajectory."""
    return marginalize_node(base, dm, config, (), findings, None)
