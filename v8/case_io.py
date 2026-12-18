"""A case's structured result (what the extraction wrote) -> ``CaseInput``, checked for shape only.

The structured result is one JSON object:

    {"t0_text": the words of the original that place presentation (t0 = 0 h),
     "age_years": number or null, "age_source": the sentence,
     "findings":   [{"observation_id", "time": FINDING_TIME, "value", "unit", "unit_text", "source"}],
     "background": [{"name", "present": true / false, <the kind's WHEN field>: SPAN, "segments": [...],
                     "pack_years": number, <the kind's ξ field>: number, "source"}],
     "treatments": [{"treatment_id", "start": TIME or null, "stop": TIME or null, "dose", "dose_unit",
                     "relative_dose", "raw_dose_note", "stop_unreported", "route", "source"}],
     "unmatched":  [{"what", "text", "reason"}]}

    TIME = {"day": d} or {"hour": h}, with an optional "text" (the original's words for the moment)
    FINDING_TIME = TIME, or {"unknown": true, "text": "<原文>"} (findings only, t6r §9 rule 5 clause 2, line 828)
    SPAN = {"value": number, "unit": hour / day / week / year}

Reading (written here, applied literally, nothing else):
- TIME: hours from presentation.  {"hour": h} is h; {"day": d} is d x 24 h (day 0 = the day of presentation,
  the same clock time on day d).  Exactly one of the two.  On a finding (never on treatments or background),
  ``{"unknown": true, "text": "<原文>"}`` keeps ``Finding.t_h = None`` (``Finding.time_unknown == True``) without
  substituting any number.
- SPAN and segments: a WHEN field (``background.WHEN``) in its own unit (``case_names.WHEN_UNIT``: years or
  hours), the length taken at ``case_names.TIME_UNITS`` (约定 0.4: 1 year = 8766 h).  Segments and a
  time_course's ``pack_years`` (``background.CARRIED``, t6c 6.4 第 2 条) are passed as written
  (``background.check_reported`` checks them; ``background.one_item`` folds pack_years alone into the intensity;
  beside segments it is kept, not read: ``background.not_used``).
- a chronic_condition / past_event / subacute_state / recent_exposure entry may fix its ξ with a real number under
  the kind's own name (``background.XI``: severity, or intensity for recent_exposure; t6c 6.2); the other of the two
  names stops by name with the kind's own (which name for which kind is read from the prior's fields, see 6.1).
  Omitted, the prior draws it.  A disease's intensity is never read from a case (t6c 7.1): a name starting with
  ``disease`` (top-level key, background name, observation_id) stops by name.
- finding value by the observation's kind (§9): continuous a number, or "<x" / ">x" / "<" / ">" (§9 rule 2);
  binary true / false (false = the original says it is not there: a negative finding); ordinal one of the
  level names.  ``unit``: continuous only, the file's main unit, one of its ``alt_units``, or null when the
  original writes none (then ``likelihood.reading`` takes the main unit; listed as such).  The value is not
  converted here (``likelihood.reading`` does it with ``alt_units``).
- treatments (t6c §8 第 2 条): start null = start_h null (continuous only; ``treatment.unknown_start``), stop null
  = on to the end of the case; dose only in the treatment's dose_unit, or relative_dose instead; raw_dose_note and
  stop_unreported kept, not computed with.  The old name dose_text stops by name with the new one.  Spans of one
  treatment that overlap are summed and listed in ``notes`` (``treatment.read``).

Checks are of shape only: the name is in the table, the unit is one the file knows, the time reads, the value
is of the kind's type, ``source`` is there; then what ``likelihood.reading``, ``background.check_reported`` and
``treatment.one`` / ``treatment.read`` refuse.  An entry that fails is kept in ``CaseInput.refused`` with every
reason and the entry as written; nothing is dropped silently, no value is changed, nothing is added.  Whether a
value is plausible is not looked at.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import background, likelihood, treatment
from .case_names import SEGMENTS, TIME_UNITS, WHEN_UNIT, Names
from .observe import Observation

TOP = ("t0_text", "age_years", "age_source", "findings", "background", "treatments", "unmatched")
SECTIONS = ("findings", "background", "treatments", "unmatched")
FINDING = ("observation_id", "time", "value", "unit", "unit_text", "source")
BACKGROUND = ("name", "present", "source")
TREATMENT = ("treatment_id", "start", "stop", "dose", "dose_unit", "relative_dose", "raw_dose_note", "stop_unreported",
             "route", "source")
TX_PASSED = ("dose", "dose_unit", "relative_dose", "raw_dose_note", "stop_unreported", "route")   # into the entry as written
UNMATCHED = ("what", "text", "reason")
TIME_KEYS = ("day", "hour")
FINDING_TIME_KEYS = TIME_KEYS + ("unknown", "text")
SPAN_KEYS = ("value", "unit")
CENSORED = ("<", ">")
XI_NAMES = ("severity", "intensity")   # t6c 6.2: 「severity（或 intensity）」
DISEASE = "disease"                    # t6c 7.1: disease.intensity is not read from a case
DISEASE_WHY = "病的量不从病例读：disease.intensity 始终作为未观测潜变量沿先验推断（约定 t6c 7.1）"

# 病例各块读不进时的按名停常量与退出码（全仓只在这一处定义，别处一律引用）。
CASE_TOP_REFUSED = "CASE_TOP_REFUSED"
CASE_FINDING_REFUSED = "CASE_FINDING_REFUSED"
CASE_BACKGROUND_REFUSED = "CASE_BACKGROUND_REFUSED"
CASE_RX_REFUSED = "CASE_RX_REFUSED"
CASE_UNMATCHED_REFUSED = "CASE_UNMATCHED_REFUSED"
EXIT_CASE_REFUSED = 6

STOP_ORDER: tuple[tuple[str, str], ...] = (
    ("top", CASE_TOP_REFUSED),
    ("findings", CASE_FINDING_REFUSED),
    ("background", CASE_BACKGROUND_REFUSED),
    ("treatments", CASE_RX_REFUSED),
    ("unmatched", CASE_UNMATCHED_REFUSED),
)
STOP_BY_SECTION: dict[str, str] = dict(STOP_ORDER)
GENERAL_FIX_ADVICE = (
    "照上面的原因改这一条（字段名、单位、时刻或值的写法）；"
    "原文对不上检查表 / 背景表 / 治疗表的，挪进 unmatched（{what, text, reason}，不进计算）"
)


@dataclass(frozen=True)
class Finding:
    index: int                 # position in the structured result's findings
    observation_id: str
    t_h: float | None          # hours from presentation; None when time is {"unknown": true, "text": "<原文>"}
    value: Any                 # as written: number, "<x" / ">x" / "<" / ">", true / false, a level name
    unit: str | None           # the file's spelling; None: the original wrote none
    unit_text: str | None      # as the original writes it
    time_text: str | None
    source: str

    @property
    def time_unknown(self) -> bool:
        return self.t_h is None


@dataclass(frozen=True)
class BgItem:
    index: int
    name: str
    reported: dict             # as background.draw takes it: present, the WHEN field in its unit, segments
    span_text: str | None      # the SPAN as written ("10 year"), when there is one
    source: str


@dataclass(frozen=True)
class TxItem:
    index: int
    entry: dict                # as treatment.read takes it
    start_text: str | None
    stop_text: str | None
    raw_dose_note: str | None
    source: str


@dataclass(frozen=True)
class Refused:
    section: str               # top / findings / background / treatments / unmatched
    index: int | None
    name: str                  # the id / name written ("?" when none)
    why: tuple[str, ...]
    entry: Any                 # as written
    fields: tuple[str, ...] = ()


@dataclass
class CaseInput:
    t0_text: str | None = None
    age_years: float | None = None
    age_source: str | None = None
    findings: list[Finding] = field(default_factory=list)
    background: list[BgItem] = field(default_factory=list)
    treatments: list[TxItem] = field(default_factory=list)
    unmatched: list[dict] = field(default_factory=list)
    refused: list[Refused] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def readings(self, observations: Mapping[str, Observation]) -> list[tuple[Observation, float, Any, str | None]]:
        """``laplace_glue.Findings``' readings: (Observation, case hours, raw reading, unit or None)."""
        from . import laplace_glue
        laplace_glue.check_known_finding_times(self.findings)
        return [(observations[f.observation_id], f.t_h, f.value, f.unit) for f in self.findings]

    def reported(self) -> dict[str, dict]:
        """The reported background, as ``background.draw`` / ``ensemble.walk`` take it."""
        return {b.name: dict(b.reported) for b in self.background}

    def treatment_entries(self) -> list[dict]:
        """The treatments, as ``treatment.read`` takes them."""
        return [dict(t.entry) for t in self.treatments]

    def counts(self) -> dict[str, int]:
        named = {s: sum(1 for r in self.refused if r.section == s) for s in ("findings", "background", "treatments")}
        return {"findings": len(self.findings), "background": len(self.background),
                "treatments": len(self.treatments), "refused_findings": named["findings"],
                "refused_background": named["background"], "refused_treatments": named["treatments"],
                "refused_other": len(self.refused) - sum(named.values()), "unmatched": len(self.unmatched)}


