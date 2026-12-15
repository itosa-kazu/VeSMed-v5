"""How one ODE walk stopped, in one form for every reason, for the caller to deal with by scenario (s12 card 2).

写法约定 t6j 2.4 「单次 ODE 前推的确定性步数上限」: a walk counts its adaptive steps, accepted and rejected, and stops
at the limit; 「超过步数上限与状态越界、derived 非有限/越界同级，统一按 12.2 第 4 条五类场景处置」 (q11 R9 = 甲, R6,
补 1).  The two walks (``integrate_sens.run``, ``integrate.run``) take the limit as ``max_steps`` from their caller
(None: no limit; they read no model_config key themselves: which of ``ode_max_steps_chronic`` / ``_acute`` applies
is the caller's to say, COMMON 「一次前推的步数上限」).  At the limit they do not raise and do not hang: they stop by
name and hand back a ``Halt``; every stop that was there already (state past its bound, a flux or derived quantity
read outside its domain, a non-finite Jacobian or sensitivity, a step that cannot shrink further, a linear solve
above GMRES's line, problems at a breakpoint) hands back the same record, so that the caller deals with all of them
in one place (A / B stop, C −∞, D trial_invalid, E sample_invalid; 12.2 第 4 条).

``Halt.t`` is s_fail: the walk's last good time.  Every output the walk recorded is at or before it, and its state
there is ``y_end`` (for a state found past its bound, ``t_end`` / ``y_end`` stay where the walk saw the crossing, as
before; ``Halt.t`` is the last accepted time before it).

The stiffest pathway at the limit (12.2 第 4 条 「超步数上限时的当前时刻、步长与最刚性通路」) is not defined by the
convention (OPEN_QUESTIONS_v3 ④); it is read here as: the present cell whose Jacobian diagonal |∂f_i/∂x_i| at the
stopping point is largest (a non-finite one counts as largest; ties to the first cell), with every pathway that
writes it, each as ``file:line``.  ``READING`` says so in every report.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import guard
from .flux_compile import Compiled
from .problems import Problem

# The kinds of stop (the words the caller sorts by).
ODE_MAX_STEPS = "ODE_MAX_STEPS"                 # 2.4: accepted + rejected reached the caller's limit
STATE_OUT_OF_DOMAIN = "STATE_OUT_OF_DOMAIN"     # 2.4: a cell past its bound by more than its tolerance, rate outward
READS_OUT_OF_DOMAIN = "READS_OUT_OF_DOMAIN"     # a curve or derived quantity read outside its domain / not finite
JACOBIAN_NONFINITE = "JACOBIAN_NONFINITE"       # 第 4 节 derived: this point's J not finite, no stand-in taken
SENS_NONFINITE = "SENS_NONFINITE"               # the step's sensitivities not finite (run8 1)
STEP_TOO_SMALL = "STEP_TOO_SMALL"               # the error estimate or Newton would not settle down to the last step
LINEAR_UNSOLVED = "LINEAR_UNSOLVED"             # the LU's residual above GMRES's line (no other solver tried)
AT_BREAKPOINT = "AT_BREAKPOINT"                 # problems at the start, a change, an onset or the state at a jump

READING = ("最刚性通路的读法（约定没定义，OPEN_QUESTIONS_v3 ④）：停下那一刻雅可比对角元 |∂f_i/∂x_i| 最大的格"
           "（非有限算最大），和写它的各条通路")


@dataclass(frozen=True)
class Stiffest:
    cell: str
    place: str                      # the cell's file:line
    diagonal: float                 # ∂f_i/∂x_i at the stopping point (stored units per hour)
    writers: tuple[str, ...]        # every pathway that writes the cell: "file:line where（role，contribution/h）"


@dataclass(frozen=True)
class Halt:
    kind: str                       # one of the names above
    t: float                        # s_fail: the last good time (outputs at or before it are the walk's own)
    h: float | None                 # the step size at the stop (the one to try next; the last one tried when it shrank)
    accepted: int                   # this walk's accepted steps up to the stop
    rejected: int                   # and its rejected ones (every kind of rejection the walk counts)
    limit: int | None               # the caller's max_steps (None: no limit)
    stiffest: Stiffest | None = None   # only for ODE_MAX_STEPS


def stiffest(c: Compiled, J, ev, present: np.ndarray) -> Stiffest:
    """The present cell with the largest |J_ii| at the stopping point (``J`` that point's own, not a stand-in),
    with every flux (and small-network output) that writes it."""
    d = np.asarray(J.diagonal(), dtype=float)
    size = np.where(np.isfinite(d), np.abs(d), np.inf)
    size[~present] = -1.0
    i = int(np.argmax(size))
    writers = []
    for k in np.flatnonzero(c.k_cell == i).tolist():
        j = int(c.k_flux[k])
        place = c.flux_places[j]
        writers.append(f"{place.text()} {place.where}（{guard.ROLE_NAME[int(c.x_role[j])]}，"
                       f"{guard.fmt(ev.contribution[k])}/h）")
    if getattr(ev, "algebra", None) is not None:      # small-network outputs write cells too
        from . import algebra
        for text in algebra.pushers(c, ev.algebra, i, +1) + algebra.pushers(c, ev.algebra, i, -1):
            if text not in writers:                    # a non-finite one is listed under both signs
                writers.append(text)
    return Stiffest(c.cells[i], c.cell_places[i].text(), float(d[i]), tuple(writers))


def max_steps_problem(c: Compiled, halt: Halt) -> Problem:
    """ODE_MAX_STEPS by name, on the stiffest cell's place."""
    s = halt.stiffest
    i = c.cells.index(s.cell)
    place = c.cell_places[i]
    return Problem(place.file, place.line, s.cell,
                   f"{ODE_MAX_STEPS}：t = {halt.t:.10g} h（步长 h = {halt.h:.3g} h）：这一次前推的自适应步数到了上限 "
                   f"{halt.limit}（接受 {halt.accepted} + 拒绝 {halt.rejected}），按名停在这里（约定 2.4、12.2 第 4 条）；"
                   f"最刚性的格 {s.cell}，∂f/∂x 对角元 = {guard.fmt(s.diagonal)}/h；写它的通路："
                   f"{'；'.join(s.writers) or '没有'}。{READING}")
