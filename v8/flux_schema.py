"""Check the ``fluxes`` of every model file against the final convention (写法约定 定稿 §1.3, §2;
答问 5, 8–18).

Field names, role names, defaults and rules are copied from Gemini's final
convention; nothing is added, defaulted beyond what it states, or dropped.  All
problems are collected at once, ``file:line: where: what``, with the closest
known word as a hint.

What a flux may read: a cell (``variables``), or a name supplied from outside
the cells -- the read-only clock ``bg.age_years`` (§6.2.1), a background input
(``background_inputs[].name``, §6.1) or a treatment input
(``input.<treatment_id>``, §8).  Only those names are looked up here; the
sections that define them are checked by later batches.  A flux that reads a
derived quantity (§4) is checked here and compiled with the derived quantities
(``flux_compile``).  Disease files (``disease_id``, §7) are checked as a whole by a
later batch; so are the files under ``observations/`` (§9): here only their
top-level sections are recognised (an unknown one is reported), and the sections
are listed as not checked.  Files under ``treatments/`` (§8): their four top-level
sections are recognised, their ``variables_written`` and ``fluxes`` checked here
like a mechanism file's; ``treatments`` itself is read by ``treatment_schema``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import curves
from .names import Place, closest
from .problems import Problem
from .schema import CONFIG_FILE, NONNEG, UNIT, Schema, describe, is_number
from .yaml_load import Tree, YMap, YSeq, where_join

ROLES = ("production", "clearance", "signed_rate", "target_equilibrium", "transfer")
SPACES = ("native", "physical")
RATE_UNITS = ("per_hour", "per_year")

COMMON = ("role", "rate_unit", "space")
ROLE_FIELDS = {
    "production": COMMON + ("target", "source", "sources", "kernel", "weight", "gates"),
    "clearance": COMMON + ("target", "source", "sources", "kernel", "weight", "gates"),
    "signed_rate": COMMON + ("target", "source", "sources", "kernel", "weight", "gates"),
    "transfer": COMMON + ("from", "to", "source", "sources", "kernel", "weight", "stoichiometry", "gates"),
    "target_equilibrium": COMMON + ("target", "tau_h", "base", "base_from", "gates", "add_terms"),
}
GATE_FIELDS = ("var", "vars", "transform", "when_absent")
PART_FIELDS = ("var", "weight", "transform", "when_absent")   # when_absent: 约定 1.3（该分量自定的 when_absent）
ADD_FIELDS = ("var", "vars", "transform", "weight", "gates")   # 约定 2.1 第 4 条
TAU_FIELDS = ("base", "gates")
FILE_KEYS = ("module_id", "variables_written", "fluxes")
# 约定 0.1 directories whose sections later batches check; 8 and 9 list what such a file declares.
LATER_DIRS = {
    "observations": ("module_id", "observations"),                             # 约定 9 (module_id: 1 注)
}
TREATMENT_DIR = "treatments"                                                    # 约定 0.1
TREATMENT_KEYS = ("module_id", "treatments", "variables_written", "fluxes")      # 约定 8 说明
# 约定 0.1 / 7: a disease file sits in diseases/ and is keyed by disease_id; its sections (7, 7.2, 7.3; 0.2
# name_ja / name_en; 1 注 module_id; 2.4 variables_written) are checked by ``disease``; here only recognised.
DISEASE_DIR = "diseases"
DISEASE_KEYS = ("disease_id", "name_ja", "name_en", "module_id", "propensity", "onset_lag_h", "intensity",
                "on_onset", "fluxes", "neural_blocks", "variables_written", "is_unlisted_catchall")
# 约定 6.3: the background blocks besides fluxes that write cells (checked by background_schema).
WRITING_BLOCKS = (("baseline_shifts", None, "target"), ("events", "actions", "var"))
ALL_PARAMS = tuple(sorted({p for spec in curves.CURVES.values() for p, _ in spec.params}))

CLOCK = "bg.age_years"          # §6.2.1: the read-only clock every flux may read
# 约定 7.2: the two local names of a disease instance, shown only to that disease's own fluxes and on_onset.
LOCAL_TIME = "disease.time_since_onset_h"     # hours since this instance's onset
LOCAL_INTENSITY = "disease.intensity"         # this instance's ξ
LOCALS = (LOCAL_TIME, LOCAL_INTENSITY)
# Where a file sits -> the words for the place 7.2 does not show the local names to.
LOCAL_PLACES = (("mechanisms", "公共 mechanisms/ 里"), ("observations", "observations/ 里"),
                ("treatments", "treatments/ 里"), ("background_mechanisms", "背景文件（background_mechanisms/）里"),
                ("diseases", "病文件只读本实例的（不带 [实例名]）"))


def is_local(name: Any) -> bool:
    """A disease's local name (7.2), or the name it becomes for one instance (``name[label]``)."""
    return isinstance(name, str) and any(name == n or name.startswith(n + "[") for n in LOCALS)


