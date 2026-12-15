"""Check cells (``variables``) and the population start (``population``) against the
final writing convention (写法约定 定稿 §0.2, §0.3, §0.4, §1, §5; 答问 1, 4–7, 26–30).

Every field name, scale name, category name, distribution name and the
category -> domain table below is copied from Gemini's final convention; the
program adds no field, no default value and no range of its own.  Nothing is
changed: every problem is collected and reported, all at once.

Only cells and the population start are checked in this batch.  Other top-level
keys (fluxes, derived, treatments, ...) belong to later batches; they are
listed as "not checked yet", never silently passed.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .names import NameTable, Place, closest
from .problems import Problem
from .model_config import FILE as CONFIG_FILE
from .yaml_load import Tree, YMap, YSeq, where_join

# 约定 1.1: the four scales.
SCALES = ("linear", "log", "log_capacity", "signed")

# 约定 1.2: every category and the domain it belongs to.
NONNEG, UNIT, FREE = "nonneg", "unit", "free"
DOMAIN_WORDS = {NONNEG: "不为负", UNIT: "0 到 1", FREE: "无约束"}
CATEGORY_DOMAIN = {
    **{c: NONNEG for c in ("mass", "volume", "concentration", "count", "flow", "pressure_abs",
                           "resistance", "area", "load", "rate", "time_constant")},
    **{c: UNIT for c in ("fraction", "occupancy", "probability")},
    **{c: FREE for c in ("capacity", "gain", "pressure_rel", "temperature", "ph", "balance", "score")},
}

# 约定 5: distributions of the population start; normal is the default the convention names.
DISTRIBUTIONS = ("normal", "logit_normal")
DEFAULT_DISTRIBUTION = "normal"

# 约定 1 / 1.3: fields of one cell (layer and module_id are recognised but only document, 约定 1 注;
# extinction_log is optional, 1.3).  5: fields of the population start.
CELL_FIELDS = ("name", "name_ja", "name_en", "unit", "scale", "category", "layer",
               "absent_by_default", "extinction_log")
CELL_REQUIRED = ("name", "name_ja", "name_en", "unit", "scale", "category")
AXIS_FIELDS = ("axis_id", "name_ja", "name_en")
POP_FIELDS = ("reference_age_years", "axes", "variables")
POP_VAR_FIELDS = ("name", "distribution", "mean", "sd", "loadings")
SCHEMA_DIR = "patient_schema"
SCHEMA_TOP = ("module_id", "variables", "population")

# 约定 0.2: lower-case letters, digits, underscore, dot; cells are "域.名字".
CELL_NAME = re.compile(r"^[a-z0-9_]+(?:\.[a-z0-9_]+)+$")
AXIS_NAME = re.compile(r"^[a-z0-9_.]+$")


@dataclass(frozen=True)
class Cell:
    name: str
    name_ja: str | None
    name_en: str | None
    unit: str | None
    scale: str | None
    category: str | None
    domain: str | None          # NONNEG / UNIT / FREE from the category (约定 1.2)
    absent_by_default: bool
    extinction_log: float | int | None
    place: Place
    absent_readable: bool = True  # False when absent_by_default was written but is not true/false


@dataclass(frozen=True)
class Axis:
    name: str
    name_ja: str | None
    name_en: str | None
    place: Place


@dataclass(frozen=True)
class PopVar:
    name: str
    distribution: str           # as written, or the convention's default when not written
    distribution_written: bool
    mean: float | int | None
    sd: float | int | None
    loadings: tuple[tuple[str, float | int], ...]   # (axis, loading) sorted by axis
    place: Place


@dataclass
class Schema:
    cells: dict[str, Cell] = field(default_factory=dict)
    axes: dict[str, Axis] = field(default_factory=dict)
    pop: dict[str, PopVar] = field(default_factory=dict)
    reference_ages: list[tuple[float | int, Place]] = field(default_factory=list)
    names: NameTable = field(default_factory=NameTable)
    problems: list[Problem] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)   # "file: keys" not in this batch
    population_places: list[str] = field(default_factory=list)  # "file:line" of every population block


# ------------------------------------------------------------ field reads ---

class Fields:
    """Reads one mapping's fields, reporting into one problem list."""

    def __init__(self, problems: list[Problem], file: str, m: YMap, where: str):
        self.problems, self.file, self.m, self.where = problems, file, m, where

    def line(self, key: str) -> int:
        return self.m.key_lines.get(key, self.m.line)

    def report(self, key: str | None, message: str) -> None:
        where = self.where if key is None else where_join(self.where, key)
        self.problems.append(Problem(self.file, self.m.line if key is None else self.line(key),
                                     where, message))

    def unknown(self, known: tuple[str, ...]) -> None:
        for key in self.m:
            if key not in known:
                hint = closest(str(key), list(known))
                tail = f"（最像：{hint}）" if hint else ""
                self.report(None if not isinstance(key, str) else key,
                            f"认不出的字段 {key!r}{tail}")

    def missing(self, required: tuple[str, ...]) -> None:
        for key in required:
            if key not in self.m:
                self.report(None, f"缺 {key}")

    def text_quiet(self, key: str) -> str | None:
        """The text already checked by ``text``; None (no second report) when it was not text."""
        v = self.m.get(key)
        return v if isinstance(v, str) and v != "" else None

    def text(self, key: str) -> str | None:
        if key not in self.m:
            return None
        v = self.m[key]
        if isinstance(v, str) and v != "":
            return v
        self.report(key, f"要写文字，读到的是{describe(v)}")
        return None

    def number(self, key: str) -> float | int | None:
        if key not in self.m:
            return None
        v = self.m[key]
        if is_number(v) and math.isfinite(v):
            return v
        if is_number(v):
            self.report(key, f"要一个有限的数，读到的是 {v!r}")
        else:
            self.report(key, f"要一个数，读到的是{describe(v)}")
        return None

    def boolean(self, key: str) -> bool | None:
        if key not in self.m:
            return None
        v = self.m[key]
        if isinstance(v, bool):
            return v
        self.report(key, f"要写 true 或 false，读到的是{describe(v)}")
        return None

    def choice(self, key: str, options: tuple[str, ...], rule: str) -> str | None:
        v = self.text(key)
        if v is None or v in options:
            return v
        hint = closest(v, list(options))
        tail = f"（最像：{hint}）" if hint else ""
        self.report(key, f"不在{rule}的名单里：{v!r}{tail}")
        return None


