"""数据结构：故事、病人、观察。规范见 stories/STORY_CN.md。"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from vocab.vocab import Vocab

DRIVERS = ("exposure", "persistent_lesion", "self_limited")
EFFECTS = ("up", "down", "present", "none")
# 幅度空格的网格。上限 3.0 是 2026-10-19 用 engine/sweep.py 在合成自检 + 19 份校准病例上扫出来的
# （stories/sweep_2026-10-19.md）：1.5 → 3.0 让感染校准集叶层排第一 9/10 → 10/10、删真组后 expand 9/10 → 10/10，
# 其余数字不变；RANGE_DIV 保持 4（2 和 3 都在肝病集上多出删真组后的假加冕）。
SEVERITY_GRID = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0)
STOP_DRUG = "stop_suspected_drug"

# 医生动作（推球的手）。故事的 relieving_actions 和病例的 actions 都只能用这些 id，两边才对得上。
KNOWN_ACTIONS: dict[str, str] = {
    "stop_suspected_drug": "被疑薬の中止 / stop the suspected drug",
    "ercp_biliary_drainage": "ERCP・胆道ドレナージ / ERCP or biliary drainage",
    "start_antibiotics": "抗菌薬の開始・種類不明または有効と判明 / start antibiotics (class not named, or known to be effective for this disease)",
    "start_betalactam_antibiotics": "β-ラクタム系薬の開始 / start a beta-lactam (penicillin, cephalosporin, carbapenem)",
    "start_atypical_coverage": "マクロライド・テトラサイクリン・キノロン系薬の開始 / start a macrolide, tetracycline or fluoroquinolone (atypical coverage)",
    "start_anti_pneumocystis_therapy": "ST合剤の開始 / start sulfamethoxazole-trimethoprim",
    "source_control_drainage": "膿瘍・膿胸・膿腎などのドレナージ / drainage or surgical source control",
    "cholecystectomy_or_gallbladder_drainage": "胆嚢摘出・胆嚢ドレナージ / cholecystectomy or gallbladder drainage",
    "urinary_obstruction_relief": "尿路閉塞の解除（ステント・腎瘻） / relief of urinary obstruction",
    "start_antivirals": "抗ウイルス薬の開始 / start antivirals",
    "valve_surgery": "弁手術 / valve surgery",
}


@dataclass(frozen=True)
class Range:
    low: float
    high: float

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError(f"range low {self.low} > high {self.high}")

    def mid(self, log: bool = True) -> float:
        if log and self.low > 0:
            return math.sqrt(self.low * self.high)
        return 0.5 * (self.low + self.high)

    def grid(self, n: int, log: bool = True) -> tuple[float, ...]:
        if self.low == self.high:
            return (self.low,)
        if log and self.low > 0:
            lo, hi = math.log(self.low), math.log(self.high)
            return tuple(round(math.exp(lo + (hi - lo) * k / (n - 1)), 4) for k in range(n))
        return tuple(round(self.low + (self.high - self.low) * k / (n - 1), 4) for k in range(n))


def _rng(v, name: str) -> Range:
    if v is None:
        raise ValueError(f"missing range {name}")
    if isinstance(v, (int, float)):
        return Range(float(v), float(v))
    if len(v) != 2:
        raise ValueError(f"range {name} must be [low, high], got {v!r}")
    return Range(float(v[0]), float(v[1]))


@dataclass(frozen=True)
class Readout:
    item: str
    effect: str
    peak_value_range: Range | None = None
    p_present: float | None = None
    fraction_affected: float = 1.0
    lag_days: Range = Range(0.0, 0.0)
    rise_scale: float = 1.0
    decay_scale: float = 1.0
    adapt_half_life_days: Range | None = None
    mechanism: str | None = None

    def __post_init__(self) -> None:
        if self.effect not in EFFECTS:
            raise ValueError(f"{self.item}: effect {self.effect!r} not in {EFFECTS}")
        if self.effect in ("up", "down") and self.peak_value_range is None:
            raise ValueError(f"{self.item}: effect {self.effect} needs peak_value_range")
        if self.effect == "present" and self.p_present is None:
            raise ValueError(f"{self.item}: effect present needs p_present")
        if not (0.0 < self.fraction_affected <= 1.0):
            raise ValueError(f"{self.item}: fraction_affected must be in (0,1]")


@dataclass(frozen=True)
class Story:
    story_id: str
    name_en: str
    name_ja: str
    vocab_version: str
    driver: str
    rise_days: Range
    recovery_half_life_days: Range
    readouts: dict[str, Readout]
    unaffected: frozenset[str]
    onset_lag_days: Range | None = None
    onset_window_days: Range | None = None
    carryover_after_stop_days: Range | None = None
    plateau_days: Range | None = None
    relieving_actions: tuple[str, ...] = ()
    severity_grid: tuple[float, ...] = SEVERITY_GRID
    source: str = ""
    path: str = ""
    parent: str | None = None  # 树：同一父病名下的叶子共用这个 id；没有父的叶子自成一组
    # 只压一部分的动作：{action_id: 动作之后驱动力还剩的比例}（0 = 完全解除，等于 relieving_actions；1 = 没用）。
    # 例：急性胆管炎 抗菌薬 0.5（真正解除靠 ERCP）；非定型肺炎 マクロライド 0.3（自限期提前结束）。
    partial_actions: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        if self.driver not in DRIVERS:
            raise ValueError(f"{self.story_id}: driver {self.driver!r} not in {DRIVERS}")
        bad = [a for a in self.relieving_actions if a not in KNOWN_ACTIONS]
        if bad:
            raise ValueError(f"{self.story_id}: relieving_actions {bad} not in KNOWN_ACTIONS {sorted(KNOWN_ACTIONS)}")
        for a, f in self.partial_actions:
            if a not in KNOWN_ACTIONS:
                raise ValueError(f"{self.story_id}: partial_actions {a!r} not in KNOWN_ACTIONS {sorted(KNOWN_ACTIONS)}")
            if a in self.relieving_actions:
                raise ValueError(f"{self.story_id}: {a} is both relieving and partial")
            if not (0.0 <= f <= 1.0):
                raise ValueError(f"{self.story_id}: partial_actions[{a}] must be in [0,1], got {f}")
        if self.driver == "exposure" and self.onset_lag_days is None:
            raise ValueError(f"{self.story_id}: exposure story needs timing.onset_lag_days")
        if self.driver != "exposure" and self.onset_window_days is None:
            raise ValueError(f"{self.story_id}: {self.driver} story needs timing.onset_window_days")
        if self.driver == "self_limited" and self.plateau_days is None:
            raise ValueError(f"{self.story_id}: self_limited story needs timing.plateau_days")

    def partial_factor(self, action_id: str) -> float | None:
        for a, f in self.partial_actions:
            if a == action_id:
                return f
        return None

    # 空格网格（引擎生成；故事只给范围）
    def onset_grid(self) -> tuple[float, ...]:
        if self.driver == "exposure":
            return self.onset_lag_days.grid(7, log=True)
        return self.onset_window_days.grid(8, log=False)

    def recovery_grid(self) -> tuple[float, ...]:
        return self.recovery_half_life_days.grid(6, log=True)

    def plateau_grid(self) -> tuple[float, ...]:
        return self.plateau_days.grid(4, log=True) if self.plateau_days else ()

    def onset_name(self) -> str:
        return "onset_lag_days" if self.driver == "exposure" else "onset_day"

    def group(self) -> str:
        return self.parent or self.story_id

    def readout(self, item: str) -> Readout | None:
        return self.readouts.get(item)

    def carryover(self) -> float:
        return self.carryover_after_stop_days.mid(log=False) if self.carryover_after_stop_days else 0.0

    def plateau(self) -> float:
        return self.plateau_days.mid(log=False) if self.plateau_days else 0.0


def load_story(path: str | Path, vocab: Vocab) -> Story:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    t = raw.get("timing") or {}
    readouts: dict[str, Readout] = {}
    for item, r in (raw.get("readouts") or {}).items():
        if item not in vocab.items:
            raise ValueError(f"{raw.get('story_id')}: readout {item!r} is not a vocab item")
        eff = r.get("effect", "none")
        kind = vocab.items[item].kind
        if eff in ("up", "down") and kind == "binary":
            raise ValueError(f"{raw.get('story_id')}: {item} is binary but effect {eff}")
        if eff == "present" and kind != "binary":
            raise ValueError(f"{raw.get('story_id')}: {item} is {kind} but effect present")
        readouts[item] = Readout(
            item=item,
            effect=eff,
            peak_value_range=_rng(r["peak_value_range"], f"{item}.peak_value_range") if r.get("peak_value_range") is not None else None,
            p_present=float(r["p_present"]) if r.get("p_present") is not None else None,
            fraction_affected=float(r.get("fraction_affected", 1.0)),
            lag_days=_rng(r.get("lag_days", [0.0, 0.0]), f"{item}.lag_days"),
            rise_scale=float(r.get("rise_scale", 1.0)),
            decay_scale=float(r.get("decay_scale", 1.0)),
            adapt_half_life_days=_rng(r["adapt_half_life_days"], f"{item}.adapt") if r.get("adapt_half_life_days") is not None else None,
            mechanism=r.get("mechanism"),
        )
    unaffected = frozenset(raw.get("unaffected") or ())
    bad = [u for u in unaffected if u not in vocab.items]
    if bad:
        raise ValueError(f"{raw.get('story_id')}: unaffected contains non-vocab ids {bad[:5]}")
    both = unaffected & set(readouts)
    if both:
        raise ValueError(f"{raw.get('story_id')}: items both in readouts and unaffected: {sorted(both)[:5]}")
    missing = sorted(set(vocab.items) - set(readouts) - unaffected)
    if missing:
        raise ValueError(f"{raw.get('story_id')}: 没有对这些词表项表态（答全卷规则）: {missing[:10]}{' ...' if len(missing) > 10 else ''} (共 {len(missing)})")
    story = Story(
        story_id=raw["story_id"],
        name_en=raw.get("name_en", raw["story_id"]),
        name_ja=raw.get("name_ja", raw["story_id"]),
        vocab_version=str(raw.get("vocab_version", "?")),
        driver=raw["driver"],
        rise_days=_rng(t.get("rise_days"), "timing.rise_days"),
        recovery_half_life_days=_rng(t.get("recovery_half_life_days"), "timing.recovery_half_life_days"),
        readouts=readouts,
        unaffected=unaffected,
        onset_lag_days=_rng(t["onset_lag_days"], "timing.onset_lag_days") if t.get("onset_lag_days") is not None else None,
        onset_window_days=_rng(t["onset_window_days"], "timing.onset_window_days") if t.get("onset_window_days") is not None else None,
        carryover_after_stop_days=_rng(t["carryover_after_stop_days"], "timing.carryover") if t.get("carryover_after_stop_days") is not None else None,
        plateau_days=_rng(t["plateau_days"], "timing.plateau_days") if t.get("plateau_days") is not None else None,
        relieving_actions=tuple(raw.get("relieving_actions") or ()),
        partial_actions=tuple((str(k), float(v)) for k, v in (raw.get("partial_actions") or {}).items()),
        severity_grid=tuple(raw.get("severity_grid") or SEVERITY_GRID),
        source=raw.get("distilled_from", ""),
        path=str(path),
        parent=(raw.get("parent") or None),
    )
    if story.vocab_version != vocab.version:
        raise ValueError(f"{story.story_id}: answered vocab {story.vocab_version}, loaded vocab is {vocab.version}")
    return story


def load_stories(dir_or_paths, vocab: Vocab) -> dict[str, Story]:
    paths = sorted(Path(dir_or_paths).glob("*.json")) if isinstance(dir_or_paths, (str, Path)) else [Path(p) for p in dir_or_paths]
    out: dict[str, Story] = {}
    for p in paths:
        if p.name == "tree.json":
            continue
        s = load_story(p, vocab)
        if s.story_id in out:
            raise ValueError(f"duplicate story_id {s.story_id} ({p})")
        out[s.story_id] = s
    for s in out.values():
        if s.parent and s.parent in out:
            raise ValueError(f"{s.story_id}: parent {s.parent!r} is itself a story_id; parents are group ids from stories/tree.json")
    return out


def load_tree(stories_dir) -> dict[str, dict]:
    """父病名（组）的名字：stories/tree.json，{group_id: {name_ja, name_en, note}}。没有文件就空。"""
    p = Path(stories_dir) / "tree.json" if Path(stories_dir).is_dir() else None
    if p is None or not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def group_label(group_id: str, stories: dict[str, "Story"], tree: dict[str, dict]) -> str:
    if group_id in tree:
        t = tree[group_id]
        return f"{t.get('name_ja', group_id)} / {t.get('name_en', group_id)} / {group_id}"
    s = stories.get(group_id)
    if s is not None:
        return f"{s.name_ja} / {s.name_en} / {s.story_id}"
    return group_id


# ---------------------------------------------------------------- 病人侧


@dataclass(frozen=True)
class Observation:
    """一条观察。continuous：value 是词表单位的数值；binary：value 0/1。
    censor=("below", thr) 表示只知道"低于 thr"（定性派生标志），value 为 None。"""

    item: str
    day: float
    value: float | None
    censor: tuple[str, float] | None = None
    source_text: str = ""


@dataclass(frozen=True)
class Exposure:
    drug: str
    start_day: float
    stop_day: float | None = None
    source_text: str = ""


@dataclass(frozen=True)
class Action:
    action_id: str
    day: float
    source_text: str = ""


@dataclass(frozen=True)
class Patient:
    case_id: str
    observations: tuple[Observation, ...]
    exposures: tuple[Exposure, ...] = ()
    actions: tuple[Action, ...] = ()
    now_day: float | None = None
    unmapped: tuple[str, ...] = ()  # 病例里对不到词表的 axis_id（留给前台 LLM）

    def now(self) -> float:
        if self.now_day is not None:
            return float(self.now_day)
        if not self.observations:
            return 0.0
        return max(o.day for o in self.observations)

    def upto(self, day: float) -> "Patient":
        obs = tuple(o for o in self.observations if o.day <= day)
        exps = tuple(
            Exposure(e.drug, e.start_day, None if (e.stop_day is None or e.stop_day > day) else e.stop_day, e.source_text)
            for e in self.exposures
            if e.start_day <= day
        )
        acts = tuple(a for a in self.actions if a.day <= day)
        return Patient(self.case_id, obs, exps, acts, now_day=day, unmapped=self.unmapped)

    def with_observations(self, extra: tuple[Observation, ...]) -> "Patient":
        return Patient(self.case_id, self.observations + extra, self.exposures, self.actions, self.now_day, self.unmapped)

    def timeline_key(self) -> tuple:
        return (
            tuple((e.drug, e.start_day, e.stop_day) for e in self.exposures),
            tuple((a.action_id, a.day) for a in self.actions),
        )

    def items_observed(self) -> set[str]:
        return {o.item for o in self.observations}


@dataclass(frozen=True)
class Policy:
    policy_id: str
    actions: tuple[Action, ...] = ()


NO_POLICY = Policy("natural", ())
