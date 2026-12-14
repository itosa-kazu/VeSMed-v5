"""Machine code (numba, LLVM) for the right-hand side and the analytic Jacobian's entries.

The same formulas as ``rhs.Rhs.compute`` (with ``algebra.Evaluator.evaluate`` and ``rates``) and
``jacobian.AnalyticJacobian.compute_entries``, operation by operation and in the same order (sums run over
their terms in the order numpy's ``bincount`` / ``reduceat`` / the Python loops run them), reading the tables
``native.py`` writes from a compiled model.  Only the order inside a matrix product (numpy hands those to BLAS)
and the libm behind exp / log / tanh / pow may differ, at the level of rounding.

Imported only when the switch is on (``native.ON``); nothing here is a model number.  ``LOGE2`` is numpy's
``NPY_LOGE2`` (ln 2, used by ``np.logaddexp``); every other number is 0, 1, 0.5 or -1 as written in the
Python formulas.
"""
from __future__ import annotations

import math

import numpy as np
from numba import njit

OPT = dict(cache=True, error_model="numpy", fastmath=False, nogil=True)

LOGE2 = 0.6931471805599453   # numpy's NPY_LOGE2, as np.logaddexp uses it

# curve codes of this kernel (native.py maps curves.NAMES onto them by name)
LINEAR, SOFTPLUS, SIGMOID, HILL, INV_HILL, RATIO, INV_RATIO, EXP, EXP_LOG_CAP, LN, POWER, TANH, ONE_MINUS = range(13)
CURVE_CODE = {"linear": LINEAR, "softplus": SOFTPLUS, "sigmoid": SIGMOID, "hill": HILL, "inv_hill": INV_HILL,
              "ratio_to_ref": RATIO, "inv_ratio_to_ref": INV_RATIO, "exp": EXP, "exp_log_cap": EXP_LOG_CAP,
              "ln": LN, "power": POWER, "tanh": TANH, "one_minus": ONE_MINUS}
# formula tape ops (expr.py) and §4 built-ins
OP_CONST, OP_LOAD, OP_NEG, OP_ADD, OP_SUB, OP_MUL, OP_DIV, OP_POW, OP_MATH, OP_CURVE = range(10)
OP_CODE = {"const": OP_CONST, "load": OP_LOAD, "neg": OP_NEG, "add": OP_ADD, "sub": OP_SUB, "mul": OP_MUL,
           "div": OP_DIV, "pow": OP_POW, "math": OP_MATH, "curve": OP_CURVE}
M_ABS, M_LOG10, M_SQRT = range(3)
MATH_CODE = {"abs": M_ABS, "log10": M_LOG10, "sqrt": M_SQRT}
# small-network activations (neural.py)
A_SILU, A_SOFTPLUS, A_TANH, A_SIGMOID, A_LINEAR, A_GATED_SILU = range(6)
ACT_CODE = {"silu": A_SILU, "softplus": A_SOFTPLUS, "tanh": A_TANH, "sigmoid": A_SIGMOID, "linear": A_LINEAR,
            "gated_silu": A_GATED_SILU}
EQ, TRANSFER = 3, 4                                    # flux_compile.ROLE_CODE
K_ADD, K_TAU_GATE, K_ADD_GATE = 3, 2, 4                # flux_compile.KIND_*

# Table order (native.py builds the tuples in exactly this order; the kernels unpack them in this order).
TI_NAMES = ("p_slot", "p_factor", "p_curve", "f_curve", "f_kind", "f_flux", "f_group", "f_add_gates",
            "prod_order", "prod_starts", "prod_owner", "add_idx", "x_role", "x_from", "x_main", "x_tau",
            "x_base_slot", "x_add", "x_target", "eq_ln", "k_flux", "k_cell", "k_convert", "parts_per_factor",
            "node_kind", "node_slot", "node_s0", "node_s1", "node_n0", "node_n1",
            "st_op", "st_a", "st_b", "st_code", "st_slot", "st_isconst", "st_name", "nm_slot",
            "af_p0", "af_p1", "af_curve", "af_has_absent", "af_strict", "ap_slot", "ap_curve",
            "blk_in0", "blk_in1", "blk_l0", "blk_l1", "blk_d0", "blk_d1", "blk_z", "blk_h", "blk_dh",
            "ly_nin", "ly_nout", "ly_w", "ly_b", "ly_act", "ly_res", "ly_gw", "ly_gb",
            "do_unit", "do_slot", "do_g0", "do_g1",
            "co_blk", "co_unit", "co_cell", "co_eq", "co_logphys", "co_g0", "co_g1",
            "pair_contrib", "pair_part", "eq_contrib", "has_base", "kc", "add_gate_term",
            "asm_src", "asm_g", "asm_col", "bc_dep", "bc0", "bc1", "sizes")
TF_NAMES = ("p_weight", "p_absent", "f_absent_value", "f_weight", "x_weight", "x_rate", "x_tau_base", "x_base",
            "k_coef", "st_const", "af_absent_value", "ap_weight", "ap_when_absent", "w_flat", "b_flat",
            "co_rate", "co_tau", "consts")
TP_NAMES = ("p_params", "f_params", "st_params", "af_params", "ap_params")
# sizes: n_products, n_sums, has_algebra, n_derived, width (cells + inputs), n_z, n_h, n_dh, n_entries
SZ_NPROD, SZ_NSUMS, SZ_ALG, SZ_ND, SZ_WIDTH, SZ_NZ, SZ_NH, SZ_NDH, SZ_NENT = range(9)
# consts: ln(10) as np.log(10.0) gives it
CS_LN10 = 0


# ------------------------------------------------------------------ curves ---

@njit(**OPT)
def expit(x):
    return 1.0 / (1.0 + math.exp(-x))


@njit(**OPT)
def logaddexp0(a):
    """np.logaddexp(0.0, a), numpy's npy_logaddexp written out."""
    x = 0.0
    if x == a:
        return x + LOGE2
    tmp = x - a
    if tmp > 0:
        return x + math.log1p(math.exp(-tmp))
    elif tmp <= 0:
        return a + math.log1p(math.exp(tmp))
    return tmp


