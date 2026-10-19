"""把病例 JSON（v5 旧格式或肝病小样格式）变成 Patient。

只做：axis_id → 词表项/派生标志；单位换算；定性值 → 0/1 或截断区间；暴露/动作读成结构化字段。
对不到词表的 axis_id 记进 Patient.unmapped（留给前台 LLM），不静默丢弃也不伪造数值。
不做任何医学推断。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from vocab.vocab import Vocab

from .schema import Action, Exposure, Observation, Patient

# 就诊时可排名的段落（lab_trajectories 放最前，同一天同一项以它为准）
RANKABLE_SECTIONS = (
    "lab_trajectories",
    "observations",
    "imaging",
    "microbiology",
    "course_observations",
    "clinical_course_events",
    "diagnostics",
    "physical_exam",
    "urinalysis",
    "labs",
    "serology",
    "virology",
    "presenting_symptoms",
    "early_course_observations",
    "cardiac_observations",
    "context_observations",
    "context_trajectories",
    "eeg",
    "early_non_culture_labs",
    "cardiac_workup",
    "complement_and_hemolysis_context",
    "neurologic_diagnostics",
    "imaging_findings",
    "additional_presentation_evidence",
)

POSITIVE_WORDS = {"present", "positive", "yes", "true", "detected", "abnormal", "elevated", "high", "high_grade_fever", "low_grade_fever", "reduced", "decreased", "increased"}
NEGATIVE_WORDS = {"absent", "negative", "no", "false", "not_detected", "normal", "none", "afebrile", "unremarkable"}
GRADE_STRINGS = {"negative": 0.0, "neg": 0.0, "trace": 0.5, "1+": 1.0, "2+": 2.0, "3+": 3.0, "4+": 4.0, "+": 1.0, "++": 2.0, "+++": 3.0, "++++": 4.0}
# 连续项的定性"低"：按低于 LLN 的截断区间计分（"decreased" 在 POSITIVE_WORDS 里是给二值项用的，如 decreased breath sounds = present）
LOW_WORDS = {"low", "reduced", "decreased", "depressed", "diminished", "below_normal", "subnormal"}
# 连续项的截断数值字符串：">300"、"<0.5"、"≥ 2"、"<=10"
_CENSOR_RE = re.compile(r"^\s*(>=|<=|>|<|≥|≤)\s*([0-9]*\.?[0-9]+)\s*$")


def _censored_number(value) -> tuple[str, float] | None:
    """'>300' → ('above', 300.0)；'<0.5' → ('below', 0.5)；其他 → None。"""
    if not isinstance(value, str):
        return None
    m = _CENSOR_RE.match(value)
    if not m:
        return None
    rule = "above" if m.group(1) in (">", ">=", "≥") else "below"
    return rule, float(m.group(2))


def _records(item, section):
    """一条记录 → [(axis_id, value, unit, day, source_text)]。"""
    out = []
    if not isinstance(item, dict) or item.get("use_in_ranking") is False:
        return out
    day = item.get("day", item.get("time_day"))
    src = item.get("source_text_value", "")
    if "axis_id" in item:
        if isinstance(item.get("observations"), list):
            for o in item["observations"]:
                if isinstance(o, dict):
                    out.append((item["axis_id"], o.get("value"), item.get("unit") or o.get("unit"), o.get("day", day), o.get("source_text_value", src)))
        else:
            out.append((item["axis_id"], item.get("value"), item.get("unit"), day, src))
    for m in item.get("mapped_axes") or []:
        if isinstance(m, dict) and "axis_id" in m:
            out.append((m["axis_id"], m.get("value"), m.get("unit"), m.get("day", day), m.get("source_text_value", src)))
    for a in item.get("mapped_axis_ids") or []:
        if isinstance(a, str):
            out.append((a, 1.0, None, day, src))
    if isinstance(item.get("mapped_axis_id"), str):
        out.append((item["mapped_axis_id"], item.get("value", 1.0), item.get("unit"), day, src))
    # 肝病小样格式的影像：{"biliary_duct_dilation": true/false}
    for key in ("biliary_duct_dilation",):
        if key in item and isinstance(item[key], bool):
            out.append((key, 1.0 if item[key] else 0.0, None, day, src))
    return out


def _qual(value) -> float | None:
    """定性字符串 → 1/0/None。"""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, str):
        v = value.strip().lower().replace(" ", "_")
        if v in POSITIVE_WORDS:
            return 1.0
        if v in NEGATIVE_WORDS:
            return 0.0
    return None


def parse_exposure_args(specs: list[str] | None) -> tuple[Exposure, ...]:
    out = []
    for s in specs or []:
        parts = s.split(":")
        if len(parts) != 3:
            raise ValueError(f"exposure spec must be drug:start_day:stop_day, got {s!r}")
        drug, start, stop = parts
        out.append(Exposure(drug, float(start), None if stop.lower() in ("none", "") else float(stop), source_text="cli"))
    return tuple(out)


def load_case(path: str | Path, vocab: Vocab, exposures: tuple[Exposure, ...] = (), now_day: float | None = None) -> Patient:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    snapshot = float(data.get("snapshot_day") or 0.0)
    numeric_seen: set[tuple[str, float]] = set()
    obs: list[Observation] = []
    pending_flags: list[tuple[str, float, float, str]] = []  # (flag, value, day, src)
    unmapped: set[str] = set()
    warnings: list[str] = []

    for sec in RANKABLE_SECTIONS:
        v = data.get(sec)
        if v is None:
            continue
        for item in (v if isinstance(v, list) else [v]):
            for axis_id, value, unit, day, src in _records(item, sec):
                d = float(day) if day is not None else snapshot
                r = vocab.resolve(axis_id)
                if r is None:
                    unmapped.add(axis_id)
                    continue
                kind, target = r
                if kind == "flag":
                    q = _qual(value)
                    if q is None and isinstance(value, (int, float)):
                        q = 1.0 if float(value) >= 0.5 else 0.0
                    if q is not None:
                        pending_flags.append((target, q, d, src))
                    continue
                it = vocab.items[target]
                if it.kind == "binary":
                    q = _qual(value)
                    if q is None and isinstance(value, (int, float)):
                        q = 1.0 if float(value) >= 0.5 else 0.0
                    if q is None:
                        warnings.append(f"{axis_id}: 无法解释的二值记录 {value!r}")
                        continue
                    if (target, d) in numeric_seen:
                        continue
                    numeric_seen.add((target, d))
                    obs.append(Observation(target, d, q, source_text=src))
                else:
                    if isinstance(value, str) and (it.unit or "").startswith("grade_") and value.strip().lower() in GRADE_STRINGS:
                        value = GRADE_STRINGS[value.strip().lower()]
                    if not isinstance(value, (int, float)) or isinstance(value, bool):
                        cen = _censored_number(value)
                        if cen is not None:
                            # ">300" / "<0.5"：只知道在阈值一侧，按截断区间计分（阈值先换算单位）
                            if (target, d) not in numeric_seen:
                                obs.append(Observation(target, d, None, censor=(cen[0], vocab.convert(target, cen[1], unit)), source_text=src))
                            continue
                        word = value.strip().lower().replace(" ", "_") if isinstance(value, str) else ""
                        q = _qual(value)
                        if word in LOW_WORDS:
                            # 连续项的"低"：低于 LLN；没有 LLN 的项（如 CRP）说"低"没有意义，跳过
                            if it.lln is not None:
                                pending_flags.append((f"__below__{target}", 1.0, d, src))
                            else:
                                warnings.append(f"{axis_id}: 定性'低'但该项无 LLN，跳过 {value!r}")
                        elif q is not None:
                            # 连续项只有定性记录：按"高于/低于健康范围"的截断处理
                            if q == 1.0 and it.uln is not None:
                                pending_flags.append((f"__above__{target}", 1.0, d, src))
                            elif q == 0.0 and it.healthy_range is not None:
                                pending_flags.append((f"__within__{target}", 1.0, d, src))
                        else:
                            warnings.append(f"{axis_id}: 非数值记录 {value!r} 跳过")
                        continue
                    if not vocab.knows_unit(target, unit):
                        warnings.append(f"{axis_id}: 未知单位 {unit!r}，按原值使用")
                    val = vocab.convert(target, float(value), unit)
                    if (target, d) in numeric_seen:
                        continue
                    numeric_seen.add((target, d))
                    obs.append(Observation(target, d, val, source_text=src))

    # 派生标志 → 截断观察（同一天已有数值的不再加，避免双算）
    for flag, q, d, src in pending_flags:
        if flag.startswith("__above__"):
            target = flag[len("__above__") :]
            if (target, d) in numeric_seen:
                continue
            obs.append(Observation(target, d, None, censor=("above", float(vocab.items[target].uln)), source_text=src))
            continue
        if flag.startswith("__below__"):
            target = flag[len("__below__") :]
            if (target, d) in numeric_seen:
                continue
            obs.append(Observation(target, d, None, censor=("below", float(vocab.items[target].lln)), source_text=src))
            continue
        if flag.startswith("__within__"):
            continue  # "正常"的定性记录：信息弱，先不计分
        f = vocab.flags[flag]
        if (f.from_item, d) in numeric_seen:
            continue
        rule = f.rule if q == 1.0 else ("above" if f.rule == "below" else "below")
        obs.append(Observation(f.from_item, d, None, censor=(rule, f.threshold), source_text=src))

    exps = list(exposures)
    for e in data.get("exposures", []):
        exps.append(Exposure(e["drug"], float(e["start_day"]), None if e.get("stop_day") is None else float(e["stop_day"]), e.get("source_text_value", "")))
    acts = [Action(a["action_id"], float(a["day"]), a.get("source_text_value", "")) for a in data.get("actions", []) if a.get("day") is not None]
    obs.sort(key=lambda o: (o.day, o.item))
    p = Patient(
        case_id=data.get("case_id", Path(path).stem),
        observations=tuple(obs),
        exposures=tuple(exps),
        actions=tuple(acts),
        now_day=now_day,
        unmapped=tuple(sorted(unmapped)),
    )
    p.__dict__["_warnings"] = warnings  # 调试用，不进入相等性比较
    return p
