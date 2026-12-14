"""「无病漂移」: every person of a scenario's groups who reached presentation walks on with no disease and no
treatment; per horizon, the cells that moved, sorted by (change ÷ the cell's integration tolerance).

    python -m v8.report_drift <model dir> --scenarios <file.json> --out <file.txt> [--log <file.log>]
        [--days 7,30] [--people 8] [--seed 0] [--cache <dir>] [--despite-problems] [--solver gmres|lu]
        [--jacobian analytic|difference]

Same scenarios file, groups and cache as ``report_background`` (the walk to presentation is the same group,
read from the cache when ``--cache`` names the same directory).  From presentation on, the inputs are the ones
at that moment (写法约定 §6.2 / §7.2: every bg.* holds its t0 value, bg.age_years keeps going; input.* is 0.0,
no treatment): ``treatment.after_presentation`` with an empty plan.  The tolerance is the group's
(``ensemble.tolerances`` atol + ``integrate.RTOL`` × |value at presentation|), in stored units.  A cell "moved"
when some person's change is larger than that tolerance (the treatment report's measure); the days are display
choices.  The run numbers go to the ``--log`` file.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from . import background, integrate, rounding, treatment
from .report_background import (blocks, common_args, fmt, label, open_model, physical, rounding_section, signed,
                                stored_median, walk_groups, write)
from .report_schema import table

TITLE = "# 无病漂移：走到就诊的人不加病、不加治疗往后走，哪些格动了"
HEAD = ("每组两团人（带这组背景 / 同龄不带的对照，和「背景的人」那份是同一团）。走到就诊年龄的每个人从就诊那一刻的状态出发，"
        "不加病、不加治疗往后走；输入取就诊那一刻的值（bg.* 停在就诊值，bg.age_years 照走，input.* 是 0），"
        "积分容差用这一团走到就诊时用的。\n\n"
        "「动了」：有人在这个时刻的值和自己就诊时的值差得超过这一格的积分容差（atol + rtol × |就诊时的值|，存储空间里比，"
        "log 格比 u = ln 值）；和治疗曲线那份是同一个量法。「差/容差·最大」是所有人里最大的那个倍数（带号），"
        "「差/容差·中位数」是各人倍数的中位数；按格名的前缀分块，块里按「最大」的绝对值从大到小排。值是格自己的单位"
        "（log 格印 e^u），中位数和范围算的是往后走完的人。只差几倍容差的多半是积分误差。\n\n"
        "就诊时 absent、往后被激活的格记「新出现」，就诊时有、往后成了 absent 的记「消失」，都按 ∞ 排在块首。"
        "往后走停下的人按原话列在表后。")


def drift_person(m, c, sc: dict, side: str, g, k: int, hours: tuple[float, ...], args):
    """(Result, problems) for person k of group g walking on from presentation."""
    items, found = background.draw(m.background, g.ref_age, g.age_years, sc[side], g.seed, k)
    sch, more = background.schedule(m.background, items, g.ref_age, g.age_years)
    if found or more:
        return None, found + more
    inputs = treatment.after_presentation(c, sch, treatment.Plan(), 0.0)
    present = g.present[k].copy()
    y0 = np.where(present, g.end[k], 0.0)
    r = integrate.run(c, y0, present, 0.0, max(hours), inputs0=inputs, t_out=hours, rtol=integrate.RTOL,
                      atol=g.atol, solver=args.solver, jacobian=args.jacobian)
    return r, list(r.stopped)


def moved_table(m, c, g, ks: list[int], rows_at: dict[int, np.ndarray]) -> list[str]:
    """The cells that moved over this horizon, by prefix; (ratio max, ratio median) per cell."""
    cells = m.loaded.schema.cells
    start = np.array([g.end[k] for k in ks])
    end = np.array([rows_at[k] for k in ks])
    with np.errstate(all="ignore"):
        r = (end - start) / (g.atol + integrate.RTOL * np.abs(start))
    appear = np.isnan(start) & ~np.isnan(end)
    gone = ~np.isnan(start) & np.isnan(end)
    r = np.where(appear | gone, np.nan, r)
    out_rows: dict[int, tuple[float, float, str]] = {}
    for i in range(c.n):
        col = r[:, i]
        fin = col[np.isfinite(col)]
        if appear[:, i].any() or gone[:, i].any():
            what = "新出现" if appear[:, i].any() else "消失"
            if appear[:, i].any() and gone[:, i].any():
                what = "新出现 / 消失"
            out_rows[i] = (math.inf, math.nan, f"{what}（{int((appear | gone)[:, i].sum())} 人）")
        elif len(fin) and (np.abs(fin) > 1.0).any():
            j = int(np.argmax(np.abs(fin)))
            out_rows[i] = (float(fin[j]), float(np.median(fin)), "")
    if not out_rows:
        return ["没有格动了。", ""]
    a_med, b_med = stored_median(start), stored_median(end)
    out = [f"动了的格：{len(out_rows)} 个（共 {c.n} 格）。", ""]
    for prefix, idx in blocks(c.cells).items():
        idx = [i for i in idx if i in out_rows]
        if not idx:
            continue
        rows = []
        for i in sorted(idx, key=lambda i: (-abs(out_rows[i][0]), c.cells[i])):
            cell, sc = cells[c.cells[i]], int(c.scale[i])
            col = physical(sc, end[:, i])
            col = col[np.isfinite(col)]
            rng = f"{fmt(col.min())} – {fmt(col.max())}" if len(col) else "—"
            big, med, note = out_rows[i]
            rows.append([c.cells[i], label(cell), cell.unit or "",
                         fmt(float(physical(sc, np.array([a_med[i]]))[0])), fmt(float(physical(sc, np.array([b_med[i]]))[0])),
                         rng, note or signed(big), "—" if note else signed(med)])
        out += [f"### {prefix}", ""] + table(["id", "日本語 / English", "单位", "就诊时：中位数", "往后：中位数", "往后：范围",
                                              "差/容差·最大", "差/容差·中位数"], rows) + [""]
    return out


def scenario_section(m, root: Path, sc: dict, args, days: tuple[float, ...], tallies: list, log: list[str]) -> list[str]:
    c = m.compiled
    groups, why = walk_groups(m, root, sc, args, log)
    if not groups:
        return [f"## {sc['title']}", ""] + why + [""]
    hours = tuple(d * 24.0 for d in days)
    out = [f"## {sc['title']}", "", f"出处：{sc.get('source', '—')}；就诊年龄 {sc['age_years']} 岁；每团 {args.people} 人，"
           f"随机种子 {args.seed}；解法 {args.solver}，Jacobian {args.jacobian}，rtol {integrate.RTOL:g}。", ""]
    for side, name in (("with", "带"), ("without", "对照")):
        g = groups[side]
        clock = time.perf_counter()
        results, stopped, tally = {}, {}, {}
        for k in range(g.n):
            if k in g.stopped:
                continue
            r, found = drift_person(m, c, sc, side, g, k, hours, args)
            if r is not None:
                rounding.merge(tally, r.snapped)
            if found:
                stopped[k] = found
            else:
                results[k] = r
        tallies.append((f"{sc['title']} / {name} / 往后 {max(days):g} 天", tally))
        log.append(f"{sc['title']} / {side} / 往后 {max(days):g} 天：{time.perf_counter() - clock:.1f} 秒，"
                   f"走完 {len(results)} 人，停下 {len(stopped)} 人；积分步 "
                   f"{sum(r.stats.get('steps', 0) for r in results.values())}、拒步 "
                   f"{sum(r.stats.get('rejected', 0) for r in results.values())}")
        print(log[-1], flush=True)
        who = json.dumps(sc[side], ensure_ascii=False, sort_keys=True)
        out += [f"### {name}（报告的 {who}）", "",
                f"走到就诊：{g.n} 人里 {int(g.ok.sum())} 人走完；从就诊往后走：{int(g.ok.sum())} 人里 {len(results)} 人走完。", ""]
        ks = sorted(results)
        for j, (d, h) in enumerate(zip(days, hours)):
            out += [f"#### {name}：往后 {d:g} 天（{h:g} h）", ""]
            if not ks:
                out += ["没有人走完，表不印。", ""]
                continue
            rows_at = {k: np.where(results[k].present[j], results[k].y[j], np.nan) for k in ks}
            out += moved_table(m, c, g, ks, rows_at)
        if stopped:
            out += [f"{name}那团往后走停下的人（原话）：", ""]
            for k in sorted(stopped):
                out += [f"- 第 {k} 个人："] + [f"    {p.text()}" for p in stopped[k]]
            out.append("")
        if g.stopped:
            out += [f"{name}那团走不到就诊的人（原话）：", ""]
            for k in sorted(g.stopped):
                out += [f"- 第 {k} 个人："] + [f"    {line}" for line in g.stopped[k]]
            out.append("")
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_drift")
    common_args(ap)
    ap.add_argument("--days", default="7,30", help="comma-separated horizons in days")
    args = ap.parse_args(argv)
    days = tuple(sorted(float(x) for x in args.days.split(",")))
    log_path = args.log or args.out.with_suffix(".log")
    m, head = open_model(args, [TITLE, "", HEAD, ""])
    if m is None:
        write(args.out, head)
        print(f"模型有问题，没有走 → {args.out}")
        return 1
    scenarios = json.loads(args.scenarios.read_text(encoding="utf-8"))
    body: list[str] = []
    tallies: list = []
    log: list[str] = [f"model: {args.model_root}", f"scenarios: {args.scenarios}", f"days: {days}"]
    for sc in scenarios:
        body += scenario_section(m, args.model_root, sc, args, days, tallies, log)
        write(args.out, head + body + rounding_section(m, tallies, "## 舍入贴边（往后走）"))
        write(log_path, log)
    print(f"{len(scenarios)} 组背景 → {args.out}（运行数 → {log_path}）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
