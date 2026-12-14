"""Derived quantities (§4) and small networks (§3) joined to the compiled fluxes: one reading order, values, rates.

- Reading order: derived quantities and blocks are nodes of one graph.  A
  derived quantity reads cells, inputs and other derived quantities; a block
  reads its inputs and the gates of its ``as: derived`` outputs and produces
  those outputs.  A cycle through a block is reported with every name on it
  (cycles of derived quantities alone are reported by ``derived``).
- Slots: a derived quantity has a slot after the cells and the outside inputs
  (numbered by name), so a flux, a gate or another derived quantity reads it
  like any value.
- Absent cells (§1.3): in a weighted sum (``vars``) a summand reading an absent
  value contributes its own ``when_absent`` (0.0 when not written) and the other
  summands count as usual.  When every summand is absent, a gate (an output
  gate of a block) takes its ``when_absent`` (default 0.0, inv_hill 1.0), as
  every gate does.  A derived quantity's ``product`` item or formula (§4) and a
  block input (§3 point 4) reading an absent value stop: the value is nan and
  marked, and ``guard`` stops the walk by name (file:line, which block or
  quantity, which cell), whether one summand or all of them are absent.
- Rates of block outputs (§3 point 3): ``rate_per_h`` adds the output to the
  cell's rate (``space: physical`` on a log / log_capacity cell: times e^-u;
  ``rate_unit: per_year``: / 8766); ``target_equilibrium`` adds
  (output - u) / tau_h, and with ``space: physical`` on a log / log_capacity cell
  (ln(output) - u) / tau_h (§2.1 point 4, the same words).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import numpy as np

from . import curves, expr
from .algebra_batch import ExprRun
from .derived import DerivedSchema, check_derived, cycle_problems, dependency_order
from .flux_schema import Factor, FluxSchema
from .names import Place
from .neural import Block, NeuralSchema, check_neural, forward
from .problems import Problem
from .schema import FREE, NONNEG, UNIT, Schema
from .yaml_load import Tree, YMap, YSeq, where_join

HOURS_PER_YEAR = 8766.0   # 约定 0.4 (the same calendar number as flux_compile)
DOMAIN_CODE = {None: 0, FREE: 0, NONNEG: 1, UNIT: 2}
# Why reading an absent cell stops (shown in the stop message).
ABSENT_DERIVED = "约定 4：代数量输入读到 absent 的 log 格时停下报错"
ABSENT_BLOCK = "约定 3 第 4 条：小网络输入读到 absent 的 log 格时报错停下"


@dataclass
class AlgebraSchema:
    derived: DerivedSchema
    neural: NeuralSchema
    order: list[str]                     # node keys: a derived name, or "nn:" + block_id
    producer: dict[str, str]             # derived name -> node key that gives it
    problems: list[Problem] = field(default_factory=list)

    def inputs(self) -> set[str]:
        """Outside inputs (bg.*, input.*) read by any derived quantity or block."""
        out = {n for d in self.derived.entries.values() for n, k in d.kinds if k == "input"}
        for b in self.neural.blocks:
            out |= {p.name for p in b.input_reads() + b.gate_reads(("rate_per_h", "target_equilibrium", "derived"))
                    if p.kind == "input"}
        return out


def has_algebra(tree: Tree) -> bool:
    return any(isinstance(doc, YMap) and "disease_id" not in doc and ("derived" in doc or "neural_blocks" in doc)
               for doc in tree.docs.values())


def check_algebra(tree: Tree, s: Schema, fs: FluxSchema) -> AlgebraSchema:
    ds = check_derived(tree, s, fs)
    ns = check_neural(tree, s, fs)
    problems = list(ds.problems) + list(ns.problems)
    listed = _listed_names(tree)
    producer = {name: name for name in ds.entries}
    labels: dict[str, tuple[str, Place]] = {name: (name, d.place) for name, d in ds.entries.items()}
    for b in ns.blocks:
        key = "nn:" + b.block_id
        labels[key] = (f"小网络 {b.block_id}", b.place)
        for o in b.outputs:
            if o.as_ != "derived":
                continue
            if o.var in listed or o.var in producer:
                other = listed.get(o.var) or labels[producer[o.var]][1]
                problems.append(Problem(o.place.file, o.place.line, o.place.where,
                                        f"名字 {o.var} 重复（另一处在 {other.text()}）"))
            else:
                producer[o.var] = key
    deps: dict[str, tuple[str, ...]] = {}
    for name, d in ds.entries.items():
        deps[name] = tuple(producer[n] for n, k in d.kinds if k == "derived" and n in producer)
    for b in ns.blocks:
        reads = b.input_reads() + b.gate_reads(("derived",))
        deps["nn:" + b.block_id] = tuple(producer[p.name] for p in reads if p.kind == "derived" and p.name in producer)
    order, cycles = dependency_order(deps)
    problems += cycle_problems([c for c in cycles if any(k.startswith("nn:") for k in c)], deps, labels)
    return AlgebraSchema(ds, ns, order, producer, problems)


def _listed_names(tree: Tree) -> dict[str, Place]:
    """Names written in any ``derived`` list (first place), for duplicates against block outputs."""
    out: dict[str, Place] = {}
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        seq = doc.get("derived") if isinstance(doc, YMap) else None
        for i, item in enumerate(seq if isinstance(seq, YSeq) else ()):
            if isinstance(item, YMap) and isinstance(item.get("name"), str):
                out.setdefault(item["name"], Place(display, item.line, where_join("derived", i)))
    return out


# ---------------------------------------------------------------- program ---

@dataclass(frozen=True)
class CFactor:
    """A factor on slots: curve(sum of weight * transform(value[slot])); curve None = the sum itself.

    Each part is (slot, weight, transform, params, contribution while the slot is absent)."""
    parts: tuple[tuple[int, float, str | None, tuple[float, ...], float], ...]
    curve: str | None
    params: tuple[float, ...]
    absent_value: float | None           # gates: the value when a part reads an absent value
    place: Place


@dataclass(frozen=True, eq=False)
class Node:
    kind: str                            # "expr" / "product" / "block"
    name: str                            # derived name, or block_id
    place: Place
    slot: int = -1                       # derived quantity's slot
    tape: expr.Tape | None = None
    loads: tuple[tuple[str, int], ...] = ()
    factors: tuple[CFactor, ...] = ()    # product factors, or block inputs
    block: Block | None = None
    derived_out: tuple[tuple[int, int, tuple[CFactor, ...]], ...] = ()   # (unit k, slot, gates)


@dataclass(frozen=True)
class CellOut:
    """A block output that writes a cell's rate."""
    node: int                            # index into Program.nodes
    unit: int                            # which last-layer unit
    cell: int
    equilibrium: bool
    log_physical: bool                   # space physical on a log / log_capacity cell
    rate: float                          # 1.0 or 1 / 8766
    tau: float                           # nan unless equilibrium
    gates: tuple[CFactor, ...]
    place: Place


