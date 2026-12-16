"""Diseases (写法约定 t5c §7): read and check ``diseases/``; put an onset on a person; the rate an onset comes at.

Reading (甲).  One file, one disease (7).  Sections, as 7 / 7.1–7.3 / 0.2 / 2.4 write them:
``disease_id``, ``name_ja``, ``name_en`` (0.2: both labels required), ``propensity``
({form: log_hazard_per_year, intercept, terms}), ``onset_lag_h`` ({distribution:
lognormal, median_h, log_sd}), ``intensity`` ({distribution: normal | student_t, mean,
sd, df for student_t}), ``on_onset`` (the five ops of 7.2, checked by the same reader
as the background ``events``), ``fluxes`` (section 2 grammar; they may read the two
local names ``disease.time_since_onset_h`` and ``disease.intensity``),
``variables_written`` (2.4: required once the file has ``fluxes`` / ``neural_blocks``;
compared with what the fluxes and ``on_onset`` write), ``is_unlisted_catchall`` (7.3),
``module_id`` (1 注: documentation only).  ``neural_blocks`` in a disease file stop by
name (7.1, t6: 病文件内现阶段暂不支持 neural_blocks，写出即报错).  A propensity
term is {var, kernel (+ the curve's parameters), weight, gates (optional)} and reads
only the patient's weights (7.1 comment): a cell; a ``bg.*`` name is the 6.4.5
warning (``background_schema.disease_reads``) and is then read like any input.

Onset (乙).  A disease instance (``Onset``: disease, onset time t, intensity ξ, label)
adds the disease's fluxes, each bound to the instance: the two local names become
the inputs ``disease.time_since_onset_h[label]`` (value t_now - t, slope 1 per hour)
and ``disease.intensity[label]`` (ξ).  Before t the fluxes are not compiled at all;
from t on the model's own fluxes and every active instance's fluxes are one
compiled system (one right-hand side, one analytic Jacobian).  Onset times are the
breakpoints between pieces; at each, ``background.apply_jump`` acts the instance's
``on_onset`` with its ξ.  The partial derivatives the inverse batch needs are given
in closed form: d(rate)/dξ and d(rate)/dt (``input_columns``), d(jump)/dξ and
d(jump)/d(state) (``jump_derivatives``).

Rate (丙).  λ(t) = exp(intercept + Σ terms(P(t))) per year (7.1); per hour λ/8766
(0.4).  ``onset_log_density`` gives ln p(onset at t | person) = ln λ_h(t) - ∫_{t_from}^t
λ_h along a walked trajectory, and its derivative in t (see that function).
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Mapping

import numpy as np
from scipy import stats

from . import background, curves, integrate, rounding
from .background_schema import SD_RULE, Action, BackgroundSchema, BgReader, Model, load as load_model
from .flux_compile import HOURS_PER_YEAR, Compiled, compile_all, compile_fluxes
from .flux_schema import (CLOCK, DISEASE_DIR, DISEASE_KEYS, LOCAL_INTENSITY, LOCAL_TIME, LOCALS, Factor, Flux,
                          FluxSchema, Part, boundary_problems, compare_written, is_disease_file, read_written_list)
from .jacobian import AnalyticJacobian, curve_slope
from .names import Place, closest
from .problems import Problem, render
from .rhs import Rhs
from .schema import describe
from .yaml_load import YMap, YSeq, where_join

REQUIRED = ("disease_id", "name_ja", "name_en", "propensity", "onset_lag_h", "intensity")
PROPENSITY_FIELDS = ("form", "intercept", "terms")
FORMS = ("log_hazard_per_year",)                                       # 7.1
TERM_FIELDS = ("var", "kernel", "weight", "gates")                     # 7 example + 「可用 2.3 全部曲线与门」
LAGS = {"lognormal": ("median_h", "log_sd")}                           # 7.1
INTENSITIES = {"normal": ("mean", "sd"), "student_t": ("mean", "sd", "df")}   # 7
CATCHALL_FILE = "_unlisted_disease.yaml"                               # 7.3
NAME = re.compile(r"^[a-z0-9_]+(?:\.[a-z0-9_]+)*$")                    # 0.2


# ------------------------------------------------------------------ objects ---

@dataclass(frozen=True)
class Lag:
    median_h: float
    log_sd: float

    def logpdf(self, dt_h: float) -> float:
        """ln density of Δt = t0 - t_onset (per hour), 7.1."""
        return float(stats.lognorm(s=self.log_sd, scale=self.median_h).logpdf(dt_h))


@dataclass(frozen=True)
class Intensity:
    family: str
    mean: float
    sd: float
    df: float | None

    def dist(self):
        if self.family == "normal":
            return stats.norm(loc=self.mean, scale=self.sd)
        return stats.t(df=self.df, loc=self.mean, scale=self.sd)

    def ppf(self, q: float) -> float:
        return self.mean if self.sd == 0 else float(self.dist().ppf(q))

    def logpdf(self, xi: float) -> float:
        return float(self.dist().logpdf(xi))


@dataclass(frozen=True)
class Disease:
    disease_id: str
    name_ja: str
    name_en: str
    place: Place
    intercept: float
    terms: tuple[Factor, ...]        # each: weight * kernel(var) * prod(gates), the add_terms shape (2.1.4)
    lag: Lag
    intensity: Intensity
    on_onset: tuple[Action, ...]
    fluxes: tuple[Flux, ...]
    catchall: bool


@dataclass
class DiseaseSchema:
    diseases: dict[str, Disease] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ reading ---

class DReader(BgReader):
    """The flux / background reader with the disease's own names and the disease id in every location."""

    def __init__(self, s, fs: FluxSchema, file: str, did: str):
        super().__init__(s, fs, file, BackgroundSchema(), set())
        self.did, self.propensity_mode = did, False

    def report(self, line, where: str, message: str) -> None:
        super().report(line, (f"[{self.did}] {where}" if where else f"[{self.did}]") if self.did else where, message)

    def read_name(self, name: Any, line: int, where: str):
        if not self.propensity_mode:
            return super().read_name(name, line, where)
        if isinstance(name, str) and name in self.s.cells:
            return name, "cell"
        if isinstance(name, str) and name.startswith("bg.") and name in self.fs.inputs:
            return name, "input"   # 6.4.5: a warning (background_schema.disease_reads), read like any input
        if isinstance(name, str) and (name in LOCALS or name in self.fs.inputs or name in self.fs.derived):
            what = "起病后的局部量" if name in LOCALS else "代数量" if name in self.fs.derived else "从格以外给的输入"
            rule = "7 propensity 注、7.1" + ("、7.2" if name in LOCALS else "")
            self.report(line, where, f"{name} 是{what}；propensity 只读病人权重 P(t)，即格（约定 {rule}）")
            return None
        return self.unknown_name(name, line, where, list(self.s.cells))

    def text(self, doc: YMap, key: str) -> str | None:
        v = doc.get(key)
        if isinstance(v, str) and v.strip():
            return v
        self.report(doc.key_lines.get(key, doc.line), key, f"要写非空的文字，读到的是{describe(v)}（约定 0.2）")
        return None

    def term(self, item: Any, where: str) -> Factor | None:
        m = self.mapping(item, None, where, "每一项")
        if m is None:
            return None
        self.unknown_fields(m, where, TERM_FIELDS, "kernel")
        self.need(m, where, ("var", "weight"))
        got = self.read_name(m["var"], m.key_lines["var"], where_join(where, "var")) if "var" in m else None
        curve, params = self.curve(m, "kernel", where, required=True)
        weight = self.number(m, "weight", where, None) if "weight" in m else None
        gates = self.gates(m, where)
        if got is None or curve is None or weight is None:
            return None
        return Factor((Part(got[0], got[1], 1.0, None, ()),), curve, params, None, weight,
                      Place(self.file, m.line, where), gates)

    def propensity(self, doc: YMap) -> tuple[float | None, tuple[Factor, ...]]:
        m = self.mapping(doc["propensity"], doc.key_lines["propensity"], "propensity", "propensity ")
        if m is None:
            return None, ()
        self.unknown_fields(m, "propensity", PROPENSITY_FIELDS)
        self.need(m, "propensity", ("form", "intercept"))
        if "form" in m:
            self.choice(m, "form", "propensity", FORMS, FORMS[0])
        intercept = self.number(m, "intercept", "propensity", None) if "intercept" in m else None
        seq = m.get("terms")
        if "terms" in m and not isinstance(seq, YSeq):
            self.report(m.key_lines["terms"], "propensity.terms", f"要写成列表，读到的是{describe(seq)}")
            seq = None
        self.propensity_mode = True
        got = [self.term(t, where_join("propensity.terms", i)) for i, t in enumerate(seq or ())]
        self.propensity_mode = False
        return intercept, tuple(t for t in got if t is not None)

    def dist(self, doc: YMap, key: str, families: dict[str, tuple[str, ...]]) -> dict[str, float] | None:
        m = self.mapping(doc[key], doc.key_lines[key], key, f"{key} ")
        if m is None:
            return None
        family = m.get("distribution")
        if family not in families:
            hint = closest(family, list(families)) if isinstance(family, str) else None
            self.report(m.key_lines.get("distribution", m.line), where_join(key, "distribution"),
                        f"要写 {' / '.join(families)} 之一（约定 7、7.1），读到的是{describe(family)}"
                        + (f"（最像：{hint}）" if hint else ""))
            return None
        names = families[family]
        self.unknown_fields(m, key, ("distribution",) + names)
        self.need(m, key, names)
        got = {k: self.number(m, k, key, None) for k in names if k in m}
        if len(got) < len(names) or None in got.values():
            return None
        out = {"family": family, **got}
        for k in ("log_sd", "sd"):
            if k in got and not got[k] > 0:
                self.report(m.key_lines[k], where_join(key, k), f"{k} {SD_RULE}，读到的是 {got[k]!r}")
                return None
        for k in ("median_h", "df"):
            if k in got and not got[k] > 0:
                self.report(m.key_lines[k], where_join(key, k), f"{k} 要 > 0，读到的是 {got[k]!r}")
                return None
        return out


