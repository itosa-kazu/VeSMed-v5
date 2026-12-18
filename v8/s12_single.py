"""写法约定 12.2 第 3 条 (lines 971-980): single-disease 2D fixed-budget graded partition quadrature E(d).

Quadrature points are integration summation nodes (area * integrand summed over a strictly disjoint 2D partition of
standardized (u~, xi~) space):
- Step A (12.2 第 3 条 line 972): if u~_max,d > u~_hi,d^coarse and the highest-weight valid 12.1 cell lies on the
  rightmost column a = N_u - 1 (ties broken by 12.1 generation order (a, b) ascending; interior vs right-edge ties take
  the interior cell and do not trigger), append ``refine_chronic_tail_cells`` columns on
  [u~_hi,d^coarse, min(quad_u_half_width, u~_max,d)] crossed with the original N_xi rows.  Every supplementary cell is
  evaluated via ``s12_sweep.eval_fallback_node`` (12.1 fallback walk from real mu_pre(t0 - tau_a) with all real
  background events and treatments to max_{m in M_coarse} t_m, scored by the 12.1 5-term formula on M_coarse; scenario
  C failures get -inf and are counted across the 5 reasons of 12.1 第 3 条 line 928).  When the upper bound equals
  u~_hi,d^coarse, the interval width is 0 and is counted as triggered-with-empty-interval.
- Step B (12.2 第 3 条 lines 973-977): rank all valid level-1 cells (including valid Step A cells, each using its own
  area) by ln(h_u h_xi) + ell~ descending (ties: original 12.1 cells before Step A tail cells, each ordered by (a, b)
  ascending; rank #1 is the plateau reference top; if ``_unlisted_disease`` has 0 valid level-1 cells, pick the
  ``refine_single_cells`` original level-1 cells whose centers are closest in Euclidean distance to (0, 0)); take up to
  ``refine_single_cells`` cells (taking all when fewer valid level-1 cells exist, line 974), replace each selected cell
  with ``refine_sub_u x refine_sub_xi`` uniform midpoint level-2 subcells and evaluate base log-integrand ln pi~_0(n)
  (without Delta_ax^act) via ``s12_axis.eval_zero`` on observation set M; replace the single valid level-2 subcell with
  highest base log-mass ln(area_n) + ln pi~_0(n) by ``refine_zoom_sub_u x refine_zoom_sub_xi`` level-3 subcells (also
  evaluated for ln pi~_0(n) on M; if all level-2 subcells fail at z = 0, skip level-3 and keep zero-weight level-2
  placeholders to preserve disjoint partition area, line 975).  For remaining unrefined valid level-1 cells (line 976):
  * M_coarse == M: retain all of them (including unrefined valid Step A cells) directly with zero extra ODE walks;
  * M_coarse != M: re-evaluate on M at most ``refine_plateau_max_extra_cells`` cells within ``refine_plateau_gap_nats``
    of the #1 level-1 log-mass.
  Unified partition generation order (line 977): surviving level-2 -> level-3 -> retained / plateau level-1.
- Step C (12.2 第 2 条 line 951, 第 3 条 lines 978-980, scenario D line 996): select the single shared active-axis
  subset once on the valid partition node with highest base log-mass ln(area_n) + ln pi~_0(n) (ties by generation order;
  non-finite observation slopes mark ``trial_invalid``, count active-select fallback, and advance to the next candidate;
  all candidates failing -> ``failed_physical_boundary``); compute
  ln pi~_lin(n) = ln pi~_0(n) + Delta_ax^act(n) across all valid partition nodes; rank by w_n^(0) = area_n exp(ln pi~_lin)
  to pick upgrade set R reaching cumulative normalized weight ``ax_refine_mass_cover`` with |R| clamped to
  [1, ``ax_refine_max_nodes``]; run ``s12_axis.marginalize_node`` with explicit ``active`` on R (z = 0 failures become
  ``trial_invalid``), apply the R_ok w^(0)-weighted average shift delta_bar (0.0 if R_ok is empty) to valid nodes
  outside R, and sum E(d) = ln sum area_n exp(ln pi~_marg(n)) (all invalid -> ``failed_physical_boundary``), alongside
  card-internal diagnostic E_2(d) (replacing level-3 subcells by their parent level-2 subcell valued at
  ln pi~_lin + delta_bar) and the representative trajectory.
- Observation subset parameter M & coarse table (12.4 第 5 条 lines 1050-1054): accepts caller-provided M, M_coarse,
  and level-1 DiseaseSweep without re-running 12.1 forward ODEs.
"""
from __future__ import annotations

from collections import Counter
import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np

from . import background, disease as D, laplace_glue, likelihood, model_config, s12_axis, s12_base, s12_sweep
from .flux_compile import HOURS_PER_YEAR
from .flux_schema import CLOCK

UNLISTED_DISEASE_ID = "_unlisted_disease"

LEVEL_1 = 1
LEVEL_2 = 2
LEVEL_3 = 3

SRC_COARSE_RETAINED = "coarse_retained"
SRC_TAIL_RETAINED = "tail_retained"
SRC_PLATEAU_EXTRA = "plateau_extra"
SRC_SUB_LEVEL2 = "sub_level2"
SRC_ZOOM_LEVEL3 = "zoom_level3"

STATUS_OK = s12_axis.STATUS_OK
TRIAL_INVALID = s12_axis.TRIAL_INVALID
FAILED_PHYSICAL_BOUNDARY = "failed_physical_boundary"
LINEAR_ESTIMATE_NONFINITE = "LINEAR_ESTIMATE_NONFINITE"
NL_MARGINAL_NONFINITE = "NL_MARGINAL_NONFINITE"
ACTIVE_AXES_UNAVAILABLE = "ACTIVE_AXES_UNAVAILABLE"
E2_PARENT_INVALID_REASON_MISSING = "E2_PARENT_INVALID_REASON_MISSING"

_json_num = s12_axis._json_num
_json_array = s12_axis._json_array


# ---------------------------------------------- config reading (0.1 strict) ---

@dataclass(frozen=True)
class _SingleConfig:
    dt_pres: float
    rtol_acute: float
    atol_zero: float
    max_steps_acute: int
    quad_u_half_width: float
    quad_xi_half_width: float
    refine_chronic_tail_cells: int
    refine_single_cells: int
    refine_sub_u: int
    refine_sub_xi: int
    refine_zoom_sub_u: int
    refine_zoom_sub_xi: int
    refine_plateau_gap_nats: float
    refine_plateau_max_extra_cells: int
    active_axis_min_info: float
    active_axis_min_grad: float
    ax_gn_steps: int
    ax_gn_switch_q_nats: float
    ax_gn_tol_nats: float
    ax_gn_backtrack_max: int
    ax_refine_mass_cover: float
    ax_refine_max_nodes: int


def _pos_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) > 0.0):
        raise ValueError(f"{key} 须为有限正实数，读到 {v!r}")
    return float(v)


def _nonneg_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) >= 0.0):
        raise ValueError(f"{key} 须为有限非负实数（>= 0），读到 {v!r}")
    return float(v)


def _unit_hi_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
        and 0.0 < float(v) <= 1.0
    ):
        raise ValueError(f"{key} 须满足 0 < p <= 1.0，读到 {v!r}")
    return float(v)


def _pos_int(section: Mapping[str, Any], key: str) -> int:
    v = section[key]
    if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
        raise ValueError(f"{key} 须为正整数（int >= 1），读到 {v!r}")
    return int(v)


def _nonneg_int(section: Mapping[str, Any], key: str) -> int:
    v = section[key]
    if not (isinstance(v, int) and not isinstance(v, bool) and v >= 0):
        raise ValueError(f"{key} 须为非负整数（int >= 0），读到 {v!r}")
    return int(v)


def _read_single_config(config: model_config.Config) -> _SingleConfig:
    """约定 0.1 lines 34-38: read every required parameter without defaults; raise KeyError / ValueError on bad input."""
    mod = config.model
    inf = config.inference
    return _SingleConfig(
        dt_pres=_pos_real(mod, "presentation_window_h"),
        rtol_acute=_pos_real(inf, "ode_rtol_acute"),
        atol_zero=_pos_real(inf, "ode_atol_zero"),
        max_steps_acute=_pos_int(inf, "ode_max_steps_acute"),
        quad_u_half_width=_pos_real(inf, "quad_u_half_width"),
        quad_xi_half_width=_pos_real(inf, "quad_xi_half_width"),
        refine_chronic_tail_cells=_pos_int(inf, "refine_chronic_tail_cells"),
        refine_single_cells=_pos_int(inf, "refine_single_cells"),
        refine_sub_u=_pos_int(inf, "refine_sub_u"),
        refine_sub_xi=_pos_int(inf, "refine_sub_xi"),
        refine_zoom_sub_u=_pos_int(inf, "refine_zoom_sub_u"),
        refine_zoom_sub_xi=_pos_int(inf, "refine_zoom_sub_xi"),
        refine_plateau_gap_nats=_nonneg_real(inf, "refine_plateau_gap_nats"),
        refine_plateau_max_extra_cells=_nonneg_int(inf, "refine_plateau_max_extra_cells"),
        active_axis_min_info=_pos_real(inf, "active_axis_min_info"),
        active_axis_min_grad=_pos_real(inf, "active_axis_min_grad"),
        ax_gn_steps=_pos_int(inf, "ax_gn_steps"),
        ax_gn_switch_q_nats=_pos_real(inf, "ax_gn_switch_q_nats"),
        ax_gn_tol_nats=_pos_real(inf, "ax_gn_tol_nats"),
        ax_gn_backtrack_max=_pos_int(inf, "ax_gn_backtrack_max"),
        ax_refine_mass_cover=_unit_hi_real(inf, "ax_refine_mass_cover"),
        ax_refine_max_nodes=_pos_int(inf, "ax_refine_max_nodes"),
    )


# ------------------------------------- pure geometry & accounting functions ---

@dataclass(frozen=True)
class CellRect:
    u: float
    xi: float
    u_lo: float
    u_hi: float
    xi_lo: float
    xi_hi: float
    area: float
    level: int
    source: str


