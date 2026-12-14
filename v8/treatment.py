"""A case's treatments -> ``input.<treatment_id>`` over time (写法约定 t5c §8 第 1–3 条, §6.3 第 4 条, §6.4 第 4 条).

A case writes each treatment as {treatment_id, start_h, stop_h (null = still
on), optional dose (in the treatment's dose_unit), optional route (default:
default_route)} (§8 第 1 条).  Hours count from presentation (t0 = 0 h; before
it negative).  While on, ``input.<id>`` = dose / standard_dose.default, or 1.0
when the treatment has no dose concept or the case gives no dose (§8 第 2 条:
the forward default); off it is 0.0.  A ``pulse_and_hold`` treatment is on, at
1.0, over [start_h, start_h + pulse_duration_h] (§8 第 3 条).

The same timetable serves both sides of presentation:

- before it, the part of each window inside the background walk is put into
  that walk's input timetable (``into_schedule``; §6.3 第 4 条: a medication
  declared as already on before t0 is on in its window, not forced to 0);
  without any declared treatment every input.* stays 0.0 as before.  Below
  the reference age (§6.2) such a treatment is part of the short window, cut
  at t0 - 168 h (``YOUNG_BACK_H``), and the window reaches back to it;
- after it, ``Plan.inputs_at`` / ``Plan.changes`` give the inputs and the
  breakpoints for ``integrate.run`` in the same hours.

Only the conversions the convention writes are done: a dose is taken in the
treatment's own dose_unit.  A case that names another unit, gives a dose to a
treatment without a dose concept, or gives one to a pulse_and_hold treatment
(第 2 条 says dose / default, 第 3 条 says 1.0) stops by name.  Nothing is clipped.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .background import Schedule
from .flux_compile import HOURS_PER_YEAR, Compiled
from .flux_schema import CLOCK
from .integrate import Change
from .names import closest
from .problems import Problem
from .treatment_schema import ROUTES, TreatmentSchema

CASE_FIELDS = ("treatment_id", "start_h", "stop_h", "dose", "route", "dose_unit")   # 约定 8 第 1 条 (+ dose_unit: see below)
REQUIRED = ("treatment_id", "start_h", "stop_h")
INPUT = "input."
FILE = "(治疗)"
# 写法约定 §6.2 (未满 20 岁那一条) and §6.3 第 4 条, written there as a number: below the reference age, a treatment
# already on before presentation is taken into the short window at most back to t0 - 168 h.
YOUNG_BACK_H = 168.0


@dataclass(frozen=True)
class Given:
    """One treatment entry of a case, checked."""
    treatment_id: str
    start_h: float
    stop_h: float | None
    dose: float | None
    route: str
    on: float          # where input.<id> switches on (case hours)
    off: float         # where it switches off (math.inf: still on)
    value: float       # input.<id> while on


@dataclass
class Plan:
    """input.<id> over case hours: name -> [(on, off, value)] (off may be inf), plus notes for the report."""
    windows: dict[str, list[tuple[float, float, float]]] = field(default_factory=dict)
    given: list[Given] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def value(self, name: str, t: float) -> float:
        return sum(v for on, off, v in self.windows.get(name, ()) if on <= t < off)

    def times(self) -> list[float]:
        return sorted({x for w in self.windows.values() for on, off, _ in w for x in (on, off) if math.isfinite(x)})

    def inputs_at(self, c: Compiled, t: float) -> dict[str, float]:
        """Every input.* the compiled fluxes read, at case hour t (a switch at t has already happened)."""
        return {name: self.value(name, t) for name in c.inputs if name.startswith(INPUT)}

    def changes(self, c: Compiled, t_a: float, t_b: float) -> tuple[Change, ...]:
        """Switches strictly inside (t_a, t_b), merged per time, only for inputs the fluxes read: the breakpoints."""
        read = [n for n in c.inputs if n in self.windows]
        out = []
        for t in self.times():
            if t_a < t < t_b:
                given = {n: self.value(n, t) for n in read if self.value(n, t) != self.value(n, before(t))}
                if given:
                    out.append(Change(t, inputs=given))
        return tuple(out)


def before(t: float) -> float:
    return math.nextafter(t, -math.inf)


def finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def read(tx: TreatmentSchema, entries: Sequence[Mapping[str, Any]]) -> tuple[Plan, list[Problem]]:
    """A case's treatment entries -> the timetable; every problem at once (the case then does not walk)."""
    plan, problems = Plan(), []
    for k, e in enumerate(entries):
        where = f"treatments[{k}]"
        got, found = one(tx, e, where, plan.notes)
        problems += found
        if got is not None:
            plan.given.append(got)
            plan.windows.setdefault(INPUT + got.treatment_id, []).append((got.on, got.off, got.value))
    for name in sorted(plan.windows):
        spans = sorted(plan.windows[name])
        plan.windows[name] = spans
        for (a0, b0, _), (a1, _, _) in zip(spans, spans[1:]):
            if a1 < b0:
                problems.append(Problem(FILE, None, name, f"同一种治疗两段重叠（{a1:g} h 起）：约定 8 没说重叠时 input 取什么"))
    return plan, problems