# ------------------------------------------------------------------ pieces ---

def finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def text(v: Any) -> bool:
    return isinstance(v, str) and v.strip() != ""


def unknown_keys(e: Mapping, allowed: tuple[str, ...]) -> list[str]:
    # 临时读法（卡 15）：病例条目里多出认不出的字段，和约定写了的一样按名停。
    return [f"认不出的字段 {k!r}（能写：{', '.join(allowed)}）" for k in sorted(e, key=str) if k not in allowed]


def _dedup_fields(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(x) for x in items if x))


def read_time(t: Any, what: str) -> tuple[float | None, str | None, list[str]]:
    """TIME (treatments, never unknown) -> (hours from presentation, its text, reasons)."""
    if not isinstance(t, Mapping):
        return None, None, [f"{what} 要写成 {{\"day\": d}} 或 {{\"hour\": h}}，写的是 {t!r}"]
    why = unknown_keys(t, TIME_KEYS + ("text",))
    said = [k for k in TIME_KEYS if k in t]
    words = t.get("text") if isinstance(t.get("text"), str) else None
    if "unknown" in t:
        why.append(f"{what} 不认 unknown（时刻不明只限所见；治疗须有明确时刻或按第 8 节写 null，约定第 9 节细则 5）")
    elif len(said) != 1:
        why.append(f"{what} 里 day 和 hour 要写且只写一个，写的是 {t!r}")
    elif not finite(t[said[0]]):
        why.append(f"{what}.{said[0]} 要一个有限的数，写的是 {t[said[0]]!r}")
    if why:
        return None, words, why
    k = said[0]
    return float(t[k]) * (TIME_UNITS["day"] if k == "day" else TIME_UNITS["hour"]), words, []


