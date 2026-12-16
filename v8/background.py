"""One person's background, and what the walk from the reference age to presentation reads from it
(写法约定 定稿 t3 §5, §6.2–6.4).

A person's background is, for every background input, whether it is there and
the kind's own numbers (6.1).  Reported items are taken as given; everything
not reported is drawn from the prior the model files write.  A time_course
(t6c 6.4 第 2 条) is read in this order: ``segments`` drive it (a ``pack_years``
beside them is kept as given, not read: ``not_used`` prints it with the
segments' own pack-years); ``pack_years`` alone: 0 = present false, > 0 = the
prior fills the start age, whether and how long ago quit, then intensity =
pack_years / D over that span D (D <= 0 is taken as the span of
pack_years_min_span_years ending where it ends: model_config.yaml, t6h 6.4
第 2 条); ``present: true`` alone:
all from the prior.  Each input is
drawn after the inputs its prior reads (6.2), and the prior is evaluated at the
presentation age with those inputs' values at that moment.

Time runs in hours from the reference age (5: ``reference_age_years``).  The
6.2 table, literally:

==================  ================================================  =======================
kind                on from (age)                                     value while on
==================  ================================================  =======================
binary              the reference age                                 1.0
time_course         each exposure's [start_age_years, end_age_years]  its intensity
chronic_condition   max(ref, age_t0 - duration_years)                 exp(severity) (1.0 if none)
subacute_state      max(ref, age_t0 - duration_h / 8766)              exp(severity) (1.0 if none)
past_event          max(ref, age_t0 - years_ago)                      exp(severity) (1.0 if none)
recent_exposure     age_t0 - hours_before_presentation                exp(intensity) (1.0 if none)
==================  ================================================  =======================

``bg.age_years`` is the read-only clock: ref + t / 8766 (6.4.1).  A past_event
or recent_exposure fires its ``events`` once when it comes on (6.3.2);
``baseline_shifts`` act once at the reference age (6.3.1).  Nothing is clipped:
a value pushed out of its cell's domain, a probability outside 0..1, an
exposure intensity not > 0 are reported by name and the person stops.

t5c 6.2, the two cases that do not stop (literally):

- presentation age below the reference age: no adult walk; only the
  baseline_shifts, then every subacute_state / recent_exposure comes on in the
  short window [min(t_ev), t0] and the walk runs there (hours before
  presentation; the window starts are t0 - duration_h and t0 -
  hours_before_presentation, the 20.0 floor of the table cannot apply below 20).
  With no such item the person stays at the state after the baseline_shifts.
  binary items are on over the whole walk (the table: 全程); time_course,
  chronic_condition and past_event items are not applied (they belong to the
  adult walk) and are listed in ``Schedule.skipped``.
- a recent_exposure whose t_ev is before the reference age: it comes on (and
  its events fire) at max(reference age, t_ev).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np

from . import absent, curves, rounding
from .background_schema import Action, BackgroundSchema, BgInput, Dist, Link, Shift
from .flux_compile import HOURS_PER_YEAR, Compiled
from .flux_schema import CLOCK, Factor
from .integrate import Change
from .names import closest
from .problems import Problem

# What a reported item may give, per kind (6.1's prior fields, as the person's own numbers).
WHEN = {"chronic_condition": "duration_years", "subacute_state": "duration_h", "past_event": "years_ago",
        "recent_exposure": "hours_before_presentation"}
XI = {"chronic_condition": "severity", "subacute_state": "severity", "past_event": "severity",
      "recent_exposure": "intensity"}
SEGMENT_FIELDS = ("start_age_years", "end_age_years", "intensity")
# t6c 6.4 第 2 条: a time_course may be reported as pack_years (alone: folded into the intensity; beside segments:
# kept as given, not read).
CARRIED = {"time_course": ("pack_years",)}
NOT_USED = "给了 segments，以 segments 为准；pack_years 只作元信息、不重复叠加（约定 t6c 6.4 第 2 条）"
# 写法约定 t6h 6.4 第 2 条: pack_years > 0 alone and a drawn span D <= 0 -> 「不重抽，固定止点不动（若 end_age <= 0 则取
# end_age = min(age_t0, pack_years_end_age_floor_years)）、令 start_age = max(0.0, end_age - pack_years_min_span_years)
# （两参数均从 model/model_config.yaml 读取）」: both from the model's Config (``bg.config``, 0.1), passed to one_item.
# t6d 6.4 第 2 条 (q6 第 4 条): a time_course reported without segments may also give these (start_age_years >= 0
# and <= age_t0; currently_active true / false; quit_duration_years > 0, not with currently_active: true); what is
# given is taken, the rest drawn from the prior.
TIME_COURSE_OWN = ("start_age_years", "currently_active", "quit_duration_years")
SHORT = ("subacute_state", "recent_exposure")   # t5c 6.2: what still comes on below the reference age
STREAM = 1   # labels the background's random streams apart from the population draw's (a seed label, not a model number)


@dataclass(frozen=True)
class Item:
    """One background input of one person."""
    name: str
    kind: str
    present: bool
    reported: bool
    when: float | None = None                  # duration_years / duration_h / years_ago / hours_before_presentation
    xi: float | None = None                    # severity / intensity: ξ (None = neither written nor reported)
    segments: tuple[tuple[float, float | None, float], ...] = ()   # time_course: (start age, end age | None, intensity)
    carried: tuple[tuple[str, Any], ...] = ()  # reported numbers kept as given (CARRIED)
    notes: tuple[str, ...] = ()                # what was done that does not stop the person (pack_years span)

    def level(self) -> float:
        """The value while on (6.2): exp(ξ), 1.0 when there is no ξ."""
        return 1.0 if self.xi is None else math.exp(self.xi)


@dataclass(frozen=True)
class Jump:
    """An events entry firing at time t (hours from the reference age) with the trigger's ξ."""
    t: float
    trigger: str
    xi: float
    actions: tuple[Action, ...]


