"""Read and check the ``treatments`` section of the files under ``treatments/`` (写法约定 t5c §8).

A treatments file has four top-level sections: ``module_id``, ``treatments``,
``variables_written`` and ``fluxes`` (no ``variables:``; every ``rx.*`` cell is
declared in ``patient_schema/11``).  Its ``fluxes`` and ``variables_written`` are
checked and compiled by ``flux_schema`` / ``flux_compile`` like any mechanism
file's: they read ``rx.*`` cells, other cells and ``input.<treatment_id>``, and
go into the same right-hand side and the same analytic Jacobian.

Each entry of ``treatments`` is read into a ``Treatment``: the input it opens
(``input.<treatment_id>``), its mode (``continuous`` / ``pulse_and_hold``), its
default route, and how a dose enters (§8 第 2 条: on = dose / standard_dose.default;
a treatment without a dose concept writes neither ``dose_unit`` nor
``standard_dose`` and is 1.0 when on).  ``pulse_duration_h`` is written for
``pulse_and_hold`` only.  Field names and rules are the convention's; nothing is
defaulted beyond what it states.  All problems at once, ``file:line: where: what``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .background_schema import BackgroundSchema, BgReader, Dist
from .flux_schema import TREATMENT_DIR, FluxSchema
from .names import Place, closest
from .problems import Problem
from .schema import Schema, describe
from .yaml_load import Tree, YMap, YSeq, where_join

TREATMENT_FIELDS = ("treatment_id", "name_ja", "name_en", "mode", "default_route", "dose_unit", "standard_dose",
                    "pulse_duration_h")                                   # 约定 8 示例
REQUIRED = ("treatment_id", "name_ja", "name_en", "mode", "default_route")
MODES = ("continuous", "pulse_and_hold")                                  # 约定 8 第 3 条
ROUTES = ("iv", "po", "im", "inhaled", "sc", "procedure")                 # 约定 8 示例 default_route 注
DOSE_FIELDS = ("default", "prior")                                        # 约定 8 示例 standard_dose
ID = re.compile(r"^[a-z0-9_]+(?:\.[a-z0-9_]+)*$")                         # 约定 0.2: input.<treatment_id> is a name
INPUT = "input."                                                          # 约定 0.2


@dataclass(frozen=True)
class Treatment:
    treatment_id: str
    name_ja: str
    name_en: str
    mode: str                        # continuous / pulse_and_hold
    default_route: str
    dose_unit: str | None            # None: no dose concept (then standard_dose is None too)
    standard_dose: float | None      # standard_dose.default: input = dose / this while on
    prior: Dist | None               # standard_dose.prior
    pulse_duration_h: float | None   # pulse_and_hold only
    place: Place

    @property
    def input(self) -> str:
        return INPUT + self.treatment_id


@dataclass
class TreatmentSchema:
    treatments: dict[str, Treatment] = field(default_factory=dict)   # treatment_id -> Treatment
    problems: list[Problem] = field(default_factory=list)
    config: object = None      # model_config.Config, set by background_schema.load (§8 第 2 条 reads it; 约定 0.1)

    def by_input(self) -> dict[str, Treatment]:
        return {t.input: t for t in self.treatments.values()}


class TxReader(BgReader):
    """flux_schema's field readers (numbers, choices, unknown fields) and background_schema's distribution reader."""

    def __init__(self, s: Schema, sink: FluxSchema, file: str):
        super().__init__(s, sink, file, BackgroundSchema(), set())

    def text(self, m: YMap, key: str, where: str) -> str | None:
        if key not in m:
            return None
        v = m[key]
        if isinstance(v, str) and v.strip():
            return v
        self.report(m.key_lines[key], where_join(where, key), f"要一段非空的文字，读到的是{describe(v)}")
        return None

    def treatment(self, item: Any, where: str) -> Treatment | None:
        self.bad = False
        m = self.mapping(item, None, where, "每种治疗")
        if m is None:
            return None
        self.unknown_fields(m, where, TREATMENT_FIELDS)
        self.need(m, where, REQUIRED)
        tid = self.text(m, "treatment_id", where)
        if tid is not None and not ID.match(tid):
            self.report(m.key_lines["treatment_id"], where_join(where, "treatment_id"),
                        f"treatment_id {tid!r} 不合约定 0.2（小写英文字母、数字、下划线、点；它要拼成 input.{tid}）")
        name_ja, name_en = self.text(m, "name_ja", where), self.text(m, "name_en", where)
        mode = self.choice(m, "mode", where, MODES, "") if "mode" in m else None
        route = self.choice(m, "default_route", where, ROUTES, "") if "default_route" in m else None
        unit, dose, prior = self.dose(m, where)
        pulse = self.number(m, "pulse_duration_h", where, None) if "pulse_duration_h" in m else None
        if mode == "pulse_and_hold" and "pulse_duration_h" not in m:
            self.report(m.line, where, "mode: pulse_and_hold 要写 pulse_duration_h（约定 8 第 3 条：在 "
                                       "[start_h, start_h + pulse_duration_h] 触发短脉冲）")
        if pulse is not None and not pulse > 0:
            self.report(m.key_lines["pulse_duration_h"], where_join(where, "pulse_duration_h"),
                        f"pulse_duration_h 是脉冲的时长，要 > 0，读到的是 {pulse!r}")
        if mode == "continuous" and "pulse_duration_h" in m:
            self.report(m.key_lines["pulse_duration_h"], where_join(where, "pulse_duration_h"),
                        "pulse_duration_h 仅 mode: pulse_and_hold 时填写（约定 8 示例注），这里是 continuous")
        if self.bad or None in (tid, name_ja, name_en, mode, route):
            return None
        return Treatment(tid, name_ja, name_en, mode, route, unit, dose, prior, pulse, Place(self.file, m.line, where))

    def dose(self, m: YMap, where: str) -> tuple[str | None, float | None, Dist | None]:
        """dose_unit and standard_dose: both or neither (约定 8 示例注：无剂量概念的处置省略 dose_unit 与 standard_dose)."""
        has_unit, has_dose = "dose_unit" in m, "standard_dose" in m
        if has_unit != has_dose:
            key = "dose_unit" if has_unit else "standard_dose"
            other = "standard_dose" if has_unit else "dose_unit"
            self.report(m.key_lines[key], where_join(where, key),
                        f"写了 {key} 却没写 {other}（约定 8：有剂量概念的两个都写，没有的两个都省略）")
            return None, None, None
        if not has_unit:
            return None, None, None
        unit = self.text(m, "dose_unit", where)
        here = where_join(where, "standard_dose")
        sd = self.mapping(m["standard_dose"], m.key_lines["standard_dose"], here, "standard_dose ")
        if sd is None:
            return unit, None, None
        self.unknown_fields(sd, here, DOSE_FIELDS)
        self.need(sd, here, DOSE_FIELDS)
        default = self.number(sd, "default", here, None) if "default" in sd else None
        if default is not None and not default > 0:
            self.report(sd.key_lines["default"], where_join(here, "default"),
                        f"standard_dose.default 要 > 0（约定 8 第 2 条：开启时 input = 实际剂量 / 它），读到的是 {default!r}")
        prior = self.dist(sd["prior"], sd.key_lines["prior"], where_join(here, "prior")) if "prior" in sd else None
        return unit, default, prior


def in_treatment_dir(display: str) -> bool:
    return f"/{TREATMENT_DIR}/" in f"/{display}"


def check_treatments(tree: Tree, s: Schema, fs: FluxSchema) -> TreatmentSchema:
    """Every ``treatments`` entry of every file; all problems at once."""
    tx = TreatmentSchema()
    sink = FluxSchema(inputs=dict(fs.inputs), derived=dict(fs.derived))
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap) or "treatments" not in doc:
            continue
        r = TxReader(s, sink, display)
        if not in_treatment_dir(display):
            r.report(doc.key_lines["treatments"], "treatments", f"treatments 要写在 {TREATMENT_DIR}/ 里（约定 0.1、8）")
        seq = doc["treatments"]
        if not isinstance(seq, YSeq):
            r.report(doc.key_lines["treatments"], "treatments", f"要写成列表，读到的是{describe(seq)}")
            continue
        for i, item in enumerate(seq):
            got = r.treatment(item, where_join("treatments", i))
            if got is not None:
                register(tx, s, r, got, item)
    tx.problems.extend(sink.problems)
    return tx


def register(tx: TreatmentSchema, s: Schema, r: TxReader, got: Treatment, item: YMap) -> None:
    """One name per thing (约定 0.2): a treatment_id once; input.<id> not also a cell, derived or background name."""
    line, where = item.key_lines["treatment_id"], where_join(got.place.where, "treatment_id")
    other = tx.treatments.get(got.treatment_id)
    if other is not None:
        r.report(line, where, f"treatment_id {got.treatment_id} 重复（另一处在 {other.place.text()}）")
        return
    entry = s.names.entry(got.input)
    if entry is not None:
        r.report(line, where, f"input.{got.treatment_id} 和 {entry.place.text()} 的名字重了")
        return
    tx.treatments[got.treatment_id] = got


def closest_treatment(tx: TreatmentSchema, name: str) -> str | None:
    return closest(name, sorted(tx.treatments))
