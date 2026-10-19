"""封闭词表的加载、校验、别名解析与单位换算。

只做三件事：把 core_vocab.json 读成对象；把旧 axis_id / 定性标志对到词表项；把病例单位换到词表单位。
不做任何医学推断。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "vocab" / "core_vocab.json"

KINDS = ("continuous", "binary", "ordinal")


@dataclass(frozen=True)
class Item:
    id: str
    name_en: str
    name_ja: str
    category: str
    kind: str
    unit: str | None
    log_scale: bool
    healthy_range: tuple[float, float] | None
    healthy_prevalence: float | None
    uln: float | None
    lln: float | None
    aliases: tuple[str, ...]
    parent: str | None
    source: str
    ordinal_levels: tuple[str, ...] | None = None
    healthy_level: int | None = None
    log_offset: float = 0.0  # 对数项的偏移：transform = log(x + log_offset)，给"健康值可为 0"的计数类项用（如 CSF 细胞数取 1）
    note: str = ""

    def healthy_mid_log(self) -> float:
        """健康中点（continuous：对数尺度用几何中点，否则算术中点）。"""
        lo, hi = self.healthy_range
        if self.log_scale:
            return 0.5 * (self.transform(lo) + self.transform(hi))
        return 0.5 * (lo + hi)

    def healthy_sigma(self) -> float:
        """健康范围折成一个尺度：范围宽度的 1/4（≈ 95% 区间）。对数项在对数尺度上。"""
        lo, hi = self.healthy_range
        if self.log_scale:
            return max((self.transform(hi) - self.transform(lo)) / 4.0, 0.05)
        return max((hi - lo) / 4.0, 1e-6)

    def transform(self, value: float) -> float:
        """观察值进入打分空间：对数项取 log(x + offset)，其余原值。"""
        if self.log_scale:
            return math.log(max(value + self.log_offset, 1e-9))
        return float(value)

    def untransform(self, z: float) -> float:
        if self.log_scale:
            return math.exp(z) - self.log_offset
        return float(z)


@dataclass(frozen=True)
class DerivedFlag:
    flag: str
    from_item: str
    rule: str  # "above" | "below"
    threshold: float
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class UnitConversion:
    item: str
    from_unit: str
    factor: float
    offset: float = 0.0


@dataclass
class Vocab:
    version: str
    frozen_on: str | None
    items: dict[str, Item]
    flags: dict[str, DerivedFlag]
    conversions: dict[tuple[str, str], UnitConversion]
    alias_to_item: dict[str, str] = field(default_factory=dict)
    alias_to_flag: dict[str, str] = field(default_factory=dict)

    # ---------------------------------------------------------------- 查找
    def resolve(self, axis_id: str) -> tuple[str, str] | None:
        """旧 axis_id -> ("item", id) / ("flag", flag) / None。"""
        if axis_id in self.items:
            return ("item", axis_id)
        if axis_id in self.alias_to_item:
            return ("item", self.alias_to_item[axis_id])
        if axis_id in self.flags:
            return ("flag", axis_id)
        if axis_id in self.alias_to_flag:
            return ("flag", self.alias_to_flag[axis_id])
        return None

    def convert(self, item_id: str, value: float, unit: str | None) -> float:
        """把病例单位换到词表单位；单位相同或未知则原样返回（调用方可据此记 warning）。"""
        item = self.items[item_id]
        if not unit:
            return value
        u = _norm_unit(unit)
        if item.unit and u == _norm_unit(item.unit):
            return value
        conv = self.conversions.get((item_id, u))
        if conv is None:
            return value
        return value * conv.factor + conv.offset

    def knows_unit(self, item_id: str, unit: str | None) -> bool:
        item = self.items[item_id]
        if not unit:
            return True
        u = _norm_unit(unit)
        if item.unit and u == _norm_unit(item.unit):
            return True
        return (item_id, u) in self.conversions

    def by_category(self) -> dict[str, list[Item]]:
        out: dict[str, list[Item]] = {}
        for it in self.items.values():
            out.setdefault(it.category, []).append(it)
        return out


def _norm_unit(u: str) -> str:
    s = u.strip().lower().replace("µ", "u").replace("μ", "u").replace(" ", "")
    if s.startswith("iu/"):  # IU/L ≡ U/L for enzymes
        s = "u/" + s[3:]
    return s


# ---------------------------------------------------------------- 加载 / 校验


def load_vocab(path: str | Path = DEFAULT_PATH) -> Vocab:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items: dict[str, Item] = {}
    for raw in data["items"]:
        hr = raw.get("healthy_range")
        items[raw["id"]] = Item(
            id=raw["id"],
            name_en=raw.get("name_en", raw["id"]),
            name_ja=raw.get("name_ja", raw["id"]),
            category=raw["category"],
            kind=raw["kind"],
            unit=raw.get("unit"),
            log_scale=bool(raw.get("log_scale", False)),
            healthy_range=(float(hr[0]), float(hr[1])) if hr else None,
            healthy_prevalence=raw.get("healthy_prevalence"),
            uln=raw.get("uln"),
            lln=raw.get("lln"),
            aliases=tuple(raw.get("aliases") or ()),
            parent=raw.get("parent"),
            source=raw.get("source", "assumed"),
            ordinal_levels=tuple(raw["ordinal_levels"]) if raw.get("ordinal_levels") else None,
            healthy_level=raw.get("healthy_level"),
            log_offset=float(raw.get("log_offset", 0.0) or 0.0),
            note=raw.get("note", ""),
        )
    flags: dict[str, DerivedFlag] = {}
    for raw in data.get("derived_flags", []):
        flags[raw["flag"]] = DerivedFlag(raw["flag"], raw["from"], raw["rule"], float(raw["threshold"]), tuple(raw.get("aliases") or ()))
    convs: dict[tuple[str, str], UnitConversion] = {}
    for raw in data.get("unit_conversions", []):
        c = UnitConversion(raw["item"], _norm_unit(raw["from_unit"]), float(raw["factor"]), float(raw.get("offset", 0.0)))
        convs[(c.item, c.from_unit)] = c
    v = Vocab(data.get("version", "?"), data.get("frozen_on"), items, flags, convs)
    for it in items.values():
        for a in it.aliases:
            v.alias_to_item[a] = it.id
    for f in flags.values():
        for a in f.aliases:
            v.alias_to_flag[a] = f.flag
    return v


def validate(v: Vocab) -> list[str]:
    """返回问题列表；空列表 = 通过。"""
    problems: list[str] = []
    seen: dict[str, str] = {}
    for it in v.items.values():
        if it.kind not in KINDS:
            problems.append(f"{it.id}: kind {it.kind!r} not in {KINDS}")
        if it.kind == "continuous":
            if not it.unit:
                problems.append(f"{it.id}: continuous without unit")
            if it.healthy_range is None:
                problems.append(f"{it.id}: continuous without healthy_range")
            elif it.healthy_range[0] > it.healthy_range[1]:
                problems.append(f"{it.id}: healthy_range low > high")
            elif it.log_scale and it.healthy_range[0] + it.log_offset <= 0:
                problems.append(f"{it.id}: log_scale with non-positive healthy_range low (set log_offset for zero-inclusive counts)")
            if it.uln is None and it.lln is None:
                problems.append(f"{it.id}: continuous without uln or lln")
        elif it.kind == "binary":
            if it.healthy_prevalence is None:
                problems.append(f"{it.id}: binary without healthy_prevalence")
            elif not (0.0 <= it.healthy_prevalence <= 1.0):
                problems.append(f"{it.id}: healthy_prevalence out of [0,1]")
        elif it.kind == "ordinal":
            if not it.ordinal_levels or it.healthy_level is None:
                problems.append(f"{it.id}: ordinal without ordinal_levels/healthy_level")
        if it.parent and it.parent not in v.items:
            problems.append(f"{it.id}: parent {it.parent!r} not an item")
        for a in (it.id, *it.aliases):
            if a in seen and seen[a] != it.id:
                problems.append(f"alias/id {a!r} used by both {seen[a]} and {it.id}")
            seen[a] = it.id
    for f in v.flags.values():
        if f.from_item not in v.items:
            problems.append(f"flag {f.flag}: from {f.from_item!r} not an item")
        elif v.items[f.from_item].kind != "continuous":
            problems.append(f"flag {f.flag}: from {f.from_item!r} is not continuous")
        if f.rule not in ("above", "below"):
            problems.append(f"flag {f.flag}: rule {f.rule!r}")
        for a in (f.flag, *f.aliases):
            if a in seen:
                problems.append(f"flag alias {a!r} collides with item/alias of {seen[a]}")
            seen[a] = f.flag
    for (item_id, u), c in v.conversions.items():
        if item_id not in v.items:
            problems.append(f"conversion for unknown item {item_id!r}")
        if c.factor == 0:
            problems.append(f"conversion {item_id}/{u}: factor 0")
    return problems


def coverage_report(v: Vocab, case_paths: list[Path]) -> dict:
    """每份病例：可排名的 axis_id 里有多少能对到词表（项或派生标志）。"""
    import sys

    sys.path.insert(0, str(ROOT / "vocab"))
    import scan_cases as sc  # noqa: E402

    rows = []
    for p in case_paths:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        axes: set[str] = set()
        for sec in sc.RANKABLE_SECTIONS:
            val = data.get(sec)
            if val is None:
                continue
            for item in (val if isinstance(val, list) else [val]):
                for axis_id, _vals, _unit, _t in sc._records_from_item(item, sec):
                    axes.add(axis_id)
        hit = [a for a in axes if v.resolve(a)]
        miss = sorted(a for a in axes if not v.resolve(a))
        rows.append({"case": data.get("case_id", Path(p).stem), "n_axes": len(axes), "n_hit": len(hit), "miss": miss})
    frac = [r["n_hit"] / r["n_axes"] for r in rows if r["n_axes"]]
    frac.sort()
    return {
        "n_cases": len(rows),
        "mean": round(sum(frac) / len(frac), 3) if frac else None,
        "median": round(frac[len(frac) // 2], 3) if frac else None,
        "min": round(frac[0], 3) if frac else None,
        "rows": rows,
    }


if __name__ == "__main__":
    import argparse
    import glob

    ap = argparse.ArgumentParser(description="校验词表并报告病例覆盖率")
    ap.add_argument("--path", default=str(DEFAULT_PATH))
    ap.add_argument("--coverage", action="store_true", help="对全部病例算覆盖率")
    ap.add_argument("--show-miss", type=int, default=0, help="打印前 N 份盲测病例漏掉的 axis_id")
    ap.add_argument("--cases", default=None, help="只对这个 glob 的病例算覆盖率并逐份打印漏掉的 axis_id（如 research/infection_family/cases/*.json）")
    args = ap.parse_args()
    v = load_vocab(args.path)
    probs = validate(v)
    cats = {k: len(x) for k, x in sorted(v.by_category().items())}
    print(f"vocab {v.version}  items {len(v.items)}  flags {len(v.flags)}  aliases {len(v.alias_to_item) + len(v.alias_to_flag)}  conversions {len(v.conversions)}")
    print("by category:", cats)
    if probs:
        print(f"VALIDATION PROBLEMS ({len(probs)}):")
        for p in probs:
            print("  -", p)
    else:
        print("validation: OK")
    if args.cases:
        paths = [Path(p) for p in sorted(glob.glob(args.cases))]
        rep = coverage_report(v, paths)
        print(f"coverage {args.cases}: n={rep['n_cases']} mean={rep['mean']} median={rep['median']} min={rep['min']}")
        for r in rep["rows"]:
            print(f"  {r['case']}: {r['n_hit']}/{r['n_axes']} miss={r['miss']}")
    if args.coverage:
        for label, g in (("blind", "research/blind_vs_llm/cases/v5_case_*.json"), ("dev", "distillations/cases/v5_case_*.json")):
            paths = [Path(p) for p in sorted(glob.glob(str(ROOT / g)))]
            rep = coverage_report(v, paths)
            print(f"coverage {label}: n={rep['n_cases']} mean={rep['mean']} median={rep['median']} min={rep['min']}")
            if label == "blind" and args.show_miss:
                for r in rep["rows"][: args.show_miss]:
                    print(f"  {r['case']}: {r['n_hit']}/{r['n_axes']} miss={r['miss']}")
