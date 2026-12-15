"""Check the background files against the convention (写法约定 定稿 t3 §6.1–6.4).

What is read, with every field name copied from §6:

- ``background_inputs`` (6.1): name, 日本語 / English names, optional unit, one
  of the six kinds of 6.2, and the prior of an unreported background: the
  presence (``link: constant`` with ``probability`` or ``link: logistic`` with
  ``intercept`` and ``terms``; either with optional multiplying ``gates``,
  6.2) and the kind's own distributions (``normal`` mean / sd, ``lognormal``
  median / log_sd).  A ``binary`` input's prior is the presence itself (6.1).
  Priors read only ``bg.age_years`` and other ``bg.*`` inputs, as a graph
  without cycles (6.2).
- ``baseline_shifts`` (6.3.1): target, source, op (add / scale_exp), weight.
- ``events`` (6.3.2): trigger (a past_event or recent_exposure input) and
  actions: var, op (add / subtract / seed_log / scale_exp / approach_one),
  value, scale_with_intensity (exp / add / none, not written = none, 7.2),
  intensity_scale (default 1.0, 7).
- ``fluxes`` of background files are checked by ``flux_schema`` like any other.
- disease files that read a ``bg.*`` name get a warning (6.4.5), listed apart.

Nothing is changed or defaulted beyond what the convention states; every
problem is collected and reported by ``file:line: where: what``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import model_config
from .flux_compile import Compiled, Loaded
from .flux_compile import load as load_fluxes
from .flux_schema import CLOCK, Factor, FluxSchema, Reader, is_disease_file
from .names import Place, closest
from .problems import Problem
from .schema import NONNEG, UNIT, Schema, describe
from .yaml_load import Tree, YMap, YSeq, where_join

KINDS = ("binary", "time_course", "chronic_condition", "subacute_state", "past_event", "recent_exposure")
INPUT_FIELDS = ("name", "name_ja", "name_en", "unit", "kind", "prior")
# 6.1: the prior's fields per kind; (required, optional).  A binary prior is a presence (below).
PRIOR_FIELDS = {
    "time_course": (("presence", "intensity", "start_age_years", "quit_probability", "quit_duration_years"), ()),
    "chronic_condition": (("presence", "duration_years"), ("severity",)),
    "subacute_state": (("presence", "duration_h"), ("severity",)),
    "past_event": (("presence", "years_ago"), ("severity",)),
    "recent_exposure": (("presence", "hours_before_presentation"), ("intensity",)),
}
LINKS = {"constant": ("probability",), "logistic": ("intercept", "terms")}   # 6.2; both may carry gates
DISTRIBUTIONS = {"normal": ("mean", "sd"), "lognormal": ("median", "log_sd")}  # 6.1
SD_RULE = "要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0）"   # t6; population's sd is §5's (0.0 allowed)
TERM_FIELDS = ("var", "kernel", "weight")
SHIFT_FIELDS = ("target", "source", "op", "weight")
SHIFT_OPS = ("add", "scale_exp")                                              # 6.3.1
EVENT_FIELDS = ("trigger", "actions")
ACTION_FIELDS = ("var", "op", "value", "scale_with_intensity", "intensity_scale")
ACTION_OPS = ("add", "subtract", "seed_log", "scale_exp", "approach_one")     # 6.3.2
SCALINGS = ("exp", "add", "none")                                             # 7.2
TRIGGER_KINDS = ("past_event", "recent_exposure")                             # 6.3.2
BACKGROUND_KEYS = ("background_inputs", "baseline_shifts", "events")
BACKGROUND_DIR = "background_mechanisms"
BG_NAME = re.compile(r"^bg\.[a-z0-9_]+(?:\.[a-z0-9_]+)*$")                    # 0.2


@dataclass(frozen=True)
class Term:
    name: str
    curve: str
    params: tuple[float, ...]
    weight: float


@dataclass(frozen=True)
class Link:
    """A probability: constant, or logistic(intercept + sum of terms); times the gates (6.2)."""
    link: str
    probability: float | None
    intercept: float | None
    terms: tuple[Term, ...]
    gates: tuple[Factor, ...]
    place: Place

    def reads(self) -> tuple[str, ...]:
        names = [t.name for t in self.terms] + [p.name for g in self.gates for p in g.parts]
        return tuple(sorted(set(names)))


@dataclass(frozen=True)
class Dist:
    family: str          # normal / lognormal
    a: float             # mean / median
    b: float             # sd / log_sd
    place: Place


@dataclass(frozen=True)
class BgInput:
    name: str
    name_ja: str | None
    name_en: str | None
    unit: str | None
    kind: str
    presence: Link
    dists: tuple[tuple[str, Dist], ...]        # (prior field, distribution), sorted by field
    quit: Link | None                          # time_course only
    place: Place

    def dist(self, key: str) -> Dist | None:
        return dict(self.dists).get(key)

    def reads(self) -> tuple[str, ...]:
        names = set(self.presence.reads()) | set(self.quit.reads() if self.quit else ())
        return tuple(sorted(names - {CLOCK}))


@dataclass(frozen=True)
class Shift:
    target: str
    source: str
    op: str
    weight: float
    place: Place


@dataclass(frozen=True)
class Action:
    var: str
    op: str
    value: float
    scaling: str
    intensity_scale: float
    place: Place


@dataclass(frozen=True)
class Event:
    trigger: str
    actions: tuple[Action, ...]
    place: Place


@dataclass
class BackgroundSchema:
    inputs: dict[str, BgInput] = field(default_factory=dict)
    order: tuple[str, ...] = ()                  # inputs, each after every input its prior reads
    shifts: list[Shift] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)   # 6.4.5: disease files reading bg.*
    config: object = None      # model_config.Config, set by ``load`` (6.4 第 2 条 reads two of its numbers; 0.1)


class BgReader(Reader):
    """flux_schema's reader (curves, gates, numbers) plus the names a background block may use."""

    def __init__(self, s: Schema, fs: FluxSchema, file: str, bg: BackgroundSchema, bg_names: set[str]):
        super().__init__(s, fs, file)
        self.bg, self.bg_names = bg, bg_names

    def need(self, m: YMap, where: str, required: tuple[str, ...]) -> None:
        for key in required:
            if key not in m:
                self.report(m.line, where, f"缺 {key}")

    def mapping(self, v: Any, line: int | None, where: str, what: str) -> YMap | None:
        if isinstance(v, YMap):
            return v
        self.report(line, where, f"{what}要写成映射，读到的是{describe(v)}")
        return None

    def bg_name(self, name: Any, line: int, where: str, clock: bool = True) -> str | None:
        """A background input (or the clock): what priors and baseline_shifts read."""
        if isinstance(name, str) and (name in self.bg_names or (clock and name == CLOCK)):
            return name
        if isinstance(name, str) and name in self.s.cells:
            self.report(line, where, f"{name} 是格；这里只能读 bg.age_years 和 background_inputs 里的 bg.*（约定 6.2、6.3）")
            return None
        return self.unknown_name(name, line, where, sorted(self.bg_names | ({CLOCK} if clock else set())))

    # ------------------------------------------------------------ priors ---
    def link(self, v: Any, line: int | None, where: str) -> Link | None:
        m = self.mapping(v, line, where, "")
        if m is None:
            return None
        kind = m.get("link")
        if kind not in LINKS:
            hint = closest(kind, list(LINKS)) if isinstance(kind, str) else None
            self.report(m.key_lines.get("link", m.line), where_join(where, "link"),
                        f"要写 constant / logistic 之一（约定 6.2），读到的是{describe(kind)}"
                        + (f"（最像：{hint}）" if hint else ""))
            self.unknown_fields(m, where, ("link", "gates") + LINKS["constant"] + LINKS["logistic"])
            return None
        self.unknown_fields(m, where, ("link", "gates") + LINKS[kind])
        self.need(m, where, LINKS[kind])
        prob = self.number(m, "probability", where, None) if kind == "constant" else None
        if prob is not None and not 0.0 <= prob <= 1.0:
            self.report(m.key_lines["probability"], where_join(where, "probability"),
                        f"probability 要在 0 到 1 之间，读到的是 {prob!r}")
        intercept = self.number(m, "intercept", where, None) if kind == "logistic" else None
        terms = self.terms(m, where) if kind == "logistic" else ()
        gates = self.gates(m, where)
        for g in gates:
            for p in g.parts:
                self.bg_name(p.name, g.place.line or m.line, g.place.where)
        return Link(kind, prob, intercept, terms, gates, Place(self.file, m.line, where))

    def terms(self, m: YMap, where: str) -> tuple[Term, ...]:
        seq = m.get("terms")
        if "terms" in m and not isinstance(seq, YSeq):
            self.report(m.key_lines["terms"], where_join(where, "terms"), f"要写成列表，读到的是{describe(seq)}")
            return ()
        out = []
        for i, item in enumerate(seq or ()):
            here = where_join(where_join(where, "terms"), i)
            t = self.mapping(item, None, here, "每一项")
            if t is None:
                continue
            self.unknown_fields(t, here, TERM_FIELDS, "kernel")
            self.need(t, here, ("var",))
            name = self.bg_name(t["var"], t.key_lines["var"], where_join(here, "var")) if "var" in t else None
            curve, params = self.curve(t, "kernel", here, required=True)
            weight = self.number(t, "weight", here, None)
            if name is not None and curve is not None and weight is not None:
                out.append(Term(name, curve, params, weight))
        return tuple(out)

    def dist(self, v: Any, line: int | None, where: str) -> Dist | None:
        m = self.mapping(v, line, where, "")
        if m is None:
            return None
        family = m.get("distribution")
        if family not in DISTRIBUTIONS:
            hint = closest(family, list(DISTRIBUTIONS)) if isinstance(family, str) else None
            self.report(m.key_lines.get("distribution", m.line), where_join(where, "distribution"),
                        f"要写 normal / lognormal 之一（约定 6.1），读到的是{describe(family)}"
                        + (f"（最像：{hint}）" if hint else ""))
            return None
        a_key, b_key = DISTRIBUTIONS[family]
        self.unknown_fields(m, where, ("distribution", a_key, b_key))
        a, b = self.number(m, a_key, where, None), self.number(m, b_key, where, None)
        if b is not None and not b > 0:
            self.report(m.key_lines[b_key], where_join(where, b_key), f"{b_key} {SD_RULE}，读到的是 {b!r}")
        if family == "lognormal" and a is not None and not a > 0:
            self.report(m.key_lines[a_key], where_join(where, a_key), f"lognormal 的 median 要 > 0，读到的是 {a!r}")
        if a is None or b is None:
            return None
        return Dist(family, a, b, Place(self.file, m.line, where))

    def background_input(self, item: Any, where: str) -> BgInput | None:
        self.bad = False
        m = self.mapping(item, None, where, "每个背景输入")
        if m is None:
            return None
        self.unknown_fields(m, where, INPUT_FIELDS)
        self.need(m, where, ("name", "name_ja", "name_en", "kind", "prior"))
        for key in ("name_ja", "name_en", "unit"):
            if key in m and not (isinstance(m[key], str) and m[key]):
                self.report(m.key_lines[key], where_join(where, key), f"要写文字，读到的是{describe(m[key])}")
        name, kind = m.get("name"), m.get("kind")
        if "kind" in m and kind not in KINDS:
            hint = closest(kind, list(KINDS)) if isinstance(kind, str) else None
            self.report(m.key_lines["kind"], where_join(where, "kind"),
                        f"不在约定 6.2 的六种里：{describe(kind)}" + (f"（最像：{hint}）" if hint else ""))
            kind = None
        here = where_join(where, "prior")
        if kind == "binary" and "prior" in m:
            presence, dists, quit = self.link(m["prior"], m.key_lines["prior"], here), (), None
        elif kind is not None and "prior" in m:
            presence, dists, quit = self.prior(m["prior"], m.key_lines["prior"], here, kind)
        else:
            presence, dists, quit = None, (), None
        if self.bad or not isinstance(name, str) or presence is None:
            return None
        text = lambda key: m[key] if isinstance(m.get(key), str) else None   # noqa: E731
        return BgInput(name, text("name_ja"), text("name_en"), text("unit"), kind, presence, dists, quit,
                       Place(self.file, m.line, where))

    def prior(self, v: Any, line: int, where: str, kind: str):
        m = self.mapping(v, line, where, "prior ")
        if m is None:
            return None, (), None
        required, optional = PRIOR_FIELDS[kind]
        self.unknown_fields(m, where, required + optional)
        self.need(m, where, required)
        presence = self.link(m["presence"], m.key_lines["presence"], where_join(where, "presence")) \
            if "presence" in m else None
        quit = self.link(m["quit_probability"], m.key_lines["quit_probability"],
                         where_join(where, "quit_probability")) if "quit_probability" in m else None
        dists = []
        for key in sorted(k for k in required + optional if k not in ("presence", "quit_probability")):
            if key in m:
                d = self.dist(m[key], m.key_lines[key], where_join(where, key))
                if d is not None:
                    dists.append((key, d))
        return presence, tuple(dists), quit

    # ---------------------------------------------------- writing blocks ---
    def shift(self, item: Any, where: str) -> Shift | None:
        self.bad = False
        m = self.mapping(item, None, where, "每条 baseline_shifts ")
        if m is None:
            return None
        self.unknown_fields(m, where, SHIFT_FIELDS)
        self.need(m, where, ("source", "op", "weight"))
        target = self.written(m, "target", where)
        source = self.bg_name(m["source"], m.key_lines["source"], where_join(where, "source")) if "source" in m else None
        op = self.choice(m, "op", where, SHIFT_OPS, "") if "op" in m else None
        weight = self.number(m, "weight", where, None)
        cell = self.s.cells.get(target) if target else None
        if cell is not None and op == "scale_exp" and cell.scale != "linear":
            self.report(m.key_lines["op"], where_join(where, "op"),
                        f"scale_exp 是给 linear 格的（约定 6.3 第 1 条：log / log_capacity / signed 格用 add），"
                        f"{target} 是 {cell.scale}")
        if cell is not None and cell.absent_by_default and cell.scale == "log":
            self.report(m.key_lines["target"], where_join(where, "target"),
                        f"{target} 是 absent_by_default 的 log 格，20 岁时不在（约定 1.3），没有可以偏移的值")
        if self.bad or None in (target, source, op, weight):
            return None
        return Shift(target, source, op, weight, Place(self.file, m.line, where))

    def event(self, item: Any, where: str) -> Event | None:
        self.bad = False
        m = self.mapping(item, None, where, "每个 events ")
        if m is None:
            return None
        self.unknown_fields(m, where, EVENT_FIELDS)
        self.need(m, where, EVENT_FIELDS)
        trigger = self.bg_name(m["trigger"], m.key_lines["trigger"], where_join(where, "trigger"), clock=False) \
            if "trigger" in m else None
        if trigger is not None:
            kind = self.bg.inputs[trigger].kind if trigger in self.bg.inputs else None
            if kind is not None and kind not in TRIGGER_KINDS:
                self.report(m.key_lines["trigger"], where_join(where, "trigger"),
                            f"{trigger} 是 {kind}；events 只由 past_event / recent_exposure 触发（约定 6.3 第 2 条）")
        seq = m.get("actions")
        if "actions" in m and not (isinstance(seq, YSeq) and len(seq)):
            self.report(m.key_lines["actions"], where_join(where, "actions"), f"要写成非空列表，读到的是{describe(seq)}")
            seq = None
        actions = [self.action(a, where_join(where_join(where, "actions"), i)) for i, a in enumerate(seq or ())]
        bad = self.bad or any(a is None for a in actions)
        if bad or trigger is None or not actions:
            self.bad = True
            return None
        return Event(trigger, tuple(actions), Place(self.file, m.line, where))

    def action(self, item: Any, where: str) -> Action | None:
        before, self.bad = self.bad, False
        m = self.mapping(item, None, where, "每个动作")
        if m is None:
            return None
        self.unknown_fields(m, where, ACTION_FIELDS)
        self.need(m, where, ("op", "value"))   # scale_with_intensity: 7.2「none 或省略」
        var = self.written(m, "var", where)
        op = self.choice(m, "op", where, ACTION_OPS, "") if "op" in m else None
        value = self.number(m, "value", where, None)
        scaling = self.choice(m, "scale_with_intensity", where, SCALINGS, "") if "scale_with_intensity" in m else "none"
        scale = self.number(m, "intensity_scale", where, 1.0)   # 7: 可选，默认 1.0
        cell = self.s.cells.get(var) if var else None
        if cell is not None and op:
            rule = action_rule(op, cell)
            if rule:
                self.report(m.key_lines["op"], where_join(where, "op"), rule)
        if op == "approach_one" and value is not None and value < 0 and scaling in ("exp", "none"):
            self.report(m.key_lines["value"], where_join(where, "value"),
                        f"approach_one 要 Δ ≥ 0（约定 7.2），value {value!r} 配 scale_with_intensity: {scaling} 时 Δ 恒为负")
        bad, self.bad = self.bad, before or self.bad
        if bad or None in (var, op, value, scaling, scale) or op == "" or scaling == "":
            return None
        return Action(var, op, value, scaling, scale, Place(self.file, m.line, where))