def local_place(file: str) -> str:
    path = "/" + file.replace("\\", "/")
    return next((words for d, words in LOCAL_PLACES if f"/{d}/" in path), "这里")


@dataclass(frozen=True)
class Part:
    """One summand of an input: ``weight * transform(name)``."""
    name: str
    kind: str                     # "cell" / "input" / "derived"
    weight: float
    curve: str | None             # None = the value itself
    params: tuple[float, ...]
    when_absent: float | None = None   # this summand's contribution while its cell is absent (约定 1.3); None = 0.0


@dataclass(frozen=True)
class Factor:
    """A curve of a weighted sum of parts: a flux kernel, a gate, or one add_term."""
    parts: tuple[Part, ...]
    curve: str
    params: tuple[float, ...]
    when_absent: float | None     # gates only; None = not written
    weight: float                 # add_terms only (1.0 elsewhere, never read)
    place: Place
    gates: tuple["Factor", ...] = ()   # add_terms only: the term's own multiplying gates (约定 2.1 第 4 条)


@dataclass(frozen=True)
class Flux:
    place: Place
    role: str
    target: str | None            # every role but transfer
    from_: str | None             # transfer only
    to: str | None
    weight: float | None
    stoichiometry: float
    space: str
    per_year: bool
    kernel: Factor | None         # None = kernel(input) = 1.0 (no source written)
    gates: tuple[Factor, ...]
    tau_base: float | None        # target_equilibrium only
    tau_gates: tuple[Factor, ...]
    base: float | None
    base_from: Part | None
    add_terms: tuple[Factor, ...]

    def reads(self) -> tuple[Part, ...]:
        out = []
        for f in ((self.kernel,) if self.kernel else ()) + self.gates + self.tau_gates + self.add_terms:
            out.extend(f.parts)
        for a in self.add_terms:
            for g in a.gates:
                out.extend(g.parts)
        if self.base_from is not None:
            out.append(self.base_from)
        return tuple(out)

    def writes(self) -> tuple[str, ...]:
        return tuple(n for n in (self.target, self.from_, self.to) if n is not None)


@dataclass
class FluxSchema:
    fluxes: list[Flux] = field(default_factory=list)          # checked and compilable, in file/line order
    later: list[Flux] = field(default_factory=list)           # checked, but read a derived quantity
    inputs: dict[str, Place] = field(default_factory=dict)    # names readable from outside the cells
    derived: dict[str, Place] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- outside ---

def outside_names(tree: Tree) -> tuple[dict[str, Place], dict[str, Place]]:
    """Names a flux may read that are not cells: (inputs, derived).  Only the name fields are read."""
    inputs = {CLOCK: Place("(程序)", None, "约定 6.2 第 1 条的只读时钟")}
    derived: dict[str, Place] = {}
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap):
            continue
        for key, field_name, prefix, out in (("background_inputs", "name", "", inputs),
                                             ("treatments", "treatment_id", "input.", inputs),
                                             ("derived", "name", "", derived)):
            for i, item in enumerate(doc.get(key) or ()):
                if isinstance(item, YMap) and isinstance(item.get(field_name), str):
                    out.setdefault(prefix + item[field_name], Place(display, item.line, f"{key}[{i}]"))
        for i, block in enumerate(doc.get("neural_blocks") or ()):
            outs = block.get("outputs") if isinstance(block, YMap) else None
            for j, o in enumerate(outs or ()):
                if isinstance(o, YMap) and o.get("as") == "derived" and isinstance(o.get("var"), str):
                    derived.setdefault(o["var"], Place(display, o.line, f"neural_blocks[{i}].outputs[{j}]"))
    return inputs, derived