def one(tx: TreatmentSchema, e: Any, where: str, notes: list[str]) -> tuple[Given | None, list[Problem]]:
    out: list[Problem] = []
    bad = lambda message, at=where: out.append(Problem(FILE, None, at, message))   # noqa: E731
    if not isinstance(e, Mapping):
        bad(f"每条治疗要写成映射，给的是 {e!r}")
        return None, out
    for key in sorted(e):
        if key not in CASE_FIELDS:
            hint = closest(str(key), list(CASE_FIELDS))
            bad(f"认不出的字段 {key!r}（约定 8 第 1 条：treatment_id、start_h、stop_h、dose、route）"
                + (f"（最像：{hint}）" if hint else ""), f"{where}.{key}")
    for key in REQUIRED:
        if key not in e:
            bad(f"缺 {key}（约定 8 第 1 条；stop_h 写 null 表示持续中）")
    tid = e.get("treatment_id")
    t = tx.treatments.get(tid) if isinstance(tid, str) else None
    if "treatment_id" in e and t is None:
        hint = closest(str(tid), sorted(tx.treatments))
        bad(f"没有这种治疗 {tid!r}" + (f"（最像：{hint}）" if hint else ""), f"{where}.treatment_id")
    start, stop, dose = e.get("start_h"), e.get("stop_h"), e.get("dose")
    if "start_h" in e and not finite(start):
        bad(f"start_h 要一个有限的数（小时，就诊 = 0），给的是 {start!r}", f"{where}.start_h")
    if stop is not None and not finite(stop):
        bad(f"stop_h 要一个有限的数或 null，给的是 {stop!r}", f"{where}.stop_h")
    if "dose" in e and not (finite(dose) and dose >= 0):
        bad(f"dose 要一个不为负的有限数，给的是 {dose!r}", f"{where}.dose")
    route = e.get("route")
    if "route" in e and route not in ROUTES:
        hint = closest(str(route), list(ROUTES)) if isinstance(route, str) else None
        bad(f"route 要写 {' / '.join(ROUTES)} 之一，给的是 {route!r}" + (f"（最像：{hint}）" if hint else ""), f"{where}.route")
    if out or t is None:
        return None, out
    if "dose_unit" in e and e["dose_unit"] != t.dose_unit:
        bad(f"给的剂量单位是 {e['dose_unit']!r}，{t.treatment_id} 的 dose_unit 是 {t.dose_unit!r}：约定没写这两个单位"
            "之间的换算，程序不换", f"{where}.dose_unit")
    if dose is not None and t.standard_dose is None:
        bad(f"{t.treatment_id} 没有剂量概念（没写 dose_unit / standard_dose；约定 8 第 2 条：开启时为 1.0），病例却给了 "
            f"dose = {dose!r}", f"{where}.dose")
    if dose is not None and t.mode == "pulse_and_hold" and t.standard_dose is not None:
        bad(f"{t.treatment_id} 是 pulse_and_hold 又有剂量概念：约定 8 第 2 条说开启时 = 剂量 / standard_dose.default，"
            "第 3 条说脉冲里 = 1.0，给了剂量时取哪个没说", f"{where}.dose")
    if t.mode == "continuous" and stop is not None and not stop > start:
        bad(f"stop_h = {stop!r} 不在 start_h = {start!r} 之后", f"{where}.stop_h")
    if out:
        return None, out
    if t.mode == "pulse_and_hold":
        on, off, value = float(start), float(start) + t.pulse_duration_h, 1.0
        if stop is not None:
            notes.append(f"{where} {t.treatment_id}: pulse_and_hold 的开窗是 [start_h, start_h + pulse_duration_h] = "
                         f"[{on:g}, {off:g}] h（约定 8 第 3 条），写的 stop_h = {stop:g} 不用")
    else:
        on, off = float(start), (math.inf if stop is None else float(stop))
        value = 1.0 if dose is None or t.standard_dose is None else float(dose) / t.standard_dose
    return Given(t.treatment_id, float(start), None if stop is None else float(stop),
                 None if dose is None else float(dose), route if isinstance(route, str) else t.default_route,
                 on, off, value), out


