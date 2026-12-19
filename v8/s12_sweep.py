"""写法约定 t6k 12.1 第 3 条: level-1 forward coarse quadrature over the standardized 2D grid for every disease.

For one case and every loaded single disease (including ``_unlisted_disease``):
- unified coarse observation subset ``M_coarse`` from ``t_tx_first`` (earliest finite treatment switch ``>= t0``);
- standardized rectangle ``[u_lo, u_hi] x [-quad_xi_half_width, +quad_xi_half_width]`` and ``tau_sweep``;
- translation mode (``coarse_u_points x coarse_xi_points`` midpoint grid, one values-only ODE trajectory per ``xi``
  node from ``mu_pre(t0)`` to ``tau_sweep + delta_post``, kept as a continuous trajectory for 12.3) versus fallback
  mode (``coarse_fallback_u_points x coarse_fallback_xi_points`` midpoint grid, one values-only ODE walk per grid node
  from ``mu_pre(t0 - tau_a)`` with all real background events and treatments to ``max_{m in M_coarse} t_m``);
- unified state reader ``state(result, disease_id, a, b, t_m)`` (shared by 12.1 and 12.3);
- closed-form 30-axis Gauss-Newton marginalization gain ``Delta_ax`` via ``J_ax(t0)``, five-term log integrand
  ``ell_{a,b}(d)``, scenario-C failure accounting (``-inf`` per failed quadrature node, counted by reason; all nodes
  failed -> ``L1 = -inf`` and named), and area-weighted ``logsumexp`` for ``L1(d)``.

All numerical parameters come from ``model_config.Config`` (no defaults in code); grid nodes are quadrature points for
summing the integral.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
from scipy.special import ndtri

from . import background, curves, disease, hypotheses, integrate, integrate_sens, laplace_glue, likelihood, model_config, ode_halt, s12_base, s12_tol, treatment
from .flux_compile import HOURS_PER_YEAR
from .flux_schema import CLOCK

T0_CASE = 0.0
LAG_TAIL = 1.0e-4
LOG_SQRT_2PI = 0.5 * math.log(2.0 * math.pi)

MODE_TRANSLATION = "translation"
MODE_FALLBACK = "fallback"

FAIL_STATE_OUT_OF_DOMAIN = "state_out_of_domain"
FAIL_DERIVED_NONFINITE = "derived_nonfinite"
FAIL_ODE_MAX_STEPS = "ode_max_steps_acute"
FAIL_PROPENSITY_NONFINITE = "propensity_nonfinite"
FAIL_LIKELIHOOD_OR_AX = "likelihood_or_ax_nonfinite"
FAILURE_REASONS = (
    FAIL_STATE_OUT_OF_DOMAIN,
    FAIL_DERIVED_NONFINITE,
    FAIL_ODE_MAX_STEPS,
    FAIL_PROPENSITY_NONFINITE,
    FAIL_LIKELIHOOD_OR_AX,
)


@dataclass(frozen=True)
class CoarseBounds:
    u_max: float
    u_hi: float
    u_lo: float
    tau_sweep: float
    xi_half: float


@dataclass(frozen=True)
class CoarseSet:
    t_tx_first: float
    m_sweep_indices: tuple[int, ...]
    m_coarse_indices: tuple[int, ...]
    sweep_nonempty: bool
    delta_post: float
    times: tuple[float, ...]
    readings: tuple[tuple[Any, float, Any, str | None], ...]


@dataclass(frozen=True)
class ModeBasis:
    window_open_h: tuple[float, float]
    m_sweep_nonempty: bool
    bg_events_in_window: tuple[tuple[float, str], ...]
    tx_jumps_in_window: tuple[tuple[float, str, str], ...]


@dataclass(frozen=True)
class GridPoint:
    a: int
    b: int
    u: float
    xi: float
    area: float
    ell: float


@dataclass
class TransTrajectory:
    b: int
    xi_std: float
    xi_phys: float
    s_stop: float
    s: np.ndarray
    y: np.ndarray
    present: np.ndarray
    halt: ode_halt.Halt | None
    halt_reason: str | None
    stats: dict[str, int]

    @property
    def s_fail(self) -> float | None:
        return None if self.halt is None else float(self.halt.t)

    def point_at(self, s_query: float, t_case: float) -> s12_base.Point:
        sf = self.s_fail
        sq = float(s_query)
        if sf is not None and not (sf > 0.0 and sq < sf):
            raise ValueError(f"平移轨迹在 s_fail = {sf!r} h 中止，查询时刻 s = {sq!r} h 不满足 < s_fail")
        idx = int(np.searchsorted(self.s, sq, side="left"))
        if idx >= len(self.s) or float(self.s[idx]) != sq:
            raise ValueError(f"平移轨迹在 s = {sq!r} h 上没有存点（约定没给存点之间怎么取）")
        return s12_base.Point(float(t_case), self.y[idx].copy(), self.present[idx].copy(), None)


@dataclass
class FallbackCourse:
    a: int
    b: int
    t_onset: float
    points: dict[float, s12_base.Point]
    halt: ode_halt.Halt | None
    halt_reason: str | None
    stats: dict[str, int]


@dataclass
class FallbackEval:
    u: float
    xi: float
    ell: float
    failure_reason: str | None
    course: FallbackCourse
    ode_walks: int
    ode_steps_accepted: int
    ode_steps_rejected: int


@dataclass
class FallbackScorer:
    base: s12_base.PreBase
    disease_id: str
    d: disease.Disease
    c: Any
    c_all: Any
    hyp: Any
    rtol: float
    atol: np.ndarray
    max_steps: int
    log_pres_over_year: float
    coarse_times: tuple[float, ...]
    obs_input_vecs: list[np.ndarray]
    coarse_findings: laplace_glue.Findings
    p_h0_points: dict[float, s12_base.Point]
    J_t0: np.ndarray
    c_cells_set: set[str]
    has_derived: bool
    hz: disease.Hazard
    hz_in_names: Sequence[str]
    u_walk_cache: dict[
        float,
        tuple[
            np.ndarray,
            np.ndarray,
            float,
            list[float],
            dict[str, Any],
            tuple[integrate.Change, ...],
            tuple[integrate_sens.Onset, ...],
        ],
    ] = dataclasses.field(default_factory=dict)
    prop_cache: dict[float, float] = dataclasses.field(default_factory=dict)


@dataclass
class DiseaseSweep:
    disease_id: str
    l1: float
    mode: str
    mode_basis: ModeBasis
    bounds: CoarseBounds
    n_u: int
    n_xi: int
    h_u: float
    h_xi: float
    area: float
    u_nodes: np.ndarray
    xi_nodes: np.ndarray
    tau_nodes: np.ndarray
    xi_phys_nodes: np.ndarray
    ell: np.ndarray
    cells: tuple[GridPoint, ...]
    trajectories: tuple[TransTrajectory, ...] | None
    fallback_states: dict[tuple[int, int], FallbackCourse] | None
    failures: dict[str, int]
    valid_cells: int
    total_cells: int
    all_failed: bool
    ode_walks: int
    ode_steps_accepted: int
    ode_steps_rejected: int


@dataclass
class SweepResult:
    base: s12_base.PreBase
    m_coarse: CoarseSet
    diseases: dict[str, DiseaseSweep]
    all_failed: tuple[str, ...]
    failures: dict[str, int]
    coarse_weights: tuple[float, ...]
    coarse_series: dict[str, dict[str, Any]]

    def state(self, disease_id: str, a: int, b: int, t_m: float) -> s12_base.Point:
        return state(self, disease_id, a, b, t_m)


def _empty_failures() -> dict[str, int]:
    return {k: 0 for k in FAILURE_REASONS}


def coarse_bounds(median_h: float, log_sd: float, age_years: float, config: model_config.Config) -> CoarseBounds:
    """12.1 lines 913-915: standardized rectangle [u_lo, u_hi] x [-xi_half, +xi_half] and tau_sweep."""
    if not (median_h > 0.0 and math.isfinite(median_h)):
        raise ValueError(f"median_h 须为有限正实数，读到 {median_h!r}")
    if not (log_sd > 0.0 and math.isfinite(log_sd)):
        raise ValueError(f"log_sd 须为有限正实数，读到 {log_sd!r}")
    if not (age_years > 0.0 and math.isfinite(age_years)):
        raise ValueError(f"age_years 须为有限正实数，读到 {age_years!r}")
    inf = config.inference
    u_half = float(inf["quad_u_half_width"])
    xi_half = float(inf["quad_xi_half_width"])
    max_lag_h = float(inf["coarse_max_lag_h"])
    ln_med = math.log(float(median_h))
    sd = float(log_sd)
    q_tail = -float(ndtri(LAG_TAIL))
    u_birth = (math.log(float(age_years) * HOURS_PER_YEAR) - ln_med) / sd
    u_max = min(q_tail, u_birth)
    u_lag_cap = (math.log(max_lag_h) - ln_med) / sd
    u_hi = min(u_half, u_max, u_lag_cap)
    u_lo = min(-u_half, u_hi - 2.0)
    tau_sweep = float(median_h) * math.exp(sd * u_hi)
    return CoarseBounds(u_max=u_max, u_hi=u_hi, u_lo=u_lo, tau_sweep=tau_sweep, xi_half=xi_half)


def midpoint_grid(lo: float, hi: float, n: int) -> tuple[np.ndarray, float]:
    """12.1 line 919: uniform midpoint quadrature nodes and cell width on [lo, hi]."""
    if not (isinstance(n, int) and not isinstance(n, bool) and n >= 1):
        raise ValueError(f"格点数须为正整数，读到 {n!r}")
    lo_f, hi_f = float(lo), float(hi)
    if not (math.isfinite(lo_f) and math.isfinite(hi_f) and hi_f > lo_f):
        raise ValueError(f"求积区间须满足有限 lo < hi，读到 [{lo!r}, {hi!r}]")
    h = (hi_f - lo_f) / n
    nodes = lo_f + (np.arange(n, dtype=float) + 0.5) * h
    return nodes, h


def log_std_u_prior(u_std: float) -> float:
    """ln N(u~; 0, 1) (12.1 line 927, 12.2 line 939)."""
    u = float(u_std)
    return -LOG_SQRT_2PI - 0.5 * u * u


def log_std_intensity_prior(intensity: disease.Intensity, xi_std: float) -> float:
    """ln p_std_int,d(xi~) for normal or student_t standardized intensity (12.1 line 927, 12.2 line 940)."""
    x = float(xi_std)
    if intensity.family == "normal":
        return -LOG_SQRT_2PI - 0.5 * x * x
    if intensity.family == "student_t":
        nu = float(intensity.df)
        return (
            math.lgamma(0.5 * (nu + 1.0))
            - math.lgamma(0.5 * nu)
            - 0.5 * math.log(nu * math.pi)
            - 0.5 * (nu + 1.0) * math.log1p((x * x) / nu)
        )
    raise ValueError(f"未知强度分布 {intensity.family!r}")


def delta_ax_from_b_A(b: np.ndarray, A: np.ndarray) -> float | None:
    """12.1 line 925: 1/2 b^T (I + A)^-1 b - 1/2 ln det(I + A), or None when non-finite / not positive definite."""
    b_arr = np.asarray(b, dtype=float)
    A_arr = np.asarray(A, dtype=float)
    d_ax = b_arr.shape[0]
    if b_arr.ndim != 1 or A_arr.shape != (d_ax, d_ax):
        raise ValueError(f"b, A 形状不匹配：{b_arr.shape} 与 {A_arr.shape}")
    if not (np.all(np.isfinite(b_arr)) and np.all(np.isfinite(A_arr))):
        return None
    if d_ax == 0:
        return 0.0
    M = np.eye(d_ax, dtype=float) + 0.5 * (A_arr + A_arr.T)
    try:
        L = np.linalg.cholesky(M)
    except np.linalg.LinAlgError:
        return None
    v = np.linalg.solve(L, b_arr)
    gain = 0.5 * float(v @ v) - float(np.sum(np.log(np.diag(L))))
    return gain if math.isfinite(gain) else None


def project_axes(g: np.ndarray, R: np.ndarray, J: np.ndarray) -> tuple[np.ndarray, np.ndarray, float] | None:
    """12.1 lines 924-925: b = J^T g, A = J^T (R^T R) J, and Delta_ax; None if any intermediate is non-finite."""
    g_arr = np.asarray(g, dtype=float)
    J_arr = np.asarray(J, dtype=float)
    n_cells, d_ax = J_arr.shape
    R_arr = np.asarray(R, dtype=float).reshape(-1, n_cells)
    if g_arr.shape != (n_cells,):
        raise ValueError(f"g 形状须为 ({n_cells},)，读到 {g_arr.shape}")
    if not (np.all(np.isfinite(g_arr)) and np.all(np.isfinite(R_arr)) and np.all(np.isfinite(J_arr))):
        return None
    with np.errstate(all="ignore"):
        b = J_arr.T @ g_arr
        if R_arr.shape[0] > 0:
            RJ = R_arr @ J_arr
            A = RJ.T @ RJ
        else:
            A = np.zeros((d_ax, d_ax), dtype=float)
    gain = delta_ax_from_b_A(b, A)
    if gain is None:
        return None
    return b, A, gain


def area_logsumexp(areas: np.ndarray | Sequence[float], log_values: np.ndarray | Sequence[float]) -> float:
    """12.1 line 929: ln sum_{ell > -inf} area * exp(ell), or -inf when all entries are -inf."""
    a = np.asarray(areas, dtype=float)
    ell = np.asarray(log_values, dtype=float)
    if a.shape != ell.shape:
        raise ValueError(f"areas 与 log_values 形状须一致，读到 {a.shape} 与 {ell.shape}")
    if np.any(~np.isfinite(a) | (a <= 0.0)):
        raise ValueError("格面积须全部为有限正实数")
    if np.any(np.isnan(ell) | (ell == math.inf)):
        raise ValueError("对数被积函数值只能是有限实数或 -inf")
    keep = ell > -math.inf
    if not np.any(keep):
        return -math.inf
    terms = np.log(a[keep]) + ell[keep]
    top = float(np.max(terms))
    return float(top + math.log(float(np.sum(np.exp(terms - top)))))


def coarse_observations(
    readings: Sequence[tuple[Any, float | None, Any, str | None]],
    plan: treatment.Plan,
) -> CoarseSet:
    """12.1 line 931: t_tx_first, M_sweep,timed, M_coarse, T_coarse, and Delta_post."""
    tx_candidates: list[float] = []
    for g in plan.given:
        if g.start_h is not None and g.on >= T0_CASE:
            tx_candidates.append(float(g.on))
        if math.isfinite(g.off) and g.off >= T0_CASE:
            tx_candidates.append(float(g.off))
    t_tx_first = min(tx_candidates, default=math.inf)

    all_readings = list(readings)
    state_times_each: list[float | None] = [
        None if t is None else likelihood.state_time(o, float(t))
        for o, t, _, _ in all_readings
    ]
    m_sweep = tuple(i for i, tm in enumerate(state_times_each) if tm is not None and tm <= t_tx_first)
    if m_sweep:
        # 临时读法：约定 12.1 第 3 条（931 行）M_sweep,timed 非空时 M_coarse = M_sweep,timed U M_unknown；
        # 此处保持入选读数在原病例 readings 中的先后下标序。
        m_coarse = tuple(i for i, tm in enumerate(state_times_each) if tm is None or tm <= t_tx_first)
        sweep_nonempty = True
    else:
        m_coarse = tuple(range(len(all_readings)))
        sweep_nonempty = False

    chosen_readings = tuple(all_readings[i] for i in m_coarse)
    timed_in_coarse = sorted({float(state_times_each[i]) for i in m_coarse if state_times_each[i] is not None})
    # 临时读法：含所见但无带时刻所见时按约定 12.1 第 3 条（931 行）取 T_coarse = (t0,) = (0.0,)；
    # 仅在传入 0 条所见的空序列 [] 时保留 times = () 与既有空集行为逐位一致。
    if timed_in_coarse:
        chosen_times: tuple[float, ...] = tuple(timed_in_coarse)
    elif chosen_readings:
        chosen_times = (T0_CASE,)
    else:
        chosen_times = ()
    delta_post = max(0.0, max((tm - T0_CASE for tm in chosen_times), default=0.0))
    return CoarseSet(
        t_tx_first=t_tx_first,
        m_sweep_indices=m_sweep,
        m_coarse_indices=m_coarse,
        sweep_nonempty=sweep_nonempty,
        delta_post=delta_post,
        times=chosen_times,
        readings=chosen_readings,
    )


def choose_mode(tau_sweep: float, m_sweep_nonempty: bool, sch: background.Schedule, plan: treatment.Plan
                ) -> tuple[str, ModeBasis]:
    """12.1 line 918: translation vs fallback mode on open window (t0 - tau_sweep, t0)."""
    lo, hi = T0_CASE - float(tau_sweep), T0_CASE
    bg_hits = tuple(
        (float(j.t - sch.t_end), j.trigger)
        for j in sch.jumps
        if lo < (j.t - sch.t_end) < hi
    )
    tx_list: list[tuple[float, str, str]] = []
    for g in plan.given:
        if g.start_h is not None and lo < g.on < hi:
            tx_list.append((float(g.on), g.treatment_id, "start"))
        if math.isfinite(g.off) and lo < g.off < hi:
            tx_list.append((float(g.off), g.treatment_id, "stop"))
    tx_hits = tuple(sorted(tx_list))
    ok_trans = bool(m_sweep_nonempty and not bg_hits and not tx_hits)
    mode = MODE_TRANSLATION if ok_trans else MODE_FALLBACK
    return mode, ModeBasis(
        window_open_h=(lo, hi),
        m_sweep_nonempty=bool(m_sweep_nonempty),
        bg_events_in_window=bg_hits,
        tx_jumps_in_window=tx_hits,
    )


def _classify_halt(halt: ode_halt.Halt | None, stopped: Sequence[Any], c_cells_set: set[str]) -> str:
    if halt is None:
        raise RuntimeError("积分未报停（halt is None），不能归入场景 C 失效原因")
    if halt.kind == ode_halt.ODE_MAX_STEPS:
        return FAIL_ODE_MAX_STEPS
    if halt.kind == ode_halt.STATE_OUT_OF_DOMAIN:
        return FAIL_STATE_OUT_OF_DOMAIN
    if halt.kind == ode_halt.AT_BREAKPOINT:
        for p in stopped:
            where = getattr(p, "where", "") or ""
            if where in c_cells_set or "on_onset" in where or "events" in where:
                return FAIL_STATE_OUT_OF_DOMAIN
        return FAIL_DERIVED_NONFINITE
    return FAIL_DERIVED_NONFINITE


def _trans_inputs0(c_all, base: s12_base.PreBase) -> dict[str, float | tuple[float, float]]:
    """12.1 line 920: bg.* held at t0 (clock advancing from age_t0), pre-t0 steady-state medications kept, no t >= t0 new treatments."""
    out: dict[str, float | tuple[float, float]] = {}
    for name in c_all.inputs:
        if name.startswith("disease."):
            continue
        if name == CLOCK:
            out[name] = (base.sch.age_t0, 1.0 / HOURS_PER_YEAR)
        elif name.startswith(treatment.INPUT):
            out[name] = sum(
                g.value
                for g in base.plan.given
                if treatment.INPUT + g.treatment_id == name
                and (g.start_h is None or g.on < T0_CASE)
                and g.off >= T0_CASE
            )
        else:
            out[name] = base.sch.value(name, base.sch.t_end)
    return out


def _fallback_timetable(base: s12_base.PreBase, c_all, t_onset: float, t_stop: float
                        ) -> tuple[dict[str, Any], tuple[integrate.Change, ...], tuple[integrate_sens.Onset, ...]]:
    """Inputs, changes, and discrete background events on [t_onset, t_stop] on the case clock (12.1 line 921, 6.2)."""
    strip = lambda d: {k: v for k, v in d.items() if not k.startswith("disease.")}  # noqa: E731
    if t_onset >= T0_CASE:
        inputs0 = strip(treatment.after_presentation(c_all, base.sch, base.plan, t_onset))
        return inputs0, base.plan.changes(c_all, t_onset, t_stop), ()

    if t_onset >= base.t_traj_start:
        t_on_w = base.t_end + t_onset
        inputs0 = strip(base.sch.inputs_at(c_all, t_on_w))
        t_pre_end = min(T0_CASE, t_stop)
        t_pre_end_w = base.t_end + t_pre_end
        changes_list = [
            integrate.Change(ch.t - base.t_end, inputs=ch.inputs)
            for ch in base.sch.changes(c_all, t_on_w, t_pre_end_w)
        ]
        bg_jumps = [
            dataclasses.replace(j, t=j.t - base.t_end)
            for j in base.sch.jumps
            if j.t > base.sch.t_start and t_onset < (j.t - base.t_end) <= t_pre_end
        ]
        bg_onsets = s12_base.onsets_of(bg_jumps)
        if t_stop > T0_CASE:
            before0 = strip(base.sch.inputs_at(c_all, background.before(base.t_end)))
            after0 = strip(treatment.after_presentation(c_all, base.sch, base.plan, T0_CASE))
            diff0 = {k: v for k, v in after0.items() if k != CLOCK and before0.get(k) != v}
            if diff0:
                changes_list.append(integrate.Change(T0_CASE, inputs=diff0))
            changes_list.extend(base.plan.changes(c_all, T0_CASE, t_stop))
        return inputs0, tuple(changes_list), bg_onsets

    # 6.2 held stretch: t_onset < t_traj_start <= 0
    at_ts = strip(base.sch.inputs_at(c_all, base.sch.t_start))
    inputs0 = {k: ((v[0], 0.0) if isinstance(v, tuple) else v) for k, v in at_ts.items()}
    changes_list = []
    bg_onsets: tuple[integrate_sens.Onset, ...] = ()
    if t_stop > base.t_traj_start:
        if base.t_traj_start < T0_CASE:
            moving = {k: v for k, v in at_ts.items() if isinstance(v, tuple) and v[1] != 0.0}
            if moving:
                changes_list.append(integrate.Change(base.t_traj_start, inputs=moving))
            t_pre_end = min(T0_CASE, t_stop)
            t_pre_end_w = base.t_end + t_pre_end
            changes_list.extend(
                integrate.Change(ch.t - base.t_end, inputs=ch.inputs)
                for ch in base.sch.changes(c_all, base.sch.t_start, t_pre_end_w)
            )
            bg_jumps = [
                dataclasses.replace(j, t=j.t - base.t_end)
                for j in base.sch.jumps
                if j.t > base.sch.t_start and base.t_traj_start < (j.t - base.t_end) <= t_pre_end
            ]
            bg_onsets = s12_base.onsets_of(bg_jumps)
            if t_stop > T0_CASE:
                before0 = strip(base.sch.inputs_at(c_all, background.before(base.t_end)))
                after0 = strip(treatment.after_presentation(c_all, base.sch, base.plan, T0_CASE))
                diff0 = {k: v for k, v in after0.items() if k != CLOCK and before0.get(k) != v}
                if diff0:
                    changes_list.append(integrate.Change(T0_CASE, inputs=diff0))
                changes_list.extend(base.plan.changes(c_all, T0_CASE, t_stop))
        else:
            after0 = strip(treatment.after_presentation(c_all, base.sch, base.plan, T0_CASE))
            diff0 = {k: v for k, v in after0.items() if inputs0.get(k) != v}
            if diff0:
                changes_list.append(integrate.Change(T0_CASE, inputs=diff0))
            changes_list.extend(base.plan.changes(c_all, T0_CASE, t_stop))
    return inputs0, tuple(changes_list), bg_onsets


def _read_disease_point(ds: DiseaseSweep, base: s12_base.PreBase, a: int, b: int, t_m: float,
                        p_h0_cache: dict[float, s12_base.Point] | None = None) -> s12_base.Point:
    if not (0 <= a < ds.n_u):
        raise IndexError(f"{ds.disease_id}: u 索引 a = {a} 超出 [0, {ds.n_u})")
    if not (0 <= b < ds.n_xi):
        raise IndexError(f"{ds.disease_id}: xi 索引 b = {b} 超出 [0, {ds.n_xi})")
    tm = float(t_m)
    tau_a = float(ds.tau_nodes[a])
    t_onset = T0_CASE - tau_a
    if tm <= t_onset:
        if p_h0_cache is not None and tm in p_h0_cache:
            return p_h0_cache[tm]
        return base.p_h0(tm)
    if ds.mode == MODE_TRANSLATION:
        assert ds.trajectories is not None
        s_query = tau_a + (tm - T0_CASE)
        return ds.trajectories[b].point_at(s_query, tm)
    assert ds.fallback_states is not None
    fb = ds.fallback_states[(a, b)]
    if fb.halt_reason is not None:
        raise ValueError(f"{ds.disease_id} 回退格点 ({a}, {b}) 前推已失效（{fb.halt_reason}）")
    if tm not in fb.points:
        raise KeyError(f"{ds.disease_id} 回退格点 ({a}, {b}) 未存时刻 t_m = {tm!r} h")
    return fb.points[tm]


def state(result: SweepResult, disease_id: str, a: int, b: int, t_m: float) -> s12_base.Point:
    """12.1 line 923: unified coarse state reader P_d(t_m; u~_a, xi~_b) shared by 12.1 and 12.3."""
    if disease_id not in result.diseases:
        raise KeyError(f"没有病 {disease_id!r}")
    return _read_disease_point(result.diseases[disease_id], result.base, a, b, t_m)


def _factor_domain_ok(f, get) -> bool:
    total, all_absent = 0.0, True
    for p in f.parts:
        x, gone = get(p.name)
        if gone:
            total += 0.0 if p.when_absent is None else p.when_absent
            continue
        all_absent = False
        if p.curve is not None:
            if p.curve in curves.DOMAIN_WORDS and bool(
                curves.domain_bad(p.curve, np.array([x]), np.array([p.params]))[0]
            ):
                return False
            x = background.curve(p.curve, p.params, x)
        total += p.weight * x
    if all_absent and f.parts:
        return True
    if f.curve in curves.DOMAIN_WORDS and bool(
        curves.domain_bad(f.curve, np.array([total]), np.array([f.params]))[0]
    ):
        return False
    return True


def _propensity_domain_ok(d: disease.Disease, cell_idx: dict[str, int], y: np.ndarray, present: np.ndarray,
                          inputs: dict[str, float]) -> bool:
    def get(name: str) -> tuple[float, bool]:
        i = cell_idx.get(name)
        return (float(inputs[name]), False) if i is None else (float(y[i]), not present[i])

    for f in d.terms:
        if not _factor_domain_ok(f, get):
            return False
        for g in f.gates:
            if not _factor_domain_ok(g, get):
                return False
    return True


def _derived_valid(c, y: np.ndarray, present: np.ndarray, inputs_vec: np.ndarray, t: float,
                   slopes: bool = False) -> bool:
    p = getattr(c, "algebra", None)
    if p is None or not len(p.derived):
        return True
    st = likelihood.State(c, y, present, inputs_vec, slopes=slopes, t=t)
    if st.derived_bad:
        return False
    if not all(math.isfinite(v) for v in st.derived.values()):
        return False
    if slopes and not all(np.all(np.isfinite(r)) for r in st.rows.values()):
        return False
    return True


@dataclass(frozen=True)
class _CoarseCasePrep:
    c: Any
    rtol: float
    atol: np.ndarray
    max_steps: int
    log_pres_over_year: float
    coarse_times: tuple[float, ...]
    obs_input_vecs: list[np.ndarray]
    coarse_findings: laplace_glue.Findings
    p_h0_points: dict[float, s12_base.Point]
    J_t0: np.ndarray
    c_cells_set: set[str]
    has_derived: bool
    build_onset: Any


def _prepare_coarse_case(
    dm: disease.DiseaseModel,
    base: s12_base.PreBase,
    coarse_readings: CoarseSet | laplace_glue.Findings | Sequence[tuple[Any, float | None, Any, str | None]],
    config: model_config.Config,
) -> _CoarseCasePrep:
    """Shared case-level 12.1 M_coarse tolerances, inputs, findings, P_H0 slice cache and onset builder."""
    c = dm.model.compiled
    if c is None:
        raise ValueError("模型未编译，不能跑 12.1 第 3 条粗求积")
    y_ref, _, _, _, start_problems = s12_base.start_state(c, dm.model.loaded.schema)
    if start_problems:
        raise ValueError("；".join(str(p) for p in start_problems))

    rtol = float(config.inference["ode_rtol_acute"])
    atol_zero = float(config.inference["ode_atol_zero"])
    atol = s12_tol.atol(c, y_ref, rtol, atol_zero)
    max_steps = int(config.inference["ode_max_steps_acute"])
    dt_pres = float(config.model["presentation_window_h"])
    log_pres_over_year = math.log(dt_pres) - math.log(HOURS_PER_YEAR)

    if isinstance(coarse_readings, CoarseSet):
        c_readings = coarse_readings.readings
        c_times = coarse_readings.times
        c_T = c_times if c_times else (T0_CASE,)
    elif isinstance(coarse_readings, laplace_glue.Findings):
        c_readings = tuple(coarse_readings.readings)
        c_T = coarse_readings.T
        c_times = coarse_readings.times
    else:
        c_readings = tuple(coarse_readings)
        timed_ts = sorted({likelihood.state_time(o, float(t)) for o, t, _, _ in c_readings if t is not None})
        c_T = tuple(timed_ts) if timed_ts else (T0_CASE,)
        c_times = c_T if c_readings else ()

    def obs_inputs_at(t: float) -> dict[str, Any]:
        if t >= T0_CASE:
            return treatment.after_presentation(c, base.sch, base.plan, t)
        tw = base.sch.t_start if t < base.t_traj_start else base.t_end + t
        return base.sch.inputs_at(c, tw)

    obs_input_vecs = [laplace_glue.input_vector(c, obs_inputs_at(tm)) for tm in c_times]
    if (
        isinstance(coarse_readings, laplace_glue.Findings)
        and coarse_readings.weight_mode == laplace_glue.WEIGHT_MODE_S12
    ):
        coarse_findings = laplace_glue.Findings(
            c,
            c_readings,
            inputs_at=obs_inputs_at,
            times=c_times,
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=config,
            T=c_T,
            mu0=coarse_readings.mu0,
            _wide_skip_meta=coarse_readings._wide_skip_meta,
        )
    else:
        coarse_findings = laplace_glue.Findings(
            c,
            c_readings,
            inputs_at=obs_inputs_at,
            times=c_times,
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=config,
            T=c_T,
            at_t0=base.at_t0,
        )
    p_h0_points = {tm: base.p_h0(tm) for tm in c_times}
    build_onset = hypotheses.onsets_for(dm, c, lambda _did: (lambda _t: (0.0, 0.0, 0.0)))
    return _CoarseCasePrep(
        c=c,
        rtol=rtol,
        atol=atol,
        max_steps=max_steps,
        log_pres_over_year=log_pres_over_year,
        coarse_times=c_times,
        obs_input_vecs=obs_input_vecs,
        coarse_findings=coarse_findings,
        p_h0_points=p_h0_points,
        J_t0=base.at_t0.J,
        c_cells_set=set(c.cells),
        has_derived=getattr(c, "algebra", None) is not None and len(c.algebra.derived) > 0,
        build_onset=build_onset,
    )


def prepare_fallback_scorer(
    dm: disease.DiseaseModel,
    base: s12_base.PreBase,
    disease_id: str,
    coarse_readings: CoarseSet | Sequence[tuple[Any, float, Any, str | None]],
    config: model_config.Config,
    *,
    _prep: _CoarseCasePrep | None = None,
) -> FallbackScorer:
    """Prepare shared 12.1 fallback walk and 5-term M_coarse scorer state for one disease (12.1 lines 921-928, 12.2 line 972)."""
    if dm.model.compiled is None:
        raise ValueError("模型未编译，不能跑 12.1 回退求值")
    if disease_id not in dm.diseases:
        raise KeyError(f"没有病 {disease_id!r}")
    prep = _prepare_coarse_case(dm, base, coarse_readings, config) if _prep is None else _prep
    hyp, hyp_problems = prep.build_onset((disease_id,))
    if hyp_problems:
        raise ValueError("；".join(hyp_problems))
    c_all = hyp.system_all()

    d = dm.diseases[disease_id]
    hz = disease.Hazard(d, prep.c.cells)
    return FallbackScorer(
        base=base,
        disease_id=disease_id,
        d=d,
        c=prep.c,
        c_all=c_all,
        hyp=hyp,
        rtol=prep.rtol,
        atol=prep.atol,
        max_steps=prep.max_steps,
        log_pres_over_year=prep.log_pres_over_year,
        coarse_times=prep.coarse_times,
        obs_input_vecs=prep.obs_input_vecs,
        coarse_findings=prep.coarse_findings,
        p_h0_points=prep.p_h0_points,
        J_t0=prep.J_t0,
        c_cells_set=prep.c_cells_set,
        has_derived=prep.has_derived,
        hz=hz,
        hz_in_names=hz.input_names(),
    )


def eval_fallback_node(
    dm: disease.DiseaseModel,
    base: s12_base.PreBase,
    disease_id: str,
    u_std: float,
    xi_std: float,
    coarse_readings: CoarseSet | Sequence[tuple[Any, float, Any, str | None]],
    config: model_config.Config,
    *,
    a: int = 0,
    b: int = 0,
    tau_h: float | None = None,
    xi_phys: float | None = None,
    log_u_prior: float | None = None,
    log_xi_prior: float | None = None,
    scorer: FallbackScorer | None = None,
) -> FallbackEval:
    """12.1 lines 921-928 & 12.2 line 972: single-node fallback pure-state walk from mu_pre(t0 - tau) and 5-term M_coarse score."""
    sc = prepare_fallback_scorer(dm, base, disease_id, coarse_readings, config) if scorer is None else scorer
    u_f = float(u_std)
    xi_f = float(xi_std)
    d = sc.d
    c = sc.c

    tau_a = float(d.lag.median_h) * math.exp(float(d.lag.log_sd) * u_f) if tau_h is None else float(tau_h)
    xi_p = float(d.intensity.mean) + float(d.intensity.sd) * xi_f if xi_phys is None else float(xi_phys)
    lu = log_std_u_prior(u_f) if log_u_prior is None else float(log_u_prior)
    lxi = log_std_intensity_prior(d.intensity, xi_f) if log_xi_prior is None else float(log_xi_prior)

    t_onset = T0_CASE - tau_a
    if t_onset not in sc.u_walk_cache:
        pt_start = sc.base.mu_pre(t_onset)
        y0_a = np.where(pt_start.present, pt_start.y, 0.0)
        p0_a = pt_start.present.copy()
        t_end_coarse = max(sc.coarse_times, default=-math.inf)
        t_stop = max(t_onset, t_end_coarse) if sc.coarse_times else t_onset
        later_times = [tm for tm in sc.coarse_times if tm > t_onset]
        in0_a, ch_a, bg_on_a = _fallback_timetable(sc.base, sc.c_all, t_onset, t_stop)
        sc.u_walk_cache[t_onset] = (y0_a, p0_a, t_stop, later_times, in0_a, ch_a, bg_on_a)
    y0_a, p0_a, t_stop, later_times, in0_a, ch_a, bg_on_a = sc.u_walk_cache[t_onset]

    dis_on = sc.hyp.onsets(np.array([t_onset, xi_p]))
    r = integrate_sens.run(
        c, y0_a, p0_a, t_onset, t_stop,
        inputs0=in0_a, changes=ch_a, onsets=dis_on + bg_on_a,
        t_out=later_times, rtol=sc.rtol, atol=sc.atol,
        linear=integrate_sens.LINEAR, sens=False,
        max_steps=sc.max_steps, own_jacobian=True,
    )
    acc = int(r.stats["steps"])
    rej = int(r.stats["rejected"])
    if r.halt is not None:
        halt_reason = _classify_halt(r.halt, r.stopped, sc.c_cells_set)
        course = FallbackCourse(
            a=a, b=b, t_onset=t_onset, points={},
            halt=r.halt, halt_reason=halt_reason, stats=dict(r.stats),
        )
        return FallbackEval(
            u=u_f, xi=xi_f, ell=-math.inf, failure_reason=halt_reason,
            course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
        )
    if len(r.t) != len(later_times):
        raise RuntimeError(
            f"{sc.disease_id} 回退格点 ({a}, {b})：积分未报停，要 {len(later_times)} 个输出点，拿到 {len(r.t)} 个"
        )

    pts = {tm: sc.p_h0_points[tm] for tm in sc.coarse_times if tm <= t_onset}
    for k, tm in enumerate(later_times):
        pts[tm] = s12_base.Point(tm, r.y[k].copy(), r.present[k].copy(), None)
    course = FallbackCourse(
        a=a, b=b, t_onset=t_onset, points=pts,
        halt=None, halt_reason=None, stats=dict(r.stats),
    )

    n_times = len(sc.coarse_times)
    ys_buf = np.zeros((n_times, c.n), dtype=float)
    pr_buf = np.zeros((n_times, c.n), dtype=bool)
    for k, tm in enumerate(sc.coarse_times):
        pt = pts[tm]
        if tm > t_onset and background.outside(c, pt.y, pt.present, "coarse"):
            return FallbackEval(
                u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_STATE_OUT_OF_DOMAIN,
                course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
            )
        pr_buf[k] = pt.present
        ys_buf[k] = np.where(pt.present, pt.y, 0.0)
        if sc.has_derived and tm > t_onset:
            if not _derived_valid(c, ys_buf[k], pr_buf[k], sc.obs_input_vecs[k], tm, slopes=False):
                return FallbackEval(
                    u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_DERIVED_NONFINITE,
                    course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
                )

    if n_times > 0:
        rd = sc.coarse_findings(ys_buf, pr_buf)
        if any("读的代数量 " in prob for prob in sc.coarse_findings.problems):
            return FallbackEval(
                u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_DERIVED_NONFINITE,
                course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
            )
        if sc.coarse_findings.problems or not math.isfinite(rd.logp):
            return FallbackEval(
                u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_LIKELIHOOD_OR_AX,
                course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
            )
        g_obs = rd.grad.sum(axis=0)
        nonempty_rows = [row for row in rd.info if row.shape[0] > 0]
        R_obs = np.vstack(nonempty_rows) if nonempty_rows else np.zeros((0, c.n), dtype=float)
        proj = project_axes(g_obs, R_obs, sc.J_t0)
        if proj is None:
            if sc.has_derived and any(
                not _derived_valid(c, ys_buf[k], pr_buf[k], sc.obs_input_vecs[k], tm, slopes=True)
                for k, tm in enumerate(sc.coarse_times) if tm > t_onset
            ):
                reason = FAIL_DERIVED_NONFINITE
            else:
                reason = FAIL_LIKELIHOOD_OR_AX
            return FallbackEval(
                u=u_f, xi=xi_f, ell=-math.inf, failure_reason=reason,
                course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
            )
        loglik_val = float(rd.logp)
        delta_ax = proj[2]
    else:
        loglik_val = 0.0
        delta_ax = 0.0

    if not math.isfinite(loglik_val + delta_ax):
        return FallbackEval(
            u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_LIKELIHOOD_OR_AX,
            course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
        )

    if t_onset not in sc.prop_cache:
        pt_on = sc.base.mu_pre(t_onset)
        tw = sc.base.sch.t_start if t_onset < sc.base.t_traj_start else sc.base.t_end + t_onset
        hz_in = {
            n: (sc.base.sch.ref_age + tw / HOURS_PER_YEAR if n == CLOCK else sc.base.sch.value(n, tw))
            for n in sc.hz_in_names
        }
        y_pre = np.where(pt_on.present, pt_on.y, 0.0)
        if not _propensity_domain_ok(d, sc.hz.index, y_pre, pt_on.present, hz_in):
            sc.prop_cache[t_onset] = math.nan
        else:
            with np.errstate(all="ignore"):
                lr, _, _ = sc.hz.log_rate(y_pre, pt_on.present, hz_in)
            sc.prop_cache[t_onset] = float(lr) + sc.log_pres_over_year
    lp_prop = sc.prop_cache[t_onset]

    if not math.isfinite(lp_prop):
        return FallbackEval(
            u=u_f, xi=xi_f, ell=-math.inf, failure_reason=FAIL_PROPENSITY_NONFINITE,
            course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
        )
    total_ell = loglik_val + lp_prop + lu + lxi + delta_ax
    if not math.isfinite(total_ell):
        reason = (
            FAIL_PROPENSITY_NONFINITE
            if abs(lp_prop) > abs(loglik_val + delta_ax)
            else FAIL_LIKELIHOOD_OR_AX
        )
        return FallbackEval(
            u=u_f, xi=xi_f, ell=-math.inf, failure_reason=reason,
            course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
        )
    return FallbackEval(
        u=u_f, xi=xi_f, ell=float(total_ell), failure_reason=None,
        course=course, ode_walks=1, ode_steps_accepted=acc, ode_steps_rejected=rej,
    )


def sweep(dm: disease.DiseaseModel, base: s12_base.PreBase,
          readings: Sequence[tuple[Any, float, Any, str | None]], config: model_config.Config) -> SweepResult:
    """12.1 第 3 条: run level-1 coarse quadrature for every loaded disease on the unified M_coarse."""
    if dm.model.compiled is None:
        raise ValueError("模型未编译，不能跑 12.1 第 3 条粗求积")
    m_coarse = coarse_observations(readings, base.plan)
    prep = _prepare_coarse_case(dm, base, m_coarse, config)
    c = prep.c
    rtol = prep.rtol
    atol = prep.atol
    max_steps = prep.max_steps
    log_pres_over_year = prep.log_pres_over_year
    obs_input_vecs = prep.obs_input_vecs
    coarse_findings = prep.coarse_findings
    p_h0_points = prep.p_h0_points
    J_t0 = prep.J_t0
    c_cells_set = prep.c_cells_set
    has_derived = prep.has_derived

    y0_t0 = np.where(base.at_t0.present, base.at_t0.y, 0.0)
    p0_t0 = base.at_t0.present.copy()

    diseases_out: dict[str, DiseaseSweep] = {}
    total_failures = _empty_failures()
    failed_names: list[str] = []

    for did in sorted(dm.diseases):
        d = dm.diseases[did]
        bounds = coarse_bounds(d.lag.median_h, d.lag.log_sd, base.sch.age_t0, config)
        mode, mode_basis = choose_mode(bounds.tau_sweep, m_coarse.sweep_nonempty, base.sch, base.plan)
        if mode == MODE_TRANSLATION:
            n_u = int(config.inference["coarse_u_points"])
            n_xi = int(config.inference["coarse_xi_points"])
        else:
            n_u = int(config.inference["coarse_fallback_u_points"])
            n_xi = int(config.inference["coarse_fallback_xi_points"])

        u_nodes, h_u = midpoint_grid(bounds.u_lo, bounds.u_hi, n_u)
        xi_nodes, h_xi = midpoint_grid(-bounds.xi_half, bounds.xi_half, n_xi)
        area = h_u * h_xi
        tau_nodes = d.lag.median_h * np.exp(d.lag.log_sd * u_nodes)
        xi_phys_nodes = d.intensity.mean + d.intensity.sd * xi_nodes
        log_u_priors = np.array([log_std_u_prior(float(u)) for u in u_nodes], dtype=float)
        log_xi_priors = np.array([log_std_intensity_prior(d.intensity, float(x)) for x in xi_nodes], dtype=float)

        trajectories: tuple[TransTrajectory, ...] | None = None
        fallback_states: dict[tuple[int, int], FallbackCourse] | None = None
        ode_walks = 0
        ode_acc = 0
        ode_rej = 0
        ell = np.full((n_u, n_xi), -math.inf, dtype=float)
        failures = _empty_failures()

        if mode == MODE_TRANSLATION:
            hyp, hyp_problems = prep.build_onset((did,))
            if hyp_problems:
                raise ValueError("；".join(hyp_problems))
            c_all = hyp.system_all()
            hz = disease.Hazard(d, c.cells)
            hz_in_names = hz.input_names()

            s_stop = bounds.tau_sweep + m_coarse.delta_post
            trans_t_out = sorted({
                float(tau_nodes[a]) + (tm - T0_CASE)
                for a in range(n_u)
                for tm in m_coarse.times
                if tm > T0_CASE - float(tau_nodes[a])
            })
            trans_in0 = _trans_inputs0(c_all, base)
            traj_list: list[TransTrajectory] = []
            for b in range(n_xi):
                xi_phys = float(xi_phys_nodes[b])
                onsets = hyp.onsets(np.array([0.0, xi_phys]))
                r = integrate_sens.run(
                    c, y0_t0, p0_t0, 0.0, s_stop,
                    inputs0=trans_in0, onsets=onsets, t_out=trans_t_out, rtol=rtol, atol=atol,
                    linear=integrate_sens.LINEAR, sens=False, steps=True,
                    max_steps=max_steps, own_jacobian=True,
                )
                ode_walks += 1
                ode_acc += r.stats["steps"]
                ode_rej += r.stats["rejected"]
                halt_reason = None if r.halt is None else _classify_halt(r.halt, r.stopped, c_cells_set)
                if r.halt is not None and r.halt.t <= 0.0:
                    s_arr = np.zeros(0, dtype=float)
                    y_arr = np.zeros((0, c.n), dtype=float)
                    p_arr = np.zeros((0, c.n), dtype=bool)
                else:
                    keep = np.r_[np.diff(r.t) > 0.0, True] if len(r.t) else np.zeros(0, dtype=bool)
                    s_arr = r.t[keep].copy()
                    y_arr = r.y[keep].copy()
                    p_arr = r.present[keep].copy()
                traj_list.append(TransTrajectory(
                    b=b, xi_std=float(xi_nodes[b]), xi_phys=xi_phys, s_stop=s_stop,
                    s=s_arr, y=y_arr, present=p_arr,
                    halt=r.halt, halt_reason=halt_reason, stats=dict(r.stats),
                ))
            trajectories = tuple(traj_list)
        else:
            fallback_states = {}
            fb_scorer = prepare_fallback_scorer(dm, base, did, m_coarse, config, _prep=prep)
            for a in range(n_u):
                for b in range(n_xi):
                    ev = eval_fallback_node(
                        dm, base, did, float(u_nodes[a]), float(xi_nodes[b]),
                        m_coarse, config,
                        a=a, b=b,
                        tau_h=float(tau_nodes[a]),
                        xi_phys=float(xi_phys_nodes[b]),
                        log_u_prior=float(log_u_priors[a]),
                        log_xi_prior=float(log_xi_priors[b]),
                        scorer=fb_scorer,
                    )
                    ode_walks += ev.ode_walks
                    ode_acc += ev.ode_steps_accepted
                    ode_rej += ev.ode_steps_rejected
                    fallback_states[(a, b)] = ev.course
                    if ev.failure_reason is not None:
                        failures[ev.failure_reason] += 1
                    else:
                        ell[a, b] = ev.ell

        # Temporary DiseaseSweep shell so _read_disease_point is the one and only state-reading path
        ds = DiseaseSweep(
            disease_id=did, l1=-math.inf, mode=mode, mode_basis=mode_basis, bounds=bounds,
            n_u=n_u, n_xi=n_xi, h_u=h_u, h_xi=h_xi, area=area,
            u_nodes=u_nodes, xi_nodes=xi_nodes, tau_nodes=tau_nodes, xi_phys_nodes=xi_phys_nodes,
            ell=ell, cells=(), trajectories=trajectories, fallback_states=fallback_states,
            failures=failures, valid_cells=0, total_cells=n_u * n_xi, all_failed=True,
            ode_walks=ode_walks, ode_steps_accepted=ode_acc, ode_steps_rejected=ode_rej,
        )

        if mode == MODE_TRANSLATION:
            prop_cache: dict[int, float] = {}

            def log_propensity_at(a_idx: int) -> float:
                if a_idx not in prop_cache:
                    t_on = T0_CASE - float(tau_nodes[a_idx])
                    pt = base.mu_pre(t_on)
                    tw = base.sch.t_start if t_on < base.t_traj_start else base.t_end + t_on
                    hz_in = {
                        n: (base.sch.ref_age + tw / HOURS_PER_YEAR if n == CLOCK else base.sch.value(n, tw))
                        for n in hz_in_names
                    }
                    y_pre = np.where(pt.present, pt.y, 0.0)
                    if not _propensity_domain_ok(d, hz.index, y_pre, pt.present, hz_in):
                        prop_cache[a_idx] = math.nan
                    else:
                        with np.errstate(all="ignore"):
                            lr, _, _ = hz.log_rate(y_pre, pt.present, hz_in)
                        prop_cache[a_idx] = float(lr) + log_pres_over_year
                return prop_cache[a_idx]

            n_times = len(m_coarse.times)
            ys_buf = np.zeros((n_times, c.n), dtype=float)
            pr_buf = np.zeros((n_times, c.n), dtype=bool)

            for a in range(n_u):
                tau_a = float(tau_nodes[a])
                t_onset = T0_CASE - tau_a
                needed_s = [tau_a + (tm - T0_CASE) for tm in m_coarse.times if tm > t_onset]
                for b in range(n_xi):
                    assert trajectories is not None
                    traj = trajectories[b]
                    sf = traj.s_fail
                    if sf is not None and (sf <= 0.0 or any(s >= sf for s in needed_s)):
                        assert traj.halt_reason is not None
                        failures[traj.halt_reason] += 1
                        continue

                    state_bad = False
                    derived_bad = False
                    for k, tm in enumerate(m_coarse.times):
                        pt = _read_disease_point(ds, base, a, b, tm, p_h0_points)
                        if tm > t_onset and background.outside(c, pt.y, pt.present, "coarse"):
                            state_bad = True
                            break
                        pr_buf[k] = pt.present
                        ys_buf[k] = np.where(pt.present, pt.y, 0.0)
                        if has_derived and tm > t_onset:
                            if not _derived_valid(c, ys_buf[k], pr_buf[k], obs_input_vecs[k], tm, slopes=False):
                                derived_bad = True
                                break
                    if state_bad:
                        failures[FAIL_STATE_OUT_OF_DOMAIN] += 1
                        continue
                    if derived_bad:
                        failures[FAIL_DERIVED_NONFINITE] += 1
                        continue

                    if n_times > 0:
                        rd = coarse_findings(ys_buf, pr_buf)
                        if any("读的代数量 " in prob for prob in coarse_findings.problems):
                            failures[FAIL_DERIVED_NONFINITE] += 1
                            continue
                        if coarse_findings.problems or not math.isfinite(rd.logp):
                            failures[FAIL_LIKELIHOOD_OR_AX] += 1
                            continue
                        g_obs = rd.grad.sum(axis=0)
                        nonempty_rows = [r for r in rd.info if r.shape[0] > 0]
                        R_obs = np.vstack(nonempty_rows) if nonempty_rows else np.zeros((0, c.n), dtype=float)
                        proj = project_axes(g_obs, R_obs, J_t0)
                        if proj is None:
                            if has_derived and any(
                                not _derived_valid(c, ys_buf[k], pr_buf[k], obs_input_vecs[k], tm, slopes=True)
                                for k, tm in enumerate(m_coarse.times) if tm > t_onset
                            ):
                                failures[FAIL_DERIVED_NONFINITE] += 1
                            else:
                                failures[FAIL_LIKELIHOOD_OR_AX] += 1
                            continue
                        loglik_val = float(rd.logp)
                        delta_ax = proj[2]
                    else:
                        loglik_val = 0.0
                        delta_ax = 0.0

                    if not math.isfinite(loglik_val + delta_ax):
                        failures[FAIL_LIKELIHOOD_OR_AX] += 1
                        continue
                    lp_prop = log_propensity_at(a)
                    if not math.isfinite(lp_prop):
                        failures[FAIL_PROPENSITY_NONFINITE] += 1
                        continue
                    total_ell = loglik_val + lp_prop + float(log_u_priors[a]) + float(log_xi_priors[b]) + delta_ax
                    if not math.isfinite(total_ell):
                        failures[
                            FAIL_PROPENSITY_NONFINITE
                            if abs(lp_prop) > abs(loglik_val + delta_ax)
                            else FAIL_LIKELIHOOD_OR_AX
                        ] += 1
                        continue
                    ell[a, b] = float(total_ell)

        areas = np.full((n_u, n_xi), area, dtype=float)
        l1 = area_logsumexp(areas, ell)
        valid_cells = int(np.sum(np.isfinite(ell)))
        is_all_failed = valid_cells == 0
        if is_all_failed:
            failed_names.append(did)
        for reason, cnt in failures.items():
            total_failures[reason] += cnt

        cells = tuple(
            GridPoint(a=a, b=b, u=float(u_nodes[a]), xi=float(xi_nodes[b]), area=area, ell=float(ell[a, b]))
            for a in range(n_u)
            for b in range(n_xi)
        )
        ds.l1 = l1
        ds.cells = cells
        ds.valid_cells = valid_cells
        ds.all_failed = is_all_failed
        diseases_out[did] = ds

    return SweepResult(
        base=base,
        m_coarse=m_coarse,
        diseases=diseases_out,
        all_failed=tuple(failed_names),
        failures=total_failures,
        coarse_weights=tuple(float(w) for w in coarse_findings.weights.tolist()),
        coarse_series={oid: dict(st) for oid, st in coarse_findings.series.items()},
    )


def summary(result: SweepResult) -> dict[str, Any]:
    """JSON-ready summary of a SweepResult for ``res["s12"]["coarse_sweep"]``."""
    mc = result.m_coarse
    ranked = sorted(
        ((did, ds.l1) for did, ds in result.diseases.items() if math.isfinite(ds.l1)),
        key=lambda item: (-item[1], item[0]),
    )
    per_disease: dict[str, Any] = {}
    for did, ds in result.diseases.items():
        mb = ds.mode_basis
        entry: dict[str, Any] = {
            "l1": ds.l1,
            "mode": ds.mode,
            "mode_basis": {
                "window_open_h": list(mb.window_open_h),
                "m_sweep_nonempty": mb.m_sweep_nonempty,
                "bg_events_in_window": [[t, name] for t, name in mb.bg_events_in_window],
                "tx_jumps_in_window": [[t, tid, kind] for t, tid, kind in mb.tx_jumps_in_window],
            },
            "u_max": ds.bounds.u_max,
            "u_hi": ds.bounds.u_hi,
            "u_lo": ds.bounds.u_lo,
            "tau_sweep_h": ds.bounds.tau_sweep,
            "xi_half_width": ds.bounds.xi_half,
            "n_u": ds.n_u,
            "n_xi": ds.n_xi,
            "h_u": ds.h_u,
            "h_xi": ds.h_xi,
            "area": ds.area,
            "valid_cells": ds.valid_cells,
            "total_cells": ds.total_cells,
            "all_failed": ds.all_failed,
            "failures": dict(ds.failures),
            "ode_walks": ds.ode_walks,
            "ode_steps_accepted": ds.ode_steps_accepted,
            "ode_steps_rejected": ds.ode_steps_rejected,
            "grid": [[pt.u, pt.xi, pt.area, pt.ell] for pt in ds.cells],
        }
        if ds.trajectories is not None:
            entry["trajectories"] = [
                {
                    "b": tr.b,
                    "xi": tr.xi_std,
                    "xi_phys": tr.xi_phys,
                    "s_stop_h": tr.s_stop,
                    "s_fail_h": tr.s_fail,
                    "halt_kind": None if tr.halt is None else tr.halt.kind,
                    "samples": int(len(tr.s)),
                }
                for tr in ds.trajectories
            ]
        if ds.fallback_states is not None:
            entry["fallback_states"] = {
                "stored_nodes": sum(1 for fb in ds.fallback_states.values() if fb.halt_reason is None),
                "total_nodes": len(ds.fallback_states),
                "times_h": list(mc.times),
            }
        per_disease[did] = entry

    if len(result.coarse_weights) != len(mc.readings):
        raise ValueError(
            f"coarse_sweep.summary: coarse_weights 长度（{len(result.coarse_weights)}）"
            f"与 m_coarse.readings 长度（{len(mc.readings)}）不一致"
        )
    if len(mc.m_coarse_indices) != len(mc.readings):
        raise ValueError(
            f"coarse_sweep.summary: m_coarse_indices 长度（{len(mc.m_coarse_indices)}）"
            f"与 m_coarse.readings 长度（{len(mc.readings)}）不一致"
        )
    # 临时读法：结果文件 coarse_sweep 段为粗扫所见集合 M_coarse 附上逐条证据权 m_coarse_weights、逐条明细 m_coarse_findings 与按项汇总的
    # m_coarse_observation_series（{observation_id: {n, n_eff, weight}}），与第一层全集 M_all 的 findings[*].weight、observation_series 写法一致；
    # 时刻不明所见无单一状态读取时刻，m_coarse_findings[*].t_h 记 JSON null（None）。
    coarse_findings_out = [
        {
            "index": idx,
            "case_index": int(mc.m_coarse_indices[idx]),
            "observation_id": str(o.id),
            "t_h": None if t is None else float(likelihood.state_time(o, float(t))),
            "weight": float(result.coarse_weights[idx]),
        }
        for idx, (o, t, _, _) in enumerate(mc.readings)
    ]

    return {
        "t_tx_first_h": mc.t_tx_first,
        "m_sweep_count": len(mc.m_sweep_indices),
        "m_coarse_count": len(mc.m_coarse_indices),
        "m_coarse_indices": list(mc.m_coarse_indices),
        "m_coarse_times_h": list(mc.times),
        "m_coarse_weights": [float(w) for w in result.coarse_weights],
        "m_coarse_findings": coarse_findings_out,
        "m_coarse_observation_series": {
            oid: {
                "n": int(st["n"]),
                "n_eff": float(st["n_eff"]),
                "weight": float(st["weight"]),
            }
            for oid, st in result.coarse_series.items()
        },
        "sweep_nonempty": mc.sweep_nonempty,
        "delta_post_h": mc.delta_post,
        "diseases_count": len(result.diseases),
        "ranked": [[did, val] for did, val in ranked],
        "all_failed": list(result.all_failed),
        "failures": dict(result.failures),
        "diseases": per_disease,
    }
