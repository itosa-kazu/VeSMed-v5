"""Compile checked fluxes into index arrays (sparse; numbered by name, independent of file order).

Layout (every array is plain numpy; the same input files give the same bytes):

- cells are numbered by name (code-point order); the outside inputs some flux
  reads (``bg.age_years``, background and treatment inputs) by name after them.
  A "slot" is a cell number, or ``len(cells) + input number``.
- a *part* is one summand ``weight * transform(slot)`` of a weighted sum (§2.2);
- a *factor* is a curve of the sum of its parts: a flux kernel, a gate, a gate
  on ``tau_h``, or one ``add_terms`` entry.  Kernels and gates multiply into a
  product group (one per flux, one more per ``tau_h`` with gates); add_terms
  sum into a sum group (one per target_equilibrium that has them);
- a *contribution* puts one flux's value into one cell's rate, with a sign
  (+1 / -1 / stoichiometry) and, for ``space: physical`` on a log-type cell,
  the conversion by e^-u (§1.1, 答问 5).

Fluxes are ordered by where they are written (file, line); cells and inputs by
name; nothing depends on dict or set order.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np

from . import curves
from .flux_schema import Factor, Flux, FluxSchema, Part, check_fluxes
from .names import Place
from .problems import Problem
from .schema import FREE, NONNEG, UNIT, Schema, check_tree
from .yaml_load import Tree, load_tree
from . import algebra

HOURS_PER_YEAR = 8766.0   # 约定 0.4: 1 year = 365.25 x 24 hours (calendar, not a model number)

SCALE_CODE = {"linear": 0, "log": 1, "log_capacity": 2, "signed": 3}
DOMAIN_CODE = {FREE: 0, NONNEG: 1, UNIT: 2}           # 0 = no bound
ROLE_CODE = {"production": 0, "clearance": 1, "signed_rate": 2, "target_equilibrium": 3, "transfer": 4}
KIND_KERNEL, KIND_GATE, KIND_TAU_GATE, KIND_ADD = 0, 1, 2, 3


@dataclass
class Compiled:
    cells: tuple[str, ...]
    inputs: tuple[str, ...]
    cell_places: tuple[Place, ...]
    scale: np.ndarray            # int8, SCALE_CODE
    domain: np.ndarray           # int8, DOMAIN_CODE (0 none, 1 >= 0, 2 in [0, 1])
    absent_log: np.ndarray       # bool: log cell with absent_by_default (has an absent state, §1.3)
    absent_zero: np.ndarray      # bool: linear cell with absent_by_default (starts at exactly 0.0)
    extinction: np.ndarray       # float: extinction_log, nan where not written
    # parts
    p_factor: np.ndarray
    p_slot: np.ndarray
    p_weight: np.ndarray
    p_curve: np.ndarray          # curves.CURVE_ID, -1 = the value itself
    p_params: np.ndarray
    # factors
    f_curve: np.ndarray
    f_params: np.ndarray
    f_kind: np.ndarray
    f_group: np.ndarray          # product group (kernel / gate / tau gate) or sum group (add term)
    f_flux: np.ndarray
    f_absent_value: np.ndarray   # value when any part reads an absent cell (§1.3)
    f_weight: np.ndarray         # add terms: weight; others 1.0
    # fluxes
    flux_places: tuple[Place, ...]
    x_role: np.ndarray
    x_target: np.ndarray         # -1 for transfer
    x_from: np.ndarray           # -1 unless transfer
    x_to: np.ndarray
    x_weight: np.ndarray         # nan for target_equilibrium
    x_physical: np.ndarray       # bool: space physical
    x_rate: np.ndarray           # 1.0, or 1/8766 for rate_unit per_year
    x_main: np.ndarray           # product group of kernel and gates
    x_tau: np.ndarray            # product group of tau gates, -1 if none
    x_tau_base: np.ndarray       # nan unless target_equilibrium
    x_base: np.ndarray           # nan unless base is a number
    x_base_slot: np.ndarray      # -1 unless base_from
    x_add: np.ndarray            # sum group, -1 if none
    # contributions
    k_flux: np.ndarray
    k_cell: np.ndarray
    k_coef: np.ndarray
    k_convert: np.ndarray        # bool: multiply by e^-u of the cell (physical space on log / log_capacity)
    n_products: int
    n_sums: int
    jac_rows: np.ndarray
    jac_cols: np.ndarray
    # batch 3: derived quantities (slots after the inputs, by name) and the program reading them
    derived: tuple[str, ...] = ()
    algebra: object = None       # algebra.Program, or None when the files have no derived / neural_blocks

    @property
    def n(self) -> int:
        return len(self.cells)

    def index(self) -> dict[str, int]:
        return {name: i for i, name in enumerate(self.cells)}

    def digest(self) -> str:
        """sha256 over every name, place and array byte (the compile fingerprint)."""
        h = hashlib.sha256()
        for f in fields(self):
            v = getattr(self, f.name)
            if f.name in ("derived", "algebra"):   # batch 3: absent from files without them (same digest as before)
                if v:
                    h.update(f.name.encode() + b"\0" + (v.digest_bytes() if f.name == "algebra" else repr(v).encode()))
                continue
            h.update(f.name.encode() + b"\0")
            if isinstance(v, np.ndarray):
                h.update(str(v.dtype).encode() + repr(v.shape).encode() + np.ascontiguousarray(v).tobytes())
            else:
                h.update(repr(v).encode("utf-8"))
        return h.hexdigest()


class _Builder:
    def __init__(self, s: Schema, fs: FluxSchema):
        self.s = s
        self.cells = tuple(sorted(s.cells))
        self.inputs = tuple(sorted({p.name for x in fs.fluxes for p in x.reads() if p.kind == "input"}))
        self.slot = {name: i for i, name in enumerate(self.cells)}
        self.slot.update({name: len(self.cells) + j for j, name in enumerate(self.inputs)})
        self.parts: list[tuple] = []
        self.factors: list[tuple] = []
        self.fluxes: list[tuple] = []
        self.contrib: list[tuple] = []
        self.n_products = 0
        self.n_sums = 0

    def part(self, factor_no: int, p: Part) -> None:
        curve = -1 if p.curve is None else curves.CURVE_ID[p.curve]
        params = p.params if p.params else (0.0,) * curves.WIDTH
        self.parts.append((factor_no, self.slot[p.name], p.weight, curve, params))

    def factor(self, f: Factor, kind: int, group: int, flux_no: int) -> None:
        if kind in (KIND_GATE, KIND_TAU_GATE):
            absent = f.when_absent if f.when_absent is not None else (
                1.0 if f.curve in curves.ABSENT_GATE_DEFAULT_ONE else 0.0)
        else:
            absent = 0.0     # a kernel or add term reading an absent cell gives 0 (§1.3)
        no = len(self.factors)
        self.factors.append((curves.CURVE_ID[f.curve], f.params, kind, group, flux_no, absent, f.weight))
        for p in f.parts:
            self.part(no, p)

    def group(self) -> int:
        self.n_products += 1
        return self.n_products - 1

    def flux(self, x: Flux) -> None:
        no = len(self.fluxes)
        main = self.group()
        if x.kernel is not None:
            self.factor(x.kernel, KIND_KERNEL, main, no)
        for g in x.gates:
            self.factor(g, KIND_GATE, main, no)
        tau = -1
        if x.tau_gates:
            tau = self.group()
            for g in x.tau_gates:
                self.factor(g, KIND_TAU_GATE, tau, no)
        add = -1
        if x.add_terms:
            add, self.n_sums = self.n_sums, self.n_sums + 1
            for a in x.add_terms:
                self.factor(a, KIND_ADD, add, no)
        cell = lambda name: -1 if name is None else self.slot[name]   # noqa: E731
        nan = float("nan")
        eq = x.role == "target_equilibrium"
        self.fluxes.append((
            x.place, ROLE_CODE[x.role], cell(x.target), cell(x.from_), cell(x.to),
            nan if x.weight is None else x.weight, x.space == "physical",
            1.0 / HOURS_PER_YEAR if x.per_year else 1.0, main, tau,
            x.tau_base if eq else nan, x.base if x.base is not None else nan,
            -1 if x.base_from is None else self.slot[x.base_from.name], add))
        if x.role == "transfer":
            ends = [(x.from_, -1.0), (x.to, x.stoichiometry)]
        else:
            ends = [(x.target, -1.0 if x.role == "clearance" else 1.0)]
        for name, coef in ends:
            logtype = self.s.cells[name].scale in ("log", "log_capacity")
            self.contrib.append((no, self.slot[name], coef, x.space == "physical" and logtype))


def compile_fluxes(s: Schema, fs: FluxSchema) -> Compiled:
    """Index arrays for every checked flux of ``fs`` (call only when there is no problem)."""
    b = _Builder(s, fs)
    for x in sorted(fs.fluxes, key=lambda x: (x.place.file, x.place.line or 0, x.place.where)):
        b.flux(x)
    cells = [s.cells[name] for name in b.cells]
    arr = lambda rows, i, dt: np.array([r[i] for r in rows], dtype=dt)   # noqa: E731
    params = lambda rows, i: np.array([r[i] for r in rows], dtype=float).reshape(len(rows), curves.WIDTH)  # noqa: E731
    P, F, X, K = b.parts, b.factors, b.fluxes, b.contrib
    c = Compiled(
        cells=b.cells, inputs=b.inputs, cell_places=tuple(cell.place for cell in cells),
        scale=np.array([SCALE_CODE[cell.scale] for cell in cells], dtype=np.int8),
        domain=np.array([DOMAIN_CODE[cell.domain] for cell in cells], dtype=np.int8),
        absent_log=np.array([cell.absent_by_default and cell.scale == "log" for cell in cells], dtype=bool),
        absent_zero=np.array([cell.absent_by_default and cell.scale == "linear" for cell in cells], dtype=bool),
        extinction=np.array([float("nan") if cell.extinction_log is None else float(cell.extinction_log)
                             for cell in cells], dtype=float),
        p_factor=arr(P, 0, np.int64), p_slot=arr(P, 1, np.int64), p_weight=arr(P, 2, float),
        p_curve=arr(P, 3, np.int64), p_params=params(P, 4),
        f_curve=arr(F, 0, np.int64), f_params=params(F, 1), f_kind=arr(F, 2, np.int8),
        f_group=arr(F, 3, np.int64), f_flux=arr(F, 4, np.int64), f_absent_value=arr(F, 5, float),
        f_weight=arr(F, 6, float),
        flux_places=tuple(r[0] for r in X), x_role=arr(X, 1, np.int8), x_target=arr(X, 2, np.int64),
        x_from=arr(X, 3, np.int64), x_to=arr(X, 4, np.int64), x_weight=arr(X, 5, float),
        x_physical=arr(X, 6, bool), x_rate=arr(X, 7, float), x_main=arr(X, 8, np.int64),
        x_tau=arr(X, 9, np.int64), x_tau_base=arr(X, 10, float), x_base=arr(X, 11, float),
        x_base_slot=arr(X, 12, np.int64), x_add=arr(X, 13, np.int64),
        k_flux=arr(K, 0, np.int64), k_cell=arr(K, 1, np.int64), k_coef=arr(K, 2, float),
        k_convert=arr(K, 3, bool), n_products=b.n_products, n_sums=b.n_sums,
        jac_rows=np.zeros(0, np.int64), jac_cols=np.zeros(0, np.int64))
    c.jac_rows, c.jac_cols = sparsity(c)
    return c


def sparsity(c: Compiled) -> tuple[np.ndarray, np.ndarray]:
    """(row, col) of every Jacobian entry that can be non-zero, sorted, without repeats.

    A cell's rate depends on every cell any of its fluxes reads, on itself (the
    diagonal, target_equilibrium's current value, the e^-u conversion), and on
    nothing else.
    """
    n = c.n
    reads_by_flux: dict[int, set[int]] = {}
    for factor, slot in zip(c.p_factor.tolist(), c.p_slot.tolist()):
        if slot < n:
            reads_by_flux.setdefault(int(c.f_flux[factor]), set()).add(slot)
    for j, slot in enumerate(c.x_base_slot.tolist()):
        if 0 <= slot < n:
            reads_by_flux.setdefault(j, set()).add(slot)
    pairs = {(i, i) for i in range(n)}
    for j, cell in zip(c.k_flux.tolist(), c.k_cell.tolist()):
        pairs.update((cell, col) for col in reads_by_flux.get(j, ()))
        if c.x_role[j] == ROLE_CODE["target_equilibrium"]:
            pairs.add((cell, int(c.x_target[j])))
    ordered = sorted(pairs)
    return (np.array([r for r, _ in ordered], dtype=np.int64), np.array([col for _, col in ordered], dtype=np.int64))


# ------------------------------------------------------------------ entry ---

@dataclass
class Loaded:
    tree: Tree
    schema: Schema
    fluxes: FluxSchema
    compiled: Compiled | None            # None while there is any problem
    problems: list[Problem] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)
    algebra: object = None               # batch 3: algebra.AlgebraSchema when the files have derived / neural_blocks


def load(root: Path, inputs: dict[str, Place] | None = None, parser: str = "auto") -> Loaded:
    """Read, check and compile a model directory; compiled only when nothing is wrong."""
    tree = load_tree(Path(root), parser=parser)
    s = check_tree(tree)
    fs = check_fluxes(tree, s, inputs)
    if algebra.has_algebra(tree):   # batch 3: derived quantities and small networks
        return _load_with_algebra(tree, s, fs)
    problems = tree.problems + s.problems + fs.problems
    # fs.not_checked re-lists every key batch 1 listed, minus the flux keys this batch checks.
    compiled = None if problems else compile_fluxes(s, fs)
    return Loaded(tree, s, fs, compiled, problems, list(fs.not_checked))


# ------------------------------------------------- batch 3: derived and blocks ---

class _AlgebraBuilder(_Builder):
    """The builder with derived quantities as slots after the inputs (numbered by name)."""

    def __init__(self, s: Schema, fs: FluxSchema, alg: "algebra.AlgebraSchema"):
        super().__init__(s, fs)
        self.inputs = tuple(sorted(set(self.inputs) | alg.inputs()))
        self.slot = {name: i for i, name in enumerate(self.cells)}
        self.slot.update({name: len(self.cells) + j for j, name in enumerate(self.inputs)})
        self.first_derived = len(self.cells) + len(self.inputs)
        self.derived = tuple(sorted(alg.producer))
        self.slot.update({name: self.first_derived + k for k, name in enumerate(self.derived)})


def _compiled_from(b: _Builder, s: Schema) -> Compiled:
    """The arrays of ``compile_fluxes`` from a builder that has seen every flux (same layout)."""
    cells = [s.cells[name] for name in b.cells]
    arr = lambda rows, i, dt: np.array([r[i] for r in rows], dtype=dt)   # noqa: E731
    params = lambda rows, i: np.array([r[i] for r in rows], dtype=float).reshape(len(rows), curves.WIDTH)  # noqa: E731
    P, F, X, K = b.parts, b.factors, b.fluxes, b.contrib
    return Compiled(
        cells=b.cells, inputs=b.inputs, cell_places=tuple(cell.place for cell in cells),
        scale=np.array([SCALE_CODE[cell.scale] for cell in cells], dtype=np.int8),
        domain=np.array([DOMAIN_CODE[cell.domain] for cell in cells], dtype=np.int8),
        absent_log=np.array([cell.absent_by_default and cell.scale == "log" for cell in cells], dtype=bool),
        absent_zero=np.array([cell.absent_by_default and cell.scale == "linear" for cell in cells], dtype=bool),
        extinction=np.array([float("nan") if cell.extinction_log is None else float(cell.extinction_log)
                             for cell in cells], dtype=float),
        p_factor=arr(P, 0, np.int64), p_slot=arr(P, 1, np.int64), p_weight=arr(P, 2, float),
        p_curve=arr(P, 3, np.int64), p_params=params(P, 4),
        f_curve=arr(F, 0, np.int64), f_params=params(F, 1), f_kind=arr(F, 2, np.int8),
        f_group=arr(F, 3, np.int64), f_flux=arr(F, 4, np.int64), f_absent_value=arr(F, 5, float),
        f_weight=arr(F, 6, float),
        flux_places=tuple(r[0] for r in X), x_role=arr(X, 1, np.int8), x_target=arr(X, 2, np.int64),
        x_from=arr(X, 3, np.int64), x_to=arr(X, 4, np.int64), x_weight=arr(X, 5, float),
        x_physical=arr(X, 6, bool), x_rate=arr(X, 7, float), x_main=arr(X, 8, np.int64),
        x_tau=arr(X, 9, np.int64), x_tau_base=arr(X, 10, float), x_base=arr(X, 11, float),
        x_base_slot=arr(X, 12, np.int64), x_add=arr(X, 13, np.int64),
        k_flux=arr(K, 0, np.int64), k_cell=arr(K, 1, np.int64), k_coef=arr(K, 2, float),
        k_convert=arr(K, 3, bool), n_products=b.n_products, n_sums=b.n_sums,
        jac_rows=np.zeros(0, np.int64), jac_cols=np.zeros(0, np.int64))


def compile_all(s: Schema, fs: FluxSchema, alg: "algebra.AlgebraSchema") -> Compiled:
    """Fluxes (also those reading derived quantities), derived quantities and blocks (call only without problems)."""
    every = FluxSchema(fluxes=list(fs.fluxes) + list(fs.later), inputs=fs.inputs, derived=fs.derived)
    b = _AlgebraBuilder(s, every, alg)
    for x in sorted(every.fluxes, key=lambda x: (x.place.file, x.place.line or 0, x.place.where)):
        b.flux(x)
    c = _compiled_from(b, s)
    c.derived = b.derived
    c.algebra = algebra.compile_program(alg, s, b.slot, b.derived, b.first_derived)
    c.jac_rows, c.jac_cols = algebra.sparsity(c)
    return c


def _not_checked_now(lines: list[str]) -> list[str]:
    """``check_fluxes``' not-checked lines without what this batch now reads (derived, neural_blocks)."""
    out = []
    for line in lines:
        if line.endswith("这一批不编译"):
            continue
        head, sep, keys = line.rpartition(": ")
        kept = [k for k in keys.split(", ") if k not in ("derived", "neural_blocks")] if sep else [line]
        if kept and sep:
            out.append(f"{head}: {', '.join(kept)}")
        elif kept:
            out.append(line)
    return out


def _load_with_algebra(tree: Tree, s: Schema, fs: FluxSchema) -> Loaded:
    alg = algebra.check_algebra(tree, s, fs)
    problems = tree.problems + s.problems + fs.problems + alg.problems
    compiled = None if problems else compile_all(s, fs, alg)
    return Loaded(tree, s, fs, compiled, problems, _not_checked_now(list(fs.not_checked)), alg)