def into_schedule(sch: Schedule, plan: Plan) -> None:
    """The part of each window before presentation that lies inside the background walk, on the walk's hours
    (t_walk = t_end + t_case; §6.3 第 4 条).  A part outside the walk is listed in ``sch.skipped``.

    Presentation below the reference age (§6.2, the a1 copy): the short window covers the treatments on before
    presentation too, each cut at t0 - 168 h; the walk then starts at the earliest of the short items and these
    cut treatments, and binary items are 1.0 over that whole window (全程)."""
    if sch.young:
        starts = [max(on, -YOUNG_BACK_H) for w in plan.windows.values() for on, off, _ in w
                  if on < 0.0 and max(on, -YOUNG_BACK_H) < min(off, 0.0)]
        if starts and sch.t_end + min(starts) < sch.t_start:
            sch.t_start = sch.t_end + min(starts)
            for name in sch.binary:
                sch.windows[name] = [(sch.t_start, sch.t_end, 1.0)]
    for name in sorted(plan.windows):
        spans = []
        for on, off, v in plan.windows[name]:
            if on >= 0.0:   # starts at or after presentation: not part of the walk to presentation
                continue
            if sch.young and on < -YOUNG_BACK_H:
                sch.skipped.append(f"{name} 从就诊前 {-on:g} h 起开；就诊未满 {sch.ref_age:g} 岁，短期窗最多往前到就诊前 "
                                   f"{YOUNG_BACK_H:g} h（约定 6.2），之前那段不在前推里")
                on = -YOUNG_BACK_H
            a, b = sch.t_end + on, sch.t_end + min(off, 0.0)
            if a < sch.t_start:
                sch.skipped.append(f"{name} 从就诊前 {-on:g} h 起开；前推从就诊前 {sch.t_end - sch.t_start:g} h 起，"
                                   "之前那段不在前推里")
            a, b = max(a, sch.t_start), min(b, sch.t_end)
            if b > a:
                spans.append((a, b, v))
        if spans:
            sch.windows[name] = sorted(sch.windows.get(name, []) + spans)


def after_presentation(c: Compiled, sch: Schedule, plan: Plan, t: float) -> dict[str, float | tuple[float, float]]:
    """Every input the fluxes read at case hour t >= 0: the clock goes on (age_t0 + t / 8766 years); a bg.* input
    keeps its value at presentation; input.* from the plan."""
    out: dict[str, float | tuple[float, float]] = {}
    for name in c.inputs:
        if name == CLOCK:
            out[name] = (sch.age_t0 + t / HOURS_PER_YEAR, 1.0 / HOURS_PER_YEAR)
        elif name.startswith(INPUT):
            out[name] = plan.value(name, t)
        else:
            out[name] = sch.value(name, sch.t_end)
    return out
