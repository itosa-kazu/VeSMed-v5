"""Physical and domain checks on an accepted state: detect, name, never repair (写法约定 定稿 0 节第 2 条, §1.2, §2.3, §2.4).

What is checked (each one names the cell or the flux by ``file:line``):
- a cell value that is not a finite number;
- a ``linear`` cell of a non-negative category below 0, of a 0-to-1 category
  outside [0, 1] (log / log_capacity / signed are unbounded in storage, §1.1);
- a curve input outside the curve's stated domain (§2.3: hill / inv_hill x >= 0,
  ln and inv_ratio_to_ref x + offset > 0, power x >= 0);
- tau_eff not > 0 and, in physical space on a log-type cell, T_eq not > 0
  (§2.1.4); a production / clearance whose value turned negative
  (direction reversed, §2.4); a flux value that is not finite;
- a base_from reading an absent cell (§1.3: the program stops and reports);
  a transfer with a negative flux into an absent ``to`` (§1.3: a transfer
  whose ``from`` is absent moves nothing; a negative transfer flux into an
  absent ``to`` stops the program and is reported).

Only fluxes that write at least one present cell are checked.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from . import algebra, curves, native
from .flux_compile import ROLE_CODE, Compiled
from .problems import Problem
from .rhs import Eval

ROLE_NAME = {code: name for name, code in ROLE_CODE.items()}
DOMAIN_TEXT = {1: "不为负", 2: "0 到 1"}
CHECKED_CURVES = tuple(curves.CURVE_ID[name] for name in curves.DOMAIN_WORDS)


def fmt(v: float) -> str:
    return f"{v:.6g}"


def slot_name(c: Compiled, slot: int) -> str:
    if slot >= c.n + len(c.inputs):   # batch 3: a derived quantity
        return c.derived[slot - c.n - len(c.inputs)]
    return c.cells[slot] if slot < c.n else c.inputs[slot - c.n]


def pushers(c: Compiled, ev: Eval, cell: int, sign: int) -> str:
    """Contributions to ``cell`` with the given sign (or not finite), largest first, as text."""
    ks = np.flatnonzero(c.k_cell == cell)
    vals = ev.contribution[ks]
    pick = ks[(np.sign(vals) == sign) | ~np.isfinite(vals)]
    order = sorted(pick.tolist(), key=lambda k: (-abs(ev.contribution[k]) if np.isfinite(ev.contribution[k])
                                                 else -np.inf, k))
    if getattr(ev, "algebra", None) is not None:   # batch 3: small-network outputs push cells too
        extra = algebra.pushers(c, ev.algebra, cell, sign)
        if extra:
            head = pushers(c, replace(ev, algebra=None), cell, sign) if order else ""   # the fluxes, as below
            return "；".join(([head] if head else []) + extra)
    if not order:
        return "没有"
    return "；".join(f"{c.flux_places[c.k_flux[k]].text()} {c.flux_places[c.k_flux[k]].where}"
                    f"（{ROLE_NAME[int(c.x_role[c.k_flux[k]])]}，{fmt(ev.contribution[k])}/h）" for k in order)


def cell_problem(c: Compiled, ev: Eval, i: int, message: str, sign: int) -> Problem:
    place = c.cell_places[i]
    return Problem(place.file, place.line, c.cells[i],
                   f"t = {ev.t:.10g} h: {message}；往那边推它的通路：{pushers(c, ev, i, sign)}")


def flux_problem(c: Compiled, ev: Eval, j: int, message: str) -> Problem:
    place = c.flux_places[j]
    return Problem(place.file, place.line, place.where, f"t = {ev.t:.10g} h: {message}")


def check(c: Compiled, ev: Eval, y: np.ndarray, present: np.ndarray) -> list[Problem]:
    g = native.guard(c)            # native.py: machine-code pre-check (switch on); quiet = nothing below can fire
    if g is not None and g.quiet(ev, y, present):
        return []
    out: list[Problem] = []
    out += check_cells(c, ev, y, present)
    active = np.bincount(c.k_flux, present[c.k_cell], minlength=len(c.x_role)) > 0
    out += check_curves(c, ev, active)
    out += check_fluxes(c, ev, active, present)
    if getattr(ev, "algebra", None) is not None:   # batch 3: derived quantities and small networks
        out += algebra.problems_at(c, ev.algebra, ev.t, present)
    return out


def check_cells(c: Compiled, ev: Eval, y: np.ndarray, present: np.ndarray) -> list[Problem]:
    out = []
    linear = c.scale == 0
    for i in np.flatnonzero(present & ~np.isfinite(y)).tolist():
        out.append(cell_problem(c, ev, i, f"{c.cells[i]} 成了 {float(y[i])!r}，不是有限数", 0))
    for i in np.flatnonzero(present & linear & (c.domain >= 1) & (y < 0)).tolist():
        out.append(cell_problem(c, ev, i, f"{c.cells[i]} = {fmt(y[i])}，出了{DOMAIN_TEXT[int(c.domain[i])]}的范围", -1))
    for i in np.flatnonzero(present & linear & (c.domain == 2) & (y > 1)).tolist():
        out.append(cell_problem(c, ev, i, f"{c.cells[i]} = {fmt(y[i])}，出了 0 到 1 的范围", +1))
    return out


def check_curves(c: Compiled, ev: Eval, active: np.ndarray) -> list[Problem]:
    out = []
    live = ~ev.factor_absent & active[c.f_flux]
    live_part = ~ev.part_absent & live[c.p_factor]
    for cid in CHECKED_CURVES:
        name = curves.NAMES[cid]
        idx = np.flatnonzero((c.p_curve == cid) & live_part)
        bad = idx[curves.domain_bad(name, ev.part_in[idx], c.p_params[idx])]
        for k in bad.tolist():
            out.append(flux_problem(c, ev, int(c.f_flux[c.p_factor[k]]),
                                    f"{curves.DOMAIN_WORDS[name]}，读到 {fmt(ev.part_in[k])}（来自 {slot_name(c, c.p_slot[k])}）"))
        idx = np.flatnonzero((c.f_curve == cid) & live)
        bad = idx[curves.domain_bad(name, ev.factor_in[idx], c.f_params[idx])]
        for k in bad.tolist():
            sources = "、".join(slot_name(c, slot) for slot in c.p_slot[c.p_factor == k].tolist())
            out.append(flux_problem(c, ev, int(c.f_flux[k]),
                                    f"{curves.DOMAIN_WORDS[name]}，读到 {fmt(ev.factor_in[k])}（来自 {sources}）"))
    return out


def domain_cells(c: Compiled, ev: Eval, active: np.ndarray) -> list[int]:
    """The cells (not inputs or derived quantities) some live curve reads outside its domain."""
    live = ~ev.factor_absent & active[c.f_flux]
    live_part = ~ev.part_absent & live[c.p_factor]
    slots: set[int] = set()
    for cid in CHECKED_CURVES:
        name = curves.NAMES[cid]
        idx = np.flatnonzero((c.p_curve == cid) & live_part)
        slots.update(c.p_slot[idx[curves.domain_bad(name, ev.part_in[idx], c.p_params[idx])]].tolist())
        idx = np.flatnonzero((c.f_curve == cid) & live)
        for k in idx[curves.domain_bad(name, ev.factor_in[idx], c.f_params[idx])].tolist():
            slots.update(c.p_slot[c.p_factor == k].tolist())
    return sorted(s for s in slots if s < c.n)


def trial_reads(c: Compiled, ev: Eval, present: np.ndarray) -> list[Problem]:
    """At a solver's trial point: every flux whose curve reads outside its domain or whose value is not finite."""
    active = np.bincount(c.k_flux, present[c.k_cell], minlength=len(c.x_role)) > 0
    out = check_curves(c, ev, active)
    for j in np.flatnonzero(active & ~np.isfinite(ev.flux)).tolist():
        out.append(flux_problem(c, ev, j, f"通量成了 {float(ev.flux[j])!r}，不是有限数"))
    if getattr(ev, "algebra", None) is not None:
        out += algebra.problems_at(c, ev.algebra, ev.t, present)
    return out