@dataclass(eq=False)
class Program:
    derived: tuple[str, ...]             # in slot order (by name)
    first_slot: int                      # slot of derived[0]
    places: tuple[Place, ...]            # of each derived quantity
    domain: np.ndarray                   # int8 per derived: 0 none / free, 1 >= 0, 2 in [0, 1]
    nodes: tuple[Node, ...]              # reading order
    cell_outs: tuple[CellOut, ...]

    def digest_bytes(self) -> bytes:
        h = hashlib.sha256()
        h.update(repr((self.derived, self.first_slot, self.places)).encode("utf-8"))
        h.update(self.domain.tobytes())
        for n in self.nodes:
            h.update(repr((n.kind, n.name, n.place, n.slot, n.loads, n.factors, n.derived_out,
                           None if n.tape is None else n.tape.steps)).encode("utf-8"))
            if n.block is not None:
                for layer in n.block.layers:
                    for a in (layer.weights, layer.bias, layer.gate_weights, layer.gate_bias):
                        h.update(b"-" if a is None else repr(a.shape).encode() + a.tobytes())
                    h.update(repr((layer.activation, layer.residual, layer.place)).encode("utf-8"))
        h.update(repr(self.cell_outs).encode("utf-8"))
        return h.digest()


def _cfactor(f: Factor, slot: dict[str, int], gate: bool) -> CFactor:
    absent = None
    if gate:
        absent = f.when_absent if f.when_absent is not None else (
            1.0 if f.curve in curves.ABSENT_GATE_DEFAULT_ONE else 0.0)
    parts = tuple((slot[p.name], float(p.weight), p.curve, tuple(p.params),
                   0.0 if p.when_absent is None else float(p.when_absent)) for p in f.parts)
    return CFactor(parts, f.curve, tuple(f.params), absent, f.place)


