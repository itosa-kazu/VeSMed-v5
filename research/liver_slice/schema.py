"""数据结构：一个"故事"长什么样、一个病人长什么样、来源标签放哪。

术语（日常话）：
- 故事 (Story)      = 一个候选机制，说明"数值为什么这样动"。
- 空格 (FreeParam)  = 故事里留给具体病人去填的未知数，每个故事最多两个（可辨识性规则，代码强制）。
- 人群参数 (Param)  = 从蒸馏文件 / 教科书来的范围，不随病人变，只用中点（或范围中点附近）。
- 来源标签 (Source) = 每个数字是从哪来的：LLM 蒸馏 / 教科书 / 假设 / 病例数据 / 健康参考。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

SOURCE_KINDS = ("llm_distilled", "textbook", "assumed", "case_data", "health_reference")
DRIVERS = ("exposure", "persistent_lesion", "self_limited")
# 每个故事最多三个空格：幅度（severity）、时间（onset_*）、恢复速度（recovery_half_life_days）。
# 第一版只允许两个（时间 + 恢复），在真实病例上幅度被钉死在人群中点、整体偏一倍，拟合检验过不去；
# 幅度是病人之间差一个数量级的东西，必须留给病人填。不允许按化验项各自开空格。
MAX_FREE_PARAMS = 3
ALLOWED_FREE_NAMES = ("severity", "onset_day", "onset_lag_days", "recovery_half_life_days")


@dataclass(frozen=True)
class Source:
    """来源标签。kind 必须是 SOURCE_KINDS 之一；ref 指向文件/条目；note 说明取值依据。"""

    kind: str
    ref: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.kind not in SOURCE_KINDS:
            raise ValueError(f"unknown source kind {self.kind!r}; expected one of {SOURCE_KINDS}")


@dataclass(frozen=True)
class Param:
    """人群级参数：一个范围 + 来源。运行时用 mid()。"""

    name: str
    low: float
    high: float
    source: Source
    log_mid: bool = True

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError(f"param {self.name}: low {self.low} > high {self.high}")

    def mid(self) -> float:
        if self.log_mid and self.low > 0:
            return math.sqrt(self.low * self.high)
        return 0.5 * (self.low + self.high)


@dataclass(frozen=True)
class FreeParam:
    """每个病人要填的空格：一个离散网格。"""

    name: str
    meaning_cn: str
    grid: tuple[float, ...]
    source: Source

    def __post_init__(self) -> None:
        if len(self.grid) < 2:
            raise ValueError(f"free param {self.name} needs a grid of >= 2 values")


@dataclass(frozen=True)
class LabSpec:
    """一项化验：参考上限 (ULN)、健康人典型值（ULN 的倍数）、测量噪声（对数尺度）。"""

    lab: str
    axis_id: str
    unit: str
    uln: float
    baseline_mult: float
    obs_sigma_log: float
    source: Source
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class LabResponse:
    """某项化验对故事"驱动力"的反应方式。

    peak_mult             : 驱动力全开时这项化验会到 ULN 的几倍
    rise_days             : 跟上驱动力需要几天（时间常数）
    lag_days              : 驱动力出现后这项化验延迟几天才开始动
    decay_scale           : 恢复半衰期 = 故事恢复半衰期 × 这个倍数（ALP/胆红素回落比 ALT 慢）
    adapt_half_life_days  : 若设置，驱动力持续时这项化验仍会自行消退（如梗阻时 ALT 早期一过性升高）
    """

    lab: str
    peak_mult: Param
    rise_days: Param
    lag_days: Param
    decay_scale: Param
    adapt_half_life_days: Param | None = None

    def model_sigma_log(self, floor: float) -> float:
        """这项化验的模型噪声（对数尺度）= 峰值范围宽度的 1/4，不低于 floor。

        含义：曲线只精确到它被蒸出来时声明的精度。范围宽的故事对这项化验的预测就松，
        范围窄的就紧——同一条规则对所有故事一视同仁，没有手填的数。
        """
        if self.peak_mult.low <= 0:
            return floor
        width = math.log(self.peak_mult.high) - math.log(self.peak_mult.low)
        return max(floor, width / 4.0)


@dataclass(frozen=True)
class Story:
    story_id: str
    name_cn: str
    driver: str
    responses: dict[str, LabResponse]
    free_params: tuple[FreeParam, ...]
    population: dict[str, Param]
    relieving_actions: tuple[str, ...]
    check_likelihoods: dict[str, Param]
    model_sigma_log: float
    source: Source

    def __post_init__(self) -> None:
        if self.driver not in DRIVERS:
            raise ValueError(f"story {self.story_id}: unknown driver {self.driver!r}")
        if len(self.free_params) > MAX_FREE_PARAMS:
            raise ValueError(
                f"story {self.story_id} has {len(self.free_params)} free params; "
                f"max is {MAX_FREE_PARAMS} (identifiability rule)"
            )
        names = [fp.name for fp in self.free_params]
        if len(set(names)) != len(names):
            raise ValueError(f"story {self.story_id}: duplicate free param names {names}")
        bad = [n for n in names if n not in ALLOWED_FREE_NAMES]
        if bad:
            raise ValueError(f"story {self.story_id}: free params {bad} not allowed; only {ALLOWED_FREE_NAMES}")
        if sum(n in ("onset_day", "onset_lag_days") for n in names) > 1:
            raise ValueError(f"story {self.story_id}: only one timing blank allowed")
        if self.driver in ("exposure", "self_limited") and "recovery_half_life_days" not in names:
            if "recovery_half_life_days" not in self.population:
                raise ValueError(f"story {self.story_id}: needs recovery_half_life_days (free or population)")
        if self.driver == "persistent_lesion" and "recovery_half_life_days" not in self.population:
            raise ValueError(f"story {self.story_id}: persistent_lesion needs population recovery_half_life_days")

    def free_names(self) -> tuple[str, ...]:
        return tuple(fp.name for fp in self.free_params)

    def recovery_half_life(self, free: dict[str, float]) -> float:
        if "recovery_half_life_days" in free:
            return float(free["recovery_half_life_days"])
        return self.population["recovery_half_life_days"].mid()


# ---------------------------------------------------------------- 病人侧


@dataclass(frozen=True)
class Observation:
    lab: str
    day: float
    value: float  # 已换算到 LabSpec.unit


@dataclass(frozen=True)
class Exposure:
    """药物暴露区间。stop_day=None 表示到目前为止还没停。"""

    drug: str
    start_day: float
    stop_day: float | None = None
    source_text: str = ""


@dataclass(frozen=True)
class Action:
    """医生实际做过的事（停药、ERCP……）。这是"观察到的分配"那一格，见 DESIGN_CN.md。"""

    action_id: str
    day: float
    source_text: str = ""


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    day: float
    positive: bool
    source_text: str = ""


@dataclass(frozen=True)
class Patient:
    case_id: str
    observations: tuple[Observation, ...]
    exposures: tuple[Exposure, ...] = ()
    actions: tuple[Action, ...] = ()
    checks: tuple[CheckResult, ...] = ()
    now_day: float | None = None

    def now(self) -> float:
        if self.now_day is not None:
            return float(self.now_day)
        if not self.observations:
            return 0.0
        return max(o.day for o in self.observations)

    def upto(self, day: float) -> "Patient":
        """信息切片：只保留 day 及之前的观察/检查；暴露和动作保留但截断到 day。"""
        obs = tuple(o for o in self.observations if o.day <= day)
        checks = tuple(c for c in self.checks if c.day <= day)
        exps = tuple(
            Exposure(e.drug, e.start_day, None if (e.stop_day is None or e.stop_day > day) else e.stop_day, e.source_text)
            for e in self.exposures
            if e.start_day <= day
        )
        acts = tuple(a for a in self.actions if a.day <= day)
        return Patient(self.case_id, obs, exps, acts, checks, now_day=day)

    def with_observations(self, extra: tuple[Observation, ...]) -> "Patient":
        return Patient(self.case_id, self.observations + extra, self.exposures, self.actions, self.checks, self.now_day)

    def with_checks(self, extra: tuple[CheckResult, ...]) -> "Patient":
        return Patient(self.case_id, self.observations, self.exposures, self.actions, self.checks + extra, self.now_day)

    def timeline_key(self) -> tuple:
        """影响曲线（不影响似然）的部分：暴露和动作。用于缓存。"""
        return (
            tuple((e.drug, e.start_day, e.stop_day) for e in self.exposures),
            tuple((a.action_id, a.day) for a in self.actions),
        )


@dataclass(frozen=True)
class Policy:
    """正向模拟时加在病人时间线上的"假如"：在某天做某个动作。空策略 = 顺其自然。"""

    policy_id: str
    actions: tuple[Action, ...] = ()


@dataclass(frozen=True)
class Catalog:
    """报名表：这个小样认识哪些化验、哪些动作、哪些检查。"""

    labs: dict[str, LabSpec]
    actions: tuple[str, ...]
    checks: tuple[str, ...]
    source: Source = field(default_factory=lambda: Source("assumed", note="catalog"))