def check_fluxes(c: Compiled, ev: Eval, active: np.ndarray, present: np.ndarray) -> list[Problem]:
    out = []
    eq, transfer = ROLE_CODE["target_equilibrium"], ROLE_CODE["transfer"]
    one_way = np.isin(c.x_role, (ROLE_CODE["production"], ROLE_CODE["clearance"]))
    absent = ~present & c.absent_log
    # the fluxes where any check below can fire, found over all fluxes at once; the checks themselves run only on
    # those (the same checks in the same order, so the same problems)
    with np.errstate(invalid="ignore"):
        f_all, is_eq = ev.flux, c.x_role == eq
        maybe = ~np.isfinite(f_all) | (f_all < 0) | (is_eq & ~(ev.tau > 0)) | (is_eq & ~(ev.target > 0))
        base = c.x_base_slot
        maybe |= is_eq & (base >= 0) & (base < c.n) & absent[np.clip(base, 0, c.n - 1)]
    for j in np.flatnonzero(active & maybe).tolist():
        role = int(c.x_role[j])
        f = ev.flux[j]
        if role == eq and not ev.tau[j] > 0:
            out.append(flux_problem(c, ev, j, f"tau_eff = {fmt(ev.tau[j])}，要 > 0（约定 2.1 第 4 条）"))
        if role == eq and c.x_physical[j] and c.scale[c.x_target[j]] in (1, 2) and not ev.target[j] > 0:
            out.append(flux_problem(c, ev, j, f"space: physical 的平衡值 T_eq = {fmt(ev.target[j])}，"
                                              f"要 > 0 才能取 ln（约定 2.1 第 4 条）"))
        if role == eq and c.x_base_slot[j] >= 0 and c.x_base_slot[j] < c.n and absent[c.x_base_slot[j]]:
            out.append(flux_problem(c, ev, j, f"base_from 读的 {c.cells[c.x_base_slot[j]]} 现在不在（absent）："
                                              f"约定 1.3 说 base_from 不得指向 absent 的 log 格，程序停下"))
        if not np.isfinite(f):
            out.append(flux_problem(c, ev, j, f"通量成了 {float(f)!r}，不是有限数"))
        elif one_way[j] and f < 0:
            out.append(flux_problem(c, ev, j, f"{ROLE_NAME[role]} 的值 = {fmt(f)}/h 为负，方向反转了（约定 2.4）"))
        if role == transfer and f < 0 and absent[c.x_to[j]]:
            out.append(flux_problem(c, ev, j, f"transfer 的通量为负（{fmt(f)}/h），要从不在（absent）的 "
                                              f"{c.cells[c.x_to[j]]} 往回搬：约定 1.3 说负的 transfer 通量流向 absent 的 "
                                              f"to 端时程序停下报错"))
    return out