@dataclass
class Schedule:
    ref_age: float
    age_t0: float
    t_end: float                                    # hours from the reference age to presentation
    windows: dict[str, list[tuple[float, float, float]]] = field(default_factory=dict)  # name -> (on, off, value)
    jumps: list[Jump] = field(default_factory=list)
    t_start: float = 0.0                            # where the walk starts (below the reference age: the short window)
    skipped: list[str] = field(default_factory=list)   # below the reference age: present items not applied (6.2)
    binary: frozenset = frozenset()                 # present binary items

    @property
    def young(self) -> bool:
        """Presentation below the reference age (t5c 6.2): no adult walk."""
        return self.age_t0 < self.ref_age

    def at_reference(self, name: str) -> float:
        """A baseline_shifts source: its value at the reference age (6.3 第 3 条: source 取 20 岁时刻值).

        Below the reference age only binary items are on there (全程); the clock reads the reference age.
        """
        if name == CLOCK:
            return self.ref_age
        if not self.young:
            return self.value(name, 0.0)
        return 1.0 if name in self.binary else 0.0

    def value(self, name: str, t: float) -> float:
        """The input's value at time t (a switch at t has already happened; a window open to
        presentation is still on at presentation)."""
        return sum(v for on, off, v in self.windows.get(name, ()) if on <= t < off or on <= t == off == self.t_end)

    def times(self) -> list[float]:
        return sorted({x for w in self.windows.values() for on, off, _ in w for x in (on, off)
                       if self.t_start < x < self.t_end})

    def inputs_at(self, c: Compiled, t: float) -> dict[str, float | tuple[float, float]]:
        """Every input the compiled fluxes read, at time t, as ``integrate.run`` takes them."""
        out: dict[str, float | tuple[float, float]] = {}
        for name in c.inputs:
            if name == CLOCK:
                out[name] = (self.ref_age + t / HOURS_PER_YEAR, 1.0 / HOURS_PER_YEAR)
            elif name in self.windows:
                out[name] = self.value(name, t)
            elif name.startswith("input."):   # 约定 8 第 2 条：a treatment that is off reads 0.0
                out[name] = 0.0
        return out

    def changes(self, c: Compiled, t_a: float, t_b: float) -> tuple[Change, ...]:
        """Input switches strictly inside (t_a, t_b), merged per time, only for inputs the fluxes read."""
        read = [n for n in c.inputs if n in self.windows]
        out = []
        for t in self.times():
            if t_a < t < t_b:
                given = {n: self.value(n, t) for n in read if self.value(n, t) != self.value(n, before(t))}
                if given:
                    out.append(Change(t, inputs=given))
        return tuple(out)


