"""Walk forward with forward sensitivities: a linearly implicit integrator written here (DESIGN §4, §6).

Method: the Rosenbrock-W formula of Shampine & Reichelt (MATLAB ode23s).  With W = I - h d J,

    W k1 = f(t, y) + h d T
    W k2 = f(t + h/2, y + h/2 k1) - k1      (then k2 += k1)
    y+   = y + h k2                          order 2 for ANY matrix in W (a W-method)
    W k3 = f(t+h, y+) - e32 (k2 - f1) - 2 (k1 - f0) + h d T
    err  = h/6 (k1 - 2 k2 + k3)              the step's error estimate (order 3)

T = df/dt (only inputs with a slope depend on t).  No Newton iteration: every stage is one linear
solve with the same W.  J is the analytic Jacobian (``jacobian.AnalyticJacobian``).

Sensitivities S = dy/dp (n x m) obey S' = J(y) S + F_p(t, y).  The same formula is used on the
pair (y, S) with W = blockdiag(I - h d J, ..., I - h d J): this drops the block d(J S)/dy, which
a W-method allows (order 2 kept).  The state goes first; once its step is accepted the m columns
of S take the same two stages with the same W ("每步对每个方向再解一次同一个线性方程").  The
error control is on the state only.  J in S' is always the point's own: a step whose S is not finite is rejected and
shrunk as a state that is not finite (``Walk.J``; run8 1).

Columns of S: the starting directions (``S0``, n x d: y0 = centre + S0 v), then two per onset
(its time t and its intensity ξ).  F_p comes from the onsets' inputs (an input an onset set to
a + b (t - τ) has d/dτ = -b and d/dξ = da + db (t - τ); ∂f/∂input from the analytic Jacobian's
input columns, ``AnalyticJacobian.inputs``) plus whatever the caller gives in ``dfdp(t, y, present) -> (n, m)``.

Jumps (one formula): at a time τ that may move with p, y+ = g(y-), G = dg/dy-:
    S+ = G S- + (G f- - f+) dτ/dp,
f- the right-hand side just before, f+ just after (new inputs, cells switched).
- An onset at its own τ: dτ/dp is 1 in its t column, so that column becomes G f- - f+ (it was 0:
  nothing before τ depends on τ); its ξ column gets the actions' dΔ/dξ.
- A cell falling below its extinction_log (absent from then on): dτ/dp = -S_i / f_i; its row goes.
- An absent log cell starting to be fed (activated at a fixed level, 约定 1.3): dτ/dp = -(d inflow/dp)
  / (d inflow/dt), both by central differences along S and along f; its row is -f+_i dτ/dp.
- Fixed-time changes (inputs, seeds) do not move with p: S+ = G S-.

A disease with its own fluxes joins the system only at its onset (b6 第 13 条: before onset they are not compiled
in at all).  An onset may therefore carry the system to walk from then on (``Onset.system``, e.g.
``disease.compiled_for`` of the instances active after it): the cells are the same, the fluxes and the inputs read
differ.  At the onset the walk takes f- from the old system, swaps the right-hand side, the analytic Jacobian and
the feeds, carries every input over by name (value at τ, slope), sets the onset's own inputs, runs the actions, and
takes f+ from the new system: the same jump formula, so the t column is G f- - f+ across the swap.  Inputs that only
a later system reads may be given from the start (``inputs0``) or by changes; they are held by name until a system
reads them.  Onsets at one time act in the order of ``Onset.name`` (b6 第 13 条: by instance name), then column order.

Bounds (DESIGN §3, batch 23n 乙): a present linear cell past its bound by no more than its own
absolute tolerance is put on the bound (counted per cell in ``snaps``); past it by more, the step
is rejected and retried smaller, and a crossing whose rate still points outward at the bound stops
the walk by name.  Output times are landed on exactly (no interpolation); crossings of extinction,
activation and bounds are found on the step's dense output.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Mapping

import numpy as np
import scipy.sparse as sp
from scipy.optimize import brentq
from scipy.sparse.linalg import splu

from . import absent, guard, native, ode_halt
from .background import LN_MAX, LN_MIN, Jump, apply_jump, decayed_slope, delta, one_over_one_plus_exp, times_exp
from .background_schema import Action
from .flux_compile import Compiled
from .integrate import ATOL, GMRES_MAXITER, GMRES_RESTART, GMRES_RTOL, RTOL, Change, min_step, set_inputs
from .jacobian import AnalyticJacobian
from .problems import Problem
from .rhs import Inputs, Rhs

# The formula's own constants (ode23s), not model numbers.
D = 1.0 / (2.0 + math.sqrt(2.0))
E32 = 6.0 + math.sqrt(2.0)
# Step-size controller (numerical only, listed in the handback).
SAFETY = 0.9           # aim a little under the tolerance so the next step is not rejected
GROW = 5.0             # largest growth of h after a step
SHRINK = 0.2           # largest cut of h after a rejected step
FIRST = 0.01           # first step = FIRST x |y| / |f| in the error norm (Hairer's start heuristic)
DIFF = 1e-6            # relative step of the central differences (d inflow/dp, d inflow/dt)
# The linear solver of every W (numerical only; the tolerances are the same either way).  "lu": scipy's sparse
# direct LU, one factorization per step shared by every stage and column.  Chosen 12-14 (v8-fast2) on the W of a
# real case (504 cells, about 1200 nonzeros, 274 W): 1.4 ms per step against 21.5 ms for "gmres" (Jacobi-GMRES,
# integrate.GMRES_*, bench_krylov); a dense LU of the same W took 363 ms.  "gmres" stays as the other choice.
LINEAR = "lu"
# "lu_native" (12-15, v8-step (d)): the same LU in machine code (native_lu.py), 916 -> 41 us per factorization and
# 68 -> 18 us per one-column solve on that W; it differs from SuperLU at the level of rounding (supernodes against
# columns), and that was enough to turn one fit (a start resting on a flat point, where whether L rose was decided
# by rounding) another way: log Z moved by 2e-5.  So it is not the default; it is there to be chosen.
# The LU keeps its pivots on the diagonal (SuperLU's symmetric mode with a symmetric ordering, and a diagonal pivot
# threshold of 0: another row is taken only where the diagonal is exactly 0).  Then a cell whose rate reads nothing
# but itself is solved from its own row alone, as in the exact solution: a non-negative cell held at exactly 0 stays
# exactly 0.  Partial pivoting (SuperLU's default, threshold 1) swapped in a coupled row there and left about -1e-21,
# which a fractional power then read as nan: on the same real walk 3979 steps and 1973 rejected against 265 and 9
# (GMRES keeps the zero too, as its Krylov vectors never fill that row).  Thresholds 0.01 / 0.1 still lost it.
LU_OPTIONS = dict(permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
# The names a walk with sensitivities stops by when S cannot be formed (run8 1; ``Walk.J``): laplace.evaluate counts
# the trial points they stop by name (laplace.TALLY_JACOBIAN).
JACOBIAN_NONFINITE = ("JACOBIAN_NONFINITE：这一点的雅可比 J 有不是有限数的项；灵敏度方程 S' = J S + F_p 要的是这一点自己的 J，"
                      "不拿别处的替，缩步挪不动这一点")
SENS_NONFINITE = "SENS_NONFINITE：这一步的灵敏度 S 不是有限数（步中点的 J 或 ∂f/∂p 有不是有限数的项），步长缩到底仍是"


@dataclass(frozen=True)
class Onset:
    """An event whose time ``t`` and intensity ``xi`` are unknowns: two sensitivity columns each.

    At t: ``inputs`` are set (value, or (value, slope per hour) from t), then ``actions`` run as
    background.apply_jump runs them (7.2, five ops, Δ from ξ by background.delta).  ``d_inputs``
    gives (d value / dξ, d slope / dξ) for inputs whose value depends on ξ.
    """
    t: float
    xi: float
    actions: tuple[Action, ...] = ()
    inputs: Mapping[str, float | tuple[float, float]] = field(default_factory=dict)
    d_inputs: Mapping[str, tuple[float, float]] = field(default_factory=dict)
    trigger: str = "onset"
    name: str = ""                                     # instance name: onsets at one time act in this order
    system: Compiled | None = field(default=None, compare=False)   # the system from this onset on (None: keep)


@dataclass
class SensResult:
    t: np.ndarray                 # output times
    y: np.ndarray                 # (len(t), n); nan where absent
    S: np.ndarray                 # (len(t), n, m); 0 where absent
    present: np.ndarray           # (len(t), n)
    columns: list[str]            # names of the m columns: v0.., t[k], xi[k]
    t_end: float
    y_end: np.ndarray
    S_end: np.ndarray
    present_end: np.ndarray
    stopped: list[Problem]
    switches: list[tuple[float, str, str]]
    snaps: dict[str, tuple[int, float]]      # cell -> (times put back on its bound, largest overshoot)
    stats: dict[str, int]
    halt: ode_halt.Halt | None = None        # how it stopped (None: it arrived); s12 card 2


def gmres_columns(A, d: np.ndarray, B: np.ndarray, rtol: float = GMRES_RTOL, kmax: int = GMRES_RESTART,
                  restarts: int = GMRES_MAXITER) -> tuple[np.ndarray, int, bool]:
    """Solve A X = B for every column of B at once: GMRES on the Jacobi-scaled system (A / d) X = B / d.

    Each column has its own Krylov space; the columns only share the loop (one sparse product per
    iteration for all of them).  Stops when every scaled residual is below rtol x its scaled B.
    Returns (X, iterations, converged).
    """
    B = B.reshape(len(B), -1)
    n, m = B.shape
    X = np.zeros((n, m))
    Bs = B / d[:, None]
    goal = rtol * np.linalg.norm(Bs, axis=0)
    iters = 0
    for _ in range(restarts):
        R = Bs - (A @ X) / d[:, None]
        beta = np.linalg.norm(R, axis=0)
        cols = np.flatnonzero(beta > goal)
        if not len(cols):
            return X, iters, True
        k = len(cols)
        V = np.zeros((kmax + 1, n, k))
        H = np.zeros((kmax + 1, kmax, k))
        cs, sn, g = np.zeros((kmax, k)), np.zeros((kmax, k)), np.zeros((kmax + 1, k))
        V[0], g[0] = R[:, cols] / beta[cols], beta[cols]
        used = kmax
        for j in range(kmax):
            w = (A @ V[j]) / d[:, None]
            for i in range(j + 1):                       # modified Gram-Schmidt
                H[i, j] = np.einsum("nk,nk->k", w, V[i])
                w -= H[i, j] * V[i]
            hn = np.linalg.norm(w, axis=0)
            H[j + 1, j] = hn
            V[j + 1] = w / np.where(hn > 0, hn, 1.0)
            for i in range(j):                           # earlier Givens rotations
                a, b = H[i, j].copy(), H[i + 1, j].copy()
                H[i, j], H[i + 1, j] = cs[i] * a + sn[i] * b, -sn[i] * a + cs[i] * b
            r = np.hypot(H[j, j], H[j + 1, j])
            safe = np.where(r > 0, r, 1.0)
            cs[j], sn[j] = np.where(r > 0, H[j, j] / safe, 1.0), np.where(r > 0, H[j + 1, j] / safe, 0.0)
            H[j, j], H[j + 1, j] = r, 0.0
            g[j + 1], g[j] = -sn[j] * g[j], cs[j] * g[j]
            iters += 1
            if np.all(np.abs(g[j + 1]) <= goal[cols]):
                used = j + 1
                break
        z = np.zeros((used, k))
        for i in range(used - 1, -1, -1):
            s = g[i] - np.einsum("lk,lk->k", H[i, i + 1:used], z[i + 1:used])
            z[i] = np.where(H[i, i] != 0, s / np.where(H[i, i] != 0, H[i, i], 1.0), 0.0)
        X[:, cols] += np.einsum("lnk,lk->nk", V[:used], z)
    R = Bs - (A @ X) / d[:, None]
    return X, iters, bool(np.all(np.linalg.norm(R, axis=0) <= goal))


class LinearMiss(Exception):
    """A sparse LU solve whose residual is above the line GMRES converges to: the walk stops here by name."""

    def __init__(self, worst: float, columns: int):
        super().__init__(worst, columns)
        self.worst, self.columns = worst, columns


class LuPlan:
    """What the "lu_native" LU of one W pattern needs, made once per pattern (``lu_plan``): SuperLU's own order for
    it (splu with LU_OPTIONS on the same pattern with values that keep every pivot on the diagonal; that order
    depends on the pattern only), W's columns in that order, and the fill of L and U (native_lu.symbolic)."""

    def __init__(self, W: sp.csc_matrix):
        from . import native_lu
        self.k = native_lu
        n = W.shape[0]
        col = np.repeat(np.arange(n), np.diff(W.indptr))
        on_diag = col == W.indices
        self.ok = bool(np.count_nonzero(on_diag) == n)     # every diagonal stored (else scipy factors this pattern)
        if not self.ok:
            return
        self.diag = np.flatnonzero(on_diag)[np.argsort(col[on_diag], kind="stable")]   # W.data place of W[j, j]
        dummy = sp.csc_matrix((np.where(on_diag, n + 1.0, 1.0), W.indices, W.indptr), shape=W.shape)
        lu = splu(dummy, **LU_OPTIONS)
        self.ok = bool(np.array_equal(lu.perm_r, lu.perm_c))
        if not self.ok:
            return
        pinv = np.asarray(lu.perm_c, dtype=np.int64)        # original index -> place in the order
        self.q = np.argsort(pinv).astype(np.int64)            # place in the order -> original index
        lens = np.diff(W.indptr).astype(np.int64)[self.q]
        self.a_ptr = np.r_[0, np.cumsum(lens)].astype(np.int64)
        self.a_src = (np.repeat(W.indptr[self.q].astype(np.int64) - self.a_ptr[:-1], lens)
                      + np.arange(len(W.indices), dtype=np.int64))
        self.a_row = pinv[W.indices[self.a_src]]
        self.l_ptr, self.l_row, self.u_ptr, self.u_row = native_lu.symbolic(n, self.a_ptr, self.a_row)