def is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def describe(v: Any) -> str:
    if v is None:
        return "空的"
    if isinstance(v, bool):
        return f"真假值 {v!r}"
    if isinstance(v, str):
        return "空文字" if v == "" else f"文字 {v!r}"
    if isinstance(v, dict):
        return "一个映射"
    if isinstance(v, list):
        return "一个列表"
    return f"数 {v!r}"


def storage_conflict(scale: str, domain: str) -> str | None:
    """A scale whose stored range (约定 1.1) cannot hold the category's domain (约定 1.2)."""
    if scale == "signed" and domain != FREE:
        return "scale signed 是可正可负的双向量（约定 1.1），category 却是" + DOMAIN_WORDS[domain] + "（约定 1.2）"
    if scale in ("log", "log_capacity") and domain == UNIT:
        return f"scale {scale} 的物理值 e^u 没有上限（约定 1.1），category 却是 0 到 1（约定 1.2）"
    return None


# ------------------------------------------------------------------ cells ---

def read_cell(s: Schema, file: str, item: Any, where: str) -> None:
    if not isinstance(item, YMap):
        s.problems.append(Problem(file, None, where, f"每一格要写成映射，读到的是{describe(item)}"))
        return
    f = Fields(s.problems, file, item, where)
    f.unknown(CELL_FIELDS)
    f.missing(CELL_REQUIRED)
    name = f.text("name")
    if name is not None and not CELL_NAME.match(name):
        f.report("name", f"名字 {name} 不合约定 0.2（域.名字；小写英文字母、数字、下划线、点）")
    scale = f.choice("scale", SCALES, "约定 1.1 尺度")
    category = f.choice("category", tuple(CATEGORY_DOMAIN), "约定 1.2 类别")
    domain = None if category is None else CATEGORY_DOMAIN[category]
    if scale is not None and domain is not None and storage_conflict(scale, domain):
        f.report("scale", storage_conflict(scale, domain))
    absent = f.boolean("absent_by_default")
    if absent and scale not in (None, "linear", "log"):
        f.report("absent_by_default", f"约定 1.3 只定义了 linear 和 log 两种尺度的 absent_by_default，"
                                      f"这一格是 {scale}")
    extinction = f.number("extinction_log")
    if "extinction_log" in item and not (absent and scale == "log"):
        f.report("extinction_log", "extinction_log 只对 scale: log 且 absent_by_default: true 的格有定义（约定 1.3）")
    for key in ("name_ja", "name_en", "unit"):
        f.text(key)
    if name is None:
        return
    place = Place(file, item.line, where)
    s.names.add("variable", name, place)
    if name not in s.cells:
        s.cells[name] = Cell(name, f.text_quiet("name_ja"), f.text_quiet("name_en"), f.text_quiet("unit"),
                             scale, category, domain, bool(absent), extinction, place,
                             absent is not None or "absent_by_default" not in item)