def before(t: float) -> float:
    return float(np.nextafter(t, -np.inf))


# ----------------------------------------------------------------- priors ---

def curve(name: str, params: tuple[float, ...], x: float) -> float:
    return float(curves.apply(name, np.array([x]), np.array([params]))[0])


def gate_value(g: Factor, value) -> float:
    z = sum(p.weight * (value(p.name) if p.curve is None else curve(p.curve, p.params, value(p.name)))
            for p in g.parts)
    return curve(g.curve, g.params, z)


def probability(link: Link, value) -> float:
    """6.2: constant probability, or logistic(intercept + sum of weight * kernel(var)); times every gate."""
    if link.link == "constant":
        p = link.probability
    else:
        s = link.intercept + sum(t.weight * curve(t.curve, t.params, value(t.name)) for t in link.terms)
        p = 1.0 / (1.0 + math.exp(-s)) if s >= 0 else math.exp(s) / (1.0 + math.exp(s))
    for g in link.gates:
        p *= gate_value(g, value)
    return p


def sample(d: Dist, z: float) -> float:
    return d.a + d.b * z if d.family == "normal" else d.a * math.exp(d.b * z)


# ------------------------------------------------------------------- draw ---

def item_value(item: Item, age: float, ref: float, age_t0: float) -> float:
    """The 6.2 value of one item at one age (used for priors read at the presentation age)."""
    if not item.present:
        return 0.0
    if item.kind == "binary":
        return 1.0
    if item.kind == "time_course":
        return sum(i for start, end, i in item.segments if start <= age <= (age_t0 if end is None else end))
    return item.level() if on_age(item, ref, age_t0) <= age <= age_t0 else 0.0


def on_age(item: Item, ref: float, age_t0: float) -> float:
    """The 6.2 start age.  recent_exposure: max(ref, t_ev) (t5c 6.2: an exposure before the reference age is
    moved to it).  Below the reference age subacute_state and recent_exposure start at t0 minus their hours."""
    if age_t0 < ref and item.kind in SHORT:
        return age_t0 - item.when / HOURS_PER_YEAR
    if item.kind == "chronic_condition":
        return max(ref, age_t0 - item.when)
    if item.kind == "subacute_state":
        return max(ref, age_t0 - item.when / HOURS_PER_YEAR)
    if item.kind == "past_event":
        return max(ref, age_t0 - item.when)
    return max(ref, age_t0 - item.when / HOURS_PER_YEAR)   # recent_exposure


def draw(bg: BackgroundSchema, ref: float, age_t0: float, reported: Mapping[str, Mapping[str, Any]],
         seed: int, person: int) -> tuple[dict[str, Item], list[Problem]]:
    """Every background input of one person: reported as given, the rest from the prior (6.1, 6.2)."""
    problems = check_reported(bg, reported, age_t0)
    items: dict[str, Item] = {}
    names = sorted(bg.inputs)

    def value(name: str) -> float:
        return age_t0 if name == CLOCK else item_value(items[name], age_t0, ref, age_t0)

    for name in bg.order:
        inp = bg.inputs[name]
        rng = np.random.default_rng([seed, STREAM, person, names.index(name)])
        u_presence, u_quit = rng.random(2)                     # drawn whatever is reported: fixed streams
        fields = sorted(k for k, _ in inp.dists)
        z = dict(zip(fields, rng.standard_normal(len(fields)).tolist()))
        got, found = one_item(inp, reported.get(name), value, u_presence, u_quit, z, age_t0, person, bg.config)
        problems += found
        items[name] = got
    return items, problems