_LU_PLANS: dict = {}      # W's pattern -> LuPlan, shared by every walk of the process
LU_PLANS_KEPT = 64        # patterns kept (a pass meets a handful; not a model number)


def lu_plan(W: sp.csc_matrix) -> LuPlan:
    key = (W.shape[0], W.indptr.tobytes(), W.indices.tobytes())
    plan = _LU_PLANS.get(key)
    if plan is None:
        plan = LuPlan(W)
        if len(_LU_PLANS) >= LU_PLANS_KEPT:
            _LU_PLANS.pop(next(iter(_LU_PLANS)))
        _LU_PLANS[key] = plan
    return plan


_LA = None


def _la():
    """native_lu (numba), imported on first use with the switch on."""
    global _LA
    if _LA is None:
        from . import native_lu
        _LA = native_lu
    return _LA


def times(J: sp.csc_matrix, X: np.ndarray) -> np.ndarray:
    """J @ X (X dense, n x m): with the switch on in machine code, in scipy's order (csc_matvecs), same bits."""
    if not native.ON:
        return J @ X
    return _la().csc_mv(J.shape[0], J.indptr, J.indices, J.data, np.ascontiguousarray(X, dtype=np.float64))


class Linear:
    """One W per step, solved for any number of right-hand sides: sparse LU (scipy's, or the same factorization in
    machine code, "lu_native") or batched Jacobi-GMRES."""

    def __init__(self, kind: str, stats: dict):
        if kind not in ("gmres", "lu", "lu_native"):
            raise ValueError(f"linear must be 'gmres', 'lu' or 'lu_native', not {kind!r}")
        self.kind, self.stats = kind, stats

    def factor(self, W: sp.csc_matrix) -> bool:
        if not np.all(np.isfinite(W.data)):
            return False
        if self.kind == "lu_native":
            plan = lu_plan(W)
            if plan.ok:
                l_val, u_val, u_diag = np.empty(len(plan.l_row)), np.empty(len(plan.u_row)), np.empty(W.shape[0])
                if plan.k.factor(W.data, plan.a_ptr, plan.a_row, plan.a_src, plan.l_ptr, plan.l_row, plan.u_ptr,
                                 plan.u_row, l_val, u_val, u_diag) < 0:
                    self.fac = (plan, l_val, u_val, u_diag)
                    self.W, self.d = W, W.data[plan.diag]
                    return True
            self.fac = None        # a pivot that is not on the diagonal (or a pattern without its diagonal): scipy
        if self.kind in ("lu", "lu_native"):
            try:
                self.lu = splu(W, **LU_OPTIONS)
            except RuntimeError:          # exactly singular
                return False
            self.W, self.d = W, W.diagonal()      # for the residual of every solve (``residual``)
        else:
            self.W, self.d = W.tocsr(), W.diagonal()
            if not np.all(self.d != 0):
                return False
        return True

    def residual(self, B: np.ndarray, X: np.ndarray) -> None:
        """The LU's answer measured as ``gmres_columns`` measures its own: per column, |(B - W X) / d| against
        GMRES_RTOL x |B / d| (d = W's diagonal), one sparse product.  Above that line (or not a number) in any column
        whose B is finite: ``LinearMiss``, and the walk stops by name; nothing else is tried.  A column whose B is not
        finite is left to the walk's own finite checks, as before."""
        B2, X2, d = B.reshape(len(B), -1), X.reshape(len(X), -1), self.d[:, None]
        with np.errstate(all="ignore"):
            Bs = B2 / d
            R = Bs - (self.W @ X2) / d
            res = np.sqrt(np.einsum("ij,ij->j", R, R))            # the 2-norm per column, as np.linalg.norm
            size = np.sqrt(np.einsum("ij,ij->j", Bs, Bs))
            bad = ~(res <= GMRES_RTOL * size) & np.isfinite(B2).all(axis=0)
            if np.any(bad):
                ratio = res[bad] / size[bad]
                raise LinearMiss(float(np.max(np.where(np.isnan(ratio), np.inf, ratio))), int(np.sum(bad)))

    def solve(self, B: np.ndarray) -> np.ndarray:
        one = B.ndim == 1
        self.stats["linear_columns"] += 1 if one else B.shape[1]
        if self.kind == "lu_native" and self.fac is not None:
            plan, l_val, u_val, u_diag = self.fac
            W = self.W
            X, bad, worst = plan.k.solve(np.ascontiguousarray(B.reshape(len(B), -1), dtype=np.float64), plan.q,
                                         plan.l_ptr, plan.l_row, l_val, plan.u_ptr, plan.u_row, u_val, u_diag,
                                         W.indptr, W.indices, W.data, self.d, GMRES_RTOL)
            if bad:
                raise LinearMiss(float(worst), int(bad))
            return X[:, 0] if one else X
        if self.kind in ("lu", "lu_native"):
            X = self.lu.solve(B)
            self.residual(B, X)
            return X
        X, iters, ok = gmres_columns(self.W, self.d, B)
        self.stats["gmres_iterations"] += iters
        self.stats["gmres_not_converged"] += int(not ok)
        return X[:, 0] if one else X


