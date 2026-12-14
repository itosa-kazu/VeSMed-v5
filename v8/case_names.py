"""The three name tables a case is read against, taken from the model files every time (写法约定 §6.1, §8, §9).

- observations (§9): observation_id, 日本語 / English, kind; continuous: the main unit and the other units
  (``alt_units``); ordinal: the level names.  In the files' order.
- background inputs (§6.1): name, 日本語 / English, kind, unit, and the numbers a case may give for that kind
  in a unit of time (``background.WHEN``) or, for ``time_course``, as segments (``background.SEGMENT_FIELDS``)
  or as pack_years (``background.CARRIED``, t6c 6.4 第 2 条: alone it is folded into the intensity).
  ``present`` is always there.  The kind's ξ (``background.XI``: severity / intensity, a number without unit
  on the model's own scale) is not offered here: a case may write it (t6c 6.2, ``case_io`` reads it), but a real
  case omits it and the prior draws it, so the extraction is not shown it.  By name.
- treatments (§8): treatment_id, 日本語 / English, mode, dose_unit (none: no dose concept), default_route; the
  routes a case may name are ``treatment_schema.ROUTES``.  By id.

Nothing in this file is a model entry: every row comes from the files; what a kind may give comes from the
modules that read a case (``background``, ``treatment``).  ``load`` checks the model as the other reports do and
keeps its problems; the tables are built from what read.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import observe
from .background import CARRIED, SEGMENT_FIELDS, TIME_COURSE_OWN, WHEN
from .background_schema import Model, load as load_model
from .flux_compile import HOURS_PER_YEAR
from .observe import ObservationSchema
from .problems import Problem
from .treatment_schema import ROUTES

# 约定 0.4: fields ending in _years count years, the other two count hours (``background.WHEN``'s four fields).
WHEN_UNIT = {"duration_years": "year", "duration_h": "hour", "years_ago": "year",
             "hours_before_presentation": "hour"}
# What a case may write a length of time in, as hours (calendar; 约定 0.4 for the year).  No month: its length is
# not written anywhere in the convention.
TIME_UNITS = {"hour": 1.0, "day": 24.0, "week": 168.0, "year": HOURS_PER_YEAR}
SEGMENTS = "segments"   # time_course: the exposures as background.SEGMENT_FIELDS (约定 6.4 第 2 条)


@dataclass(frozen=True)
class ObsRow:
    id: str
    name_ja: str
    name_en: str
    kind: str                         # continuous / binary / ordinal
    unit: str | None                  # continuous only
    other_units: tuple[str, ...]      # alt_units' names, in the file's order
    levels: tuple[str, ...]           # ordinal only


@dataclass(frozen=True)
class BgRow:
    name: str
    name_ja: str
    name_en: str
    kind: str
    unit: str | None
    numbers: tuple[str, ...]          # the WHEN field of the kind, or "segments" + CARRIED + TIME_COURSE_OWN (time_course); () for binary


@dataclass(frozen=True)
class TxRow:
    id: str
    name_ja: str
    name_en: str
    mode: str
    dose_unit: str | None
    default_route: str


@dataclass(frozen=True)
class Tables:
    observations: tuple[ObsRow, ...]
    background: tuple[BgRow, ...]
    treatments: tuple[TxRow, ...]
    routes: tuple[str, ...]


@dataclass
class Names:
    """The model as read, the checkup schema, and the three tables made from them."""
    root: Path
    model: Model
    observations: ObservationSchema
    tables: Tables
    problems: list[Problem]


def tables(os_: ObservationSchema, model: Model) -> Tables:
    obs = tuple(ObsRow(o.id, o.name_ja, o.name_en, o.kind, o.unit, tuple(u for u, _, _ in o.alt_units), o.levels)
                for o in os_.items())
    bg = []
    for name in sorted(model.background.inputs):
        inp = model.background.inputs[name]
        numbers = ((WHEN[inp.kind],) if inp.kind in WHEN else (SEGMENTS,) if inp.kind == "time_course" else ()) \
            + CARRIED.get(inp.kind, ()) + (TIME_COURSE_OWN if inp.kind == "time_course" else ())
        bg.append(BgRow(name, inp.name_ja or "", inp.name_en or "", inp.kind, inp.unit, numbers))
    tx = tuple(TxRow(t.treatment_id, t.name_ja, t.name_en, t.mode, t.dose_unit, t.default_route)
               for _, t in sorted(model.treatments.treatments.items()))
    return Tables(obs, tuple(bg), tx, tuple(ROUTES))


def load(root: Path) -> Names:
    """Read and check the model directory (``background_schema.load`` + the checkup files) and make the tables."""
    m = load_model(Path(root))
    os_ = observe.check_observations(m.loaded.tree, m.loaded.schema, m.loaded.fluxes)
    return Names(Path(root), m, os_, tables(os_, m), list(m.problems) + list(os_.problems))


# ------------------------------------------------------------- as text ---

def _cell(v) -> str:
    return "" if v is None else str(v)


def render(t: Tables) -> dict[str, str]:
    """The three tables as the files the extraction reads (file name -> text); one row per line."""
    obs = ["# 检查表（findings 的 observation_id 只能用这里的 id）", "",
           "每行：`observation_id` ｜ 日本語 ｜ English ｜ 种类 ｜ 主单位 ｜ 别的单位 ｜ 等级名", ""]
    for r in t.observations:
        obs.append(f"- `{r.id}` ｜ {r.name_ja} ｜ {r.name_en} ｜ {r.kind} ｜ {_cell(r.unit)} ｜ "
                   f"{' , '.join(r.other_units)} ｜ {json_list(r.levels) if r.levels else ''}")
    bg = ["# 背景表（background 的 name 只能用这里的名字）", "",
          "每行：`name` ｜ 日本語 ｜ English ｜ 种类 ｜ 单位 ｜ 原文写了才写的数", ""]
    for r in t.background:
        numbers = "；".join(_number(f, r.unit) for f in r.numbers)
        bg.append(f"- `{r.name}` ｜ {r.name_ja} ｜ {r.name_en} ｜ {r.kind} ｜ {_cell(r.unit)} ｜ {numbers}")
    tx = ["# 治疗表（treatments 的 treatment_id 只能用这里的 id）", "",
          "每行：`treatment_id` ｜ 日本語 ｜ English ｜ mode ｜ 剂量单位（空 = 没有剂量） ｜ 缺省途径", "",
          "途径（route）只能写：" + " / ".join(t.routes), ""]
    for r in t.treatments:
        tx.append(f"- `{r.id}` ｜ {r.name_ja} ｜ {r.name_en} ｜ {r.mode} ｜ {_cell(r.dose_unit)} ｜ {r.default_route}")
    return {"检查表.md": "\n".join(obs) + "\n", "背景表.md": "\n".join(bg) + "\n", "治疗表.md": "\n".join(tx) + "\n"}


def _number(field: str, unit: str | None) -> str:
    if field == SEGMENTS:
        return (f"{SEGMENTS}：每段 {{{', '.join(SEGMENT_FIELDS)}}}（年龄按岁；至今 end_age_years 写 null；"
                f"intensity 按 {_cell(unit) or '这一项的单位'}）")
    if any(field in keys for keys in CARRIED.values()):
        return f"{field}：一个数（原文的写法照抄，不换算）"
    if field == "currently_active":     # t6d 6.4 第 2 条
        return f"{field}：true（就诊时仍在暴露）/ false（已戒断）；只在没写 {SEGMENTS} 时写"
    if field in TIME_COURSE_OWN:
        return (f"{field}：一个数（岁 / 年；{'已戒断的年数，> 0，不和 currently_active: true 同写' if field == 'quit_duration_years' else '开始的年龄，>= 0 且不大于就诊年龄'}）"
                f"；只在没写 {SEGMENTS} 时写")
    return f"{field}：一段时间 {{\"value\": 数, \"unit\": {' / '.join(TIME_UNITS)}}}"


def json_list(items) -> str:
    return json.dumps(list(items), ensure_ascii=False)