def action_rule(op: str, cell) -> str | None:
    """What 6.3.2 / 7.2 say each op is for; None when this cell is one of them.

    add / subtract: every scale (7.2: linear, signed, log_capacity, and a log cell
    that is there -- whether it is there is known only when the event acts).
    """
    where = f"{cell.name} 是 {cell.scale}、{cell.category}" + ("、absent_by_default" if cell.absent_by_default else "")
    if op == "seed_log" and cell.scale != "log":
        return f"seed_log 只用于 scale: log 的格（约定 7.2），{where}"
    if op == "scale_exp" and not (cell.scale == "linear" and cell.domain in (NONNEG, UNIT)):
        return f"scale_exp 只用于 linear 的不为负或 0 到 1 格（约定 6.3 第 2 条、7.2），{where}"
    if op == "approach_one" and not (cell.scale == "linear" and cell.domain == UNIT):
        return f"approach_one 专用于 0 到 1 的比例 / 占有率格（约定 6.3 第 2 条、7.2），{where}"
    return None


# ------------------------------------------------------------------ files ---

def check_background(tree: Tree, s: Schema, fs: FluxSchema) -> BackgroundSchema:
    """Every background block of every file; all problems at once."""
    bg = BackgroundSchema()
    sink = FluxSchema(inputs=dict(fs.inputs), derived=dict(fs.derived))
    docs = [(d, tree.docs[d]) for d in sorted(tree.docs) if isinstance(tree.docs[d], YMap)]
    named = {}
    for display, doc in docs:
        for i, item in enumerate(doc.get("background_inputs") if isinstance(doc.get("background_inputs"), YSeq) else ()):
            if isinstance(item, YMap) and isinstance(item.get("name"), str):
                named.setdefault(item["name"], (display, item, i))
    bg_names = set(named)
    for display, doc in docs:
        r = BgReader(s, sink, display, bg, bg_names)
        if is_disease_file(doc):
            bg.warnings.extend(disease_reads(display, doc, ""))
            continue
        for key in BACKGROUND_KEYS:
            if key not in doc:
                continue
            if f"/{BACKGROUND_DIR}/" not in f"/{display}":
                r.report(doc.key_lines[key], key, f"{key} 要写在 {BACKGROUND_DIR}/ 里（约定 6.1、6.3）")
            if not isinstance(doc[key], YSeq):
                r.report(doc.key_lines[key], key, f"要写成列表，读到的是{describe(doc[key])}")
        for i, item in enumerate(seq_of(doc, "background_inputs")):
            got = r.background_input(item, where_join("background_inputs", i))
            if got is not None:
                register(bg, s, r, got, item)
    order_inputs(bg)
    for display, doc in docs:
        if is_disease_file(doc):
            continue
        r = BgReader(s, sink, display, bg, bg_names)
        for i, item in enumerate(seq_of(doc, "baseline_shifts")):
            got = r.shift(item, where_join("baseline_shifts", i))
            if got is not None:
                bg.shifts.append(got)
        for i, item in enumerate(seq_of(doc, "events")):
            got = r.event(item, where_join("events", i))
            if got is not None:
                bg.events.append(got)
    bg.problems.extend(sink.problems)
    return bg