def one_item(inp: BgInput, given: Mapping | None, value, u_presence: float, u_quit: float, z: dict,
             age_t0: float, person: int, config) -> tuple[Item, list[Problem]]:
    """``config``: the model's ``model_config.Config`` (6.4 第 2 条's two pack_years numbers)."""
    problems: list[Problem] = []
    where = f"第 {person} 个人 {inp.name}"
    given = dict(given or {})
    if "present" in given:
        present = bool(given["present"])
        if inp.kind == "time_course" and "segments" not in given and given.get("pack_years") == 0:
            present = False                    # t6c 6.4 第 2 条: pack_years == 0 = present: false
    else:
        p = probability(inp.presence, value)
        if not 0.0 <= p <= 1.0:
            problems.append(Problem(inp.place.file, inp.place.line, where,
                                    f"存在概率算出 {p!r}，不在 0 到 1 之间（约定 6.2：p = p_raw × ∏ gates）"))
            return Item(inp.name, inp.kind, False, False), problems
        present = u_presence < p
    reported = bool(given)
    if not present or inp.kind == "binary":
        return Item(inp.name, inp.kind, present, reported), problems
    pick = lambda key: given[key] if key in given else (   # noqa: E731
        sample(inp.dist(key), z[key]) if inp.dist(key) is not None else None)
    if inp.kind == "time_course":
        carried = tuple((k, given[k]) for k in CARRIED["time_course"] if k in given)
        notes: tuple[str, ...] = ()

        def own(key: str):
            """A given number of TIME_COURSE_OWN taken when finite (else already a problem by name), else the prior."""
            return given[key] if finite(given.get(key)) else (
                sample(inp.dist(key), z[key]) if inp.dist(key) is not None else None)

        def quit_end() -> float | None:
            """t6d 6.4 第 2 条: the case's currently_active / quit_duration_years first, the prior for the rest."""
            if given.get("currently_active") is True:
                quits = False
            elif given.get("currently_active") is False or "quit_duration_years" in given:
                quits = True
            else:
                quits = u_quit < probability(inp.quit, value)
            return age_t0 - own("quit_duration_years") if quits else None

        if "segments" in given:
            segs = tuple((float(s["start_age_years"]), None if s["end_age_years"] is None else float(s["end_age_years"]),
                          float(s["intensity"])) for s in given["segments"])
        elif finite(given.get("pack_years")) and given["pack_years"] > 0:   # t6c 6.4 第 2 条: the prior fills the span, the dose fills the intensity
            end = quit_end()
            start, stop = own("start_age_years"), (age_t0 if end is None else end)
            if not stop - start > 0:       # t6d 6.4 第 2 条: not drawn again; the end kept (floored when <= 0)
                was = (start, stop)
                if stop <= 0:
                    stop = min(age_t0, config.model["pack_years_end_age_floor_years"])
                    end = None if end is None else stop
                start = max(0.0, stop - config.model["pack_years_min_span_years"])
                notes = (f"{where}：起止 {was[0]:g} 到 {was[1]:g} 岁，跨度 {was[1] - was[0]:g} 年 <= 0，不重抽，取 "
                         f"{start:g} 到 {stop:g} 岁（约定 t6h 6.4 第 2 条）",)
            segs = ((start, end, float(given["pack_years"]) / (stop - start)),)
        else:
            end = quit_end()
            segs = ((own("start_age_years"), end, pick("intensity")),)
        for start, end, intensity in segs:
            if not intensity > 0:
                problems.append(Problem(inp.place.file, inp.place.line, where,
                                        f"暴露强度 intensity = {intensity!r}，约定 6.2 说它 > 0"))
        return Item(inp.name, inp.kind, True, reported, segments=segs, carried=carried, notes=notes), problems
    return Item(inp.name, inp.kind, True, reported, when=pick(WHEN[inp.kind]), xi=pick(XI[inp.kind])), problems