def read_disease(s, fs: FluxSchema, display: str, doc: YMap, ds: DiseaseSchema) -> Disease | None:
    did = doc.get("disease_id") if isinstance(doc.get("disease_id"), str) else ""
    r = DReader(s, fs, display, did)
    n0 = len(fs.problems)
    for key in REQUIRED:
        if key not in doc:
            r.report(None if key == "disease_id" else doc.line, "", f"缺 {key}（约定 7{'、0.2' if key.startswith('name') else ''}）")
    if "disease_id" in doc and not (did and NAME.match(did)):
        r.report(doc.key_lines["disease_id"], "disease_id",
                 f"病名 {describe(doc['disease_id'])} 不合约定 0.2（小写英文字母、数字、下划线、点）")
    name_ja = r.text(doc, "name_ja") if "name_ja" in doc else None
    name_en = r.text(doc, "name_en") if "name_en" in doc else None
    intercept, terms = r.propensity(doc) if "propensity" in doc else (None, ())
    lag = r.dist(doc, "onset_lag_h", LAGS) if "onset_lag_h" in doc else None
    xi = r.dist(doc, "intensity", INTENSITIES) if "intensity" in doc else None
    actions = []
    seq = doc.get("on_onset")
    if "on_onset" in doc and not isinstance(seq, YSeq):
        r.report(doc.key_lines["on_onset"], "on_onset", f"要写成列表，读到的是{describe(seq)}")
        seq = None
    for i, item in enumerate(seq or ()):
        a = r.action(item, where_join("on_onset", i))
        if a is not None:
            actions.append(a)
    fluxes, written = [], {}
    seq = doc.get("fluxes")
    if "fluxes" in doc and not isinstance(seq, YSeq):
        r.report(doc.key_lines["fluxes"], "fluxes", f"要写成列表，读到的是{describe(seq)}")
        seq = None
    for i, item in enumerate(seq or ()):
        where = where_join("fluxes", i)
        if isinstance(item, YMap):
            for key in ("target", "from", "to"):
                if isinstance(item.get(key), str) and item[key] in s.cells:
                    written.setdefault(item[key], Place(display, item.line, where))
        flux = r.flux(item, where)
        if flux is None:
            continue
        bounds = boundary_problems(flux, s)
        for p in bounds:
            r.report(p.line, p.where, p.message)
        if not bounds:
            fluxes.append(flux)
    for a in actions:
        written.setdefault(a.var, a.place)
    for i, block in enumerate(doc.get("neural_blocks") or ()):
        for j, o in enumerate((block.get("outputs") or ()) if isinstance(block, YMap) else ()):
            if isinstance(o, YMap) and isinstance(o.get("var"), str) and o.get("as") != "derived":
                written.setdefault(o["var"], Place(display, o.line, f"neural_blocks[{i}].outputs[{j}]"))
    compare_written(r, doc, read_written_list(r, doc), written)
    catchall = catchall_flag(r, doc, display)
    if "neural_blocks" in doc:
        r.report(doc.key_lines["neural_blocks"], "neural_blocks", "病文件内现阶段暂不支持 neural_blocks，写出即报错（约定 7.1）")
    if did and NAME.match(did):
        other = ds.diseases.get(did) or s.names.entry(did)
        if other is not None:
            r.report(doc.key_lines["disease_id"], "disease_id", f"名字 {did} 重复（另一处在 {other.place.text()}）")
        else:
            s.names.add("disease", did, Place(display, doc.key_lines["disease_id"], "disease_id"))
    if len(fs.problems) > n0 or None in (name_ja, name_en, intercept, lag, xi) or not did:
        return None
    return Disease(did, name_ja, name_en, Place(display, doc.key_lines["disease_id"], "disease_id"), intercept, terms,
                   Lag(lag["median_h"], lag["log_sd"]), Intensity(xi["family"], xi["mean"], xi["sd"], xi.get("df")),
                   tuple(actions), tuple(fluxes), catchall)


