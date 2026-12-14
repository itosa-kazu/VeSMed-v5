"""Consecutive derived-quantity formulas (§4) evaluated as one block: numpy over all their tapes at once.

``algebra.Evaluator`` read each formula's tape step by step in Python (one numpy scalar per step); a model with a
few dozen formulas spent most of a right-hand side there.  Here a run of formulas that follow each other in the
reading order is compiled once into one register file: every tape step is one register, steps are grouped by
their depth (all operands computed in an earlier group) and by operation, and each group is one numpy call over
its registers.  The operations are the same elementwise operations on the same numbers (``curves.apply`` for the
curves, as ``expr._one`` does), so the values are the step-by-step ones.

The gradient (``rows``) is the reverse sweep of ``expr.gradient`` done for all formulas at once: a tape is a
tree (every register but the last is read by exactly one step), so each register's adjoint is its reader's
adjoint times the reader's local slope, computed reader-depth by reader-depth with the same products
``expr.gradient`` forms; a register whose reader's adjoint is 0 gets 0 (``expr.gradient`` skips it).  Leaves are
the names read; a name produced by an earlier formula of the run is chained through that formula's row, in the
order ``jacobian.derived_rows`` adds them.  Nothing here is a model number.
"""
from __future__ import annotations

import numpy as np

from . import curves, expr

ARITH = {"add": np.add, "sub": np.subtract, "mul": np.multiply, "div": np.divide, "pow": np.power}
MATH = {"abs": np.abs, "log10": np.log10, "sqrt": np.sqrt}


