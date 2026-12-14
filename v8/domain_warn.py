"""Static warnings: a curve with a stated domain fed, as written, a stored value that can be negative (约定 2.3, 1.1).

§2.3 states a domain for five curves: hill and inv_hill (x >= 0), ln
(x + offset > 0), inv_ratio_to_ref (denominator x + offset > 0) and power
(x >= 0; x > 0 for a negative exponent); the §4 built-ins log10 (x > 0) and
sqrt (x >= 0) of a derived ``expr`` are read the same way.  §1.1 says every read is the stored
value: ln C for ``log``, η for ``log_capacity``, X for ``signed`` and for a
``linear`` cell of an unconstrained category (§1.2).  Those stored values can be
negative for some people, and then the curve is outside its domain and the
walk stops (``guard``).

A warning is written when such a curve reads one of those cells *directly*:
a part's own transform reading the cell, or the curve of a weighted sum one of
whose parts reads the cell with no transform of its own (exp first, for
instance, makes it positive and is not warned).  This is a warning, not a
problem: whether a person's value actually goes negative depends on the
numbers.  Covered: flux kernels, gates, tau gates, add terms and their gates,
derived ``product`` items, curves called directly on a name inside a derived
``expr``, small-network inputs and output gates.  Not covered (the program
cannot tell from the writing alone): weighted sums with negative weights,
parts whose own transform can give a negative value, derived quantities and
outside inputs read as x.

    python -m v8.domain_warn <model dir> --out <file>
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from . import curves, expr
from .flux_compile import Loaded, load
from .flux_schema import Factor
from .names import Place
from .problems import Problem
from .schema import FREE, Schema
from .yaml_load import where_join

DOMAIN_CURVES = tuple(sorted(curves.DOMAIN_WORDS))
WORDS = {**{k: v + "（约定 2.3）" for k, v in curves.DOMAIN_WORDS.items()},
         **{k: v + "（约定 4）" for k, v in expr.MATH_DOMAIN_WORDS.items()}}


@dataclass(frozen=True)
class Hit:
    place: Place
    where: str
    curve: str
    cell: str
    scale: str
    category: str | None

    def problem(self) -> Problem:
        return Problem(self.place.file, self.place.line, self.where,
                       f"按写法看可能出定义域：{self.curve} 直接读 {self.cell} 的存储值（scale: {self.scale}，"
                       f"category: {self.category}），这个值可以取负；{WORDS[self.curve]}")


def can_be_negative(s: Schema, name: str) -> bool:
    """The stored value of this cell is not bounded below by 0 (§1.1, §1.2)."""
    cell = s.cells.get(name)
    if cell is None:
        return False
    return cell.scale in ("log", "log_capacity", "signed") or (cell.scale == "linear" and cell.domain == FREE)


def factor_hits(s: Schema, f, where: str, curve: str | None, many: str = "vars") -> list[Hit]:
    """Hits of one factor: each part's own transform, then the factor's curve on its weighted sum."""
    out = []
    for k, p in enumerate(f.parts):
        if p.kind != "cell" or not can_be_negative(s, p.name):
            continue
        cell = s.cells[p.name]
        if p.curve in DOMAIN_CURVES:
            here = where_join(where_join(where, many), k) if len(f.parts) > 1 else where
            out.append(Hit(f.place, here, p.curve, p.name, cell.scale, cell.category))
        elif p.curve is None and curve in DOMAIN_CURVES:
            out.append(Hit(f.place, where, curve, p.name, cell.scale, cell.category))
    return out


def flux_hits(s: Schema, loaded: Loaded) -> list[Hit]:
    out = []
    for x in list(loaded.fluxes.fluxes) + list(loaded.fluxes.later):
        w = x.place.where
        if x.kernel is not None:
            out += factor_hits(s, x.kernel, where_join(w, "kernel"), x.kernel.curve, "sources")
        out += [h for g in x.gates for h in factor_hits(s, g, g.place.where, g.curve)]
        out += [h for g in x.tau_gates for h in factor_hits(s, g, g.place.where, g.curve)]
        for a in x.add_terms:
            out += factor_hits(s, a, a.place.where, a.curve)
            out += [h for g in a.gates for h in factor_hits(s, g, g.place.where, g.curve)]
    return out


def algebra_hits(s: Schema, loaded: Loaded) -> list[Hit]:
    alg = loaded.algebra
    if alg is None:
        return []
    out = []
    for name in sorted(alg.derived.entries):
        d = alg.derived.entries[name]
        for k, f in enumerate(d.product):
            out += factor_hits(s, f, where_join(where_join(d.place.where, "product"), k), f.curve)
        if d.tape is not None:
            steps = d.tape.steps
            for step in steps:
                fn = step[1] if step[0] in ("curve", "math") else None
                if fn in WORDS and steps[step[2]][0] == "load":
                    read = steps[step[2]][1]
                    if can_be_negative(s, read):
                        cell = s.cells[read]
                        out.append(Hit(d.place, where_join(d.place.where, "expr"), step[1], read, cell.scale,
                                       cell.category))
    for b in alg.neural.blocks:
        for k, i in enumerate(b.inputs):
            out += factor_hits(s, i, where_join(where_join(b.place.where, "inputs"), k), i.curve)   # inputs: var / vars
        for o in b.outputs:
            out += [h for g in o.gates for h in factor_hits(s, g, g.place.where, g.curve)]
    return out


def hits(loaded: Loaded) -> list[Hit]:
    """Every hit once, sorted by file, line, where, curve and cell."""
    found = set(flux_hits(loaded.schema, loaded) + algebra_hits(loaded.schema, loaded))
    return sorted(found, key=lambda h: (h.place.file, h.place.line or 0, h.where, h.curve, h.cell))


def warnings(loaded: Loaded) -> list[Problem]:
    """Every hit as a warning line (file:line: where: what)."""
    return [h.problem() for h in hits(loaded)]


def report(loaded: Loaded, tag: str) -> str:
    found = hits(loaded)
    cells = sorted({h.cell for h in found})
    out = [f"按写法看可能出定义域（{tag}）", "",
           "这是告警，不是错：约定 2.3 给 hill / inv_hill / ln / inv_ratio_to_ref / power 写了定义域，式子里的 log10 / sqrt（约定 4）同理，"
           "下面每一处按文件的写法直接读了一格的存储值（约定 1.1：log 读 ln C，log_capacity 读 η，signed 和无约束类别的 "
           "linear 读原值），这个值对有的人会是负数；真负了，走到那一刻程序照约定在那里停下并报名。"
           "先 transform: exp 再进曲线的不在这里。", "",
           f"共 {len(found)} 处，涉及 {len(cells)} 格。每条一行：文件:行号: 位置: 哪种曲线、读的哪一格、那一格的 scale。", ""]
    out += [h.problem().text() for h in found] if found else ["没有。"]
    if found:
        out += ["", "按格数一数（一格被几处这样读）：", ""]
        out += [f"  {name}（{loaded.schema.cells[name].name_ja or ''}，scale: {loaded.schema.cells[name].scale}）: "
                f"{sum(h.cell == name for h in found)} 处" for name in cells]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.domain_warn")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default=None)
    args = ap.parse_args(argv)
    loaded = load(args.model_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(report(loaded, args.tag or args.model_root.name).encode("utf-8"))
    print(f"{args.out}: {len(warnings(loaded))} 处")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