def read_finding_time(t: Any, what: str = "time") -> tuple[float | None, bool, str | None, list[str]]:
    """FINDING_TIME -> (hours from presentation or None when unknown, is_unknown, its text, reasons)."""
    if not isinstance(t, Mapping):
        return None, False, None, [
            f"{what} 要写成 {{\"day\": d}} 或 {{\"hour\": h}}（时刻不明写 {{\"unknown\": true, \"text\": \"<原文>\"}}），写的是 {t!r}"
        ]
    why = unknown_keys(t, FINDING_TIME_KEYS)
    said = [k for k in TIME_KEYS if k in t]
    if "unknown" in t:
        u_val = t["unknown"]
        if u_val is not True:
            why.append(f"{what}.unknown 只认 true，写的是 {u_val!r}")
        if said:
            why.append(f"{what} 里 unknown 不能和 {' / '.join(said)} 同写，写的是 {t!r}")
        # 临时读法（卡 2a）：约定第 9 节细则 5 第 2 款（828 行）要求写 "text": "<原文>"，未单列空串、全空白、null 或非字符串；
        # 与 source / unmatched.text 同口径（text(v)），缺 text 或非有效非空白字符串一律按 CASE_FINDING_REFUSED 拒收。
        if "text" not in t:
            why.append(f"{what} 写 unknown: true 时缺 text（原文那几个字），写的是 {t!r}")
        elif not text(t["text"]):
            why.append(f"{what}.text 要写非空原文字符串，写的是 {t['text']!r}")
        words = t.get("text") if isinstance(t.get("text"), str) else None
        if why:
            return None, False, words, why
        return None, True, t["text"], []
    words = t.get("text") if isinstance(t.get("text"), str) else None
    if len(said) != 1:
        why.append(
            f"{what} 里 day 和 hour 要写且只写一个（时刻不明写 {{\"unknown\": true, \"text\": \"<原文>\"}}），写的是 {t!r}"
        )
    elif not finite(t[said[0]]):
        why.append(f"{what}.{said[0]} 要一个有限的数，写的是 {t[said[0]]!r}")
    if why:
        return None, False, words, why
    k = said[0]
    return float(t[k]) * (TIME_UNITS["day"] if k == "day" else TIME_UNITS["hour"]), False, words, []