# ------------------------------------------------------------- population ---

def read_axis(s: Schema, file: str, item: Any, where: str) -> None:
    if not isinstance(item, YMap):
        s.problems.append(Problem(file, None, where, f"每条体质主轴要写成映射，读到的是{describe(item)}"))
        return
    f = Fields(s.problems, file, item, where)
    f.unknown(AXIS_FIELDS)
    f.missing(AXIS_FIELDS)
    name = f.text("axis_id")
    f.text("name_ja")
    f.text("name_en")
    if name is None:
        return
    if not AXIS_NAME.match(name):
        f.report("axis_id", f"名字 {name} 不合约定 0.2（小写英文字母、数字、下划线、点）")
    place = Place(file, item.line, where)
    s.names.add("axis", name, place)
    if name not in s.axes:
        s.axes[name] = Axis(name, f.text_quiet("name_ja"), f.text_quiet("name_en"), place)


def read_population_block(s: Schema, file: str, pop: Any, where: str) -> list[tuple[Any, str]]:
    """Registers axes and the reference age; returns the variable entries to check later."""
    if not isinstance(pop, YMap):
        s.problems.append(Problem(file, None, where, f"population 要写成映射，读到的是{describe(pop)}"))
        return []
    s.population_places.append(f"{file}:{pop.line}")
    f = Fields(s.problems, file, pop, where)
    f.unknown(POP_FIELDS)
    age = f.number("reference_age_years")   # needed once across all files, not in every block
    if age is not None:
        s.reference_ages.append((age, Place(file, pop.key_lines["reference_age_years"], where)))
    for key in ("axes", "variables"):
        if key in pop and not isinstance(pop[key], YSeq):
            f.report(key, f"要写成列表，读到的是{describe(pop[key])}")
    axes = pop.get("axes")
    if isinstance(axes, YSeq):
        for i, item in enumerate(axes):
            read_axis(s, file, item, where_join(where_join(where, "axes"), i))
    entries = pop.get("variables")
    if not isinstance(entries, YSeq):
        return []
    return [(item, where_join(where_join(where, "variables"), i)) for i, item in enumerate(entries)]


def read_pop_var(s: Schema, file: str, item: Any, where: str) -> None:
    if not isinstance(item, YMap):
        s.problems.append(Problem(file, None, where, f"每一项要写成映射，读到的是{describe(item)}"))
        return
    f = Fields(s.problems, file, item, where)
    f.unknown(POP_VAR_FIELDS)
    f.missing(("name", "mean", "sd"))
    place = Place(file, item.line, where)
    cell = None
    if "name" in item:
        entry, problem = s.names.resolve(item["name"], Place(file, f.line("name"), where_join(where, "name")),
                                         ["variable"])
        if problem:
            s.problems.append(problem)
        else:
            cell = s.cells.get(entry.name)
    written = f.choice("distribution", DISTRIBUTIONS, "约定 5 分布") if "distribution" in item else None
    mean, sd = f.number("mean"), f.number("sd")
    if sd is not None and sd < 0:
        f.report("sd", f"sd 是标准差，不能为负，读到的是 {sd!r}")
    loadings = read_loadings(s, f, item, where)
    if cell is None:
        return
    distribution = written or DEFAULT_DISTRIBUTION
    check_against_cell(f, cell, distribution, mean)
    if cell.absent_by_default:   # reported above; such a cell has no population entry to draw from
        return
    if cell.name in s.pop:
        other = s.pop[cell.name].place
        f.report("name", f"这一格在人群起点里写了两次（另一处在 {other.text()}）")
        return
    s.pop[cell.name] = PopVar(cell.name, distribution, written is not None, mean, sd, loadings, place)


def read_loadings(s: Schema, f: Fields, item: YMap, where: str) -> tuple:
    if "loadings" not in item:
        return ()
    m = item["loadings"]
    if not isinstance(m, YMap):
        f.report("loadings", f"要写成「主轴: 数」的映射，读到的是{describe(m)}")
        return ()
    g = Fields(s.problems, f.file, m, where_join(where, "loadings"))
    out = []
    for axis in m:
        entry, problem = s.names.resolve(axis, Place(f.file, g.line(axis), where_join(g.where, axis)), ["axis"])
        if problem:
            s.problems.append(problem)
        value = g.number(axis)
        if entry is not None and value is not None:
            out.append((entry.name, value))
    return tuple(sorted(out))


