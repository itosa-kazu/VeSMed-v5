"""Plain-text reports on the treatment files for Gemini (写法约定 t5c §8, §10).

    python -m v8.report_treatment <model dir> --readcheck --out <file> [--tag t5c]
    python -m v8.report_treatment <model dir> --treatment <id> [--dose D] [--for-hours F] --hours H --out <file>
        (--at-start | --age A) [--with <reported background JSON>] [--times 0,1,2,...]
        [--people 8] [--seed 0] [--solver gmres|lu] [--jacobian analytic|difference] [--cache <dir>]

治疗曲线: one treatment, given alone from t = 0 (presentation) at dose D (default:
the standard dose) for F hours (default: still on; a pulse_and_hold treatment is
on for its own pulse_duration_h), each sample person walked H hours with it and
the same H hours without it.  Listed: every cell that moved under the treatment
(its value differs from the same person's untreated walk by more than the
solver's own tolerance for that cell), in Gemini's names and units, grouped by
the file that defines it: the median over the people at each time, the range at
the last time, the untreated median at the last time.  ``--at-start``: the people
are the reference-age group (population start, background drawn at that age,
baseline shifts, the events falling there), no walk of decades; ``--age A``: the
group walked to age A first (``ensemble.walk``).  Check curves (observations)
come with the observation batch: ``observe`` is the hook, nothing is printed now.
Every walk (to the age, and both curve walks) uses the group's default solver
and Jacobian (``integrate.SOLVER`` / ``integrate.JACOBIAN``) unless chosen; the
head names them and the end lists the rounding placements of all walks
(``rounding.lines``, "0 次" when none).

读核结果（治疗）: every problem in the files under ``treatments/`` and in their
``treatments`` sections, one line each (file:line: where: what); the warnings
"按写法看可能出定义域" on those files' fluxes; one row per treatment (the input
it opens, mode, route, dose, pulse, which fluxes read the input and what they
write; for pulse_and_hold, whether that cell has a clearance flux, i.e. which of
the two §8 第 3 条 writings it is); and, for reference only, inputs nobody reads
and ``rx.*`` cells no treatment file writes.  Nothing in the model files is changed.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import background, domain_warn, ensemble, integrate, rounding, treatment
from .background_schema import Model, load
from .flux_schema import TREATMENT_DIR, Flux
from .population import draw as draw_people
from .problems import Problem, render
from .report_schema import table
from .treatment_schema import Treatment

RX = "rx."   # 约定 0.2: the prefix of the D-layer treatment cells


def in_dir(file: str) -> bool:
    return f"/{TREATMENT_DIR}/" in f"/{file}"


def readers_of(m: Model) -> dict[str, list[Flux]]:
    """input name -> the fluxes reading it (in file / line order)."""
    fs = m.loaded.fluxes
    out: dict[str, list[Flux]] = {}
    for x in sorted(fs.fluxes + fs.later, key=lambda x: (x.place.file, x.place.line or 0)):
        for name in sorted({p.name for p in x.reads() if p.kind == "input"}):
            out.setdefault(name, []).append(x)
    return out


def clearance_targets(m: Model) -> set[str]:
    fs = m.loaded.fluxes
    return {x.target for x in fs.fluxes + fs.later if x.role == "clearance" and x.target is not None}


def writing(t: Treatment, readers: dict[str, list[Flux]], cleared: set[str]) -> str:
    """For pulse_and_hold (约定 8 第 3 条): each cell its input writes, with or without a clearance flux on it."""
    cells = sorted({w for x in readers.get(t.input, ()) for w in x.writes()})
    if t.mode != "pulse_and_hold":
        return "—"
    return "、".join(f"{c} {'有 clearance（脉冲后回落）' if c in cleared else '没有 clearance（脉冲后保持）'}"
                     for c in cells) or "—"


def readcheck(m: Model, tag: str) -> str:
    tree = m.loaded.tree
    files = sorted(d for d in tree.docs if in_dir(d))
    mine = [p for p in m.problems if in_dir(p.file) or p in (m.treatments.problems if m.treatments else [])]
    others = [p for p in m.problems if p not in mine]
    tx = m.treatments.treatments if m.treatments else {}
    readers = readers_of(m)
    cleared = clearance_targets(m)
    fs = m.loaded.fluxes
    tx_fluxes = [x for x in fs.fluxes + fs.later if in_dir(x.place.file)]
    out = [f"读核结果（治疗，{tag}）", "",
           f"读了 {len(tree.docs)} 个 YAML 文件，其中 {TREATMENT_DIR}/ 下 {len(files)} 个；这里列 {TREATMENT_DIR}/ 的文件和 "
           f"treatments 段的问题 {len(mine)} 条（别的文件的问题 {len(others)} 条，见机制、背景读核）。"
           "每条一行：文件:行号: 位置: 哪里不对，按文件、行号排。", "",
           "这一次核了：treatments 段（每种治疗的字段，约定 8 示例与第 1–3 条）、顶层段（只许 module_id、treatments、"
           "variables_written、fluxes）、这些文件里的 variables_written 和 fluxes（和机制文件同一套核法，编译进同一个右端和"
           "同一个解析 Jacobian）。", ""]
    out.append(render(mine).rstrip("\n") if mine else "没有问题。")
    warned = [p for p in domain_warn.warnings(m.loaded) if in_dir(p.file)]
    out += ["", f"告警：治疗文件里按写法看可能出定义域（{len(warned)} 处；不算错：约定 2.3 写了定义域的曲线直接读了可以取负的"
                "存储值，真负了走到那一刻按名停）：", ""]
    out.append(render(warned).rstrip("\n") if warned else "没有。")
    modes = Counter(t.mode for t in tx.values())
    out += ["", "读通的数目：",
            f"  治疗 {len(tx)} 种（" + "、".join(f"{k} {n}" for k, n in sorted(modes.items())) +
            f"；有剂量概念 {sum(t.standard_dose is not None for t in tx.values())} 种）",
            f"  通路 {len(tx_fluxes)} 条（其中读代数量的 {sum(1 for x in fs.later if in_dir(x.place.file))} 条）；"
            f"读 input.* 的 {sum(1 for x in tx_fluxes if any(p.kind == 'input' for p in x.reads()))} 条", ""]
    out += ["每种治疗一行。「开时 input」：约定 8 第 2 条，有剂量概念的 = 实际剂量 / standard_dose.default，没有的 = 1.0；"
            "pulse_and_hold 在 [start_h, start_h + pulse_duration_h] 里开（第 3 条）。「读它的通路」：读 input.<id> 的通路条数和"
            "它们写的格。最后一列只对 pulse_and_hold：那一格有没有 clearance 通路（第 3 条的两种写法）。", ""]
    rows = []
    for tid in sorted(tx):
        t = tx[tid]
        xs = readers.get(t.input, [])
        prior = f"{t.prior.family}({t.prior.a:g}, {t.prior.b:g})" if t.prior else "—"
        rows.append([t.place.text(), t.treatment_id, t.name_ja, t.name_en, t.mode, t.default_route, t.dose_unit or "—",
                     "—" if t.standard_dose is None else f"{t.standard_dose:g}", prior,
                     "—" if t.pulse_duration_h is None else f"{t.pulse_duration_h:g}",
                     f"{len(xs)}：" + "、".join(sorted({w for x in xs for w in x.writes()})), writing(t, readers, cleared)])
    out += table(["位置", "treatment_id", "日本語", "English", "mode", "default_route", "dose_unit", "standard_dose",
                  "prior", "pulse_duration_h", "读它的通路", "pulse_and_hold 的写法"], rows) if rows else ["  没有"]
    idle = [t for t in (tx[k] for k in sorted(tx)) if t.input not in readers]
    rx_cells = sorted(n for n in m.loaded.schema.cells if n.startswith(RX))
    written = {w for x in tx_fluxes for w in x.writes()}
    unwritten = [n for n in rx_cells if n not in written]
    elsewhere = sorted({(name, x.place.text()) for name, xs in readers.items() if name.startswith("input.")
                        for x in xs if not in_dir(x.place.file)})
    out += ["", "供参考（不算错）：", "",
            f"  写了却没有通路读的 input（开不开都一样）：{len(idle)} 个" + ("" if not idle else "：" +
                                                                 "、".join(t.input for t in idle)),
            f"  {RX}* 格 {len(rx_cells)} 个，{TREATMENT_DIR}/ 的通路没写到的：{len(unwritten)} 个" + ("" if not unwritten else "：" +
                                                                                          "、".join(unwritten)),
            f"  {TREATMENT_DIR}/ 以外的文件里读 input.* 的通路：{len(elsewhere)} 条" + ("" if not elsewhere else "：" +
                                                                       "、".join(f"{p}（{n}）" for n, p in elsewhere))]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------ the curves ---

DEFAULT_TIMES = (0.0, 1.0, 2.0, 4.0, 8.0, 12.0, 24.0, 48.0, 72.0, 168.0)   # display only; cut at --hours, which is added
BIG = 100.0   # display only: the head line counts cells differing by more than this many tolerances


@dataclass
class Start:
    """The people a treatment is given to: state, which cells are there, their background timetable."""
    age: float
    y: dict[int, np.ndarray]
    present: dict[int, np.ndarray]
    schedules: dict[int, background.Schedule]
    stopped: dict[int, list[str]] = field(default_factory=dict)
    seconds: float = 0.0
    snapped: dict = field(default_factory=dict)   # rounding placements of the walk to the age (``rounding``)


@dataclass
class Curves:
    times: tuple[float, ...]
    treated: dict[int, np.ndarray]          # person -> (len(times), cells), physical units, nan = absent
    untreated: dict[int, np.ndarray]
    stopped: dict[int, list[str]]           # person -> what stopped either walk
    stats: dict[str, int]
    seconds: float
    atol: np.ndarray | None = None          # the solver's absolute tolerance per cell (stored units)
    snapped: dict = field(default_factory=dict)   # rounding placements of both walks (``rounding``)


def start_at_reference(m: Model, reported: dict, n: int, seed: int) -> Start:
    """The reference-age group: population start, background (drawn at that age), baseline shifts, its events."""
    clock = time.perf_counter()
    ref = reference_age(m)
    w = ensemble.Walker(m, ref, ref, reported, n, seed)   # no walk: solver settings unused
    people = draw_people(m.loaded.schema, n, seed)
    out = Start(ref, {}, {}, {})
    for k in range(n):
        (y, present, sch), _, found = w.prepare(people, k)
        for jump in (j for j in sch.jumps if j.t == sch.t_start) if not found else ():
            found = found or background.apply_jump(m.compiled, y, present, jump)   # 旧路 --at-start：此处不往下走、无约定 2.4 逐格 atol，不接贴边
        if found:
            out.stopped[k] = ensemble.texts(k, found)
            continue
        out.y[k], out.present[k], out.schedules[k] = y, present, sch
    out.seconds = time.perf_counter() - clock
    return out


def start_at_age(m: Model, root: Path, age: float, reported: dict, n: int, seed: int,
                 solver: str = integrate.SOLVER, cache: Path | None = None,
                 jacobian: str = integrate.JACOBIAN) -> tuple[Start | None, list[Problem]]:
    """The group walked from the reference age to ``age`` (ensemble.walk); each person's timetable recomputed."""
    g, found = ensemble.walk(root, age, reported, n, seed, cache_dir=cache, solver=solver, model=m, jacobian=jacobian)
    if g is None:
        return None, found
    w = ensemble.Walker(m, g.ref_age, age, reported, n, seed, solver, integrate.RTOL, jacobian)
    people = draw_people(m.loaded.schema, n, seed)
    out = Start(age, {}, {}, {}, dict(g.stopped), g.seconds, g.snapped_total())
    for k in range(n):
        if k in g.stopped:
            continue
        out.y[k], out.present[k] = np.where(g.present[k], g.end[k], 0.0), g.present[k].copy()
        out.schedules[k] = w.prepare(people, k)[0][2]
    return out, []


