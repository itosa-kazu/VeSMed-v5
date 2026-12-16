"""The start check: N sample people at the reference age, one evaluation of the right-hand side each, and who
stops where (DESIGN §5; 写法约定 §5, §6.3).

Each person is prepared exactly as ``ensemble`` prepares the walk: drawn from
the population start, given a whole background (nothing reported: every input
from its prior, evaluated at the presentation age), shifted by the
``baseline_shifts``; then the events that act at the reference age (past events
placed there) act, the inputs take their values at that moment, absent cells fed
by a positive inflow are activated (1.3), and the right-hand side is evaluated
once and checked by ``guard`` -- the same checks the walk makes before its
first step.  Nothing is walked, clipped or changed.

    python -m v8.report_start <model dir> --age <presentation age> --out <file> [--people 64] [--seed 0]
        [--despite-problems]

The number of people, the seed and the presentation age are printed in the
report; none of them is a model number.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from . import background, integrate, rounding
from .background_schema import Model, load
from .ensemble import Walker
from .population import draw as draw_people
from .problems import Problem, render

# Display only: the part of a message that differs from person to person (the time, the value read).
VARIES = (re.compile(r"^t = [^:]+ h: "), re.compile(r"，读到 [^（，]+"), re.compile(r" = [-+0-9.eE]+(?=，)"))


def first_checks(w: Walker, people, k: int, tally: dict | None = None) -> list[Problem]:
    """What stops person k at the reference age: in the preparation, at the events there, or in the first check.

    Rounding-level placements at that first check (``rounding``) go into ``tally`` when one is given.
    """
    (y, present, sch), _, found = w.prepare(people, k)
    if found:
        return found
    t = sch.t_start
    for jump in (j for j in sch.jumps if j.t == t):
        found = background.apply_jump(w.c, y, present, jump)   # 旧路：无约定 2.4 逐格 atol（下行 integrate.run 用旧常数 integrate.ATOL），不接贴边
        if found:
            return found
    r = integrate.run(w.c, y, present, t, t, inputs0=sch.inputs_at(w.c, t), changes=sch.changes(w.c, t, t),
                      solver=w.solver, jacobian=w.jacobian)
    if tally is not None:
        rounding.merge(tally, r.snapped)
    return r.stopped


def common(p: Problem) -> tuple[str, int, str, str]:
    """(file, line, where, message without what varies between people), for grouping."""
    text = p.message
    for pattern in VARIES:
        text = pattern.sub("", text)
    return p.file, p.line or 0, p.where, text


def shown(key: tuple[str, int, str, str]) -> str:
    file, line, where, text = key
    return f"{file}:{line}: {where}: {text}" if line else f"{file}: {where}: {text}"


def check(m: Model, age: float, n: int, seed: int, tally: dict | None = None) -> dict[int, list[Problem]]:
    ref = float(sorted({a for a, _ in m.loaded.schema.reference_ages})[0])
    w = Walker(m, ref, age, {}, n, seed)
    people = draw_people(m.loaded.schema, n, seed)
    return {k: found for k in range(n) if (found := first_checks(w, people, k, tally))}


def report(m: Model, age: float, n: int, seed: int, stopped: dict[int, list[Problem]], head: list[str],
           tally: dict | None = None) -> str:
    ref = sorted({a for a, _ in m.loaded.schema.reference_ages})[0]
    by_place: dict[tuple, list[int]] = defaultdict(list)
    for k in sorted(stopped):
        for line in sorted({common(p) for p in stopped[k]}):
            by_place[line].append(k)
    out = head + [f"人数 {n}，种子 {seed}；就诊年龄 {age:g} 岁（没有报告的背景项全按先验在这个年龄上抽）；"
                  f"参考年龄 {ref:g} 岁（起点）。",
                  f"起点上过得去的 {n - len(stopped)} 人，停下的 {len(stopped)} 人。", ""]
    tail = ["", *rounding.lines(tally or {}, {n: m.loaded.schema.cells[n].name_ja or "" for n in m.compiled.cells})]
    if not stopped:
        return "\n".join(out + ["没有人在起点停下。"] + tail) + "\n"
    out += ["按停下的地方合并（同一条通路、同一种毛病的人合成一行；后面是人数和编号，编号从 0 数）：", ""]
    for line in sorted(by_place, key=lambda s: (-len(by_place[s]), s)):
        people = by_place[line]
        out.append(f"{shown(line)} —— {len(people)} 人（第 {', '.join(str(k) for k in people)} 个）")
    out += ["", "逐人逐条（原话）：", ""]
    for k in sorted(stopped):
        out += [f"第 {k} 个人: {p.text()}" for p in stopped[k]]
    return "\n".join(out + tail) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_start")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--age", type=float, required=True, help="就诊年龄（背景先验在这个年龄上抽）")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=64)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--despite-problems", action="store_true")
    args = ap.parse_args(argv)
    m = load(args.model_root)
    head = [f"起点检查（{args.tag or args.model_root.name}）：在参考年龄那一刻，每个人算一遍右端，谁在哪条通路停下", ""]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if m.problems:
        if not (args.despite_problems and m.loaded.compiled is not None):
            args.out.write_bytes("\n".join(head + ["模型有读核问题，没有算：", render(m.problems)]).encode("utf-8"))
            print(f"{len(m.problems)} 条读核问题，没有算 → {args.out}")
            return 1
        m.compiled = m.loaded.compiled
        head += [f"这份模型有 {len(m.problems)} 条读核问题；照 --despite-problems 照算。", ""]
    tally: dict = {}
    stopped = check(m, args.age, args.people, args.seed, tally)
    args.out.write_bytes(report(m, args.age, args.people, args.seed, stopped, head, tally).encode("utf-8"))
    print(f"{args.people} 人，起点停下 {len(stopped)} 人 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
