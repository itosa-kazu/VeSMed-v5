"""The switch and the generator for the machine-code right-hand side and Jacobian (``native_kernel.py``).

Switch: environment variable ``VESMED_V8_NATIVE=1`` (read once at import; worker processes inherit it).  Off by
default, and then nothing here runs and numba is not imported: ``Rhs`` and ``AnalyticJacobian`` evaluate in
Python exactly as before.

On: ``attach(c)`` translates one compiled model (``flux_compile.Compiled`` with its ``algebra.Program``) into
flat tables, once per Compiled object in a process: every part, factor, product group, flux, contribution,
formula tape step (op, registers, constant, curve and its parameter row), derived ``product`` factor,
small-network layer and output gate, in the order the Python evaluation runs them, plus the static (row, column)
layout of the Jacobian's entries (``flux_entries`` -> ``through_derived`` -> ``block_entries``).  The tables are
the model; the kernel is one fixed piece of machine code that walks them, compiled by numba on first use and
kept on disk (numba's cache, next to ``native_kernel.py``; it is rebuilt when that file changes).  Nothing is
simplified, merged or reordered and no constant is changed.

A point where the Python evaluation would name a stop (a derived quantity, a derived ``product`` item or a block
input reading an absent value; a curve or §4 built-in of the algebra outside its domain) is handed back to the
Python evaluation, which builds the same ``Eval`` with its messages.  A model this translation does not cover
(a factor without a curve, an unknown curve or activation name) is left wholly to Python (``attach`` gives None).
"""
from __future__ import annotations

import os
import weakref
from types import SimpleNamespace

import numpy as np

ON = os.environ.get("VESMED_V8_NATIVE", "") == "1"

_PLANS: dict[int, tuple] = {}      # id(Compiled) -> (weakref to it, Plan or None)
_K = None


def kernel():
    global _K
    if _K is None:
        from . import native_kernel
        _K = native_kernel
    return _K


def attach(c):
    """The machine-code evaluator for ``c`` (None when the switch is off or the model is not covered)."""
    if not ON:
        return None
    got = _PLANS.get(id(c))
    if got is not None and got[0]() is c:
        return got[1]
    plan = build(c)
    if len(_PLANS) > 512:
        for k in [k for k, (ref, _) in _PLANS.items() if ref() is None]:
            del _PLANS[k]
    _PLANS[id(c)] = (weakref.ref(c), plan)
    return plan


class Uncovered(Exception):
    pass


_GUARDS: dict[int, tuple] = {}     # id(Compiled) -> (weakref to it, Guard)


def guard(c):
    """The machine-code pre-check of ``guard.check`` for ``c`` (None when the switch is off)."""
    if not ON:
        return None
    got = _GUARDS.get(id(c))
    if got is not None and got[0]() is c:
        return got[1]
    g = Guard(c)
    if len(_GUARDS) > 512:
        for k in [k for k, (ref, _) in _GUARDS.items() if ref() is None]:
            del _GUARDS[k]
    _GUARDS[id(c)] = (weakref.ref(c), g)
    return g