def reference_age(m: Model) -> float:
    ages = sorted({a for a, _ in m.loaded.schema.reference_ages})
    if len(ages) != 1:
        raise SystemExit(f"reference_age_years 要恰好一个值，读到 {ages}")
    return float(ages[0])


def physical(c, y: np.ndarray) -> np.ndarray:
    """Stored values -> the cell's own unit (约定 1.1: e^u for log / log_capacity)."""
    log = np.isin(c.scale, (1, 2))
    return np.where(log, np.exp(np.where(log, y, 0.0)), y)


def walk_curves(m: Model, start: Start, plan: treatment.Plan, hours: float, times: tuple[float, ...],
                solver: str = integrate.SOLVER, jacobian: str = integrate.JACOBIAN,
                rtol: float = integrate.RTOL) -> Curves:
    """Each person H hours with the plan and H hours without it (case hours, presentation = 0)."""
    c = m.compiled
    clock = time.perf_counter()
    rows = np.array([start.y[k] for k in sorted(start.y)]) if start.y else np.zeros((0, c.n))
    atol = ensemble.tolerances(c, np.where(np.array([start.present[k] for k in sorted(start.y)]), rows, np.nan)
                               if start.y else rows, rtol)
    out = Curves(times, {}, {}, dict(start.stopped), {}, 0.0, atol)
    none = treatment.Plan()
    for k in sorted(start.y):
        sch = start.schedules[k]
        for p, sink in ((plan, out.treated), (none, out.untreated)):
            r = integrate.run(c, start.y[k], start.present[k], 0.0, hours, inputs0=treatment.after_presentation(c, sch, p, 0.0),
                              changes=p.changes(c, 0.0, hours), t_out=times, rtol=rtol, atol=atol, solver=solver,
                              jacobian=jacobian)
            for name, v in r.stats.items():
                out.stats[name] = out.stats.get(name, 0) + v
            rounding.merge(out.snapped, r.snapped)
            if r.stopped:
                side = "给药" if p is plan else "不给药"
                out.stopped.setdefault(k, []).extend(f"第 {k} 个人（{side}，走到 t = {r.t_end:.6g} h）: {q.text()}"
                                                     for q in r.stopped)
                break
            sink[k] = np.where(r.present, physical(c, r.y), np.nan)
    for k in list(out.treated):
        if k in out.stopped or k not in out.untreated:
            out.treated.pop(k, None)
            out.untreated.pop(k, None)
    out.seconds = time.perf_counter() - clock
    return out


