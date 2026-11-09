"""病例 fixture 严格加载。格式见 experiments/crp_greybox/corpus/SCHEMA.md（与代理 B 共用，一个字不改）。

缺字段、类型错、取值不在枚举里一律抛 FixtureError，不补默认值。SCHEMA.md 后半「加载器怎么读」写了
格式没写死的几处在这里怎么读。严重度只读 fixture 里代理 B 按尺子打的分，这里不算。

治疗开始时刻为 null（原文没给日期）的：工头 2026-11-09 定为放行。这条留在 Case.undated_treatments 与 raw 里给人看，
不进 Case.treatments（模型的治疗输入只读那里），并在 Case.quality_warnings 末尾加一句（undated_treatment_warning）。
文件本身不改，不编时间。

工头 2026-11-09 深夜裁定（格式见 corpus/SCHEMA_ADDENDUM.md）：
- 新诊断键 other_bacterial_infection 放行（DIAGNOSIS_KEYS 是唯一定义处；它没有疾病盒，封存时另放）。
- J-STAGE 例：文件名 CRP_<KEY>_JSTAGE<数字>.json，数字 = source_doi 去掉非数字字符；source_pmcid 必须是 null。
  分法与匿名 id 里的"PMCID 字符串"对它取 case_id（Case.split_key，唯一定义处）。
- 入院时严重度 severity_at_admission / severity_at_admission_evidence：可选、成对，读进 Case；
  模型的严重度输入仍是 Case.severity（全病程最重）。
- "≥ 4 点" = 发病后（hours_since_onset ≥ 0）≥ 4 个不同时刻（n_post_onset_times）。
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field

from .errors import FixtureError

DIAGNOSIS_KEYS = (
    "bacterial_pneumonia",
    "acute_pyelonephritis",
    "influenza_covid19",
    "sle_active_no_infection",
    "sle_with_bacterial_infection",
    "adult_onset_still",
    "other_bacterial_infection",
)
LIVER_GRADES = ("none", "cirrhosis_compensated", "cirrhosis_decompensated", "acute_liver_failure", "not_mentioned")
TOCILIZUMAB_ON = (True, False, "not_mentioned")
RAW_UNITS = {"mg/dL": 10.0, "mg/L": 1.0}
TREATMENT_KINDS = ("antibiotic", "antiviral", "steroid", "tocilizumab", "other")
MIN_POST_ONSET_TIMES = 4  # 发病后（hours_since_onset >= 0）不同时刻的个数下限
UNIT_CHECK_REL_TOL = 0.01

TOP_FIELDS = (
    "case_id", "source_pmcid", "source_pmid", "source_url", "license", "diagnosis", "modifiers",
    "onset", "severity", "crp_series", "treatments", "quality_warnings", "notes",
)
OPTIONAL_FIELDS = ("source_doi", "severity_at_admission", "severity_at_admission_evidence")
ADMISSION_FIELDS = ("severity_at_admission", "severity_at_admission_evidence")  # 成对出现
FILENAME_RE = re.compile(r"^CRP_([A-Z0-9_]+)_(PMC|JSTAGE)(\d+)\.json$")


@dataclass(frozen=True)
class CrpPoint:
    hours_since_onset: float
    hours_precision: float
    raw_value: object
    raw_unit: str
    mg_per_L: float
    location: str
    figure_read: bool


@dataclass(frozen=True)
class Treatment:
    name_ja: str
    name_en: str
    kind: str
    start_hours_since_onset: float | None  # None 只出现在 Case.undated_treatments 里
    stop_hours_since_onset: float | None


def undated_treatment_warning(index: int, tr: Treatment) -> str:
    """开始时刻为 null 的治疗加进 quality_warnings 的那一句（工头 2026-11-09 定：放行、不进模型、不编时间）。"""
    return (f"treatments[{index}] {tr.name_ja} / {tr.name_en} ({tr.kind}): start_hours_since_onset is null "
            f"(原文没给开始日期); kept in the record, not used as model treatment input")


@dataclass
class Case:
    case_id: str
    path: str
    source_pmcid: str | None  # J-STAGE 例为 None
    source_pmid: object
    source_url: str
    license: str
    diagnosis_key: str
    diagnosis_name_ja: str
    diagnosis_name_en: str
    tocilizumab_on: object  # True | False | "not_mentioned"
    tocilizumab_last_dose_hours_before_onset: float | None
    liver_grade: str
    onset_definition: str
    onset_precision_hours: float
    severity: float
    severity_rubric_version: str
    crp: tuple
    treatments: tuple  # 只含开始时刻是数的治疗：模型的治疗输入只读这里
    undated_treatments: tuple  # 开始时刻为 null 的治疗：留给人看，不进模型
    quality_warnings: tuple  # 文件里的 warnings，后面接加载器为每条 undated 治疗加的一句
    notes: str
    source_doi: str | None = None
    severity_at_admission: float | None = None  # 只记录、旁报用，不进模型
    severity_at_admission_evidence: str | None = None
    raw: dict = field(repr=False, default_factory=dict)
    extra: dict = field(repr=False, default_factory=dict)

    @property
    def split_key(self) -> str:
        """分法与匿名 id 用的字符串：有 PMCID 用 PMCID，J-STAGE 例（没有 PMCID）用 case_id。"""
        return self.source_pmcid if self.source_pmcid is not None else self.case_id

    def times_h(self):
        return [p.hours_since_onset for p in self.crp]

    def values_mg_l(self):
        return [p.mg_per_L for p in self.crp]


def _fail(where, msg):
    raise FixtureError(f"{where}: {msg}")


def _obj(d, where):
    if not isinstance(d, dict):
        _fail(where, "must be an object")
    return d


def _need(d, keys, where):
    _obj(d, where)
    missing = [k for k in keys if k not in d]
    if missing:
        _fail(where, f"missing fields {missing}")


def _str(v, where, allow_empty=False):
    if not isinstance(v, str) or (not allow_empty and not v.strip()):
        _fail(where, f"must be a {'string' if allow_empty else 'non-empty string'}, got {v!r}")
    return v


def _num(v, where):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        _fail(where, f"must be a finite number, got {v!r}")
    return float(v)


def _bool(v, where):
    if not isinstance(v, bool):
        _fail(where, f"must be true or false, got {v!r}")
    return v


def n_post_onset_times(points) -> int:
    """发病后（hours_since_onset >= 0）不同时刻的个数；同一时刻的几个值算一个。"""
    return len({p.hours_since_onset for p in points if p.hours_since_onset >= 0})


def load_case(path: str) -> Case:
    name = os.path.basename(path)
    m = FILENAME_RE.match(name)
    if not m:
        _fail(name, "file name must be CRP_<DIAGNOSIS_KEY>_PMC<digits>.json or CRP_<DIAGNOSIS_KEY>_JSTAGE<DOI digits>.json")
    with open(path, encoding="utf-8") as fh:
        try:
            raw = json.load(fh)
        except json.JSONDecodeError as exc:
            raise FixtureError(f"{name}: not valid JSON: {exc}") from exc
    w = name
    _need(raw, TOP_FIELDS, w)

    case_id = _str(raw["case_id"], f"{w}.case_id")
    if case_id != name[:-5]:
        _fail(w, f"case_id {case_id!r} != file name without .json")
    doi = raw.get("source_doi")
    if doi is not None:
        doi = _str(doi, f"{w}.source_doi")
    if m.group(2) == "PMC":
        pmcid = _str(raw["source_pmcid"], f"{w}.source_pmcid")
        if pmcid.upper().removeprefix("PMC") != m.group(3):
            _fail(w, f"source_pmcid {pmcid!r} does not match file name PMC{m.group(3)}")
    else:
        pmcid = raw["source_pmcid"]
        if pmcid is not None:
            _fail(f"{w}.source_pmcid", "must be null for a JSTAGE case")
        if doi is None:
            _fail(f"{w}.source_doi", "required for a JSTAGE case")
        if re.sub(r"\D", "", doi) != m.group(3):
            _fail(w, f"source_doi {doi!r} digits do not match file name JSTAGE{m.group(3)}")
    pmid = raw["source_pmid"]
    if pmid is not None and not isinstance(pmid, (str, int)):
        _fail(f"{w}.source_pmid", "must be a string, integer or null")
    url = _str(raw["source_url"], f"{w}.source_url")
    lic = _str(raw["license"], f"{w}.license")

    dx = raw["diagnosis"]
    _need(dx, ("key", "name_ja", "name_en", "source_text"), f"{w}.diagnosis")
    if dx["key"] not in DIAGNOSIS_KEYS:
        _fail(f"{w}.diagnosis.key", f"{dx['key']!r} not in {DIAGNOSIS_KEYS}")
    if m.group(1) != dx["key"].upper():
        _fail(w, f"file name diagnosis {m.group(1)} != diagnosis.key upper-cased {dx['key'].upper()}")
    _str(dx["name_ja"], f"{w}.diagnosis.name_ja")
    _str(dx["name_en"], f"{w}.diagnosis.name_en")
    _str(dx["source_text"], f"{w}.diagnosis.source_text")

    mods = raw["modifiers"]
    _need(mods, ("tocilizumab", "liver"), f"{w}.modifiers")
    toc = mods["tocilizumab"]
    _need(toc, ("on", "last_dose_hours_before_onset", "source_text"), f"{w}.modifiers.tocilizumab")
    if not any(toc["on"] is v or (isinstance(v, str) and toc["on"] == v) for v in TOCILIZUMAB_ON):
        _fail(f"{w}.modifiers.tocilizumab.on", f"must be true, false or \"not_mentioned\", got {toc['on']!r}")
    last = toc["last_dose_hours_before_onset"]
    if last is not None:
        last = _num(last, f"{w}.modifiers.tocilizumab.last_dose_hours_before_onset")
        if toc["on"] is not True:
            _fail(f"{w}.modifiers.tocilizumab", "last_dose_hours_before_onset must be null unless on is true")
    _str(toc["source_text"], f"{w}.modifiers.tocilizumab.source_text", allow_empty=True)
    liv = mods["liver"]
    _need(liv, ("grade", "source_text"), f"{w}.modifiers.liver")
    if liv["grade"] not in LIVER_GRADES:
        _fail(f"{w}.modifiers.liver.grade", f"{liv['grade']!r} not in {LIVER_GRADES}")
    _str(liv["source_text"], f"{w}.modifiers.liver.source_text", allow_empty=True)

    onset = raw["onset"]
    _need(onset, ("hour_zero_definition", "precision_hours", "source_text"), f"{w}.onset")
    onset_def = _str(onset["hour_zero_definition"], f"{w}.onset.hour_zero_definition")
    prec = _num(onset["precision_hours"], f"{w}.onset.precision_hours")
    if prec < 0:
        _fail(f"{w}.onset.precision_hours", "must be >= 0")
    _str(onset["source_text"], f"{w}.onset.source_text")

    sev = raw["severity"]
    _need(sev, ("score", "rubric_version", "evidence"), f"{w}.severity")
    score = _num(sev["score"], f"{w}.severity.score")
    if not (0.0 <= score <= 1.0):
        _fail(f"{w}.severity.score", f"{score} not in [0, 1]")
    rubric = _str(sev["rubric_version"], f"{w}.severity.rubric_version")
    _str(sev["evidence"], f"{w}.severity.evidence")
    present = [k for k in ADMISSION_FIELDS if k in raw]
    adm = adm_ev = None
    if present and len(present) != len(ADMISSION_FIELDS):
        _fail(w, f"{ADMISSION_FIELDS} must appear together, found only {present}")
    if present:
        adm = _num(raw["severity_at_admission"], f"{w}.severity_at_admission")
        if not (0.0 <= adm <= 1.0):
            _fail(f"{w}.severity_at_admission", f"{adm} not in [0, 1]")
        adm_ev = _str(raw["severity_at_admission_evidence"], f"{w}.severity_at_admission_evidence")

    series = raw["crp_series"]
    if not isinstance(series, list) or not series:
        _fail(f"{w}.crp_series", "must be a non-empty list")
    pts = []
    for i, p in enumerate(series):
        pw = f"{w}.crp_series[{i}]"
        _need(p, ("hours_since_onset", "hours_precision", "raw_value", "raw_unit", "mg_per_L", "location", "figure_read"), pw)
        t = _num(p["hours_since_onset"], f"{pw}.hours_since_onset")
        tp = _num(p["hours_precision"], f"{pw}.hours_precision")
        if tp < 0:
            _fail(f"{pw}.hours_precision", "must be >= 0")
        if p["raw_unit"] not in RAW_UNITS:
            _fail(f"{pw}.raw_unit", f"must be one of {list(RAW_UNITS)}, got {p['raw_unit']!r}")
        mg = _num(p["mg_per_L"], f"{pw}.mg_per_L")
        if mg < 0:
            _fail(f"{pw}.mg_per_L", "must be >= 0")
        rv = p["raw_value"]
        if isinstance(rv, bool) or not isinstance(rv, (int, float, str)):
            _fail(f"{pw}.raw_value", "must be a number or the source string")
        if isinstance(rv, (int, float)):
            expect = float(rv) * RAW_UNITS[p["raw_unit"]]
            if abs(expect - mg) > UNIT_CHECK_REL_TOL * max(abs(expect), 1e-9):
                _fail(pw, f"mg_per_L {mg} != raw_value {rv} {p['raw_unit']} converted ({expect})")
        loc = _str(p["location"], f"{pw}.location")
        fr = _bool(p["figure_read"], f"{pw}.figure_read")
        pts.append(CrpPoint(t, tp, rv, p["raw_unit"], mg, loc, fr))
    times = [p.hours_since_onset for p in pts]
    if any(b < a for a, b in zip(times, times[1:])):
        _fail(f"{w}.crp_series", "must be sorted by hours_since_onset")
    n_post = n_post_onset_times(pts)
    if n_post < MIN_POST_ONSET_TIMES:
        _fail(f"{w}.crp_series", f"needs at least {MIN_POST_ONSET_TIMES} distinct post-onset times "
                                 f"(hours_since_onset >= 0), has {n_post}")

    trs = raw["treatments"]
    if not isinstance(trs, list):
        _fail(f"{w}.treatments", "must be a list")
    treatments = []
    undated = []
    undated_warnings = []
    for i, tr in enumerate(trs):
        tw = f"{w}.treatments[{i}]"
        _need(tr, ("name_ja", "name_en", "kind", "start_hours_since_onset", "stop_hours_since_onset"), tw)
        if tr["kind"] not in TREATMENT_KINDS:
            _fail(f"{tw}.kind", f"{tr['kind']!r} not in {TREATMENT_KINDS}")
        start = tr["start_hours_since_onset"]
        if start is not None:
            start = _num(start, f"{tw}.start_hours_since_onset")
        stop = tr["stop_hours_since_onset"]
        if stop is not None:
            stop = _num(stop, f"{tw}.stop_hours_since_onset")
        t = Treatment(_str(tr["name_ja"], f"{tw}.name_ja"), _str(tr["name_en"], f"{tw}.name_en"), tr["kind"], start, stop)
        if start is None:
            undated.append(t)
            undated_warnings.append(undated_treatment_warning(i, t))
        else:
            treatments.append(t)

    qw = raw["quality_warnings"]
    if not isinstance(qw, list) or not all(isinstance(x, str) for x in qw):
        _fail(f"{w}.quality_warnings", "must be a list of strings")
    qw = list(qw) + undated_warnings
    notes = _str(raw["notes"], f"{w}.notes", allow_empty=True)

    extra = {k: v for k, v in raw.items() if k not in TOP_FIELDS + OPTIONAL_FIELDS}
    return Case(
        case_id=case_id, path=path, source_pmcid=pmcid, source_pmid=pmid, source_url=url, license=lic,
        diagnosis_key=dx["key"], diagnosis_name_ja=dx["name_ja"], diagnosis_name_en=dx["name_en"],
        tocilizumab_on=toc["on"], tocilizumab_last_dose_hours_before_onset=last, liver_grade=liv["grade"],
        onset_definition=onset_def, onset_precision_hours=prec, severity=score, severity_rubric_version=rubric,
        crp=tuple(pts), treatments=tuple(treatments), undated_treatments=tuple(undated), quality_warnings=tuple(qw), notes=notes,
        source_doi=doi, severity_at_admission=adm, severity_at_admission_evidence=adm_ev, raw=raw, extra=extra,
    )


def load_cases(directory: str) -> list:
    """读一个目录下所有 CRP_*.json；任何一份不合格就整体报错（不跳过）。"""
    names = sorted(n for n in os.listdir(directory) if n.startswith("CRP_") and n.endswith(".json"))
    return [load_case(os.path.join(directory, n)) for n in names]
