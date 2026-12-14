"""The right-hand side: every cell's rate of change from the compiled fluxes (写法约定 定稿 §1.1, §1.3, §2).

Reads are the stored values (ln C for ``log``, η for ``log_capacity``, the value
itself otherwise, §1.1).  Per flux:

- production / signed_rate: ``+ weight * kernel * prod(gates)``; clearance: the
  same with a minus; transfer: ``- f`` on ``from`` and ``+ stoichiometry * f`` on
  ``to`` (§2.1);
- target_equilibrium: ``(T_eq - current) / tau_eff`` with
  ``T_eq = (base | value(base_from)) * prod(gates) + sum(add_terms)``, each add
  term ``weight * transform(value) * prod(its gates)``, and
  ``tau_eff = tau_base * prod(tau gates)`` (§2.1.4);
- ``space: physical`` on a ``log`` / ``log_capacity`` cell: the written rate is
  dC/dt and becomes du/dt = e^-u dC/dt (答问 5); a target_equilibrium there
  relaxes the stored value to ln(T_eq): du/dt = (ln T_eq - u) / tau_eff, which
  needs T_eq > 0 (§2.1.4; ``guard`` names it otherwise);
- ``rate_unit: per_year``: divided by 8766 hours (约定 0.4).

An absent cell (§1.3) is not integrated (its rate is 0).  In a weighted sum
(``sources`` / ``vars``) a summand reading it contributes its own ``when_absent``
(0.0 when not written) and the other summands count as usual; only when every
summand of a kernel, gate or add term is absent does the whole factor take its
absent value: 0 for a kernel or add term, a gate's ``when_absent`` (default 0.0,
inv_hill 1.0).  A transfer whose ``from`` is absent moves nothing (§1.3).
Nothing is clipped: out-of-domain inputs give what the formula gives, and
``guard`` reports them by name.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace

import numpy as np

from . import algebra, curves, native
from .flux_compile import KIND_ADD, ROLE_CODE, Compiled

EQ = ROLE_CODE["target_equilibrium"]


@dataclass
class Inputs:
    """Values of the outside inputs: value(t) = value + slope * (t - since)."""
    value: np.ndarray
    slope: np.ndarray
    since: float

    def at(self, t: float) -> np.ndarray:
        return self.value + self.slope * (t - self.since)


@dataclass
class Eval:
    """Every intermediate of one evaluation (guard reads them to name what went wrong)."""
    t: float
    part_in: np.ndarray        # value each part's transform reads
    factor_in: np.ndarray      # weighted sum each factor's curve reads
    part_absent: np.ndarray    # bool: the part reads an absent value (it contributes its when_absent)
    factor_absent: np.ndarray  # bool: every part of the factor reads an absent value (the factor takes its absent value)
    factor: np.ndarray         # factor value (after the absent rule)
    product: np.ndarray        # product groups
    tau: np.ndarray            # per flux (nan unless target_equilibrium)
    base: np.ndarray           # per flux base value (nan unless target_equilibrium)
    target: np.ndarray         # per flux T_eq as written (physical value in physical space; nan unless eq)
    flux: np.ndarray           # per flux, before sign and conversion, per hour
    flux_off: np.ndarray       # bool per flux: a transfer whose from is absent (its flux is 0, §1.3)
    contribution: np.ndarray   # per contribution, in stored units per hour
    dy: np.ndarray
    algebra: object = None     # batch 3: algebra.AlgEval (derived values, block outputs) when the model has them


MEMO = 4   # evaluations kept per right-hand side (a step reads at most three points; not a model number)


class Rhs:
    def __init__(self, c: Compiled):
        self.c = c
        self.n = c.n
        self.part_groups = _by_curve(c.p_curve)
        self.factor_groups = _by_curve(c.f_curve)
        prod = np.flatnonzero(c.f_kind != KIND_ADD)
        order = prod[np.argsort(c.f_group[prod], kind="stable")]
        self.prod_order = order
        groups = c.f_group[order]
        self.prod_starts = np.flatnonzero(np.r_[True, groups[1:] != groups[:-1]]) if len(order) else order
        self.prod_owner = groups[self.prod_starts] if len(order) else order
        self.add = np.flatnonzero(c.f_kind == KIND_ADD)
        self.parts_per_factor = np.bincount(c.p_factor, minlength=len(c.f_curve))
        self.transfer = np.flatnonzero(c.x_role == ROLE_CODE["transfer"])
        self.eq = np.flatnonzero(c.x_role == EQ)
        self.rate = np.flatnonzero(c.x_role != EQ)
        self.eq_convert = c.x_physical[self.eq] & np.isin(c.scale[c.x_target[self.eq]], (1, 2))
        self.present = np.ones(self.n, dtype=bool)
        self.inputs = Inputs(np.zeros(len(c.inputs)), np.zeros(len(c.inputs)), 0.0)
        self.calls = 0
        self.memo: dict = {}            # the last few evaluations by their exact inputs (state_key); same values, not recomputed
        self.algebra = None if getattr(c, "algebra", None) is None else algebra.Evaluator(c)   # batch 3
        self.native = native.attach(c)   # native.py: machine code when VESMED_V8_NATIVE=1, else None (Python)

    def __call__(self, t: float, y: np.ndarray) -> np.ndarray:
        self.calls += 1
        return self.evaluate(t, y).dy

    def state_key(self, t: float, y: np.ndarray) -> tuple:
        """Everything ``evaluate`` reads besides the compiled model, byte for byte: t, y, the inputs, present."""
        return (float(t), np.asarray(y, dtype=float).tobytes(), self.inputs.value.tobytes(),
                self.inputs.slope.tobytes(), float(self.inputs.since), self.present.tobytes())

    def evaluate(self, t: float, y: np.ndarray) -> Eval:
        """``compute`` at (t, y) with the current inputs and present cells; the same point asked again (the step's
        end is read by the step, the guard, the event search and the next Jacobian) is given from ``memo``: a copy
        of the arrays, bit for bit what ``compute`` gives."""
        ev = self.view(t, y)
        return replace(ev, **{f.name: getattr(ev, f.name).copy() for f in fields(ev)
                              if isinstance(getattr(ev, f.name), np.ndarray)})

    def view(self, t: float, y: np.ndarray) -> Eval:
        """``evaluate`` without the copies: the memo's own Eval, for callers that only read it (the walk's rates,
        the guard, the feeds); nothing may write into it."""
        key = self.state_key(t, y)
        ev = self.memo.get(key)
        if ev is None:
            ev = self.compute(t, y) if self.native is None else self.native.compute(self, t, y)   # native.py
            if len(self.memo) >= MEMO:
                self.memo.pop(next(iter(self.memo)))
            self.memo[key] = ev
        return ev

    def compute(self, t: float, y: np.ndarray) -> Eval:
        c = self.c
        with np.errstate(all="ignore"):
            v = np.concatenate([y, self.inputs.at(t)])
            absent_slot = np.concatenate([~self.present, np.zeros(len(c.inputs), dtype=bool)])
            alg = None
            if self.algebra is not None:   # batch 3: derived quantities fill the slots after the inputs
                alg = self.algebra.evaluate(v, absent_slot)
                v, absent_slot = alg.v, alg.absent
            part_in = v[c.p_slot]
            pv = part_in.copy()
            for cid, idx in self.part_groups:
                pv[idx] = curves.apply(curves.NAMES[cid], part_in[idx], c.p_params[idx])
            nf = len(c.f_curve)
            part_absent = absent_slot[c.p_slot]
            factor_in = np.bincount(c.p_factor, np.where(part_absent, c.p_absent, c.p_weight * pv), minlength=nf)
            factor_absent = np.bincount(c.p_factor, part_absent, minlength=nf) == self.parts_per_factor
            factor_absent &= self.parts_per_factor > 0
            raw = np.empty(nf)
            for cid, idx in self.factor_groups:
                raw[idx] = curves.apply(curves.NAMES[cid], factor_in[idx], c.f_params[idx])
            factor = np.where(factor_absent, c.f_absent_value, raw)
            product = np.ones(c.n_products)
            if len(self.prod_order):
                product[self.prod_owner] = np.multiply.reduceat(factor[self.prod_order], self.prod_starts)
            own = c.f_add_gates[self.add]
            add_gate = np.where(own >= 0, product[np.maximum(own, 0)] if c.n_products else 1.0, 1.0)
            sums = np.bincount(c.f_group[self.add], c.f_weight[self.add] * factor[self.add] * add_gate,
                               minlength=c.n_sums)
            nx = len(c.x_role)
            flux = np.full(nx, np.nan)
            tau = np.full(nx, np.nan)
            base = np.full(nx, np.nan)
            target = np.full(nx, np.nan)
            r = self.rate
            flux_off = np.zeros(nx, dtype=bool)
            flux_off[self.transfer] = absent_slot[c.x_from[self.transfer]]
            flux[r] = np.where(flux_off[r], 0.0, c.x_weight[r] * product[c.x_main[r]])
            e = self.eq
            if len(e):
                base_e = np.where(c.x_base_slot[e] >= 0, v[np.maximum(c.x_base_slot[e], 0)], c.x_base[e])
                add_e = np.where(c.x_add[e] >= 0, sums[np.maximum(c.x_add[e], 0)] if c.n_sums else 0.0, 0.0)
                target_eq = base_e * product[c.x_main[e]] + add_e
                tau_e = c.x_tau_base[e] * np.where(c.x_tau[e] >= 0, product[np.maximum(c.x_tau[e], 0)], 1.0)
                u = y[c.x_target[e]]
                relax_to = np.where(self.eq_convert, np.log(target_eq), target_eq)
                flux[e] = (relax_to - u) / tau_e
                tau[e], base[e], target[e] = tau_e, base_e, target_eq
            flux = flux * c.x_rate
            convert = np.where(c.k_convert, np.exp(-y[c.k_cell]), 1.0)
            contribution = c.k_coef * flux[c.k_flux] * convert
            dy = np.bincount(c.k_cell, contribution, minlength=self.n)
            if alg is not None:   # batch 3: small-network outputs that write cells
                dy = dy + self.algebra.rates(y, alg)
            dy[~self.present] = 0.0
        return Eval(t=t, part_in=part_in, factor_in=factor_in, part_absent=part_absent, factor_absent=factor_absent,
                    factor=factor, product=product, tau=tau, base=base, target=target, flux=flux, flux_off=flux_off,
                    contribution=contribution, dy=dy, algebra=alg)


def _by_curve(ids: np.ndarray) -> list[tuple[int, np.ndarray]]:
    """Index arrays of the entries of each curve, in curve-id order (-1 = no curve, left out)."""
    return [(int(cid), np.flatnonzero(ids == cid)) for cid in np.unique(ids) if cid >= 0]
