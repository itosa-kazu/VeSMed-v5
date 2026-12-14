"""Plain-text reports on the mechanism files for Gemini (写法约定 定稿 §10 items 1 and 4).

- 读核结果: every problem, one line each (file:line: where: what); the
  warnings "按写法看可能出定义域" apart (``domain_warn``, not problems); what is
  not checked here (the background sections, §6, are in ``report_check``'s
  read-check); how many derived quantities, blocks and fluxes were read.
- 漂移表: people drawn from the population start walk N days with no push;
  every cell and derived quantity at the start and after N days, in its own
  unit (log cells as e^u, log_capacity as e^eta), sorted by relative change.
- 推力曲线表: one person walks each probe (``probes``); every shown cell and
  derived quantity at the probe's times, grouped by the file that defines it.

    python -m v8.report_mechanism <model dir> --out <file> [--tag 第三趟]
        [--days N --people 8 --seed 0 --input NAME=VALUE ...] [--probes DIR]

Nothing in the model files is changed.  N, the number of people and the seed
are the caller's display choices, not medical numbers; all are printed.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from . import absent, domain_warn, integrate, rounding
from .flux_compile import Loaded, load
from .population import draw
from .probes import Probe, Walked, drift, read_probes, walk
from .problems import render
from .report_schema import kind_of
from .yaml_load import YMap

BACKGROUND_DIR = "background_mechanisms"     # 约定 0.1

KIND_PATTERNS = (
    (r"代数量成环", "代数量成环"), (r"式子读不了", "式子读不了"), (r"形状 \[n_out, n_in\]|每行要一样长|最后一层出来", "小网络的形状"),
    (r"激活名单", "小网络的激活"), (r"variables_written", "variables_written 对不上"), (r"约定 2\.4", "通路的物理边界"),
)


def kind(message: str) -> str:
    for pattern, label in KIND_PATTERNS:
        if re.search(pattern, message):
            return label
    return kind_of(message)


def is_background(file: str) -> bool:
    return f"/{BACKGROUND_DIR}/" in f"/{file}"


def counts(loaded: Loaded) -> list[str]:
    out = []
    alg = loaded.algebra
    if alg is not None:
        out.append(f"代数量 {len(alg.derived.entries)} 个读通（式子 {sum(d.tape is not None for d in alg.derived.entries.values())}、"
                    f"product {sum(d.tape is None for d in alg.derived.entries.values())}）")
        for b in alg.neural.blocks:
            kinds = Counter(o.as_ for o in b.outputs)
            shape = " → ".join([str(len(b.inputs))] + [str(layer.weights.shape[0]) for layer in b.layers])
            out.append(f"小网络 {b.block_id}（{b.place.text()}）：宽 {shape}，激活 "
                       f"{' / '.join(layer.activation + ('+residual' if layer.residual else '') for layer in b.layers)}；"
                       f"输出 " + "、".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    fs = loaded.fluxes
    out.append(f"通路读通 {len(fs.fluxes) + len(fs.later)} 条（其中读代数量的 {len(fs.later)} 条）")
    return out


def check_report(loaded: Loaded, tag: str) -> str:
    """Problems outside the background files, one per line; the background files listed as not checked."""
    mine = [p for p in loaded.problems if not is_background(p.file)]
    skipped = [p for p in loaded.problems if is_background(p.file)]
    out = [f"读核结果（机制，{tag}）", "",
           f"读了 {len(loaded.tree.docs)} 个 YAML 文件；问题 {len(mine)} 条。每条一行：文件:行号: 位置: 哪里不对。", ""]
    out.append(render(mine).rstrip("\n") if mine else "没有问题。")
    warned = [p for p in domain_warn.warnings(loaded) if not is_background(p.file)]
    out += ["", f"告警：按写法看可能出定义域（{len(warned)} 处；不算错：约定 2.3 写了定义域的曲线直接读了可以取负的存储值，"
                "真负了走到那一刻按名停）：", ""]
    out.append(render(warned).rstrip("\n") if warned else "没有。")
    out += ["", "这一批没核："]
    for display in sorted(loaded.tree.docs):
        doc = loaded.tree.docs[display]
        if is_background(display) and isinstance(doc, YMap):
            out.append(f"  {display}: {', '.join(str(k) for k in doc)}（背景，约定 6，见背景读核 report_check）")
    if skipped:
        out.append(f"  （背景文件里的 {len(skipped)} 条在背景读核里列）")
    out += [f"  {line}" for line in loaded.not_checked
            if not is_background(line.split(":")[0]) and "/probes/" not in f"/{line.split(':')[0]}"]
    out += ["", "读通的数目："] + [f"  {line}" for line in counts(loaded)]
    if mine:
        out += ["", "问题按开头的字粗分的条数（只为一眼看出哪类多）："]
        out += [f"  {k}: {n}" for k, n in sorted(Counter(kind(p.message) for p in mine).items(),
                                                key=lambda kv: (-kv[1], kv[0]))]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------- the tables ---

def fmt(v: float) -> str:
    return f"{v:.6g}"


def rows_meta(loaded: Loaded) -> list[tuple[str, str, str, str, str]]:
    """(name, 日本語, unit, scale or "代数量", defining file) of every cell, then every derived quantity."""
    c, s = loaded.compiled, loaded.schema
    out = [(n, s.cells[n].name_ja or "", s.cells[n].unit or "", s.cells[n].scale, s.cells[n].place.file)
           for n in c.cells]
    alg = loaded.algebra
    for k, name in enumerate(c.derived):
        d = alg.derived.entries.get(name) if alg else None
        if d is None:
            d = next(o for b in alg.neural.blocks for o in b.outputs if o.as_ == "derived" and o.var == name)
        out.append((name, d.name_ja or "", d.unit or "", "代数量", c.algebra.places[k].file))
    return out


def physical_rows(loaded: Loaded, w: Walked) -> np.ndarray:
    """(times, cells + derived) in each one's own unit: e^u for log and log_capacity cells; nan where absent."""
    c = loaded.compiled
    y = np.where(np.isin(c.scale, (1, 2))[None, :], np.exp(w.y), w.y)
    return np.hstack([np.where(w.present, y, np.nan), w.derived])