@dataclass
class Step:
    t: float
    h: float
    y: np.ndarray           # y+ (after the step)
    f: np.ndarray           # f(t + h, y+)
    k1: np.ndarray
    k2: np.ndarray
    y_mid: np.ndarray       # y + h/2 k1
    err: float


class Walk:
    def __init__(self, c: Compiled, rtol: float, atol, linear: str, m: int, dfdp, max_steps: int | None = None,
                 own_jacobian: bool = False):
        self.c, self.rtol, self.m, self.dfdp = c, rtol, m, dfdp
        self.max_steps = max_steps          # the caller's limit on accepted + rejected steps (None: none); s12 card 2
        self.own_jacobian = own_jacobian    # True: no stand-in J even without sensitivities (第 4 节 derived)
        self.halt: ode_halt.Halt | None = None
        self.atol = np.broadcast_to(np.asarray(atol, dtype=float), (c.n,)).copy()
        self.rhs = Rhs(c)
        self.jac = AnalyticJacobian(c, self.rhs)
        self.feeds = absent.Feeds(c)
        self.reads = set(c.inputs)
        self.known = set(c.inputs)                     # inputs any system of this walk reads (``run`` adds the onsets')
        self.held: dict[str, tuple[float, float, float]] = {}   # inputs no current flux reads: name -> (value, slope, since)
        self.stats = {"steps": 0, "rejected": 0, "nfev": 0, "njev": 0, "linear_columns": 0,
                      "gmres_iterations": 0, "gmres_not_converged": 0, "event_cuts": 0,
                      "stale_jacobian": 0, "jacobian_nonfinite": 0, "sens_nonfinite": 0}   # the last three: ``J``
        self.linear = Linear(linear, self.stats)
        self.owner: dict[int, tuple[int, int, float, float, float, float]] = {}  # input -> (col t, col ξ, b, da, db, τ)
        self.switches: list[tuple[float, str, str]] = []
        self.snaps: dict[str, tuple[int, float]] = {}
        self.h: float | None = None
        self.out: list[tuple[float, np.ndarray, np.ndarray, np.ndarray]] = []
        self.every = False
        self.tape = None            # walk_ckpt.Tape while checkpoints are recorded (before the first onset)
        self.rest: float | None = None     # the walk's start when the state was held up to it (``run(rest=True)``)

    # ------------------------------------------------------------ pieces ---
    @property
    def present(self) -> np.ndarray:
        return self.rhs.present

    def f(self, t: float, y: np.ndarray) -> np.ndarray:
        self.stats["nfev"] += 1
        return self.rhs.view(t, y).dy.copy()

    def J(self, t: float, y: np.ndarray) -> sp.csc_matrix:
        """J at (t, y).  Without sensitivity columns (m = 0) a J with non-finite entries is replaced by the last finite
        one (``stats["stale_jacobian"]``): it only enters W, and the formula is order 2 with any matrix in W.  With
        them (m > 0) it is handed back as it is (``stats["jacobian_nonfinite"]``): S' = J S + F_p needs this point's
        own J, and another point's J would leave S, and so the fit's gradient, precision and log determinant, wrong
        without a trace (run8 1).  A W that is then not finite is not factored and the step is rejected and shrunk as
        any other; a step whose S comes out not finite likewise (``segment``, ``stats["sens_nonfinite"]``).
        ``own_jacobian`` (s12 card 2; 写法约定 第 4 节 derived 「无论是否携带灵敏度……严禁沿用上一步旧雅可比静默跨过」):
        the values-only walk takes no stand-in either; its non-finite J is counted and rejects the step the same way."""
        self.stats["njev"] += 1
        before = self.jac.stale
        own = bool(self.m) or self.own_jacobian      # ``own_jacobian`` (s12 card 2): the values-only walk too
        J = self.jac(t, y, stand_in=not own)
        self.stats["stale_jacobian"] += self.jac.stale - before
        if own and not np.all(np.isfinite(J.data)):
            self.stats["jacobian_nonfinite"] += 1
        return J

    def shifted(self, t: float, y: np.ndarray, dvalue: np.ndarray):
        """The right-hand side's evaluation with the input values moved by ``dvalue``."""
        keep = self.rhs.inputs
        self.rhs.inputs = Inputs(keep.value + dvalue, keep.slope, keep.since)
        try:
            self.stats["nfev"] += 1
            return self.rhs.view(t, y)
        finally:
            self.rhs.inputs = keep

    def input_dirs(self, t: float) -> np.ndarray:
        """(inputs x m): d input / d column, for inputs an onset set."""
        out = np.zeros((len(self.c.inputs), self.m))
        for j, (ct, cx, b, da, db, tau) in self.owner.items():
            out[j, ct] = -b
            out[j, cx] = da + db * (t - tau)
        return out

    def Fp(self, t: float, y: np.ndarray) -> np.ndarray:
        """Explicit ∂f/∂p (n x m): onsets' inputs (∂f/∂input from the analytic Jacobian's input columns, times
        d input / dp) + the caller's dfdp."""
        out = np.zeros((self.c.n, self.m))
        if self.owner:
            owned = sorted(self.owner)
            if native.ON:           # the same product in machine code (scipy's column selection, then csc_matvecs)
                ip, ix, dv = self.jac.inputs_csc(t, y)
                out += _la().csc_mv_cols(self.c.n, ip, ix, dv, np.array(owned, dtype=np.int64), self.input_dirs(t))
            else:
                out += np.asarray(self.jac.inputs(t, y)[:, owned] @ self.input_dirs(t)[owned])
        if self.dfdp is not None:
            out += np.asarray(self.dfdp(t, y, self.present.copy()), dtype=float).reshape(self.c.n, self.m)
        out[~self.present] = 0.0
        return out

    def T(self, t: float, y: np.ndarray, f0: np.ndarray) -> np.ndarray:
        """∂f/∂t: only inputs with a slope depend on t, so ∂f/∂input (analytic columns) times the slopes."""
        slope = self.rhs.inputs.slope
        if not np.any(slope):
            return np.zeros_like(y)
        if native.ON:               # the same product in machine code (csc_matvec)
            ip, ix, dv = self.jac.inputs_csc(t, y)
            out = _la().csc_mv1(self.c.n, ip, ix, dv, np.ascontiguousarray(slope, dtype=np.float64))
        else:
            out = np.asarray(self.jac.inputs(t, y) @ slope).ravel()
        out[~self.present] = 0.0
        return out

    def norm(self, v: np.ndarray, y_a: np.ndarray, y_b: np.ndarray) -> float:
        p = self.present
        if not p.any():
            return 0.0
        scale = self.atol + self.rtol * np.maximum(np.abs(y_a), np.abs(y_b))
        return float(np.sqrt(np.mean((v[p] / scale[p]) ** 2)))

    def first_h(self, y: np.ndarray, f0: np.ndarray, room: float) -> float:
        d0, d1 = self.norm(y, y, y), self.norm(f0, y, y)
        h = FIRST * d0 / d1 if d0 > 1e-5 and d1 > 1e-5 else 1e-6
        return min(h, room)

    # ------------------------------------------------------------ the step ---
    def attempt(self, t: float, y: np.ndarray, f0: np.ndarray, J, T: np.ndarray, h: float) -> Step | None:
        W = self.jac.shift(J, h * D)        # = (sp.identity(n, format="csc") - (h * D) * J).tocsc(), bit for bit
        if not self.linear.factor(W):
            return None
        with np.errstate(all="ignore"):
            k1 = self.linear.solve(f0 + h * D * T)
            y_mid = y + 0.5 * h * k1
            f1 = self.f(t + 0.5 * h, y_mid)
            k2 = self.linear.solve(f1 - k1) + k1
            y_new = y + h * k2
            f2 = self.f(t + h, y_new)
            k3 = self.linear.solve(f2 - E32 * (k2 - f1) - 2.0 * (k1 - f0) + h * D * T)
            err = self.norm(h / 6.0 * (k1 - 2.0 * k2 + k3), y, y_new)
        p = self.present
        if not (np.isfinite(err) and np.all(np.isfinite(y_new[p])) and np.all(np.isfinite(f2[p]))):
            return None
        return Step(t, h, y_new, f2, k1, k2, y_mid, err)

    def sens(self, st: Step, y: np.ndarray, S: np.ndarray, J) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The m columns over the accepted step, with the step's W: (S+, K1, K2)."""
        t, h = st.t, st.h
        K1 = self.linear.solve(times(J, S) + self.Fp(t, y))
        S_mid = S + 0.5 * h * K1
        G1 = times(self.J(t + 0.5 * h, st.y_mid), S_mid) + self.Fp(t + 0.5 * h, st.y_mid)
        K2 = self.linear.solve(G1 - K1) + K1
        return S + h * K2, K1, K2

    @staticmethod
    def dense(t: float, h: float, x: np.ndarray, k1: np.ndarray, k2: np.ndarray):
        """ode23s's continuous extension over [t, t + h]."""
        def at(tt: float) -> np.ndarray:
            s = (tt - t) / h
            return x + h * (s * (1.0 - s) / (1.0 - 2.0 * D) * k1 + s * (s - 2.0 * D) / (1.0 - 2.0 * D) * k2)
        return at

    # ------------------------------------------------------------ bounds ---
    def settle(self, y: np.ndarray) -> tuple[list[tuple[int, float]], list[tuple[int, float, int]]]:
        """(cells within tolerance of their bound: (cell, overshoot)), (cells past it by more: (cell, bound, sign))."""
        c, p = self.c, self.present
        lin = p & (c.scale == 0)
        small, big = [], []
        for i in np.flatnonzero(lin & (c.domain >= 1) & (y < 0)).tolist():
            (small.append((i, -float(y[i]))) if -y[i] <= self.atol[i] else big.append((i, 0.0, -1)))
        for i in np.flatnonzero(lin & (c.domain == 2) & (y > 1)).tolist():
            (small.append((i, float(y[i]) - 1.0)) if y[i] - 1.0 <= self.atol[i] else big.append((i, 1.0, +1)))
        return small, big

    def note_snaps(self, placed) -> None:
        for i, amount in placed:
            n, top = self.snaps.get(self.c.cells[i], (0, 0.0))
            self.snaps[self.c.cells[i]] = (n + 1, max(top, amount))

    def real_crossing(self, t: float, y: np.ndarray, big) -> bool:
        """True when a cell past its bound, placed on the bound, is still pushed outward (DESIGN §3)."""
        for i, bound, sign in big:
            probe = y.copy()
            probe[i] = bound
            if not self.f(t, probe)[i] * sign > 0:
                return False
        return True

    def crossed(self, sol, t_a: float, t_b: float, y_a: np.ndarray, big) -> list[Problem]:
        out = [Problem("(积分)", None, "", f"上一个没出界的时刻 t = {t_a:.10g} h，第一次看到出界是 t = {t_b:.10g} h"
                                         f"（下面各条是那一刻的样子）")]
        for i, bound, sign in big:
            if sign < 0:
                t_x = absent.crossing_time(sol, i, bound, t_a, t_b, y_a[i])
            else:
                t_x = absent.crossing_time(lambda tt: -sol(tt), i, -bound, t_a, t_b, -y_a[i])
            place = self.c.cell_places[i]
            out.append(Problem(place.file, place.line, self.c.cells[i], f"约在 t = {t_x:.10g} h 越过 {bound:g}"))
        return out

    # ------------------------------------------------------------ switches ---
    def switch(self, t: float, y: np.ndarray, S: np.ndarray, i: int, what: str, dtau: np.ndarray) -> None:
        """Cell i goes absent / is activated at a time τ(p): S+ = G S- + (G f- - f+) dτ/dp, G = I without row i."""
        f_minus = self.f(t, y)
        if what == "absent":
            self.present[i] = False
        else:
            y[i] = absent.activation_level(self.c, i)
            self.present[i] = True
        f_plus = self.f(t, y)
        G_f = f_minus.copy()
        G_f[i] = 0.0
        S[i] = 0.0
        if self.m:
            S += np.outer(G_f - f_plus, dtau)
            S[~self.present] = 0.0
        self.switches.append((t, self.c.cells[i], what))

    def inflow(self, t: float, y: np.ndarray, i: int, dvalue: np.ndarray | None = None) -> float:
        ev = self.rhs.view(t, y) if dvalue is None else self.shifted(t, y, dvalue)
        return self.feeds.inflow(ev.flux, self.present).get(i, 0.0)

    def activation_dtau(self, t: float, y: np.ndarray, S: np.ndarray, i: int) -> np.ndarray:
        """dτ/dp where inflow(τ(p); p) = 0: -(d inflow/dp) / (d inflow/dt), central differences."""
        if not self.m:
            return np.zeros(0)
        f0 = self.f(t, y)
        size = 1.0 + float(np.max(np.abs(y[self.present]), initial=0.0))
        fmax = float(np.max(np.abs(f0[self.present]), initial=0.0))
        if fmax == 0.0:
            return np.zeros(self.m)
        e = DIFF * size / fmax
        slope = self.rhs.inputs.slope
        rate = (self.inflow(t + e, y + e * f0, i, e * slope) - self.inflow(t - e, y - e * f0, i, -e * slope)) / (2 * e)
        dirs = self.input_dirs(t)
        out = np.zeros(self.m)
        for k in range(self.m):
            s = float(np.max(np.abs(S[:, k]), initial=0.0)) + float(np.max(np.abs(dirs[:, k]), initial=0.0))
            if s == 0.0:
                continue
            ek = DIFF * size / s
            dp = (self.inflow(t, y + ek * S[:, k], i, ek * dirs[:, k])
                  - self.inflow(t, y - ek * S[:, k], i, -ek * dirs[:, k])) / (2 * ek)
            out[k] = -dp / rate if rate != 0 else 0.0
        return out

    def events_in(self, t_a: float, t_b: float, y_a: np.ndarray, y_b: np.ndarray, sol):
        """Earliest extinction or activation in (t_a, t_b]: (τ, cell, what) or None."""
        found = []
        for i in absent.below(self.c, self.present, y_b).tolist():
            t_c = absent.crossing_time(sol, i, self.c.extinction[i], t_a, t_b, y_a[i])
            if self.f(t_c, sol(t_c) if t_c < t_b else y_b)[i] < 0:
                found.append((t_c, i, "absent"))
        for i in self.feeds.fed(self.rhs.view(t_b, y_b).flux, self.present):
            def g(tt: float, i: int = i) -> float:
                return self.inflow(tt, sol(tt), i)
            found.append((t_a if g(t_a) > 0 else brentq(g, t_a, t_b), i, "activated"))
        return min(found) if found else None

    def at_once(self, t: float, y: np.ndarray, S: np.ndarray) -> None:
        """At a breakpoint: falling cells below extinction_log go absent; fed absent cells activate (rows to 0)."""
        dy = self.f(t, y)
        for i in absent.below(self.c, self.present, y).tolist():
            if dy[i] < 0:
                self.present[i] = False
                S[i] = 0.0
                self.switches.append((t, self.c.cells[i], "absent"))
        while True:
            fed = self.feeds.fed(self.rhs.evaluate(t, y).flux, self.present)
            if not fed:
                return
            for i in fed:
                y[i] = absent.activation_level(self.c, i)
                self.present[i] = True
                S[i] = 0.0
                self.switches.append((t, self.c.cells[i], "activated"))

    # ------------------------------------------------------------ segment ---
    def segment(self, t: float, t_b: float, y: np.ndarray, S: np.ndarray, outs: list[float], at=None):
        """Integrate [t, t_b]; record outputs in (t, t_b]; return (t, y, S, stop problems).  ``at``: a checkpoint
        put back (walk_ckpt.Resume): the loop goes on from its top there instead of from the segment's start."""
        f0 = J = T = None
        rejected = False
        tape = self.tape
        if at is not None:
            f0, J, T = at.f0, at.J, at.T
        elif tape is not None:
            tape.segment(t)
        while t < t_b:
            if tape is not None and not rejected and at is None:
                tape.top(self, t, y, S, outs, f0, J, T)
            at = None
            if f0 is None:
                f0 = self.f(t, y)
                J = self.J(t, y)
                T = self.T(t, y, f0)
                if self.h is None:
                    h0 = self.first_h(y, f0, math.inf)
                    self.h = min(h0, t_b - t)
                    if tape is not None:
                        tape.first(t, h0, self.h)
            if self.max_steps is not None and self.stats["steps"] + self.stats["rejected"] >= self.max_steps:
                return t, y, S, self.too_many(t, y)       # 2.4: the limit, before another step is tried
            ahead = min([o for o in outs if o > t], default=math.inf)
            land = min(t_b, ahead)
            h_free = self.h
            h = min(h_free, land - t)
            if tape is not None:
                tape.trial(t, h_free, ahead, h, land)
            try:
                st = self.attempt(t, y, f0, J, T, h)
            except LinearMiss as miss:
                return t, y, S, self.halted(ode_halt.LINEAR_UNSOLVED, t, h, self.unsolved(t, h, miss, "这一步"))
            if st is None or st.err > 1.0:
                self.stats["rejected"] += 1
                cut = SHRINK if st is None else max(SHRINK, SAFETY * st.err ** (-1.0 / 3.0))
                self.h = h * cut
                rejected = True
                if self.h < min_step(t):
                    bad_j = (self.m or self.own_jacobian) and not np.all(np.isfinite(J.data))
                    return t, y, S, self.halted(ode_halt.JACOBIAN_NONFINITE if bad_j else ode_halt.STEP_TOO_SMALL, t, h,
                                                self.stuck(t, y, h, JACOBIAN_NONFINITE if bad_j
                                                           else "误差估计或线性方程不收敛"))
                continue
            t_new = land if h == land - t else t + h
            y_new = st.y.copy()
            sol = self.dense(t, h, y, st.k1, st.k2)
            small, big = self.settle(y_new)
            if big:
                if self.real_crossing(t_new, y_new, big):
                    return t_new, y_new, S, self.halted(ode_halt.STATE_OUT_OF_DOMAIN, t, h,
                                                        self.crossed(sol, t, t_new, y, big) +
                                                        guard.check(self.c, self.rhs.view(t_new, y_new), y_new,
                                                                    self.present))
                self.stats["rejected"] += 1
                self.h = h / 2
                if self.h < min_step(t):
                    return t, y, S, self.halted(ode_halt.STATE_OUT_OF_DOMAIN, t, h,
                                                self.stuck(t, y, h, "数值上出界，步长减半到底仍出界"))
                continue
            for i, amount in small:
                y_new[i] = 0.0 if self.c.domain[i] >= 1 and y_new[i] < 0 else 1.0
            found = guard.check(self.c, self.rhs.view(t_new, y_new), y_new, self.present)
            if found:
                self.stats["rejected"] += 1
                self.h = h / 2
                if self.h < min_step(t):
                    return t, y, S, self.halted(ode_halt.READS_OUT_OF_DOMAIN, t, h,
                                                self.stuck(t, y, h, "试探点读到定义域外") + found)
                continue
            try:
                S_new, K1, K2 = self.sens(st, y, S, J) if self.m else (S, None, None)
            except LinearMiss as miss:
                return t, y, S, self.halted(ode_halt.LINEAR_UNSOLVED, t, h, self.unsolved(t, h, miss, "这一步的灵敏度"))
            if self.m and not np.all(np.isfinite(S_new[self.present])):
                # J at the step's midpoint or ∂f/∂p not finite there: the step's S cannot be formed (run8 1)
                self.stats["rejected"] += 1
                self.stats["sens_nonfinite"] += 1
                self.h = h * SHRINK
                rejected = True
                if self.h < min_step(t):
                    return t, y, S, self.halted(ode_halt.SENS_NONFINITE, t, h, self.stuck(t, y, h, SENS_NONFINITE))
                continue
            self.note_snaps(small)
            self.stats["steps"] += 1
            grow = GROW if not rejected else 1.0
            self.h = h * min(grow, SAFETY * st.err ** (-1.0 / 3.0) if st.err > 0 else grow)
            if h < h_free:            # the step was cut to land on an output or a breakpoint
                self.h = max(self.h, h_free)
            rejected = False
            event = self.events_in(t, t_new, y, y_new, sol)
            if event is not None:
                tau, i, what = event
                y_c = sol(tau) if tau < t_new else y_new
                S_c = (self.dense(t, h, S, K1, K2)(tau) if tau < t_new else S_new) if self.m else S
                y_c, S_c = y_c.copy(), S_c.copy()
                dtau = (-S_c[i] / self.f(tau, y_c)[i] if what == "absent" else self.activation_dtau(tau, y_c, S_c, i)) \
                    if self.m else np.zeros(0)
                self.switch(tau, y_c, S_c, i, what, dtau)
                self.stats["event_cuts"] += 1
                self.keep_outs(outs, tau, y_c, S_c)
                t, y, S = tau, y_c, S_c
                f0 = None
                continue
            t, y, S = t_new, y_new, S_new
            f0 = None if small else st.f     # a cell put on its bound: f at the new state is evaluated afresh
            self.keep_outs(outs, t, y, S)
            if f0 is not None:
                J = self.J(t, y)
                T = self.T(t, y, f0)
        return t, y, S, []

    def keep_outs(self, outs: list[float], t: float, y: np.ndarray, S: np.ndarray) -> None:
        while outs and outs[0] <= t:
            self.record(outs.pop(0), y, S)
        if self.every:          # every accepted step, event cut and breakpoint (before and after its jump)
            self.record(t, y, S)

    def record(self, t: float, y: np.ndarray, S: np.ndarray) -> None:
        self.out.append((t, np.where(self.present, y, np.nan), np.where(self.present[:, None], S, 0.0),
                         self.present.copy()))

    def halted(self, kind: str, t: float, h: float | None, problems: list[Problem]) -> list[Problem]:
        """The stop's record (``ode_halt.Halt``: s_fail = t, the last good time) next to its words, unchanged."""
        self.halt = ode_halt.Halt(kind, t, h, self.stats["steps"], self.stats["rejected"], self.max_steps)
        return problems

    def too_many(self, t: float, y: np.ndarray) -> list[Problem]:
        """2.4 / 12.2 第 5 条: the limit reached at (t, y), the last accepted state: by name, with the stiffest cell
        (this point's own J, ``ode_halt.READING``)."""
        here = ode_halt.stiffest(self.c, self.jac(t, y, stand_in=False), self.rhs.evaluate(t, y), self.present)
        self.halt = ode_halt.Halt(ode_halt.ODE_MAX_STEPS, t, self.h, self.stats["steps"], self.stats["rejected"],
                                  self.max_steps, here)
        return [ode_halt.max_steps_problem(self.c, self.halt)]

    def stuck(self, t: float, y: np.ndarray, h: float, why: str) -> list[Problem]:
        ev = self.rhs.evaluate(t, y)
        return [Problem("(积分)", None, "", f"t = {t:.10g} h: 步长缩到不能再缩（最后试的 h = {h:.3g} h），"
                                           f"带灵敏度的前推走不下去：{why}")] + guard.check(self.c, ev, y, self.present)

    def unsolved(self, t: float, h: float, miss: LinearMiss, what: str) -> list[Problem]:
        return [Problem("(积分)", None, "", f"t = {t:.10g} h（试的 h = {h:.3g} h）：{what}的线性方程 W x = b 用稀疏 LU 解出来，"
                                           f"残差照 GMRES 的量法（W 的对角缩放、相对右端）最大 {miss.worst:.3g}"
                                           f"（{miss.columns} 列），超过 GMRES 的收敛线 {GMRES_RTOL:g}；"
                                           f"带灵敏度的前推停在这里，不换解法")]

    # ------------------------------------------------------------ systems ---
    def given(self, t: float, given: Mapping, first: bool = False) -> list[Problem]:
        """Inputs at t: those the current system reads go in (``integrate.set_inputs``); those only a later system reads
        are held by name; a name no system of the walk reads is named by set_inputs as before."""
        here = {}
        for name, v in given.items():
            if name in self.reads or name not in self.known:
                here[name] = v
            else:
                a, b = v if isinstance(v, tuple) else (v, 0.0)
                self.held[name] = (float(a), float(b), t)
        return set_inputs(self.c, self.rhs, t, here, first)

    def use(self, c: Compiled, t: float) -> tuple[list[str], list[Problem]]:
        """Walk ``c`` from t on: same cells, its own fluxes and inputs.  Returns (inputs c reads that nothing carried
        over, problems)."""
        if c is self.c:
            return [], []
        if tuple(c.cells) != tuple(self.c.cells):
            return [], [Problem("(起病)", None, "", f"t = {t:.10g} h: 起病后的系统和起病前的格不同（{c.n} 格对 "
                                                   f"{self.c.n} 格），灵敏度的行接不上")]
        value, slope = self.rhs.inputs.at(t), self.rhs.inputs.slope
        for j, name in enumerate(self.c.inputs):
            self.held[name] = (float(value[j]), float(slope[j]), t)
        owned = {self.c.inputs[j]: v for j, v in self.owner.items()}
        present = self.present.copy()
        self.c, self.reads = c, set(c.inputs)
        self.rhs = Rhs(c)
        self.rhs.present = present
        self.jac = AnalyticJacobian(c, self.rhs)
        self.feeds = absent.Feeds(c)
        v, s, missing = np.zeros(len(c.inputs)), np.zeros(len(c.inputs)), []
        for j, name in enumerate(c.inputs):
            if name in self.held:
                a, b, since = self.held.pop(name)
                v[j], s[j] = a + b * (t - since), b
            else:
                missing.append(name)
        self.rhs.inputs = Inputs(v, s, t)
        index = {name: j for j, name in enumerate(c.inputs)}
        self.owner = {index[name]: o for name, o in owned.items() if name in index}
        return missing, []

    # ------------------------------------------------------------ jumps ---
    def onset(self, k: int, on: Onset, y: np.ndarray, S: np.ndarray, d0: int) -> list[Problem]:
        """The onset's inputs, then its actions; columns t[k], ξ[k] per the jump formula (see the module text)."""
        t = on.t
        ct, cx = d0 + 2 * k, d0 + 2 * k + 1
        if not self.m:          # a walk without sensitivities: the columns are worked on a scratch block and dropped
            S = np.zeros((self.c.n, cx + 1))
        f_minus = np.zeros(self.c.n) if t == self.rest else self.f(t, y)
        missing, problems = self.use(on.system, t) if on.system is not None else ([], [])
        if problems:
            return problems
        problems = set_inputs(self.c, self.rhs, t, on.inputs, first=False)
        problems += [Problem("(输入)", None, name, f"t = {t:.10g} h 起病后的系统读这个输入，起点、变化、起病都没给它的值")
                     for name in missing if name not in on.inputs]
        index = {name: j for j, name in enumerate(self.c.inputs)}
        for name in sorted(on.inputs):
            if name in index:
                v = on.inputs[name]
                b = float(v[1]) if isinstance(v, tuple) else 0.0
                da, db = on.d_inputs.get(name, (0.0, 0.0))
                self.owner[index[name]] = (ct, cx, b, float(da), float(db), t)
        S[:, ct] = f_minus
        z = y.copy()
        present = self.present.copy()
        cells = self.c.index()
        for a in on.actions:
            i = cells[a.var]
            d = delta(a, on.xi)
            dd = a.intensity_scale * d if a.scaling == "exp" else (a.intensity_scale if a.scaling == "add" else 0.0)
            if a.op == "add":
                z[i] += d
                S[i, cx] += dd
            elif a.op == "subtract":
                z[i] -= d
                S[i, cx] -= dd
            elif a.op == "scale_exp":         # e^Δ past the floats: on the log scale (background.times_exp)
                S[i] = times_exp(S[i], d)
                S[i, cx] += times_exp(z[i], d) * dd
                z[i] = times_exp(z[i], d)
            elif a.op == "approach_one":
                S[i] = times_exp(S[i], -d)
                if LN_MIN <= -d <= LN_MAX and math.isfinite(dd):
                    S[i, cx] += (1.0 - z[i]) * math.exp(-d) * dd
                else:                           # e^(−Δ) dΔ/dξ on ln Δ: Δ past the floats gives 0, not 0 · inf
                    S[i, cx] += (1.0 - z[i]) * decayed_slope(a, on.xi)
                z[i] = 1.0 - times_exp(1.0 - z[i], -d)
            elif a.op == "seed_log":
                if present[i]:
                    wy, wd = one_over_one_plus_exp(d - z[i]), one_over_one_plus_exp(z[i] - d)
                    S[i] *= wy
                    S[i, cx] += wd * dd
                    z[i] = float(np.logaddexp(z[i], d))
                else:
                    S[i] = 0.0
                    S[i, cx] = dd
                    z[i], present[i] = d, True
        if on.actions:
            placed: list[tuple[int, float]] = []
            problems += apply_jump(self.c, y, self.present, Jump(t, on.trigger, on.xi, tuple(on.actions)),
                                   self.atol, placed)
            self.note_snaps(placed)
        self.at_once(t, y, S)
        S[:, ct] -= self.f(t, y)
        S[~self.present] = 0.0
        return problems

    def change(self, ch: Change, y: np.ndarray, S: np.ndarray) -> list[Problem]:
        """A fixed-time change: inputs (an onset's ownership of them ends), seeds (S row scaled or cleared)."""
        problems = self.given(ch.t, ch.inputs)
        index = {name: j for j, name in enumerate(self.c.inputs)}
        for name in ch.inputs:
            self.owner.pop(index.get(name, -1), None)
        cells = self.c.index()
        for name in sorted(ch.seeds):
            i = cells.get(name)
            if i is not None and self.present[i]:
                S[i] *= one_over_one_plus_exp(ch.seeds[name] - y[i])
            elif i is not None:
                S[i] = 0.0
            found = absent.seed(self.c, y, self.present, name, ch.seeds[name])
            if found:
                problems.append(found)
            else:
                self.switches.append((ch.t, name, "seeded"))
        return problems