def check_reported(bg: BackgroundSchema, reported: Mapping[str, Mapping[str, Any]],
                   age_t0: float | None = None) -> list[Problem]:
    """A reported item: a known input, ``present`` true / false, and only its kind's own numbers (a time_course's
    ``TIME_COURSE_OWN`` as t6d 6.4 第 2 条 bounds them; start_age_years <= age_t0 when that is given)."""
    out = []
    for name in sorted(reported):
        given = reported[name]
        inp = bg.inputs.get(name)
        if inp is None:
            hint = closest(str(name), sorted(bg.inputs))
            out.append(Problem("(背景)", None, str(name), "没有这个背景输入" + (f"（最像：{hint}）" if hint else "")))
            continue
        allowed = ("present",) + (("segments",) + TIME_COURSE_OWN if inp.kind == "time_course" else
                                  ((WHEN[inp.kind], XI[inp.kind]) if inp.kind in WHEN else ())) + CARRIED.get(inp.kind, ())
        if "present" not in given:
            out.append(Problem("(背景)", None, name, "报告了的背景要写 present: true / false"))
        for key in sorted(given):
            if key not in allowed:
                out.append(Problem("(背景)", None, f"{name}.{key}", f"{inp.kind} 的背景没有这一项（能给：{', '.join(allowed)}）"))
        if "present" in given and not isinstance(given["present"], bool):
            out.append(Problem("(背景)", None, f"{name}.present", f"要 true / false，给的是 {given['present']!r}"))
        if given.get("present") is False and len(given) > 1:
            out.append(Problem("(背景)", None, name, "写了没有（present: false），又给了它的数"))
        for key in (WHEN.get(inp.kind), XI.get(inp.kind)) + CARRIED.get(inp.kind, ()):
            if key in given and not finite(given[key]):
                out.append(Problem("(背景)", None, f"{name}.{key}", f"要一个有限的数，给的是 {given[key]!r}"))
        if inp.kind == "time_course":
            out += check_time_course_own(name, given, age_t0)
        if finite(given.get("pack_years")) and given["pack_years"] < 0:
            out.append(Problem("(背景)", None, f"{name}.pack_years", f"给的是 {given['pack_years']!r}：约定 t6c 6.4 第 2 条只写了 "
                               "pack_years == 0 和 > 0 两种"))
        for i, seg in enumerate(given.get("segments", ()) or ()):
            ok = isinstance(seg, Mapping) and set(seg) == set(SEGMENT_FIELDS) and finite(seg["start_age_years"]) \
                and finite(seg["intensity"]) and (seg["end_age_years"] is None or finite(seg["end_age_years"]))
            if not ok:
                out.append(Problem("(背景)", None, f"{name}.segments[{i}]",
                                   "每段要写 start_age_years、end_age_years（至今写 null）、intensity 三个数"))
    return out