# ----------------------------------------------------------------- reader ---

class Reader:
    """Reads the fluxes of one file into checked objects, reporting into ``fs.problems``."""

    def __init__(self, s: Schema, fs: FluxSchema, file: str):
        self.s, self.fs, self.file = s, fs, file
        self.bad = False   # set when the flux being read has a problem

    def report(self, line: int | None, where: str, message: str) -> None:
        self.bad = True
        self.fs.problems.append(Problem(self.file, line, where, message))

    # ------------------------------------------------------------ names ---
    def read_name(self, name: Any, line: int, where: str) -> tuple[str, str] | None:
        """A name a flux reads: a cell, an outside input or a derived quantity."""
        if isinstance(name, str) and name in self.s.cells:
            return name, "cell"
        if isinstance(name, str) and name in self.fs.inputs:
            return name, "input"
        if isinstance(name, str) and name in self.fs.derived:
            return name, "derived"
        return self.unknown_name(name, line, where, list(self.s.cells) + list(self.fs.inputs) + list(self.fs.derived))

    def write_name(self, name: Any, line: int, where: str) -> str | None:
        """A name a flux writes: must be a cell."""
        if isinstance(name, str) and name in self.s.cells:
            return name
        if isinstance(name, str) and (name in self.fs.inputs or name in self.fs.derived):
            what = "输入（从格以外给的值）" if name in self.fs.inputs else "代数量"
            self.report(line, where, f"{name} 是{what}，通路只能写到格（variables）里")
            return None
        self.unknown_name(name, line, where, list(self.s.cells))
        return None

    def written(self, m: YMap, key: str, where: str) -> str | None:
        if key not in m:
            self.report(m.line, where, f"缺 {key}")
            return None
        return self.write_name(m[key], m.key_lines[key], where_join(where, key))

    def unknown_name(self, name: Any, line: int, where: str, candidates: list[str]) -> None:
        if not isinstance(name, str):
            self.report(line, where, f"这里要写一个名字，读到的是{describe(name)}")
            return None
        if is_local(name):
            self.report(line, where, f"{name} 是病程局部量（约定 7.2：只向该病自身的 fluxes 与 on_onset 暴露），"
                                     f"{local_place(self.file)}不得读")
            return None
        hint = closest(name, candidates)
        self.report(line, where, f"名字 {name} 不存在" + (f"（最像：{hint}）" if hint else ""))
        return None

    # ----------------------------------------------------------- curves ---
    def curve(self, m: YMap, key: str, where: str, required: bool) -> tuple[str | None, tuple[float, ...]]:
        """The curve named at ``m[key]`` and its parameters, written flat beside it (§2.3)."""
        if key not in m:
            if required:
                self.report(m.line, where, f"缺 {key}")
            return None, ()
        name = m[key]
        if not isinstance(name, str) or name not in curves.CURVES:
            hint = closest(name, list(curves.NAMES)) if isinstance(name, str) else None
            self.report(m.key_lines[key], where_join(where, key),
                        f"不在约定 2.3 曲线表里：{describe(name)}" + (f"（最像：{hint}）" if hint else ""))
            return None, ()
        spec = curves.CURVES[name]
        row = []
        for p, default in spec.params:
            if p not in m:
                if default is None:
                    self.report(m.line, where, f"{key}: {name} 要写 {p}（约定 2.3 没给默认值）")
                row.append(0.0 if default is None else default)
                continue
            v = m[p]
            if not (is_number(v) and math.isfinite(v)):
                self.report(m.key_lines[p], where_join(where, p), f"要一个有限的数，读到的是{describe(v)}")
                row.append(0.0)
                continue
            if p in spec.positive and not v > 0:
                self.report(m.key_lines[p], where_join(where, p), f"{name} 的 {p} 要 > 0（约定 2.3），读到的是 {v!r}")
            row.append(float(v))
        row += [0.0] * (curves.WIDTH - len(row))
        return name, tuple(row)

    def number(self, m: YMap, key: str, where: str, default: float | None) -> float | None:
        if key not in m:
            if default is None:
                self.report(m.line, where, f"缺 {key}")
            return default
        v = m[key]
        if is_number(v) and math.isfinite(v):
            return float(v)
        self.report(m.key_lines[key], where_join(where, key), f"要一个有限的数，读到的是{describe(v)}")
        return None

    def choice(self, m: YMap, key: str, where: str, options: tuple[str, ...], default: str) -> str:
        if key not in m:
            return default
        v = m[key]
        if isinstance(v, str) and v in options:
            return v
        hint = closest(v, list(options)) if isinstance(v, str) else None
        self.report(m.key_lines[key], where_join(where, key),
                    f"要写 {' / '.join(options)} 之一，读到的是{describe(v)}" + (f"（最像：{hint}）" if hint else ""))
        return default

    def unknown_fields(self, m: YMap, where: str, known: tuple[str, ...], curve_key: str | None = None) -> None:
        """Fields not in ``known`` plus the parameters of the curve named at ``m[curve_key]``.

        When that curve name itself is unreadable (reported on its own), any curve's
        parameter name is let through so one typo is not reported several times.
        """
        if curve_key is not None and curve_key in m:
            name = m[curve_key]
            known = known + (curves.param_names(name) if name in curves.CURVES else ALL_PARAMS)
        for key in m:
            if key not in known:
                hint = closest(str(key), list(known))
                self.report(m.key_lines[key], where_join(where, str(key)),
                            f"认不出的字段 {key!r}" + (f"（最像：{hint}）" if hint else ""))

    # ------------------------------------------------------------ inputs ---
    def part(self, item: Any, where: str) -> Part | None:
        """One entry of ``sources`` / ``vars``: {var, weight (default 1.0), transform (optional),
        when_absent (optional: this entry's own contribution while its cell is absent, 约定 1.3)}."""
        if not isinstance(item, YMap):
            self.report(None, where, f"要写成 {{var: 名字, weight: 数}} 的映射，读到的是{describe(item)}")
            return None
        self.unknown_fields(item, where, PART_FIELDS, "transform")
        if "var" not in item:
            self.report(item.line, where, "缺 var")
            return None
        got = self.read_name(item["var"], item.key_lines["var"], where_join(where, "var"))
        weight = self.number(item, "weight", where, 1.0)
        curve, params = self.curve(item, "transform", where, required=False)
        when_absent = self.number(item, "when_absent", where, 0.0) if "when_absent" in item else None
        if got is None or weight is None or ("transform" in item and curve is None):
            return None
        return Part(got[0], got[1], weight, curve, params, when_absent)

    def parts(self, m: YMap, one: str, many: str, where: str, required: bool) -> tuple[Part, ...] | None:
        """``one: name`` or ``many: [{var, weight}]`` (§2.2); None when unreadable or missing."""
        if one in m and many in m:
            self.report(m.key_lines[many], where_join(where, many), f"{one} 和 {many} 只能写一个")
            return None
        if one in m:
            got = self.read_name(m[one], m.key_lines[one], where_join(where, one))
            return None if got is None else (Part(got[0], got[1], 1.0, None, ()),)
        if many in m:
            seq = m[many]
            if not isinstance(seq, YSeq) or len(seq) == 0:
                self.report(m.key_lines[many], where_join(where, many), f"要写成非空列表，读到的是{describe(seq)}")
                return None
            got = [self.part(item, where_join(where_join(where, many), i)) for i, item in enumerate(seq)]
            return None if any(p is None for p in got) else tuple(got)
        if required:
            self.report(m.line, where, f"缺 {one}（或 {many}）")
        return None

    def gate(self, item: Any, where: str) -> Factor | None:
        if not isinstance(item, YMap):
            self.report(None, where, f"每个门要写成映射，读到的是{describe(item)}")
            return None
        self.unknown_fields(item, where, GATE_FIELDS, "transform")
        parts = self.parts(item, "var", "vars", where, required=True)
        curve, params = self.curve(item, "transform", where, required=True)
        when_absent = self.number(item, "when_absent", where, 0.0) if "when_absent" in item else None
        if parts is None or curve is None:
            return None
        return Factor(parts, curve, params, when_absent, 1.0, Place(self.file, item.line, where))

    def gates(self, m: YMap, where: str) -> tuple[Factor, ...]:
        if "gates" not in m:
            return ()
        seq = m["gates"]
        if not isinstance(seq, YSeq):
            self.report(m.key_lines["gates"], where_join(where, "gates"), f"要写成列表，读到的是{describe(seq)}")
            return ()
        got = [self.gate(item, where_join(where_join(where, "gates"), i)) for i, item in enumerate(seq)]
        return tuple(g for g in got if g is not None)

    def add_term(self, item: Any, where: str) -> Factor | None:
        """One ``add_terms`` entry (约定 2.1 第 4 条): {var | vars, transform (default linear), weight
        (default 1.0), gates (optional)}, contributing weight * transform(value) * prod(gates)."""
        if not isinstance(item, YMap):
            self.report(None, where, f"每一项要写成映射，读到的是{describe(item)}")
            return None
        self.unknown_fields(item, where, ADD_FIELDS, "transform")
        parts = self.parts(item, "var", "vars", where, required=True)
        if "transform" in item:
            curve, params = self.curve(item, "transform", where, required=True)
        else:   # 约定 2.1 第 4 条：省略为 linear (with the linear curve's own defaults, 2.3)
            curve, params = "linear", self.curve_defaults("linear")
        weight = self.number(item, "weight", where, 1.0)
        gates = self.gates(item, where)
        if parts is None or curve is None or weight is None:
            return None
        return Factor(parts, curve, params, None, weight, Place(self.file, item.line, where), gates)

    @staticmethod
    def curve_defaults(name: str) -> tuple[float, ...]:
        row = [float(default) for _, default in curves.CURVES[name].params]
        return tuple(row + [0.0] * (curves.WIDTH - len(row)))

    def tau(self, m: YMap, where: str) -> tuple[float | None, tuple[Factor, ...]]:
        if "tau_h" not in m:
            self.report(m.line, where, "缺 tau_h（约定 2.1 第 4 条）")
            return None, ()
        v, here = m["tau_h"], where_join(where, "tau_h")
        if isinstance(v, YMap):
            self.unknown_fields(v, here, TAU_FIELDS)
            base, gates = self.number(v, "base", here, None), self.gates(v, here)
        else:
            base, gates = self.number(m, "tau_h", where, None), ()
        if base is not None and not base > 0:
            self.report(m.key_lines["tau_h"], here, f"时间常数要 > 0（约定 2.1 第 4 条），读到的是 {base!r}")
        return base, gates

    # ------------------------------------------------------------- flux ---
    def flux(self, item: Any, where: str) -> Flux | None:
        self.bad = False
        if not isinstance(item, YMap):
            self.report(None, where, f"每条通路要写成映射，读到的是{describe(item)}")
            return None
        if "role" not in item:
            self.report(item.line, where, "缺 role")
            return None
        role = item["role"]
        if role not in ROLES:
            hint = closest(role, list(ROLES)) if isinstance(role, str) else None
            self.report(item.key_lines["role"], where_join(where, "role"),
                        f"不在约定 2.1 的五种角色里：{describe(role)}" + (f"（最像：{hint}）" if hint else ""))
            return None
        self.unknown_fields(item, where, ROLE_FIELDS[role], None if role == "target_equilibrium" else "kernel")
        space = self.choice(item, "space", where, SPACES, "native")
        per_year = self.choice(item, "rate_unit", where, RATE_UNITS, "per_hour") == "per_year"
        place = Place(self.file, item.line, where)
        if role == "target_equilibrium":
            flux = self.equilibrium(item, where, place, space, per_year)
        else:
            flux = self.rate(item, where, place, role, space, per_year)
        return None if self.bad else flux

    def rate(self, m: YMap, where: str, place: Place, role: str, space: str, per_year: bool) -> Flux | None:
        if role == "transfer":
            target, from_, to = None, self.written(m, "from", where), self.written(m, "to", where)
        else:
            target, from_, to = self.written(m, "target", where), None, None
        has_source = "source" in m or "sources" in m
        if role == "transfer" and not has_source:
            parts = None if from_ is None else (Part(from_, "cell", 1.0, None, ()),)   # 约定 2.1 第 5 条：省略时等于 from
        else:
            parts = self.parts(m, "source", "sources", where, required=False)
        kernel = None
        if has_source or role == "transfer":
            curve, params = self.curve(m, "kernel", where, required=True)
            if parts is not None and curve is not None:
                kernel = Factor(parts, curve, params, None, 1.0, place)
        elif "kernel" in m:
            self.report(m.key_lines["kernel"], where_join(where, "kernel"),
                        "写了 kernel 却没有 source / sources（约定 2.1 第 1 条：省略 source 时 kernel(input) = 1.0）")
        weight = self.number(m, "weight", where, None)
        stoich = self.number(m, "stoichiometry", where, 1.0) if role == "transfer" else 1.0
        if stoich is not None and not stoich > 0:
            self.report(m.key_lines["stoichiometry"], where_join(where, "stoichiometry"),
                        f"transfer 的 stoichiometry 要 > 0，读到的是 {stoich!r}（约定 1.3、2.1 第 5 条）")
        gates = self.gates(m, where)
        if role in ("production", "clearance") and weight is not None and weight < 0:
            self.report(m.key_lines["weight"], where_join(where, "weight"),
                        f"{role} 的 weight 为负（{weight!r}），通量方向会反转（约定 2.4）")
        return Flux(place, role, target, from_, to, weight, 1.0 if stoich is None else stoich, space, per_year,
                    kernel, gates, None, (), None, None, ())

    def equilibrium(self, m: YMap, where: str, place: Place, space: str, per_year: bool) -> Flux | None:
        target = self.written(m, "target", where)
        tau_base, tau_gates = self.tau(m, where)
        base, base_from = None, None
        if ("base" in m) == ("base_from" in m):
            self.report(m.line, where, "base 和 base_from 要写且只写一个（约定 2.1 第 4 条）")
        elif "base" in m:
            base = self.number(m, "base", where, None)
        else:
            got = self.read_name(m["base_from"], m.key_lines["base_from"], where_join(where, "base_from"))
            base_from = None if got is None else Part(got[0], got[1], 1.0, None, ())
        add_terms: tuple[Factor, ...] = ()
        if "add_terms" in m:
            seq = m["add_terms"]
            if not isinstance(seq, YSeq):
                self.report(m.key_lines["add_terms"], where_join(where, "add_terms"),
                            f"要写成列表，读到的是{describe(seq)}")
            else:
                got = [self.add_term(it, where_join(where_join(where, "add_terms"), i)) for i, it in enumerate(seq)]
                add_terms = tuple(a for a in got if a is not None)
        return Flux(place, "target_equilibrium", target, None, None, None, 1.0, space, per_year, None,
                    self.gates(m, where), tau_base, tau_gates, base, base_from, add_terms)