def read_span(s: Any, field_name: str) -> tuple[float | None, str | None, list[str]]:
    """SPAN -> (the number in the field's own unit, as written, reasons)."""
    if not isinstance(s, Mapping):
        return None, None, [f"{field_name} 要写成 {{\"value\": 数, \"unit\": {' / '.join(TIME_UNITS)}}}，写的是 {s!r}"]
    why = unknown_keys(s, SPAN_KEYS)
    if "unknown" in s:
        why.append(f"{field_name} 不认 unknown（时刻不明只限所见；背景须有明确时长或省略按先验，约定第 9 节细则 5）")
        return None, None, why
    value, unit = s.get("value"), s.get("unit")
    if not finite(value):
        why.append(f"{field_name}.value 要一个有限的数，写的是 {value!r}")
    if unit not in TIME_UNITS:
        why.append(f"{field_name}.unit 要是 {' / '.join(TIME_UNITS)} 之一，写的是 {unit!r}（别的单位约定没写换算）")
    if why:
        return None, None, why
    hours = float(value) * TIME_UNITS[unit]
    return hours / TIME_UNITS[WHEN_UNIT[field_name]], f"{value:g} {unit}", []


# ---------------------------------------------------------------- sections ---

def one_finding(k: int, e: Any, names: Names, out: CaseInput) -> None:
    # 临时读法（卡 15）：所见条目不是映射、检查表里没有的名字、缺 source 或时刻与值形状读不进，和约定写了的一样按名停。
    if not isinstance(e, Mapping):
        out.refused.append(Refused("findings", k, "?", ("每条所见要写成映射",), e))
        return
    oid = e.get("observation_id")
    bad_fields = [str(fk) for fk in sorted(e, key=str) if fk not in FINDING]
    why = unknown_keys(e, FINDING)
    o = names.observations.entries.get(oid) if isinstance(oid, str) else None
    if o is None and isinstance(oid, str) and oid.startswith(DISEASE):
        why.append(DISEASE_WHY)
        bad_fields.append("observation_id")
    elif o is None:
        why.append(f"检查表里没有 observation_id {oid!r}")
        bad_fields.append("observation_id")
    if not text(e.get("source")):
        why.append("没写出处（source：原文那一句）")
        bad_fields.append("source")
    t_h, _, words, bad = read_finding_time(e.get("time"), "time")
    if bad:
        why += bad
        bad_fields.append("time")
    if "value" not in e:
        why.append("没写 value")
        bad_fields.append("value")
    value, unit = e.get("value"), e.get("unit")
    if o is not None and "value" in e:
        shape_why = value_shape(o, value, unit)
        why += shape_why
        bad_fields += _value_bad_fields(o, value, unit)
    if o is not None and not why:
        try:
            likelihood.reading(o, value, unit)
        except ValueError as err:
            why.append(str(err))
            bad_fields.append("value")
    if why:
        out.refused.append(
            Refused("findings", k, str(oid) if oid is not None else "?", tuple(why), e, _dedup_fields(bad_fields))
        )
        return
    unit_text = e.get("unit_text") if isinstance(e.get("unit_text"), str) else None
    out.findings.append(Finding(k, oid, t_h, value, unit, unit_text, words, e["source"]))