@njit(**OPT)
def curve(code, x, c0, c1, c2, c3):
    """curves.apply for one input."""
    if code == LINEAR:
        return c1 * (x - c0) + c2
    if code == SOFTPLUS:
        return logaddexp0(c1 * (x - c0)) / c1
    if code == SIGMOID:
        return c2 + (c3 - c2) * expit(c1 * (x - c0))
    if code == HILL or code == INV_HILL:
        if x == 0:
            raw = 1.0 if code == INV_HILL else 0.0
        elif x > 0:
            s = c1 * (math.log(x) - math.log(c0))
            raw = expit(-s) if code == INV_HILL else expit(s)
        else:
            raw = np.nan
        return c2 + (c3 - c2) * raw
    if code == RATIO:
        return x / c0
    if code == INV_RATIO:
        return c0 / (x + c1)
    if code == EXP or code == EXP_LOG_CAP:
        return math.exp(c0 * (x - c1))
    if code == LN:
        return math.log((x + c1) / c0)
    if code == POWER:
        return (x / c1) ** c0
    if code == TANH:
        return 0.5 * (c2 + c3) + 0.5 * (c3 - c2) * math.tanh(c1 * (x - c0))
    if code == ONE_MINUS:
        return 1.0 - x
    return np.nan


@njit(**OPT)
def slope(code, x, c0, c1, c2, c3):
    """jacobian.curve_slopes for one input."""
    if code == LINEAR:
        return c1 + 0.0 * x
    if code == SOFTPLUS:
        return expit(c1 * (x - c0))
    if code == SIGMOID:
        s = expit(c1 * (x - c0))
        return (c3 - c2) * c1 * s * (1.0 - s)
    if code == HILL or code == INV_HILL:
        if x > 0:
            s = expit(c1 * (math.log(x) - math.log(c0)))
            hs = s * (1.0 - s) * c1 / x
        elif x == 0:
            if c1 > 1:
                hs = 0.0
            elif c1 == 1:
                hs = 1.0 / c0
            else:
                hs = np.inf
        else:
            hs = np.nan
        return (c3 - c2) * hs * (-1.0 if code == INV_HILL else 1.0)
    if code == RATIO:
        return 1.0 / c0 + 0.0 * x
    if code == INV_RATIO:
        d = x + c1
        return -c0 / (d * d)
    if code == EXP or code == EXP_LOG_CAP:
        return c0 * math.exp(c0 * (x - c1))
    if code == LN:
        return 1.0 / (x + c1)
    if code == POWER:
        return c0 / c1 * (x / c1) ** (c0 - 1.0)
    if code == TANH:
        th = math.tanh(c1 * (x - c0))
        return 0.5 * (c3 - c2) * c1 * (1.0 - th * th)
    if code == ONE_MINUS:
        return -1.0 + 0.0 * x
    return np.nan


@njit(**OPT)
def domain_bad(code, x, c0, c1):
    """curves.domain_bad for one input (False for curves without a stated domain)."""
    if code == HILL or code == INV_HILL:
        return not x >= 0
    if code == LN or code == INV_RATIO:
        return not x + c1 > 0
    if code == POWER:
        return (not x >= 0) or (c0 < 0 and not x > 0)
    return False


@njit(**OPT)
def act_value(code, a):
    if code == A_SILU:
        return a * expit(a)
    if code == A_SOFTPLUS:
        return logaddexp0(a)
    if code == A_TANH:
        return math.tanh(a)
    if code == A_SIGMOID:
        return expit(a)
    return a


@njit(**OPT)
def act_slope(code, a):
    s = expit(a)
    if code == A_SILU:
        return s * (1.0 + a * (1.0 - s))
    if code == A_SOFTPLUS:
        return s
    if code == A_TANH:
        th = math.tanh(a)
        return 1.0 - th * th
    if code == A_SIGMOID:
        return s * (1.0 - s)
    return 1.0


# --------------------------------------------------------------- algebra ---

@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def factor_value(fi, v, absent, TI, TF, TP, afin, afval, afkey):
    """algebra.Evaluator.factor: (value, stop).  stop = 1 when a strict factor reads an absent value or a curve
    reads outside its domain (the caller then takes the Python evaluation, which names it)."""
    af_p0, af_p1, af_curve, af_has_absent, af_strict = TI[38], TI[39], TI[40], TI[41], TI[42]
    ap_slot, ap_curve = TI[43], TI[44]
    af_absent_value, ap_weight, ap_when_absent = TF[10], TF[11], TF[12]
    af_params, ap_params = TP[3], TP[4]
    p0, p1 = af_p0[fi], af_p1[fi]
    nabs = 0
    for q in range(p0, p1):
        if absent[ap_slot[q]]:
            nabs += 1
    if af_strict[fi] != 0 and nabs > 0:
        return np.nan, 1
    if nabs == p1 - p0 and af_has_absent[fi] != 0:
        afin[fi] = np.nan
        afval[fi] = af_absent_value[fi]
        afkey[fi] = 1
        return af_absent_value[fi], 0
    stop = 0
    total = 0.0
    for q in range(p0, p1):
        s = ap_slot[q]
        if absent[s]:
            total += ap_when_absent[q]
            continue
        x = v[s]
        cc = ap_curve[q]
        if cc >= 0:
            if domain_bad(cc, x, ap_params[q, 0], ap_params[q, 1]):
                stop = 1
            x = curve(cc, x, ap_params[q, 0], ap_params[q, 1], ap_params[q, 2], ap_params[q, 3])
        total += ap_weight[q] * x
    value = total
    cf = af_curve[fi]
    if cf >= 0:
        if domain_bad(cf, total, af_params[fi, 0], af_params[fi, 1]):
            stop = 1
        value = curve(cf, total, af_params[fi, 0], af_params[fi, 1], af_params[fi, 2], af_params[fi, 3])
    afin[fi] = total
    afval[fi] = value
    afkey[fi] = 0
    return value, stop