# ------------------------------------------------------------- boundaries ---

def vanishes_at(factor: Factor, cell: str, value: float) -> bool:
    """True when this factor is exactly 0 whenever ``cell`` equals ``value``, whatever else holds."""
    if len(factor.parts) != 1 or factor.parts[0].name != cell:
        return False
    part = factor.parts[0]
    x = np.array([value])
    if part.curve is not None:
        x = curves.apply(part.curve, x, np.array([part.params]))
    z = part.weight * x
    return bool(curves.apply(factor.curve, z, np.array([factor.params]))[0] == 0.0)


def boundary_problems(flux: Flux, s: Schema) -> list[Problem]:
    """约定 2.4 static rules: a subtraction from a non-negative linear cell vanishes at 0; on a 0-to-1
    linear cell an addition vanishes at 1 and a subtraction at 0."""
    ends = []   # (cell, +1 add / -1 subtract)
    if flux.role == "production":
        ends.append((flux.target, +1))
    elif flux.role == "clearance":
        ends.append((flux.target, -1))
    elif flux.role == "transfer":
        ends += [(flux.from_, -1), (flux.to, +1)]
    out = []
    factors = ((flux.kernel,) if flux.kernel else ()) + flux.gates
    for name, sign in ends:
        cell = s.cells[name]
        if cell.scale != "linear" or cell.domain not in (NONNEG, UNIT):
            continue
        edge = 1.0 if (sign > 0 and cell.domain == UNIT) else (0.0 if sign < 0 else None)
        if edge is None or any(vanishes_at(f, name, edge) for f in factors):
            continue
        verb = "加" if sign > 0 else "减"
        out.append(Problem(flux.place.file, flux.place.line, flux.place.where,
                           f"{flux.role} 往 {name}（{cell.category}）{verb}，在 {name} = {edge:g} 时不为 0，"
                           f"会把它推出{'0 到 1' if cell.domain == UNIT else '不为负'}的范围（约定 2.4）"))
    return out


