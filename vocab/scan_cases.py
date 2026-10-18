"""统计真实病例里出现过的中性观察项，为封闭词表提供候选。

只读。扫描 distillations/cases（旧病例）、research/blind_vs_llm/cases（盲测病例）、
research/liver_slice/cases（肝病小样病例），从"就诊时可排名"的段落里收集 axis_id，
按"去掉 _presence/_activity/_severity/_probability 这类后缀之后的词干"分组，
输出每个词干被多少份病例用过、用了哪些变体、哪些单位、值是二值还是连续。

用法：python vocab/scan_cases.py  [--out vocab/candidates.json]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CASE_GLOBS = (
    "distillations/cases/v5_case_*.json",
    "research/blind_vs_llm/cases/v5_case_*.json",
    "research/liver_slice/cases/*.json",
)

# 就诊时可排名的段落。确诊性/治疗/结局段落不算。
RANKABLE_SECTIONS = (
    "observations",
    "lab_trajectories",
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

SUFFIX_RE = re.compile(
    r"_(presence|activity|severity|probability|score|grade|context|context_probability|"
    r"context_activity|activity_probability|severity_score|presence_probability)$"
)
DISEASE_SUFFIX_RE = re.compile(r"_in_D-[A-Z0-9-]+$|_in_D\d+$")

BINARY_UNITS = {"present_absent_0_1", "probability_0_1", "severity_score_0_1", "relative_activity_0_1", "fraction_0_1"}


def _records_from_item(item, section):
    """从一条记录里抽出 (axis_id, value, unit, is_trajectory) 列表。"""
    out = []
    if not isinstance(item, dict):
        return out
    if item.get("use_in_ranking") is False:
        return out
    if "axis_id" in item:
        if "observations" in item and isinstance(item["observations"], list):
            vals = [o.get("value") for o in item["observations"] if isinstance(o, dict)]
            out.append((item["axis_id"], vals, item.get("unit"), True))
        else:
            out.append((item["axis_id"], [item.get("value")], item.get("unit"), False))
    for m in item.get("mapped_axes") or []:
        if isinstance(m, dict) and "axis_id" in m:
            out.append((m["axis_id"], [m.get("value")], m.get("unit"), False))
    for a in item.get("mapped_axis_ids") or []:
        if isinstance(a, str):
            out.append((a, [None], item.get("unit"), False))
    if isinstance(item.get("mapped_axis_id"), str):
        out.append((item["mapped_axis_id"], [item.get("value")], item.get("unit"), False))
    return out


def stem_of(axis_id: str) -> str:
    s = DISEASE_SUFFIX_RE.sub("", axis_id)
    prev = None
    while prev != s:
        prev = s
        s = SUFFIX_RE.sub("", s)
    return s


def value_kind(vals, unit):
    nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if unit in BINARY_UNITS:
        return "binary01"
    if not nums:
        return "none"
    if all(float(v) in (0.0, 1.0) for v in nums):
        return "binary01"
    if all(0.0 <= float(v) <= 1.0 for v in nums):
        return "fraction01"
    return "numeric"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "vocab" / "candidates.json"))
    args = ap.parse_args()

    files = []
    for g in CASE_GLOBS:
        files += sorted(glob.glob(str(ROOT / g)))
    registry = {}
    reg_path = ROOT / "research" / "blind_vs_llm" / "frozen" / "case_axis_registry.json"
    if reg_path.exists():
        for a in json.loads(reg_path.read_text(encoding="utf-8"))["axes"]:
            registry[a["axis_id"]] = a

    per_axis = collections.defaultdict(lambda: {"cases": set(), "units": collections.Counter(), "kinds": collections.Counter(), "trajectory_cases": set(), "sections": collections.Counter(), "disease_suffixed": False})
    n_cases = 0
    for f in files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        case_id = d.get("case_id") or Path(f).stem
        n_cases += 1
        for sec in RANKABLE_SECTIONS:
            v = d.get(sec)
            if v is None:
                continue
            items = v if isinstance(v, list) else [v]
            for item in items:
                for axis_id, vals, unit, is_traj in _records_from_item(item, sec):
                    rec = per_axis[axis_id]
                    rec["cases"].add(case_id)
                    rec["units"][unit or ""] += 1
                    rec["kinds"][value_kind(vals, unit)] += 1
                    rec["sections"][sec] += 1
                    if is_traj:
                        rec["trajectory_cases"].add(case_id)
                    if DISEASE_SUFFIX_RE.search(axis_id):
                        rec["disease_suffixed"] = True

    stems = collections.defaultdict(lambda: {"cases": set(), "variants": {}, "trajectory_cases": set(), "disease_suffixed_variants": []})
    for axis_id, rec in per_axis.items():
        st = stem_of(axis_id)
        g = stems[st]
        g["cases"] |= rec["cases"]
        g["trajectory_cases"] |= rec["trajectory_cases"]
        reg = registry.get(axis_id, {})
        g["variants"][axis_id] = {
            "n_cases": len(rec["cases"]),
            "units": dict(rec["units"].most_common()),
            "kinds": dict(rec["kinds"].most_common()),
            "sections": dict(rec["sections"].most_common()),
            "registry_category": reg.get("category"),
            "registry_unit": reg.get("unit"),
            "registry_role": reg.get("axis_role"),
            "registry_parent": reg.get("parent_axis_id"),
        }
        if rec["disease_suffixed"]:
            g["disease_suffixed_variants"].append(axis_id)

    rows = []
    for st, g in stems.items():
        cats = collections.Counter(v["registry_category"] for v in g["variants"].values() if v["registry_category"])
        rows.append({
            "stem": st,
            "n_cases": len(g["cases"]),
            "n_trajectory_cases": len(g["trajectory_cases"]),
            "n_variants": len(g["variants"]),
            "category_guess": cats.most_common(1)[0][0] if cats else None,
            "variants": dict(sorted(g["variants"].items(), key=lambda kv: -kv[1]["n_cases"])),
            "disease_suffixed_variants": sorted(g["disease_suffixed_variants"]),
        })
    rows.sort(key=lambda r: (-r["n_cases"], r["stem"]))

    # 覆盖率：前 K 个词干能覆盖病例观察项的多少
    total_axis_uses = sum(len(rec["cases"]) for rec in per_axis.values())
    cum = 0
    coverage = {}
    for k, r in enumerate(rows, 1):
        cum += sum(v["n_cases"] for v in r["variants"].values())
        if k in (50, 100, 150, 200, 300, 400, 500, 750, 1000):
            coverage[k] = round(cum / total_axis_uses, 3)

    out = {
        "n_cases": n_cases,
        "n_distinct_axis_ids": len(per_axis),
        "n_stems": len(rows),
        "total_axis_uses": total_axis_uses,
        "cumulative_use_coverage_by_top_k_stems": coverage,
        "stems": rows,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cases {n_cases}  distinct axis_ids {len(per_axis)}  stems {len(rows)}  total uses {total_axis_uses}")
    print("coverage by top-k stems:", coverage)
    print()
    print(f"{'n':>4} {'traj':>4} {'var':>3} {'stem':50s} category")
    for r in rows[:120]:
        print(f"{r['n_cases']:4d} {r['n_trajectory_cases']:4d} {r['n_variants']:3d} {r['stem']:50s} {r['category_guess']}")


if __name__ == "__main__":
    main()