def catchall_flag(r: DReader, doc: YMap, display: str) -> bool:
    """7.3: ``is_unlisted_catchall: true`` marks diseases/_unlisted_disease.yaml (and only it)."""
    v = doc.get("is_unlisted_catchall", False)
    if not isinstance(v, bool):
        r.report(doc.key_lines["is_unlisted_catchall"], "is_unlisted_catchall", f"只写 true / false，读到的是{describe(v)}")
        return False
    named = display.replace("\\", "/").rsplit("/", 1)[-1] == CATCHALL_FILE
    if v and not named:
        r.report(doc.key_lines["is_unlisted_catchall"], "is_unlisted_catchall",
                 f"标了 is_unlisted_catchall: true，文件却不叫 {CATCHALL_FILE}（约定 7.3）")
    if named and not v:
        r.report(doc.line, "", f"{CATCHALL_FILE} 要标 is_unlisted_catchall: true（约定 7.3）")
    return v


def check_diseases(m: Model) -> DiseaseSchema:
    """Every disease file of a loaded model; all problems at once (top-level sections: flux_schema.disease_top)."""
    ds = DiseaseSchema()
    s, base = m.loaded.schema, m.loaded.fluxes
    here = Place("(程序)", None, "约定 7.2 的病程局部量")
    fs = FluxSchema(inputs={**base.inputs, **{n: here for n in LOCALS}}, derived=dict(base.derived))
    for display in sorted(m.loaded.tree.docs):
        doc = m.loaded.tree.docs[display]
        if not isinstance(doc, YMap) or not (is_disease_file(doc) or f"/{DISEASE_DIR}/" in f"/{display}"):
            continue
        got = read_disease(s, fs, display, doc, ds)
        if got is not None:
            ds.diseases[got.disease_id] = got
    ds.problems = fs.problems
    flagged = [d for d in ds.diseases.values() if d.catchall]
    for d in flagged[1:]:
        ds.problems.append(Problem(d.place.file, d.place.line, f"[{d.disease_id}] is_unlisted_catchall",
                                   f"名单外兜底文件不止一个（另一个是 {flagged[0].place.text()}；约定 7.3 只留一个）"))
    ds.warnings = [w for w in m.warnings if in_disease_file(m, w.file)]
    return ds