class Guard:
    """Tables for ``native_kernel.guard_any``, made once per compiled model from the same fields ``guard.check``
    reads.  ``quiet(ev, y, present)``: True only where none of guard.check's checks can fire; otherwise the
    Python check runs and gives its own problems and words."""

    def __init__(self, c):
        from . import curves
        from .flux_compile import ROLE_CODE
        K = kernel()
        checked = {curves.CURVE_ID[name] for name in curves.DOMAIN_WORDS}

        def codes(ids):
            return _i([K.CURVE_CODE[curves.NAMES[k]] if k in checked else -1 for k in np.asarray(ids).tolist()])

        def two(params, m):
            P = np.zeros((m, 2))
            a = np.asarray(params, dtype=float).reshape(m, -1) if m else np.zeros((0, 0))
            P[:, :min(2, a.shape[1])] = a[:, :2]
            return _f(P[:, 0]), _f(P[:, 1])

        lin = c.scale == 0
        self.cells = (np.ascontiguousarray(lin & (c.domain >= 1)), np.ascontiguousarray(lin & (c.domain == 2)))
        self.flows = (_i(c.k_flux), _i(c.k_cell))
        p0, p1 = two(c.p_params, len(c.p_curve))
        f0, f1 = two(c.f_params, len(c.f_curve))
        self.curves = (codes(c.p_curve), p0, p1, _i(c.p_factor), codes(c.f_curve), f0, f1, _i(c.f_flux))
        is_eq = c.x_role == ROLE_CODE["target_equilibrium"]
        eq_phys = is_eq & c.x_physical & np.isin(c.scale[np.clip(c.x_target, 0, None)], (1, 2))
        self.fluxes = (np.ascontiguousarray(is_eq), _i(c.x_base_slot), np.ascontiguousarray(c.absent_log, dtype=np.bool_),
                       np.ascontiguousarray(np.isin(c.x_role, (ROLE_CODE["production"], ROLE_CODE["clearance"]))),
                       np.ascontiguousarray(c.x_role == ROLE_CODE["transfer"]), _i(np.clip(c.x_to, 0, None)),
                       np.ascontiguousarray(eq_phys))
        p = getattr(c, "algebra", None)
        if p is not None:
            self.alg = (p.first_slot, len(p.derived), _i(p.domain), _i([o.cell for o in p.cell_outs]),
                        np.array([bool(o.equilibrium and o.log_physical) for o in p.cell_outs], dtype=np.bool_))
        else:
            self.alg = None
        self.none_f, self.none_b, self.none_i = np.zeros(0), np.zeros(0, dtype=np.bool_), np.zeros(0, dtype=np.int64)

    def quiet(self, ev, y, present) -> bool:
        alg = getattr(ev, "algebra", None)
        if alg is not None:
            if self.alg is None or alg.absent_reads or alg.bad_curves:
                return False
            first, nd, dom, o_cell, o_eqlog = self.alg
            d_v, d_marked = alg.v[first:first + nd], alg.absent[first:first + nd]
            o_value, o_rate = _f(alg.out_value), _f(alg.out_rate)
            d_v, d_marked = _f(d_v), np.ascontiguousarray(d_marked, dtype=np.bool_)
        else:
            d_v, d_marked, dom, o_cell, o_eqlog = self.none_f, self.none_b, self.none_i, self.none_i, self.none_b
            o_value = o_rate = self.none_f
        return not kernel().guard_any(
            _f(y), np.ascontiguousarray(present, dtype=np.bool_), _f(ev.part_in), _f(ev.factor_in),
            np.ascontiguousarray(ev.part_absent, dtype=np.bool_), np.ascontiguousarray(ev.factor_absent, dtype=np.bool_),
            _f(ev.flux), _f(ev.tau), _f(ev.target), *self.cells, *self.flows, *self.curves, *self.fluxes,
            alg is not None, d_v, d_marked, dom, o_cell, o_eqlog, o_value, o_rate)


# ---------------------------------------------------------------- the plan ---

class Plan:
    def __init__(self, c, TI, TF, TP, rows, cols, width, has_alg):
        self.c, self.TI, self.TF, self.TP = c, TI, TF, TP
        self.rows, self.cols, self.col_ok = rows, cols, cols < width
        self.has_alg = has_alg

    def _args(self, rhs, t, y):
        inp = rhs.inputs
        return (float(t), np.ascontiguousarray(y, dtype=np.float64),
                np.ascontiguousarray(inp.value, dtype=np.float64), np.ascontiguousarray(inp.slope, dtype=np.float64),
                float(inp.since), np.ascontiguousarray(rhs.present, dtype=np.bool_), self.TI, self.TF, self.TP)

    def compute(self, rhs, t, y):
        """``rhs.compute(t, y)`` in machine code; the Python one where a stop has to be named."""
        from .algebra import AlgEval
        from .rhs import Eval
        fw = kernel().forward(*self._args(rhs, t, y))
        (part_in, factor_in, part_absent, factor_absent, factor, product, tau, base, target, flux, flux_off,
         contribution, dy, v, absent, out_value, out_rate) = fw[:17]
        if fw[23]:
            return rhs.compute(t, y)
        alg = AlgEval(v, absent, {}, {}, {}, {}, {}, {}, out_value, out_rate, [], []) if self.has_alg else None
        ev = Eval(t=t, part_in=part_in, factor_in=factor_in, part_absent=part_absent, factor_absent=factor_absent,
                  factor=factor, product=product, tau=tau, base=base, target=target, flux=flux, flux_off=flux_off,
                  contribution=contribution, dy=dy, algebra=alg)
        ev.native = fw           # the whole evaluation, for the Jacobian at the same point (``entries``); not a field
        return ev

    def entries(self, jac, t, y):
        """``jac.compute_entries(t, y)`` in machine code; None where the Python one has to name a stop.  At a point
        the right-hand side has just evaluated (kept in its memo, as a step's points are) the Jacobian starts from
        that evaluation (``native_kernel.jac_from``) instead of evaluating it again: the same numbers."""
        ev = jac.rhs.memo.get(jac.rhs.state_key(t, y))
        fw = None if ev is None else getattr(ev, "native", None)
        if fw is not None:
            vals, stop = kernel().jac_from(np.ascontiguousarray(y, dtype=np.float64), fw, self.TI, self.TF, self.TP)
        else:
            vals, stop = kernel().jac_values(*self._args(jac.rhs, t, y))
        if stop:
            return None
        keep = jac.rhs.present[self.rows] & self.col_ok
        return self.rows[keep], self.cols[keep], vals[keep]