def compile_program(alg: AlgebraSchema, s: Schema, slot: dict[str, int], derived: tuple[str, ...],
                    first_slot: int) -> Program:
    nodes: list[Node] = []
    outs: list[CellOut] = []
    blocks = {"nn:" + b.block_id: b for b in alg.neural.blocks}
    for key in alg.order:
        if key in blocks:
            b = blocks[key]
            inputs = tuple(_cfactor(Factor(i.parts, i.curve, i.params, None, 1.0, i.place), slot, False)
                           for i in b.inputs)
            dout = tuple((k, slot[o.var], tuple(_cfactor(g, slot, True) for g in o.gates))
                         for k, o in enumerate(b.outputs) if o.as_ == "derived")
            nodes.append(Node("block", b.block_id, b.place, factors=inputs, block=b, derived_out=dout))
            for k, o in enumerate(b.outputs):
                if o.as_ == "derived":
                    continue
                logtype = s.cells[o.var].scale in ("log", "log_capacity")
                outs.append(CellOut(len(nodes) - 1, k, slot[o.var], o.as_ == "target_equilibrium",
                                    o.space == "physical" and logtype, 1.0 / HOURS_PER_YEAR if o.per_year else 1.0,
                                    float(o.tau_h) if o.tau_h is not None else float("nan"),
                                    tuple(_cfactor(g, slot, True) for g in o.gates), o.place))
            continue
        d = alg.derived.entries[key]
        if d.tape is not None:
            nodes.append(Node("expr", d.name, d.place, slot=slot[d.name], tape=d.tape,
                              loads=tuple((n, slot[n]) for n in d.tape.names)))
        else:
            nodes.append(Node("product", d.name, d.place, slot=slot[d.name],
                              factors=tuple(_cfactor(f, slot, False) for f in d.product)))
    places, domain = [], []
    by_name = {o.var: o for b in alg.neural.blocks for o in b.outputs if o.as_ == "derived"}
    for name in derived:
        src = alg.derived.entries.get(name) or by_name[name]
        places.append(src.place)
        domain.append(DOMAIN_CODE[src.domain])
    return Program(derived, first_slot, tuple(places), np.array(domain, dtype=np.int8), tuple(nodes), tuple(outs))


# ------------------------------------------------------------ evaluation ---

@dataclass
class AlgEval:
    v: np.ndarray                        # every slot: cells, inputs, derived
    absent: np.ndarray                   # bool per slot (derived: read an absent value)
    regs: dict[int, list]                # expr node -> tape registers
    factor_in: dict[tuple, float]        # (node, factor k) or ("out", i, gate k) -> curve input
    factor_val: dict[tuple, float]
    z: dict[int, np.ndarray]             # block node -> input vector
    h: dict[int, np.ndarray]             # block node -> last layer
    gate: dict[tuple, float]             # (node, unit) -> product of that output's gates
    out_value: np.ndarray                # per CellOut: output * gates
    out_rate: np.ndarray                 # per CellOut: contribution to the cell's rate (stored units / h)
    bad_curves: list[tuple[str, Place, str, float, str]]   # (who, place, curve, input, source)
    absent_reads: list[tuple[str, Place, str, str]]         # (who, place, absent name, why it stops)
    absent_keys: set = field(default_factory=set)          # gates that took their absent value
    runs: dict = field(default_factory=dict)               # id(ExprRun) -> (registers, formulas that read absent)
    plan: list = field(default_factory=list)               # the evaluator's reading plan these values came from


