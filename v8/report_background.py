"""「背景的人」: groups of people with a given background walked to their presentation age, each beside the
same-age group without that background.  Per cell: the median and the range (min to max) in the cell's own
unit, and (median with − median without) ÷ the cell's integration tolerance, sorted by it, no threshold.

    python -m v8.report_background <model dir> --scenarios <file.json> --out <file.txt> [--log <file.log>]
        [--people 8] [--seed 0] [--cache <dir>] [--despite-problems] [--solver gmres|lu]
        [--jacobian analytic|difference]

The scenarios file is a list of {"title", "source", "age_years", "with": {reported background},
"without": {reported background}} (reported items as ``background.draw`` takes them); the program
holds no age or background of its own.  ``--despite-problems`` walks a model whose background has
problems: the flux side must be clean; the blocks with problems are not executed and every
problem is printed at the top of the report.  The people count and the seed are display choices.

The report is meant to be read as it is (no wall clock, no commit in it); the run numbers (seconds,
steps, rejected steps, cache) go to the ``--log`` file (default: the report's name with ``.log``).
The tolerance is the one the group walk used: ``ensemble.tolerances`` (atol) + ``integrate.RTOL`` × |value|,
compared in stored units (log cells: u = ln of the amount), the same measure as ``report_treatment``.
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

TITLE = "# 背景的人：带这组背景和不带的同龄人，走到就诊年龄时每一格的样子"
HEAD = ("每组两团人，同一个就诊年龄、同样的人数和随机种子：一团照报告的背景（「带」），一团把这组背景报成没有（「对照」）；"
        "没报告的背景照模型文件的先验抽。两团都从参考年龄的人群起点走到就诊年龄，不加病、不加治疗。\n\n"
        "每一格印走完的人的中位数和范围（最小 – 最大），值是这一格自己的单位（log 格印 e^u）；absent 的人不算进去，"
        "「有几人」是走完的人里这一格不是 absent 的人数。\n\n"
        "「差/容差」=（带的中位数 − 对照的中位数）÷ 这一格的积分容差（对照那团的 atol + rtol × |对照的中位数|），"
        "在存储空间里比（log 格比 u = ln 值）；和治疗曲线那份是同一个量法。正 = 带的高。两团各自积分、人也各自抽，"
        "差只有几倍容差的多半是积分误差和抽样，不是背景的作用。不设门槛：每一格都列，按格名的前缀分块，块里按 |差/容差| "
        "从大到小排；只有一团里有这格的人记 ∞。\n\n"
        "走不完的人（停在哪格、哪条通路）按原话列在每组的表后。")


def fmt(v: float) -> str:
    return "—" if not math.isfinite(v) else f"{v:.4g}"


def signed(v: float) -> str:
    if math.isnan(v):
        return "—"
    return ("∞" if v > 0 else "−∞") if math.isinf(v) else f"{v:+.3g}"


def physical(scale: int, values: np.ndarray) -> np.ndarray:
    """The cell's own unit: e^u for log / log_capacity (约定 1.1), the stored value otherwise."""
    return np.exp(values) if scale in (1, 2) else values


def stored_median(rows: np.ndarray) -> np.ndarray:
    """Per column: the median over the finite entries (nan when none)."""
    with np.errstate(all="ignore"):
        return np.array([np.median(col[np.isfinite(col)]) if np.isfinite(col).any() else math.nan for col in rows.T])


def summary(g: ensemble.Group, c) -> list[tuple[float, float, float, int]]:
    """Per cell: (median, min, max, how many people have it) in the cell's own unit, over the people who reached
    presentation."""
    out = []
    rows = g.end[g.ok]
    for i in range(len(g.cells)):
        col = physical(int(c.scale[i]), rows[:, i])
        col = col[np.isfinite(col)]
        out.append((float(np.median(col)), float(col.min()), float(col.max()), len(col)) if len(col)
                   else (math.nan, math.nan, math.nan, 0))
    return out


def ratio(a: float, b: float, atol: float, rtol: float) -> float:
    """(a − b) ÷ (atol + rtol |b|) in stored units; ∞ with a's sign side when only one side has the cell."""
    if math.isnan(a) and math.isnan(b):
        return math.nan
    if math.isnan(a) or math.isnan(b):
        return math.inf if math.isnan(b) else -math.inf
    return (a - b) / (atol + rtol * abs(b))


def label(cell) -> str:
    return f"{cell.name_ja or ''} / {cell.name_en or ''}"


def blocks(names: tuple[str, ...]) -> dict[str, list[int]]:
    """Cell indices by the name's prefix (the part before the first dot)."""
    out: dict[str, list[int]] = {}
    for i, name in enumerate(names):
        out.setdefault(name.split(".", 1)[0], []).append(i)
    return dict(sorted(out.items()))


def by_size(v: float) -> float:
    return -1.0 if math.isnan(v) else abs(v)


def walk_groups(m: Model, root: Path, sc: dict, args, log: list[str]) -> tuple[dict, list[str]]:
    """Both groups of a scenario: ({"with": Group, "without": Group}, []) or ({}, the lines saying why not)."""
    groups = {}
    for side in ("with", "without"):
        g, found = ensemble.walk(root, float(sc["age_years"]), sc[side], args.people, args.seed,
                                 cache_dir=args.cache, model=m, solver=args.solver, jacobian=args.jacobian)
        if g is None:
            return {}, ["走不了：", render(found)]
        groups[side] = g
        log.append(f"{sc['title']} / {side}: {g.seconds:.1f} 秒{'（缓存）' if g.from_cache else ''}，走完 {int(g.ok.sum())} 人，"
                   f"停下 {len(g.stopped)} 人；积分步 {g.stats.get('steps', 0)}、拒步 {g.stats.get('rejected', 0)}、"
                   f"解法重起 {g.stats.get('solver_starts', 0)}")
        print(log[-1], flush=True)
    return groups, []