@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def layer_forward(l, h, TI, TF):
    """neural.activate: act(W h + b), plus h when residual."""
    ly_nin, ly_nout, ly_w, ly_b, ly_act, ly_res, ly_gw, ly_gb = TI[54], TI[55], TI[56], TI[57], TI[58], TI[59], \
        TI[60], TI[61]
    w_flat, b_flat = TF[13], TF[14]
    nin, nout, w0, b0, act = ly_nin[l], ly_nout[l], ly_w[l], ly_b[l], ly_act[l]
    a = np.empty(nout)
    for o in range(nout):
        acc = 0.0
        for i in range(nin):
            acc += w_flat[w0 + o * nin + i] * h[i]
        a[o] = acc + b_flat[b0 + o]
    f = np.empty(nout)
    if act == A_GATED_SILU:
        gw0, gb0 = ly_gw[l], ly_gb[l]
        for o in range(nout):
            acc = 0.0
            for i in range(nin):
                acc += w_flat[gw0 + o * nin + i] * h[i]
            g = acc + b_flat[gb0 + o]
            f[o] = (a[o] * expit(a[o])) * expit(g)
    else:
        for o in range(nout):
            f[o] = act_value(act, a[o])
    if ly_res[l] != 0:
        for o in range(nout):
            f[o] = h[o] + f[o]
    return a, f


@njit(**OPT)
def algebra_forward(y, v, absent, TI, TF, TP, reg, afin, afval, afkey, Z, H, out_value, out_rate, dy2):
    """algebra.Evaluator.evaluate and rates; returns 1 when the Python evaluation has to name a stop."""
    node_kind, node_slot, node_s0, node_s1 = TI[24], TI[25], TI[26], TI[27]
    st_op, st_a, st_b, st_code, st_slot = TI[30], TI[31], TI[32], TI[33], TI[34]
    blk_in0, blk_in1, blk_l0, blk_l1, blk_d0, blk_d1, blk_z, blk_h = TI[45], TI[46], TI[47], TI[48], TI[49], \
        TI[50], TI[51], TI[52]
    do_unit, do_slot, do_g0, do_g1 = TI[62], TI[63], TI[64], TI[65]
    co_blk, co_unit, co_cell, co_eq, co_logphys, co_g0, co_g1 = TI[66], TI[67], TI[68], TI[69], TI[70], TI[71], \
        TI[72]
    st_const, co_rate, co_tau = TF[9], TF[15], TF[16]
    st_params = TP[2]
    stop = 0
    for i in range(node_kind.shape[0]):
        kind = node_kind[i]
        if kind == 0:                                   # a formula
            s0, s1 = node_s0[i], node_s1[i]
            for s in range(s0, s1):
                if st_op[s] == OP_LOAD and absent[st_slot[s]]:
                    stop = 1
            for s in range(s0, s1):
                op = st_op[s]
                if op == OP_CONST:
                    r = st_const[s]
                elif op == OP_LOAD:
                    r = v[st_slot[s]]
                elif op == OP_NEG:
                    r = -reg[st_a[s]]
                elif op == OP_ADD:
                    r = reg[st_a[s]] + reg[st_b[s]]
                elif op == OP_SUB:
                    r = reg[st_a[s]] - reg[st_b[s]]
                elif op == OP_MUL:
                    r = reg[st_a[s]] * reg[st_b[s]]
                elif op == OP_DIV:
                    r = reg[st_a[s]] / reg[st_b[s]]
                elif op == OP_POW:
                    r = reg[st_a[s]] ** reg[st_b[s]]
                elif op == OP_MATH:
                    x = reg[st_a[s]]
                    m = st_code[s]
                    if m == M_ABS:
                        r = abs(x)
                    elif m == M_LOG10:
                        if not x > 0:
                            stop = 1
                        r = math.log10(x)
                    else:
                        if not x >= 0:
                            stop = 1
                        r = math.sqrt(x)
                else:
                    x = reg[st_a[s]]
                    cc = st_code[s]
                    if domain_bad(cc, x, st_params[s, 0], st_params[s, 1]):
                        stop = 1
                    r = curve(cc, x, st_params[s, 0], st_params[s, 1], st_params[s, 2], st_params[s, 3])
                reg[s] = r
            v[node_slot[i]] = reg[s1 - 1]
        elif kind == 1:                                 # a product of factors
            value = 1.0
            for fi in range(node_s0[i], node_s1[i]):
                fv, st = factor_value(fi, v, absent, TI, TF, TP, afin, afval, afkey)
                stop |= st
                value = value * fv
            v[node_slot[i]] = value
        else:                                           # a small network
            b = node_s0[i]
            z0 = blk_z[b]
            for k in range(blk_in1[b] - blk_in0[b]):
                fv, st = factor_value(blk_in0[b] + k, v, absent, TI, TF, TP, afin, afval, afkey)
                stop |= st
                Z[z0 + k] = fv
            h = Z[z0:z0 + blk_in1[b] - blk_in0[b]].copy()
            for l in range(blk_l0[b], blk_l1[b]):
                a, h = layer_forward(l, h, TI, TF)
            h0 = blk_h[b]
            for k in range(h.shape[0]):
                H[h0 + k] = h[k]
            for d in range(blk_d0[b], blk_d1[b]):
                g = 1.0
                for fi in range(do_g0[d], do_g1[d]):
                    fv, st = factor_value(fi, v, absent, TI, TF, TP, afin, afval, afkey)
                    stop |= st
                    g *= fv
                v[do_slot[d]] = H[h0 + do_unit[d]] * g
    for j in range(co_blk.shape[0]):
        g = 1.0
        for fi in range(co_g0[j], co_g1[j]):
            fv, st = factor_value(fi, v, absent, TI, TF, TP, afin, afval, afkey)
            stop |= st
            g *= fv
        out_value[j] = H[blk_h[co_blk[j]] + co_unit[j]] * g
    for j in range(co_blk.shape[0]):
        u, out = y[co_cell[j]], out_value[j]
        if co_eq[j] != 0:
            target = math.log(out) if co_logphys[j] != 0 else out
            r = (target - u) / co_tau[j] * co_rate[j]
        else:
            r = out * co_rate[j] * (math.exp(-u) if co_logphys[j] != 0 else 1.0)
        out_rate[j] = r
        dy2[co_cell[j]] += r
    return stop