class Evaluator:
    def __init__(self, c, batch: bool = True):
        """``batch``: consecutive formulas as one numpy block (``algebra_batch``); False reads every tape step by
        step (the reference the block is checked against)."""
        self.c, self.p = c, c.algebra
        self.names = tuple(c.cells) + tuple(c.inputs) + tuple(c.derived)
        self.plan: list = []                 # ("run", ExprRun) for consecutive expr nodes, else ("node", i)
        run: list = []
        for i, node in enumerate(self.p.nodes):
            if batch and node.kind == "expr":
                run.append((i, node))
                continue
            if run:
                self.plan.append(("run", ExprRun(run, self.p.first_slot)))
                run = []
            self.plan.append(("node", i))
        if run:
            self.plan.append(("run", ExprRun(run, self.p.first_slot)))

    def factor(self, f: CFactor, v, absent, key, ev: AlgEval, who: str, strict: str | None = None
               ) -> tuple[float, bool]:
        """(value, read something absent and stopped).  A gate: an absent part contributes its when_absent, all
        parts absent take the gate's absent value.  ``strict`` (the reason: a derived ``product`` item, 约定 4; a
        block input, 约定 3 第 4 条): any absent part is marked."""
        hit = [s for s, *_ in f.parts if absent[s]]
        if strict and hit:
            ev.absent_reads.append((who, f.place, self.names[hit[0]], strict))
            return np.nan, True
        if len(hit) == len(f.parts) and f.absent_value is not None:
            ev.factor_in[key], ev.factor_val[key] = np.nan, f.absent_value
            ev.absent_keys.add(key)
            return f.absent_value, False
        total = 0.0
        for s, w, cname, params, when_absent in f.parts:
            if absent[s]:
                total += when_absent
                continue
            x = float(v[s])
            if cname is not None:
                self.domain(ev, who, f.place, cname, x, params, self.names[s])
                x = expr._one(cname, x, params)
            total += w * x
        value = total
        if f.curve is not None:
            self.domain(ev, who, f.place, f.curve, total, f.params, "、".join(self.names[s] for s, *_ in f.parts))
            value = expr._one(f.curve, total, f.params)
        ev.factor_in[key], ev.factor_val[key] = total, value
        return value, False

    @staticmethod
    def domain(ev: AlgEval, who: str, place: Place, cname: str, x: float, params, source: str) -> None:
        if cname in curves.DOMAIN_WORDS and curves.domain_bad(cname, np.array([x]), np.array([params]))[0]:
            ev.bad_curves.append((who, place, cname, x, source))

    def evaluate(self, v: np.ndarray, absent: np.ndarray) -> AlgEval:
        p = self.p
        d = len(p.derived)
        v = np.concatenate([v, np.full(d, np.nan)])
        absent = np.concatenate([absent, np.zeros(d, dtype=bool)])
        ev = AlgEval(v, absent, {}, {}, {}, {}, {}, {}, np.zeros(len(p.cell_outs)), np.zeros(len(p.cell_outs)), [], [])
        ev.plan = self.plan
        for what, i in self.plan:
            if what == "run":
                self.run_block(i, v, absent, ev)
                continue
            node = p.nodes[i]
            if node.kind == "expr":
                hit = [n for n, s in node.loads if absent[s]]
                if hit:
                    ev.absent_reads.append((node.name, node.place, hit[0], ABSENT_DERIVED))
                    v[node.slot], absent[node.slot] = np.nan, True
                    continue
                read = dict((n, float(v[s])) for n, s in node.loads).__getitem__
                value, regs = expr.evaluate(node.tape, read)
                ev.regs[i] = regs
                for cname, x, row in expr.curve_inputs(node.tape, regs):
                    self.domain(ev, node.name, node.place, cname, x, row, "式子里")
                for fname, x in expr.math_inputs(node.tape, regs):
                    if expr.math_domain_bad(fname, x):
                        ev.bad_curves.append((node.name, node.place, fname, x, "式子里"))
                v[node.slot] = value
            elif node.kind == "product":
                value, marked = 1.0, False
                for k, f in enumerate(node.factors):
                    fv, m = self.factor(f, v, absent, (i, k), ev, node.name, strict=ABSENT_DERIVED)
                    value, marked = value * fv, marked or m
                v[node.slot], absent[node.slot] = (np.nan, True) if marked else (value, False)
            else:
                self.block(i, node, v, absent, ev)
        for j, o in enumerate(p.cell_outs):
            value = self.output(o.node, o.unit, o.gates, ("out", j), v, absent, ev)
            ev.out_value[j] = value
        return ev

    def run_block(self, run: ExprRun, v, absent, ev: AlgEval) -> None:
        """A run of consecutive formulas at once; the same values, marks and reports as reading them one by one."""
        skip = run.absent_nodes(absent)
        R = run.values(v)
        ev.runs[id(run)] = (R, skip)
        v[run.slots] = R[run.roots]
        if skip.any():
            for k in np.flatnonzero(skip).tolist():
                node = run.nodes[k]
                absent[node.slot] = True
                v[node.slot] = np.nan
            for k in np.flatnonzero(skip).tolist():
                node = run.nodes[k]
                hit = [n for n, s in node.loads if absent[s]]
                ev.absent_reads.append((node.name, node.place, hit[0], ABSENT_DERIVED))
        for k, kind, g, name, x, row in run.bad_inputs(R, skip):
            ev.bad_curves.append((run.nodes[k].name, run.nodes[k].place, name, x, "式子里"))

    def block(self, i: int, node: Node, v, absent, ev: AlgEval) -> None:
        z, marked = np.empty(len(node.factors)), False
        for k, f in enumerate(node.factors):
            z[k], m = self.factor(f, v, absent, (i, k), ev, f"小网络 {node.name}", strict=ABSENT_BLOCK)
            marked = marked or m
        ev.z[i] = z
        ev.h[i] = np.full(len(node.block.outputs), np.nan) if marked else forward(node.block, z)
        for k, slot, gates in node.derived_out:
            if marked:
                v[slot], absent[slot] = np.nan, True
                continue
            v[slot] = self.output(i, k, gates, (i, "out", k), v, absent, ev)

    def output(self, i: int, k: int, gates, key, v, absent, ev: AlgEval) -> float:
        g = 1.0
        for m, f in enumerate(gates):
            g *= self.factor(f, v, absent, key + (m,), ev, f"小网络 {self.p.nodes[i].name} 的输出")[0]
        ev.gate[(i, k)] = g
        return float(ev.h[i][k]) * g

    def rates(self, y: np.ndarray, ev: AlgEval) -> np.ndarray:
        """Every block output's contribution to its cell's rate, summed per cell."""
        p = self.p
        dy = np.zeros(len(y))
        with np.errstate(all="ignore"):
            for j, o in enumerate(p.cell_outs):
                u, out = y[o.cell], ev.out_value[j]
                if o.equilibrium:
                    target = np.log(out) if o.log_physical else out
                    r = (target - u) / o.tau * o.rate
                else:
                    r = out * o.rate * (np.exp(-u) if o.log_physical else 1.0)
                ev.out_rate[j] = r
                dy[o.cell] += r
        return dy