# ----------------------------------------------------------- the generator ---

def _i(a) -> np.ndarray:
    return np.ascontiguousarray(np.asarray(a, dtype=np.int64).reshape(-1))


def _f(a) -> np.ndarray:
    return np.ascontiguousarray(np.asarray(a, dtype=np.float64).reshape(-1))


def _rows(a, width) -> np.ndarray:
    out = np.zeros((len(a), width))
    for k, row in enumerate(a):
        row = tuple(float(x) for x in row)
        if len(row) > width:
            raise Uncovered(f"parameter row longer than {width}")
        out[k, :len(row)] = row
    return np.ascontiguousarray(out)


def build(c):
    try:
        return _build(c)
    except Uncovered:
        return None


def _build(c):
    from . import algebra, curves
    from .flux_compile import KIND_ADD
    from .jacobian import AnalyticJacobian
    K = kernel()
    W = curves.WIDTH

    def code(cid: int) -> int:
        if cid < 0:
            return -1
        name = curves.NAMES[cid]
        if name not in K.CURVE_CODE:
            raise Uncovered(f"curve {name}")
        return K.CURVE_CODE[name]

    def cname(name):
        if name is None:
            return -1
        if name not in K.CURVE_CODE:
            raise Uncovered(f"curve {name}")
        return K.CURVE_CODE[name]

    n, ni = c.n, len(c.inputs)
    width = n + ni
    t: dict[str, object] = {}
    if np.any(c.f_curve < 0):
        raise Uncovered("a factor without a curve")
    # parts, factors, product groups, add terms (as rhs.Rhs.__init__ orders them)
    t["p_slot"], t["p_factor"] = _i(c.p_slot), _i(c.p_factor)
    t["p_curve"] = _i([code(int(x)) for x in c.p_curve])
    t["f_curve"] = _i([code(int(x)) for x in c.f_curve])
    t["f_kind"], t["f_flux"], t["f_group"], t["f_add_gates"] = _i(c.f_kind), _i(c.f_flux), _i(c.f_group), \
        _i(c.f_add_gates)
    prod = np.flatnonzero(c.f_kind != KIND_ADD)
    order = prod[np.argsort(c.f_group[prod], kind="stable")]
    groups = c.f_group[order]
    starts = np.flatnonzero(np.r_[True, groups[1:] != groups[:-1]]) if len(order) else order
    owner = groups[starts] if len(order) else order
    t["prod_order"], t["prod_starts"], t["prod_owner"] = _i(order), _i(starts), _i(owner)
    t["add_idx"] = _i(np.flatnonzero(c.f_kind == KIND_ADD))
    nx = len(c.x_role)
    if nx and (not c.n_products or np.any(c.x_main < 0) or np.any(c.x_main >= c.n_products)):
        raise Uncovered("a flux without its product group")   # Python stops there with its own error
    t["x_role"], t["x_from"], t["x_main"], t["x_tau"] = _i(c.x_role), _i(c.x_from), _i(c.x_main), _i(c.x_tau)
    t["x_base_slot"], t["x_add"], t["x_target"] = _i(c.x_base_slot), _i(c.x_add), _i(c.x_target)
    ns = SimpleNamespace(c=c)
    AnalyticJacobian._groups(ns)
    AnalyticJacobian._pairs(ns)
    t["eq_ln"] = _i(ns.eq_ln)
    t["k_flux"], t["k_cell"], t["k_convert"] = _i(c.k_flux), _i(c.k_cell), _i(c.k_convert)
    t["parts_per_factor"] = _i(np.bincount(c.p_factor, minlength=len(c.f_curve)))
    f: dict[str, object] = {
        "p_weight": _f(c.p_weight), "p_absent": _f(c.p_absent), "f_absent_value": _f(c.f_absent_value),
        "f_weight": _f(c.f_weight), "x_weight": _f(c.x_weight), "x_rate": _f(c.x_rate),
        "x_tau_base": _f(c.x_tau_base), "x_base": _f(c.x_base), "k_coef": _f(c.k_coef),
        "consts": _f([np.log(10.0)])}
    p: dict[str, object] = {"p_params": _rows(c.p_params, W), "f_params": _rows(c.f_params, W)}

    # ------------------------------------------------ the Jacobian's layout (flux_entries)
    kk, k = ns.pair_contrib, ns.pair_part
    e = ns.eq_contrib
    je = c.k_flux[e]
    has_base = e[c.x_base_slot[je] >= 0]
    jb = c.k_flux[has_base]
    kc = np.flatnonzero(c.k_convert)
    rows = np.concatenate([c.k_cell[kk], c.k_cell[e], c.k_cell[has_base], c.k_cell[kc]]).astype(np.int64)
    cols = np.concatenate([c.p_slot[k], c.x_target[je], c.x_base_slot[jb], c.k_cell[kc]]).astype(np.int64)
    t["pair_contrib"], t["pair_part"], t["eq_contrib"], t["has_base"], t["kc"] = _i(kk), _i(k), _i(e), \
        _i(has_base), _i(kc)
    t["add_gate_term"] = _i(ns.add_gate_term)

    prog = getattr(c, "algebra", None)
    A = _Algebra(cname, W)
    nd = len(c.derived)
    if prog is not None:
        if prog.first_slot != width:
            raise Uncovered("derived slots not after the inputs")
        A.add_program(prog)
        derived_cols, block_cols = algebra.dependencies(c, inputs=True)
        # through_derived: entries reading a derived slot carried to what it reads
        hit = cols >= width
        src = [np.flatnonzero(~hit)]
        gi = [np.full(int((~hit).sum()), -1, dtype=np.int64)]
        gc = [np.zeros(int((~hit).sum()), dtype=np.int64)]
        out_r, out_c = [rows[~hit]], [cols[~hit]]
        for slot in np.unique(cols[hit]).tolist():
            sel = np.flatnonzero(cols == slot)
            dep = derived_cols[slot]
            if len(dep) == 0:
                continue
            out_r.append(np.repeat(rows[sel], len(dep)))
            out_c.append(np.tile(dep, len(sel)))
            src.append(np.repeat(sel, len(dep)))
            gi.append(np.full(len(sel) * len(dep), slot - width, dtype=np.int64))
            gc.append(np.tile(dep, len(sel)))
        t["asm_src"], t["asm_g"], t["asm_col"] = _i(np.concatenate(src)), _i(np.concatenate(gi)), \
            _i(np.concatenate(gc))
        # block_entries
        bc_dep, bc0, bc1 = [], [], []
        for j, o in enumerate(prog.cell_outs):
            dep = block_cols[j]
            bc0.append(len(bc_dep))
            bc_dep.extend(int(x) for x in dep)
            bc1.append(len(bc_dep))
            out_r += [np.full(len(dep), o.cell, dtype=np.int64), np.array([o.cell], dtype=np.int64)]
            out_c += [np.asarray(dep, dtype=np.int64), np.array([o.cell], dtype=np.int64)]
        t["bc_dep"], t["bc0"], t["bc1"] = _i(bc_dep), _i(bc0), _i(bc1)
        rows, cols = np.concatenate(out_r).astype(np.int64), np.concatenate(out_c).astype(np.int64)
    else:
        for name in ("asm_src", "asm_g", "asm_col", "bc_dep", "bc0", "bc1"):
            t[name] = _i([])
    A.into(t, f, p)
    t["sizes"] = _i([c.n_products, c.n_sums, int(prog is not None), nd, width, A.nz, A.nh, A.nh, len(rows)])
    TI = tuple(t[name] for name in K.TI_NAMES)
    TF = tuple(f[name] for name in K.TF_NAMES)
    TP = tuple(p[name] for name in K.TP_NAMES)
    return Plan(c, TI, TF, TP, _i(rows), _i(cols), width, prog is not None)


