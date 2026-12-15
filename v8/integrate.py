"""Walk the compiled model forward: scipy's implicit variable-order BDF, piece by piece (DESIGN §3, §4).

- The Jacobian is the closed-form one (``jacobian="analytic"``, ``jacobian.py``)
  or a grouped finite difference over the compiler's sparsity pattern
  (``"difference"``, ``fdjac``).  Newton's linear systems are solved by the
  sparse LU of ``integrate_sens.Linear`` (``solver="lu"``: diagonal pivots,
  ``integrate_sens.LU_OPTIONS``; every solve's residual measured as GMRES measures
  its own, above GMRES's line the run stops by name, nothing else is tried) or by
  GMRES with a diagonal preconditioner (``"gmres"``, scipy's).  Group walks,
  probes, drift and the report commands default to ``SOLVER`` / ``JACOBIAN``:
  the solver is ``integrate_sens.LINEAR`` (one switch for both walks), the
  Jacobian the analytic one; ``run`` itself keeps LU + difference as its own
  default.
- Breakpoints: at every ``Change`` the solver is restarted (new input values,
  seeded cells); no step crosses a change.
- When the solver's step shrinks to nothing (scipy: "Required step size is
  less than spacing between numbers"), the right-hand side is evaluated again,
  flux by flux, at the solver's own trial point (the last one, since the last
  accepted step, whose state is finite and whose rates are not) or, if there was
  none, along the rate direction from the last accepted state; the fluxes that
  read outside a curve's domain or turn non-finite there are named
  (``guard.trial_reads``).  Only when none is found does the stop keep scipy's
  sentence and the fastest cells.
- After every step the solver accepts, a cell outside its physical range by
  no more than its absolute tolerance is put back on the bound and counted
  (``rounding``; the same at every breakpoint); then the state is checked
  (``guard``).  A violation rejects the step: the solver restarts from the last accepted state with half
  that step.  When the step cannot be halved any more the run stops and reports,
  by name, the cell or flux, the time and the fluxes pushing it.  Nothing is
  clipped, changed or capped.
- An absent-capable cell that crosses below its extinction_log while falling
  goes absent at the crossing time (found on the step's dense output); the
  solver restarts there.
- An absent log cell that a production flux (or a transfer's ``to`` end) feeds
  with a value strictly > 0 is activated (约定 1.3): at a breakpoint at once,
  inside a step at the time that inflow turns positive (found on the step's
  dense output); the solver restarts there.  A cell activated this way can feed
  another at the same moment; that one is activated then too.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

import numpy as np
import scipy.sparse as sp
from scipy.integrate import BDF
from scipy.optimize import brentq
from scipy.sparse.linalg import LinearOperator, gmres

from . import absent, guard, ode_halt, rounding
from .fdjac import GroupedDifference
from .jacobian import AnalyticJacobian
from .flux_compile import Compiled
from .problems import Problem
from .rhs import Inputs, Rhs

# Numerical settings only (none of them is a model number); each is listed in the handback.
RTOL = 1e-5            # relative error per step (DESIGN table: changes how exactly, not what)
ATOL = 1e-6            # absolute error per step, in each cell's stored units
GMRES_RTOL = 1e-10     # GMRES residual relative to the right-hand side (bench_krylov)
GMRES_RESTART = 60     # Krylov basis size before restart (bench_krylov)
GMRES_MAXITER = 20     # restarts per linear solve (bench_krylov); a miss is counted, Newton then decides
FASTEST = 3            # how many fastest-changing cells a solver-failure report lists (printing only)
JACOBIAN = "analytic"  # default of group walks, probes and reports ("difference" stays as a choice)


def __getattr__(name: str):
    """``SOLVER``, the group walks' default linear solver, is ``integrate_sens.LINEAR`` (read where it is set, so one
    switch chooses for the walks with and without sensitivities; imported late, as integrate_sens imports this)."""
    if name == "SOLVER":
        from .integrate_sens import LINEAR
        return LINEAR
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


@dataclass(frozen=True)
class Change:
    """At time ``t``: new input values (value, or (value, slope per hour)) and cells to seed (ln C0)."""
    t: float
    inputs: Mapping[str, float | tuple[float, float]] = field(default_factory=dict)
    seeds: Mapping[str, float] = field(default_factory=dict)


@dataclass
class Result:
    t: np.ndarray                  # output times
    y: np.ndarray                  # (len(t), n) stored values; nan where absent
    present: np.ndarray            # (len(t), n) bool
    t_end: float                   # where the run ended (t_stop, or where it stopped)
    y_end: np.ndarray
    present_end: np.ndarray
    stopped: list[Problem]         # empty = ran to the end
    switches: list[tuple[float, str, str]]   # (t, cell, "seeded" | "absent" | "activated")
    stats: dict[str, int]
    snapped: dict = field(default_factory=dict)   # rounding tally: cell -> [times, largest distance, atol]
    halt: ode_halt.Halt | None = None              # how it stopped (None: it arrived); s12 card 2


def min_step(t: float) -> float:
    """scipy BDF's own smallest step at time t (10 spacings of float64 there)."""
    return 10 * abs(np.nextafter(t, np.inf) - t)