# ------------------------------------------------------------ right-hand side ---

@njit(**OPT)
def forward(t, y, in_value, in_slope, since, present, TI, TF, TP):
    """rhs.Rhs.compute: every array of ``Eval`` (and the algebra's internals for the Jacobian)."""
    p_slot, p_factor, p_curve, f_curve, f_kind, f_flux, f_group, f_add_gates = TI[0], TI[1], TI[2], TI[3], TI[4], \
        TI[5], TI[6], TI[7]
    prod_order, prod_starts, prod_owner, add_idx = TI[8], TI[9], TI[10], TI[11]
    x_role, x_from, x_main, x_tau, x_base_slot, x_add, x_target, eq_ln = TI[12], TI[13], TI[14], TI[15], TI[16], \
        TI[17], TI[18], TI[19]
    k_flux, k_cell, k_convert, parts_per_factor = TI[20], TI[21], TI[22], TI[23]
    sizes = TI[85]
    p_weight, p_absent, f_absent_value, f_weight, x_weight, x_rate, x_tau_base, x_base, k_coef = TF[0], TF[1], \
        TF[2], TF[3], TF[4], TF[5], TF[6], TF[7], TF[8]
    p_params, f_params = TP[0], TP[1]
    n, ni = y.shape[0], in_value.shape[0]
    n_products, n_sums, has_alg, nd = sizes[SZ_NPROD], sizes[SZ_NSUMS], sizes[SZ_ALG], sizes[SZ_ND]
    nslot = n + ni + nd
    v = np.empty(nslot)
    absent = np.zeros(nslot, dtype=np.bool_)
    for i in range(n):
        v[i] = y[i]
        absent[i] = not present[i]
    for j in range(ni):
        v[n + j] = in_value[j] + in_slope[j] * (t - since)
    for k in range(nd):
        v[n + ni + k] = np.nan
    reg = np.empty(TI[30].shape[0])
    n_af = TI[38].shape[0]
    afin, afval = np.full(n_af, np.nan), np.full(n_af, np.nan)
    afkey = np.zeros(n_af, dtype=np.int64)
    Z, H = np.empty(sizes[SZ_NZ]), np.empty(sizes[SZ_NH])
    n_co = TI[66].shape[0]
    out_value, out_rate = np.zeros(n_co), np.zeros(n_co)
    dy2 = np.zeros(n)
    stop = 0
    if has_alg != 0:
        stop = algebra_forward(y, v, absent, TI, TF, TP, reg, afin, afval, afkey, Z, H, out_value, out_rate, dy2)
    npart = p_slot.shape[0]
    part_in = np.empty(npart)
    part_absent = np.empty(npart, dtype=np.bool_)
    pv = np.empty(npart)
    for k in range(npart):
        s = p_slot[k]
        x = v[s]
        part_in[k] = x
        part_absent[k] = absent[s]
        cc = p_curve[k]
        pv[k] = x if cc < 0 else curve(cc, x, p_params[k, 0], p_params[k, 1], p_params[k, 2], p_params[k, 3])
    nf = f_curve.shape[0]
    factor_in = np.zeros(nf)
    count = np.zeros(nf)
    for k in range(npart):
        f = p_factor[k]
        if part_absent[k]:
            factor_in[f] += p_absent[k]
            count[f] += 1.0
        else:
            factor_in[f] += p_weight[k] * pv[k]
    factor_absent = np.empty(nf, dtype=np.bool_)
    factor = np.empty(nf)
    for f in range(nf):
        factor_absent[f] = count[f] == parts_per_factor[f] and parts_per_factor[f] > 0
        raw = curve(f_curve[f], factor_in[f], f_params[f, 0], f_params[f, 1], f_params[f, 2], f_params[f, 3])
        factor[f] = f_absent_value[f] if factor_absent[f] else raw
    product = np.ones(n_products)
    ng = prod_starts.shape[0]
    for g in range(ng):
        s0 = prod_starts[g]
        s1 = prod_starts[g + 1] if g + 1 < ng else prod_order.shape[0]
        p = factor[prod_order[s0]]
        for q in range(s0 + 1, s1):
            p = p * factor[prod_order[q]]
        product[prod_owner[g]] = p
    sums = np.zeros(n_sums)
    for q in range(add_idx.shape[0]):
        a = add_idx[q]
        own = f_add_gates[a]
        ag = product[own] if (own >= 0 and n_products > 0) else 1.0
        sums[f_group[a]] += f_weight[a] * factor[a] * ag
    nx = x_role.shape[0]
    flux = np.empty(nx)
    tau, base, target = np.full(nx, np.nan), np.full(nx, np.nan), np.full(nx, np.nan)
    flux_off = np.zeros(nx, dtype=np.bool_)
    for j in range(nx):
        if x_role[j] == TRANSFER:
            flux_off[j] = absent[x_from[j]]
        if x_role[j] != EQ:
            fj = 0.0 if flux_off[j] else x_weight[j] * product[x_main[j]]
        else:
            bs = x_base_slot[j]
            base_e = v[bs] if bs >= 0 else x_base[j]
            ad = x_add[j]
            add_e = sums[ad] if (ad >= 0 and n_sums > 0) else 0.0
            target_eq = base_e * product[x_main[j]] + add_e
            tg = x_tau[j]
            tau_e = x_tau_base[j] * (product[tg] if tg >= 0 else 1.0)
            u = y[x_target[j]]
            relax_to = math.log(target_eq) if eq_ln[j] != 0 else target_eq
            fj = (relax_to - u) / tau_e
            tau[j], base[j], target[j] = tau_e, base_e, target_eq
        flux[j] = fj * x_rate[j]
    nk = k_flux.shape[0]
    contribution = np.empty(nk)
    dy = np.zeros(n)
    for k in range(nk):
        conv = math.exp(-y[k_cell[k]]) if k_convert[k] != 0 else 1.0
        contribution[k] = k_coef[k] * flux[k_flux[k]] * conv
        dy[k_cell[k]] += contribution[k]
    if has_alg != 0:
        for i in range(n):
            dy[i] = dy[i] + dy2[i]
    for i in range(n):
        if not present[i]:
            dy[i] = 0.0
    return (part_in, factor_in, part_absent, factor_absent, factor, product, tau, base, target, flux, flux_off,
            contribution, dy, v, absent, out_value, out_rate, reg, afin, afval, afkey, Z, H, stop)


