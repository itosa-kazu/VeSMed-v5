"""The analytic Jacobian d(rate)/d(state) of the compiled model (DESIGN §4, second version).

Mirrors ``rhs.Rhs.evaluate`` term by term, by the chain rule:
- the twelve curves of §2.3 (one closed-form slope each, ``curve_slope``);
- a part (weight * transform(value); a part reading an absent cell is its
  constant when_absent), a factor (curve of the weighted sum; a factor whose
  parts are all absent is a constant), a product group (exact product of the
  other factors), the add_terms sum; a transfer whose ``from`` is absent is 0;
- the five roles: rate roles weight * product; target_equilibrium
  (T_eq - current) / tau_eff with its base, base_from, gates, tau gates and
  add_terms (each term weight * transform * prod(its own gates)); in physical
  space on a log-type cell (ln T_eq - u) / tau_eff; ``space: physical`` on a
  rate role (e^-u); ``rate_unit: per_year``;
- derived quantities (formula tapes swept backward, product forms) and small
  networks (layer by layer: W, activation slope, residual, gated_silu, output
  gates, the three kinds of output), carried to the cells they read;
- absent cells have zero rows (their rate is held at 0);
- the outside inputs (``input.*``, ``bg.*``, a disease instance's local inputs)
  are carried as columns too: ``inputs(t, y)`` gives d(rate)/d(input), the
  columns the state Jacobian leaves out (through derived quantities and blocks
  as well).

As in ``fdjac``, a matrix that is not finite (a state outside some curve's
domain) is replaced by the last finite one: it only steers Newton.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from scipy.special import expit

from . import curves, expr, native
from .rhs import MEMO
from .flux_compile import KIND_ADD, KIND_ADD_GATE, KIND_TAU_GATE, ROLE_CODE, Compiled

EQ = ROLE_CODE["target_equilibrium"]


# ------------------------------------------------------------------ curves ---

def curve_slopes(name: str, x: np.ndarray, p: np.ndarray) -> np.ndarray:
    """d curve(x) / dx for inputs ``x`` (n) and parameter rows ``p`` (n x WIDTH), as in ``curves.apply``."""
    x = np.asarray(x, dtype=float)
    c = [p[:, i] for i in range(curves.WIDTH)]
    with np.errstate(all="ignore"):
        if name == "linear":
            return c[1] + 0.0 * x
        if name == "softplus":
            return expit(c[1] * (x - c[0]))
        if name == "sigmoid":
            s = expit(c[1] * (x - c[0]))
            return (c[3] - c[2]) * c[1] * s * (1.0 - s)
        if name in ("hill", "inv_hill"):
            return (c[3] - c[2]) * _hill_slope(x, c[0], c[1]) * (-1.0 if name == "inv_hill" else 1.0)
        if name == "ratio_to_ref":
            return 1.0 / c[0] + 0.0 * x
        if name == "inv_ratio_to_ref":
            return -c[0] / (x + c[1]) ** 2
        if name in ("exp", "exp_log_cap"):
            return c[0] * np.exp(c[0] * (x - c[1]))
        if name == "ln":
            return 1.0 / (x + c[1])
        if name == "power":
            return c[0] / c[1] * (x / c[1]) ** (c[0] - 1.0)
        if name == "tanh":
            return 0.5 * (c[3] - c[2]) * c[1] * (1.0 - np.tanh(c[1] * (x - c[0])) ** 2)
        if name == "one_minus":
            return -1.0 + 0.0 * x
    raise ValueError(f"unknown curve {name!r}")


def _hill_slope(x: np.ndarray, K: np.ndarray, n: np.ndarray) -> np.ndarray:
    """d/dx x^n / (K^n + x^n): s(1 - s) n / x with s the logistic of n ln(x/K); at x = 0 its limit."""
    out = np.full(x.shape, np.nan)
    pos, zero = x > 0, x == 0
    s = expit(n[pos] * (np.log(x[pos]) - np.log(K[pos])))
    out[pos] = s * (1.0 - s) * n[pos] / x[pos]
    out[zero] = np.where(n[zero] > 1, 0.0, np.where(n[zero] == 1, 1.0 / K[zero], np.inf))
    return out


def curve_slope(name: str, x: float, row) -> float:
    return float(curve_slopes(name, np.array([x], dtype=float), np.array([row], dtype=float))[0])


# --------------------------------------------------------------- networks ---

def activation_value(name: str, a: np.ndarray) -> np.ndarray:
    if name == "silu":
        return a * expit(a)
    if name == "softplus":
        return np.logaddexp(0.0, a)
    if name == "tanh":
        return np.tanh(a)
    if name == "sigmoid":
        return expit(a)
    if name == "linear":
        return a
    raise ValueError(f"unknown activation {name!r}")


def activation_slope(name: str, a: np.ndarray) -> np.ndarray:
    s = expit(a)
    if name == "silu":
        return s * (1.0 + a * (1.0 - s))
    if name == "softplus":
        return s
    if name == "tanh":
        return 1.0 - np.tanh(a) ** 2
    if name == "sigmoid":
        return s * (1.0 - s)
    if name == "linear":
        return np.ones_like(a)
    raise ValueError(f"no slope for activation {name!r}")


def network_jacobian(block, z: np.ndarray) -> np.ndarray:
    """d(last layer) / d(input vector), shape (n_out, n_in)."""
    h = np.asarray(z, dtype=float)
    J = np.eye(len(h))
    with np.errstate(all="ignore"):
        for layer in block.layers:
            a = layer.weights @ h + layer.bias
            if layer.activation == "gated_silu":
                g = layer.gate_weights @ h + layer.gate_bias
                sa, sg = a * expit(a), expit(g)
                local = (activation_slope("silu", a) * sg)[:, None] * layer.weights \
                    + (sa * sg * (1.0 - sg))[:, None] * layer.gate_weights
                f = sa * sg
            else:
                local = activation_slope(layer.activation, a)[:, None] * layer.weights
                f = activation_value(layer.activation, a)
            if layer.residual:
                local = local + np.eye(len(h))
                f = h + f
            J = local @ J
            h = f
    return J


# ---------------------------------------------------------------- assembly ---

class AnalyticJacobian:
    def __init__(self, c: Compiled, rhs):
        self.c, self.rhs, self.n = c, rhs, c.n
        self.rows, self.cols = c.jac_rows, c.jac_cols
        self.last_finite: sp.csc_matrix | None = None
        self.stale = 0
        self.memo: dict = {}             # entries by the right-hand side's exact inputs (rhs.state_key)
        self.first_derived = c.n + len(c.inputs)
        self.native = native.attach(c)   # native.py: machine code when VESMED_V8_NATIVE=1, else None (Python)
        self.width = self.first_derived          # columns carried: cells, then the outside inputs
        self._groups()
        self._pairs()
        # entries of each curve (parts: curve ids >= 0; factors: every id, as the loop over np.unique read them)
        self.part_groups = [(int(k), np.flatnonzero(c.p_curve == k)) for k in np.unique(c.p_curve).tolist() if k >= 0]
        self.factor_groups = [(int(k), np.flatnonzero(c.f_curve == k)) for k in np.unique(c.f_curve).tolist()]
        if c.algebra is not None:
            from .algebra import dependencies
            self.derived_cols, self.block_cols = dependencies(c, inputs=True)

    def _groups(self) -> None:
        """Position of every product factor inside its group, for exact products of the other factors."""
        c = self.c
        prod = np.flatnonzero(c.f_kind != KIND_ADD)
        order = prod[np.argsort(c.f_group[prod], kind="stable")]
        g = c.f_group[order]
        first = np.r_[True, g[1:] != g[:-1]] if len(order) else np.zeros(0, bool)
        start = np.maximum.accumulate(np.where(first, np.arange(len(order)), 0)) if len(order) else order
        pos = np.arange(len(order)) - start
        last = np.r_[g[1:] != g[:-1], True] if len(order) else np.zeros(0, bool)
        self.order = order
        self.at_pos = [np.flatnonzero(pos == k) for k in range(int(pos.max()) + 1 if len(pos) else 0)]
        self.not_last = [ix[~last[ix]] for ix in self.at_pos]

    def _pairs(self) -> None:
        """(contribution, part) pairs of the same flux, so each part's slope reaches every cell its flux writes."""
        c = self.c
        part_flux = c.f_flux[c.p_factor]
        by_flux: dict[int, list[int]] = {}
        for k, j in enumerate(part_flux.tolist()):
            by_flux.setdefault(j, []).append(k)
        pk, pp = [], []
        for kk, j in enumerate(c.k_flux.tolist()):
            for k in by_flux.get(j, ()):
                pk.append(kk)
                pp.append(k)
        self.pair_contrib = np.array(pk, dtype=np.int64)
        self.pair_part = np.array(pp, dtype=np.int64)
        self.eq_contrib = np.flatnonzero(c.x_role[c.k_flux] == EQ)
        # each add-term gate's term: the add term whose own product group the gate belongs to
        term_of_group = np.full(c.n_products, -1, dtype=np.int64)
        terms = np.flatnonzero((c.f_kind == KIND_ADD) & (c.f_add_gates >= 0))
        term_of_group[c.f_add_gates[terms]] = terms
        self.add_gate_term = np.where(c.f_kind == KIND_ADD_GATE, term_of_group[np.maximum(c.f_group, 0)], -1) \
            if c.n_products else np.full(len(c.f_kind), -1, dtype=np.int64)
        self.eq_ln = (c.x_role == EQ) & c.x_physical & np.isin(c.scale[np.maximum(c.x_target, 0)], (1, 2))

    def others(self, factor: np.ndarray) -> np.ndarray:
        """For every product factor: the product of the other factors of its group (exact, zeros allowed)."""
        vals = factor[self.order]
        pre, suf = np.ones(len(vals)), np.ones(len(vals))
        for ix in self.at_pos[1:]:
            pre[ix] = pre[ix - 1] * vals[ix - 1]
        for ix in reversed(self.not_last):
            suf[ix] = suf[ix + 1] * vals[ix + 1]
        out = np.zeros(len(factor))
        out[self.order] = pre * suf
        return out

    def entries(self, t: float, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(rows, columns, values) of d(rate)/d(cell) (columns < n) and d(rate)/d(input) (columns n + j for input
        j), present rows only; repeated (row, column) pairs add up.  The same point asked again (the state
        Jacobian, ∂f/∂t and ∂f/∂p all read the step's points) is given from ``memo``: copies, bit for bit."""
        key = self.rhs.state_key(t, y)
        got = self.memo.get(key)
        if got is None:
            got = self.compute_entries(t, y)
            if len(self.memo) >= MEMO:
                self.memo.pop(next(iter(self.memo)))
            self.memo[key] = got
        return tuple(a.copy() for a in got)

    def compute_entries(self, t: float, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        got = None if self.native is None else self.native.entries(self, t, y)   # native.py; None: Python
        if got is not None:
            return got
        ev = self.rhs.evaluate(t, y)
        rows, cols, vals = self.flux_entries(ev, y)
        if self.c.algebra is not None:
            G, dh = self.derived_rows(ev)
            rows, cols, vals = self.through_derived(G, rows, cols, vals)
            r2, c2, v2 = self.block_entries(ev, y, G, dh)
            rows, cols, vals = np.r_[rows, r2], np.r_[cols, c2], np.r_[vals, v2]
        keep = self.rhs.present[rows] & (cols < self.width)
        return rows[keep], cols[keep], vals[keep]

    def inputs(self, t: float, y: np.ndarray) -> sp.csc_matrix:
        """d(rate of every cell) / d(input j) as an (n x len(c.inputs)) matrix, column j = ``c.inputs[j]``.
        Not replaced when not finite (unlike the state Jacobian it enters the sensitivities themselves)."""
        rows, cols, vals = self.entries(t, y)
        sel = cols >= self.n
        out = sp.csc_matrix((vals[sel], (rows[sel], cols[sel] - self.n)), shape=(self.n, len(self.c.inputs)))
        out.sum_duplicates()
        return out

    def __call__(self, t: float, y: np.ndarray) -> sp.csc_matrix:
        rows, cols, vals = self.entries(t, y)
        keep = cols < self.n
        rows, cols, vals = rows[keep], cols[keep], vals[keep]
        rows, cols, vals = np.r_[rows, self.rows], np.r_[cols, self.cols], np.r_[vals, np.zeros(len(self.rows))]
        J = sp.csc_matrix((vals, (rows, cols)), shape=(self.n, self.n))
        J.sort_indices()
        if np.all(np.isfinite(J.data)):
            self.last_finite = J
            return J
        if self.last_finite is not None:
            self.stale += 1
            return self.last_finite
        return J

    # ------------------------------------------------------------ fluxes ---
    def flux_entries(self, ev, y: np.ndarray):
        c = self.c
        with np.errstate(all="ignore"):
            dpv = np.ones(len(c.p_curve))
            for cid, idx in self.part_groups:
                dpv[idx] = curve_slopes(curves.NAMES[cid], ev.part_in[idx], c.p_params[idx])
            dfac = np.zeros(len(c.f_curve))
            for cid, idx in self.factor_groups:
                dfac[idx] = curve_slopes(curves.NAMES[cid], ev.factor_in[idx], c.f_params[idx])
            dfac[ev.factor_absent] = 0.0
            others = self.others(ev.factor)
            j = c.f_flux
            eq = c.x_role[j] == EQ
            tau, rate = ev.tau[j], c.x_rate[j]
            kind = c.f_kind
            # d(relax-to) / d(T_eq): 1, or 1 / T_eq where the stored value relaxes to ln(T_eq) (§2.1.4)
            dT_x = np.where(self.eq_ln, 1.0 / ev.target, 1.0)
            dT = dT_x[j]
            own = c.f_add_gates
            own_product = np.where(own >= 0, ev.product[np.maximum(own, 0)] if c.n_products else 1.0, 1.0)
            term = np.maximum(self.add_gate_term, 0)
            # d(flux) / d(factor): rate roles weight * others; target_equilibrium through T_eq or tau_eff,
            # with flux = rate * (relax-to - current) / tau_eff, so d flux / d tau_eff = -flux / tau_eff;
            # an add term enters T_eq as weight * term * prod(its gates).
            d_flux = np.where(
                ~eq, c.x_weight[j] * others * rate,
                np.where(kind == KIND_ADD, rate / tau * c.f_weight * own_product * dT,
                np.where(kind == KIND_ADD_GATE, rate / tau * c.f_weight[term] * ev.factor[term] * others * dT,
                np.where(kind == KIND_TAU_GATE, -ev.flux[j] / tau * c.x_tau_base[j] * others,
                         rate / tau * ev.base[j] * others * dT))))
            d_flux = np.where(ev.flux_off[j], 0.0, d_flux)
            g_part = np.where(ev.part_absent, 0.0, d_flux[c.p_factor] * dfac[c.p_factor] * c.p_weight * dpv)
            conv = np.where(c.k_convert, np.exp(-y[c.k_cell]), 1.0)
            kk, k = self.pair_contrib, self.pair_part
            rows = [c.k_cell[kk]]
            cols = [c.p_slot[k]]
            vals = [c.k_coef[kk] * conv[kk] * g_part[k]]
            # target_equilibrium: base_from and the current value of the target
            e = self.eq_contrib
            je = c.k_flux[e]
            rows.append(c.k_cell[e])
            cols.append(c.x_target[je])
            vals.append(c.k_coef[e] * conv[e] * (-c.x_rate[je] / ev.tau[je]))
            has_base = e[c.x_base_slot[je] >= 0]
            jb = c.k_flux[has_base]
            rows.append(c.k_cell[has_base])
            cols.append(c.x_base_slot[jb])
            vals.append(c.k_coef[has_base] * conv[has_base] * c.x_rate[jb] * ev.product[c.x_main[jb]] / ev.tau[jb]
                        * dT_x[jb])
            # space: physical on a log-type cell: d(e^-u * f)/du = -contribution
            kc = np.flatnonzero(c.k_convert)
            rows.append(c.k_cell[kc])
            cols.append(c.k_cell[kc])
            vals.append(-ev.contribution[kc])
        return np.concatenate(rows), np.concatenate(cols), np.concatenate(vals)

    # ----------------------------------------------------- derived, blocks ---
    def derived_rows(self, ev) -> tuple[dict[int, np.ndarray], dict[int, np.ndarray]]:
        """(d(derived value) / d(cells, inputs) per derived slot, d(last layer) / d(cells, inputs) per block node),
        dense over the cells and then the outside inputs."""
        p, alg, n = self.c.algebra, ev.algebra, self.width
        G: dict[int, np.ndarray] = {}
        dhs: dict[int, np.ndarray] = {}

        def row_of(slot: int) -> np.ndarray | None:
            if slot < n:
                r = np.zeros(n)
                r[slot] = 1.0
                return r
            return G.get(slot)

        def add(acc: np.ndarray, slot: int, scale: float) -> None:
            r = row_of(slot)
            if r is not None and scale != 0.0:
                acc += scale * r

        for what, i in alg.plan:          # the plan of the evaluator that gave these values (its runs, its registers)
            if what == "run":
                R, skip = alg.runs[id(i)]
                i.rows(R, skip, curve_slopes, n, G)
                continue
            node = p.nodes[i]
            if node.kind == "expr":
                acc = np.zeros(n)
                if not alg.absent[node.slot]:
                    slots = dict(node.loads)
                    for name, d in expr.gradient(node.tape, alg.regs[i], curve_slope).items():
                        add(acc, slots[name], d)
                G[node.slot] = acc
            elif node.kind == "product":
                acc = np.zeros(n)
                if not alg.absent[node.slot]:
                    vals = [alg.factor_val[(i, k)] for k in range(len(node.factors))]
                    for k, f in enumerate(node.factors):
                        other = float(np.prod([v for m, v in enumerate(vals) if m != k]))
                        self.factor_row(f, alg, (i, k), other, acc, add)
                G[node.slot] = acc
            else:
                dz = np.zeros((len(node.factors), n))
                for k, f in enumerate(node.factors):
                    self.factor_row(f, alg, (i, k), 1.0, dz[k], add)
                dh = network_jacobian(node.block, alg.z[i]) @ dz
                for k, slot, gates in node.derived_out:
                    G[slot] = self.output_row(i, k, gates, (i, "out", k), dh[k], alg, add) \
                        if not alg.absent[slot] else np.zeros(n)
                dhs[i] = dh
        return G, dhs

    def factor_row(self, f, alg, key, scale: float, acc: np.ndarray, add) -> None:
        """acc += scale * d(factor)/d(cells); a gate that took its absent value is constant."""
        if key in alg.absent_keys:
            return
        total = alg.factor_in[key]
        outer = 1.0 if f.curve is None else curve_slope(f.curve, total, f.params)
        for slot, w, cname, params, _ in f.parts:
            if alg.absent[slot]:   # an absent part contributes its constant when_absent
                continue
            inner = 1.0
            if cname is not None:
                inner = curve_slope(cname, float(alg.v[slot]), params)
            add(acc, slot, scale * outer * w * inner)

    def output_row(self, i, k, gates, key, dh_k: np.ndarray, alg, add) -> np.ndarray:
        """d(output k) / d(cells): gates * dh + h * d(gates)."""
        h = float(alg.h[i][k])
        vals = [alg.factor_val[key + (m,)] for m in range(len(gates))]
        acc = float(np.prod(vals)) * dh_k
        for m, f in enumerate(gates):
            other = float(np.prod([v for q, v in enumerate(vals) if q != m]))
            self.factor_row(f, alg, key + (m,), h * other, acc, add)
        return acc

    def through_derived(self, G, rows, cols, vals):
        """Entries whose column is a derived slot, carried to the cells that derived quantity reads."""
        hit = cols >= self.first_derived
        out_r, out_c, out_v = [rows[~hit]], [cols[~hit]], [vals[~hit]]
        for slot in np.unique(cols[hit]).tolist():
            sel = np.flatnonzero(cols == slot)
            dep = self.derived_cols[slot]
            if len(dep) == 0:
                continue
            g = G[slot][dep]
            out_r.append(np.repeat(rows[sel], len(dep)))
            out_c.append(np.tile(dep, len(sel)))
            out_v.append(np.repeat(vals[sel], len(dep)) * np.tile(g, len(sel)))
        return np.concatenate(out_r), np.concatenate(out_c), np.concatenate(out_v)

    def block_entries(self, ev, y: np.ndarray, G, dh):
        """Rows of the cells that block outputs write (rate_per_h, target_equilibrium)."""
        p, alg, n = self.c.algebra, ev.algebra, self.width

        def add(acc: np.ndarray, slot: int, scale: float) -> None:
            if slot < n:
                acc[slot] += scale
            elif slot >= self.first_derived and scale != 0.0:
                acc += scale * G[slot]

        rows, cols, vals = [], [], []
        for j, o in enumerate(p.cell_outs):
            do = self.output_row(o.node, o.unit, o.gates, ("out", j), dh[o.node][o.unit], alg, add)
            out, u = alg.out_value[j], y[o.cell]
            with np.errstate(all="ignore"):
                if o.equilibrium:
                    scale = o.rate / o.tau / (out if o.log_physical else 1.0)
                    d_self = -o.rate / o.tau
                else:
                    conv = np.exp(-u) if o.log_physical else 1.0
                    scale = o.rate * conv
                    d_self = -alg.out_rate[j] if o.log_physical else 0.0
            dep = self.block_cols[j]
            rows += [np.full(len(dep), o.cell), np.array([o.cell])]
            cols += [dep, np.array([o.cell])]
            vals += [scale * do[dep], np.array([d_self])]
        if not rows:
            return np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0)
        return np.concatenate(rows).astype(np.int64), np.concatenate(cols).astype(np.int64), np.concatenate(vals)