@dataclass(frozen=True)
class Level1Cell:
    gen_order: int
    a: int
    b: int
    u: float
    xi: float
    u_lo: float
    u_hi: float
    xi_lo: float
    xi_hi: float
    area: float
    ell: float
    is_tail: bool = False

    @property
    def valid(self) -> bool:
        return math.isfinite(self.ell)

    @property
    def log_mass(self) -> float:
        return (math.log(self.area) + self.ell) if math.isfinite(self.ell) else -math.inf

    def to_rect(self, source: str) -> CellRect:
        return CellRect(
            u=self.u,
            xi=self.xi,
            u_lo=self.u_lo,
            u_hi=self.u_hi,
            xi_lo=self.xi_lo,
            xi_hi=self.xi_hi,
            area=self.area,
            level=LEVEL_1,
            source=source,
        )


@dataclass(frozen=True)
class TailSpec:
    a: int
    b: int
    u: float
    xi: float
    u_lo: float
    u_hi: float
    xi_lo: float
    xi_hi: float
    area: float


@dataclass(frozen=True)
class TailPlan:
    triggered: bool
    empty_interval: bool
    u_lo: float
    u_hi: float
    h_u: float
    specs: tuple[TailSpec, ...]


@dataclass(frozen=True)
class StepBLevel1Plan:
    unlisted_fallback: bool
    top_log_mass: float
    split_cells: tuple[Level1Cell, ...]
    retained_cells: tuple[Level1Cell, ...]
    plateau_cells: tuple[Level1Cell, ...]
    plateau_skipped_by_gap: int
    plateau_skipped_by_cap: int


@dataclass(frozen=True)
class StepCAccounting:
    r_indices: tuple[int, ...]
    r_ok_indices: tuple[int, ...]
    r_invalid_indices: tuple[int, ...]
    r_nonfinite_indices: tuple[int, ...]
    e2_parent_invalid: bool
    delta_bar: float
    ln_pi_margs: tuple[float, ...]
    evidence: float
    e2_diagnostic: float
    failed_physical_boundary: bool
    representative_index: int | None


def grid_edges(lo: float, hi: float, n: int) -> tuple[float, ...]:
    """Exact shared boundary coordinates of ``n`` uniform cells on ``[lo, hi]`` (first == lo, last == hi)."""
    if not (isinstance(n, int) and not isinstance(n, bool) and n >= 1):
        raise ValueError(f"分段格数须为正整数，读到 {n!r}")
    lo_f, hi_f = float(lo), float(hi)
    if not (math.isfinite(lo_f) and math.isfinite(hi_f) and hi_f > lo_f):
        raise ValueError(f"求积区间须满足有限 lo < hi，读到 [{lo!r}, {hi!r}]")
    span = hi_f - lo_f
    edges = [lo_f]
    for k in range(1, n):
        edges.append(lo_f + (k * span) / n)
    edges.append(hi_f)
    return tuple(edges)


def subdivide_rect(
    rect: CellRect,
    n_sub_u: int,
    n_sub_xi: int,
    *,
    next_level: int,
    source: str,
) -> tuple[CellRect, ...]:
    """12.2 第 3 条 lines 974-975: replace one parent rectangle by ``n_sub_u x n_sub_xi`` disjoint midpoint subcells
    with subcell area = parent area / (n_sub_u * n_sub_xi)."""
    u_edges = grid_edges(rect.u_lo, rect.u_hi, n_sub_u)
    xi_edges = grid_edges(rect.xi_lo, rect.xi_hi, n_sub_xi)
    u_nodes, _ = s12_sweep.midpoint_grid(rect.u_lo, rect.u_hi, n_sub_u)
    xi_nodes, _ = s12_sweep.midpoint_grid(rect.xi_lo, rect.xi_hi, n_sub_xi)
    sub_area = float(rect.area) / (n_sub_u * n_sub_xi)
    out: list[CellRect] = []
    for i in range(n_sub_u):
        u_mid = float(u_nodes[i])
        for j in range(n_sub_xi):
            xi_mid = float(xi_nodes[j])
            out.append(
                CellRect(
                    u=u_mid,
                    xi=xi_mid,
                    u_lo=u_edges[i],
                    u_hi=u_edges[i + 1],
                    xi_lo=xi_edges[j],
                    xi_hi=xi_edges[j + 1],
                    area=sub_area,
                    level=next_level,
                    source=source,
                )
            )
    return tuple(out)


def verify_disjoint_and_area(
    rects: Sequence[CellRect],
    covered_areas: Sequence[float],
) -> tuple[bool, float, float]:
    """Check strict pairwise open-interior disjointness of ``rects`` and return ``(disjoint, sum_rect_area, sum_covered)``
    summed via ``math.fsum``."""
    for r in rects:
        if not (
            math.isfinite(r.u_lo)
            and math.isfinite(r.u_hi)
            and math.isfinite(r.xi_lo)
            and math.isfinite(r.xi_hi)
            and math.isfinite(r.area)
            and r.u_hi > r.u_lo
            and r.xi_hi > r.xi_lo
            and r.area > 0.0
        ):
            return False, math.nan, math.nan
    sum_rects = float(math.fsum(r.area for r in rects))
    sum_cov = float(math.fsum(float(a) for a in covered_areas))
    n_r = len(rects)
    for i in range(n_r):
        ri = rects[i]
        for j in range(i + 1, n_r):
            rj = rects[j]
            u_overlap = min(ri.u_hi, rj.u_hi) > max(ri.u_lo, rj.u_lo)
            xi_overlap = min(ri.xi_hi, rj.xi_hi) > max(ri.xi_lo, rj.xi_lo)
            if u_overlap and xi_overlap:
                return False, sum_rects, sum_cov
    return True, sum_rects, sum_cov


def plan_chronic_tail(
    bounds: s12_sweep.CoarseBounds,
    n_u: int,
    xi_nodes: Sequence[float],
    h_xi: float,
    base_cells: Sequence[s12_sweep.GridPoint],
    quad_u_half_width: float,
    n_tail_u: int,
) -> TailPlan:
    """12.2 第 3 条 line 972: Step A trigger check and supplementary right-tail midpoint grid on [u_hi, min(u_half, u_max)]."""
    if not (isinstance(n_u, int) and not isinstance(n_u, bool) and n_u >= 1):
        raise ValueError(f"n_u 须为正整数，读到 {n_u!r}")
    if not (isinstance(n_tail_u, int) and not isinstance(n_tail_u, bool) and n_tail_u >= 1):
        raise ValueError(f"refine_chronic_tail_cells 须为正整数，读到 {n_tail_u!r}")
    u_hi = float(bounds.u_hi)
    u_max = float(bounds.u_max)
    if not (u_max > u_hi):
        return TailPlan(False, False, u_hi, u_hi, 0.0, ())

    valid_pts = [pt for pt in base_cells if math.isfinite(float(pt.ell))]
    if not valid_pts:
        return TailPlan(False, False, u_hi, u_hi, 0.0, ())

    # 约定 12.2 第 3 条 972 行：12.1 最高权重一级格同值按生成序 (a, b) 升序取先出者，内列与右列逐位同值时取内列、不触发。
    best = max(
        valid_pts,
        key=lambda pt: (math.log(float(pt.area)) + float(pt.ell), -int(pt.a), -int(pt.b)),
    )
    if int(best.a) != n_u - 1:
        return TailPlan(False, False, u_hi, u_hi, 0.0, ())

    tail_u_hi = min(float(quad_u_half_width), u_max)
    if tail_u_hi <= u_hi:
        return TailPlan(True, True, u_hi, tail_u_hi, 0.0, ())

    n_xi = len(xi_nodes)
    u_tail_nodes, h_u_tail = s12_sweep.midpoint_grid(u_hi, tail_u_hi, n_tail_u)
    u_tail_edges = grid_edges(u_hi, tail_u_hi, n_tail_u)
    xi_edges = grid_edges(-float(bounds.xi_half), float(bounds.xi_half), n_xi)
    tail_area = h_u_tail * float(h_xi)
    specs: list[TailSpec] = []
    for a_t in range(n_tail_u):
        for b in range(n_xi):
            specs.append(
                TailSpec(
                    a=n_u + a_t,
                    b=b,
                    u=float(u_tail_nodes[a_t]),
                    xi=float(xi_nodes[b]),
                    u_lo=u_tail_edges[a_t],
                    u_hi=u_tail_edges[a_t + 1],
                    xi_lo=xi_edges[b],
                    xi_hi=xi_edges[b + 1],
                    area=tail_area,
                )
            )
    return TailPlan(True, False, u_hi, tail_u_hi, h_u_tail, tuple(specs))


def plan_step_b_level1(
    cells: Sequence[Level1Cell],
    *,
    is_unlisted: bool,
    coarse_equals_all: bool,
    refine_single_cells: int,
    plateau_gap_nats: float,
    plateau_max_extra: int,
) -> StepBLevel1Plan:
    """12.2 第 3 条 lines 973-976: choose level-1 cells to split into level-2 and remaining retained / plateau cells."""
    valid_cells = [c for c in cells if c.valid]
    if not valid_cells:
        if is_unlisted:
            orig_cells = [c for c in cells if not c.is_tail]
            by_center = sorted(orig_cells, key=lambda c: (c.u * c.u + c.xi * c.xi, c.gen_order))
            return StepBLevel1Plan(
                unlisted_fallback=True,
                top_log_mass=-math.inf,
                split_cells=tuple(by_center[:refine_single_cells]),
                retained_cells=(),
                plateau_cells=(),
                plateau_skipped_by_gap=0,
                plateau_skipped_by_cap=0,
            )
        return StepBLevel1Plan(
            unlisted_fallback=False,
            top_log_mass=-math.inf,
            split_cells=(),
            retained_cells=(),
            plateau_cells=(),
            plateau_skipped_by_gap=0,
            plateau_skipped_by_cap=0,
        )

    # 约定 12.2 第 3 条 973 行：有效一级格按 ln(h_u h_xi) + ell~ 降序，同值原 12.1 格在前、步骤 A 补格在后且各自按 (a, b) 升序，第 1 名为高原比较用的「首位」。
    ranked = sorted(valid_cells, key=lambda c: (-c.log_mass, c.gen_order))
    top_mass = ranked[0].log_mass
    # 约定 12.2 第 3 条 974 行：取前 refine_single_cells 个一级格，有效一级格不足该数时全取。
    split_cells = tuple(ranked[:refine_single_cells])
    rest = ranked[refine_single_cells:]

    if coarse_equals_all:
        return StepBLevel1Plan(
            unlisted_fallback=False,
            top_log_mass=top_mass,
            split_cells=split_cells,
            retained_cells=tuple(rest),
            plateau_cells=(),
            plateau_skipped_by_gap=0,
            plateau_skipped_by_cap=0,
        )

    within_gap = [c for c in rest if (top_mass - c.log_mass) <= plateau_gap_nats]
    skipped_gap = len(rest) - len(within_gap)
    chosen_plateau = tuple(within_gap[:plateau_max_extra])
    skipped_cap = len(within_gap) - len(chosen_plateau)
    return StepBLevel1Plan(
        unlisted_fallback=False,
        top_log_mass=top_mass,
        split_cells=split_cells,
        retained_cells=(),
        plateau_cells=chosen_plateau,
        plateau_skipped_by_gap=skipped_gap,
        plateau_skipped_by_cap=skipped_cap,
    )


