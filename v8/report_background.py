"""Groups of people with a given background walked to their presentation age, each beside the same-age group
without that background: per cell the median and the range (min to max) in the cell's own unit.

    python -m v8.report_background <model dir> --scenarios <file.json> --out <file.txt>
        [--people 8] [--seed 0] [--cache <dir>] [--despite-problems] [--solver gmres|lu]
        [--jacobian analytic|difference]

The scenarios file is a list of {"title", "source", "age_years", "with": {reported background},
"without": {reported background}} (reported items as ``background.draw`` takes them); the program
holds no age or background of its own.  ``--despite-problems`` walks a model whose background has
problems: the flux side must be clean; the blocks with problems are not executed and every
problem is printed at the top of the report.  The people count and the seed are display choices.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from . import ensemble, integrate, rounding
from .background_schema import Model, load
from .problems import render
from .report_schema import table

HEAD = ("小网络（neural_blocks）和代数量（derived）还没接上：读它们的通路这一批不编译，"
        "所以下面的数缺了这些通路的作用，只证明「代码走得通」，不是结论，不拿给 Gemini 看。")


def fmt(v: float) -> str:
    return "—" if not math.isfinite(v) else f"{v:.4g}"


def physical(scale: int, values: np.ndarray) -> np.ndarray:
    """The cell's own unit: e^u for log / log_capacity (约定 1.1), the stored value otherwise."""
    return np.exp(values) if scale in (1, 2) else values


def summary(g: ensemble.Group, c) -> list[tuple[float, float, float, int]]:
    """Per cell: (median, min, max, how many people have it) over the people who reached presentation."""
    out = []
    rows = g.end[g.ok]
    for i in range(len(g.cells)):
        col = physical(int(c.scale[i]), rows[:, i])
        col = col[np.isfinite(col)]
        out.append((float(np.median(col)), float(col.min()), float(col.max()), len(col)) if len(col)
                   else (math.nan, math.nan, math.nan, 0))
    return out


def scenario_section(m: Model, root: Path, sc: dict, args, tallies: list | None = None) -> list[str]:
    c = m.compiled
    groups = {}
    for side in ("with", "without"):
        g, found = ensemble.walk(root, float(sc["age_years"]), sc[side], args.people, args.seed,
                                 cache_dir=args.cache, model=m, solver=args.solver, jacobian=args.jacobian)
        if g is None:
            return [f"## {sc['title']}", "", "走不了：", render(found)]
        groups[side] = g
        if tallies is not None:
            tallies.append((f"{sc['title']} / {'带' if side == 'with' else '对照'}", g.snapped_total()))
        print(f"{sc['title']} / {side}: {g.seconds:.1f} 秒，停下 {len(g.stopped)} 人", flush=True)
    out = [f"## {sc['title']}", "", f"出处：{sc.get('source', '—')}；就诊年龄 {sc['age_years']} 岁；"
           f"每团 {args.people} 人，随机种子 {args.seed}。", ""]
    for side, label in (("with", "带这些背景"), ("without", "对照（同龄、不带）")):
        g = groups[side]
        out.append(f"- {label}：报告的背景 {json.dumps(sc[side], ensure_ascii=False, sort_keys=True)}；"
                   f"用时 {g.seconds:.1f} 秒{'（缓存）' if g.from_cache else ''}；走到就诊的 {int(g.ok.sum())} 人，"
                   f"中途停下的 {len(g.stopped)} 人；积分步 {g.stats.get('steps', 0)}、拒步 {g.stats.get('rejected', 0)}、"
                   f"解法重起 {g.stats.get('solver_starts', 0)}")
        for k in sorted(g.stopped):
            out += [f"    {line}" for line in g.stopped[k]]
    a, b = summary(groups["with"], c), summary(groups["without"], c)
    rows = []
    for i, name in enumerate(c.cells):
        cell = m.loaded.schema.cells[name]
        rows.append([name, cell.name_ja or "", cell.unit or "", fmt(a[i][0]), f"{fmt(a[i][1])} – {fmt(a[i][2])}",
                     fmt(b[i][0]), f"{fmt(b[i][1])} – {fmt(b[i][2])}"])
    return out + [""] + table(["名字", "日本語", "单位", "带：中位数", "带：范围", "对照：中位数", "对照：范围"], rows) + [""]


def rounding_section(m: Model, tallies: list) -> list[str]:
    """Every group's rounding tally, then all groups together."""
    label = {n: m.loaded.schema.cells[n].name_ja or "" for n in m.compiled.cells}
    out = ["## 舍入贴边", ""]
    total: dict = {}
    for name, tally in tallies:
        out.append(f"- {name}：{rounding.total(tally)} 次")
        rounding.merge(total, tally)
    return out + ["", "所有团合起来：", *rounding.lines(total, label), ""]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_background")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--despite-problems", action="store_true")
    ap.add_argument("--solver", choices=("gmres", "lu"), default=integrate.SOLVER)
    ap.add_argument("--jacobian", choices=("analytic", "difference"), default=integrate.JACOBIAN)
    args = ap.parse_args(argv)
    m = load(args.model_root)
    head = ["# 背景前推的一团（只证明代码走得通）", "", HEAD, ""]
    if m.problems:
        if not (args.despite_problems and m.loaded.compiled is not None):
            args.out.write_bytes(("\n".join(head + ["模型有问题，没有走：", render(m.problems)])).encode("utf-8"))
            print(f"{len(m.problems)} 条问题，没有走 → {args.out}")
            return 1
        m.compiled = m.loaded.compiled
        head += [f"这份模型有 {len(m.problems)} 条读核问题；照 --despite-problems 照走，问题所在的段（整个 events 条目、"
                 "整条 baseline_shift 或背景输入）没有执行：", "", render(m.problems)]
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))
    body: list[str] = []
    tallies: list = []
    for sc in scenarios:
        body += scenario_section(m, args.model_root, sc, args, tallies)
        args.out.write_bytes(("\n".join(head + body + rounding_section(m, tallies)) + "\n").encode("utf-8"))
    print(f"{len(scenarios)} 组背景 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