class MaxSteps(Exception):
    """The run's step limit is reached and scipy is about to try another step (``Run.segment`` stops by name)."""


class Solver(BDF):
    """scipy's BDF; a Newton matrix that is not finite (or, for the LU, exactly singular) counts as a failed Newton
    iteration.

    A non-finite Jacobian comes from a predicted state outside some curve's
    domain; the solve then returns nan, Newton does not converge, and scipy halves
    the step itself (no exception, no restart).  ``linear`` = "lu": each Newton
    matrix is factored once by ``integrate_sens.Linear`` (the LU the walks with
    sensitivities use) and every solve's residual is checked there
    (``integrate_sens.LinearMiss`` goes up to ``Run.segment``, which stops by
    name); "gmres": each linear system is solved by diagonally preconditioned
    GMRES.
    """

    def __init__(self, *args, stats: dict, linear: str, limit: int | None = None, used: int = 0, **kwargs):
        # s12 card 2: every step scipy tries is counted.  scipy retries a rejected step inside one step() call
        # (_step_impl's loop: Newton not converging, or the error test failing); those are counted here as they
        # begin.  scipy reads ``self.newton_tol`` once for every Newton solve it starts and nowhere else in a step
        # (tests/v8/test_ode_max_steps.py holds scipy's source to that); a solve that follows a fresh Jacobian (njev
        # moved since the last read) retries the same step, any other begins a new one.  ``limit``: the run's
        # max_steps; a new step that would pass it raises MaxSteps before it is tried.  ``used``: the steps the walk's
        # earlier runs took (s12 card 2b, 工头裁定 2): the limit is the whole walk's.
        self._stats, self._limit, self._tried, self._njev_seen = stats, limit, 0, None
        self._used = used
        super().__init__(*args, **kwargs)
        from .integrate_sens import Linear
        krylov = linear == "gmres"

        def lu(A):
            if not np.all(np.isfinite(A.data if sp.issparse(A) else A)):
                stats["nonfinite_newton_matrix"] += 1
                return None
            if not krylov:
                self.nlu += 1
                direct = Linear("lu", stats)
                if not direct.factor(sp.csc_matrix(A)):
                    stats["singular_newton_matrix"] += 1
                    return None
                return direct
            A = sp.csr_matrix(A)
            d = A.diagonal()
            return A, LinearOperator(A.shape, matvec=lambda v: v / d)

        def solve_lu(LU, b):
            if LU is None:
                return np.full_like(b, np.nan)
            if not krylov:   # counted by integrate_sens.Linear as linear_columns
                return LU.solve(b)
            A, M = LU
            x, info = gmres(A, b, M=M, rtol=GMRES_RTOL, atol=0.0, restart=GMRES_RESTART, maxiter=GMRES_MAXITER)
            stats["linear_solves"] += 1
            stats["gmres_not_converged"] += int(info != 0)
            return x

        self.lu, self.solve_lu = lu, solve_lu

    @property
    def newton_tol(self) -> float:
        if self._njev_seen is None or self.njev == self._njev_seen:     # not a retry after a fresh J: a new step
            st = self._stats
            if self._limit is not None and \
                    self._used + st["steps"] + st["rejected"] + st["bdf_rejected"] + self._tried >= self._limit:
                raise MaxSteps
            self._tried += 1
        self._njev_seen = self.njev
        return self._newton_tol

    @newton_tol.setter
    def newton_tol(self, value: float) -> None:
        self._newton_tol = value

    def _step_impl(self):
        """scipy's step; the steps it tried and did not keep go to ``stats["bdf_rejected"]``."""
        self._tried, self._njev_seen = 0, None
        try:
            ok, message = super()._step_impl()
        except BaseException:
            self._stats["bdf_rejected"] += self._tried
            raise
        self._stats["bdf_rejected"] += self._tried - (1 if ok else 0)
        return ok, message