# ------------------------------------------------------------------ files ---

def is_disease_file(doc: YMap) -> bool:
    return "disease_id" in doc


def check_file(s: Schema, fs: FluxSchema, display: str, doc: YMap) -> None:
    reader = Reader(s, fs, display)   # module_id: recognised, documentation only (约定 1 注)
    listed = read_written_list(reader, doc)
    written: dict[str, Place] = {}
    seq = doc.get("fluxes")
    if "fluxes" in doc and not isinstance(seq, YSeq):
        reader.report(doc.key_lines["fluxes"], "fluxes", f"要写成列表，读到的是{describe(seq)}")
        seq = None
    for i, item in enumerate(seq or ()):
        where = where_join("fluxes", i)
        if isinstance(item, YMap):   # what it writes counts even when the flux has a problem
            for key in ("target", "from", "to"):
                if isinstance(item.get(key), str) and item[key] in s.cells:
                    written.setdefault(item[key], Place(display, item.line, where))
        flux = reader.flux(item, where)
        if flux is None:
            continue
        bounds = boundary_problems(flux, s)
        fs.problems.extend(bounds)
        if bounds:
            continue
        (fs.later if any(p.kind == "derived" for p in flux.reads()) else fs.fluxes).append(flux)
    for i, block in enumerate(doc.get("neural_blocks") or ()):   # their writes count as written (§2.4)
        for j, o in enumerate((block.get("outputs") or ()) if isinstance(block, YMap) else ()):
            if isinstance(o, YMap) and isinstance(o.get("var"), str) and o.get("as") != "derived":
                written.setdefault(o["var"], Place(display, o.line, f"neural_blocks[{i}].outputs[{j}]"))
    for key, inner, field_name in WRITING_BLOCKS:   # 约定 6.3: baseline_shifts and events write cells too
        for where, m in block_items(doc, key, inner):
            if isinstance(m.get(field_name), str) and m[field_name] in s.cells:
                written.setdefault(m[field_name], Place(display, m.line, where))
    compare_written(reader, doc, listed, written)