def in_disease_file(m: Model, file: str) -> bool:
    doc = m.loaded.tree.docs.get(file)
    return f"/{DISEASE_DIR}/" in f"/{file}" or (isinstance(doc, YMap) and is_disease_file(doc))


@dataclass
class DiseaseModel:
    model: Model
    ds: DiseaseSchema
    problems: list[Problem]              # the model's own and the diseases' together
    _compiled: dict = field(default_factory=dict)

    @property
    def diseases(self) -> dict[str, Disease]:
        return self.ds.diseases


def load(root: Path, parser: str = "auto") -> DiseaseModel:
    m = load_model(Path(root), parser=parser)
    ds = check_diseases(m)
    return DiseaseModel(m, ds, list(m.problems) + ds.problems)


# ------------------------------------------------------------------ onsets ---

@dataclass(frozen=True)
class Onset:
    disease: str
    t: float                 # hours, on the walk's own clock
    xi: float
    label: str = ""          # instance name; "" = the disease id (two instances of one disease need two labels)

    @property
    def name(self) -> str:
        return self.label or self.disease


def local(name: str, label: str) -> str:
    """The input a local name becomes for one instance (7.2: bound to that instance)."""
    return f"{name}[{label}]"


def bind_part(p: Part, label: str) -> Part:
    return replace(p, name=local(p.name, label)) if p.name in LOCALS else p


def bind_factor(f: Factor, label: str) -> Factor:
    return replace(f, parts=tuple(bind_part(p, label) for p in f.parts),
                   gates=tuple(bind_factor(g, label) for g in f.gates))


def bind(x: Flux, label: str) -> Flux:
    bf = lambda fs: tuple(bind_factor(f, label) for f in fs)   # noqa: E731
    return replace(x, place=replace(x.place, where=f"{x.place.where}[{label}]"),
                   kernel=None if x.kernel is None else bind_factor(x.kernel, label), gates=bf(x.gates),
                   tau_gates=bf(x.tau_gates), add_terms=bf(x.add_terms),
                   base_from=None if x.base_from is None else bind_part(x.base_from, label))


def compiled_for(dm: DiseaseModel, active: tuple[Onset, ...]) -> Compiled:
    """The model's fluxes plus every active instance's bound fluxes, compiled as one system (cached)."""
    key = tuple(sorted((o.disease, o.name) for o in active))
    if key in dm._compiled:
        return dm._compiled[key]
    m = dm.model
    if not key:
        c = m.compiled
    else:
        base = m.loaded.fluxes
        extra = [bind(x, label) for did, label in key for x in dm.diseases[did].fluxes]
        reads_derived = lambda x: any(p.kind == "derived" for p in x.reads())   # noqa: E731
        every = FluxSchema(fluxes=list(base.fluxes) + [x for x in extra if not reads_derived(x)],
                           later=list(base.later) + [x for x in extra if reads_derived(x)],
                           inputs=base.inputs, derived=base.derived)
        alg = m.loaded.algebra
        c = compile_all(m.loaded.schema, every, alg) if alg is not None else compile_fluxes(m.loaded.schema, every)
    dm._compiled[key] = c
    return c


def local_inputs(c: Compiled, active: tuple[Onset, ...], t: float) -> dict[str, float | tuple[float, float]]:
    """The active instances' two local names at time t, only those some compiled flux reads."""
    out = {}
    for o in active:
        for name, v in ((local(LOCAL_TIME, o.name), (t - o.t, 1.0)), (local(LOCAL_INTENSITY, o.name), o.xi)):
            if name in c.inputs:
                out[name] = v
    return out