def pick_zoom_index(areas: Sequence[float], ln_pi0s: Sequence[float]) -> int | None:
    """12.2 第 3 条 line 975: pick the 1 valid level-2 subcell with highest ln(area_n) + ln pi~_0(n) (ties by order)."""
    if len(areas) != len(ln_pi0s):
        raise ValueError(f"areas 与 ln_pi0s 长度须一致，读到 {len(areas)} 与 {len(ln_pi0s)}")
    best_idx: int | None = None
    best_mass = -math.inf
    for idx, (a, lp0) in enumerate(zip(areas, ln_pi0s)):
        a_f, lp0_f = float(a), float(lp0)
        if not (a_f > 0.0 and math.isfinite(a_f)):
            raise ValueError(f"格面积须为有限正实数，读到 {a!r}")
        if math.isnan(lp0_f) or lp0_f == math.inf:
            raise ValueError(f"ln pi~_0 只能为有限实数或 -inf，读到 {lp0!r}")
        if not math.isfinite(lp0_f):
            continue
        mass = math.log(a_f) + lp0_f
        if best_idx is None or mass > best_mass:
            best_idx = idx
            best_mass = mass
    return best_idx


def pick_reference_index(areas: Sequence[float], ln_pi0s: Sequence[float]) -> int | None:
    """12.2 第 2 条 line 951 & 第 3 条 line 978: active-axis reference node maximizing ln(area_n) + ln pi~_0(n)."""
    return pick_zoom_index(areas, ln_pi0s)


def select_upgrade_indices(
    areas: Sequence[float],
    ln_pi_lins: Sequence[float],
    mass_cover: float,
    max_nodes: int,
) -> tuple[int, ...]:
    """12.2 第 3 条 line 978: sort valid nodes by w_n^(0) = area_n exp(ln pi~_lin(n)) descending, take cumulative
    normalized mass >= ``mass_cover`` clamped to ``[1, max_nodes]``."""
    if len(areas) != len(ln_pi_lins):
        raise ValueError(f"areas 与 ln_pi_lins 长度须一致，读到 {len(areas)} 与 {len(ln_pi_lins)}")
    if not (0.0 < float(mass_cover) <= 1.0 and math.isfinite(float(mass_cover))):
        raise ValueError(f"ax_refine_mass_cover 须满足 0 < p <= 1.0，读到 {mass_cover!r}")
    if not (isinstance(max_nodes, int) and not isinstance(max_nodes, bool) and max_nodes >= 1):
        raise ValueError(f"ax_refine_max_nodes 须为正整数，读到 {max_nodes!r}")

    log_w0: dict[int, float] = {}
    for idx, (a, llin) in enumerate(zip(areas, ln_pi_lins)):
        a_f, llin_f = float(a), float(llin)
        if not (a_f > 0.0 and math.isfinite(a_f)):
            raise ValueError(f"格面积须为有限正实数，读到 {a!r}")
        if math.isnan(llin_f) or llin_f == math.inf:
            raise ValueError(f"ln pi~_lin 只能为有限实数或 -inf，读到 {llin!r}")
        if math.isfinite(llin_f):
            log_w0[idx] = math.log(a_f) + llin_f

    if not log_w0:
        return ()

    ranked = sorted(log_w0, key=lambda idx: (-log_w0[idx], idx))
    top = log_w0[ranked[0]]
    unnorm = [math.exp(log_w0[idx] - top) for idx in ranked]
    denom = float(sum(unnorm))
    cap = min(len(ranked), max_nodes)
    cum = 0.0
    for k in range(1, cap + 1):
        cum += unnorm[k - 1] / denom
        if cum >= float(mass_cover):
            return tuple(ranked[:k])
    return tuple(ranked[:cap])


def combine_step_c(
    areas: Sequence[float],
    levels: Sequence[int],
    ln_pi0s: Sequence[float],
    ln_pi_lins: Sequence[float],
    r_indices: Sequence[int],
    r_outcomes: Mapping[int, tuple[bool, float, float, float]],
    *,
    zoom_parent_area: float | None = None,
    zoom_parent_ln_pi_lin: float = -math.inf,
) -> StepCAccounting:
    """12.2 第 3 条 lines 978-980: pure Step C accounting for R_ok, delta_bar, E(d), diagnostic E_2(d) and rep node."""
    n = len(areas)
    if not (len(levels) == n and len(ln_pi0s) == n and len(ln_pi_lins) == n):
        raise ValueError("areas、levels、ln_pi0s、ln_pi_lins 长度须一致")

    r_tuple = tuple(int(i) for i in r_indices)
    r_set = set(r_tuple)
    r_ok: list[int] = []
    r_bad: list[int] = []
    r_nonfinite: list[int] = []
    for idx in r_tuple:
        if idx not in r_outcomes:
            raise KeyError(f"升级集合节点 {idx} 缺少非线性边际化结果")
        ok, lp_marg, nl_shift, _ = r_outcomes[idx]
        if ok and math.isfinite(float(lp_marg)) and math.isfinite(float(nl_shift)):
            r_ok.append(idx)
        else:
            r_bad.append(idx)
            if ok:
                r_nonfinite.append(idx)
    r_ok_tuple = tuple(r_ok)
    r_ok_set = set(r_ok_tuple)

    if r_ok_tuple:
        log_w_ok = [math.log(float(areas[idx])) + float(ln_pi_lins[idx]) for idx in r_ok_tuple]
        top_ok = max(log_w_ok)
        raw_w = [math.exp(lw - top_ok) for lw in log_w_ok]
        w_sum = float(sum(raw_w))
        delta_bar = float(
            sum((w / w_sum) * float(r_outcomes[idx][2]) for w, idx in zip(raw_w, r_ok_tuple))
        )
    else:
        delta_bar = 0.0

    margs: list[float] = []
    for i in range(n):
        llin_i = float(ln_pi_lins[i])
        if not math.isfinite(llin_i):
            margs.append(-math.inf)
        elif i in r_set:
            margs.append(float(r_outcomes[i][1]) if i in r_ok_set else -math.inf)
        else:
            margs.append(llin_i + delta_bar)
    margs_tuple = tuple(margs)

    evidence = s12_sweep.area_logsumexp(areas, margs_tuple) if n > 0 else -math.inf
    valid_marg_indices = [i for i, v in enumerate(margs_tuple) if math.isfinite(v)]
    failed_boundary = len(valid_marg_indices) == 0

    if r_ok_tuple:
        rep_idx: int | None = max(r_ok_tuple, key=lambda i: (margs_tuple[i], -i))
    elif valid_marg_indices:
        rep_idx = max(valid_marg_indices, key=lambda i: (float(ln_pi_lins[i]), -i))
    else:
        rep_idx = None

    # Card-internal diagnostic E_2(d): replace all level-3 zoom subcells back with their parent level-2 subcell
    # valued at ln pi~_lin(parent) + delta_bar (only reported as a diagnostic, never mixed into E(d)).
    has_l3 = any(int(lv) == LEVEL_3 for lv in levels)
    e2_parent_bad = False
    if has_l3 and zoom_parent_area is not None:
        diag_areas = [float(a) for a, lv in zip(areas, levels) if int(lv) != LEVEL_3]
        diag_vals = [float(v) for v, lv in zip(margs_tuple, levels) if int(lv) != LEVEL_3]
        diag_areas.append(float(zoom_parent_area))
        zp_lin = float(zoom_parent_ln_pi_lin)
        zp_diag_val = (zp_lin + delta_bar) if math.isfinite(zp_lin) else -math.inf
        e2_parent_bad = not math.isfinite(zp_diag_val)
        diag_vals.append(zp_diag_val)
        e2_diag = s12_sweep.area_logsumexp(diag_areas, diag_vals) if diag_areas else -math.inf
    else:
        e2_diag = evidence

    return StepCAccounting(
        r_indices=r_tuple,
        r_ok_indices=r_ok_tuple,
        r_invalid_indices=tuple(r_bad),
        r_nonfinite_indices=tuple(r_nonfinite),
        e2_parent_invalid=e2_parent_bad,
        delta_bar=delta_bar,
        ln_pi_margs=margs_tuple,
        evidence=evidence,
        e2_diagnostic=e2_diag,
        failed_physical_boundary=failed_boundary,
        representative_index=rep_idx,
    )


# ------------------------------------------------------- result data types ---

@dataclass(frozen=True)
class PartitionNode:
    index: int
    u: float
    xi: float
    u_lo: float
    u_hi: float
    xi_lo: float
    xi_hi: float
    area: float
    level: int
    source: str
    valid: bool
    status: str
    failure_reason: str | None
    ln_pi0: float
    ln_pi_lin: float
    ln_pi_marg: float
    in_r: bool
    in_r_ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": int(self.index),
            "u_tilde": _json_num(self.u),
            "xi_tilde": _json_num(self.xi),
            "u_lo": _json_num(self.u_lo),
            "u_hi": _json_num(self.u_hi),
            "xi_lo": _json_num(self.xi_lo),
            "xi_hi": _json_num(self.xi_hi),
            "area": _json_num(self.area),
            "level": int(self.level),
            "source": self.source,
            "valid": bool(self.valid),
            "status": self.status,
            "failure_reason": self.failure_reason,
            "ln_pi0": _json_num(self.ln_pi0),
            "ln_pi_lin": _json_num(self.ln_pi_lin),
            "ln_pi_marg": _json_num(self.ln_pi_marg),
            "in_r": bool(self.in_r),
            "in_r_ok": bool(self.in_r_ok),
        }