def block_items(doc: YMap, key: str, inner: str | None) -> list[tuple[str, YMap]]:
    """(where, mapping) of every entry of ``doc[key]`` (or of each entry's ``inner`` list); shapes not checked here."""
    out = []
    for i, item in enumerate(doc.get(key) if isinstance(doc.get(key), YSeq) else ()):
        if inner is None:
            if isinstance(item, YMap):
                out.append((where_join(key, i), item))
            continue
        seq = item.get(inner) if isinstance(item, YMap) else None
        for j, m in enumerate(seq if isinstance(seq, YSeq) else ()):
            if isinstance(m, YMap):
                out.append((where_join(where_join(where_join(key, i), inner), j), m))
    return out


def read_written_list(reader: Reader, doc: YMap) -> dict[str, int] | None:
    if "variables_written" not in doc:
        for key in ("fluxes", "neural_blocks") + tuple(b for b, _, _ in WRITING_BLOCKS):
            if key in doc:
                rule = "约定 2.4" if key in ("fluxes", "neural_blocks") else "约定 6.3"
                reader.report(doc.key_lines[key], "variables_written", f"有 {key} 却缺 variables_written（{rule}）")
                break
        return None
    seq = doc["variables_written"]
    if not isinstance(seq, YSeq):
        reader.report(doc.key_lines["variables_written"], "variables_written", f"要写成列表，读到的是{describe(seq)}")
        return None
    listed: dict[str, int] = {}
    for i, name in enumerate(seq):
        where, line = where_join("variables_written", i), seq.item_lines[i]
        got = reader.write_name(name, line, where)
        if got is None:
            continue
        if got in listed:
            reader.report(line, where, f"{got} 列了两次（另一处在第 {listed[got]} 行）")
            continue
        listed[got] = line
    return listed