def finished(g: ensemble.Group) -> str:
    return f"{g.n} 人里 {int(g.ok.sum())} 人走完"


def stopped_lines(g: ensemble.Group, side: str) -> list[str]:
    if not g.stopped:
        return []
    out = [f"{side}那团走不完的人（原话）：", ""]
    for k in sorted(g.stopped):
        out += [f"- 第 {k} 个人："] + [f"    {line}" for line in g.stopped[k]]
    return out + [""]


def scenario_head(sc: dict, args, groups: dict) -> list[str]:
    return [f"## {sc['title']}", "", f"出处：{sc.get('source', '—')}；就诊年龄 {sc['age_years']} 岁；每团 {args.people} 人，"
            f"随机种子 {args.seed}；解法 {args.solver}，Jacobian {args.jacobian}，rtol {integrate.RTOL:g}。", "",
            f"- 带这些背景（报告的 {json.dumps(sc['with'], ensure_ascii=False, sort_keys=True)}）："
            f"{finished(groups['with'])}",
            f"- 对照（同龄、不带：报告的 {json.dumps(sc['without'], ensure_ascii=False, sort_keys=True)}）："
            f"{finished(groups['without'])}", ""]


def scenario_section(m: Model, root: Path, sc: dict, args, tallies: list, log: list[str]) -> list[str]:
    c, cells = m.compiled, m.loaded.schema.cells
    groups, why = walk_groups(m, root, sc, args, log)
    if not groups:
        return [f"## {sc['title']}", ""] + why + [""]
    for side in ("with", "without"):
        tallies.append((f"{sc['title']} / {'带' if side == 'with' else '对照'}", groups[side].snapped_total()))
    out = scenario_head(sc, args, groups)
    gw, gb = groups["with"], groups["without"]
    if not gw.ok.any() or not gb.ok.any():
        out.append("有一团没有人走完，表不印。")
    else:
        a, b = summary(gw, c), summary(gb, c)
        ma, mb = stored_median(gw.end[gw.ok]), stored_median(gb.end[gb.ok])
        r = [ratio(float(ma[i]), float(mb[i]), float(gb.atol[i]), integrate.RTOL) for i in range(c.n)]
        for prefix, idx in blocks(c.cells).items():
            rows = []
            for i in sorted(idx, key=lambda i: (-by_size(r[i]), c.cells[i])):
                cell = cells[c.cells[i]]
                rows.append([c.cells[i], label(cell), cell.unit or "", fmt(a[i][0]), f"{fmt(a[i][1])} – {fmt(a[i][2])}",
                             str(a[i][3]), fmt(b[i][0]), f"{fmt(b[i][1])} – {fmt(b[i][2])}", str(b[i][3]), signed(r[i])])
            out += [f"### {prefix}", ""] + table(["id", "日本語 / English", "单位", "带：中位数", "带：范围", "带：有几人",
                                                  "对照：中位数", "对照：范围", "对照：有几人", "差/容差"], rows) + [""]
    return out + [""] + stopped_lines(gw, "带") + stopped_lines(gb, "对照")


def rounding_section(m: Model, tallies: list, title: str = "## 舍入贴边") -> list[str]:
    """Every group's rounding tally, then all groups together."""
    names = {n: m.loaded.schema.cells[n].name_ja or "" for n in m.compiled.cells}
    out = [title, ""]
    total: dict = {}
    for name, tally in tallies:
        out.append(f"- {name}：{rounding.total(tally)} 次")
        rounding.merge(total, tally)
    return out + ["", "所有团合起来：", *rounding.lines(total, names), ""]


def common_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--log", type=Path, default=None)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--despite-problems", action="store_true")
    ap.add_argument("--solver", choices=("gmres", "lu"), default=integrate.SOLVER)
    ap.add_argument("--jacobian", choices=("analytic", "difference"), default=integrate.JACOBIAN)


def open_model(args, head: list[str]) -> tuple[Model | None, list[str]]:
    """The model, and the head with its problems (``--despite-problems``); (None, lines) when it does not walk."""
    m = load(args.model_root)
    if m.problems:
        if not (args.despite_problems and m.loaded.compiled is not None):
            return None, head + ["模型有问题，没有走：", render(m.problems)]
        m.compiled = m.loaded.compiled
        head = head + [f"这份模型有 {len(m.problems)} 条读核问题；照 --despite-problems 照走，问题所在的段（整个 events 条目、"
                       "整条 baseline_shift 或背景输入）没有执行：", "", render(m.problems), ""]
    return m, head


def write(path: Path, lines: list[str]) -> None:
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_background")
    common_args(ap)
    args = ap.parse_args(argv)
    log_path = args.log or args.out.with_suffix(".log")
    m, head = open_model(args, [TITLE, "", HEAD, ""])
    if m is None:
        write(args.out, head)
        print(f"模型有问题，没有走 → {args.out}")
        return 1
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))
    body: list[str] = []
    tallies: list = []
    log: list[str] = [f"model: {args.model_root}", f"scenarios: {args.scenarios}"]
    for sc in scenarios:
        body += scenario_section(m, args.model_root, sc, args, tallies, log)
        write(args.out, head + body + rounding_section(m, tallies))
        write(log_path, log)
    print(f"{len(scenarios)} 组背景 → {args.out}（运行数 → {log_path}）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