def seq_of(doc: YMap, key: str) -> YSeq:
    v = doc.get(key)
    return v if isinstance(v, YSeq) else YSeq(0)


def register(bg: BackgroundSchema, s: Schema, r: BgReader, got: BgInput, item: YMap) -> None:
    line, where = item.key_lines["name"], where_join(got.place.where, "name")
    if got.name == CLOCK:
        r.report(line, where, f"{CLOCK} 是程序自带的只读时钟（约定 6.4 第 1 条），不在 background_inputs 里定义")
        return
    if not BG_NAME.match(got.name):
        r.report(line, where, f"背景输入的名字 {got.name} 不合约定 0.2（bg.名字；小写英文字母、数字、下划线、点）")
        return
    other = bg.inputs.get(got.name) or s.names.entry(got.name)
    if other is not None:
        place = other.place.text()
        r.report(line, where, f"名字 {got.name} 重复（另一处在 {place}）")
        return
    bg.inputs[got.name] = got
    s.names.add("background", got.name, got.place)


def order_inputs(bg: BackgroundSchema) -> None:
    """Each input after the inputs its prior reads (6.2: a graph without cycles); ties by name."""
    deps = {n: [d for d in bg.inputs[n].reads() if d in bg.inputs] for n in sorted(bg.inputs)}
    order, done = [], set()
    while len(order) < len(deps):
        ready = [n for n in sorted(deps) if n not in done and all(d in done for d in deps[n])]
        if not ready:
            break
        order.append(ready[0])
        done.add(ready[0])
    for n in sorted(set(deps) - done):
        p = bg.inputs[n].place
        waits = ", ".join(d for d in deps[n] if d not in done)
        bg.problems.append(Problem(p.file, p.line, p.where, f"{n} 的先验读 {waits}，它们互相读成了环（约定 6.2 要无环）"))
        del bg.inputs[n]
    bg.order = tuple(order)


