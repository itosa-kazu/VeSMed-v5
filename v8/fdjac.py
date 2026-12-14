"""Jacobian by grouped forward differences over the compiled sparsity pattern (DESIGN §4; batch 3 replaces it
with the analytic one).

Columns that share no row are perturbed together (greedy grouping in column
order, so the grouping is the same every run).  Each cell is perturbed toward
the inside of its own domain: a non-negative cell upward, a 0-to-1 cell toward
0.5, everything else upward.  (scipy's own difference steps along the sign of
the rate, which probes a cell decaying to 0 below 0, where e.g. hill has no
value.)

When the matrix at a predicted state is not finite (the prediction left some
curve's domain), the last finite matrix is handed back instead.  It only steers
the Newton iteration; the converged state is fixed by the right-hand side, and
an iterate outside a domain still makes Newton fail and scipy shrink the step.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

from .flux_compile import Compiled

REL_STEP = float(np.sqrt(np.finfo(float).eps))   # the usual forward-difference step: balances rounding and truncation


def groups(rows: np.ndarray, cols: np.ndarray, n: int) -> np.ndarray:
    """Group number of every column; two columns in one group never share a row."""
    by_col: list[list[int]] = [[] for _ in range(n)]
    for r, c in zip(rows.tolist(), cols.tolist()):
        by_col[c].append(r)
    used: list[set[int]] = []
    out = np.zeros(n, dtype=np.int64)
    for c in range(n):
        for g, taken in enumerate(used):
            if taken.isdisjoint(by_col[c]):
                taken.update(by_col[c])
                out[c] = g
                break
        else:
            used.append(set(by_col[c]))
            out[c] = len(used) - 1
    return out


class GroupedDifference:
    def __init__(self, c: Compiled, fun):
        self.fun, self.n = fun, c.n
        self.rows, self.cols = c.jac_rows, c.jac_cols
        self.group = groups(self.rows, self.cols, c.n)
        self.n_groups = int(self.group.max()) + 1 if c.n else 0
        self.members = [np.flatnonzero(self.group == g) for g in range(self.n_groups)]
        self.entries = [np.flatnonzero(self.group[self.cols] == g) for g in range(self.n_groups)]
        self.unit = (c.scale == 0) & (c.domain == 2)
        self.last_finite: sp.csc_matrix | None = None
        self.stale = 0   # times the last finite matrix was handed back

    def __call__(self, t: float, y: np.ndarray) -> sp.csc_matrix:
        f0 = self.fun(t, y)
        direction = np.where(self.unit & (y > 0.5), -1.0, 1.0)
        h = REL_STEP * np.maximum(1.0, np.abs(y)) * direction
        h = (y + h) - y                                  # the step actually representable in float64
        values = np.empty(len(self.rows))
        for members, entries in zip(self.members, self.entries):
            y1 = y.copy()
            y1[members] += h[members]
            df = self.fun(t, y1) - f0
            values[entries] = df[self.rows[entries]] / h[self.cols[entries]]
        J = sp.csc_matrix((values, (self.rows, self.cols)), shape=(self.n, self.n))
        if np.all(np.isfinite(values)):
            self.last_finite = J
            return J
        if self.last_finite is not None:   # the Newton matrix only steers Newton; the solution is set by f
            self.stale += 1
            return self.last_finite
        return J
