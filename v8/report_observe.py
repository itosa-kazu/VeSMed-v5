"""The "体检" table: a group of people, every observation's predicted value (写法约定 t5c §9).

Per observation, over the people for whom it can be computed: continuous, the median and the range (min to max)
of the predicted median mu in the file's own unit; binary, of the probability p; ordinal, of the latent score and
of each level's probability.  Observations that cannot be computed for someone are listed with the reason as the
program says it (``likelihood.predict``).  Names and units are the file's (日本語名 / English / observation_id).

    python -m v8.report_observe <model dir> --age A --out F [--people 64 --seed 0 --background F.json --at-start
        --cache DIR --tag T --solver gmres|lu --jacobian analytic|difference]

``--at-start``: no walk; the group at the reference age (population start, background drawn for presentation age
A, baseline shifts applied).  Without it the group is walked to age A (``ensemble.walk``) and the table is at the
end of the walk for everyone who did not stop.  ``--background``: a JSON file of reported background items as
``background.draw`` takes them (default: everything from the prior).  People count and seed are display choices
printed in the head; the program holds no age or background of its own.  The walk uses the group's default
solver and Jacobian (``integrate.SOLVER`` / ``integrate.JACOBIAN``) unless chosen; the head names them and the end
of the table lists the rounding placements of the walk (``rounding.lines``, "0 次" when none or no walk).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from . import background, ensemble, integrate, likelihood as lk, observe, rounding
from .background_schema import Model, load
from .population import draw as draw_people
from .problems import render
from .report_schema import table


def fmt(v: float) -> str:
    return "—" if not np.isfinite(v) else f"{v:.4g}"


def spread(values: list[float]) -> tuple[str, str]:
    if not values:
        return "—", "—"
    a = np.array(values)
    return fmt(float(np.median(a))), f"{fmt(float(a.min()))} 〜 {fmt(float(a.max()))}"


def states_at_start(m: Model, age: float, reported: dict, n: int, seed: int):
    """[(person, State or the problems that stop it)] at the reference age."""
    ref = float(sorted({a for a, _ in m.loaded.schema.reference_ages})[0])
    w = ensemble.Walker(m, ref, age, reported, n, seed)   # no walk: solver settings unused
    people = draw_people(m.loaded.schema, n, seed)
    out = []
    for k in range(n):
        plan, _, found = w.prepare(people, k)
        if found:
            out.append((k, [p.text() for p in found]))
            continue
        y, present, sch = plan
        out.append((k, lk.State(m.compiled, y, present, inputs_vector(m.compiled, sch, 0.0), slopes=False)))
    return out


def inputs_vector(c, sch, t: float) -> np.ndarray:
    got = sch.inputs_at(c, t)
    out = np.zeros(len(c.inputs))
    for i, name in enumerate(c.inputs):
        v = got.get(name, 0.0)
        out[i] = v[0] if isinstance(v, tuple) else v
    return out


def states_at_age(m: Model, root: Path, age: float, reported: dict, n: int, seed: int, cache: Path | None,
                  solver: str = integrate.SOLVER, jacobian: str = integrate.JACOBIAN, tally: dict | None = None):
    """[(person, State or the problems that stopped the walk)] at the end of the walk to ``age``; the walk's
    rounding placements are merged into ``tally`` when given."""
    g, found = ensemble.walk(root, age, reported, n, seed, cache_dir=cache, model=m, solver=solver, jacobian=jacobian)
    if g is None:
        raise SystemExit(render(found))
    if tally is not None:
        rounding.merge(tally, g.snapped_total())
    out = []
    for k in range(n):
        if k in g.stopped:
            out.append((k, list(g.stopped[k])))
            continue
        items, _ = background.draw(m.background, g.ref_age, age, reported, seed, k)
        sch, _ = background.schedule(m.background, items, g.ref_age, age)
        y = np.where(g.present[k], g.end[k], 0.0)
        out.append((k, lk.State(m.compiled, y, g.present[k], inputs_vector(m.compiled, sch, sch.t_end),
                                slopes=False, t=sch.t_end)))
    return out


def rows_for(obs: list[observe.Observation], states) -> tuple[list[list[str]], dict[str, dict[str, list[int]]]]:
    rows, bad = [], defaultdict(lambda: defaultdict(list))
    live = [(k, st) for k, st in states if isinstance(st, lk.State)]
    for o in obs:
        got = []
        for k, st in live:
            p = lk.predict(o, st, slopes=False)
            if p.ok:
                got.append(p)
            else:
                bad[o.id][p.problem].append(k)
        head = [o.id, o.name_ja, o.name_en, o.kind, o.unit or ("p" if o.kind == "binary" else "潜在分")]
        median, rng = spread([p.value for p in got])
        extra = ""
        if o.kind == "ordinal" and got:
            probs = np.array([p.probs for p in got])
            extra = "；".join(f"{lv} {fmt(float(np.median(probs[:, j])))}" for j, lv in enumerate(o.levels))
        rows.append(head + [median, rng, f"{len(got)}/{len(live)}", extra])
    return rows, bad


def report(m: Model, os_: observe.ObservationSchema, states, head: list[str], tally: dict | None = None) -> str:
    obs = os_.items()
    stopped = [(k, st) for k, st in states if not isinstance(st, lk.State)]
    rows, bad = rows_for(obs, states)
    out = head + [f"人数 {len(states)}，其中起不来 / 中途停下 {len(stopped)} 人（不进表）。检查 {len(obs)} 项"
                  f"（读核有问题没读通的 {len(os_.problems)} 项不在表里）。", "",
                  "每行：编号 | 日本語名 | English | 种类 | 单位（二值是概率 p，有序是潜在分）| 中位数 | 范围（最小〜最大）| "
                  "算得出的人数 | 有序：各级概率的中位数。连续的是预测中位数 μ（不加噪声、不按分辨率舍入）。", ""]
    out += table(["编号", "日本語名", "English", "种类", "单位", "中位数", "范围", "算得出", "各级"], rows)
    out += ["", f"有人算不出来的检查（{len(bad)} 项；原因照程序原话，后面是人编号）：", ""]
    if not bad:
        out.append("没有。")
    for oid in [o.id for o in obs if o.id in bad]:
        for why, who in sorted(bad[oid].items()):
            out.append(f"  {oid}: {why}（{len(who)} 人：{', '.join(str(k) for k in who)}）")
    if stopped:
        out += ["", "起不来 / 停下的人：", ""]
        out += [f"  第 {k} 个: {'; '.join(texts)}" for k, texts in stopped]
    if os_.problems:
        out += ["", "读核问题（这些项没读通）：", "", render(os_.problems).rstrip("\n")]
    label = {n: m.loaded.schema.cells[n].name_ja or "" for n in m.compiled.cells}
    out += ["", *rounding.lines(tally or {}, label)]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_observe")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--age", type=float, required=True, help="就诊年龄（背景先验在这个年龄上抽；不加 --at-start 时走到这个年龄）")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=64)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--background", type=Path, default=None, help="报告了的背景（JSON），不给 = 全按先验抽")
    ap.add_argument("--at-start", action="store_true", help="不往前走，在参考年龄起点那一团上出表")
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--tag", default=None)
    ap.add_argument("--solver", choices=("gmres", "lu"), default=integrate.SOLVER)
    ap.add_argument("--jacobian", choices=("analytic", "difference"), default=integrate.JACOBIAN)
    args = ap.parse_args(argv)
    m = load(args.model_root)
    os_ = observe.check_observations(m.loaded.tree, m.loaded.schema, m.loaded.fluxes)
    reported = json.loads(args.background.read_text(encoding="utf-8")) if args.background else {}
    where = "参考年龄起点（不往前走）" if args.at_start else f"走到就诊年龄 {args.age:g} 岁的末态"
    head = [f"体检表（{args.tag or args.model_root.name}）：{where}", "",
            f"人数 {args.people}，种子 {args.seed}，就诊年龄 {args.age:g} 岁，背景："
            + (json.dumps(reported, ensure_ascii=False, sort_keys=True) if reported else "全按先验抽") + "。",
            f"解法 {args.solver}，Jacobian {args.jacobian}" + ("（--at-start 不往前走，没有用上）。" if args.at_start else "。"),
            ""]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if m.compiled is None:
        args.out.write_bytes("\n".join(head + ["模型有读核问题，没有算：", render(m.problems)]).encode("utf-8"))
        print(f"{len(m.problems)} 条读核问题，没有算 → {args.out}")
        return 1
    tally: dict = {}
    states = (states_at_start(m, args.age, reported, args.people, args.seed) if args.at_start
              else states_at_age(m, args.model_root, args.age, reported, args.people, args.seed, args.cache,
                                 args.solver, args.jacobian, tally))
    args.out.write_bytes(report(m, os_, states, head, tally).encode("utf-8"))
    print(f"{args.people} 人，{len(os_.items())} 项检查 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