def moved(m: Model, cv: Curves, rtol: float) -> dict[int, float]:
    """Cells whose treated value differs from the untreated one, for some person and time, by more than that
    cell's own solver tolerance (atol + rtol |value|, in stored units) -> the largest difference in tolerances
    (inf: present on one side only)."""
    c = m.compiled
    out: dict[int, float] = {}
    log = np.isin(c.scale, (1, 2))
    for k in cv.treated:
        a, b = cv.treated[k], cv.untreated[k]
        with np.errstate(all="ignore"):
            sa, sb = np.where(log, np.log(a), a), np.where(log, np.log(b), b)
            ratio = np.abs(sa - sb) / (cv.atol + rtol * np.abs(sb))
        ratio = np.where(np.isnan(a) != np.isnan(b), np.inf, np.nan_to_num(ratio, nan=0.0))
        for i in np.flatnonzero((ratio > 1.0).any(axis=0)).tolist():
            out[i] = max(out.get(i, 0.0), float(ratio[:, i].max()))
    return out


def fmt(v: float) -> str:
    return "—" if not math.isfinite(v) else f"{v:.4g}"


def median(rows: list[np.ndarray]) -> np.ndarray:
    with np.errstate(all="ignore"):
        stack = np.array(rows)
        return np.array([np.median(col[np.isfinite(col)]) if np.isfinite(col).any() else math.nan for col in stack.T])