@dataclass(frozen=True)
class Held:
    """Background inputs held at their values at one moment of a schedule; the clock keeps running."""
    sch: background.Schedule
    t_hold: float

    def inputs_at(self, c: Compiled, t: float) -> dict[str, float | tuple[float, float]]:
        out: dict[str, float | tuple[float, float]] = {}
        for name in c.inputs:
            if name == CLOCK:
                out[name] = (self.sch.ref_age + t / HOURS_PER_YEAR, 1.0 / HOURS_PER_YEAR)
            elif not name.startswith("disease."):
                out[name] = self.sch.value(name, self.t_hold)   # input.* not in any window: 0.0 (约定 8 第 2 条)
        return out

    def changes(self, c: Compiled, t_a: float, t_b: float) -> tuple:
        return ()


@dataclass
class Course:
    t: np.ndarray
    y: np.ndarray                 # (len(t), n), nan where absent
    present: np.ndarray
    t_end: float
    y_end: np.ndarray
    present_end: np.ndarray
    stopped: list[Problem]
    switches: list[tuple[float, str, str]]
    stats: dict[str, int]
    snapped: dict = field(default_factory=dict)   # rounding placements on the way (``rounding``)


def problems_of(dm: DiseaseModel, onsets: tuple[Onset, ...], t0: float) -> list[Problem]:
    out = []
    for o in onsets:
        if o.t < t0:
            out.append(Problem("(病)", None, o.name, f"起病时刻 {o.t!r} 早于这一段的起点 {t0!r}（起点的状态里没有它）"))
        d = dm.diseases.get(o.disease)
        if d is None:
            out.append(Problem("(病)", None, o.disease, "没有这个病（或它的文件有问题，没读进来）"))
        elif not math.isfinite(o.t) or not math.isfinite(o.xi):
            out.append(Problem("(病)", None, o.name, f"起病时刻 {o.t!r}、强度 {o.xi!r} 要是有限数"))
    names = [o.name for o in onsets]
    out += [Problem("(病)", None, n, "同一个实例名用了两次；同一个病起两次要给两个 label") for n in sorted(set(names))
            if names.count(n) > 1]
    return out


def walk(dm: DiseaseModel, y0: np.ndarray, present0: np.ndarray, t0: float, t_stop: float, onsets, inputs,
         t_out=(), rtol: float = integrate.RTOL, atol=integrate.ATOL, solver: str = integrate.SOLVER,
         jacobian: str = integrate.JACOBIAN) -> Course:
    """From (t0, y0) to t_stop with the given onsets; ``inputs`` has ``inputs_at(c, t)`` and ``changes(c, t_a, t_b)``
    (a ``background.Schedule`` or a ``Held``).  Solver and Jacobian default to the group's (``integrate.SOLVER`` /
    ``integrate.JACOBIAN``); the rounding placements of every piece are in ``Course.snapped``.

    Pieces end at onset times; at an onset time the instances starting then act their
    on_onset in label order, and the next piece is compiled with them.  An output at
    an onset time shows the state just before it (at t0: after it), as in ``integrate.run``.
    """
    onsets = tuple(sorted(onsets, key=lambda o: (o.t, o.name)))
    found = problems_of(dm, onsets, t0)
    y, present = np.array(y0, dtype=float), np.array(present0, dtype=bool)
    atol_cell = np.broadcast_to(np.asarray(atol, dtype=float), (len(y),)).astype(float)
    ts, ys, ps, switches, stats, snapped = [], [], [], [], {}, {}
    if found or dm.model.compiled is None:
        found = found or list(dm.problems)
        return Course(np.zeros(0), np.zeros((0, len(y))), np.zeros((0, len(y)), bool), t0, y, present, found, [], {})
    outs = sorted(float(t) for t in t_out if t0 <= t <= t_stop)
    active: tuple[Onset, ...] = ()
    t, first = t0, True
    for t_k in sorted({o.t for o in onsets if t0 <= o.t <= t_stop} | {t_stop}):
        if t_k > t:
            c = compiled_for(dm, active)
            given = {**inputs.inputs_at(c, t), **local_inputs(c, active, t)}
            here = [o for o in outs if (t <= o if first else t < o) and o <= t_k]
            r = integrate.run(c, y, present, t, t_k, inputs0=given, changes=tuple(inputs.changes(c, t, t_k)),
                              t_out=here, rtol=rtol, atol=atol, solver=solver, jacobian=jacobian)
            for name, v in r.stats.items():
                stats[name] = stats.get(name, 0) + v
            rounding.merge(snapped, r.snapped)
            ts += r.t.tolist()
            ys += list(r.y)
            ps += list(r.present)
            switches += r.switches
            if r.stopped:
                return Course(np.array(ts), np.array(ys).reshape(len(ts), len(y)),
                              np.array(ps, dtype=bool).reshape(len(ts), len(y)), r.t_end, r.y_end, r.present_end,
                              r.stopped, switches, stats, snapped)
            y, present, t, first = np.where(r.present_end, r.y_end, 0.0), r.present_end.copy(), t_k, False
        for o in (o for o in onsets if o.t == t_k):
            c = compiled_for(dm, active)
            placed: list[tuple[int, float]] = []
            found = background.apply_jump(c, y, present,
                                          background.Jump(o.t, o.name, o.xi, dm.diseases[o.disease].on_onset),
                                          atol_cell, placed)
            rounding.note(snapped, c, placed, atol_cell)
            switches.append((o.t, o.name, "onset"))
            if found:
                return Course(np.array(ts), np.array(ys).reshape(len(ts), len(y)),
                              np.array(ps, dtype=bool).reshape(len(ts), len(y)), o.t, np.where(present, y, np.nan),
                              present, found, switches, stats, snapped)
            active = active + (o,)
    if first:   # t_stop == t0: only the onsets at t0 acted; outputs at t0 show the state after them
        for o in outs:
            ts.append(o)
            ys.append(np.where(present, y, np.nan))
            ps.append(present.copy())
    return Course(np.array(ts), np.array(ys).reshape(len(ts), len(y)), np.array(ps, dtype=bool).reshape(len(ts), len(y)),
                  t, np.where(present, y, np.nan), present, [], switches, stats, snapped)


