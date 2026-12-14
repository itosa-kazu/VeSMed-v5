"""Check the algebraic quantities (``derived``) against the final convention (写法约定 定稿 §0.2, §0.4, §4).

One entry: ``name``, ``name_ja``, ``name_en`` (§0.2: must), ``unit`` (§0.4:
must), ``category`` (as in §1.2; §4 writes it in both examples but does not say
it must be there, so it may be left out), and exactly one of
- ``expr``: a formula (``expr.py``);
- ``product``: a list of factors, each written like a gate of §2.2 / §2.3
  (``var`` or ``vars``, ``transform`` and its parameters); the value is the
  product of the factors.

A derived quantity may read cells, outside inputs (``bg.*``, ``input.*``) and
other derived quantities.  Their reading order is a topological order (ties by
name).  A cycle is reported with every name on it; it is never solved
(§4: Gemini turns one of them into a cell with a real time constant).
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any

from . import expr
from .flux_schema import Factor, FluxSchema, Reader
from .names import Place
from .problems import Problem
from .schema import CATEGORY_DOMAIN, CELL_NAME, Fields, Schema, describe
from .yaml_load import Tree, YMap, YSeq, where_join

FIELDS = ("name", "name_ja", "name_en", "unit", "category", "expr", "product")
REQUIRED = ("name", "name_ja", "name_en", "unit")
PRODUCT_FIELDS = ("var", "vars", "transform")


@dataclass(frozen=True)
class Derived:
    name: str
    name_ja: str | None
    name_en: str | None
    unit: str | None
    category: str | None
    domain: str | None             # from the category (§1.2); None when no category is written
    place: Place
    tape: expr.Tape | None         # expr form
    product: tuple[Factor, ...]    # product form
    reads: tuple[str, ...]         # every name it reads, sorted
    kinds: tuple[tuple[str, str], ...]   # (name, "cell" / "input" / "derived"), sorted


@dataclass
class DerivedSchema:
    entries: dict[str, Derived] = field(default_factory=dict)   # readable entries by name
    order: list[str] = field(default_factory=list)              # reading order (no cycle members)
    problems: list[Problem] = field(default_factory=list)


def _reader(s: Schema, fs: FluxSchema, file: str, problems: list[Problem]) -> Reader:
    """flux_schema's reader for names and curves, reporting into ``problems``."""
    view = FluxSchema(inputs=fs.inputs, derived=fs.derived, problems=problems)
    return Reader(s, view, file)


def read_formula(r: Reader, m: YMap, where: str) -> tuple[expr.Tape | None, list[tuple[str, str]]]:
    text = m["expr"]
    here, line = where_join(where, "expr"), m.key_lines["expr"]
    if not isinstance(text, str):
        r.report(line, here, f"要写成文字的式子，读到的是{describe(text)}")
        return None, []
    try:
        tape = expr.parse(text)
    except expr.ExprError as exc:
        r.report(line, here, f"式子读不了：{exc.message}")
        return None, []
    kinds = []
    for name in tape.names:
        got = r.read_name(name, line, here)
        if got is not None:
            kinds.append(got)
    return (tape if len(kinds) == len(tape.names) else None), kinds


def read_product(r: Reader, m: YMap, where: str) -> tuple[tuple[Factor, ...] | None, list[tuple[str, str]]]:
    seq, here = m["product"], where_join(where, "product")
    if not isinstance(seq, YSeq) or len(seq) == 0:
        r.report(m.key_lines["product"], here, f"要写成非空列表，读到的是{describe(seq)}")
        return None, []
    factors, kinds, ok = [], [], True
    for i, item in enumerate(seq):
        w = where_join(here, i)
        if not isinstance(item, YMap):
            r.report(seq.item_lines[i], w, f"每一项要写成映射，读到的是{describe(item)}")
            ok = False
            continue
        r.unknown_fields(item, w, PRODUCT_FIELDS, "transform")
        written = item.get("vars") if isinstance(item.get("vars"), YSeq) else ()
        for j, part in enumerate(written):
            if isinstance(part, YMap) and "when_absent" in part:
                r.report(part.key_lines["when_absent"], where_join(where_join(where_join(w, "vars"), j), "when_absent"),
                         "product 的项不接受 when_absent（约定 4：代数量输入读到 absent 的 log 格时停下报错）")
                ok = False
        parts = r.parts(item, "var", "vars", w, required=True)
        curve, params = r.curve(item, "transform", w, required=True)
        if parts is None or curve is None:
            ok = False
            continue
        factors.append(Factor(parts, curve, params, None, 1.0, Place(r.file, item.line, w)))
        kinds += [(p.name, p.kind) for p in parts]
    return (tuple(factors) if ok else None), kinds