def _value_bad_fields(o: Observation, value: Any, unit: Any) -> list[str]:
    fields: list[str] = []
    if o.kind == "continuous":
        censored = isinstance(value, str) and value.strip()[:1] in CENSORED
        if not (finite(value) or censored):
            fields.append("value")
        known = (o.unit,) + tuple(u for u, _, _ in o.alt_units)
        if unit is not None and unit not in known:
            fields.append("unit")
    else:
        if o.kind == "binary" and not isinstance(value, bool):
            fields.append("value")
        if o.kind == "ordinal" and value not in o.levels:
            fields.append("value")
        if unit is not None:
            fields.append("unit")
    return fields


def value_shape(o: Observation, value: Any, unit: Any) -> list[str]:
    why = []
    if o.kind == "continuous":
        censored = isinstance(value, str) and value.strip()[:1] in CENSORED
        if not (finite(value) or censored):
            why.append(f"{o.id} 是连续检查：value 要一个数，或 \"<x\" / \">x\"，写的是 {value!r}")
        known = (o.unit,) + tuple(u for u, _, _ in o.alt_units)
        # 写法约定 第 9 节第 1 条（807 行）：写了 unit 但既不是主单位也不在 alt_units，停下报错
        if unit is not None and unit not in known:
            why.append(f"单位 {unit!r} 认不得（{o.id} 认 {' / '.join(known)}；程序不换别的单位）")
    else:
        if o.kind == "binary" and not isinstance(value, bool):
            why.append(f"{o.id} 是有无检查：value 要 true / false，写的是 {value!r}")
        if o.kind == "ordinal" and value not in o.levels:
            why.append(f"{o.id} 是等级检查：value 要是 {json.dumps(list(o.levels), ensure_ascii=False)} 之一，写的是 {value!r}")
        if unit is not None:
            why.append(f"{o.id} 是{'有无' if o.kind == 'binary' else '等级'}检查，不带单位，写的是 {unit!r}")
    return why


def _bg_problem_fields(name: str, reported: Mapping[str, Any], where: str) -> list[str]:
    prefix = f"{name}."
    if where.startswith(prefix):
        return [where[len(prefix):].split("[", 1)[0]]
    if where == name:
        if reported.get("present") is False and len(reported) > 1:
            return ["present"] + [str(fk) for fk in reported if fk != "present"]
        own_in = [fk for fk in background.TIME_COURSE_OWN if fk in reported]
        if own_in and SEGMENTS in reported:
            return list(own_in) + [SEGMENTS]
        if reported.get("currently_active") is True and "quit_duration_years" in reported:
            return ["currently_active", "quit_duration_years"]
    return []


def one_background(k: int, e: Any, names: Names, out: CaseInput, seen: dict[str, int]) -> None:
    # 临时读法（卡 15）：背景条目不是映射、背景表里没有的名字、缺 source、重复上报或字段形状读不进，和约定写了的一样按名停。
    if not isinstance(e, Mapping):
        out.refused.append(Refused("background", k, "?", ("每条背景要写成映射",), e))
        return
    name = e.get("name")
    inp = names.model.background.inputs.get(name) if isinstance(name, str) else None
    when = background.WHEN.get(inp.kind) if inp is not None else None
    carried = background.CARRIED.get(inp.kind, ()) if inp is not None else ()
    xi = background.XI.get(inp.kind) if inp is not None else None
    own = background.TIME_COURSE_OWN if inp is not None and inp.kind == "time_course" else ()   # t6d 6.4 第 2 条
    allowed = BACKGROUND + ((when,) if when else ()) + ((SEGMENTS,) if inp is not None and inp.kind == "time_course" else ()) \
        + carried + own + ((xi,) if xi else ())
    extra_keys = [str(fk) for fk in sorted(e, key=str) if fk not in allowed] if inp is not None else []
    bad_fields = list(extra_keys)
    why = unknown_keys(e, allowed) if inp is not None else []
    if xi:
        why = [f"{inp.kind} 的 ξ 写在 {xi}（约定 t6c 6.2 写「severity（或 intensity）」，这一类先验里叫 {xi}），写的是 {k}"
               if k in XI_NAMES else w for k, w in zip(sorted((k for k in e if k not in allowed), key=str), why)]
    if inp is None and isinstance(name, str) and name.startswith(DISEASE):
        why.append(DISEASE_WHY)
        bad_fields.append("name")
    elif inp is None:
        why.append(f"背景表里没有 name {name!r}")
        bad_fields.append("name")
    if not text(e.get("source")):
        why.append("没写出处（source：原文那一句）")
        bad_fields.append("source")
    if not isinstance(e.get("present"), bool):
        why.append(f"present 要 true / false，写的是 {e.get('present')!r}")
        bad_fields.append("present")
    if inp is not None and seen.get(name, 0) > 1:
        why.append(f"{name} 写了 {seen[name]} 遍：同一个背景只能报一次")
        bad_fields.append("name")
    reported, span_text = {"present": e.get("present")}, None
    if when and when in e:
        value, span_text, bad = read_span(e[when], when)
        if bad:
            why += bad
            bad_fields.append(when)
        reported[when] = value
    if SEGMENTS in e and inp is not None and inp.kind == "time_course":
        reported[SEGMENTS] = e[SEGMENTS]
    for key in carried + own + ((xi,) if xi else ()):   # pack_years, t6d's own, ξ: as written; background.check_reported checks
        if key in e:
            reported[key] = e[key]
    if inp is not None and not why:
        for p in background.check_reported(names.model.background, {name: reported}, out.age_years):
            why.append(p.message if p.where == name else f"{p.where}: {p.message}")
            bad_fields += _bg_problem_fields(name, reported, p.where)
    if why:
        out.refused.append(
            Refused("background", k, str(name) if name is not None else "?", tuple(why), e, _dedup_fields(bad_fields))
        )
        return
    out.background.append(BgItem(k, name, reported, span_text, e["source"]))