# --------------------------------------------------------------- sparsity ---

def dependencies(c, inputs: bool = False) -> tuple[dict[int, np.ndarray], list[np.ndarray]]:
    """(cells each derived slot reads, transitively; cells each CellOut reads), sorted index arrays; with
    ``inputs`` the outside inputs read (slots c.n .. first derived slot) are listed with the cells."""
    deps, block_cells, cells_of = _deps(c, inputs)
    out = [np.array(sorted(block_cells[o.node] | cells_of(s for f in o.gates for s, *_ in f.parts)), dtype=np.int64)
           for o in c.algebra.cell_outs]
    return {k: np.array(sorted(v), dtype=np.int64) for k, v in deps.items()}, out


def _deps(c, inputs: bool = False):
    n, p = c.n, c.algebra
    deps: dict[int, set[int]] = {}       # derived slot -> cells (and, with ``inputs``, inputs) it reads, transitively
    own = p.first_slot if inputs else n   # slots below this are read directly

    def cells_of(slots) -> set[int]:
        out: set[int] = set()
        for s in slots:
            if s < own:
                out.add(s)
            elif s >= p.first_slot:
                out |= deps.get(s, set())
        return out

    block_cells: dict[int, set[int]] = {}
    for i, node in enumerate(p.nodes):
        if node.kind == "expr":
            deps[node.slot] = cells_of(s for _, s in node.loads)
        elif node.kind == "product":
            deps[node.slot] = cells_of(s for f in node.factors for s, *_ in f.parts)
        else:
            block_cells[i] = cells_of(s for f in node.factors for s, *_ in f.parts)
            for _, slot, gates in node.derived_out:
                deps[slot] = block_cells[i] | cells_of(s for f in gates for s, *_ in f.parts)
    return deps, block_cells, cells_of