def cell_text(v: float) -> str:
    return "不在" if np.isnan(v) else fmt(v)


def drift_report(loaded: Loaded, walks: list[tuple[str, Walked]], days: float, inputs: dict, seed: int, tag: str) -> str:
    meta = rows_meta(loaded)
    out = [f"漂移表（{tag}）", "",
           f"每人不加任何推力走 N = {days:g} 天（{days * 24:g} 小时）；人从人群起点抽（种子 {seed}，{len(walks)} 人）。",
           "值在各自单位上：log 格印 e^u，log_capacity 格印 e^η；代数量照式子算。相对变化 = |变化| / max(|起点|, |N 天后|)，"
           "只用来排序，程序不判漂不漂。",
           "外给输入：" + ("、".join(f"{k} = {v}" for k, v in sorted(inputs.items())) or "无"), ""]
    for label, w in walks:
        out.append(f"## {label}")
        if w.stopped:
            out += ["走到半路停了：", render(w.stopped).rstrip("\n"), ""]
        vals = physical_rows(loaded, w)
        if len(vals) < 2:
            out.append("")
            continue
        start, end = vals[0], vals[-1]
        with np.errstate(all="ignore"):
            change = end - start
            scale = np.maximum(np.abs(start), np.abs(end))
            rel = np.where(scale > 0, np.abs(change) / scale, 0.0)
        order = sorted(range(len(meta)), key=lambda i: (-np.nan_to_num(rel[i], nan=np.inf), meta[i][0]))
        out.append("名字 | 日本語 | 单位 | 尺度 | 起点 | N 天后 | 变化 | 相对变化")
        out.append("--- | --- | --- | --- | --- | --- | --- | ---")
        for i in order:
            name, ja, unit, scale_name, _ = meta[i]
            out.append(f"{name} | {ja} | {unit} | {scale_name} | {cell_text(start[i])} | {cell_text(end[i])} | "
                       f"{cell_text(change[i])} | {cell_text(rel[i])}")
        out.append("")
    tally: dict = {}
    for _, w in walks:
        rounding.merge(tally, w.snapped)
    return "\n".join(out + rounding.lines(tally, labels(loaded))) + "\n"


def labels(loaded: Loaded) -> dict[str, str]:
    """Cell name -> its 日本語 name, for the rounding section."""
    return {n: loaded.schema.cells[n].name_ja or "" for n in loaded.compiled.cells}