def one_treatment(k: int, e: Any, names: Names, out: CaseInput, notes: list[str]) -> None:
    # 临时读法（卡 15）：治疗条目不是映射、写了改名前的旧字段名、缺 source、治疗表里没有的名字或起止时刻读不进，和约定写了的一样按名停。
    if not isinstance(e, Mapping):
        out.refused.append(Refused("treatments", k, "?", ("每条治疗要写成映射",), e))
        return
    tid = e.get("treatment_id")
    extra_keys = [str(fk) for fk in sorted(e, key=str) if fk not in TREATMENT]
    bad_fields = list(extra_keys)
    why = [f"字段 {fk!r} 约定 t6c 8 第 2 条不再写，现在叫 {treatment.RENAMED[fk]}" if fk in treatment.RENAMED else w
           for fk, w in zip(sorted((fk for fk in e if fk not in TREATMENT), key=str), unknown_keys(e, TREATMENT))]
    if not text(e.get("source")):
        why.append("没写出处（source：原文那一句）")
        bad_fields.append("source")
    start, start_text = None, None
    if "start" not in e:
        why.append("没写 start（原文没写起始时刻的常用薬写 null：约定 t6c 8 第 2 条）")
        bad_fields.append("start")
    elif e["start"] is not None:
        start, start_text, bad = read_time(e["start"], "start")
        if bad:
            why += bad
            bad_fields.append("start")
    stop, stop_text = None, None
    if e.get("stop") is not None:
        stop, stop_text, bad = read_time(e["stop"], "stop")
        if bad:
            why += bad
            bad_fields.append("stop")
    if "stop" not in e:
        why.append("没写 stop（停了写时刻，原文没说停写 null：约定 8 第 2 条 null = 持续中）")
        bad_fields.append("stop")
    entry = {"treatment_id": tid, "start_h": start, "stop_h": stop}
    for key in TX_PASSED:
        if e.get(key) is not None:
            entry[key] = e[key]
    if not why:
        # 写法约定 第 8 节第 2 条（727 行起）：dose_unit 不一致、stop_unreported: true 配数值 stop_h、relative_dose 用错地方等在 treatment.one 判停
        where_prefix = f"treatments[{k}]."
        for p in treatment.one(names.model.treatments, entry, f"treatments[{k}]", notes,
                               out.age_years, reference_age(names))[1]:
            why.append(p.message)
            if p.where.startswith(where_prefix):
                sub = p.where[len(where_prefix):]
                bad_fields.append({"start_h": "start", "stop_h": "stop"}.get(sub, sub))
    if why:
        out.refused.append(
            Refused("treatments", k, str(tid) if tid is not None else "?", tuple(why), e, _dedup_fields(bad_fields))
        )
        return
    out.treatments.append(TxItem(k, entry, start_text, stop_text, entry.get("raw_dose_note"), e["source"]))