# ------------------------------------------------------------- derivatives ---

def input_columns(c: Compiled, rhs: Rhs, t: float, y: np.ndarray, names, jac: AnalyticJacobian | None = None
                  ) -> dict[str, np.ndarray]:
    """d(rate of every cell) / d(input) for each named input, from the analytic Jacobian's chain rule.

    For an instance: d/dξ is the column of ``disease.intensity[label]``; d/d(onset time)
    is minus the column of ``disease.time_since_onset_h[label]`` (that input is t - t_onset).
    An input nothing compiled reads has a zero column.  The columns are ``AnalyticJacobian.inputs``: through the
    fluxes, derived quantities and small networks alike.
    """
    jac = jac or AnalyticJacobian(c, rhs)
    cols = jac.inputs(t, y).toarray()
    index = {name: j for j, name in enumerate(c.inputs)}
    return {name: cols[:, index[name]].copy() if name in index else np.zeros(c.n) for name in names}


def delta_slope(a: Action, xi: float) -> float:
    """dΔ/dξ for 7.2's three ways of scaling with intensity."""
    if a.scaling == "exp":
        return background.times_exp(a.value * a.intensity_scale, a.intensity_scale * xi)
    if a.scaling == "add":
        return a.intensity_scale
    return 0.0


def jump_derivatives(c: Compiled, y: np.ndarray, present: np.ndarray, actions, xi: float) -> tuple[np.ndarray, np.ndarray]:
    """(d y_after / d y_before on the diagonal, d y_after / dξ) of on_onset, the ops replayed in order.

    Each op changes only its own cell from that cell's value, so the state part is
    diagonal; a seed_log into an absent cell gives 0 there (no value before).  The
    state itself is changed by ``background.apply_jump`` only; this replays on a copy.
    """
    index, y, present = c.index(), np.array(y, dtype=float), np.array(present, dtype=bool)
    diag, dxi = np.ones(c.n), np.zeros(c.n)
    for a in actions:
        i, d, dd = index[a.var], background.delta(a, xi), delta_slope(a, xi)
        if a.op == "add":
            y[i] += d
            dxi[i] += dd
        elif a.op == "subtract":
            y[i] -= d
            dxi[i] -= dd
        elif a.op == "seed_log" and present[i]:
            new = np.logaddexp(y[i], d)
            gu, gd = math.exp(y[i] - new), math.exp(d - new)
            diag[i], dxi[i], y[i] = gu * diag[i], gu * dxi[i] + gd * dd, new
        elif a.op == "seed_log":
            diag[i], dxi[i], y[i], present[i] = 0.0, dd, d, True
        elif a.op == "scale_exp":       # e^Δ past the floats: on the log scale (background.times_exp)
            ex = lambda x: background.times_exp(x, d)               # noqa: E731
            diag[i], dxi[i], y[i] = ex(diag[i]), ex(dxi[i]) + ex(y[i]) * dd, ex(y[i])
        else:   # approach_one
            ex = lambda x: background.times_exp(x, -d)              # noqa: E731
            cross = (1.0 - y[i]) * math.exp(-d) * dd if background.LN_MIN <= -d <= background.LN_MAX and math.isfinite(dd) \
                else (1.0 - y[i]) * background.decayed_slope(a, xi)
            diag[i], dxi[i], y[i] = ex(diag[i]), ex(dxi[i]) + cross, 1.0 - ex(1.0 - y[i])
    return diag, dxi


# -------------------------------------------------------------------- rate ---