def probe_report(loaded: Loaded, probe: Probe, w: Walked, label: str, inputs: dict) -> str:
    meta = rows_meta(loaded)
    p = probe.push
    out = [f"## {probe.probe_id}" + (f"　{probe.name_ja}" if probe.name_ja else "") + (f" / {probe.name_en}" if probe.name_en else ""),
           f"（{probe.place.text()}）人：{label}；推力：op {p.op}，{p.var} {fmt(p.value)}，在 {fmt(p.at_h)} h"
           + (f"，到 {fmt(p.stop_h)} h 回到起点值" if p.stop_h is not None else "") + f"；走 {fmt(probe.duration_h)} h。",
           "外给输入：" + ("、".join(f"{k} = {v}" for k, v in sorted(inputs.items())) or "无")]
    if w.stopped:
        out += ["走到半路停了：", render(w.stopped).rstrip("\n")]
    vals = physical_rows(loaded, w)
    wanted = set(probe.show)
    pick = [i for i, m in enumerate(meta) if not wanted or m[0] in wanted]
    groups: dict[str, list[int]] = {}
    for i in pick:
        groups.setdefault(meta[i][4], []).append(i)
    head = "名字 | 日本語 | 单位 | " + " | ".join(f"{fmt(t)} h" for t in w.t)
    for file in sorted(groups):
        out += ["", f"### {file}", head, " | ".join("---" for _ in range(3 + len(w.t)))]
        for i in groups[file]:
            name, ja, unit, *_ = meta[i]
            out.append(f"{name} | {ja} | {unit} | " + " | ".join(cell_text(vals[k, i]) for k in range(len(w.t))))
    return "\n".join(out + ["", *rounding.lines(w.snapped, labels(loaded))]) + "\n"


def person_starts(loaded: Loaded, people: int, seed: int):
    """(label, y0, present0, problems) of each person drawn from the population start."""
    c = loaded.compiled
    drawn = draw(loaded.schema, people, seed)
    out = []
    for k in range(people):
        values = {name: float(drawn.stored[k, j]) for j, name in enumerate(drawn.cells)}
        y0, present0, problems = absent.initial_state(c, values)
        out.append((f"第 {k + 1} 人（种子 {seed}）", y0, present0, problems))
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_mechanism")
    ap.add_argument("model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--days", type=float, default=None, help="漂移表走几天（不给就不出漂移表）")
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--input", action="append", default=[], help="NAME=VALUE，通路读的外给输入")
    ap.add_argument("--probes", default=None, help="probes 目录（不给就看 <model>/probes）")
    ap.add_argument("--solver", choices=("gmres", "lu"), default=integrate.SOLVER)
    ap.add_argument("--jacobian", choices=("analytic", "difference"), default=integrate.JACOBIAN)
    args = ap.parse_args(argv)
    how = {"solver": args.solver, "jacobian": args.jacobian}
    loaded = load(Path(args.model))
    tag = args.tag or Path(args.model).name
    parts = [check_report(loaded, tag)]
    inputs = {k: float(v) for k, v in (item.split("=", 1) for item in args.input)}
    probes_dir = Path(args.probes) if args.probes else Path(args.model) / "probes"
    if loaded.compiled is None and (args.days is not None or probes_dir.is_dir()):
        parts.append("有问题，没编译，漂移表和推力曲线表都没出。\n")
    elif loaded.compiled is not None:
        starts = person_starts(loaded, args.people, args.seed)
        if args.days is not None:
            walks = [(label, drift(loaded.compiled, y0, p0, inputs, args.days, **how)) for label, y0, p0, _ in starts]
            parts.append(drift_report(loaded, walks, args.days, inputs, args.seed, tag))
        if probes_dir.is_dir():
            probes, problems = read_probes(probes_dir, loaded.compiled)
            parts.append(f"推力曲线表（{tag}）\n\n" + (render(problems) if problems else ""))
            label, y0, p0, _ = starts[0]
            for probe in probes:
                parts.append(probe_report(loaded, probe, walk(loaded.compiled, y0, p0, inputs, probe, **how), label,
                                          inputs))
    Path(args.out).write_bytes("\n".join(parts).encode("utf-8"))
    print(f"{args.out}: {sum(not is_background(p.file) for p in loaded.problems)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