def reference_age(names: Names) -> float | None:
    """The model's reference_age_years when it is one value (else None: start_h null then stops by name)."""
    ages = sorted({a for a, _ in names.model.loaded.schema.reference_ages})
    return float(ages[0]) if len(ages) == 1 else None


def overlaps(names: Names, out: CaseInput) -> None:
    """``treatment.read`` over the whole case: spans of one treatment that overlap are summed (t6c §8 第 2 / 3 条)
    and listed in ``notes``; anything else it finds (not expected after the per-entry check) also goes there."""
    plan, problems = treatment.read(names.model.treatments, out.treatment_entries(), out.age_years,
                                    reference_age(names))
    out.notes += [f"治疗重叠：{line}" for line in plan.overlaps] + [p.text() for p in problems]


# -------------------------------------------------------------------- read ---

def read(raw: Any, names: Names) -> CaseInput:
    """The structured result -> CaseInput; every entry either taken or refused with its reasons."""
    out = CaseInput()
    # 临时读法（卡 15）：顶层不是 JSON 对象、多出认不出的顶层字段、各块不是列表或年龄不是有限数，和约定写了的一样按名停。
    if not isinstance(raw, Mapping):
        out.refused.append(Refused("top", None, "?", ("整个结果要是一个 JSON 对象",), raw))
        return out
    for key in sorted((k for k in raw if k not in TOP), key=str):
        out.refused.append(
            Refused(
                "top",
                None,
                str(key),
                (DISEASE_WHY if str(key).startswith(DISEASE) else f"认不出的字段（能写：{', '.join(TOP)}）",),
                raw[key],
                (str(key),),
            )
        )
    for key in SECTIONS:
        if not isinstance(raw.get(key, []), list):
            out.refused.append(Refused("top", None, key, ("要是一个列表",), raw[key], (key,)))
    out.t0_text = raw.get("t0_text") if isinstance(raw.get("t0_text"), str) else None
    age = raw.get("age_years")
    if age is not None and not finite(age):
        out.refused.append(
            Refused("top", None, "age_years", (f"要一个有限的数或 null，写的是 {age!r}",), age, ("age_years",))
        )
    elif age is not None and not age > 0:     # 写法约定 6.4 第 1 条（555 行，t6d / q6 第 10 条）：就诊年龄缺或 <= 0 停下报错
        out.refused.append(
            Refused(
                "top",
                None,
                "age_years",
                (f"要 > 0，写的是 {age!r}（约定 t6d 6.4 第 1 条：就诊年龄缺或 <= 0 停下报错）",),
                age,
                ("age_years",),
            )
        )
    elif age is not None:
        out.age_years = float(age)
        out.age_source = raw.get("age_source") if isinstance(raw.get("age_source"), str) else None
    section = lambda key: raw.get(key) if isinstance(raw.get(key), list) else []   # noqa: E731
    for k, e in enumerate(section("findings")):
        one_finding(k, e, names, out)
    seen: dict[str, int] = {}
    for e in section("background"):
        if isinstance(e, Mapping) and isinstance(e.get("name"), str):
            seen[e["name"]] = seen.get(e["name"], 0) + 1
    for k, e in enumerate(section("background")):
        one_background(k, e, names, out, seen)
    for k, e in enumerate(section("treatments")):
        one_treatment(k, e, names, out, out.notes)
    overlaps(names, out)
    # 临时读法（卡 15）：unmatched 条目形状不对或多出认不出的字段不再只进 notes 丢掉字段，和约定写了的一样进 refused 按名停。
    for k, e in enumerate(section("unmatched")):
        if not isinstance(e, Mapping):
            out.refused.append(
                Refused("unmatched", k, "?", ("对不上名字的一条要写成 {what, text, reason}，text 是原文",), e)
            )
            continue
        extra_keys = [str(fk) for fk in sorted(e, key=str) if fk not in UNMATCHED]
        why = unknown_keys(e, UNMATCHED)
        bad_fields = list(extra_keys)
        if not text(e.get("text")):
            why.append("对不上名字的一条要写成 {what, text, reason}，text 是原文")
            bad_fields.append("text")
        if why:
            uname = e["what"].strip() if isinstance(e.get("what"), str) and e["what"].strip() else "?"
            out.refused.append(Refused("unmatched", k, uname, tuple(why), e, _dedup_fields(bad_fields)))
        else:
            out.unmatched.append({key: e.get(key) for key in UNMATCHED})
    return out


