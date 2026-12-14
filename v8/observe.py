"""Observations (写法约定 t5c §9): every item of ``observations/`` read into an object, checked, predicted and
scored.

Reading (§9, field names as the convention writes them):
- every item: ``observation_id``, ``name_ja``, ``name_en``, ``kind`` (continuous / binary / ordinal) and an
  optional ``delay_h`` (default 0.0, ≥ 0: a negative one stops, §9 rule 5);
- continuous: ``reads`` (a cell or a derived quantity, read 1:1) or ``expr`` (a §4 formula), exactly one;
  ``unit``; optional ``alt_units`` ({unit: {scale, offset}}: value in the main unit = value * scale + offset,
  scale required and > 0, offset optional with 0.0, §9 rule 1); ``noise`` {family student_t / normal, df (student_t),
  on linear / log, scale, scale_rel (optional, on: linear only)}; optional ``detection_limit`` {lower, upper}
  (each optional), ``resolution``;
- binary: ``probability`` {link: logistic, p_min (0.0), p_max (1.0), intercept, terms};
- ordinal: ``levels``, ``latent_score`` {intercept, terms} (the binary terms' syntax), ``cutpoints`` (strictly
  increasing, one fewer than the levels).
A term reads ``var`` or ``vars`` (§2.2), runs a §2.3 curve (written ``kernel`` or ``transform``: the §9 example
writes both, one per example) with its parameters beside it, has a ``weight`` and optional multiplying ``gates``.

    python -m v8.observe <model dir> --out <file> [--tag t5c]       # the read check of observations/
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import domain_warn, expr
from .flux_schema import Factor, FluxSchema, Part, Reader, later_dir_of
from .names import Place, closest
from .problems import Problem, render
from .schema import Fields, Schema, describe
from .yaml_load import Tree, YMap, YSeq, where_join

KINDS = ("continuous", "binary", "ordinal")
COMMON = ("observation_id", "name_ja", "name_en", "kind", "delay_h")
FIELDS = {"continuous": COMMON + ("reads", "expr", "unit", "alt_units", "noise", "detection_limit", "resolution"),
          "binary": COMMON + ("probability",),
          "ordinal": COMMON + ("levels", "latent_score", "cutpoints")}
REQUIRED = {"continuous": ("unit", "noise"), "binary": ("probability",),
            "ordinal": ("levels", "latent_score", "cutpoints")}
NOISE_FIELDS = ("family", "df", "on", "scale", "scale_rel")
FAMILIES = ("student_t", "normal")
NOISE_ON = ("linear", "log")
LIMIT_FIELDS = ("lower", "upper")
ALT_FIELDS = ("scale", "offset")
PROB_FIELDS = ("link", "p_min", "p_max", "intercept", "terms")
LINKS = ("logistic",)
LATENT_FIELDS = ("intercept", "terms")
TERM_FIELDS = ("var", "vars", "kernel", "transform", "weight", "gates")
DIR = "observations"


# ---------------------------------------------------------------- objects ---

@dataclass(frozen=True)
class Noise:
    family: str                 # student_t / normal
    df: float | None            # student_t only
    on: str                     # linear / log
    scale: float
    scale_rel: float | None     # on: linear only


@dataclass(frozen=True)
class Term:
    parts: tuple[Part, ...]
    curve: str
    params: tuple[float, ...]
    weight: float
    gates: tuple[Factor, ...]
    place: Place


@dataclass(frozen=True)
class Observation:
    id: str
    name_ja: str
    name_en: str
    kind: str
    place: Place
    delay_h: float = 0.0
    # continuous
    unit: str | None = None
    reads: str | None = None
    tape: expr.Tape | None = None
    noise: Noise | None = None
    lower: float | None = None
    upper: float | None = None
    resolution: float | None = None
    alt_units: tuple[tuple[str, float, float], ...] = ()     # (unit, scale, offset)
    # binary / ordinal
    p_min: float = 0.0
    p_max: float = 1.0
    intercept: float = 0.0
    terms: tuple[Term, ...] = ()
    levels: tuple[str, ...] = ()
    cutpoints: tuple[float, ...] = ()

    def names(self) -> tuple[str, ...]:
        """Every name this observation reads, sorted."""
        out = set()
        if self.reads is not None:
            out.add(self.reads)
        if self.tape is not None:
            out |= set(self.tape.names)
        for t in self.terms:
            out |= {p.name for p in t.parts}
            out |= {p.name for g in t.gates for p in g.parts}
        return tuple(sorted(out))


@dataclass
class ObservationSchema:
    entries: dict[str, Observation] = field(default_factory=dict)   # by observation_id
    order: list[str] = field(default_factory=list)                   # file, then position
    files: list[str] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    def items(self) -> list[Observation]:
        return [self.entries[k] for k in self.order]


# ---------------------------------------------------------------- reading ---

class _Read:
    def __init__(self, s: Schema, fs: FluxSchema, file: str, problems: list[Problem]):
        self.r = Reader(s, FluxSchema(inputs=fs.inputs, derived=fs.derived, problems=problems), file)
        self.problems, self.file = problems, file

    def report(self, line: int | None, where: str, message: str) -> None:
        self.problems.append(Problem(self.file, line, where, message))

    def mapping(self, m: YMap, key: str, where: str) -> YMap | None:
        v = m[key]
        if isinstance(v, YMap):
            return v
        self.report(m.key_lines[key], where_join(where, key), f"要写成映射，读到的是{describe(v)}")
        return None

    def finite(self, m: YMap, key: str, where: str, default: float | None) -> float | None:
        return self.r.number(m, key, where, default)

    # ------------------------------------------------------------ pieces ---
    def noise(self, m: YMap, where: str) -> Noise | None:
        w = where_join(where, "noise")
        n = self.mapping(m, "noise", where)
        if n is None:
            return None
        self.r.unknown_fields(n, w, NOISE_FIELDS)
        before = len(self.problems)
        for key in ("family", "on", "scale"):
            if key not in n:
                self.report(n.line, w, f"缺 {key}（约定 9 没给默认值）")
        family = self.r.choice(n, "family", w, FAMILIES, "") if "family" in n else None
        on = self.r.choice(n, "on", w, NOISE_ON, "") if "on" in n else None
        scale = self.finite(n, "scale", w, 0.0) if "scale" in n else None
        if scale is not None and not scale > 0:
            self.report(n.key_lines["scale"], where_join(w, "scale"), f"噪声的 scale 要 > 0，读到的是 {scale!r}")
        df = None
        if family == "student_t":
            if "df" not in n:
                self.report(n.line, w, "student_t 要写 df（约定 9）")
            else:
                df = self.finite(n, "df", w, None)
                if df is not None and not df > 0:
                    self.report(n.key_lines["df"], where_join(w, "df"), f"df 要 > 0，读到的是 {df!r}")
        elif family == "normal" and "df" in n:
            self.report(n.key_lines["df"], where_join(w, "df"), "df 只在 family: student_t 时写（约定 9）")
        rel = None
        if "scale_rel" in n:
            if on == "log":
                self.report(n.key_lines["scale_rel"], where_join(w, "scale_rel"),
                            "scale_rel 只在 on: linear 时写（约定 9）")
            rel = self.finite(n, "scale_rel", w, None)
            if rel is not None and not rel >= 0:
                self.report(n.key_lines["scale_rel"], where_join(w, "scale_rel"), f"scale_rel 要 ≥ 0，读到的是 {rel!r}")
        if len(self.problems) > before or family is None or on is None or scale is None:
            return None
        return Noise(family, df, on, scale, rel)

    def limits(self, m: YMap, where: str) -> tuple[float | None, float | None, bool]:
        w = where_join(where, "detection_limit")
        d = self.mapping(m, "detection_limit", where)
        if d is None:
            return None, None, False
        self.r.unknown_fields(d, w, LIMIT_FIELDS)
        before = len(self.problems)
        lo = self.finite(d, "lower", w, None) if "lower" in d else None
        hi = self.finite(d, "upper", w, None) if "upper" in d else None
        if lo is not None and hi is not None and not lo < hi:
            self.report(d.line, w, f"lower 要小于 upper，读到的是 {lo!r} 和 {hi!r}")
        return lo, hi, len(self.problems) == before

    def alt_units(self, m: YMap, where: str) -> tuple[tuple[str, float, float], ...] | None:
        w = where_join(where, "alt_units")
        a = self.mapping(m, "alt_units", where)
        if a is None:
            return None
        out, ok = [], True
        for unit in a:
            v, here = a[unit], where_join(w, str(unit))
            if not isinstance(v, YMap):
                self.report(a.key_lines[unit], here, f"要写成 {{scale: 数, offset: 数}}，读到的是{describe(v)}")
                ok = False
                continue
            before = len(self.problems)
            self.r.unknown_fields(v, here, ALT_FIELDS)
            scale = self.finite(v, "scale", here, None)
            offset = self.finite(v, "offset", here, 0.0)   # §9 rule 1: offset optional, 0.0 when left out
            if scale is not None and not scale > 0:
                self.report(v.key_lines["scale"], where_join(here, "scale"), f"换算的 scale 要 > 0，读到的是 {scale!r}"
                            "（约定 9 细则 1：写 <= 0 直接报错，防止 <x / >x 删失方向翻转）")
            if len(self.problems) > before or scale is None or offset is None:
                ok = False
                continue
            out.append((str(unit), scale, offset))
        return tuple(out) if ok else None

    def term(self, item: Any, where: str) -> Term | None:
        if not isinstance(item, YMap):
            self.report(None, where, f"每一项要写成映射，读到的是{describe(item)}")
            return None
        before = len(self.problems)
        if "kernel" in item and "transform" in item:
            self.report(item.key_lines["transform"], where, "kernel 和 transform 只能写一个")
            return None
        key = "transform" if "transform" in item else "kernel"
        self.r.unknown_fields(item, where, TERM_FIELDS, key)
        parts = self.r.parts(item, "var", "vars", where, required=True)
        if key not in item:
            self.report(item.line, where, "缺 kernel（或 transform）")
            curve, params = None, ()
        else:
            curve, params = self.r.curve(item, key, where, required=True)
        weight = self.finite(item, "weight", where, None)
        gates = self.r.gates(item, where) if "gates" in item else ()
        if len(self.problems) > before or parts is None or curve is None or weight is None:
            return None
        return Term(parts, curve, params, weight, gates, Place(self.file, item.line, where))

    def terms(self, m: YMap, where: str) -> tuple[Term, ...] | None:
        w = where_join(where, "terms")
        if "terms" not in m:
            self.report(m.line, where, "缺 terms")
            return None
        seq = m["terms"]
        if not isinstance(seq, YSeq):
            self.report(m.key_lines["terms"], w, f"要写成列表，读到的是{describe(seq)}")
            return None
        got = [self.term(item, where_join(w, i)) for i, item in enumerate(seq)]
        return None if any(t is None for t in got) else tuple(got)

    # ------------------------------------------------------------- kinds ---
    def continuous(self, m: YMap, where: str, base: dict) -> Observation | None:
        before = len(self.problems)
        reads, tape = None, None
        if ("reads" in m) == ("expr" in m):
            self.report(m.line, where, "reads 和 expr 要写且只写一个（约定 9）")
        elif "reads" in m:
            got = self.r.read_name(m["reads"], m.key_lines["reads"], where_join(where, "reads"))
            reads = None if got is None else got[0]
        else:
            tape = self.formula(m, where)
        unit = Fields(self.problems, self.file, m, where).text("unit")
        noise = self.noise(m, where) if "noise" in m else None
        lo, hi, ok = self.limits(m, where) if "detection_limit" in m else (None, None, True)
        res = self.finite(m, "resolution", where, None) if "resolution" in m else None
        if res is not None and not res > 0:
            self.report(m.key_lines["resolution"], where_join(where, "resolution"), f"resolution 要 > 0，读到的是 {res!r}")
        alt = self.alt_units(m, where) if "alt_units" in m else ()
        if noise is not None and noise.on == "log":
            for key, v in (("lower", lo), ("upper", hi)):
                if v is not None and not v > 0:
                    self.report(m.key_lines["detection_limit"], where_join(where_join(where, "detection_limit"), key),
                                f"on: log 的检查读数恒 > 0，检测限 {key} = {v!r} 不 > 0：删失概率恒为 "
                                + ("0" if key == "lower" else "1"))
        if len(self.problems) > before or (reads is None and tape is None) or noise is None or not ok or alt is None:
            return None
        return Observation(**base, unit=unit, reads=reads, tape=tape, noise=noise, lower=lo, upper=hi,
                           resolution=res, alt_units=alt)

    def formula(self, m: YMap, where: str) -> expr.Tape | None:
        text, here, line = m["expr"], where_join(where, "expr"), m.key_lines["expr"]
        if not isinstance(text, str):
            self.report(line, here, f"要写成文字的式子，读到的是{describe(text)}")
            return None
        try:
            tape = expr.parse(text)
        except expr.ExprError as exc:
            self.report(line, here, f"式子读不了：{exc.message}")
            return None
        ok = all(self.r.read_name(name, line, here) is not None for name in tape.names)
        return tape if ok else None

    def binary(self, m: YMap, where: str, base: dict) -> Observation | None:
        w = where_join(where, "probability")
        p = self.mapping(m, "probability", where)
        if p is None:
            return None
        before = len(self.problems)
        self.r.unknown_fields(p, w, PROB_FIELDS)
        if "link" not in p:
            self.report(p.line, w, "缺 link")
        else:
            self.r.choice(p, "link", w, LINKS, "")
        p_min = self.finite(p, "p_min", w, 0.0)
        p_max = self.finite(p, "p_max", w, 1.0)
        if p_min is not None and p_max is not None and not 0.0 <= p_min <= p_max <= 1.0:
            self.report(p.line, w, f"要 0 ≤ p_min ≤ p_max ≤ 1，读到的是 p_min = {p_min!r}、p_max = {p_max!r}")
        intercept = self.finite(p, "intercept", w, None)
        terms = self.terms(p, w)
        if len(self.problems) > before or terms is None:
            return None
        return Observation(**base, p_min=p_min, p_max=p_max, intercept=intercept, terms=terms)

    def ordinal(self, m: YMap, where: str, base: dict) -> Observation | None:
        before = len(self.problems)
        levels, cuts = m["levels"], m["cutpoints"]
        if not (isinstance(levels, YSeq) and len(levels) >= 2 and all(isinstance(x, str) and x for x in levels)):
            self.report(m.key_lines["levels"], where_join(where, "levels"),
                        f"要写成至少两个文字的列表，读到的是{describe(levels)}")
            levels = None
        elif len(set(levels)) != len(levels):
            self.report(m.key_lines["levels"], where_join(where, "levels"), "等级的名字有重复")
        if not (isinstance(cuts, YSeq) and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                              and math.isfinite(x) for x in cuts)):
            self.report(m.key_lines["cutpoints"], where_join(where, "cutpoints"),
                        f"要写成有限数的列表，读到的是{describe(cuts)}")
            cuts = None
        else:
            for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
                if not b > a:
                    self.report(m.key_lines["cutpoints"], where_join(where, "cutpoints"),
                                f"检查 {base['id']} 的 cutpoints 要严格递增（约定 9 细则 3），"
                                f"第 {i} 个 {float(a)!r} 之后的第 {i + 1} 个是 {float(b)!r}")
            if levels is not None and len(cuts) != len(levels) - 1:
                self.report(m.key_lines["cutpoints"], where_join(where, "cutpoints"),
                            f"cutpoints 的个数要 = levels 的个数 − 1 = {len(levels) - 1}，写了 {len(cuts)} 个（约定 9）")
        w = where_join(where, "latent_score")
        ls = self.mapping(m, "latent_score", where)
        terms, intercept = None, None
        if ls is not None:
            self.r.unknown_fields(ls, w, LATENT_FIELDS)
            intercept = self.finite(ls, "intercept", w, None)
            terms = self.terms(ls, w)
        if len(self.problems) > before or terms is None or levels is None or cuts is None:
            return None
        return Observation(**base, intercept=intercept, terms=terms, levels=tuple(levels),
                           cutpoints=tuple(float(c) for c in cuts))

    def item(self, os_: ObservationSchema, m: Any, where: str, line: int) -> None:
        if not isinstance(m, YMap):
            self.report(line, where, f"每项检查要写成映射，读到的是{describe(m)}")
            return
        f = Fields(self.problems, self.file, m, where)
        kind = m.get("kind")
        if "kind" not in m:
            f.report(None, "缺 kind")
        elif kind not in KINDS:
            hint = closest(kind, list(KINDS)) if isinstance(kind, str) else None
            f.report("kind", f"要写 {' / '.join(KINDS)} 之一，读到的是{describe(kind)}" + (f"（最像：{hint}）" if hint else ""))
            kind = None
        known = FIELDS[kind] if kind else tuple(sorted(set().union(*FIELDS.values())))
        before = len(self.problems)
        f.unknown(known)
        f.missing(("observation_id", "name_ja", "name_en") + (REQUIRED[kind] if kind else ()))
        oid, ja, en = f.text("observation_id"), f.text("name_ja"), f.text("name_en")
        delay = self.finite(m, "delay_h", where, 0.0)
        if delay is not None and not delay >= 0:
            f.report("delay_h", f"检查 {oid} 的 delay_h 要 ≥ 0，读到的是 {delay!r}（约定 9 细则 5）")
        if kind is None or len(self.problems) > before or None in (oid, ja, en, delay):
            return
        if oid in os_.entries:
            first = os_.entries[oid].place
            f.report("observation_id", f"observation_id {oid} 重名，第一次在 {first.text()}")
            return
        base = dict(id=oid, name_ja=ja, name_en=en, kind=kind, place=Place(self.file, m.line, where), delay_h=delay)
        got = getattr(self, kind)(m, where, base)
        if got is not None:
            os_.entries[oid] = got
            os_.order.append(oid)


def check_observations(tree: Tree, s: Schema, fs: FluxSchema) -> ObservationSchema:
    """Every file of observations/: each item read and checked, every problem collected."""
    os_ = ObservationSchema()
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if later_dir_of(display) != DIR or not isinstance(doc, YMap):
            continue
        os_.files.append(display)
        rd = _Read(s, fs, display, os_.problems)
        if "observations" not in doc:
            os_.problems.append(Problem(display, None, "", "缺 observations"))
            continue
        seq = doc["observations"]
        if not isinstance(seq, YSeq):
            os_.problems.append(Problem(display, doc.key_lines["observations"], "observations",
                                        f"要写成列表，读到的是{describe(seq)}"))
            continue
        for i, item in enumerate(seq):
            rd.item(os_, item, where_join("observations", i), seq.item_lines[i])
    return os_


# ------------------------------------------------------- domain warnings ---

def warnings(os_: ObservationSchema, s: Schema) -> list[Problem]:
    """``domain_warn``'s static class for observations: a curve with a stated domain (§2.3; log10 / sqrt of §4)
    reading, as written, a stored value that can be negative (§1.1)."""
    hits = []
    for o in os_.items():
        for t in o.terms:
            hits += domain_warn.factor_hits(s, t, t.place.where, t.curve)
            hits += [h for g in t.gates for h in domain_warn.factor_hits(s, g, g.place.where, g.curve)]
        if o.tape is not None:
            steps = o.tape.steps
            for step in steps:
                fn = step[1] if step[0] in ("curve", "math") else None
                if fn in domain_warn.WORDS and steps[step[2]][0] == "load":
                    read = steps[step[2]][1]
                    if domain_warn.can_be_negative(s, read):
                        cell = s.cells[read]
                        hits.append(domain_warn.Hit(o.place, where_join(o.place.where, "expr"), fn, read,
                                                    cell.scale, cell.category))
    found = sorted(set(hits), key=lambda h: (h.place.file, h.place.line or 0, h.where, h.curve, h.cell))
    return [h.problem() for h in found]


# ------------------------------------------------------------ read check ---

def check_report(os_: ObservationSchema, tag: str, s: Schema | None = None) -> str:
    items = os_.items()
    by_kind = {k: sum(o.kind == k for o in items) for k in KINDS}
    out = [f"读核结果（检查，{tag}）", "",
           f"读了 observations/ 下 {len(os_.files)} 个文件；读通 {len(items)} 项（continuous {by_kind['continuous']}、"
           f"binary {by_kind['binary']}、ordinal {by_kind['ordinal']}）；问题 {len(os_.problems)} 条。"
           "每条一行：文件:行号: 位置: 哪里不对。", ""]
    out.append(render(os_.problems).rstrip("\n") if os_.problems else "没有问题。")
    if s is not None:
        warned = warnings(os_, s)
        out += ["", f"告警：按写法看可能出定义域（{len(warned)} 处；不算错：写了定义域的曲线直接读了可以取负的存储值，"
                    "真负了算到那一项时按名报算不出来）：", ""]
        out.append(render(warned).rstrip("\n") if warned else "没有。")
    return "\n".join(out) + "\n"


def load(root: Path):
    """(the loaded model, its observations)."""
    from .flux_compile import load as load_model
    loaded = load_model(root)
    return loaded, check_observations(loaded.tree, loaded.schema, loaded.fluxes)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.observe")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default=None)
    args = ap.parse_args(argv)
    loaded, os_ = load(args.model_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(check_report(os_, args.tag or args.model_root.name, loaded.schema).encode("utf-8"))
    print(f"{args.out}: {len(os_.items())} 项读通，{len(os_.problems)} 条问题")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