@dataclass(frozen=True)
class UpgradeNodeDiag:
    node_index: int
    u: float
    xi: float
    area: float
    level: int
    valid: bool
    status: str
    failure_reason: str | None
    ln_z_lin: float
    ln_z_nl: float
    nl_minus_lin: float
    grad_norm: float
    z_star: np.ndarray
    stop_reason: str | None = None
    q_rem_star: float = math.nan
    phase1_steps: int | None = None
    phase2_steps: int | None = None
    stop_stage: str | None = None
    switch_round: int | None = None
    max_step_norm: float | None = None
    pos_obs_zero_curv_count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_index": int(self.node_index),
            "u_tilde": _json_num(self.u),
            "xi_tilde": _json_num(self.xi),
            "area": _json_num(self.area),
            "level": int(self.level),
            "valid": bool(self.valid),
            "status": self.status,
            "failure_reason": self.failure_reason,
            "ln_z_lin": _json_num(self.ln_z_lin),
            "ln_z_nl": _json_num(self.ln_z_nl),
            "nl_minus_lin": _json_num(self.nl_minus_lin),
            "grad_norm": _json_num(self.grad_norm),
            "q_rem_star": _json_num(self.q_rem_star),
            "stop_reason": self.stop_reason,
            "phase1_steps": None if self.phase1_steps is None else int(self.phase1_steps),
            "phase2_steps": None if self.phase2_steps is None else int(self.phase2_steps),
            "stop_stage": self.stop_stage,
            "switch_round": None if self.switch_round is None else int(self.switch_round),
            "max_step_norm": None if self.max_step_norm is None else _json_num(self.max_step_norm),
            "pos_obs_zero_curv_count": (
                None if self.pos_obs_zero_curv_count is None else int(self.pos_obs_zero_curv_count)
            ),
            "z_star": _json_array(self.z_star),
        }


@dataclass
class SingleResult:
    disease_id: str
    evidence: float
    e2_diagnostic: float
    failed_physical_boundary: bool
    delta_bar: float
    nodes: tuple[PartitionNode, ...]
    covered_level1_area: float
    partition_area: float
    reference_node_index: int | None
    reference_node: PartitionNode | None
    active_axes: s12_axis.ActiveAxes | None
    r_indices: tuple[int, ...]
    r_ok_indices: tuple[int, ...]
    r_diagnostics: tuple[UpgradeNodeDiag, ...]
    representative_node_index: int | None
    representative_node: PartitionNode | None
    representative_z_star: np.ndarray
    representative_trajectory: s12_axis.NodeTrajectory | None
    tail_cells: tuple[s12_sweep.GridPoint, ...]
    counts: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "disease_id": self.disease_id,
            "evidence": _json_num(self.evidence),
            "e2_diagnostic": _json_num(self.e2_diagnostic),
            "failed_physical_boundary": bool(self.failed_physical_boundary),
            "delta_bar": _json_num(self.delta_bar),
            "covered_level1_area": _json_num(self.covered_level1_area),
            "partition_area": _json_num(self.partition_area),
            "nodes": [n.to_dict() for n in self.nodes],
            "reference_node_index": self.reference_node_index,
            "reference_node": None if self.reference_node is None else self.reference_node.to_dict(),
            "active_axes": None if self.active_axes is None else self.active_axes.to_dict(),
            "r_indices": list(self.r_indices),
            "r_ok_indices": list(self.r_ok_indices),
            "r_diagnostics": [d.to_dict() for d in self.r_diagnostics],
            "representative_node_index": self.representative_node_index,
            "representative_node": None if self.representative_node is None else self.representative_node.to_dict(),
            "representative_z_star": _json_array(self.representative_z_star),
            "representative_trajectory": (
                None if self.representative_trajectory is None else self.representative_trajectory.to_dict()
            ),
            "tail_cells": [
                {
                    "a": int(pt.a),
                    "b": int(pt.b),
                    "u_tilde": _json_num(pt.u),
                    "xi_tilde": _json_num(pt.xi),
                    "area": _json_num(pt.area),
                    "ell": _json_num(pt.ell),
                }
                for pt in self.tail_cells
            ],
            "counts": dict(self.counts),
        }


# ------------------------------------ observation subset & cached L1 glue ---

def _extract_readings(
    given: s12_sweep.CoarseSet | laplace_glue.Findings | Sequence[tuple[Any, float | None, Any, str | None]],
) -> tuple[tuple[Any, float | None, Any, str | None], ...]:
    if isinstance(given, s12_sweep.CoarseSet):
        return tuple(given.readings)
    if isinstance(given, laplace_glue.Findings):
        return tuple(given.readings)
    return tuple(given)


def _extract_coarse_T(
    given: s12_sweep.CoarseSet | laplace_glue.Findings | Sequence[tuple[Any, float | None, Any, str | None]],
) -> tuple[float, ...]:
    if isinstance(given, s12_sweep.CoarseSet):
        return tuple(given.times) if given.times else (s12_sweep.T0_CASE,)
    if isinstance(given, laplace_glue.Findings):
        return tuple(given.T)
    timed = sorted({likelihood.state_time(o, float(t)) for o, t, _, _ in given if t is not None})
    return tuple(timed) if timed else (s12_sweep.T0_CASE,)


def _reading_key(item: tuple[Any, float | None, Any, str | None]) -> tuple[Any, float | None, tuple[str, Any], str | None]:
    o, t, raw, unit = item
    oid = getattr(o, "id", id(o))
    if isinstance(raw, bool):
        rkey: tuple[str, Any] = ("bool", bool(raw))
    elif isinstance(raw, (int, float, np.number)):
        fv = float(raw)
        rkey = ("nan", 0) if math.isnan(fv) else ("num", fv)
    else:
        rkey = ("str", str(raw))
    ukey = None if unit is None else str(unit)
    tkey = None if t is None else float(t)
    return (oid, tkey, rkey, ukey)


def _check_coarse_subset(
    obs_readings: Sequence[tuple[Any, float, Any, str | None]],
    coarse_readings: Sequence[tuple[Any, float, Any, str | None]],
) -> bool:
    """Verify M_coarse <= M as multisets and return True iff M_coarse == M (12.2 line 976, 12.4 line 1052)."""
    c_counts = Counter(_reading_key(r) for r in coarse_readings)
    m_counts = Counter(_reading_key(r) for r in obs_readings)
    for k, cnt in c_counts.items():
        if cnt > m_counts[k]:
            raise ValueError("粗分观测集合包含不在当前观测集合 M 中的所见（M 与 M_coarse 不一致）")
    return len(coarse_readings) == len(obs_readings)