class Run:
    def __init__(self, c: Compiled, rtol: float, atol, solver: str = "lu", jacobian: str = "difference",
                 max_steps: int | None = None, own_jacobian: bool = False, steps_before: tuple[int, int] = (0, 0)):
        if solver not in ("lu", "gmres"):
            raise ValueError(f"solver must be 'lu' or 'gmres', not {solver!r}")
        if own_jacobian and jacobian != "analytic":
            raise ValueError("own_jacobian needs jacobian='analytic' (the grouped difference always stands in)")
        self.max_steps, self.own_jacobian = max_steps, own_jacobian      # s12 card 2
        self.before = steps_before          # (accepted, rejected) by the walk's earlier runs (s12 card 2b)
        self.halt: ode_halt.Halt | None = None
        self.j_bad = False          # own_jacobian: a non-finite J handed to Newton since the last accepted step
        self.c, self.rtol, self.atol, self.solver = c, rtol, atol, solver
        self.atol_cell = np.broadcast_to(np.asarray(atol, dtype=float), (c.n,)).astype(float)
        self.snapped: dict = {}
        self.trial: tuple[float, np.ndarray] | None = None   # last trial point with finite state, non-finite rates
        self.fail_h: float | None = None                     # the step tried first since the last accepted one
        self.rhs = Rhs(c)
        if jacobian == "analytic":   # closed-form Jacobian (jacobian.py)
            self.jac = AnalyticJacobian(c, self.rhs)
        elif jacobian == "difference":
            self.jac = GroupedDifference(c, self.rhs)
        else:
            raise ValueError(f"jacobian must be 'difference' or 'analytic', not {jacobian!r}")
        self.stats = {"steps": 0, "rejected": 0, "solver_starts": 0, "nfev": 0, "njev": 0, "nlu": 0,
                      "linear_solves": 0, "gmres_not_converged": 0, "nonfinite_newton_matrix": 0,
                      "step_errors": 0, "bdf_rejected": 0, "jacobian_nonfinite": 0}
        if solver == "lu":   # integrate_sens.Linear counts its columns; a singular LU is a failed Newton iteration
            self.stats.update(linear_columns=0, singular_newton_matrix=0)
        self.switches: list[tuple[float, str, str]] = []
        self.feeds = absent.Feeds(c)
        self.out_t: list[float] = []
        self.out_y: list[np.ndarray] = []
        self.out_p: list[np.ndarray] = []

    def solver_at(self, t: float, y: np.ndarray, t_bound: float, first_step: float | None):
        self.stats["solver_starts"] += 1
        kw = dict(rtol=self.rtol, atol=self.atol, jac=self.own_jac if self.own_jacobian else self.jac,
                  first_step=first_step)
        return Solver(self.watch, t, y, t_bound, stats=self.stats, linear=self.solver, limit=self.max_steps,
                      used=sum(self.before), **kw)

    def counts(self) -> tuple[int, int]:
        """The whole walk's (accepted, rejected): the earlier runs' and this one's (s12 card 2b, 工头裁定 2)."""
        st = self.stats
        return self.before[0] + st["steps"], self.before[1] + st["rejected"] + st["bdf_rejected"]

    def own_jac(self, t: float, y: np.ndarray):
        """J at (t, y) as it is (``own_jacobian``, 第 4 节 derived): a non-finite one goes to Newton, whose matrix is
        then not factored (``nonfinite_newton_matrix``): scipy refreshes J or halves the step; counted."""
        J = self.jac(t, y, stand_in=False)
        if not np.all(np.isfinite(J.data)):
            self.stats["jacobian_nonfinite"] += 1
            self.j_bad = True
        return J

    def halted(self, kind: str, t: float, h: float | None, problems: list[Problem]) -> list[Problem]:
        """The stop's record (``ode_halt.Halt``, s_fail = t) next to its words, unchanged."""
        self.halt = ode_halt.Halt(kind, t, h, *self.counts(), self.max_steps)
        return problems

    def too_many(self, t: float, y: np.ndarray, h: float) -> list[Problem]:
        """2.4 / 12.2 第 4 条: the limit reached at the last accepted state (t, y): by name, with the stiffest cell (its
        own J there; for the grouped difference its J as it gives it).  ``h``: the step scipy began this step()
        with (the size of a step it retried inside it is scipy's own)."""
        J = self.jac(t, y, stand_in=False) if isinstance(self.jac, AnalyticJacobian) else self.jac(t, y)
        here = ode_halt.stiffest(self.c, J, self.rhs.evaluate(t, y), self.rhs.present)
        self.halt = ode_halt.Halt(ode_halt.ODE_MAX_STEPS, t, h, *self.counts(), self.max_steps, here)
        return [ode_halt.max_steps_problem(self.c, self.halt)]

    def watch(self, t: float, y: np.ndarray) -> np.ndarray:
        """The right-hand side as the solver calls it; remembers the last trial point that read outside a domain."""
        dy = self.rhs(t, y)
        if not np.all(np.isfinite(dy)) and np.all(np.isfinite(y)):
            self.trial = (float(t), np.array(y, dtype=float))
        return dy

    def keep(self, s) -> None:
        self.stats["stale_jacobian"] = self.jac.stale
        self.stats["nfev"] += s.nfev
        self.stats["njev"] += s.njev
        self.stats["nlu"] += s.nlu

    def record(self, t: float, y: np.ndarray) -> None:
        self.out_t.append(t)
        self.out_y.append(np.where(self.rhs.present, y, np.nan))
        self.out_p.append(self.rhs.present.copy())

    def segment(self, t_a: float, t_b: float, y: np.ndarray, outs: list[float]) -> tuple[float, np.ndarray, list[Problem]]:
        """Integrate [t_a, t_b]; record outputs in (t_a, t_b]; return (t, y, stop problems)."""
        from .integrate_sens import LinearMiss   # late: integrate_sens imports this module
        s = self.solver_at(t_a, y, t_b, None)
        while True:
            if s.status == "finished" or s.t >= t_b:
                self.keep(s)
                return s.t, s.y, []
            t_prev, y_prev, h_try = s.t, s.y.copy(), s.h_abs
            found: list[Problem] = []
            try:
                message = s.step()
                failed = s.status == "failed"
            except MaxSteps:             # 2.4: the caller's limit, before another step is tried
                self.keep(s)
                return t_prev, y_prev, self.too_many(t_prev, y_prev, h_try)
            except LinearMiss as miss:   # the LU's residual above GMRES's line: stop here by name, nothing else tried
                self.keep(s)
                return t_prev, y_prev, self.halted(ode_halt.LINEAR_UNSOLVED, t_prev, h_try,
                                                   self.unsolved(t_prev, h_try, miss))
            except (RuntimeError, np.linalg.LinAlgError) as exc:   # e.g. a non-finite Jacobian -> singular LU
                message, failed = f"{type(exc).__name__}: {exc}", True
                self.stats["step_errors"] += 1
            if not failed:
                placed = self.settle(s)
                found = guard.check(self.c, self.rhs.evaluate(s.t, s.y), s.y, self.rhs.present)
                if not found:
                    rounding.note(self.snapped, self.c, placed, self.atol_cell)
                    s = self.accept(s, t_prev, y_prev, t_b, outs)
                    continue
                self.stats["rejected"] += 1
                h_try = s.t - t_prev
                if not self.overshoot(s.t, s.y):
                    rounding.note(self.snapped, self.c, placed, self.atol_cell)
                    self.keep(s)
                    return s.t, s.y, self.halted(ode_halt.STATE_OUT_OF_DOMAIN, t_prev, h_try,
                                                 self.crossed(s, t_prev, y_prev) + found)
            self.keep(s)
            if self.fail_h is None:
                self.fail_h = h_try
            if h_try > 2 * min_step(t_prev):
                s = self.solver_at(t_prev, y_prev, t_b, h_try / 2)
                continue
            if found:
                kind = ode_halt.STATE_OUT_OF_DOMAIN if self.out_of_range(s.y) else ode_halt.READS_OUT_OF_DOMAIN
                return s.t, s.y, self.halted(kind, t_prev, h_try, self.crossed(s, t_prev, y_prev) + found)
            words = self.explain(t_prev, y_prev, h_try, message)
            if self.j_bad:               # own_jacobian: the step shrank to nothing on a non-finite J
                from .integrate_sens import JACOBIAN_NONFINITE
                return t_prev, y_prev, self.halted(ode_halt.JACOBIAN_NONFINITE, t_prev, h_try, [Problem(
                    "(积分)", None, "", f"t = {t_prev:.10g} h: 步长缩到不能再缩（最后试的 h = {h_try:.3g} h），"
                                        f"前推走不下去：{JACOBIAN_NONFINITE}")] + words)
            named = words and words[0].message.startswith(f"t = {t_prev:.10g} h: 步长缩到不能再缩，解法走不下去（")
            return t_prev, y_prev, self.halted(ode_halt.READS_OUT_OF_DOMAIN if named else ode_halt.STEP_TOO_SMALL,
                                               t_prev, h_try, words)

    def unsolved(self, t: float, h: float, miss) -> list[Problem]:
        return [Problem("(积分)", None, "", f"t = {t:.10g} h（试的 h = {h:.3g} h）：牛顿迭代的线性方程用稀疏 LU 解出来，"
                                           f"残差照 GMRES 的量法（矩阵的对角缩放、相对右端）最大 {miss.worst:.3g}"
                                           f"（{miss.columns} 列），超过 GMRES 的收敛线 {GMRES_RTOL:g}；"
                                           f"前推停在这里，不换解法")]

    def settle(self, s) -> list[tuple[int, float]]:
        """Rounding-level crossings in the step just taken, put back on the bound in the solver's own state.

        scipy's BDF keeps the current value twice: ``y`` and the first row of its
        difference array ``D`` (the next step predicts from ``D``); both are set.
        """
        placed = rounding.settle(self.c, s.y, self.rhs.present, self.atol_cell)
        for i, _ in placed:
            s.D[0, i] = s.y[i]
        return placed

    def out_of_range(self, y: np.ndarray) -> list[tuple[int, float, int]]:
        """(cell, the bound it is past, outward sign) for every present linear cell outside its domain."""
        return rounding.outside(self.c, y, self.rhs.present)

    def overshoot(self, t: float, y: np.ndarray) -> bool:
        """True when some cell is past its bound only numerically: placed on the bound, its rate points back in.

        DESIGN §3: a step that leaves the domain is rejected and retried smaller;
        when the rate still points outward at the bound, the crossing is real.
        """
        for i, bound, sign in self.out_of_range(y):
            probe = y.copy()
            probe[i] = bound
            if not self.rhs.evaluate(t, probe).dy[i] * sign > 0:
                return True
        return False

    def crossed(self, s, t_prev: float, y_prev: np.ndarray) -> list[Problem]:
        """Where a real crossing happened: the last good time, and each cell's crossing time on the dense output."""
        out = [Problem("(积分)", None, "", f"上一个没出界的时刻 t = {t_prev:.10g} h，第一次看到出界是 t = {s.t:.10g} h"
                                           f"（下面各条是那一刻的样子）")]
        sol = s.dense_output()
        for i, bound, sign in self.out_of_range(s.y):
            if sign < 0:
                t_x = absent.crossing_time(sol, i, bound, t_prev, s.t, y_prev[i])
            else:   # going up through 1: the same search on the negated value
                t_x = absent.crossing_time(lambda t: -sol(t), i, -bound, t_prev, s.t, -y_prev[i])
            place = self.c.cell_places[i]
            out.append(Problem(place.file, place.line, self.c.cells[i], f"约在 t = {t_x:.10g} h 越过 {bound:g}"))
        return out

    def trial_points(self, t: float, y: np.ndarray, h: float) -> list[tuple[float, np.ndarray]]:
        """The solver's own last bad trial point; failing that, y + h_k f(y) for the steps it tried, smallest last."""
        if self.trial is not None:
            return [self.trial]
        dy = self.rhs.evaluate(t, y).dy
        h_k, out = max(self.fail_h or h, h), []
        while h_k >= h and len(out) < 2000:
            out.append((t + h_k, y + h_k * dy))
            h_k /= 2
        return out

    def named_stop(self, t: float, y: np.ndarray, h: float, message: str) -> list[Problem]:
        """By name: the fluxes reading outside a domain (or turning non-finite) on the solver's trial direction."""
        found, where = [], None
        for t_k, y_k in self.trial_points(t, y, h):
            ev_k = self.rhs.evaluate(t_k, y_k)
            got = guard.trial_reads(self.c, ev_k, self.rhs.present)
            if got:
                found, where = got, (t_k, y_k, ev_k)
        if not found:
            return []
        t_k, y_k, ev_k = where
        out = [Problem("(积分)", None, "", f"t = {t:.10g} h: 步长缩到不能再缩，解法走不下去（解法的原话：{message}）。"
                                           f"在最后一个接受的状态上沿解法的试探方向（试探点 t = {t_k:.10g} h）"
                                           f"按通路逐条再算右端，下面这些通路读到定义域外或成了非有限数：")]
        out += found
        ev = self.rhs.evaluate(t, y)
        active = np.bincount(self.c.k_flux, self.rhs.present[self.c.k_cell], minlength=len(self.c.x_role)) > 0
        for i in guard.domain_cells(self.c, ev_k, active):
            sign = int(np.sign(y_k[i] - y[i]))
            out.append(guard.cell_problem(self.c, ev, i, f"上面读的这一格在最后一个接受的状态上 = {guard.fmt(y[i])}，"
                                                         f"试探点上 = {guard.fmt(y_k[i])}", sign))
        return out

    def explain(self, t: float, y: np.ndarray, h: float, message: str) -> list[Problem]:
        """Why the solver cannot go on: by name when a flux on its trial direction reads outside a domain;
        otherwise its words, the state now, and the state one Euler step ahead."""
        named = self.named_stop(t, y, h, message)
        if named:
            return named
        ev = self.rhs.evaluate(t, y)
        ahead = y + h * ev.dy
        out = [Problem("(积分)", None, "", f"t = {t:.10g} h: 步长缩到不能再缩，解法走不下去：{message}")]
        scaled = np.abs(ev.dy) / (np.asarray(self.atol) + self.rtol * np.abs(y))
        scaled[~self.rhs.present] = 0.0
        for i in sorted(range(self.c.n), key=lambda i: (-np.nan_to_num(scaled[i], nan=np.inf), i))[:FASTEST]:
            place = self.c.cell_places[i]
            out.append(Problem(place.file, place.line, self.c.cells[i],
                               f"t = {t:.10g} h: 这一格变得最快之一（{float(ev.dy[i]):.6g}/h，值 {float(y[i]):.6g}）；"
                               f"推它的通路：{guard.pushers(self.c, ev, i, int(np.sign(ev.dy[i])))}"))
        out += guard.check(self.c, ev, y, self.rhs.present)
        out += guard.check(self.c, self.rhs.evaluate(t + h, ahead), ahead, self.rhs.present)
        return out

    def accept(self, s, t_prev: float, y_prev: np.ndarray, t_b: float, outs: list[float]):
        """Record outputs of an accepted step; cut it at an extinction or an activation (a new solver starts there)."""
        self.stats["steps"] += 1
        self.trial, self.fail_h, self.j_bad = None, None, False
        sol = s.dense_output()
        cuts = [cut for cut in (self.extinction(sol, t_prev, s.t, y_prev, s.y), self.activation(sol, t_prev, s.t, s.y))
                if cut is not None]
        cut = min(cuts, key=lambda cut: cut[0]) if cuts else None
        t_new = s.t if cut is None else cut[0]
        while outs and outs[0] <= t_new:
            tt = outs.pop(0)
            self.record(tt, sol(tt) if tt < s.t else s.y)
        if cut is not None:
            t_c, y_c, i, what = cut
            if what == "absent":
                self.rhs.present[i] = False
            else:
                y_c[i] = absent.activation_level(self.c, i)
                self.rhs.present[i] = True
            self.switches.append((t_c, self.c.cells[i], what))
            self.activate_now(t_c, y_c)
            self.keep(s)
            return self.solver_at(t_c, y_c, t_b, None)
        return s

    def activation(self, sol, t_a: float, t_b: float, y_b: np.ndarray):
        """Earliest time in [t_a, t_b] where a positive inflow into an absent log cell begins (约定 1.3)."""
        present = self.rhs.present
        fed = self.feeds.fed(self.rhs.evaluate(t_b, y_b).flux, present)
        found = []
        for i in fed:
            def inflow(t: float, i: int = i) -> float:
                return self.feeds.inflow(self.rhs.evaluate(t, sol(t)).flux, present)[i]
            t_c = t_a if inflow(t_a) > 0 else brentq(inflow, t_a, t_b)
            found.append((t_c, i))
        if not found:
            return None
        t_c, i = min(found)
        return t_c, (sol(t_c) if t_c < t_b else y_b.copy()), i, "activated"

    def activate_now(self, t: float, y: np.ndarray) -> None:
        """Activate every absent log cell fed with a strictly positive inflow now, and those that feeds in turn."""
        while True:
            fed = self.feeds.fed(self.rhs.evaluate(t, y).flux, self.rhs.present)
            if not fed:
                return
            for i in fed:
                y[i] = absent.activation_level(self.c, i)
                self.rhs.present[i] = True
                self.switches.append((t, self.c.cells[i], "activated"))

    def extinction(self, sol, t_a: float, t_b: float, y_a: np.ndarray, y_b: np.ndarray):
        """Earliest time in (t_a, t_b] where a falling absent-capable cell is below its extinction_log."""
        found = []
        for i in absent.below(self.c, self.rhs.present, y_b).tolist():
            found.append((absent.crossing_time(sol, i, self.c.extinction[i], t_a, t_b, y_a[i]), i))
        for t_c, i in sorted(found):
            y_c = sol(t_c) if t_c < t_b else y_b.copy()
            if self.rhs.evaluate(t_c, y_c).dy[i] < 0:
                return t_c, y_c, i, "absent"
        return None

    def falling_below_now(self, t: float, y: np.ndarray) -> None:
        """At a breakpoint: cells already below extinction_log and falling go absent at once."""
        dy = self.rhs.evaluate(t, y).dy
        for i in absent.below(self.c, self.rhs.present, y).tolist():
            if dy[i] < 0:
                self.rhs.present[i] = False
                self.switches.append((t, self.c.cells[i], "absent"))