@njit(**OPT)
def rhs_arrays(t, y, in_value, in_slope, since, present, TI, TF, TP):
    r = forward(t, y, in_value, in_slope, since, present, TI, TF, TP)
    return r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12], r[13], r[14], r[15], \
        r[16], r[23]


# ------------------------------------------------------------------ Jacobian ---

@njit(**OPT)
def add_row(acc, slot, scale, G, gdone, width):
    """derived_rows' ``add``: acc += scale * (unit row of a cell / input, or a derived quantity's row)."""
    if slot < width:
        if scale != 0.0:
            for q in range(width):
                acc[q] += scale * (1.0 if q == slot else 0.0)
    else:
        d = slot - width
        if gdone[d] != 0 and scale != 0.0:
            for q in range(width):
                acc[q] += scale * G[d, q]


@njit(**OPT)
def add_block(acc, slot, scale, G, width):
    """block_entries' ``add``: a cell or input in place, a derived quantity through its row."""
    if slot < width:
        acc[slot] += scale
    elif scale != 0.0:
        d = slot - width
        for q in range(width):
            acc[q] += scale * G[d, q]


@njit(**OPT)
def add_row_z(acc, slot, scale, G, gdone, width, nzc, nzn):
    """``add_row`` into an accumulator that started at +0 and has only been added to, so it holds no -0: there
    adding scale x 0 (= +-0, scale finite) leaves every entry as it was, and only the unit entry, or the entries of
    the derived row that are not 0 (``mark_nz``), are added.  A scale that is not finite (scale x 0 = nan) takes
    ``add_row``'s full loop.  The same bits as ``add_row``."""
    if slot < width:
        if scale != 0.0:
            if math.isfinite(scale):
                acc[slot] += scale * 1.0
            else:
                add_row(acc, slot, scale, G, gdone, width)
    else:
        d = slot - width
        if gdone[d] != 0 and scale != 0.0:
            if math.isfinite(scale):
                for r in range(nzn[d]):
                    q = nzc[d, r]
                    acc[q] += scale * G[d, q]
            else:
                add_row(acc, slot, scale, G, gdone, width)


@njit(**OPT)
def mark_nz(G, d, nzc, nzn, width):
    """The columns where derived row d is not 0 (nan counts as not 0), for ``add_row_z``."""
    r = 0
    for q in range(width):
        if G[d, q] != 0.0:
            nzc[d, r] = q
            r += 1
    nzn[d] = r


@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def factor_row_parts(fi, scale, outer, acc, mode, v, absent, TI, TF, TP, G, gdone, width, nzc, nzn):
    af_p0, af_p1, ap_slot, ap_curve = TI[38], TI[39], TI[43], TI[44]
    ap_weight = TF[11]
    ap_params = TP[4]
    for q in range(af_p0[fi], af_p1[fi]):
        s = ap_slot[q]
        if absent[s]:
            continue
        inner = 1.0
        cc = ap_curve[q]
        if cc >= 0:
            inner = slope(cc, v[s], ap_params[q, 0], ap_params[q, 1], ap_params[q, 2], ap_params[q, 3])
        sc = scale * outer * ap_weight[q] * inner
        if mode == 0:
            add_row(acc, s, sc, G, gdone, width)
        elif mode == 2:
            add_row_z(acc, s, sc, G, gdone, width, nzc, nzn)
        else:
            add_block(acc, s, sc, G, width)


@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def do_factor_row(fi, scale, acc, mode, v, absent, afin, afkey, TI, TF, TP, G, gdone, width, nzc, nzn):
    if afkey[fi] != 0:
        return
    af_curve, af_params = TI[40], TP[3]
    total = afin[fi]
    cf = af_curve[fi]
    outer = 1.0 if cf < 0 else slope(cf, total, af_params[fi, 0], af_params[fi, 1], af_params[fi, 2],
                                     af_params[fi, 3])
    factor_row_parts(fi, scale, outer, acc, mode, v, absent, TI, TF, TP, G, gdone, width, nzc, nzn)


@njit(**OPT)
def prod_except(afval, f0, f1, skip):
    p = 1.0
    for m in range(f0, f1):
        if m != skip:
            p = p * afval[m]
    return p


@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def output_row(h, g0, g1, dh_k, mode, v, absent, afin, afval, afkey, TI, TF, TP, G, gdone, width, nzc, nzn):
    """AnalyticJacobian.output_row: d(output)/d(cells) = gates * dh + h * d(gates)."""
    allp = prod_except(afval, g0, g1, -1)
    acc = np.empty(width)
    for q in range(width):
        acc[q] = allp * dh_k[q]
    for m in range(g0, g1):
        other = prod_except(afval, g0, g1, m)
        do_factor_row(m, h * other, acc, mode, v, absent, afin, afkey, TI, TF, TP, G, gdone, width, nzc, nzn)
    return acc