def check_time_course_own(name: str, given: Mapping[str, Any], age_t0: float | None) -> list[Problem]:
    """t6d 6.4 第 2 条 (q6 第 4 条): 「start_age_years（≥ 0 且 ≤ age_t0）、currently_active（布尔）、
    quit_duration_years（> 0 … 与 currently_active: true 互斥，同写报错；三者若与 segments 同写亦报错）」."""
    out = []
    own = [k for k in TIME_COURSE_OWN if k in given]
    if own and "segments" in given:
        out.append(Problem("(背景)", None, name, f"{'、'.join(own)} 和 segments 同写：约定 t6d 6.4 第 2 条说这三项只在没写 "
                           "segments 时可用"))
    if "currently_active" in given and not isinstance(given["currently_active"], bool):
        out.append(Problem("(背景)", None, f"{name}.currently_active", f"要 true / false，给的是 {given['currently_active']!r}"))
    if given.get("currently_active") is True and "quit_duration_years" in given:
        out.append(Problem("(背景)", None, name, "quit_duration_years 和 currently_active: true 同写：约定 t6d 6.4 第 2 条说两者互斥"))
    for key in ("start_age_years", "quit_duration_years"):
        if key in given and not finite(given[key]):
            out.append(Problem("(背景)", None, f"{name}.{key}", f"要一个有限的数，给的是 {given[key]!r}"))
    v = given.get("start_age_years")
    if finite(v) and (v < 0 or (age_t0 is not None and v > age_t0)):
        out.append(Problem("(背景)", None, f"{name}.start_age_years", f"给的是 {v!r}：约定 t6d 6.4 第 2 条要 >= 0 且 <= 就诊年龄"
                           + (f" {age_t0:g}" if age_t0 is not None else "")))
    v = given.get("quit_duration_years")
    if finite(v) and not v > 0:
        out.append(Problem("(背景)", None, f"{name}.quit_duration_years", f"给的是 {v!r}：约定 t6d 6.4 第 2 条要 > 0"))
    return out


def not_used(bg: BackgroundSchema, reported: Mapping[str, Mapping[str, Any]], age_t0: float | None = None) -> list[str]:
    """Reported numbers taken and kept but not read by the walk, each by name: a time_course's pack_years given
    beside segments (t6c 6.4 第 2 条), printed with the segments' own pack-years (intensity x years; an open end at
    ``age_t0``).  How far apart the two may be before it counts as 明显不符 is not written: both are printed."""
    out = []
    for name in sorted(reported):
        given = reported[name]
        if name not in bg.inputs or given.get("present") is not True or "segments" not in given:
            continue
        for key in CARRIED.get(bg.inputs[name].kind, ()):
            if key in given:
                out.append(f"{name}.{key} = {given[key]!r}：{NOT_USED}；segments 积分 = {segment_dose(given['segments'], age_t0)}")
    return out


def segment_dose(segments: Any, age_t0: float | None) -> str:
    """Σ intensity x (end - start) over reported segments, as text (an open end needs age_t0)."""
    total = 0.0
    for s in segments or ():
        end = s["end_age_years"] if s["end_age_years"] is not None else age_t0
        if end is None:
            return "算不出（有一段至今，没有就诊年龄）"
        total += s["intensity"] * (end - s["start_age_years"])
    return f"{total:g}"


def finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# --------------------------------------------------------------- schedule ---