def check_against_cell(f: Fields, cell: Cell, distribution: str, mean: Any) -> None:
    if cell.absent_by_default:
        f.report("name", f"{cell.name} 标了 absent_by_default: true，约定 5 第 4 条说这种格不在 population 里列"
                         f"（定义在 {cell.place.text()}）")
    if distribution == "logit_normal" and not (cell.domain == UNIT and cell.scale == "linear"):
        f.report("distribution", f"logit_normal 是给 0 到 1 的比例格用的（约定 5 第 1 条），"
                                 f"{cell.name} 是 scale {cell.scale}、category {cell.category}")
    if distribution == "normal" and mean is not None and cell.scale in ("linear", "signed"):
        low_ok = cell.domain not in (NONNEG, UNIT) or mean >= 0
        high_ok = cell.domain != UNIT or mean <= 1
        if not (low_ok and high_ok):
            f.report("mean", f"mean {mean!r} 在这一格的定义域（{DOMAIN_WORDS[cell.domain]}）之外")


# ------------------------------------------------------------------ files ---

def read_file(s: Schema, display: str, doc: Any, pending: list) -> None:
    in_dir = in_schema_dir(display)
    if not isinstance(doc, YMap):
        if doc is not None:
            s.problems.append(Problem(display, None, "", f"文件最外层要是映射，读到的是{describe(doc)}"))
        return
    f = Fields(s.problems, display, doc, "")
    if in_dir:
        f.unknown(SCHEMA_TOP)   # module_id: recognised, documentation only (约定 1 注)
    else:
        later = [str(key) for key in doc if key not in ("variables", "population")]
        if later:
            s.not_checked.append(f"{display}: {', '.join(later)}")
    cells = doc.get("variables")
    if "variables" in doc and not isinstance(cells, YSeq):
        f.report("variables", f"要写成列表，读到的是{describe(cells)}")
    elif isinstance(cells, YSeq):
        for i, item in enumerate(cells):
            read_cell(s, display, item, where_join("variables", i))
    if "population" in doc:
        pending.extend((display, item, where) for item, where in
                       read_population_block(s, display, doc["population"], "population"))


def check_tree(tree: Tree) -> Schema:
    """All cells and the population start of every file in ``tree``; all problems at once."""
    s = Schema()
    pending: list = []
    config = f"{tree.root_display}/{CONFIG_FILE}"   # 约定 0.1: checked by model_config.check, not here
    for display in sorted(tree.docs):
        if display != config:
            read_file(s, display, tree.docs[display], pending)
    for display, item, where in pending:   # after every name is known
        read_pop_var(s, display, item, where)
    check_completeness(s)
    s.problems.extend(s.names.problems())
    return s


def in_schema_dir(file: str) -> bool:
    return f"/{SCHEMA_DIR}/" in f"/{file}"


def check_completeness(s: Schema) -> None:
    ages = sorted({age for age, _ in s.reference_ages})
    in_dir = [place for _, place in s.reference_ages if in_schema_dir(place.file)]
    if s.cells and not s.population_places:
        s.problems.append(Problem("(全部文件)", None, "", "没有找到 population（约定 5），也就没有人群起点"))
    elif s.population_places and not in_dir:
        elsewhere = "；写在别处的：" + "、".join(p.text() for _, p in s.reference_ages) if s.reference_ages else ""
        s.problems.append(Problem("(全部文件)", None, "", "population 写了，但 patient_schema/ 的文件里都没有 "
                                  "reference_age_years（约定 5 第 2 条：全部 patient_schema/ 文件合起来至少写一次），"
                                  "不知道这团人是几岁时的样子；population 在 " + "、".join(s.population_places) + elsewhere))
    if len(ages) > 1:
        for age, place in s.reference_ages:
            s.problems.append(Problem(place.file, place.line, place.where + ".reference_age_years",
                                      f"各处的 reference_age_years 不一样：{', '.join(repr(a) for a in ages)}"))
    for name in sorted(s.cells):
        cell = s.cells[name]
        if cell.absent_readable and not cell.absent_by_default and name not in s.pop:
            s.problems.append(Problem(cell.place.file, cell.place.line, cell.place.where,
                                      f"{name} 没有标 absent_by_default: true，人群起点里却没有它（约定 5 第 4 条）"))