def disease_reads(file: str, v: Any, where: str) -> list[Problem]:
    """Every bg.* name a disease file reads (6.4.5: a disease reads only the patient's weights)."""
    out = []
    if isinstance(v, YMap):
        for key, sub in v.items():
            here = where_join(where, key)
            if isinstance(sub, str) and sub.startswith("bg."):
                out.append(Problem(file, v.key_lines.get(key, v.line), here,
                                   f"病文件读了 {sub}：约定 6.4 第 5 条说病文件只读病人权重，不直接读 bg.*（告警）"))
            else:
                out.extend(disease_reads(file, sub, here))
    elif isinstance(v, YSeq):
        for i, sub in enumerate(v):
            out.extend(disease_reads(file, sub, where_join(where, i)))
    return out


# ------------------------------------------------------------------ entry ---

@dataclass
class Model:
    loaded: Loaded
    background: BackgroundSchema
    compiled: Compiled | None              # None while there is any problem
    problems: list[Problem]
    warnings: list[Problem]
    not_checked: list[str]
    treatments: object = None              # batch 5: treatment_schema.TreatmentSchema (约定 8)
    config: object = None                  # model_config.Config (约定 0.1); None when the file has a problem


def load(root: Path, parser: str = "auto") -> Model:
    """Read, check (cells, population, fluxes, background, treatments, model_config.yaml) and compile a model
    directory.  model_config.yaml's problems are the model's (约定 0.1: 加载时报错停下; no compiled model); its
    ``Config`` hangs on the Model, and on the background and treatment schemas that read numbers from it."""
    from .treatment_schema import check_treatments   # it reads distributions with this module's reader
    loaded = load_fluxes(Path(root), parser=parser)
    bg = check_background(loaded.tree, loaded.schema, loaded.fluxes)
    tx = check_treatments(loaded.tree, loaded.schema, loaded.fluxes)
    config, found = model_config.check(loaded.tree)
    bg.config = tx.config = config
    problems = loaded.problems + bg.problems + tx.problems + found
    return Model(loaded, bg, loaded.compiled if not problems else None, problems, bg.warnings,
                 drop_keys(loaded.not_checked, BACKGROUND_KEYS), tx, config)


def drop_keys(lines: list[str], keys: tuple[str, ...]) -> list[str]:
    """``file: k1, k2`` lines with the keys this module checks taken out (empty lines dropped)."""
    out = []
    for line in lines:
        head, sep, tail = line.partition(": ")
        names = tail.split(", ") if sep else []
        if sep and any(k in keys for k in names):
            rest = [k for k in names if k not in keys]
            if rest:
                out.append(f"{head}: {', '.join(rest)}")
            continue
        out.append(line)
    return out