def schedule(bg: BackgroundSchema, items: Mapping[str, Item], ref: float, age_t0: float) -> tuple[Schedule, list[Problem]]:
    """The 6.2 windows of every present item on the hour axis, and the events they fire."""
    t_end = (age_t0 - ref) * HOURS_PER_YEAR
    sch = Schedule(ref, age_t0, t_end, {name: [] for name in sorted(items)})
    problems: list[Problem] = []
    young = age_t0 < ref
    hour = lambda age: (age - ref) * HOURS_PER_YEAR   # noqa: E731
    for name in sorted(items):
        it = items[name]
        if not it.present:
            continue
        if it.kind in WHEN and not it.when >= 0:
            problems.append(Problem("(背景)", None, name, f"{WHEN[it.kind]} = {it.when!r}：时长 / 距今不能为负"))
            continue
        if young and it.kind not in SHORT + ("binary",):
            sch.skipped.append(name)
            continue
        if it.kind == "time_course":
            spans = [(max(0.0, hour(s)), min(t_end, t_end if e is None else hour(e)), i) for s, e, i in it.segments]
            spans = sorted(w for w in spans if w[1] > w[0])
            for (a0, b0, _), (a1, _, _) in zip(spans, spans[1:]):
                if a1 < b0:
                    problems.append(Problem("(背景)", None, name, f"两段暴露重叠（约 {ref + a1 / HOURS_PER_YEAR:.6g} 岁起）"
                                            "，约定 6.4 第 2 条没说重叠时读什么"))
            sch.windows[name] = spans
            continue
        if it.kind == "binary":
            sch.binary = sch.binary | {name}
            continue
        on = hour(on_age(it, ref, age_t0)) if it.kind not in SHORT else (   # hours kinds: counted back in hours
            t_end - it.when if young else max(0.0, t_end - it.when))
        sch.windows[name] = [(on, t_end, it.level())]
        if it.kind in ("past_event", "recent_exposure"):
            xi = 0.0 if it.xi is None else it.xi
            sch.jumps += [Jump(on, name, xi, e.actions) for e in bg.events if e.trigger == name]
    if young:   # the short window [min(t_ev), t0]; no item there: the walk does not run
        sch.t_start = min([w[0][0] for n, w in sch.windows.items() if w and n not in sch.binary], default=t_end)
    for name in sch.binary:   # 全程: on over the whole walk
        sch.windows[name] = [(sch.t_start, t_end, 1.0)]
    sch.jumps.sort(key=lambda j: (j.t, j.trigger))
    return sch, problems


# ------------------------------------------------------------ state jumps ---

LN_MAX = math.log(float(np.finfo(float).max))     # e^x is a float for x up to here (math.exp raises above)
LN_MIN = math.log(float(np.finfo(float).tiny))    # and a normal float from here (below: subnormal, then 0)


def times_exp(x, e):
    """x · e^e, x a number or an array (a row of S).  As written, x * math.exp(e), where e^e is a normal float.
    Where it is not (math.exp raises above LN_MAX; below LN_MIN it gives a subnormal or 0 while x may be large),
    the same product as sign(x) · exp(ln|x| + e): a float wherever the product is one, inf where the product itself
    is past the floats (a cell that gets it stops by name, 1.2), 0 where x is 0 (run9 12-15)."""
    if LN_MIN <= e <= LN_MAX:
        return x * math.exp(e)
    with np.errstate(over="ignore", under="ignore", divide="ignore", invalid="ignore"):
        ax = np.abs(x)
        out = np.sign(x) * np.exp(np.log(ax) + e)
        if not math.isnan(e):
            out = np.where(ax == 0.0, 0.0 * x, out)
    return out if isinstance(x, np.ndarray) else float(out)


def one_over_one_plus_exp(u: float) -> float:
    """1 / (1 + e^u) (seed_log's weights).  As written where e^u is a float; above LN_MAX (math.exp raises) the same
    number as exp(−ln(1 + e^u)) (run9 12-15)."""
    if u <= LN_MAX:
        return 1.0 / (1.0 + math.exp(u))
    with np.errstate(under="ignore"):
        return float(np.exp(-np.logaddexp(0.0, u)))


def delta(a: Action, xi: float) -> float:
    """7.2: exp -> value * e^(scale ξ); add -> value + scale ξ; none or not written -> value."""
    if a.scaling == "exp":
        return times_exp(a.value, a.intensity_scale * xi)
    if a.scaling == "add":
        return a.value + a.intensity_scale * xi
    return a.value


def decayed_slope(a: Action, xi: float) -> float:
    """e^(−Δ) dΔ/dξ (approach_one's ξ column) where e^(−Δ) or Δ is past the floats: for exp scaling (dΔ/dξ = s Δ)
    s · sign(value) · exp(ln|value| + s ξ − Δ), formed on ln Δ so that a Δ past the floats gives its true value 0,
    not 0 · inf; for add scaling s · e^(−Δ); none: 0."""
    d = delta(a, xi)
    if a.scaling == "exp":
        if a.value == 0.0:
            return 0.0
        with np.errstate(over="ignore", under="ignore"):
            e = float(np.exp(math.log(abs(a.value)) + a.intensity_scale * xi - d))
        return a.intensity_scale * math.copysign(e, a.value)
    if a.scaling == "add":
        return times_exp(a.intensity_scale, -d)
    return 0.0