def _eval_retained_level1_cached(
    dm: D.DiseaseModel,
    base: s12_base.PreBase,
    ds: s12_sweep.DiseaseSweep,
    cell: Level1Cell,
    tail_course: s12_sweep.FallbackCourse | None,
    findings: laplace_glue.Findings,
    hz: D.Hazard,
    hz_in_names: Sequence[str],
    cfg: _SingleConfig,
) -> s12_axis.ZeroResult:
    """Reading of 约定 12.1 lines 923-927 & 12.2 lines 949-951, 976, 978 for unrefined valid level-1 cells when
    M_coarse == M (zero extra ODE walks):

    12.1's ell~_c includes the 30-axis closed-form gain Delta_ax^30(c), whereas 12.2 line 950 defines ln pi~_0(n)
    without any axis gain and line 951 defines ln pi~_lin(n) = ln pi~_0(n) + Delta_ax^act(n) projected strictly onto
    the single active-axis subset shared by all partition nodes of disease d.  Because M_coarse == M, every finding's
    state time t_m in M is already stored in 12.1's cached coarse states (``s12_sweep._read_disease_point`` for
    original cells; Step A's ``FallbackCourse`` for supplementary tail cells) and mu_pre(t0 - tau_c) is already
    cached on ``base``.  We read those cached states with zero ODE calls to form each retained cell's ``ZeroResult``
    and ln pi~_0(c) (= ell~_c - Delta_ax^30(c) on those cached states), after which Step C treats retained level-1
    cells on the same footing as refined level-2 / level-3 nodes: eligible as the active-axis reference node,
    projected onto the shared active axes via ``s12_axis.linear_estimate`` (zero ODEs) for ln pi~_lin(c), ranked by
    w_c^(0) for R, and either upgraded via ``s12_axis.marginalize_node`` if selected into R or shifted by delta_bar to
    ln pi~_marg(c) = ln pi~_lin(c) + delta_bar if outside R.

    Note on integrand trajectory caliber (12.1 line 920 vs 12.2 lines 974-976): a retained cell's ln pi~_0(c) is
    evaluated on 12.1's cached states; when disease d ran 12.1 in translation mode (``ds.mode == "translation"``),
    those cached states come from the translation trajectory (started from mu_pre(t0) with bg.* held at t0 and pre-t0
    steady-state medications), which is not the same integrand trajectory as refined level-2 / level-3 subcells (or
    Step A fallback cells) walked from real mu_pre(t0 - tau) with all real background events and treatments.
    """
    did = ds.disease_id
    d = dm.diseases[did]
    inst = s12_axis.Instance(did, cell.u, cell.xi)
    ln_std_prior = s12_axis.std_prior_logpdf(dm, (inst,))
    t_init = s12_axis.init_time(base, dm, (inst,), findings)
    obs_ts = s12_axis._obs_state_times(findings)
    t_stop = s12_axis._obs_max_time(obs_ts)

    def bad(reason: str, detail: str) -> s12_axis.ZeroResult:
        st = {
            "value_walks": 0,
            "ode_steps_accepted": 0,
            "ode_steps_rejected": 0,
            "walks": [],
            "trial_failures": {reason: 1},
            "failure_reason": reason,
            "failure_detail": [detail],
            "cached_from_level1": True,
        }
        return s12_axis.ZeroResult(False, TRIAL_INVALID, t_init, -math.inf, ln_std_prior, -math.inf, None, st)

    if not cell.is_tail:
        if ds.mode == s12_sweep.MODE_TRANSLATION and ds.trajectories is None:
            raise ValueError(f"{did}: 平移模式 DiseaseSweep 缺少 trajectories，无法零前推读取保留一级格 ({cell.a}, {cell.b})")
        if ds.mode != s12_sweep.MODE_TRANSLATION and ds.fallback_states is None:
            raise ValueError(f"{did}: 回退模式 DiseaseSweep 缺少 fallback_states，无法零前推读取保留一级格 ({cell.a}, {cell.b})")
    elif tail_course is None:
        raise ValueError(f"{did}: 步骤 A 补格 ({cell.a}, {cell.b}) 缺少已缓存的回退状态")

    pts: list[s12_base.Point] = []
    for tm in obs_ts:
        if cell.is_tail:
            assert tail_course is not None
            if tm not in tail_course.points:
                raise KeyError(f"{did}: 步骤 A 补格 ({cell.a}, {cell.b}) 未存时刻 t_m = {tm!r} h")
            pts.append(tail_course.points[tm])
        else:
            pts.append(s12_sweep._read_disease_point(ds, base, cell.a, cell.b, tm))

    if obs_ts:
        y_traj = np.stack([np.where(p.present, p.y, np.nan) for p in pts], axis=0)
        p_traj = np.stack([p.present.copy() for p in pts], axis=0)
    else:
        y_traj = np.zeros((0, base.c.n), dtype=float)
        p_traj = np.zeros((0, base.c.n), dtype=bool)
    traj = s12_axis.NodeTrajectory(t_init, t_stop, np.array(obs_ts, dtype=float), y_traj, p_traj)

    T_f = len(findings.times)
    ys_f = np.zeros((T_f, base.c.n), dtype=float)
    pr_f = np.zeros((T_f, base.c.n), dtype=bool)
    slot_of = {float(t): k for k, t in enumerate(findings.times)}
    for idx_t, ts in enumerate(obs_ts):
        k = slot_of[ts]
        ys_f[k] = np.where(p_traj[idx_t], y_traj[idx_t], 0.0)
        pr_f[k] = p_traj[idx_t]

    total_ll = findings.value(ys_f, pr_f)
    if findings.problems or not math.isfinite(float(total_ll)):
        msg = "; ".join(findings.problems) if findings.problems else f"观测对数似然非有限: {total_ll!r}"
        return bad(s12_axis.OBSERVATION_INVALID, msg)

    if not cell.is_tail and 0 <= cell.a < len(ds.tau_nodes):
        lag_h = float(ds.tau_nodes[cell.a])
    else:
        lag_h = float(d.lag.median_h) * math.exp(float(d.lag.log_sd) * float(cell.u))
    t_on = s12_sweep.T0_CASE - lag_h
    pt_on = base.mu_pre(t_on)
    y_on = np.where(pt_on.present, pt_on.y, 0.0)
    dom = background.outside(base.c, y_on, pt_on.present, f"t_onset = {t_on:.10g} h 的 mu_pre")
    if dom:
        return bad(s12_axis.PROPENSITY_OUT_OF_DOMAIN, dom[0].text())
    tw_on = max(base.sch.t_start, base.t_end + t_on)
    hz_in = {
        n: (base.sch.ref_age + tw_on / HOURS_PER_YEAR if n == CLOCK else base.sch.value(n, tw_on))
        for n in hz_in_names
    }
    if not s12_sweep._propensity_domain_ok(d, hz.index, y_on, pt_on.present, hz_in):
        return bad(s12_axis.PROPENSITY_NONFINITE, f"{did} @ {t_on:.10g} h: propensity 定义域越界")
    with np.errstate(all="ignore"):
        ln_lam_yr, _, _ = hz.log_rate(y_on, pt_on.present, hz_in)
    log_prop = float(ln_lam_yr) + math.log(cfg.dt_pres) - math.log(HOURS_PER_YEAR)
    if not math.isfinite(log_prop):
        return bad(s12_axis.PROPENSITY_NONFINITE, f"{did} @ {t_on:.10g} h: propensity = {log_prop!r}")

    f0 = float(total_ll) + log_prop
    if not math.isfinite(f0):
        return bad(s12_axis.OBSERVATION_INVALID, f"F(0) 非有限: {f0!r}")
    ln_pi0 = f0 + ln_std_prior
    st_ok = {
        "value_walks": 0,
        "ode_steps_accepted": 0,
        "ode_steps_rejected": 0,
        "walks": [],
        "trial_failures": {},
        "failure_reason": None,
        "failure_detail": [],
        "cached_from_level1": True,
    }
    return s12_axis.ZeroResult(True, STATUS_OK, t_init, f0, ln_std_prior, ln_pi0, traj, st_ok)


# ------------------------------------------------ main 12.2 item 3 entry ---