def sparsity(c) -> tuple[np.ndarray, np.ndarray]:
    """(row, col) of every Jacobian entry that can be non-zero, through derived quantities and blocks."""
    n, p = c.n, c.algebra
    deps, block_cells, cells_of = _deps(c)
    reads_by_flux: dict[int, set[int]] = {}
    for factor, slot in zip(c.p_factor.tolist(), c.p_slot.tolist()):
        reads_by_flux.setdefault(int(c.f_flux[factor]), set()).update(cells_of((slot,)))
    for j, slot in enumerate(c.x_base_slot.tolist()):
        if slot >= 0:
            reads_by_flux.setdefault(j, set()).update(cells_of((slot,)))
    pairs = {(i, i) for i in range(n)}
    for j, cell in zip(c.k_flux.tolist(), c.k_cell.tolist()):
        pairs.update((cell, col) for col in reads_by_flux.get(j, ()))
        if c.x_role[j] == 3:   # target_equilibrium reads its own target
            pairs.add((cell, int(c.x_target[j])))
    for o in p.cell_outs:
        cols = block_cells[o.node] | cells_of(s for f in o.gates for s, *_ in f.parts)
        pairs.update((o.cell, col) for col in cols)
    ordered = sorted(pairs)
    return (np.array([r for r, _ in ordered], dtype=np.int64), np.array([col for _, col in ordered], dtype=np.int64))


# ------------------------------------------------------------------ guard ---

def problems_at(c, ev: AlgEval, t: float, present: np.ndarray) -> list[Problem]:
    """Derived values not finite or outside their category's domain, curves outside their domain, absent reads."""
    out: list[Problem] = []
    p = c.algebra
    vals = ev.v[p.first_slot:p.first_slot + len(p.derived)]
    marked = ev.absent[p.first_slot:p.first_slot + len(p.derived)]
    for k, name in enumerate(p.derived):
        x, place = float(vals[k]), p.places[k]
        if marked[k]:
            continue
        if not np.isfinite(x):
            out.append(Problem(place.file, place.line, name, f"t = {t:.10g} h: 代数量 {name} 成了 {x!r}，不是有限数"))
        elif p.domain[k] == 1 and x < 0:
            out.append(Problem(place.file, place.line, name, f"t = {t:.10g} h: 代数量 {name} = {x:.6g}，出了不为负的范围"))
        elif p.domain[k] == 2 and not 0 <= x <= 1:
            out.append(Problem(place.file, place.line, name, f"t = {t:.10g} h: 代数量 {name} = {x:.6g}，出了 0 到 1 的范围"))
    for who, place, name, why in ev.absent_reads:
        out.append(Problem(place.file, place.line, place.where,
                           f"t = {t:.10g} h: {who} 读的 {name} 现在不在（absent）；{why}"))
    for who, place, cname, x, source in ev.bad_curves:
        words = curves.DOMAIN_WORDS.get(cname) or expr.MATH_DOMAIN_WORDS[cname]
        out.append(Problem(place.file, place.line, place.where,
                           f"t = {t:.10g} h: {who}: {words}，读到 {x:.6g}（来自 {source}）"))
    for j, o in enumerate(p.cell_outs):
        value, rate = ev.out_value[j], ev.out_rate[j]
        if not present[o.cell]:
            continue
        if o.equilibrium and o.log_physical and not value > 0:
            out.append(Problem(o.place.file, o.place.line, o.place.where,
                               f"t = {t:.10g} h: space: physical 的平衡目标要 > 0（约定 2.1 第 4 条），小网络给的是 {value:.6g}"))
        elif not np.isfinite(rate):
            out.append(Problem(o.place.file, o.place.line, o.place.where,
                               f"t = {t:.10g} h: 小网络输出写到格的速率成了 {float(rate)!r}，不是有限数"))
    return out


def pushers(c, ev: AlgEval, cell: int, sign: int) -> list[str]:
    """Block outputs pushing ``cell`` with the given sign (or not finite), as text."""
    out = []
    for j, o in enumerate(c.algebra.cell_outs):
        r = ev.out_rate[j]
        if o.cell == cell and (np.sign(r) == sign or not np.isfinite(r)):
            out.append((-abs(r) if np.isfinite(r) else -np.inf, j,
                        f"{o.place.text()} {o.place.where}（小网络，{r:.6g}/h）"))
    return [text for *_, text in sorted(out)]
