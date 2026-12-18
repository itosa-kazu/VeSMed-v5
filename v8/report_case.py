"""「读到了什么、没用上什么」: a checked case as plain text (DESIGN_v8 §7 第 1 段).

What was read, by the model files' names (日本語 / English, the id after them): findings in time order with the
value and unit as written and the original's sentence; the reported background; the treatments.  Then what was
not used: entries refused by the shape check (which, why, the sentence), the original's sentences that
matched no name, as the extraction listed them, and the numbers taken but not read by the walk
(``background.not_used``: a time_course's pack_years).  The reading rules of ``case_io`` (day -> hours, lengths of
time) are printed with it.  Nothing here judges a value.
"""
from __future__ import annotations

import json
import math
from typing import Any

from .background import not_used
from .case_io import CaseInput, Refused
from .case_names import TIME_UNITS, Names


def _num(v: float) -> str:
    return f"{v:g}"


def _when(t_h: float | None) -> str:
    # 临时读法（卡 2a）：时刻不明所见在时刻栏印「时刻不明」，原文那几个字继续由下一行既有「（时刻原文：…）」原样印出；带时刻所见输出逐字节不变。
    if t_h is None:
        return "时刻不明"
    day = t_h / TIME_UNITS["day"]
    return f"{_num(t_h)} h（第 {_num(day)} 天）" if day == int(day) else f"{_num(t_h)} h"


def _value(v: Any) -> str:
    if isinstance(v, bool):
        return "有" if v else "没有（阴性所见）"
    return str(v)


def _quote(s: Any) -> str:
    return "「" + " ".join(str(s).split()) + "」"


def _entry(e: Any) -> str:
    return json.dumps(e, ensure_ascii=False, sort_keys=True, default=str)


def lines(ci: CaseInput, names: Names) -> list[str]:
    obs = {r.id: r for r in names.tables.observations}
    bg = {r.name: r for r in names.tables.background}
    tx = {r.id: r for r in names.tables.treatments}
    out = ["读到了什么、没用上什么", "",
           "时刻的读法：就诊那一刻 = 0 h，之前为负；写「第 d 天」的按 d × 24 h（就诊那天 = 第 0 天，同一钟点）；"
           "写了小时的照用。一段时间按 1 天 = 24 h、1 周 = 168 h、1 年 = 8766 h（约定 0.4）。",
           "就诊那一刻（原文）：" + (_quote(ci.t0_text) if ci.t0_text else "抽取没写"), ""]
    found = sorted(ci.findings, key=lambda f: (f.time_unknown, 0.0 if f.t_h is None else f.t_h, f.index))
    out.append(f"一、所见 {len(found)} 条（按时刻）")
    no_unit = []
    for f in found:
        r = obs[f.observation_id]
        unit = f" {f.unit}" if f.unit else ""
        if r.kind == "continuous" and f.unit is None:
            unit = f" （原文没写单位，按 {r.unit} 读）"
            no_unit.append(f.observation_id)
        written = f"；原文单位 {f.unit_text}" if f.unit_text and f.unit_text != f.unit else ""
        out.append(f"  {_when(f.t_h)}  {r.name_ja} / {r.name_en} [{r.id}]  {_value(f.value)}{unit}{written}")
        out.append(f"      ← {_quote(f.source)}" + (f"（时刻原文：{f.time_text}）" if f.time_text else ""))
    if no_unit:
        out.append(f"  没写单位、按主单位读的 {len(no_unit)} 条：{', '.join(no_unit)}")
    out += ["", "二、背景",
            "  就诊年龄：" + (f"{_num(ci.age_years)} 岁" + (f"  ← {_quote(ci.age_source)}" if ci.age_source else "")
                          if ci.age_years is not None else "原文没写（抽取没给）")]
    for b in sorted(ci.background, key=lambda b: b.name):
        r = bg[b.name]
        rest = [f"{k} = {_num(v)}" for k, v in sorted(b.reported.items()) if k not in ("present", "segments")]
        if "segments" in b.reported:
            rest.append("segments = " + _entry(b.reported["segments"]))
        said = ("有" if b.reported["present"] else "没有") + ("，" + "，".join(rest) if rest else "")
        said += f"（原文：{b.span_text}）" if b.span_text else ""
        out.append(f"  {r.name_ja} / {r.name_en} [{r.name}]：{said}  ← {_quote(b.source)}")
    left = len(names.tables.background) - len(ci.background)
    out.append(f"  没报告的背景 {left} 项：按模型文件的先验抽（约定 6.1）。")
    out += ["", f"三、治疗 {len(ci.treatments)} 条"]
    for t in sorted(ci.treatments, key=lambda t: (-math.inf if t.entry["start_h"] is None else t.entry["start_h"], t.index)):
        r, e = tx[t.entry["treatment_id"]], t.entry
        stop = "持续中（原文没说停）" if e["stop_h"] is None else f"{_num(e['stop_h'])} h 停"
        stop += "（stop_unreported：病历没写停药时刻）" if e.get("stop_unreported") is True else ""
        dose = (f"；剂量 {_num(e['dose'])} {e.get('dose_unit', r.dose_unit)}" if "dose" in e else
                f"；relative_dose {_num(e['relative_dose'])}" if "relative_dose" in e else
                "；没有剂量概念" if r.dose_unit is None else "；没给剂量，按标准剂量（约定 t6c 8 第 3 条）")
        dose += f"；剂量原文「{t.raw_dose_note}」" if t.raw_dose_note else ""
        begin = ("起始时刻原文没写（start_h: null，约定 t6c 8 第 2 条）" if e["start_h"] is None else
                 f"{_num(e['start_h'])} h 起")
        out.append(f"  {r.name_ja} / {r.name_en} [{r.id}]：{begin}，{stop}{dose}")
        out.append(f"      ← {_quote(t.source)}")
    out += ["", "四、没用上什么", f"  1. 核不过的 {len(ci.refused)} 条（哪条、为什么；原样留着，没改值）"]
    for r in ci.refused:
        out += refused_lines(r)
    out.append(f"  2. 对不上名字的原文 {len(ci.unmatched)} 条（抽取照列，没硬凑到相近的名字上）")
    for u in ci.unmatched:
        out.append(f"    - {u.get('what') or '?'}：{_quote(u.get('text'))}" + (f"（{u['reason']}）" if u.get("reason") else ""))
    carried = not_used(names.model.background, ci.reported(), ci.age_years)
    out.append(f"  3. 收下了、前推没读的数 {len(carried)} 条")
    out += [f"    - {line}" for line in carried]
    if ci.notes:
        out += ["", "附：读入时的记注"] + [f"  - {n}" for n in ci.notes]
    return out


def refused_lines(r: Refused) -> list[str]:
    where = r.section + (f"[{r.index}]" if r.index is not None else "")
    head = f"    - {where} {r.name}：" + "；".join(r.why)
    src = r.entry.get("source") if isinstance(r.entry, dict) else None
    return [head] + ([f"        ← {_quote(src)}"] if src else [f"        写的是 {_entry(r.entry)}"])


def text(ci: CaseInput, names: Names) -> str:
    return "\n".join(lines(ci, names)) + "\n"