@njit(inline="always", **OPT)   # inlined: a call would pass (and count references to) every table
def network_jacobian(b, z, TI, TF):
    """jacobian.network_jacobian: d(last layer)/d(input vector)."""
    blk_l0, blk_l1 = TI[47], TI[48]
    ly_nin, ly_nout, ly_w, ly_res, ly_act, ly_gw = TI[54], TI[55], TI[56], TI[59], TI[58], TI[60]
    w_flat = TF[13]
    nin0 = z.shape[0]
    J = np.zeros((nin0, nin0))
    for i in range(nin0):
        J[i, i] = 1.0
    h = z.copy()
    for l in range(blk_l0[b], blk_l1[b]):
        a, f = layer_forward(l, h, TI, TF)
        nin, nout, w0, act = ly_nin[l], ly_nout[l], ly_w[l], ly_act[l]
        local = np.empty((nout, nin))
        if act == A_GATED_SILU:
            gw0 = ly_gw[l]
            b_flat = TF[14]
            gb0 = TI[61][l]
            for o in range(nout):
                acc = 0.0
                for i in range(nin):
                    acc += w_flat[gw0 + o * nin + i] * h[i]
                g = acc + b_flat[gb0 + o]
                sg = expit(g)
                sa = a[o] * expit(a[o])
                c1 = act_slope(A_SILU, a[o]) * sg
                c2 = sa * sg * (1.0 - sg)
                for i in range(nin):
                    local[o, i] = c1 * w_flat[w0 + o * nin + i] + c2 * w_flat[gw0 + o * nin + i]
        else:
            for o in range(nout):
                c1 = act_slope(act, a[o])
                for i in range(nin):
                    local[o, i] = c1 * w_flat[w0 + o * nin + i]
        if ly_res[l] != 0:
            for o in range(nout):
                local[o, o] = local[o, o] + 1.0
        Jn = np.zeros((nout, nin0))
        for o in range(nout):
            for q in range(nin0):
                acc = 0.0
                for i in range(nin):
                    acc += local[o, i] * J[i, q]
                Jn[o, q] = acc
        J = Jn
        h = f
    return J


@njit(**OPT)
def jac_values(t, y, in_value, in_slope, since, present, TI, TF, TP):
    """AnalyticJacobian.compute_entries' values, in the order of the entries native.py lays out; (values, stop)."""
    return jac_from(y, forward(t, y, in_value, in_slope, since, present, TI, TF, TP), TI, TF, TP)