def compare_written(reader: Reader, doc: YMap, listed: dict[str, int] | None, written: dict[str, Place]) -> None:
    if listed is None:
        return
    for name in sorted(written):
        if name not in listed:
            p = written[name]
            reader.report(p.line, p.where, f"写到了 {name}，它不在本文件的 variables_written 里（约定 2.4）")
    for name in sorted(listed):
        if name not in written:
            reader.report(listed[name], "variables_written", f"列了 {name}，本文件却没有通路写它（约定 2.4）")


def check_fluxes(tree: Tree, s: Schema, inputs: dict[str, Place] | None = None) -> FluxSchema:
    """Every file's fluxes (disease files excepted), all problems at once.

    ``inputs`` replaces the names read from the files' background / treatment
    sections (tests and fixtures supply their own).
    """
    fs = FluxSchema()
    scanned_inputs, fs.derived = outside_names(tree)
    fs.inputs = dict(scanned_inputs if inputs is None else inputs)
    config = f"{tree.root_display}/{CONFIG_FILE}"   # 约定 0.1: checked by model_config.check, not here
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap) or display == config:
            continue
        if is_disease_file(doc) or f"/{DISEASE_DIR}/" in f"/{display}":
            disease_top(fs, display, doc)
            continue
        if "/patient_schema/" in f"/{display}":   # batch 1 reports any key there that is not a cell or population
            continue
        later_dir = later_dir_of(display)
        if later_dir is not None:
            later_file(fs, display, doc, later_dir)
            continue
        if f"/{TREATMENT_DIR}/" in f"/{display}":   # 约定 8: fluxes and variables_written as any file's
            unknown_top(fs, display, doc, TREATMENT_DIR, TREATMENT_KEYS, "8")
            check_file(s, fs, display, doc)
            continue
        if any(k in doc for k in ("fluxes", "variables_written", "neural_blocks")
               + tuple(b for b, _, _ in WRITING_BLOCKS)):
            check_file(s, fs, display, doc)
        later = [str(k) for k in doc if k not in FILE_KEYS + ("variables", "population")]
        if later:
            fs.not_checked.append(f"{display}: {', '.join(later)}")
    for flux in fs.later:
        names = sorted({p.name for p in flux.reads() if p.kind == "derived"})
        fs.not_checked.append(f"{flux.place.text()}: {flux.place.where} 读代数量 {', '.join(names)}，这一批不编译")
    return fs