class _Algebra:
    """Flat tables of an ``algebra.Program``: nodes in reading order, formula tapes, factors, layers, outputs."""

    def __init__(self, cname, width: int):
        self.cname, self.W = cname, width
        self.t = {k: [] for k in ("node_kind", "node_slot", "node_s0", "node_s1", "node_n0", "node_n1",
                                  "st_op", "st_a", "st_b", "st_code", "st_slot", "st_isconst", "st_name", "nm_slot",
                                  "af_p0", "af_p1", "af_curve", "af_has_absent", "af_strict", "ap_slot", "ap_curve",
                                  "blk_in0", "blk_in1", "blk_l0", "blk_l1", "blk_d0", "blk_d1", "blk_z", "blk_h",
                                  "blk_dh", "ly_nin", "ly_nout", "ly_w", "ly_b", "ly_act", "ly_res", "ly_gw", "ly_gb",
                                  "do_unit", "do_slot", "do_g0", "do_g1",
                                  "co_blk", "co_unit", "co_cell", "co_eq", "co_logphys", "co_g0", "co_g1")}
        self.f = {k: [] for k in ("st_const", "af_absent_value", "ap_weight", "ap_when_absent", "w_flat", "b_flat",
                                  "co_rate", "co_tau")}
        self.p = {"st_params": [], "af_params": [], "ap_params": []}
        self.nz = self.nh = 0

    def factor(self, cf, strict: bool) -> int:
        t, f, p = self.t, self.f, self.p
        idx = len(t["af_p0"])
        t["af_p0"].append(len(t["ap_slot"]))
        for slot, w, curve, params, when_absent in cf.parts:
            t["ap_slot"].append(int(slot))
            t["ap_curve"].append(self.cname(curve))
            p["ap_params"].append(tuple(params))
            f["ap_weight"].append(float(w))
            f["ap_when_absent"].append(float(when_absent))
        t["af_p1"].append(len(t["ap_slot"]))
        t["af_curve"].append(self.cname(cf.curve))
        p["af_params"].append(tuple(cf.params) if cf.curve is not None else ())
        t["af_has_absent"].append(int(cf.absent_value is not None))
        f["af_absent_value"].append(float(cf.absent_value) if cf.absent_value is not None else np.nan)
        t["af_strict"].append(int(strict))
        return idx

    def factors(self, cfs, strict: bool) -> tuple[int, int]:
        start = len(self.t["af_p0"])
        for cf in cfs:
            self.factor(cf, strict)
        return start, len(self.t["af_p0"])

    def add_program(self, prog) -> None:
        K = kernel()
        t, f, p = self.t, self.f, self.p
        block_of: dict[int, int] = {}
        for i, node in enumerate(prog.nodes):
            if node.kind == "expr":
                tape = node.tape
                off = len(t["st_op"])
                n0 = len(t["nm_slot"])
                slots = dict(node.loads)
                names = list(tape.names)
                for name in names:
                    t["nm_slot"].append(int(slots[name]))
                for r, step in enumerate(tape.steps):
                    op = step[0]
                    a = b = cd = slot = nm = -1
                    const, params = 0.0, ()
                    if op == "const":
                        const = float(step[1])
                    elif op == "load":
                        slot, nm = int(slots[step[1]]), n0 + names.index(step[1])
                    elif op == "neg":
                        a = off + step[1]
                    elif op == "math":
                        cd, a = K.MATH_CODE[step[1]], off + step[2]
                    elif op == "curve":
                        cd, a, params = self.cname(step[1]), off + step[2], step[3]
                    else:
                        a, b = off + step[1], off + step[2]
                    t["st_op"].append(K.OP_CODE[op])
                    t["st_a"].append(a)
                    t["st_b"].append(b)
                    t["st_code"].append(cd)
                    t["st_slot"].append(slot)
                    t["st_isconst"].append(int(tape.const[r]))
                    t["st_name"].append(nm)
                    f["st_const"].append(const)
                    p["st_params"].append(tuple(params))
                self._node(0, node.slot, off, len(t["st_op"]), n0, len(t["nm_slot"]))
            elif node.kind == "product":
                f0, f1 = self.factors(node.factors, strict=True)
                self._node(1, node.slot, f0, f1, -1, -1)
            else:
                b = len(t["blk_in0"])
                block_of[i] = b
                in0, in1 = self.factors(node.factors, strict=True)
                l0 = len(t["ly_nin"])
                for layer in node.block.layers:
                    if layer.activation not in K.ACT_CODE:
                        raise Uncovered(f"activation {layer.activation}")
                    nout, nin = layer.weights.shape
                    t["ly_nin"].append(nin)
                    t["ly_nout"].append(nout)
                    t["ly_w"].append(len(f["w_flat"]))
                    f["w_flat"].extend(np.asarray(layer.weights, dtype=float).reshape(-1).tolist())
                    t["ly_b"].append(len(f["b_flat"]))
                    f["b_flat"].extend(np.asarray(layer.bias, dtype=float).reshape(-1).tolist())
                    t["ly_act"].append(K.ACT_CODE[layer.activation])
                    t["ly_res"].append(int(bool(layer.residual)))
                    if layer.gate_weights is not None:
                        t["ly_gw"].append(len(f["w_flat"]))
                        f["w_flat"].extend(np.asarray(layer.gate_weights, dtype=float).reshape(-1).tolist())
                        t["ly_gb"].append(len(f["b_flat"]))
                        f["b_flat"].extend(np.asarray(layer.gate_bias, dtype=float).reshape(-1).tolist())
                    else:
                        t["ly_gw"].append(-1)
                        t["ly_gb"].append(-1)
                nout_last = int(node.block.layers[-1].weights.shape[0])
                if nout_last != len(node.block.outputs):
                    raise Uncovered("last layer width differs from the outputs")
                d0 = len(t["do_unit"])
                for k_unit, slot, gates in node.derived_out:
                    g0, g1 = self.factors(gates, strict=False)
                    t["do_unit"].append(int(k_unit))
                    t["do_slot"].append(int(slot))
                    t["do_g0"].append(g0)
                    t["do_g1"].append(g1)
                t["blk_in0"].append(in0)
                t["blk_in1"].append(in1)
                t["blk_l0"].append(l0)
                t["blk_l1"].append(len(t["ly_nin"]))
                t["blk_d0"].append(d0)
                t["blk_d1"].append(len(t["do_unit"]))
                t["blk_z"].append(self.nz)
                t["blk_h"].append(self.nh)
                t["blk_dh"].append(self.nh)
                self.nz += in1 - in0
                self.nh += nout_last
                self._node(2, -1, b, b + 1, -1, -1)
        for o in prog.cell_outs:
            g0, g1 = self.factors(o.gates, strict=False)
            t["co_blk"].append(block_of[o.node])
            t["co_unit"].append(int(o.unit))
            t["co_cell"].append(int(o.cell))
            t["co_eq"].append(int(bool(o.equilibrium)))
            t["co_logphys"].append(int(bool(o.log_physical)))
            t["co_g0"].append(g0)
            t["co_g1"].append(g1)
            f["co_rate"].append(float(o.rate))
            f["co_tau"].append(float(o.tau))

    def _node(self, kind, slot, s0, s1, n0, n1) -> None:
        for key, val in zip(("node_kind", "node_slot", "node_s0", "node_s1", "node_n0", "node_n1"),
                            (kind, slot, s0, s1, n0, n1)):
            self.t[key].append(int(val))

    def into(self, t: dict, f: dict, p: dict) -> None:
        for k, v in self.t.items():
            t[k] = _i(v)
        for k, v in self.f.items():
            f[k] = _f(v)
        for k, v in self.p.items():
            p[k] = _rows(v, self.W)