def read_entry(s: Schema, fs: FluxSchema, ds: DerivedSchema, file: str, item: Any, where: str,
               line: int) -> None:
    if not isinstance(item, YMap):
        ds.problems.append(Problem(file, line, where, f"每个代数量要写成映射，读到的是{describe(item)}"))
        return
    f = Fields(ds.problems, file, item, where)
    f.unknown(FIELDS)
    f.missing(REQUIRED)
    name, name_ja, name_en, unit = f.text("name"), f.text("name_ja"), f.text("name_en"), f.text("unit")
    category = f.choice("category", tuple(CATEGORY_DOMAIN), "约定 1.2 物理类别")
    if name is not None and not CELL_NAME.match(name):
        f.report("name", f"名字要写成「域.名字」，只用小写字母、数字、下划线、点（约定 0.2）：{name!r}")
    r = _reader(s, fs, file, ds.problems)
    tape, product, kinds = None, (), []
    if ("expr" in item) == ("product" in item):
        f.report(None, "expr 和 product 要写且只写一个（约定 4）")
        ok = False
    elif "expr" in item:
        tape, kinds = read_formula(r, item, where)
        ok = tape is not None
    else:
        got, kinds = read_product(r, item, where)
        ok, product = got is not None, got or ()
    if name is None or not ok or (category is None and "category" in item):
        return
    if name in ds.entries:
        return   # the duplicate is reported by ``duplicates``
    ds.entries[name] = Derived(name, name_ja, name_en, unit, category,
                               CATEGORY_DOMAIN.get(category) if category else None,
                               Place(file, item.line, where), tape, product,
                               tuple(sorted({n for n, _ in kinds})), tuple(sorted(set(kinds))))


def duplicates(s: Schema, fs: FluxSchema, written: list[tuple[str, Place]]) -> list[Problem]:
    """A derived name written twice, or the same as a cell or an outside input."""
    out, first = [], {}
    for name, place in sorted(written, key=lambda e: (e[1].file, e[1].line or 0, e[1].where)):
        if name in s.cells:
            out.append(Problem(place.file, place.line, place.where,
                               f"名字 {name} 重复（另一处在 {s.cells[name].place.text()}，那里是格、这里是代数量）"))
        elif name in fs.inputs:
            out.append(Problem(place.file, place.line, place.where, f"名字 {name} 已是从格以外给的输入"))
        elif name in first:
            out.append(Problem(place.file, place.line, place.where, f"名字 {name} 重复（另一处在 {first[name].text()}）"))
        else:
            first[name] = place
    return out


def check_derived(tree: Tree, s: Schema, fs: FluxSchema) -> DerivedSchema:
    """Every ``derived`` list in every file, all problems at once, then the reading order."""
    ds = DerivedSchema()
    written: list[tuple[str, Place]] = []
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap) or "derived" not in doc:
            continue
        seq = doc["derived"]
        if not isinstance(seq, YSeq):
            ds.problems.append(Problem(display, doc.key_lines["derived"], "derived",
                                       f"要写成列表，读到的是{describe(seq)}"))
            continue
        for i, item in enumerate(seq):
            where = where_join("derived", i)
            if isinstance(item, YMap) and isinstance(item.get("name"), str):
                written.append((item["name"], Place(display, item.line, where)))
            read_entry(s, fs, ds, display, item, where, seq.item_lines[i])
    ds.problems += duplicates(s, fs, written)
    deps = {name: tuple(n for n, kind in d.kinds if kind == "derived") for name, d in ds.entries.items()}
    labels = {name: (name, d.place) for name, d in ds.entries.items()}
    ds.order, cycles = dependency_order(deps)
    ds.problems += cycle_problems(cycles, deps, labels)
    return ds