def factor_value(f: Factor, get, absent_value: float) -> tuple[float, dict[str, float]]:
    """A curve of a weighted sum (§2.2) and its gradient by name; 1.3's absent rules as in ``rhs``."""
    total, grad, all_absent = 0.0, {}, True
    for p in f.parts:
        x, gone = get(p.name)
        if gone:
            total += 0.0 if p.when_absent is None else p.when_absent
            continue
        all_absent = False
        v, dv = (x, 1.0) if p.curve is None else (background.curve(p.curve, p.params, x), curve_slope(p.curve, x, p.params))
        total += p.weight * v
        grad[p.name] = grad.get(p.name, 0.0) + p.weight * dv
    if all_absent and f.parts:
        return absent_value, {}
    slope = curve_slope(f.curve, total, f.params)
    return background.curve(f.curve, f.params, total), {k: slope * v for k, v in grad.items()}


def product(values: list[tuple[float, dict[str, float]]]) -> tuple[float, dict[str, float]]:
    out, grad = 1.0, {}
    for k, (v, g) in enumerate(values):
        others = math.prod(w for m, (w, _) in enumerate(values) if m != k)
        for name, d in g.items():
            grad[name] = grad.get(name, 0.0) + others * d
        out *= v
    return out, grad


class Hazard:
    """ln λ (per year) of one disease from a person's state, with its gradient (7.1)."""

    def __init__(self, d: Disease, cells: tuple[str, ...]):
        self.d, self.index = d, {name: i for i, name in enumerate(cells)}

    def log_rate(self, y: np.ndarray, present: np.ndarray, inputs: Mapping[str, float]) -> tuple[float, np.ndarray, dict]:
        """(ln λ per year, d/d cells, d/d inputs).  A term whose cell is absent is 0 (1.3, single source)."""
        def get(name: str):
            i = self.index.get(name)
            return (float(inputs[name]), False) if i is None else (float(y[i]), not present[i])
        value, gy, gin = self.d.intercept, np.zeros(len(self.index)), {}
        for f in self.d.terms:
            gates = [factor_value(g, get, g.when_absent if g.when_absent is not None else
                                  (1.0 if g.curve in curves.ABSENT_GATE_DEFAULT_ONE else 0.0)) for g in f.gates]
            v, g = product([factor_value(f, get, 0.0)] + gates)
            value += f.weight * v
            for name, dv in g.items():
                if name in self.index:
                    gy[self.index[name]] += f.weight * dv
                else:
                    gin[name] = gin.get(name, 0.0) + f.weight * dv
        return value, gy, gin

    def input_names(self) -> list[str]:
        return sorted({p.name for f in self.d.terms for g in (f,) + f.gates for p in g.parts if p.kind == "input"})


@dataclass
class Trajectory:
    """A person walked before onset: sample times, stored values (nan absent), present, and input values."""
    t: np.ndarray
    y: np.ndarray
    present: np.ndarray
    inputs: list[dict[str, float]]


def trajectory_of(course: Course, sch: background.Schedule, hz: Hazard) -> Trajectory:
    """A walked course as samples, with the inputs the propensity reads (bg.*, 6.4.5) taken from the schedule."""
    names = hz.input_names()
    inputs = [{n: (sch.ref_age + t / HOURS_PER_YEAR if n == CLOCK else sch.value(n, t)) for n in names}
              for t in course.t.tolist()]
    return Trajectory(course.t, course.y, course.present, inputs)


def on_line(hz: Hazard, tr: Trajectory, s: float) -> tuple[int, float, float]:
    """(segment i, ln λ per year at s, its derivative in s) with the state and inputs on the samples' straight lines;
    one sample (a pre-onset trajectory held whole at presentation, 写法约定 t6d 6.2): that sample, derivative 0."""
    if len(tr.t) == 1:
        v, _, _ = hz.log_rate(np.nan_to_num(tr.y[0]), tr.present[0], tr.inputs[0])
        return 0, v, 0.0
    i = min(int(np.searchsorted(tr.t, s, side="right")) - 1, len(tr.t) - 2)
    h = tr.t[i + 1] - tr.t[i]
    w = (s - tr.t[i]) / h
    both = tr.present[i] & tr.present[i + 1]
    on_end = tr.present[i] if w == 0 else tr.present[i + 1] if w == 1 else both
    y = np.nan_to_num((1 - w) * tr.y[i] + w * tr.y[i + 1]) if 0 < w < 1 else np.nan_to_num(tr.y[i if w == 0 else i + 1])
    dy = np.where(both, np.nan_to_num((tr.y[i + 1] - tr.y[i]) / h), 0.0)
    names = sorted(tr.inputs[i])
    x = {n: (1 - w) * tr.inputs[i][n] + w * tr.inputs[i + 1][n] for n in names}
    v, gy, gin = hz.log_rate(y, on_end, x)
    dlog = float(gy @ dy) + sum(d * (tr.inputs[i + 1][n] - tr.inputs[i][n]) / h for n, d in gin.items())
    return i, v, dlog