def run(c: Compiled, y0: np.ndarray, present0: np.ndarray, t0: float, t_stop: float,
        inputs0: Mapping | None = None, changes: tuple[Change, ...] = (), onsets: tuple[Onset, ...] = (),
        S0: np.ndarray | None = None, dfdp: Callable | None = None, t_out=(),
        rtol: float = RTOL, atol=ATOL, linear: str = LINEAR, sens: bool = True, steps: bool = False,
        ckpt=None, rest: bool = False, max_steps: int | None = None, own_jacobian: bool = False) -> SensResult:
    """Integrate (y, S) from t0 to t_stop.  Breakpoints: ``changes`` (fixed) and ``onsets`` (their t).

    At one time: changes first, then onsets by ``Onset.name``, then in the order given.  An output at a breakpoint
    shows the state just before it; an output at t0 the state after t0's breakpoints (as integrate.run).
    An onset with a ``system`` walks that system from then on; ``inputs0`` and ``changes`` may name inputs only a
    later system reads (held until then).

    ``sens=False``: the same walk (same steps, jumps, swaps and stops) without the sensitivity columns, for callers
    that only need values; ``S0`` and ``dfdp`` are then not used and ``S`` has no columns.  ``steps=True``: the state
    is also recorded at every accepted step and at every breakpoint (just before its jump and just after).
    ``ckpt``: a ``walk_ckpt.Cache`` shared by walks that differ only in their onsets (and S0's values): the walk
    before its first onset is taken up from the last checkpoint an earlier walk left on the way, the result the same
    byte for byte.
    ``rest``: the state was held (not walked) up to t0 (写法约定 t6d 6.2 的保持; ``laplace.walk(hold_until=...)``): an
    onset at t0 jumps from rest, f- = 0 in its t column (nothing moved before it).
    ``max_steps`` (s12 card 2; 写法约定 t6l 2.4): the caller's limit on this walk's adaptive steps, accepted + rejected,
    counted from t0 to t_stop across every change and onset (``stats["steps"] + stats["rejected"]``); when it is
    reached before the next step is tried the walk stops by name (``ode_halt.ODE_MAX_STEPS``).  None: no limit (the
    old path).  ``own_jacobian``: no stand-in J without sensitivities either (第 4 节 derived): a non-finite J rejects
    the step, at the bottom the walk stops by name (JACOBIAN_NONFINITE), counted in ``stats["jacobian_nonfinite"]``.
    ``halt``: how the walk stopped (``ode_halt.Halt``, s_fail and the counts), None when it arrived.
    """
    d0 = 0 if (S0 is None or not sens) else np.asarray(S0).reshape(c.n, -1).shape[1]
    m = d0 + 2 * len(onsets) if sens else 0
    columns = ([f"v{k}" for k in range(d0)] + [f"{w}[{k}]" for k in range(len(onsets)) for w in ("t", "xi")]) if sens else []
    w = Walk(c, rtol, atol, linear, m, dfdp if sens else None, max_steps, own_jacobian)
    w.every = steps
    w.rest = t0 if rest else None
    w.rhs.present = np.array(present0, dtype=bool).copy()
    y = np.array(y0, dtype=float)
    S = np.zeros((c.n, m))
    if d0:
        S[:, :d0] = np.asarray(S0, dtype=float).reshape(c.n, d0)
    S[~w.present] = 0.0
    for on in onsets:
        if on.system is not None:
            w.known |= set(on.system.inputs)
    stopped = w.given(t0, dict(inputs0 or {}), first=True)
    outs = sorted(float(t) for t in t_out if t0 <= t <= t_stop)
    marks = sorted([(ch.t, 0, "", k) for k, ch in enumerate(changes) if t0 <= ch.t <= t_stop] +
                   [(on.t, 1, on.name, k) for k, on in enumerate(onsets) if t0 <= on.t <= t_stop])
    t = t0
    at = None
    if ckpt is not None and not stopped:
        key = (id(c), id(dfdp), w.rtol, w.atol.tobytes(), linear, sens, steps, repr(sorted((inputs0 or {}).items())),
               repr(changes), t0, t_stop, tuple(outs), m, tuple(sorted(w.known)), y.tobytes(), S.tobytes(),
               w.present.tobytes(), w.rest, w.max_steps, w.own_jacobian)
        first = min([mk[0] for mk in marks if mk[1] == 1], default=math.inf)
        at = ckpt.start(w, key, [mk[0] for mk in marks], first, t_stop)
    while not stopped:
        if at is None:
            if steps and any(mk[0] == t for mk in marks) and not (w.out and w.out[-1][0] == t):
                w.record(t, y, S)
            for when, kind, _, k in [mk for mk in marks if mk[0] == t]:
                if kind == 1:
                    w.tape = None           # no checkpoint from the first onset on
                stopped += w.change(changes[k], y, S) if kind == 0 else w.onset(k, onsets[k], y, S, d0)
                w.h = None
            marks = [mk for mk in marks if mk[0] > t]
            if stopped:
                break
            w.at_once(t, y, S)
            found = guard.check(w.c, w.rhs.evaluate(t, y), y, w.present)
            if found:
                stopped += found
                break
            w.keep_outs(outs, t, y, S)
        else:                               # a checkpoint: its segment's marks are done, the loop goes on inside it
            t, y, S, outs = at.t, at.y, at.S, at.outs
            marks = [mk for mk in marks if mk[0] > at.start]
        t_next = marks[0][0] if marks else t_stop
        if t_next <= t:
            break
        t, y, S, stopped = w.segment(t, t_next, y, S, outs, at)
        at = None
    if ckpt is not None:
        ckpt.finish(w)
    if stopped and w.halt is None:       # at the start, a change, an onset, or the state at a jump
        w.halt = ode_halt.Halt(ode_halt.AT_BREAKPOINT, float(t), None, w.stats["steps"], w.stats["rejected"],
                               w.max_steps)
    n_out = len(w.out)
    return SensResult(
        t=np.array([o[0] for o in w.out]), y=np.array([o[1] for o in w.out]).reshape(n_out, c.n),
        S=np.array([o[2] for o in w.out]).reshape(n_out, c.n, m), present=np.array([o[3] for o in w.out],
                                                                                    dtype=bool).reshape(n_out, c.n),
        columns=columns, t_end=float(t), y_end=np.where(w.present, y, np.nan),
        S_end=np.where(w.present[:, None], S, 0.0), present_end=w.present.copy(), stopped=stopped,
        switches=w.switches, snaps=dict(w.snaps), stats=dict(w.stats), halt=w.halt)
