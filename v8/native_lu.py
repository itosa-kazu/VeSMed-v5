"""Machine code (numba) for the sparse LU of every step's W (``integrate_sens.Linear`` kind "lu_native"), and the
walk's sparse-times-dense products (at the end).

The same factorization scipy's ``splu`` makes with ``integrate_sens.LU_OPTIONS`` (diagonal pivots, the symmetric
MMD order on W + W^T): its order is read from SuperLU itself once per pattern (``order``), the fill of L and U is
found once per pattern (``symbolic``), and every step only does the numbers (``factor``) and the solves with the
residual check (``solve``).  The elimination runs column by column (left-looking, the multipliers taken as the
column times 1 / pivot, as SuperLU does) where SuperLU runs supernodes; the two differ at the level of rounding.

A column whose pivot is exactly 0 or not a number (where SuperLU would take another row, or call W singular) is
handed back (``factor`` gives its index) and the caller factors that W with scipy instead.  Nothing here is a model
number; the kernels keep nothing between calls.
"""
from __future__ import annotations

import numpy as np
from numba import njit

OPT = dict(cache=True, error_model="numpy", fastmath=False, nogil=True)


@njit(**OPT)
def symbolic(n, a_ptr, a_row):
    """Fill pattern of L (strictly below) and U (strictly above) of the permuted W, column by column, rows
    ascending.  a_ptr / a_row: the permuted W's columns (csc, any row order)."""
    cap = max(16, 2 * len(a_row))
    l_row = np.empty(cap, np.int64)
    u_row = np.empty(cap, np.int64)
    l_ptr = np.zeros(n + 1, np.int64)
    u_ptr = np.zeros(n + 1, np.int64)
    mark = np.zeros(n, np.bool_)
    nl = 0
    nu = 0
    for j in range(n):
        for p in range(a_ptr[j], a_ptr[j + 1]):
            mark[a_row[p]] = True
        for k in range(j):
            if mark[k]:
                if nu == len(u_row):
                    u_row = np.concatenate((u_row, np.empty(len(u_row), np.int64)))
                u_row[nu] = k
                nu += 1
                for r in range(l_ptr[k], l_ptr[k + 1]):
                    mark[l_row[r]] = True
                mark[k] = False
        mark[j] = False
        for i in range(j + 1, n):
            if mark[i]:
                if nl == len(l_row):
                    l_row = np.concatenate((l_row, np.empty(len(l_row), np.int64)))
                l_row[nl] = i
                nl += 1
                mark[i] = False
        l_ptr[j + 1] = nl
        u_ptr[j + 1] = nu
    return l_ptr, l_row[:nl].copy(), u_ptr, u_row[:nu].copy()


@njit(**OPT)
def factor(data, a_ptr, a_row, a_src, l_ptr, l_row, u_ptr, u_row, l_val, u_val, u_diag):
    """Numbers of L and U for W's values ``data``.  -1: done; j >= 0: column j's pivot is 0 or not a number, or a
    multiplier of column j is not a number (SuperLU would pick its pivot differently there)."""
    n = len(u_diag)
    x = np.zeros(n)
    for j in range(n):
        for p in range(a_ptr[j], a_ptr[j + 1]):
            x[a_row[p]] = data[a_src[p]]
        for p in range(u_ptr[j], u_ptr[j + 1]):
            k = u_row[p]
            xk = x[k]
            u_val[p] = xk
            x[k] = 0.0
            for r in range(l_ptr[k], l_ptr[k + 1]):
                x[l_row[r]] -= l_val[r] * xk
        piv = x[j]
        x[j] = 0.0
        u_diag[j] = piv
        if piv == 0.0 or not np.isfinite(piv):
            return j
        inv = 1.0 / piv
        bad = False
        for r in range(l_ptr[j], l_ptr[j + 1]):
            i = l_row[r]
            if not np.isfinite(x[i]):
                bad = True
            l_val[r] = x[i] * inv
            x[i] = 0.0
        if bad:
            return j
    return -1


@njit(**OPT)
def solve(B, q, l_ptr, l_row, l_val, u_ptr, u_row, u_val, u_diag, w_ptr, w_row, w_val, d, rtol):
    """X = W^-1 B for every column of B (n x m), then each column measured as ``Linear.residual`` measures it:
    |(B - W X) / d| against rtol x |B / d|.  Returns (X, columns above the line among those whose B is finite,
    the largest ratio among them, a ratio that is not a number counting as inf)."""
    n, m = B.shape
    X = np.empty((n, m))
    z = np.empty(n)
    wx = np.empty(n)
    nbad = 0
    worst = -np.inf
    for c in range(m):
        for k in range(n):
            z[k] = B[q[k], c]
        for j in range(n):
            zj = z[j]
            for r in range(l_ptr[j], l_ptr[j + 1]):
                z[l_row[r]] -= l_val[r] * zj
        for j in range(n - 1, -1, -1):
            zj = z[j] / u_diag[j]
            z[j] = zj
            for p in range(u_ptr[j], u_ptr[j + 1]):
                z[u_row[p]] -= u_val[p] * zj
        for k in range(n):
            X[q[k], c] = z[k]
        for i in range(n):
            wx[i] = 0.0
        for jj in range(n):
            xj = X[jj, c]
            for p in range(w_ptr[jj], w_ptr[jj + 1]):
                wx[w_row[p]] += w_val[p] * xj
        res = 0.0
        size = 0.0
        finite = True
        for i in range(n):
            b = B[i, c]
            if not np.isfinite(b):
                finite = False
            bs = b / d[i]
            r = bs - wx[i] / d[i]
            res += r * r
            size += bs * bs
        res = np.sqrt(res)
        size = np.sqrt(size)
        if finite and not (res <= rtol * size):
            nbad += 1
            ratio = res / size
            if np.isnan(ratio):
                ratio = np.inf
            if ratio > worst:
                worst = ratio
    return X, nbad, worst


# ------------------------------------------------- sparse times dense (csc) ---
# scipy's csc_matvec / csc_matvecs written out: columns in order, each column's entries in stored order, y += a x.

@njit(**OPT)
def csc_mv(n_row, indptr, indices, data, X):
    """csc (n_row x len(indptr) - 1) @ X (columns x m), as scipy's csc_matvecs."""
    m = X.shape[1]
    Y = np.zeros((n_row, m))
    for j in range(len(indptr) - 1):
        for p in range(indptr[j], indptr[j + 1]):
            i = indices[p]
            a = data[p]
            for k in range(m):
                Y[i, k] += a * X[j, k]
    return Y


@njit(**OPT)
def csc_mv_cols(n_row, indptr, indices, data, cols, X):
    """(csc[:, cols]) @ X[cols], as scipy's column selection then csc_matvecs: the columns in the order given."""
    m = X.shape[1]
    Y = np.zeros((n_row, m))
    for c in range(len(cols)):
        j = cols[c]
        for p in range(indptr[j], indptr[j + 1]):
            i = indices[p]
            a = data[p]
            for k in range(m):
                Y[i, k] += a * X[j, k]
    return Y


@njit(**OPT)
def csc_mv1(n_row, indptr, indices, data, x):
    """csc @ x (one vector), as scipy's csc_matvec."""
    y = np.zeros(n_row)
    for j in range(len(indptr) - 1):
        for p in range(indptr[j], indptr[j + 1]):
            y[indices[p]] += data[p] * x[j]
    return y
