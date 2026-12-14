"""Plain-text reports on the treatment files for Gemini (写法约定 t5c §8, §10).

    python -m v8.report_treatment <model dir> --readcheck --out <file> [--tag t5c]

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
import sys
from collections import Counter
from pathlib import Path

from . import domain_warn
from .background_schema import Model, load
from .flux_schema import TREATMENT_DIR, Flux
from .problems import render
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


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_treatment")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--readcheck", action="store_true", help="the treatments read-check (no walking)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default=None)
    args = ap.parse_args(argv)
    m = load(args.model_root)
    tag = args.tag or args.model_root.name
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.readcheck:
        args.out.write_bytes(readcheck(m, tag).encode("utf-8"))
        print(f"{len(m.treatments.treatments)} 种治疗，问题 {len(m.problems)} 条（全部文件）→ {args.out}")
        return 0
    ap.error("this batch's walk report: see --treatment (next commit)")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