# ------------------------------------------------------------------- values ---

def factor_input(f: Factor, read) -> float:
    """The weighted sum a factor's curve reads (§2.2): sum of weight * transform(value)."""
    total = 0.0
    for p in f.parts:
        x = read(p.name)
        if p.curve is not None:
            x = expr._one(p.curve, x, p.params)
        total += p.weight * x
    return total


def factor_value(f: Factor, read) -> float:
    return expr._one(f.curve, factor_input(f, read), f.params)


def value_of(d: Derived, read) -> float:
    """One derived quantity; ``read(name)`` gives the value of every name it reads."""
    if d.tape is not None:
        return expr.evaluate(d.tape, read)[0]
    value = 1.0
    for f in d.product:
        value *= factor_value(f, read)
    return value


def evaluate_all(ds: DerivedSchema, read) -> dict[str, float]:
    """Every ordered derived quantity, each after the ones it reads; ``read`` gives cells and inputs."""
    got: dict[str, float] = {}
    lookup = lambda name: got[name] if name in got else read(name)   # noqa: E731
    for name in ds.order:
        got[name] = value_of(ds.entries[name], lookup)
    return got


# ------------------------------------------------------------------- order ---

def dependency_order(deps: dict[str, tuple[str, ...]]) -> tuple[list[str], list[list[str]]]:
    """(reading order, cycles).  Edges to names outside ``deps`` are ignored.

    The order is topological with ties broken by name; nodes on a cycle, and
    nodes reading one, are left out of it.  A cycle is a strongly connected set
    of two or more nodes, or one node reading itself; each is sorted, and the
    list of them is sorted by its first name.
    """
    inside = {n: sorted({d for d in ds if d in deps}) for n, ds in deps.items()}
    readers: dict[str, list[str]] = {n: [] for n in inside}
    for n, ds in inside.items():
        for d in ds:
            readers[d].append(n)
    waiting = {n: len(ds) for n, ds in inside.items()}
    ready = [n for n, k in waiting.items() if k == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        n = heapq.heappop(ready)
        order.append(n)
        for m in sorted(readers[n]):
            waiting[m] -= 1
            if waiting[m] == 0:
                heapq.heappush(ready, m)
    rest = sorted(set(inside) - set(order))
    return order, _cycles({n: [d for d in inside[n] if d in rest] for n in rest})


def _cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    """Strongly connected sets of two or more nodes, or one node reading itself (Tarjan, iterative)."""
    index, low, stack, on, out = {}, {}, [], set(), []
    counter = 0
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            node, k = work.pop()
            if k == 0:
                index[node] = low[node] = counter
                counter += 1
                stack.append(node)
                on.add(node)
            succ = graph[node]
            if k < len(succ):
                work.append((node, k + 1))
                nxt = succ[k]
                if nxt not in index:
                    work.append((nxt, 0))
                elif nxt in on:
                    low[node] = min(low[node], index[nxt])
                continue
            if low[node] == index[node]:
                comp = []
                while True:
                    m = stack.pop()
                    on.discard(m)
                    comp.append(m)
                    if m == node:
                        break
                if len(comp) > 1 or node in graph[node]:
                    out.append(sorted(comp))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
    return sorted(out)


def cycle_problems(cycles: list[list[str]], deps: dict[str, tuple[str, ...]],
                   labels: dict[str, tuple[str, Place]]) -> list[Problem]:
    """One problem per cycle, at its first member: every name on it and who reads whom."""
    out = []
    for comp in cycles:
        members = set(comp)
        place = labels[comp[0]][1]
        names = "、".join(f"{labels[n][0]}（{labels[n][1].text()}）" for n in comp)
        edges = "；".join(f"{labels[n][0]} 读 {labels[d][0]}" for n in comp for d in sorted(set(deps[n])) if d in members)
        out.append(Problem(place.file, place.line, place.where,
                           f"代数量成环（约定 4 要无环），环上的名字：{names}。{edges}。"
                           f"程序不替它解环：要把其中至少一个改写成带时间常数的格"))
    return out
