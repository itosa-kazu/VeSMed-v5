"""Single pushes Gemini wants to look at (``probes/``), read and walked (写法约定 定稿 §10 item 4; DESIGN §8).

The convention has no section for probe files yet.  This reader takes the
smallest form built from words the convention already uses (listed in the
handback for the foreman to put to Gemini):

    probes:
      - probe_id: <name>
        name_ja: <日本語>                 # optional, printed in the report
        name_en: <English>                # optional
        duration_h: <number>              # how long to walk, hours from the push's time origin 0
        times_h: [<number>, ...]          # when to print the state, each in [0, duration_h]
        push:                             # exactly one ("单一扰动")
          op: seed_log | add | subtract | set_input
          var: <cell or outside input>
          value: <number>
          at_h: <number>                  # in [0, duration_h]
          stop_h: <number>                # set_input only, optional: the input goes back to its start value
        show: [<cell or derived>, ...]    # optional; default every cell and derived quantity

``seed_log`` / ``add`` / ``subtract`` are the three ``on_onset`` operations of
§7.2 (seed an absent log cell; add to / subtract from a linear or signed cell);
``set_input`` sets an outside input (``input.*`` / ``bg.*``) from ``at_h`` on.
A subtraction that would leave a cell's domain is reported, never clipped.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import numpy as np

from . import integrate, rounding
from .flux_compile import Compiled
from .integrate import Change
from .names import Place, closest
from .problems import Problem
from .rhs import Rhs
from .schema import describe, is_number
from .yaml_load import YMap, YSeq, load_tree, where_join

OPS = ("seed_log", "add", "subtract", "set_input")
PROBE_FIELDS = ("probe_id", "name_ja", "name_en", "duration_h", "times_h", "push", "show")
PUSH_FIELDS = ("op", "var", "value", "at_h", "stop_h")


@dataclass(frozen=True)
class Push:
    op: str
    var: str
    value: float
    at_h: float
    stop_h: float | None


@dataclass(frozen=True)
class Probe:
    probe_id: str
    name_ja: str | None
    name_en: str | None
    duration_h: float
    times_h: tuple[float, ...]
    push: Push | None                  # None: walk without a push (the drift table)
    show: tuple[str, ...]              # empty = everything
    place: Place


@dataclass
class Walked:
    t: np.ndarray                      # output times
    y: np.ndarray                      # (len(t), n) stored values, nan where absent
    present: np.ndarray
    derived: np.ndarray                # (len(t), number of derived quantities)
    stopped: list[Problem] = field(default_factory=list)
    snapped: dict = field(default_factory=dict)   # rounding tally (``rounding``)


# ------------------------------------------------------------------ reading ---

class _Reader:
    def __init__(self, c: Compiled, file: str, problems: list[Problem]):
        self.c, self.file, self.problems = c, file, problems

    def report(self, line, where, message) -> None:
        self.problems.append(Problem(self.file, line, where, message))

    def number(self, m: YMap, key: str, where: str, required: bool = True) -> float | None:
        if key not in m:
            if required:
                self.report(m.line, where, f"缺 {key}")
            return None
        v = m[key]
        if is_number(v) and math.isfinite(v):
            return float(v)
        self.report(m.key_lines[key], where_join(where, key), f"要一个有限的数，读到的是{describe(v)}")
        return None

    def unknown(self, m: YMap, where: str, known: tuple[str, ...]) -> None:
        for key in m:
            if key not in known:
                hint = closest(str(key), list(known))
                self.report(m.key_lines[key], where_join(where, str(key)),
                            f"认不出的字段 {key!r}" + (f"（最像：{hint}）" if hint else ""))

    def name(self, v, line: int, where: str, allowed: tuple[str, ...], words: str) -> str | None:
        if isinstance(v, str) and v in allowed:
            return v
        hint = closest(v, list(allowed)) if isinstance(v, str) else None
        self.report(line, where, f"要写{words}的名字，读到的是{describe(v)}" + (f"（最像：{hint}）" if hint else ""))
        return None

    def push(self, m, where: str, duration: float | None) -> Push | None:
        if not isinstance(m, YMap):
            self.report(None, where, f"push 要写成映射，读到的是{describe(m)}")
            return None
        before = len(self.problems)
        self.unknown(m, where, PUSH_FIELDS)
        op = m.get("op")
        if op not in OPS:
            self.report(m.key_lines.get("op", m.line), where_join(where, "op"),
                        f"要写 {' / '.join(OPS)} 之一，读到的是{describe(op)}")
        c = self.c
        index = c.index()
        if op == "set_input":
            var = self.name(m.get("var"), m.key_lines.get("var", m.line), where_join(where, "var"), c.inputs,
                            "有通路读的输入（input.* / bg.*）")
        else:
            var = self.name(m.get("var"), m.key_lines.get("var", m.line), where_join(where, "var"), c.cells, "格")
            if var is not None and op == "seed_log" and not c.absent_log[index[var]]:
                self.report(m.key_lines["var"], where_join(where, "var"),
                            f"seed_log 只播 absent_by_default 的 log 格（约定 1.3 / 7.2），{var} 不是")
            if var is not None and op in ("add", "subtract") and c.scale[index[var]] not in (0, 3):
                self.report(m.key_lines["var"], where_join(where, "var"),
                            f"{op} 只用在 linear / signed 格（约定 7.2），{var} 不是")
        value = self.number(m, "value", where)
        at = self.number(m, "at_h", where)
        stop = self.number(m, "stop_h", where, required=False)
        if "stop_h" in m and op != "set_input":
            self.report(m.key_lines["stop_h"], where_join(where, "stop_h"), "stop_h 只跟 op: set_input 写")
        for key, v in (("at_h", at), ("stop_h", stop)):
            if v is not None and duration is not None and not 0 <= v <= duration:
                self.report(m.key_lines[key], where_join(where, key), f"要在 0 到 duration_h（{duration:g}）之间，读到 {v:g}")
        if stop is not None and at is not None and not stop > at:
            self.report(m.key_lines["stop_h"], where_join(where, "stop_h"), "stop_h 要晚于 at_h")
        if len(self.problems) > before:
            return None
        return Push(op, var, value, at, stop)

    def probe(self, m, where: str, line: int, derived: tuple[str, ...]) -> Probe | None:
        if not isinstance(m, YMap):
            self.report(line, where, f"每个 probe 要写成映射，读到的是{describe(m)}")
            return None
        before = len(self.problems)
        self.unknown(m, where, PROBE_FIELDS)
        pid = m.get("probe_id")
        if not (isinstance(pid, str) and pid):
            self.report(m.key_lines.get("probe_id", m.line), where_join(where, "probe_id"), f"要写文字，读到的是{describe(pid)}")
        duration = self.number(m, "duration_h", where)
        if duration is not None and not duration > 0:
            self.report(m.key_lines["duration_h"], where_join(where, "duration_h"), f"要 > 0，读到 {duration:g}")
            duration = None
        times = self.times(m, where, duration)
        push = self.push(m.get("push"), where_join(where, "push"), duration) if "push" in m else None
        if "push" not in m:
            self.report(m.line, where, "缺 push")
        show = []
        for i, name in enumerate(m.get("show") or ()):
            got = self.name(name, m["show"].item_lines[i], where_join(where_join(where, "show"), i),
                            tuple(self.c.cells) + derived, "格或代数量")
            show.append(got)
        if len(self.problems) > before:
            return None
        texts = {k: m.get(k) if isinstance(m.get(k), str) else None for k in ("name_ja", "name_en")}
        return Probe(pid, texts["name_ja"], texts["name_en"], duration, times, push, tuple(show),
                     Place(self.file, m.line, where))

    def times(self, m: YMap, where: str, duration: float | None) -> tuple[float, ...]:
        seq = m.get("times_h")
        if not isinstance(seq, YSeq) or len(seq) == 0:
            self.report(m.key_lines.get("times_h", m.line), where_join(where, "times_h"),
                        f"要写成非空的数列表，读到的是{describe(seq)}")
            return ()
        out = []
        for i, v in enumerate(seq):
            if not (is_number(v) and math.isfinite(v)) or (duration is not None and not 0 <= v <= duration):
                self.report(seq.item_lines[i], where_join(where_join(where, "times_h"), i),
                            f"要一个 0 到 duration_h 之间的数，读到的是{describe(v)}")
                continue
            out.append(float(v))
        return tuple(sorted(set(out)))


def read_probes(root: Path, c: Compiled) -> tuple[list[Probe], list[Problem]]:
    """Every ``probes`` list in every YAML file under ``root`` (a probes directory), all problems at once."""
    tree = load_tree(Path(root), root_display=Path(root).name)
    problems = list(tree.problems)
    out: list[Probe] = []
    seen: dict[str, Place] = {}
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        r = _Reader(c, display, problems)
        if not isinstance(doc, YMap) or not isinstance(doc.get("probes"), YSeq):
            r.report(None, "", "要有一个 probes 列表")
            continue
        r.unknown(doc, "", ("probes",))
        for i, item in enumerate(doc["probes"]):
            got = r.probe(item, where_join("probes", i), doc["probes"].item_lines[i], tuple(c.derived))
            if got is None:
                continue
            if got.probe_id in seen:
                r.report(item.line, where_join("probes", i), f"probe_id {got.probe_id} 重复（另一处在 {seen[got.probe_id].text()}）")
                continue
            seen[got.probe_id] = got.place
            out.append(got)
    return out, problems


# ------------------------------------------------------------------ walking ---

def _inputs_at(inputs: Mapping, t: float) -> dict:
    return {k: (v[0] + v[1] * t, v[1]) if isinstance(v, tuple) else v for k, v in inputs.items()}


def derived_values(c: Compiled, t: np.ndarray, y: np.ndarray, present: np.ndarray, inputs0: Mapping,
                   changes: tuple[Change, ...] = ()) -> np.ndarray:
    """Every derived quantity at each output (nan where its state is not available)."""
    out = np.full((len(t), len(c.derived)), np.nan)
    if not c.derived:
        return out
    rhs = Rhs(c)
    first = c.n + len(c.inputs)
    for k, tk in enumerate(t.tolist()):
        given = dict(_inputs_at(inputs0, tk))
        for ch in changes:
            if ch.t < tk:
                given.update(_inputs_at({n: ((v[0], v[1]) if isinstance(v, tuple) else (v, 0.0))
                                         for n, v in ch.inputs.items()}, tk - ch.t))
        integrate.set_inputs(c, rhs, tk, given, first=False)
        rhs.present = present[k].copy()
        yk = np.where(present[k], y[k], 0.0)
        out[k] = rhs.evaluate(tk, yk).algebra.v[first:first + len(c.derived)]
    return out


def walk(c: Compiled, y0: np.ndarray, present0: np.ndarray, inputs0: Mapping, probe: Probe,
         **solver) -> Walked:
    """Walk ``probe.duration_h`` hours from time 0 with its push; outputs at ``probe.times_h``.

    ``solver`` goes to ``integrate.run``; solver and Jacobian default to ``integrate.SOLVER`` / ``JACOBIAN``.
    """
    solver = {"solver": integrate.SOLVER, "jacobian": integrate.JACOBIAN, **solver}
    push, times = probe.push, list(probe.times_h)
    changes: tuple[Change, ...] = ()
    if push is not None and push.op == "seed_log":
        changes = (Change(push.at_h, seeds={push.var: push.value}),)
    elif push is not None and push.op == "set_input":
        before = inputs0[push.var] if push.var in inputs0 else None
        changes = (Change(push.at_h, inputs={push.var: push.value}),)
        if push.stop_h is not None and before is not None:
            changes += (Change(push.stop_h, inputs={push.var: _inputs_at({push.var: before}, push.stop_h)[push.var]}),)
    if push is None or push.op in ("seed_log", "set_input"):
        r = integrate.run(c, y0, present0, 0.0, probe.duration_h, inputs0=inputs0, changes=changes, t_out=times, **solver)
        return Walked(r.t, r.y, r.present, derived_values(c, r.t, r.y, r.present, inputs0, changes), list(r.stopped),
                      r.snapped)
    # add / subtract (§7.2): walk to at_h, move the cell, walk on
    a = integrate.run(c, y0, present0, 0.0, push.at_h, inputs0=inputs0, t_out=[t for t in times if t <= push.at_h], **solver)
    if a.stopped:
        return Walked(a.t, a.y, a.present, derived_values(c, a.t, a.y, a.present, inputs0), list(a.stopped),
                      a.snapped)
    i = c.index()[push.var]
    y1 = np.where(a.present_end, a.y_end, 0.0)
    y1[i] += push.value if push.op == "add" else -push.value
    if (c.domain[i] >= 1 and y1[i] < 0) or (c.domain[i] == 2 and y1[i] > 1):
        place = c.cell_places[i]
        return Walked(a.t, a.y, a.present, derived_values(c, a.t, a.y, a.present, inputs0),
                      [Problem(place.file, place.line, push.var,
                               f"t = {push.at_h:g} h: {push.op} {push.value:g} 后成了 {y1[i]:.6g}，出了这一格的定义域；程序不夹断")],
                      a.snapped)
    later = _inputs_at(inputs0, push.at_h)
    b = integrate.run(c, y1, a.present_end, push.at_h, probe.duration_h, inputs0=later,
                      t_out=[t for t in times if t > push.at_h], **solver)
    t = np.r_[a.t, b.t]
    y = np.vstack([a.y, b.y])
    present = np.vstack([a.present, b.present])
    derived = np.vstack([derived_values(c, a.t, a.y, a.present, inputs0),
                         derived_values(c, b.t, b.y, b.present, inputs0)])
    return Walked(t, y, present, derived, list(b.stopped), rounding.merge({k: list(v) for k, v in a.snapped.items()}, b.snapped))


def drift(c: Compiled, y0: np.ndarray, present0: np.ndarray, inputs0: Mapping, days: float, **solver) -> Walked:
    """No push, ``days`` days: the state at 0 and at the end."""
    hours = float(days) * 24.0
    probe = Probe("(漂移)", None, None, hours, (0.0, hours), None, (), Place("(程序)", None, ""))
    return walk(c, y0, present0, inputs0, probe, **solver)