@njit(**OPT)
def jac_from(y, fw, TI, TF, TP):
    """``jac_values`` from the evaluation ``forward`` gave at the same point (``native.Plan.compute`` keeps it with
    the right-hand side's evaluation, so the Jacobian at a point just evaluated does not evaluate it again)."""
    (part_in, factor_in, part_absent, factor_absent, factor, product, tau, base, target, flux, flux_off,
     contribution, dy, v, absent, out_value, out_rate, reg, afin, afval, afkey, Z, H, stop) = fw
    sizes = TI[85]
    if stop != 0:
        return np.empty(0), stop
    p_slot, p_factor, p_curve, f_curve, f_kind, f_flux, f_add_gates = TI[0], TI[1], TI[2], TI[3], TI[4], TI[5], \
        TI[7]
    prod_order, prod_starts = TI[8], TI[9]
    x_role, x_main, x_base_slot, x_target, eq_ln = TI[12], TI[14], TI[16], TI[18], TI[19]
    k_flux, k_cell, k_convert = TI[20], TI[21], TI[22]
    pair_contrib, pair_part, eq_contrib, has_base, kc, add_gate_term = TI[73], TI[74], TI[75], TI[76], TI[77], \
        TI[78]
    asm_src, asm_g, asm_col, bc_dep, bc0, bc1 = TI[79], TI[80], TI[81], TI[82], TI[83], TI[84]
    p_weight, f_weight, x_weight, x_rate, x_tau_base, k_coef = TF[0], TF[3], TF[4], TF[5], TF[6], TF[8]
    p_params, f_params = TP[0], TP[1]
    n_products, has_alg, nd, width = sizes[SZ_NPROD], sizes[SZ_ALG], sizes[SZ_ND], sizes[SZ_WIDTH]
    npart, nf = p_slot.shape[0], f_curve.shape[0]
    dpv = np.ones(npart)
    for k in range(npart):
        cc = p_curve[k]
        if cc >= 0:
            dpv[k] = slope(cc, part_in[k], p_params[k, 0], p_params[k, 1], p_params[k, 2], p_params[k, 3])
    dfac = np.zeros(nf)
    for f in range(nf):
        dfac[f] = slope(f_curve[f], factor_in[f], f_params[f, 0], f_params[f, 1], f_params[f, 2], f_params[f, 3])
        if factor_absent[f]:
            dfac[f] = 0.0
    # others: the product of the other factors of each product group (prefix * suffix, as AnalyticJacobian.others)
    others = np.zeros(nf)
    no = prod_order.shape[0]
    pre, suf = np.ones(no), np.ones(no)
    ng = prod_starts.shape[0]
    for gg in range(ng):
        s0 = prod_starts[gg]
        s1 = prod_starts[gg + 1] if gg + 1 < ng else no
        for q in range(s0 + 1, s1):
            pre[q] = pre[q - 1] * factor[prod_order[q - 1]]
        for q in range(s1 - 2, s0 - 1, -1):
            suf[q] = suf[q + 1] * factor[prod_order[q + 1]]
    for q in range(no):
        others[prod_order[q]] = pre[q] * suf[q]
    nx = x_role.shape[0]
    dT_x = np.empty(nx)
    for j in range(nx):
        dT_x[j] = 1.0 / target[j] if eq_ln[j] != 0 else 1.0
    d_flux = np.empty(nf)
    for f in range(nf):
        j = f_flux[f]
        tj, rate, dT = tau[j], x_rate[j], dT_x[j]
        kind = f_kind[f]
        if x_role[j] != EQ:
            d = x_weight[j] * others[f] * rate
        elif kind == K_ADD:
            own = f_add_gates[f]
            own_product = product[own] if (own >= 0 and n_products > 0) else 1.0
            d = rate / tj * f_weight[f] * own_product * dT
        elif kind == K_ADD_GATE:
            term = add_gate_term[f]
            if term < 0:
                term = 0
            d = rate / tj * f_weight[term] * factor[term] * others[f] * dT
        elif kind == K_TAU_GATE:
            d = -flux[j] / tj * x_tau_base[j] * others[f]
        else:
            d = rate / tj * base[j] * others[f] * dT
        d_flux[f] = 0.0 if flux_off[j] else d
    g_part = np.empty(npart)
    for k in range(npart):
        pf = p_factor[k]
        g_part[k] = 0.0 if part_absent[k] else d_flux[pf] * dfac[pf] * p_weight[k] * dpv[k]
    nk = k_flux.shape[0]
    conv = np.empty(nk)
    for k in range(nk):
        conv[k] = math.exp(-y[k_cell[k]]) if k_convert[k] != 0 else 1.0
    n1 = pair_contrib.shape[0] + eq_contrib.shape[0] + has_base.shape[0] + kc.shape[0]
    R = np.empty(n1)
    w = 0
    for q in range(pair_contrib.shape[0]):
        kk, k = pair_contrib[q], pair_part[q]
        R[w] = k_coef[kk] * conv[kk] * g_part[k]
        w += 1
    for q in range(eq_contrib.shape[0]):
        e = eq_contrib[q]
        je = k_flux[e]
        R[w] = k_coef[e] * conv[e] * (-x_rate[je] / tau[je])
        w += 1
    for q in range(has_base.shape[0]):
        e = has_base[q]
        jb = k_flux[e]
        R[w] = k_coef[e] * conv[e] * x_rate[jb] * product[x_main[jb]] / tau[jb] * dT_x[jb]
        w += 1
    for q in range(kc.shape[0]):
        R[w] = -contribution[kc[q]]
        w += 1
    if has_alg == 0:
        return R, 0
    # derived quantities and blocks (AnalyticJacobian.derived_rows)
    node_kind, node_slot, node_s0, node_s1, node_n0, node_n1 = TI[24], TI[25], TI[26], TI[27], TI[28], TI[29]
    st_op, st_a, st_b, st_code, st_isconst, st_name, nm_slot = TI[30], TI[31], TI[32], TI[33], TI[35], TI[36], \
        TI[37]
    blk_in0, blk_in1, blk_d0, blk_d1, blk_z, blk_h, blk_dh = TI[45], TI[46], TI[49], TI[50], TI[51], TI[52], TI[53]
    do_unit, do_slot, do_g0, do_g1 = TI[62], TI[63], TI[64], TI[65]
    co_blk, co_unit, co_cell, co_eq, co_logphys, co_g0, co_g1 = TI[66], TI[67], TI[68], TI[69], TI[70], TI[71], \
        TI[72]
    st_params = TP[2]
    co_rate, co_tau, consts = TF[15], TF[16], TF[17]
    ln10 = consts[CS_LN10]
    G = np.zeros((nd, width))
    gdone = np.zeros(nd, dtype=np.int64)
    nzc = np.empty((nd, width), dtype=np.int64)       # mark_nz: columns of each finished row that are not 0
    nzn = np.zeros(nd, dtype=np.int64)
    DH = np.zeros((sizes[SZ_NDH], width))
    for i in range(node_kind.shape[0]):
        kind = node_kind[i]
        if kind == 0:
            dslot = node_slot[i] - width
            acc = G[dslot]                     # the row itself (+0 until now: every derived row is written once)
            s0, s1 = node_s0[i], node_s1[i]
            n0, n1 = node_n0[i], node_n1[i]
            if not absent[node_slot[i]]:
                adj = np.zeros(s1 - s0)
                adj[s1 - s0 - 1] = 1.0
                grads = np.zeros(n1 - n0)
                for r in range(s1 - 1, s0 - 1, -1):
                    g = adj[r - s0]
                    if g == 0.0 or st_isconst[r] != 0:
                        continue
                    op = st_op[r]
                    ra = st_a[r] - s0
                    rb = st_b[r] - s0
                    if op == OP_LOAD:
                        q = st_name[r] - n0
                        grads[q] = grads[q] + g
                    elif op == OP_NEG:
                        adj[ra] -= g
                    elif op == OP_ADD:
                        adj[ra] += g
                        adj[rb] += g
                    elif op == OP_SUB:
                        adj[ra] += g
                        adj[rb] -= g
                    elif op == OP_MUL:
                        adj[ra] += g * reg[st_b[r]]
                        adj[rb] += g * reg[st_a[r]]
                    elif op == OP_DIV:
                        A, B = reg[st_a[r]], reg[st_b[r]]
                        adj[ra] += g / B
                        adj[rb] -= g * A / (B * B)
                    elif op == OP_POW:
                        A, B = reg[st_a[r]], reg[st_b[r]]
                        if st_isconst[st_a[r]] == 0:
                            adj[ra] += g * B * A ** (B - 1.0)
                        if st_isconst[st_b[r]] == 0:
                            adj[rb] += g * reg[r] * math.log(A)
                    elif op == OP_MATH:
                        x = reg[st_a[r]]
                        m = st_code[r]
                        if m == M_ABS:
                            d = np.sign(x)
                        elif m == M_LOG10:
                            d = 1.0 / (x * ln10)
                        else:
                            d = 0.5 / math.sqrt(x)
                        adj[ra] += g * d
                    elif op == OP_CURVE:
                        adj[ra] += g * slope(st_code[r], reg[st_a[r]], st_params[r, 0], st_params[r, 1],
                                             st_params[r, 2], st_params[r, 3])
                for q in range(n1 - n0):
                    add_row_z(acc, nm_slot[n0 + q], grads[q], G, gdone, width, nzc, nzn)
            gdone[dslot] = 1
            mark_nz(G, dslot, nzc, nzn, width)
        elif kind == 1:
            dslot = node_slot[i] - width
            acc = G[dslot]
            if not absent[node_slot[i]]:
                f0, f1 = node_s0[i], node_s1[i]
                for fi in range(f0, f1):
                    other = prod_except(afval, f0, f1, fi)
                    do_factor_row(fi, other, acc, 2, v, absent, afin, afkey, TI, TF, TP, G, gdone, width, nzc, nzn)
            gdone[dslot] = 1
            mark_nz(G, dslot, nzc, nzn, width)
        else:
            b = node_s0[i]
            nin0 = blk_in1[b] - blk_in0[b]
            dz = np.zeros((nin0, width))
            for k in range(nin0):
                do_factor_row(blk_in0[b] + k, 1.0, dz[k], 2, v, absent, afin, afkey, TI, TF, TP, G, gdone, width,
                              nzc, nzn)
            z0 = blk_z[b]
            NJ = network_jacobian(b, Z[z0:z0 + nin0].copy(), TI, TF)
            nout = NJ.shape[0]
            dh0 = blk_dh[b]
            # dz holds no -0 (added to from +0 only): where every row of dz is 0 a finite row of NJ gives +0, which
            # DH already holds; only the other columns are summed (in the same order)
            ucol = np.empty(width, dtype=np.int64)
            nu = 0
            for q in range(width):
                for k in range(nin0):
                    if dz[k, q] != 0.0:
                        ucol[nu] = q
                        nu += 1
                        break
            for o in range(nout):
                fin = True
                for k in range(nin0):
                    if not math.isfinite(NJ[o, k]):
                        fin = False
                if fin:
                    for r in range(nu):
                        q = ucol[r]
                        acc_v = 0.0
                        for k in range(nin0):
                            acc_v += NJ[o, k] * dz[k, q]
                        DH[dh0 + o, q] = acc_v
                else:
                    for q in range(width):
                        acc_v = 0.0
                        for k in range(nin0):
                            acc_v += NJ[o, k] * dz[k, q]
                        DH[dh0 + o, q] = acc_v
            for dd in range(blk_d0[b], blk_d1[b]):
                slot = do_slot[dd]
                dslot = slot - width
                if absent[slot]:
                    for q in range(width):
                        G[dslot, q] = 0.0
                else:
                    row = output_row(H[blk_h[b] + do_unit[dd]], do_g0[dd], do_g1[dd], DH[dh0 + do_unit[dd]], 0, v,
                                     absent, afin, afval, afkey, TI, TF, TP, G, gdone, width, nzc, nzn)
                    for q in range(width):
                        G[dslot, q] = row[q]
                gdone[dslot] = 1
                mark_nz(G, dslot, nzc, nzn, width)
    # carried through derived quantities (through_derived), then block outputs' rows (block_entries)
    ntot = sizes[SZ_NENT]
    out = np.empty(ntot)
    na = asm_src.shape[0]
    for q in range(na):
        gi = asm_g[q]
        out[q] = R[asm_src[q]] if gi < 0 else R[asm_src[q]] * G[gi, asm_col[q]]
    w = na
    for j in range(co_blk.shape[0]):
        b = co_blk[j]
        do = output_row(H[blk_h[b] + co_unit[j]], co_g0[j], co_g1[j], DH[blk_dh[b] + co_unit[j]], 1, v, absent,
                        afin, afval, afkey, TI, TF, TP, G, gdone, width, nzc, nzn)
        o_val, u = out_value[j], y[co_cell[j]]
        if co_eq[j] != 0:
            scale = co_rate[j] / co_tau[j] / (o_val if co_logphys[j] != 0 else 1.0)
            d_self = -co_rate[j] / co_tau[j]
        else:
            cv = math.exp(-u) if co_logphys[j] != 0 else 1.0
            scale = co_rate[j] * cv
            d_self = -out_rate[j] if co_logphys[j] != 0 else 0.0
        for q in range(bc0[j], bc1[j]):
            out[w] = scale * do[bc_dep[q]]
            w += 1
        out[w] = d_self
        w += 1
    return out, 0