def onset_log_rate(hz: Hazard, tr: Trajectory, t: float) -> tuple[float, float]:
    """(ln λ_h(t), its derivative in t), per hour (λ_h = λ / 8766): the onset time's rate term as 写法约定 7.1 now
    has it (q4 12-14: 「不减 −∫_{t_from}^{t_onset} λ_{d,h}(s) ds 生存项」), on the samples' lines as
    ``onset_log_density``; t must lie within the samples."""
    lo, hi = float(tr.t[0]), float(tr.t[-1])
    if not lo <= t <= hi:
        raise ValueError(f"t = {t!r} must lie in the samples [{lo!r}, {hi!r}]")
    _, v, dlog = on_line(hz, tr, t)
    return v - math.log(HOURS_PER_YEAR), dlog


def onset_log_density(hz: Hazard, tr: Trajectory, t: float, t_from: float | None = None) -> tuple[float, float]:
    """(ln p(onset at t | person), its derivative in t), t in hours, density per hour.

    ln p = ln λ_h(t) - ∫_{t_from}^{t} λ_h(s) ds, λ_h = λ / 8766 (7.1 per year, 0.4).
    Between samples the state (and every input) is taken on the straight line
    between the two samples; a cell absent at either end is absent inside.  The
    integral is the trapezoid rule over the samples (and the partial interval up to
    t).  The derivative is that of this same quantity, exactly: d ln λ/dt from the
    gradient times the line's slope, minus the trapezoid's own derivative.
    ``t_from`` defaults to the first sample; t and t_from must lie within the samples.
    """
    t_from = float(tr.t[0]) if t_from is None else t_from
    lo, hi = float(tr.t[0]), float(tr.t[-1])
    if not (lo <= t_from <= hi and lo <= t <= hi):
        raise ValueError(f"t = {t!r}, t_from = {t_from!r} must lie in the samples [{lo!r}, {hi!r}]")
    lam = np.array([math.exp(hz.log_rate(np.nan_to_num(tr.y[k]), tr.present[k], tr.inputs[k])[0]) / HOURS_PER_YEAR
                    for k in range(len(tr.t))])
    cum = np.r_[0.0, np.cumsum(np.diff(tr.t) * (lam[1:] + lam[:-1]) / 2.0)]

    def at(s: float) -> tuple[float, float, float, float]:
        """(ln λ_h(s), d ln λ_h / ds, Λ(s), dΛ/ds) on the samples' lines."""
        i, v, dlog = on_line(hz, tr, s)
        lam_s = math.exp(v) / HOURS_PER_YEAR
        part = (s - tr.t[i]) * (lam[i] + lam_s) / 2.0
        dpart = (lam[i] + lam_s) / 2.0 + (s - tr.t[i]) * lam_s * dlog / 2.0
        return v - math.log(HOURS_PER_YEAR), dlog, cum[i] + part, dpart

    log_lam, dlog, big, dbig = at(t)
    return log_lam - (big - at(t_from)[2]), dlog - dbig


# ------------------------------------------------------------------ report ---

def check_report(dm: DiseaseModel, tag: str) -> str:
    m, ds = dm.model, dm.ds
    files = sorted(f for f in m.loaded.tree.docs if in_disease_file(m, f))
    mine = [p for p in m.problems if in_disease_file(m, p.file)] + ds.problems
    out = [f"病文件读核（{tag}）", "",
           f"病文件 {len(files)} 个，读通的病 {len(ds.diseases)} 个；问题 {len(mine)} 条，告警 {len(ds.warnings)} 条。"
           "每条一行：文件:行号: [病名] 位置: 哪里不对，按文件、行号排。", ""]
    out.append(render(mine).rstrip("\n") if mine else "没有问题。")
    out += ["", "告警（不算错，单列；约定 6.4 第 5 条：病文件读了 bg.*）：", ""]
    out.append(render(ds.warnings).rstrip("\n") if ds.warnings else "没有。")
    others = [p for p in m.problems if not in_disease_file(m, p.file)]
    if others:
        out += ["", f"病文件以外的问题 {len(others)} 条（见背景 / 机制读核；有它们时整个模型不编译，病也不走）。"]
    out += ["", "读通的病：", ""]
    for did in sorted(ds.diseases):
        d = ds.diseases[did]
        terms = ", ".join(p.name for f in d.terms for p in f.parts) or "（无）"
        out.append(f"- {did}（{d.name_ja} / {d.name_en}）{d.place.text()}：propensity 读 {terms}；on_onset {len(d.on_onset)} 条；"
                   f"fluxes {len(d.fluxes)} 条" + ("；名单外兜底" if d.catchall else ""))
    if not ds.diseases:
        out.append("（无）")
    out += ["", "这一批没核的段：", ""] + ([f"- {line}" for line in ds.not_checked] or ["（无）"])
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.disease", description="病文件读核（约定 7）")
    ap.add_argument("model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="病")
    args = ap.parse_args(argv)
    dm = load(Path(args.model))
    Path(args.out).write_bytes(check_report(dm, args.tag).encode("utf-8"))
    mine = [p for p in dm.problems if in_disease_file(dm.model, p.file)]
    print(f"{args.out}: 病 {len(dm.diseases)} 个，问题 {len(mine)} 条，告警 {len(dm.ds.warnings)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