def evaluate_single(
    dm: D.DiseaseModel,
    base: s12_base.PreBase,
    ds: s12_sweep.DiseaseSweep,
    readings: laplace_glue.Findings | Sequence[tuple[Any, float, Any, str | None]],
    coarse_readings: s12_sweep.CoarseSet | laplace_glue.Findings | Sequence[tuple[Any, float, Any, str | None]],
    config: model_config.Config,
) -> SingleResult:
    """12.2 第 3 条 (lines 971-980): single-disease 2D graded partition quadrature E(d) on observation set ``readings``."""
    cfg = _read_single_config(config)
    did = ds.disease_id
    if did not in dm.diseases:
        raise KeyError(f"没有病 {did!r}")
    d = dm.diseases[did]

    obs_readings = _extract_readings(readings)
    c_readings = _extract_readings(coarse_readings)
    coarse_T = _extract_coarse_T(coarse_readings)
    coarse_equals_all = _check_coarse_subset(obs_readings, c_readings)
    findings = (
        readings
        if isinstance(readings, laplace_glue.Findings)
        else s12_axis.make_findings(base, obs_readings, config=config)
    )
    # 临时读法：约定 12.2 第 3 条（995 行）与 12.4 第 5 条（1067–1069 行）下，若留一法拿掉唯一一条就诊后带时刻读数且集合内含时刻不明读数，
    # 剩余读数多重集虽与 M_coarse 相同，但全时程 Findings.T 仍保留完整 T_all（含就诊后时刻），而 12.1 粗扫仅存 T_coarse 切片状态；
    # 故含时刻不明读数时须同时满足 tuple(findings.T) == coarse_T 方可判 M_coarse == M 零前推复用保留一级格。
    if coarse_equals_all and any(t is None for _, t, _, _ in obs_readings):
        coarse_equals_all = tuple(findings.T) == coarse_T

    if len(ds.cells) != ds.n_u * ds.n_xi:
        raise ValueError(f"{did}: 一级格数 {len(ds.cells)} 与 n_u * n_xi = {ds.n_u * ds.n_xi} 不一致")
    by_ab: dict[tuple[int, int], s12_sweep.GridPoint] = {}
    for pt in ds.cells:
        key = (int(pt.a), int(pt.b))
        if not (0 <= key[0] < ds.n_u and 0 <= key[1] < ds.n_xi):
            raise ValueError(f"{did}: 一级格下标 {key} 超出 [0, {ds.n_u}) x [0, {ds.n_xi})")
        if key in by_ab:
            raise ValueError(f"{did}: 一级格下标 {key} 重复")
        by_ab[key] = pt

    u_edges_orig = grid_edges(ds.bounds.u_lo, ds.bounds.u_hi, ds.n_u)
    xi_edges_orig = grid_edges(-ds.bounds.xi_half, ds.bounds.xi_half, ds.n_xi)
    orig_l1_cells: list[Level1Cell] = []
    for a in range(ds.n_u):
        for b in range(ds.n_xi):
            pt = by_ab[(a, b)]
            orig_l1_cells.append(
                Level1Cell(
                    gen_order=a * ds.n_xi + b,
                    a=a,
                    b=b,
                    u=float(pt.u),
                    xi=float(pt.xi),
                    u_lo=u_edges_orig[a],
                    u_hi=u_edges_orig[a + 1],
                    xi_lo=xi_edges_orig[b],
                    xi_hi=xi_edges_orig[b + 1],
                    area=float(pt.area),
                    ell=float(pt.ell),
                    is_tail=False,
                )
            )
    coarse_valid_count = sum(1 for c_item in orig_l1_cells if c_item.valid)
    coarse_invalid_skipped = len(orig_l1_cells) - coarse_valid_count

    ode_walks_step_a = 0
    ode_walks_step_b = 0
    ode_walks_step_c_value = 0
    ode_walks_step_c_sens = 0
    ode_acc = 0
    ode_rej = 0

    # Step A (12.2 第 3 条 line 972): chronic right-tail fallback extension
    tie_break_step_a_top = 0
    tie_break_step_a_right_suppressed = 0
    if float(ds.bounds.u_max) > float(ds.bounds.u_hi):
        valid_orig_l1 = [c_item for c_item in orig_l1_cells if c_item.valid]
        if len(valid_orig_l1) >= 2:
            orig_masses_desc = sorted((c_item.log_mass for c_item in valid_orig_l1), reverse=True)
            top_orig_mass = orig_masses_desc[0]
            if orig_masses_desc[0] == orig_masses_desc[1]:
                tie_break_step_a_top = 1
                has_interior_top = any(
                    c_item.log_mass == top_orig_mass and c_item.a < ds.n_u - 1 for c_item in valid_orig_l1
                )
                has_right_top = any(
                    c_item.log_mass == top_orig_mass and c_item.a == ds.n_u - 1 for c_item in valid_orig_l1
                )
                if has_interior_top and has_right_top:
                    tie_break_step_a_right_suppressed = 1

    tail_plan = plan_chronic_tail(
        ds.bounds,
        ds.n_u,
        ds.xi_nodes,
        ds.h_xi,
        ds.cells,
        cfg.quad_u_half_width,
        cfg.refine_chronic_tail_cells,
    )
    tail_failures = s12_sweep._empty_failures()
    tail_grid_pts: list[s12_sweep.GridPoint] = []
    tail_l1_cells: list[Level1Cell] = []
    tail_courses: dict[tuple[int, int], s12_sweep.FallbackCourse] = {}

    if tail_plan.triggered and not tail_plan.empty_interval:
        scorer = s12_sweep.prepare_fallback_scorer(dm, base, did, coarse_readings, config)
        n_orig = len(orig_l1_cells)
        for offset, spec in enumerate(tail_plan.specs):
            ev = s12_sweep.eval_fallback_node(
                dm, base, did, spec.u, spec.xi, coarse_readings, config,
                a=spec.a, b=spec.b, scorer=scorer,
            )
            ode_walks_step_a += ev.ode_walks
            ode_acc += ev.ode_steps_accepted
            ode_rej += ev.ode_steps_rejected
            if ev.failure_reason is not None:
                tail_failures[ev.failure_reason] += 1
            tail_courses[(spec.a, spec.b)] = ev.course
            tail_grid_pts.append(
                s12_sweep.GridPoint(a=spec.a, b=spec.b, u=spec.u, xi=spec.xi, area=spec.area, ell=ev.ell)
            )
            tail_l1_cells.append(
                Level1Cell(
                    gen_order=n_orig + offset,
                    a=spec.a,
                    b=spec.b,
                    u=spec.u,
                    xi=spec.xi,
                    u_lo=spec.u_lo,
                    u_hi=spec.u_hi,
                    xi_lo=spec.xi_lo,
                    xi_hi=spec.xi_hi,
                    area=spec.area,
                    ell=ev.ell,
                    is_tail=True,
                )
            )

    tail_valid_count = sum(1 for c_item in tail_l1_cells if c_item.valid)
    tail_invalid_count = len(tail_l1_cells) - tail_valid_count

    # Step B (12.2 第 3 条 lines 973-977): level-2 & level-3 subdivision and remainder / plateau cells
    is_unlisted = (did == UNLISTED_DISEASE_ID) or bool(d.catchall)
    all_l1_cells = orig_l1_cells + tail_l1_cells
    valid_all_l1 = [c_item for c_item in all_l1_cells if c_item.valid]
    ranked_all_l1 = sorted(valid_all_l1, key=lambda c_item: (-c_item.log_mass, c_item.gen_order))
    # 临时读法：约定 12.2 第 3 条 973-974 行「步骤 B 第 refine_single_cells 名与下一名并列」仅统计有效一级格按对数质量排序处的截断同值；
    # _unlisted_disease 全格失效时无有效一级格对数质量排序（走距原点欧氏距离兜底），此处记 0。
    tie_break_step_b_split_cutoff = (
        1
        if (
            len(ranked_all_l1) > cfg.refine_single_cells
            and ranked_all_l1[cfg.refine_single_cells - 1].log_mass == ranked_all_l1[cfg.refine_single_cells].log_mass
        )
        else 0
    )
    # 临时读法：约定 12.2 第 3 条 974 行「有效一级格少于 refine_single_cells 时全取」在 0 < 有效一级格数 < refine_single_cells 时记 1；
    # 有效一级格数为 0（全格失效，常规病取 0 格、_unlisted_disease 按 973 行走距原点兜底取 refine_single_cells 格）时记 0。
    level1_valid_fewer_than_refine_all_taken = (
        1 if (0 < len(valid_all_l1) < cfg.refine_single_cells) else 0
    )
    plan_b = plan_step_b_level1(
        all_l1_cells,
        is_unlisted=is_unlisted,
        coarse_equals_all=coarse_equals_all,
        refine_single_cells=cfg.refine_single_cells,
        plateau_gap_nats=cfg.refine_plateau_gap_nats,
        plateau_max_extra=cfg.refine_plateau_max_extra_cells,
    )

    trial_invalid_step_b = 0
    trial_invalid_linear = 0
    trial_invalid_r_zero = 0
    trial_invalid_r_nonfinite = 0
    retained_level1_invalid = 0
    e2_parent_linear_invalid = 0
    trial_invalid_by_reason: dict[str, int] = {}
    trial_invalid_linear_by_reason: dict[str, int] = {}
    r_nonfinite_by_reason: dict[str, int] = {}
    e2_parent_invalid_by_reason: dict[str, int] = {}
    gn_backtrack_trial_failures: dict[str, int] = {}

    def record_node_invalid(reason: str | None) -> None:
        key = str(reason or TRIAL_INVALID)
        trial_invalid_by_reason[key] = trial_invalid_by_reason.get(key, 0) + 1

    def record_linear_invalid(reason: str) -> None:
        nonlocal trial_invalid_linear
        trial_invalid_linear += 1
        trial_invalid_linear_by_reason[reason] = trial_invalid_linear_by_reason.get(reason, 0) + 1
        record_node_invalid(reason)

    def record_e2_parent_invalid(reason: str) -> None:
        nonlocal e2_parent_linear_invalid
        e2_parent_linear_invalid += 1
        e2_parent_invalid_by_reason[reason] = e2_parent_invalid_by_reason.get(reason, 0) + 1

    def run_zero_on_m(u_val: float, xi_val: float) -> s12_axis.ZeroResult:
        nonlocal ode_walks_step_b, ode_acc, ode_rej, trial_invalid_step_b
        z = s12_axis.eval_zero(base, dm, config, (s12_axis.Instance(did, u_val, xi_val),), findings)
        ode_walks_step_b += int(z.stats["value_walks"])
        ode_acc += int(z.stats["ode_steps_accepted"])
        ode_rej += int(z.stats["ode_steps_rejected"])
        if not z.valid:
            trial_invalid_step_b += 1
            record_node_invalid(z.stats.get("failure_reason"))
        return z

    l2_rects: list[CellRect] = []
    l2_zeros: list[s12_axis.ZeroResult] = []
    for sc in plan_b.split_cells:
        sub_rects = subdivide_rect(
            sc.to_rect(SRC_SUB_LEVEL2),
            cfg.refine_sub_u,
            cfg.refine_sub_xi,
            next_level=LEVEL_2,
            source=SRC_SUB_LEVEL2,
        )
        for sr in sub_rects:
            l2_rects.append(sr)
            l2_zeros.append(run_zero_on_m(sr.u, sr.xi))

    l2_valid_masses = sorted(
        (math.log(r.area) + z.ln_pi0 for r, z in zip(l2_rects, l2_zeros) if z.valid),
        reverse=True,
    )
    tie_break_level3_zoom = 1 if (len(l2_valid_masses) >= 2 and l2_valid_masses[0] == l2_valid_masses[1]) else 0
    zoom_idx = pick_zoom_index([r.area for r in l2_rects], [z.ln_pi0 for z in l2_zeros])
    # 约定 12.2 第 3 条 975 行：全部二级子格在 z = 0 处均失效时跳过三级细分，保留二级子格零权占位以保持不相交分区面积。
    # 临时读法：仅在确实生成并评价了二级子格（len(l2_rects) > 0）且全部 z = 0 失效（zoom_idx is None）时记 1；0 个待细分一级格时不记。
    level2_all_invalid_skip_level3 = 1 if (len(l2_rects) > 0 and zoom_idx is None) else 0
    zoom_parent_rect: CellRect | None = None
    zoom_parent_zero: s12_axis.ZeroResult | None = None
    l3_rects: list[CellRect] = []
    l3_zeros: list[s12_axis.ZeroResult] = []
    if zoom_idx is not None:
        zoom_parent_rect = l2_rects[zoom_idx]
        zoom_parent_zero = l2_zeros[zoom_idx]
        sub3 = subdivide_rect(
            zoom_parent_rect,
            cfg.refine_zoom_sub_u,
            cfg.refine_zoom_sub_xi,
            next_level=LEVEL_3,
            source=SRC_ZOOM_LEVEL3,
        )
        for sr3 in sub3:
            l3_rects.append(sr3)
            l3_zeros.append(run_zero_on_m(sr3.u, sr3.xi))

    rem_rects: list[CellRect] = []
    rem_zeros: list[s12_axis.ZeroResult] = []
    retained_trans_rem_offsets: set[int] = set()
    obs_ts_single = s12_axis._obs_state_times(findings)
    # 约定 12.2 第 3 条 976 行：M_coarse == M_all 时剩余有效一级格（含未细分步骤 A 有效补格）直接复用 12.1 缓存状态保留入分区（零额外 ODE）。
    if coarse_equals_all:
        if plan_b.retained_cells:
            hz = D.Hazard(d, base.c.cells)
            hz_in_names = hz.input_names()
            for rem_k, rc in enumerate(plan_b.retained_cells):
                src = SRC_TAIL_RETAINED if rc.is_tail else SRC_COARSE_RETAINED
                rr = rc.to_rect(src)
                # 临时读法：约定 12.1 第 3 条 920、923 行与 12.2 第 3 条 976 行中，保留一级格「状态来自 12.1 平移轨迹」指原 12.1 一级格
                # （非步骤 A 回退补格）、该病 12.1 走平移模式且至少存在一个所见时刻 t_m > t_0 - tau_a 实际读取了 TransTrajectory 切片。
                if (
                    not rc.is_tail
                    and ds.mode == s12_sweep.MODE_TRANSLATION
                    and any(tm > s12_sweep.T0_CASE - float(ds.tau_nodes[rc.a]) for tm in obs_ts_single)
                ):
                    retained_trans_rem_offsets.add(rem_k)
                zr = _eval_retained_level1_cached(
                    dm, base, ds, rc, tail_courses.get((rc.a, rc.b)), findings, hz, hz_in_names, cfg
                )
                if not zr.valid:
                    retained_level1_invalid += 1
                    trial_invalid_step_b += 1
                    record_node_invalid(zr.stats.get("failure_reason"))
                rem_rects.append(rr)
                rem_zeros.append(zr)
    else:
        for pc in plan_b.plateau_cells:
            pr = pc.to_rect(SRC_PLATEAU_EXTRA)
            rem_rects.append(pr)
            rem_zeros.append(run_zero_on_m(pr.u, pr.xi))

    # 约定 12.2 第 3 条 977 行：分区节点统一生成序依次为「留存的二级子格 → 三级子格 → 保留/高原一级格」，各段内部按各自网格生成序排列。
    surviving_l2_rects = [r for idx, r in enumerate(l2_rects) if idx != zoom_idx]
    surviving_l2_zeros = [z for idx, z in enumerate(l2_zeros) if idx != zoom_idx]
    rem_base_idx = len(surviving_l2_rects) + len(l3_rects)
    retained_trans_part_indices = {rem_base_idx + rem_k for rem_k in retained_trans_rem_offsets}
    part_rects: list[CellRect] = surviving_l2_rects + l3_rects + rem_rects
    part_zeros: list[s12_axis.ZeroResult] = surviving_l2_zeros + l3_zeros + rem_zeros
    covered_l1 = list(plan_b.split_cells) + (
        list(plan_b.retained_cells) if coarse_equals_all else list(plan_b.plateau_cells)
    )
    disjoint, partition_area, covered_area = verify_disjoint_and_area(part_rects, [c_item.area for c_item in covered_l1])
    if not disjoint:
        raise RuntimeError(f"{did}: 步骤 B 分区几何校验未通过（出现重叠或非正面积子格）")

    # Step C (12.2 第 3 条 lines 978-980): reference node active-axis selection, linear estimate, R upgrade, and sum
    n_part = len(part_rects)
    areas_list = [r.area for r in part_rects]
    levels_list = [r.level for r in part_rects]
    node_fail_reasons: list[str | None] = [
        (None if z.valid else str(z.stats.get("failure_reason") or TRIAL_INVALID)) for z in part_zeros
    ]
    working_pi0 = [z.ln_pi0 if z.valid else -math.inf for z in part_zeros]
    valid_pi0_count = sum(1 for v in working_pi0 if math.isfinite(v))

    trial_invalid_active_select = 0
    tie_break_active_select = 0
    ref_idx: int | None = None
    active_axes: s12_axis.ActiveAxes | None = None
    while True:
        cand_idx = pick_reference_index(areas_list, working_pi0)
        if cand_idx is None:
            break
        # 临时读法：定集节点挑选每轮（含前序候选因梯度/曲率非有限回退后的重挑）若当前剩余有效节点第 1、2 名基础对数质量逐位相等，记 1 次破平。
        rem_cand_masses = sorted(
            (math.log(a_val) + lp0_val for a_val, lp0_val in zip(areas_list, working_pi0) if math.isfinite(lp0_val)),
            reverse=True,
        )
        if len(rem_cand_masses) >= 2 and rem_cand_masses[0] == rem_cand_masses[1]:
            tie_break_active_select += 1
        cand_traj = part_zeros[cand_idx].trajectory
        cand_act = None if cand_traj is None else s12_axis.select_active(base, cand_traj, findings, config)
        if cand_act is not None:
            ref_idx = cand_idx
            active_axes = cand_act
            break
        # 约定 12.2 第 2 条 951 行：定集节点观测梯度/曲率非有限照第 5 条场景 D（996 行）判 trial_invalid 剔除、记下回退次数并顺延下一名重定；全部候选失败标记 failed_physical_boundary。
        working_pi0[cand_idx] = -math.inf
        node_fail_reasons[cand_idx] = s12_axis.SLOPES_NONFINITE
        trial_invalid_active_select += 1
        record_node_invalid(s12_axis.SLOPES_NONFINITE)

    active_select_reference_rank: int | None = (
        None if active_axes is None else (trial_invalid_active_select + 1)
    )

    ln_pi_lins = [-math.inf] * n_part
    zoom_parent_ln_pi_lin = -math.inf
    if active_axes is not None:
        for i in range(n_part):
            if not math.isfinite(working_pi0[i]):
                continue
            lin_est = s12_axis.linear_estimate(base, part_zeros[i], findings, active_axes)
            if lin_est is None:
                working_pi0[i] = -math.inf
                node_fail_reasons[i] = s12_axis.SLOPES_NONFINITE
                record_linear_invalid(s12_axis.SLOPES_NONFINITE)
            elif not math.isfinite(lin_est.ln_pi_lin):
                working_pi0[i] = -math.inf
                node_fail_reasons[i] = LINEAR_ESTIMATE_NONFINITE
                record_linear_invalid(LINEAR_ESTIMATE_NONFINITE)
            else:
                ln_pi_lins[i] = lin_est.ln_pi_lin

        if zoom_parent_zero is not None and zoom_parent_zero.valid:
            zp_est = s12_axis.linear_estimate(base, zoom_parent_zero, findings, active_axes)
            if zp_est is None:
                record_e2_parent_invalid(s12_axis.SLOPES_NONFINITE)
            elif not math.isfinite(zp_est.ln_pi_lin):
                record_e2_parent_invalid(LINEAR_ESTIMATE_NONFINITE)
            else:
                zoom_parent_ln_pi_lin = zp_est.ln_pi_lin
    elif zoom_parent_zero is not None and zoom_parent_zero.valid:
        record_e2_parent_invalid(ACTIVE_AXES_UNAVAILABLE)

    valid_lin_count = sum(1 for v in ln_pi_lins if math.isfinite(v))
    r_indices = (
        select_upgrade_indices(areas_list, ln_pi_lins, cfg.ax_refine_mass_cover, cfg.ax_refine_max_nodes)
        if active_axes is not None
        else ()
    )

    r_results: dict[int, s12_axis.NodeResult] = {}
    r_outcomes: dict[int, tuple[bool, float, float, float]] = {}
    r_diags: list[UpgradeNodeDiag] = []
    for idx in r_indices:
        assert active_axes is not None
        rect_i = part_rects[idx]
        nr = s12_axis.marginalize_node(
            base,
            dm,
            config,
            (s12_axis.Instance(did, rect_i.u, rect_i.xi),),
            findings,
            active_axes,
        )
        r_results[idx] = nr
        ode_walks_step_c_value += int(nr.stats["value_walks"])
        ode_walks_step_c_sens += int(nr.stats["sens_walks"])
        ode_acc += int(nr.stats["ode_steps_accepted"])
        ode_rej += int(nr.stats["ode_steps_rejected"])

        # Count GN line-search backtrack failures across both valid and invalid R nodes.
        if nr.valid:
            for fk, fcnt in (nr.stats.get("trial_failures") or {}).items():
                if int(fcnt) > 0:
                    gn_backtrack_trial_failures[fk] = gn_backtrack_trial_failures.get(fk, 0) + int(fcnt)
        else:
            tf_rem = dict(nr.stats.get("trial_failures") or {})
            z0_rsn = str(nr.stats.get("failure_reason") or TRIAL_INVALID)
            if tf_rem.get(z0_rsn, 0) > 0:
                tf_rem[z0_rsn] = int(tf_rem[z0_rsn]) - 1
            for fk, fcnt in tf_rem.items():
                if int(fcnt) > 0:
                    gn_backtrack_trial_failures[fk] = gn_backtrack_trial_failures.get(fk, 0) + int(fcnt)

        if nr.valid:
            nl_shift = float(nr.ln_z_nl) - float(nr.ln_z_lin)
            raw_q_rem = nr.stats.get("q_rem_star")
            q_rem_val = math.nan if raw_q_rem is None else float(raw_q_rem)
            sr_val = None if nr.stats.get("stop_reason") is None else str(nr.stats["stop_reason"])
            if (
                math.isfinite(float(nr.ln_pi_marg))
                and math.isfinite(nl_shift)
                and math.isfinite(float(nr.grad_norm))
                and math.isfinite(q_rem_val)
            ):
                r_outcomes[idx] = (True, nr.ln_pi_marg, nl_shift, nr.grad_norm)
                r_diags.append(
                    UpgradeNodeDiag(
                        node_index=idx,
                        u=rect_i.u,
                        xi=rect_i.xi,
                        area=rect_i.area,
                        level=rect_i.level,
                        valid=True,
                        status=STATUS_OK,
                        failure_reason=None,
                        ln_z_lin=nr.ln_z_lin,
                        ln_z_nl=nr.ln_z_nl,
                        nl_minus_lin=nl_shift,
                        grad_norm=nr.grad_norm,
                        z_star=nr.z_star.copy(),
                        stop_reason=sr_val,
                        q_rem_star=q_rem_val,
                        phase1_steps=(
                            None if nr.stats.get("phase1_steps") is None else int(nr.stats["phase1_steps"])
                        ),
                        phase2_steps=(
                            None if nr.stats.get("phase2_steps") is None else int(nr.stats["phase2_steps"])
                        ),
                        stop_stage=None if nr.stats.get("stop_stage") is None else str(nr.stats["stop_stage"]),
                        switch_round=(
                            None if nr.stats.get("switch_round") is None else int(nr.stats["switch_round"])
                        ),
                        max_step_norm=(
                            None if nr.stats.get("max_step_norm") is None else float(nr.stats["max_step_norm"])
                        ),
                        pos_obs_zero_curv_count=(
                            None
                            if nr.stats.get("pos_obs_zero_curv_count") is None
                            else int(nr.stats["pos_obs_zero_curv_count"])
                        ),
                    )
                )
            else:
                rsn_nf = NL_MARGINAL_NONFINITE
                node_fail_reasons[idx] = rsn_nf
                trial_invalid_r_nonfinite += 1
                r_nonfinite_by_reason[rsn_nf] = r_nonfinite_by_reason.get(rsn_nf, 0) + 1
                record_node_invalid(rsn_nf)
                r_outcomes[idx] = (False, -math.inf, math.nan, math.nan)
                r_diags.append(
                    UpgradeNodeDiag(
                        node_index=idx,
                        u=rect_i.u,
                        xi=rect_i.xi,
                        area=rect_i.area,
                        level=rect_i.level,
                        valid=False,
                        status=TRIAL_INVALID,
                        failure_reason=rsn_nf,
                        ln_z_lin=nr.ln_z_lin,
                        ln_z_nl=nr.ln_z_nl,
                        nl_minus_lin=math.nan,
                        grad_norm=nr.grad_norm,
                        z_star=nr.z_star.copy(),
                        stop_reason=sr_val,
                        q_rem_star=q_rem_val,
                    )
                )
        else:
            rsn = str(nr.stats.get("failure_reason") or TRIAL_INVALID)
            node_fail_reasons[idx] = rsn
            trial_invalid_r_zero += 1
            record_node_invalid(rsn)
            r_outcomes[idx] = (False, -math.inf, math.nan, math.nan)
            r_diags.append(
                UpgradeNodeDiag(
                    node_index=idx,
                    u=rect_i.u,
                    xi=rect_i.xi,
                    area=rect_i.area,
                    level=rect_i.level,
                    valid=False,
                    status=TRIAL_INVALID,
                    failure_reason=rsn,
                    ln_z_lin=-math.inf,
                    ln_z_nl=-math.inf,
                    nl_minus_lin=math.nan,
                    grad_norm=math.nan,
                    z_star=np.zeros(active_axes.d_ax, dtype=float),
                    stop_reason=None,
                    q_rem_star=math.nan,
                )
            )

    acc = combine_step_c(
        areas_list,
        levels_list,
        working_pi0,
        ln_pi_lins,
        r_indices,
        r_outcomes,
        zoom_parent_area=(None if zoom_parent_rect is None else zoom_parent_rect.area),
        zoom_parent_ln_pi_lin=zoom_parent_ln_pi_lin,
    )
    if acc.e2_parent_invalid and e2_parent_linear_invalid == 0:
        raise RuntimeError(
            f"{did}: {E2_PARENT_INVALID_REASON_MISSING}: E2 父二级格诊断值非有限但未记录失效原因"
        )

    r_set = set(acc.r_indices)
    r_ok_set = set(acc.r_ok_indices)
    final_nodes: list[PartitionNode] = []
    for i in range(n_part):
        ri = part_rects[i]
        marg_i = acc.ln_pi_margs[i]
        is_valid = math.isfinite(marg_i)
        final_nodes.append(
            PartitionNode(
                index=i,
                u=ri.u,
                xi=ri.xi,
                u_lo=ri.u_lo,
                u_hi=ri.u_hi,
                xi_lo=ri.xi_lo,
                xi_hi=ri.xi_hi,
                area=ri.area,
                level=ri.level,
                source=ri.source,
                valid=is_valid,
                status=STATUS_OK if is_valid else TRIAL_INVALID,
                failure_reason=None if is_valid else (node_fail_reasons[i] or TRIAL_INVALID),
                ln_pi0=part_zeros[i].ln_pi0,
                ln_pi_lin=ln_pi_lins[i],
                ln_pi_marg=marg_i,
                in_r=(i in r_set),
                in_r_ok=(i in r_ok_set),
            )
        )
    nodes_tuple = tuple(final_nodes)

    ref_node = None if ref_idx is None else nodes_tuple[ref_idx]
    rep_idx = acc.representative_index
    rep_node = None if rep_idx is None else nodes_tuple[rep_idx]
    d_ax = 0 if active_axes is None else active_axes.d_ax
    if rep_idx is None:
        rep_z_star = np.zeros(d_ax, dtype=float)
        rep_traj: s12_axis.NodeTrajectory | None = None
    elif acc.r_ok_indices:
        rep_nr = r_results[rep_idx]
        rep_z_star = rep_nr.z_star.copy()
        rep_traj = rep_nr.trajectory
    else:
        rep_z_star = np.zeros(d_ax, dtype=float)
        rep_traj = part_zeros[rep_idx].trajectory

    total_trial_invalid = (
        trial_invalid_step_b
        + trial_invalid_active_select
        + trial_invalid_linear
        + trial_invalid_r_zero
        + trial_invalid_r_nonfinite
    )
    total_ode_walks = ode_walks_step_a + ode_walks_step_b + ode_walks_step_c_value + ode_walks_step_c_sens

    retained_translation_cells = len(retained_trans_part_indices)
    retained_translation_as_reference = (
        1 if (ref_idx is not None and ref_idx in retained_trans_part_indices) else 0
    )
    retained_translation_in_r = sum(1 for idx in acc.r_indices if idx in retained_trans_part_indices)

    # 临时读法：约定 12.2 第 2 条 965-967 行与第 3 条 978 行中，GN 三种终止计数仅在升级成功集合 R_ok 内统计（d_ax == 0 时 stop_reason 为
    # "no_active_axes"，三项均记 0；R 中 z = 0 失效或边际量非有限的节点已计入 trial_invalid_r_zero / trial_invalid_r_nonfinite）。
    gn_stop_q_rem_tol = sum(
        1 for idx in acc.r_ok_indices if r_results[idx].stats.get("stop_reason") == s12_axis.STOP_Q_REM_TOL
    )
    gn_stop_not_improved = sum(
        1 for idx in acc.r_ok_indices if r_results[idx].stats.get("stop_reason") == s12_axis.STOP_NOT_IMPROVED
    )
    gn_stop_max_steps = sum(
        1 for idx in acc.r_ok_indices if r_results[idx].stats.get("stop_reason") == s12_axis.STOP_MAX_STEPS
    )
    pos_obs_nonpos_log_total = sum(
        int(nr.stats.get("pos_obs_nonpositive_log_reading_count", 0)) for nr in r_results.values()
    )
    # 约定没写，只作诊断
    r_ok_shifts = [float(r_outcomes[idx][2]) for idx in acc.r_ok_indices]
    r_ok_nl_minus_lin_min = _json_num(min(r_ok_shifts)) if r_ok_shifts else None
    r_ok_nl_minus_lin_max = _json_num(max(r_ok_shifts)) if r_ok_shifts else None

    counts: dict[str, Any] = {
        "coarse_total_cells": len(orig_l1_cells),
        "coarse_valid_cells": coarse_valid_count,
        "coarse_invalid_skipped": coarse_invalid_skipped,
        "unlisted_all_failed_fallback": bool(plan_b.unlisted_fallback),
        "tail_triggered": bool(tail_plan.triggered),
        "tail_empty_interval": bool(tail_plan.empty_interval),
        "tail_triggered_empty_count": 1 if tail_plan.empty_interval else 0,
        "tail_total_cells": len(tail_l1_cells),
        "tail_valid_cells": tail_valid_count,
        "tail_invalid_cells": tail_invalid_count,
        "tail_failures": dict(tail_failures),
        "coarse_equals_all": bool(coarse_equals_all),
        "level1_split_cells": len(plan_b.split_cells),
        "level1_valid_fewer_than_refine_all_taken": level1_valid_fewer_than_refine_all_taken,
        "level1_retained_cells": len(plan_b.retained_cells),
        "retained_translation_cells": retained_translation_cells,
        "retained_translation_as_reference": retained_translation_as_reference,
        "retained_translation_in_r": retained_translation_in_r,
        "tail_split_cells": sum(1 for c_item in plan_b.split_cells if c_item.is_tail),
        "tail_retained_cells": sum(1 for c_item in plan_b.retained_cells if c_item.is_tail),
        "plateau_extra_cells": len(plan_b.plateau_cells),
        "plateau_skipped_by_gap": int(plan_b.plateau_skipped_by_gap),
        "plateau_skipped_by_cap": int(plan_b.plateau_skipped_by_cap),
        "level2_evaluated_nodes": len(l2_rects),
        "level2_zoomed_cells": 0 if zoom_idx is None else 1,
        "level2_all_invalid_skip_level3": level2_all_invalid_skip_level3,
        "level3_evaluated_nodes": len(l3_rects),
        "tie_break_step_a_top": tie_break_step_a_top,
        "tie_break_step_a_right_suppressed": tie_break_step_a_right_suppressed,
        "tie_break_step_b_split_cutoff": tie_break_step_b_split_cutoff,
        "tie_break_level3_zoom": tie_break_level3_zoom,
        "tie_break_active_select": tie_break_active_select,
        "partition_total_nodes": n_part,
        "partition_valid_pi0_nodes": valid_pi0_count,
        "partition_valid_lin_nodes": valid_lin_count,
        "partition_valid_marg_nodes": sum(1 for n_item in nodes_tuple if n_item.valid),
        "r_size": len(acc.r_indices),
        "r_ok_size": len(acc.r_ok_indices),
        # 约定没写，只作诊断
        "r_ok_nl_minus_lin_min": r_ok_nl_minus_lin_min,
        "r_ok_nl_minus_lin_max": r_ok_nl_minus_lin_max,
        "gn_stop_q_rem_tol": gn_stop_q_rem_tol,
        "gn_stop_not_improved": gn_stop_not_improved,
        "gn_stop_max_steps": gn_stop_max_steps,
        "retained_level1_invalid": retained_level1_invalid,
        "trial_invalid": total_trial_invalid,
        "trial_invalid_step_b": trial_invalid_step_b,
        "trial_invalid_active_select": trial_invalid_active_select,
        "active_select_reference_rank": active_select_reference_rank,
        "trial_invalid_linear": trial_invalid_linear,
        "trial_invalid_linear_by_reason": dict(trial_invalid_linear_by_reason),
        "trial_invalid_r_zero": trial_invalid_r_zero,
        "trial_invalid_r_nonfinite": trial_invalid_r_nonfinite,
        "r_nonfinite_by_reason": dict(r_nonfinite_by_reason),
        "trial_invalid_by_reason": dict(trial_invalid_by_reason),
        "e2_parent_linear_invalid": e2_parent_linear_invalid,
        "e2_parent_invalid_by_reason": dict(e2_parent_invalid_by_reason),
        "gn_backtrack_trial_failures": dict(gn_backtrack_trial_failures),
        "gn_backtrack_trial_failures_total": int(sum(gn_backtrack_trial_failures.values())),
        "pos_obs_nonpositive_log_reading_count": pos_obs_nonpos_log_total,
        "failed_physical_boundary": bool(acc.failed_physical_boundary),
        "ode_walks": total_ode_walks,
        "ode_walks_step_a": ode_walks_step_a,
        "ode_walks_step_b": ode_walks_step_b,
        "ode_walks_step_c_value": ode_walks_step_c_value,
        "ode_walks_step_c_sens": ode_walks_step_c_sens,
        "ode_steps_accepted": ode_acc,
        "ode_steps_rejected": ode_rej,
    }

    return SingleResult(
        disease_id=did,
        evidence=acc.evidence,
        e2_diagnostic=acc.e2_diagnostic,
        failed_physical_boundary=acc.failed_physical_boundary,
        delta_bar=acc.delta_bar,
        nodes=nodes_tuple,
        covered_level1_area=covered_area,
        partition_area=partition_area,
        reference_node_index=ref_idx,
        reference_node=ref_node,
        active_axes=active_axes,
        r_indices=acc.r_indices,
        r_ok_indices=acc.r_ok_indices,
        r_diagnostics=tuple(r_diags),
        representative_node_index=rep_idx,
        representative_node=rep_node,
        representative_z_star=rep_z_star,
        representative_trajectory=rep_traj,
        tail_cells=tuple(tail_grid_pts),
        counts=counts,
    )