@njit(**OPT)
def guard_any(y, present, part_in, factor_in, part_absent, factor_absent, flux, tau, target,
              lin1, lin2, k_flux, k_cell, p_code, p_c0, p_c1, p_factor, f_code, f_c0, f_c1, f_flux,
              is_eq, base_slot, absent_log, one_way, is_transfer, x_to, eq_phys, has_alg, d_v, d_marked, d_dom, o_cell, o_eqlog, o_value, o_rate):
    """True where ``guard.check`` may find something (then Python runs it and names it); False only where every one
    of its checks is quiet: cells (not finite, under 0, over 1), live curves outside their domain, fluxes (not
    finite, negative, tau / T_eq not > 0, base_from absent), derived values and block outputs written to cells."""
    n = len(y)
    for i in range(n):
        if present[i]:
            v = y[i]
            if not np.isfinite(v):
                return True
            if lin1[i] and v < 0:
                return True
            if lin2[i] and v > 1:
                return True
    active = np.zeros(len(flux), dtype=np.bool_)
    for k in range(len(k_flux)):
        if present[k_cell[k]]:
            active[k_flux[k]] = True
    for j in range(len(f_code)):
        if f_code[j] >= 0 and not factor_absent[j] and active[f_flux[j]]:
            if domain_bad(f_code[j], factor_in[j], f_c0[j], f_c1[j]):
                return True
    for k in range(len(p_code)):
        fj = p_factor[k]
        if p_code[k] >= 0 and not part_absent[k] and not factor_absent[fj] and active[f_flux[fj]]:
            if domain_bad(p_code[k], part_in[k], p_c0[k], p_c1[k]):
                return True
    for j in range(len(flux)):
        if not active[j]:
            continue
        f = flux[j]
        if not np.isfinite(f) or (one_way[j] and f < 0):
            return True
        if is_transfer[j] and f < 0 and not present[x_to[j]] and absent_log[x_to[j]]:
            return True
        if is_eq[j]:
            if not tau[j] > 0 or (eq_phys[j] and not target[j] > 0):
                return True
            b = base_slot[j]
            if b >= 0 and b < n and not present[b] and absent_log[b]:
                return True
    if has_alg:
        for k in range(len(d_v)):
            if d_marked[k]:
                continue
            x = d_v[k]
            if not np.isfinite(x) or (d_dom[k] == 1 and x < 0) or (d_dom[k] == 2 and not (0 <= x <= 1)):
                return True
        for j in range(len(o_cell)):
            if present[o_cell[j]] and ((o_eqlog[j] and not o_value[j] > 0) or not np.isfinite(o_rate[j])):
                return True
    return False