def later_dir_of(display: str) -> str | None:
    """The 约定 0.1 directory (treatments / observations) a file sits in, when it is one a later batch checks."""
    for name in sorted(LATER_DIRS):
        if f"/{name}/" in f"/{display}":
            return name
    return None


def later_file(fs: FluxSchema, display: str, doc: YMap, dir_name: str) -> None:
    """An observations file: its top-level sections recognised (约定 9); the sections themselves are checked by
    observe.py (batch 4), so nothing is listed as not checked."""
    known = LATER_DIRS[dir_name]
    unknown_top(fs, display, doc, dir_name, known, "9")
    if dir_name == "observations":   # checked by observe.py (约定 9)
        return
    kept = [str(k) for k in doc if k in known and k != "module_id"]
    if kept:
        fs.not_checked.append(f"{display}: {', '.join(kept)}")


def unknown_top(fs: FluxSchema, display: str, doc: YMap, dir_name: str, known: tuple[str, ...], rule: str) -> None:
    for key in doc:
        if key not in known:
            hint = closest(str(key), list(known))
            fs.problems.append(Problem(display, doc.key_lines[key], str(key),
                                       f"{dir_name}/ 的文件里认不出的顶层段 {key!r}（约定 {rule}："
                                       f"这类文件只写 {'、'.join(known)}）" + (f"（最像：{hint}）" if hint else "")))


def disease_top(fs: FluxSchema, display: str, doc: YMap) -> None:
    """A disease file: its top-level sections recognised (约定 0.1, 7); their content is checked by ``disease``."""
    if f"/{DISEASE_DIR}/" not in f"/{display}":
        fs.problems.append(Problem(display, doc.key_lines["disease_id"], "disease_id",
                                   f"写了 disease_id 的文件要放在 {DISEASE_DIR}/ 里（约定 0.1）"))
    elif "disease_id" not in doc:
        fs.problems.append(Problem(display, None, "", f"{DISEASE_DIR}/ 里的文件缺 disease_id（约定 7：一病一文件）"))
    for key in doc:
        if key not in DISEASE_KEYS:
            hint = closest(str(key), list(DISEASE_KEYS))
            fs.problems.append(Problem(display, doc.key_lines[key], str(key),
                                       f"病文件里认不出的顶层段 {key!r}（约定 7）" + (f"（最像：{hint}）" if hint else "")))
    fs.not_checked.append(f"{display}: {', '.join(str(k) for k in doc)}")
