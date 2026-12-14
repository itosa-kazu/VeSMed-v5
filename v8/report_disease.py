"""One disease on groups of people with given backgrounds: its propensity on each person at presentation, and its
natural course (no treatment) when its intensity sits at a few quantiles of its own distribution (写法约定 t5c §7).

    python -m v8.report_disease <model dir> --disease <id> --scenarios <file.json> --out <file.txt>
        [--people 8] [--seed 0] [--quantiles 0.1,0.5,0.9] [--hours 0,6,24,72,168] [--cache <dir>]
        [--solver gmres|lu] [--jacobian analytic|difference]

The scenarios file is the one ``v8.report_background`` takes (title, source, age_years, with, without).
Each group is walked to its presentation age (``ensemble.walk``).  Propensity: λ per
year (7.1) of every person who reached presentation, median and range, with
beside without.  Course: for every person of the "with" group, onset at the
presentation moment with ξ at each quantile, background inputs held at their
values then (the clock runs on), walked to the last of ``--hours`` after onset;
per cell that moved for anyone, the median over people at each listed hour (hour
0 is just after on_onset), in the cell's own unit.  "Moved" means some value
differs from the value before onset by more than the integrator's own tolerance
for that cell (atol + rtol |value|), or the cell came or went.  People count,
seed, quantiles and hours are display choices and are printed in the report.
The walks use the group's default solver and Jacobian (``integrate.SOLVER`` /
``integrate.JACOBIAN``) unless chosen; the head names them and the end lists
the rounding placements of every walk (``rounding.lines``, "0 次" when none).

With treatment: the course is ``disease.walk`` with an inputs object
(``inputs_at`` / ``changes``); the treatment batch hands one that switches its
inputs, and this report gets a section for it then.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from . import background, disease as D, ensemble, integrate, rounding
from .problems import render
from .report_background import fmt, physical
from .report_schema import table


def people_of(dm: D.DiseaseModel, g: ensemble.Group, reported: dict):
    """(person, presentation state, present, schedule) of every person of the group who reached presentation."""
    bg, c = dm.model.background, dm.model.compiled
    out = []
    for k in np.flatnonzero(g.ok).tolist():
        items, _ = background.draw(bg, g.ref_age, g.age_years, reported, g.seed, k)
        sch, _ = background.schedule(bg, items, g.ref_age, g.age_years)
        present = g.present[k].copy()
        out.append((k, np.where(present, g.end[k], 0.0), present, sch))
    return out


def rates(dm: D.DiseaseModel, d: D.Disease, people) -> list[float]:
    """λ per year of each person at presentation."""
    hz, out = D.Hazard(d, dm.model.compiled.cells), []
    for _, y, p, sch in people:
        x = {n: (sch.ref_age + sch.t_end / D.HOURS_PER_YEAR if n == D.CLOCK else sch.value(n, sch.t_end))
             for n in hz.input_names()}
        out.append(math.exp(hz.log_rate(y, p, x)[0]))
    return out


def spread(values: list[float]) -> tuple[str, str]:
    if not values:
        return "—", "—"
    return fmt(float(np.median(values))), f"{fmt(min(values))} – {fmt(max(values))}"


def course_section(dm: D.DiseaseModel, d: D.Disease, people, atol: np.ndarray, q: float, hours: list[float],
                   solver: str = integrate.SOLVER, jacobian: str = integrate.JACOBIAN,
                   tally: dict | None = None) -> list[str]:
    c = dm.model.compiled
    xi = d.intensity.ppf(q)
    runs, stopped = [], []
    for k, y, p, sch in people:
        t0 = sch.t_end
        r = D.walk(dm, y, p, t0, t0 + hours[-1], (D.Onset(d.disease_id, t0, xi),), D.Held(sch, t0),
                   t_out=[t0 + h for h in hours], atol=atol, solver=solver, jacobian=jacobian)
        if tally is not None:
            rounding.merge(tally, r.snapped)
        if r.stopped:
            stopped += [f"    第 {k} 个人: {e.text()}" for e in r.stopped]
            continue
        runs.append((y, p, r))
    out = [f"### 强度 ξ = {xi:.6g}（分位点 {q:g}）", "",
           f"走完的 {len(runs)} 人，中途停下的 {len(people) - len(runs)} 人。"]
    out += stopped
    if not runs:
        return out + [""]
    moved = np.zeros(c.n, dtype=bool)
    for y, p, r in runs:
        with np.errstate(invalid="ignore"):
            far = np.abs(np.nan_to_num(r.y) - y) > atol + integrate.RTOL * np.abs(y)
        moved |= ((far & r.present & p) | (r.present != p)).any(axis=0)
    rows = []
    for i in np.flatnonzero(moved).tolist():
        cell = dm.model.loaded.schema.cells[c.cells[i]]
        before = [float(physical(int(c.scale[i]), np.array([y[i]]))[0]) for y, p, _ in runs if p[i]]
        row = [c.cells[i], cell.name_ja or "", cell.unit or "", spread(before)[0] if before else "不在"]
        for j in range(len(hours)):
            vals = [float(physical(int(c.scale[i]), np.array([r.y[j, i]]))[0]) for _, _, r in runs if r.present[j, i]]
            row.append(spread(vals)[0] if vals else "不在")
        rows.append(row)
    out += ["", f"动了的格 {len(rows)} 个（各人中位数；「不在」= absent）：", ""]
    out += table(["名字", "日本語", "单位", "起病前"] + [f"{h:g} h" for h in hours], rows) if rows else ["（没有格动）"]
    return out + [""]


def scenario_section(dm: D.DiseaseModel, d: D.Disease, root: Path, sc: dict, args,
                     tally: dict | None = None) -> list[str]:
    groups = {}
    for side in ("with", "without"):
        g, found = ensemble.walk(root, float(sc["age_years"]), sc[side], args.people, args.seed,
                                 cache_dir=args.cache, model=dm.model, solver=args.solver, jacobian=args.jacobian)
        if g is None:
            return [f"## {sc['title']}", "", "走不了：", render(found)]
        groups[side] = g
        if tally is not None:
            rounding.merge(tally, g.snapped_total())
    out = [f"## {sc['title']}", "", f"出处：{sc.get('source', '—')}；就诊年龄 {sc['age_years']} 岁；"
           f"每团 {args.people} 人，随机种子 {args.seed}。", ""]
    people = {side: people_of(dm, groups[side], sc[side]) for side in groups}
    rows = []
    for side, label in (("with", "带这些背景"), ("without", "对照（同龄、不带）")):
        g = groups[side]
        lam = rates(dm, d, people[side])
        rows.append([label, json.dumps(sc[side], ensure_ascii=False, sort_keys=True), str(len(lam)), *spread(lam)])
        out += [f"    {line}" for k in sorted(g.stopped) for line in g.stopped[k]]
    out += ["### 易发程度（λ，每人每年；约定 7.1）", ""]
    out += table(["", "报告的背景", "走到就诊的人", "中位数", "范围"], rows) + [""]
    out += ["### 不治疗的自然病程（带这些背景的一团；起病在就诊那一刻）", ""]
    for q in args.quantiles:
        out += course_section(dm, d, people["with"], groups["with"].atol, q, args.hours, args.solver, args.jacobian,
                              tally)
    return out


def numbers(text: str) -> list[float]:
    return [float(x) for x in text.split(",") if x.strip()]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_disease")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--disease", required=True)
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--quantiles", type=numbers, default=[0.1, 0.5, 0.9])
    ap.add_argument("--hours", type=numbers, default=[0.0, 6.0, 24.0, 72.0, 168.0])
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--solver", choices=("gmres", "lu"), default=integrate.SOLVER)
    ap.add_argument("--jacobian", choices=("analytic", "difference"), default=integrate.JACOBIAN)
    args = ap.parse_args(argv)
    args.hours = sorted(set(args.hours))
    dm = D.load(args.model_root)
    d = dm.diseases.get(args.disease)
    head = [f"# 病：{args.disease}" + (f"（{d.name_ja} / {d.name_en}；{d.place.text()}）" if d else ""), "",
            f"每团 {args.people} 人，随机种子 {args.seed}；强度分位点 {', '.join(f'{q:g}' for q in args.quantiles)}；"
            f"病程列起病后 {', '.join(f'{h:g}' for h in args.hours)} 小时。",
            f"解法 {args.solver}，Jacobian {args.jacobian}。", ""]
    if dm.problems or d is None or d.has_blocks:
        why = render(dm.problems) if dm.problems else (f"没有病 {args.disease}\n" if d is None else "这个病写了 neural_blocks，这一批不走\n")
        args.out.write_bytes(("\n".join(head + ["没有走：", why])).encode("utf-8"))
        print(f"没有走 → {args.out}")
        return 1
    head += [f"强度分布：{d.intensity.family}（mean {d.intensity.mean:g}, sd {d.intensity.sd:g}"
             + (f", df {d.intensity.df:g}" if d.intensity.df is not None else "") + "）。", "",
             "加治疗后的病程：等治疗那一批并进来（这一批不出）。", ""]
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))
    body, tally = [], {}
    label = {n: dm.model.loaded.schema.cells[n].name_ja or "" for n in dm.model.compiled.cells}
    for sc in scenarios:
        body += scenario_section(dm, d, args.model_root, sc, args, tally)
        end = ["", *rounding.lines(tally, label)]
        args.out.write_bytes(("\n".join(head + body + end) + "\n").encode("utf-8"))   # keep what is done so far
    print(f"{len(scenarios)} 组背景 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