class ExprRun:
    def __init__(self, items, first_derived: int):
        """``items``: [(node index, Node)] of consecutive expr nodes, in reading order."""
        self.index = [i for i, _ in items]
        self.nodes = [n for _, n in items]
        k_of_slot = {n.slot: k for k, (_, n) in enumerate(items)}
        off, roots, op, a, b, extra, owner = [], [], [], [], [], [], []
        R0, const = [], []
        ext_reg, ext_slot, ext_node = [], [], []
        self.leaves: list[list[tuple[int, int, int]]] = []     # per node: (register, slot, producer k or -1)
        for k, (_, node) in enumerate(items):
            base = len(op)
            off.append(base)
            slots = dict(node.loads)
            leaves = []
            for r, step in enumerate(node.tape.steps):
                g = base + r
                kind = step[0]
                owner.append(k)
                const.append(node.tape.const[r])
                R0.append(np.nan)
                if kind == "const":
                    op.append("const"); a.append(-1); b.append(-1); extra.append(None)
                    R0[g] = np.float64(step[1])
                elif kind == "load":
                    s = slots[step[1]]
                    if s in k_of_slot and k_of_slot[s] < k:
                        j = k_of_slot[s]
                        op.append("copy"); a.append(roots[j]); b.append(-1); extra.append(None)
                        leaves.append((g, s, j))
                    else:
                        op.append("load"); a.append(-1); b.append(-1); extra.append(None)
                        ext_reg.append(g); ext_slot.append(s); ext_node.append(k)
                        leaves.append((g, s, -1))
                elif kind in ("neg",):
                    op.append(kind); a.append(base + step[1]); b.append(-1); extra.append(None)
                elif kind == "math":
                    op.append("math"); a.append(base + step[2]); b.append(-1); extra.append(step[1])
                elif kind == "curve":
                    op.append("curve"); a.append(base + step[2]); b.append(-1); extra.append((step[1], step[3]))
                else:
                    op.append(kind); a.append(base + step[1]); b.append(base + step[2]); extra.append(None)
            roots.append(base + len(node.tape.steps) - 1)
            self.leaves.append(leaves)
        n = len(op)
        self.n_reg, self.off, self.roots = n, np.array(off), np.array(roots, dtype=np.int64)
        self.op, self.a, self.b, self.extra, self.owner = op, np.array(a), np.array(b), extra, np.array(owner)
        self.const = np.array(const, dtype=bool)
        self.R0 = np.array(R0, dtype=float)
        self.ext_reg, self.ext_slot = np.array(ext_reg, dtype=np.int64), np.array(ext_slot, dtype=np.int64)
        self.ext_node = np.array(ext_node, dtype=np.int64)
        self.slots = np.array([nd.slot for nd in self.nodes], dtype=np.int64)
        self.first_derived = first_derived
        # depth: loads and constants 0, a step one more than its deepest operand (a copy one more than its formula)
        depth = np.zeros(n, dtype=np.int64)
        for g in range(n):
            if op[g] in ("const", "load"):
                continue
            depth[g] = 1 + max(depth[a[g]], depth[b[g]] if b[g] >= 0 else 0)
        self.groups = self._forward_groups(depth)
        self._down(depth)
        self._domain()

    # ------------------------------------------------------------ forward ---
    def _forward_groups(self, depth):
        groups = []
        for dep in range(1, int(depth.max()) + 1 if self.n_reg else 1):
            at = np.flatnonzero(depth == dep)
            keys: dict = {}
            for g in at.tolist():
                o, e = self.op[g], self.extra[g]
                key = (o, e[0] if o == "curve" else e)
                keys.setdefault(key, []).append(g)
            for (o, e), regs in keys.items():
                out = np.array(regs, dtype=np.int64)
                if o == "curve":
                    rows = np.array([self.extra[g][1] for g in regs], dtype=float)
                    groups.append((3, e, out, self.a[out], rows))
                elif o == "math":
                    groups.append((1, MATH[e], out, self.a[out], None))
                elif o == "neg":
                    groups.append((1, np.negative, out, self.a[out], None))
                elif o == "copy":
                    groups.append((0, None, out, self.a[out], None))
                else:
                    groups.append((2, ARITH[o], out, self.a[out], self.b[out]))
        return groups

    def values(self, v: np.ndarray) -> np.ndarray:
        """Every register (as ``expr.evaluate`` gives them, formula after formula), reading v by slot; the
        formulas' own values are written into v as they are reached (a later formula reads them by copy)."""
        R = self.R0.copy()
        R[self.ext_reg] = v[self.ext_slot]
        with np.errstate(all="ignore"):
            for kind, fn, out, a, b in self.groups:
                if kind == 2:
                    R[out] = fn(R[a], R[b])
                elif kind == 1:
                    R[out] = fn(R[a])
                elif kind == 3:
                    R[out] = curves.apply(fn, R[a], b)
                else:
                    R[out] = R[a]
        return R

    def absent_nodes(self, absent: np.ndarray) -> np.ndarray:
        """Formulas that read an absent value, directly or through an earlier formula of the run."""
        hit = np.zeros(len(self.nodes), dtype=bool)
        ext = absent[self.ext_slot]
        if not ext.any():
            return hit
        hit[self.ext_node[ext]] = True
        for k, leaves in enumerate(self.leaves):
            if not hit[k] and any(j >= 0 and hit[j] for _, _, j in leaves):
                hit[k] = True
        return hit

    # ------------------------------------------------------------- domain ---
    def _domain(self) -> None:
        """Curve and built-in steps whose input has a stated domain, in each formula's report order."""
        self.dom = []
        for g in range(self.n_reg):
            o, e = self.op[g], self.extra[g]
            if o == "curve" and e[0] in curves.DOMAIN_WORDS:
                self.dom.append((g, "curve", e[0], e[1]))
            elif o == "math" and e in expr.MATH_DOMAIN_WORDS:
                self.dom.append((g, "math", e, None))
        by = {}
        for g, kind, name, row in self.dom:
            by.setdefault((kind, name), []).append((g, row))
        self.dom_groups = []
        for (kind, name), items in by.items():
            regs = np.array([g for g, _ in items], dtype=np.int64)
            rows = np.array([r for _, r in items], dtype=float) if kind == "curve" else None
            self.dom_groups.append((kind, name, regs, self.a[regs], rows))

    def bad_inputs(self, R: np.ndarray, skip: np.ndarray) -> list[tuple[int, int, int, str, float, tuple | None]]:
        """(formula k, 0 curve / 1 built-in, register, name, input, params) of every out-of-domain input, formulas
        in ``skip`` (read an absent value) left out; sorted as ``algebra.Evaluator`` reports them."""
        out = []
        for kind, name, regs, a, rows in self.dom_groups:
            x = R[a]
            if kind == "curve":
                bad = curves.domain_bad(name, x, rows)
            else:
                bad = ~(x > 0) if name == "log10" else ~(x >= 0)
            for q in np.flatnonzero(bad).tolist():
                g = int(regs[q])
                k = int(self.owner[g])
                if not skip[k]:
                    out.append((k, 0 if kind == "curve" else 1, g, name, float(x[q]),
                                tuple(rows[q]) if rows is not None else None))
        return sorted(out, key=lambda e: e[:3])

    # ----------------------------------------------------------- gradient ---
    def _down(self, depth) -> None:
        """Groups of (reader, operand) pairs by the reader's distance from its formula's last register."""
        n = self.n_reg
        reader = np.full(n, -1, dtype=np.int64)
        pos = np.zeros(n, dtype=np.int64)
        for g in range(n):
            if self.op[g] in ("const", "load", "copy"):
                continue
            reader[self.a[g]], pos[self.a[g]] = g, 0
            if self.b[g] >= 0:
                reader[self.b[g]], pos[self.b[g]] = g, 1
        dist = np.full(n, -1, dtype=np.int64)
        dist[self.roots] = 0
        for g in range(n - 1, -1, -1):          # a reader comes after its operands
            if dist[g] < 0 and reader[g] >= 0 and dist[reader[g]] >= 0:
                dist[g] = dist[reader[g]] + 1
        self.down = []
        for dd in range(1, int(dist.max()) + 1 if n else 1):
            keys: dict = {}
            for g in np.flatnonzero(dist == dd).tolist():
                p = int(reader[g])
                if self.const[p]:                # expr.gradient skips constant registers: nothing below them reads a name
                    continue
                o = self.op[p]
                key = (o, int(pos[g]), self.extra[p][0] if o == "curve" else self.extra[p])
                keys.setdefault(key, []).append((g, p))
            for (o, side, e), pairs in keys.items():
                ch = np.array([g for g, _ in pairs], dtype=np.int64)
                par = np.array([p for _, p in pairs], dtype=np.int64)
                rows = np.array([self.extra[p][1] for _, p in pairs], dtype=float) if o == "curve" else None
                self.down.append((o, side, e, ch, par, self.a[par], self.b[par], rows))
        # leaves in the order expr.gradient meets them (last register first), grouped per formula and name
        self.leaf_plan = []
        for k, leaves in enumerate(self.leaves):
            names: dict = {}
            for g, s, j in sorted(leaves, key=lambda x: -x[0]):
                names.setdefault(s, (j, []))[1].append(g)
            plan = []
            for s, (j, regs) in names.items():
                plan.append((self.nodes[k].tape.steps[regs[0] - self.off[k]][1], s, j, regs))
            plan.sort(key=lambda x: x[0])        # by name, as expr.gradient returns them
            self.leaf_plan.append([(s, j, regs) for _, s, j, regs in plan])

    def adjoints(self, R: np.ndarray, slope) -> np.ndarray:
        """Every register's adjoint within its own formula (d last register / d register), ``expr.gradient``'s."""
        P = np.zeros(self.n_reg)
        P[self.roots] = 1.0
        with np.errstate(all="ignore"):
            for o, side, e, ch, par, a, b, rows in self.down:
                g = P[par]
                if o == "add":
                    d = g
                elif o == "sub":
                    d = g if side == 0 else 0.0 - g
                elif o == "neg":
                    d = 0.0 - g
                elif o == "mul":
                    d = g * (R[b] if side == 0 else R[a])
                elif o == "div":
                    d = g / R[b] if side == 0 else 0.0 - g * R[a] / (R[b] * R[b])
                elif o == "pow":
                    d = g * R[b] * R[a] ** (R[b] - 1.0) if side == 0 else g * R[par] * np.log(R[a])
                elif o == "math":
                    x = R[a]
                    d = g * (np.sign(x) if e == "abs" else 1.0 / (x * np.log(10.0)) if e == "log10" else 0.5 / np.sqrt(x))
                else:   # curve
                    d = g * slope(e, R[a], rows)
                P[ch] = np.where(g == 0.0, 0.0, d)
        return P

    def rows(self, R: np.ndarray, skip: np.ndarray, slope, width: int, G: dict) -> None:
        """G[slot] = d(formula) / d(cells, inputs) for every formula of the run (zeros where ``skip``), dense over
        ``width``; names from outside the run read ``G`` for derived slots and a unit row otherwise."""
        P = self.adjoints(R, slope)
        for k, plan in enumerate(self.leaf_plan):
            acc = np.zeros(width)
            if not skip[k]:
                for s, j, regs in plan:
                    d = 0.0
                    for g in regs:
                        if P[g] != 0.0:
                            d = d + float(P[g])
                    if d == 0.0:
                        continue
                    if s < width:
                        if np.isfinite(d):
                            acc[s] += d
                        else:
                            r = np.zeros(width)
                            r[s] = 1.0
                            acc += d * r
                    else:
                        row = G.get(s)
                        if row is not None:
                            acc += d * row
            G[int(self.slots[k])] = acc