# --------------------------------------------------------------- case stop ---

@dataclass(frozen=True)
class CaseStop:
    stop_names: tuple[str, ...]
    section_counts: dict[str, int]
    stop_counts: dict[str, int]
    items: tuple[dict[str, Any], ...]
    words: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stop_names": list(self.stop_names),
            "section_counts": dict(self.section_counts),
            "items": [
                {
                    "section": it["section"],
                    "stop_name": it["stop_name"],
                    "index": it["index"],
                    "name": it["name"],
                    "fields": list(it["fields"]),
                    "why": list(it["why"]),
                }
                for it in self.items
            ],
        }


def _refused_fields(r: Refused) -> tuple[str, ...]:
    if r.fields:
        return r.fields
    if r.section == "treatments" and isinstance(r.entry, Mapping):
        return tuple(str(k) for k in sorted(r.entry, key=str) if k in treatment.RENAMED)
    return ()


def _how_to_fix(r: Refused, fields: tuple[str, ...]) -> str:
    renamed = [f for f in fields if r.section == "treatments" and f in treatment.RENAMED]
    if not renamed:
        return GENERAL_FIX_ADVICE
    parts = [f"把字段 `{old}` 改名为 `{treatment.RENAMED[old]}`，值原样不动" for old in renamed]
    has_other = any(f not in treatment.RENAMED for f in fields) or len(r.why) > len(renamed)
    if has_other:
        parts.append(GENERAL_FIX_ADVICE)
    return "；".join(parts)


def case_stop(ci: CaseInput) -> CaseStop | None:
    """Return None when ``ci.refused`` is empty; otherwise build the named case stop (never quoting ``source``)."""
    # 临时读法（卡 15）：只要 CaseInput.refused 非空，新路和旧路都在读病例那一步按块名停（退出码 6），不设跳过开关。
    if not ci.refused:
        return None
    rank = {sec: i for i, (sec, _) in enumerate(STOP_ORDER)}
    ordered = [
        r for _, r in sorted(
            enumerate(ci.refused),
            key=lambda pair: (rank.get(pair[1].section, len(STOP_ORDER)), pair[0]),
        )
    ]
    stop_names_list: list[str] = []
    section_counts: dict[str, int] = {}
    stop_counts: dict[str, int] = {}
    for sec, sname in STOP_ORDER:
        cnt = sum(1 for r in ordered if r.section == sec)
        if cnt > 0:
            stop_names_list.append(sname)
            section_counts[sec] = cnt
            stop_counts[sname] = cnt
    items: list[dict[str, Any]] = []
    lines = [
        "病例有读不进的条目，按名停（"
        + "、".join(f"{sn} {stop_counts[sn]} 条" for sn in stop_names_list)
        + "）："
    ]
    for r in ordered:
        sname = STOP_BY_SECTION[r.section]
        fields = _refused_fields(r)
        where = f"{r.section}[{r.index}]" if r.index is not None else r.section
        field_part = f"；字段：{', '.join(fields)}" if fields else ""
        why_part = "；".join(r.why)
        fix_part = _how_to_fix(r, fields)
        lines.append(f"- {sname} {where} {r.name}{field_part}；原因：{why_part}；下一步：{fix_part}")
        items.append({
            "section": r.section,
            "stop_name": sname,
            "index": r.index,
            "name": r.name,
            "fields": list(fields),
            "why": list(r.why),
        })
    return CaseStop(
        stop_names=tuple(stop_names_list),
        section_counts=section_counts,
        stop_counts=stop_counts,
        items=tuple(items),
        words="\n".join(lines),
    )


def read_file(path: Path, names: Names) -> tuple[CaseInput | None, str | None]:
    """The structured result file -> (CaseInput, None), or (None, why it could not be parsed)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        return None, f"{type(err).__name__}: {err}"
    return read(raw, names), None