def curve_report(m: Model, args, t: Treatment, plan: treatment.Plan, start: Start, cv: Curves, times: tuple[float, ...],
                 observe: Callable | None = None) -> str:
    c, cells = m.compiled, m.loaded.schema.cells
    g = plan.given[0]
    dose = "标准剂量（没写剂量，约定 8 第 2 条取 1.0）" if g.dose is None else f"{g.dose:g} {t.dose_unit}"
    if t.standard_dose is None:
        dose = "无剂量概念（开时 1.0）"
    on = f"[{g.on:g}, {g.off:g}] h" if math.isfinite(g.off) else f"{g.on:g} h 起一直开"
    head = [f"# 治疗曲线：{t.name_ja} / {t.name_en}（{t.treatment_id}）", "",
            f"- 给法：mode {t.mode}，途径 {g.route}；剂量 {dose}；input.{t.treatment_id} 开时 = {g.value:g}；开窗 {on}"
            + ("（pulse_and_hold 的开窗是 [start_h, start_h + pulse_duration_h]，--for-hours 不用）" if t.mode == "pulse_and_hold" else ""),
            f"- 走多久：{args.hours:g} h（t = 0 是开药那一刻）；印的时刻：{', '.join(f'{x:g}' for x in times)} h",
            f"- 起点：" + (f"{start.age:g} 岁（参考年龄）那一团：人群起点、背景按先验在这个年龄抽、baseline_shifts、落在起点的 events；"
                         "没走几十年" if args.at_start else f"走到 {start.age:g} 岁的一团（ensemble.walk，同一解法和 Jacobian，用时 {start.seconds:.1f} s）"),
            f"- 报告的背景：{json.dumps(args.reported, ensure_ascii=False, sort_keys=True)}；{args.people} 人，随机种子 {args.seed}；"
            f"解法 {args.solver}，Jacobian {args.jacobian}，rtol {args.rtol:g}",
            f"- 走完的 {len(cv.treated)} 人，停下的 {len(cv.stopped)} 人；两遍（给药 / 不给药）共积分步 {cv.stats.get('steps', 0)}、"
            f"拒步 {cv.stats.get('rejected', 0)}、解法重起 {cv.stats.get('solver_starts', 0)}；墙钟 {cv.seconds:.1f} s", "",
            "「动了的格」：同一个人给药那一遍和不给药那一遍的值，在某个时刻差得超过这一格自己的积分容差（atol + rtol × |值|，"
            "存储空间里比）。两遍各自积分，各有积分误差，所以差只有几倍容差的多半是积分误差，不是药的作用；「差/容差」列是"
            "所有人、所有时刻里最大的那个倍数，每个文件里按它从大到小排。值是格自己的单位（log 格印 e^u）；每个时刻印走完的人的"
            "中位数，最后两列是最后时刻给药的范围和不给药的中位数。", ""]
    if cv.stopped:
        head += ["停下的人："] + [f"    {line}" for k in sorted(cv.stopped) for line in cv.stopped[k]] + [""]
    label = {n: cells[n].name_ja or "" for n in c.cells}
    snapped = rounding.merge(rounding.merge({}, start.snapped), cv.snapped)
    end = ["", *rounding.lines(snapped, label)]
    if not cv.treated:
        return "\n".join(head + ["没有人走完，没有曲线可印。"] + end) + "\n"
    idx = moved(m, cv, args.rtol)
    ks = sorted(cv.treated)
    per_time = [median([cv.treated[k][j] for k in ks]) for j in range(len(times))]
    last = np.array([cv.treated[k][-1] for k in ks])
    base = median([cv.untreated[k][-1] for k in ks])
    groups: dict[str, list[int]] = {}
    for i in sorted(idx):
        groups.setdefault(cells[c.cells[i]].place.file, []).append(i)
    big = sum(1 for v in idx.values() if v > BIG)
    body = [f"动了的格：{len(idx)} 个（共 {c.n} 格），分在 {len(groups)} 个文件里；其中差过 {BIG:g} 倍容差的 {big} 个。", ""]
    for file in sorted(groups):
        body += [f"## {file}", ""]
        rows = []
        for i in sorted(groups[file], key=lambda i: (-idx[i], c.cells[i])):
            cell = cells[c.cells[i]]
            col = last[:, i]
            fin = col[np.isfinite(col)]
            rng = f"{fmt(fin.min())} – {fmt(fin.max())}" if len(fin) else "—"
            rows.append([c.cells[i], cell.name_ja or "", cell.unit or ""] + [fmt(per_time[j][i]) for j in range(len(times))]
                        + [rng, fmt(base[i]), fmt(idx[i])])
        body += table(["名字", "日本語", "单位"] + [f"{x:g} h" for x in times] + ["最后·范围", "不给药·最后", "差/容差"],
                      rows) + [""]
    tail = ["检查的曲线：等检查那一批（observe）并进来再印。"] if observe is None else observe(m, cv, times)
    return "\n".join(head + body + tail + end) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_treatment")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--readcheck", action="store_true", help="the treatments read-check (no walking)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--treatment", default=None)
    ap.add_argument("--dose", type=float, default=None)
    ap.add_argument("--for-hours", type=float, default=None, help="how long it is given (default: still on)")
    ap.add_argument("--hours", type=float, default=None, help="how long each person walks")
    where = ap.add_mutually_exclusive_group()
    where.add_argument("--at-start", action="store_true")
    where.add_argument("--age", type=float, default=None)
    ap.add_argument("--with", dest="reported", type=json.loads, default={})
    ap.add_argument("--times", default=None)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--solver", default=integrate.SOLVER, choices=("lu", "gmres"))
    ap.add_argument("--jacobian", default=integrate.JACOBIAN, choices=("analytic", "difference"))
    ap.add_argument("--rtol", type=float, default=integrate.RTOL)
    ap.add_argument("--cache", type=Path, default=None)
    args = ap.parse_args(argv)
    m = load(args.model_root)
    tag = args.tag or args.model_root.name
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.readcheck:
        args.out.write_bytes(readcheck(m, tag).encode("utf-8"))
        print(f"{len(m.treatments.treatments)} 种治疗，问题 {len(m.problems)} 条（全部文件）→ {args.out}")
        return 0
    if args.treatment is None or args.hours is None or not (args.at_start or args.age is not None):
        ap.error("--treatment, --hours and one of --at-start / --age are needed (or --readcheck)")
    if m.problems:
        args.out.write_bytes(("模型有问题，没有走：\n" + render(m.problems)).encode("utf-8"))
        print(f"{len(m.problems)} 条问题，没有走 → {args.out}")
        return 1
    entry = {"treatment_id": args.treatment, "start_h": 0.0,
             "stop_h": None if args.for_hours is None else args.for_hours}
    if args.dose is not None:
        entry["dose"] = args.dose
    plan, found = treatment.read(m.treatments, [entry])
    if found:
        args.out.write_bytes(("给法有问题，没有走：\n" + render(found)).encode("utf-8"))
        print(render(found), end="")
        return 1
    times = tuple(sorted({float(x) for x in args.times.split(",")} if args.times else
                         {x for x in DEFAULT_TIMES if x <= args.hours} | {args.hours}))
    if args.at_start:
        start = start_at_reference(m, args.reported, args.people, args.seed)
    else:
        start, found = start_at_age(m, args.model_root, args.age, args.reported, args.people, args.seed, args.solver,
                                    args.cache, args.jacobian)
        if start is None:
            args.out.write_bytes(("走不到起点：\n" + render(found)).encode("utf-8"))
            return 1
    cv = walk_curves(m, start, plan, args.hours, times, args.solver, args.jacobian, args.rtol)
    t = m.treatments.treatments[args.treatment]
    args.out.write_bytes(curve_report(m, args, t, plan, start, cv, times).encode("utf-8"))
    print(f"{t.treatment_id}: 走完 {len(cv.treated)} 人，停下 {len(cv.stopped)} 人，{cv.seconds:.1f} s → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