def apply_shifts(c: Compiled, y: np.ndarray, present: np.ndarray, shifts: list[Shift],
                 source) -> list[Problem]:
    """6.3.1 at the reference age: add (stored += w s) or scale_exp (value *= e^(w s)), in file order."""
    index = c.index()
    for s in shifts:
        i = index[s.target]
        w = s.weight * source(s.source)
        y[i] = y[i] + w if s.op == "add" else times_exp(y[i], w)
    return outside(c, y, present, "baseline_shifts 之后（20 岁起点）")


def apply_jump(c: Compiled, y: np.ndarray, present: np.ndarray, jump: Jump,
               atol: np.ndarray | None = None, placed: list[tuple[int, float]] | None = None) -> list[Problem]:
    """6.3.2 / 7.2: one event's actions on the state, in the order written.

    add / subtract act on the stored value (u ± Δ) of any cell that is there; on
    an absent log cell they stop the person by name (7.2: activate with seed_log).
    seed_log activates an absent log cell at Δ, or adds physical amounts to one
    that is there (1.3).  With ``atol`` (约定 2.4): once the actions have acted,
    rounding-level crossings (at most that cell's ``atol``) are placed back on the
    bound by ``rounding.settle`` before the strict domain check.
    """
    index, problems = c.index(), []
    for a in jump.actions:
        i, d = index[a.var], delta(a, jump.xi)
        if a.op in ("add", "subtract") and not present[i]:
            problems.append(Problem(a.place.file, a.place.line, a.place.where,
                                    f"t = {jump.t:.10g} h {jump.trigger}: {a.var} 现在不在（absent），约定 7.2 说对 absent 的 "
                                    f"log 格用 {a.op} 报错停下，激活要用 seed_log"))
        elif a.op == "seed_log":
            found = absent.seed(c, y, present, a.var, d)
            if found:
                problems.append(found)
        elif a.op == "add":
            y[i] += d
        elif a.op == "subtract":
            y[i] -= d
        elif a.op == "scale_exp":
            y[i] = times_exp(y[i], d)
        elif d < 0:   # approach_one needs delta >= 0 (6.3.2, 7.2)
            problems.append(Problem(a.place.file, a.place.line, a.place.where,
                                    f"approach_one 的 Δ = {d!r} < 0（约定 7.2 要 Δ ≥ 0）"))
        else:
            y[i] = 1.0 - times_exp(1.0 - y[i], -d)
    if atol is not None:
        atol_vec = np.broadcast_to(np.asarray(atol, dtype=float), (c.n,))
        got = rounding.settle(c, y, present, atol_vec)
        if placed is not None:
            placed.extend(got)
    return problems + outside(c, y, present, f"t = {jump.t:.10g} h {jump.trigger} 的 events 之后")


def outside(c: Compiled, y: np.ndarray, present: np.ndarray, when: str) -> list[Problem]:
    """Present cells not finite, or linear cells outside their category's domain (1.2)."""
    out = []
    lin = present & (c.scale == 0)
    bad = (present & ~np.isfinite(y)) | (lin & (c.domain >= 1) & (y < 0)) | (lin & (c.domain == 2) & (y > 1))
    for i in np.flatnonzero(bad).tolist():
        place = c.cell_places[i]
        out.append(Problem(place.file, place.line, c.cells[i], f"{when}: {c.cells[i]} = {float(y[i])!r}，出了定义域"
                                                              f"（{'0 到 1' if c.domain[i] == 2 else '不为负' if c.domain[i] == 1 else '有限数'}）"))
    return out