def set_inputs(c: Compiled, rhs: Rhs, t: float, given: Mapping, first: bool) -> list[Problem]:
    index = {name: j for j, name in enumerate(c.inputs)}
    value, slope = rhs.inputs.at(t), rhs.inputs.slope.copy()
    problems = []
    for name in sorted(given):
        if name not in index:
            problems.append(Problem("(输入)", None, name, "没有通路读这个输入"))
            continue
        v = given[name]
        a, b = (v if isinstance(v, tuple) else (v, 0.0))
        value[index[name]], slope[index[name]] = float(a), float(b)
    if first:
        for name in c.inputs:
            if name not in given:
                problems.append(Problem("(输入)", None, name, "通路读这个输入，起点却没给它的值"))
    rhs.inputs = Inputs(value, slope, t)
    return problems


def run(c: Compiled, y0: np.ndarray, present0: np.ndarray, t0: float, t_stop: float,
        inputs0: Mapping | None = None, changes: tuple[Change, ...] = (), t_out=(),
        rtol: float = RTOL, atol=ATOL, solver: str = "lu", jacobian: str = "difference",
        max_steps: int | None = None, own_jacobian: bool = False, steps_before: tuple[int, int] | None = None
        ) -> Result:
    """Integrate from (t0, y0) to t_stop.

    An output at a change time shows the state just before the change; an output
    at t0 shows the state after the changes at t0.

    s12 card 2 (写法约定 t6j 2.4, 第 4 节 derived): every step scipy tries is counted, accepted (``stats["steps"]``)
    and rejected (``stats["rejected"]``: kept by scipy, rejected here by the domain check; ``stats["bdf_rejected"]``:
    rejected inside scipy).  ``max_steps``: the caller's limit on their sum over this run (a caller that walks one
    forward in several runs passes what is left); reached before the next step is tried, the run stops by name
    (``ode_halt.ODE_MAX_STEPS``).  None: no limit (the old path).  ``own_jacobian``: Newton gets every J as it is,
    never the last finite one; a non-finite J fails Newton, scipy refreshes J or halves the step, at the bottom the
    run stops by name (JACOBIAN_NONFINITE), counted in ``stats["jacobian_nonfinite"]``.  ``halt``: how it stopped.

    s12 card 2b (工头裁定 2 on card 2's NEED_FOREMAN 第 2 条): ``max_steps`` is the limit of the whole walk forward, and
    a walk done in several runs passes with it ``steps_before`` = (accepted, rejected) its earlier runs took (no
    default: the two go together, one without the other is a ValueError).  The comparison with the limit and the
    counts in ``halt`` (and so in the stop's words) are the whole walk's; ``stats["walk_accepted"]`` /
    ``stats["walk_rejected"]`` hand back the running total, which the caller passes on to the next run as it is.  They
    are there only when the two numbers were given (a total, not a per-run count to be summed); without them the run
    is as before.
    """
    if (max_steps is None) != (steps_before is None):
        raise ValueError("max_steps 和 steps_before 要一起给（整次前推的上限、前几次已用的步数；工头裁定 2）")
    before = (0, 0)
    if steps_before is not None:
        before = tuple(steps_before)
        if len(before) != 2 or not all(isinstance(k, int) and not isinstance(k, bool) and k >= 0 for k in before):
            raise ValueError(f"steps_before 要 (接受, 拒绝) 两个不为负的整数，读到 {steps_before!r}")
    r = Run(c, rtol, atol, solver, jacobian, max_steps, own_jacobian, before)
    r.rhs.present = present0.copy()
    y = np.array(y0, dtype=float)
    stopped = set_inputs(c, r.rhs, t0, dict(inputs0 or {}), first=True)
    outs = sorted(float(t) for t in t_out if t0 <= t <= t_stop)
    marks = sorted([ch for ch in changes if t0 <= ch.t <= t_stop], key=lambda ch: ch.t)
    t = t0
    while not stopped:
        for ch in [m for m in marks if m.t == t]:
            stopped += set_inputs(c, r.rhs, t, ch.inputs, first=False)
            for name in sorted(ch.seeds):
                problem = absent.seed(c, y, r.rhs.present, name, ch.seeds[name])
                if problem:
                    stopped.append(problem)
                else:
                    r.switches.append((t, name, "seeded"))
        marks = [m for m in marks if m.t > t]
        if stopped:
            break
        r.falling_below_now(t, y)
        r.activate_now(t, y)
        rounding.note(r.snapped, c, rounding.settle(c, y, r.rhs.present, r.atol_cell), r.atol_cell)
        found = guard.check(c, r.rhs.evaluate(t, y), y, r.rhs.present)
        if found:   # already outside at a breakpoint: no step can help
            stopped += found
            break
        while outs and outs[0] <= t:
            r.record(outs.pop(0), y)
        t_next = marks[0].t if marks else t_stop
        if t_next <= t:
            break
        t, y, stopped = r.segment(t, t_next, y, outs)
    if stopped and r.halt is None:       # at the start, a change, or the state at a breakpoint
        r.halt = ode_halt.Halt(ode_halt.AT_BREAKPOINT, float(t), None, *r.counts(), r.max_steps)
    if steps_before is not None:
        r.stats["walk_accepted"], r.stats["walk_rejected"] = r.counts()
    n_out = len(r.out_t)
    return Result(np.array(r.out_t), np.array(r.out_y).reshape(n_out, c.n),
                  np.array(r.out_p, dtype=bool).reshape(n_out, c.n), float(t), np.where(r.rhs.present, y, np.nan),
                  r.rhs.present.copy(), stopped, r.switches, dict(r.stats), r.snapped, r.halt)
