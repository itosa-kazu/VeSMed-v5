"""三个故事 + 三项化验 + 报名表。

数字来源（每个都带标签）：
- llm_distilled : 取自 distillations/v5_D-*.json（Claude 蒸馏的范围），ref 指到具体条目
- textbook      : 公认的临床定义/经验值（如 DILI 肝细胞型 ALT ≥ 5×ULN）
- assumed       : 为让小样能跑而设的值，明确承认没有出处

单位约定：所有曲线在"ULN 倍数"的对数尺度上计算；ULN 取常见成人参考上限。
"""
from __future__ import annotations

from .schema import Catalog, FreeParam, LabResponse, LabSpec, Param, Source, Story

# ---------------------------------------------------------------- 化验
_HR = "health_reference/v1_core_axes.json"
LABS: dict[str, LabSpec] = {
    "alt": LabSpec(
        lab="alt",
        axis_id="serum_alt",
        unit="U/L",
        uln=40.0,
        baseline_mult=0.5,
        obs_sigma_log=0.15,
        source=Source("health_reference", f"{_HR}#serum_alt", "baseline 7-56 U/L; ULN 40 取常用上限"),
        aliases=("serum_alt", "alanine_aminotransferase", "alt"),
    ),
    "alp": LabSpec(
        lab="alp",
        axis_id="serum_alkaline_phosphatase",
        unit="U/L",
        uln=120.0,
        baseline_mult=0.7,
        obs_sigma_log=0.12,
        source=Source("llm_distilled", "distillations/v5_D-ACUTE-CHOLANGITIS.json#axes.serum_alkaline_phosphatase", "baseline 40-130"),
        aliases=("serum_alkaline_phosphatase", "alkaline_phosphatase", "serum_alp", "alp"),
    ),
    "bili": LabSpec(
        lab="bili",
        axis_id="serum_bilirubin_total",
        unit="mg/dL",
        uln=1.2,
        baseline_mult=0.5,
        obs_sigma_log=0.20,
        source=Source("health_reference", f"{_HR}#serum_bilirubin_total", "baseline 0.3-1.2 mg/dL"),
        aliases=("serum_bilirubin_total", "total_bilirubin", "bilirubin_total", "bili"),
    ),
}

ULTRASOUND = "ultrasound_ducts"  # 超声见胆管扩张（是/否）
STOP_DRUG = "stop_suspected_drug"
ERCP = "ercp_biliary_drainage"

CATALOG = Catalog(
    labs=LABS,
    actions=(STOP_DRUG, ERCP),
    checks=(ULTRASOUND, "repeat_alt", "repeat_alp", "repeat_bili", "repeat_all"),
    source=Source("assumed", note="小样报名表：3 项化验、2 个动作、1 个影像检查 + 复查"),
)

# ---------------------------------------------------------------- 公共来源
_CHOL = "distillations/v5_D-ACUTE-CHOLANGITIS.json"
_ALF = "distillations/v5_D-ACUTE-LIVER-FAILURE.json"
_HAV = "distillations/v5_D-ACUTE-HEPATITIS-A.json"


def _p(name: str, low: float, high: float, kind: str, ref: str = "", note: str = "", log_mid: bool = True) -> Param:
    return Param(name, low, high, Source(kind, ref, note), log_mid=log_mid)


# 幅度空格：按对数幅度缩放所有化验的"超出健康值的部分"，三项化验之间的比例（故事的指纹）不变。
SEVERITY = FreeParam(
    "severity",
    "这个病人的幅度（1 = 蒸馏范围中点；0.5 ≈ 轻一个量级的一半；1.5 ≈ 重半个量级）",
    (0.5, 0.75, 1.0, 1.25, 1.5),
    Source("assumed", note="病人之间峰值差一个数量级是常态；只开一个共同幅度，不按化验项各开"),
)


# ---------------------------------------------------------------- 故事 1a/1b：药物性肝损伤（肝细胞型），两个表型
#
# 第一版只有一个 DILI 故事（潜伏期 3-90 天、爬升 2-6 天、停药即恢复）。拿到两份真实 DILI 病例后发现：
#   - 呋喃妥因：4 剂之内、一天之内 ALT 冲到 8×ULN，随后每 1-2 天减半 —— 急性（免疫过敏/再暴露型）
#   - 卡马替尼：持续服药 4 周缓慢爬升，停药后仍平台两周才回落 —— 缓慢累积（特异质/代谢型）
# 把一个故事拉宽到两者都能解释，它就什么都能解释、再也划不掉。所以按教科书上的 DILI 表型拆成两个故事。
# 这是看过那两份病例之后做的结构改动；真正的检验是下一份没见过的 DILI 病例。


def _dili(story_id: str, name_cn: str, lag_grid: tuple[float, ...], rise: tuple[float, float], carry: tuple[float, float], hl_grid: tuple[float, ...], note: str, alp_lag: tuple[float, float] = (1.0, 3.0), bili_lag: tuple[float, float] = (1.0, 5.0)) -> Story:
    return Story(
        story_id=story_id,
        name_cn=name_cn,
        driver="exposure",
        responses={
            "alt": LabResponse(
                lab="alt",
                peak_mult=_p("alt_peak_mult", 5.0, 50.0, "textbook", note="肝细胞型 DILI 定义 ALT ≥ 5×ULN；常见 5-50×"),
                rise_days=_p("alt_rise_days", rise[0], rise[1], "textbook", note="损伤一旦开始，ALT 升到平台需要的时间（表型决定）"),
                lag_days=_p("alt_lag_days", 0.0, 0.0, "assumed", log_mid=False),
                decay_scale=_p("alt_decay_scale", 1.0, 1.0, "assumed", note="ALT 用故事的恢复半衰期"),
            ),
            "alp": LabResponse(
                lab="alp",
                peak_mult=_p("alp_peak_mult", 1.0, 2.5, "textbook", note="肝细胞型 ALP 轻度升高，R 值 ≥ 5"),
                rise_days=_p("alp_rise_days", max(rise[0], 0.5), max(rise[1], 2.0), "assumed"),
                lag_days=_p("alp_lag_days", alp_lag[0], alp_lag[1], "assumed", log_mid=False),
                decay_scale=_p("alp_decay_scale", 2.0, 2.0, "assumed", note="ALP 半衰期长，回落慢"),
            ),
            "bili": LabResponse(
                lab="bili",
                peak_mult=_p("bili_peak_mult", 1.0, 10.0, "textbook", note="Hy's law：ALT≥3× 且 bili≥2× 为重症；多数 <10×"),
                rise_days=_p("bili_rise_days", max(rise[0], 0.5), max(rise[1], 2.0), "assumed"),
                lag_days=_p("bili_lag_days", bili_lag[0], bili_lag[1], "assumed", note="胆红素相对转氨酶的滞后（表型决定）", log_mid=False),
                decay_scale=_p("bili_decay_scale", 1.5, 1.5, "assumed"),
            ),
        },
        free_params=(
            FreeParam("onset_lag_days", "开始吃药后多少天肝开始受伤（个体潜伏期）", lag_grid, Source("textbook", note="RUCAM 潜伏期分档")),
            FreeParam(
                "recovery_half_life_days",
                "损伤停止后 ALT 每过多少天减半（个体恢复速度）",
                hl_grid,
                Source("llm_distilled", f"{_ALF}#axes.serum_alt.decline_half_life_days", "ALF 叶 1-14 天；网格按表型取段"),
            ),
            SEVERITY,
        ),
        population={
            "carryover_after_stop_days": _p("carryover_after_stop_days", carry[0], carry[1], "textbook", note="停药后损伤仍持续的天数（v5 治疗 schema 的 carryover_after_stop_days 同义）"),
        },
        relieving_actions=(STOP_DRUG,),
        check_likelihoods={ULTRASOUND: _p("p_ultrasound_positive", 0.03, 0.08, "assumed", note="DILI 时胆管不扩张；假阳性率")},
        model_sigma_log=0.20,  # 模型噪声下限；实际每项化验用 LabResponse.model_sigma_log（蒸馏范围宽度/4）
        source=Source("textbook", note=note),
    )


DILI_ACUTE = _dili(
    "dili_acute",
    "药物性肝损伤（急性/免疫过敏型）",
    lag_grid=(0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 7.0),
    rise=(0.25, 1.0),
    carry=(0.25, 2.0),
    hl_grid=(1.0, 1.5, 2.0, 3.0, 5.0, 8.0),
    note="仓库没有 DILI 蒸馏叶；急性表型：数小时到数天内起病，三项化验同步动，停药后很快回落（呋喃妥因、阿莫西林克拉维酸再暴露等）。ALP/胆红素延迟按表型设为 0-0.5 天——这一条是在看过呋喃妥因病例后改的，之后冻结",
    alp_lag=(0.0, 0.5),
    bili_lag=(0.0, 0.5),
)

DILI_SLOW = _dili(
    "dili_slow",
    "药物性肝损伤（缓慢累积/特异质型）",
    lag_grid=(7.0, 14.0, 21.0, 35.0, 56.0, 90.0, 120.0),
    rise=(5.0, 21.0),
    carry=(3.0, 14.0),
    hl_grid=(2.0, 3.0, 5.0, 8.0, 12.0, 20.0),
    note="仓库没有 DILI 蒸馏叶；缓慢表型：服药数周到数月后起病，数周爬升，停药后仍有惯性（异烟肼、激酶抑制剂等）",
)

# ---------------------------------------------------------------- 故事 2：胆道梗阻
OBSTRUCTION = Story(
    story_id="obstruction",
    name_cn="胆道梗阻（结石/狭窄）",
    driver="persistent_lesion",
    responses={
        "alt": LabResponse(
            lab="alt",
            peak_mult=_p("alt_peak_mult", 2.0, 15.0, "llm_distilled", f"{_CHOL}#axes.serum_alt.peak_value_range", "80-600 U/L ÷ ULN 40"),
            rise_days=_p("alt_rise_days", 0.5, 1.5, "llm_distilled", f"{_CHOL}#axes.serum_alt.peak_day_range", "peak day 0-3"),
            lag_days=_p("alt_lag_days", 0.0, 0.0, "assumed", log_mid=False),
            decay_scale=_p("alt_decay_scale", 1.0, 1.0, "assumed"),
            adapt_half_life_days=_p("alt_adapt_half_life", 2.0, 7.0, "llm_distilled", f"{_CHOL}#axes.serum_alt.decline_half_life_days", "梗阻持续时 ALT 仍自行回落（结石通过型尖峰）"),
        ),
        "alp": LabResponse(
            lab="alp",
            peak_mult=_p("alp_peak_mult", 1.7, 6.7, "llm_distilled", f"{_CHOL}#axes.serum_alkaline_phosphatase.peak_value_range", "200-800 U/L ÷ ULN 120"),
            rise_days=_p("alp_rise_days", 2.0, 5.0, "llm_distilled", f"{_CHOL}#axes.serum_alkaline_phosphatase.peak_day_range", "peak day 2-7"),
            lag_days=_p("alp_lag_days", 1.0, 4.0, "llm_distilled", f"{_CHOL}#mechanism_edges.M_AC_HEPATOCELLULAR_CHOLESTATIC_INJURY->serum_alkaline_phosphatase.lag_days_range"),
            decay_scale=_p("alp_decay_scale", 3.0, 3.0, "llm_distilled", f"{_CHOL}#axes.serum_alkaline_phosphatase.decline_half_life_days", "7-28 天，约为 ALT 的 3 倍"),
        ),
        "bili": LabResponse(
            lab="bili",
            peak_mult=_p("bili_peak_mult", 1.7, 12.5, "llm_distilled", f"{_CHOL}#axes.serum_bilirubin_total.peak_value_range", "2-15 mg/dL ÷ ULN 1.2"),
            rise_days=_p("bili_rise_days", 1.0, 3.0, "llm_distilled", f"{_CHOL}#axes.serum_bilirubin_total.peak_day_range", "peak day 1-5"),
            lag_days=_p("bili_lag_days", 0.0, 3.0, "llm_distilled", f"{_CHOL}#mechanism_edges.M_AC_HEPATOCELLULAR_CHOLESTATIC_INJURY->serum_bilirubin_total.lag_days_range", log_mid=False),
            decay_scale=_p("bili_decay_scale", 1.5, 1.5, "assumed"),
        ),
    },
    free_params=(
        FreeParam(
            "onset_day",
            "梗阻从哪天开始（相对就诊日，负数=就诊前）",
            (-14.0, -10.0, -7.0, -5.0, -3.0, -2.0, -1.0, 0.0),
            Source("assumed", note="就诊前两周内"),
        ),
        SEVERITY,
    ),
    population={
        "recovery_half_life_days": _p("recovery_half_life_days", 3.0, 10.0, "llm_distilled", f"{_CHOL}#latent_mechanisms.M_AC_HEPATOCELLULAR_CHOLESTATIC_INJURY.decline_half_life_days", "2-10 天（解除梗阻后）"),
    },
    relieving_actions=(ERCP,),
    check_likelihoods={ULTRASOUND: _p("p_ultrasound_positive", 0.75, 0.90, "textbook", note="超声对胆管扩张的敏感度")},
    model_sigma_log=0.20,  # 模型噪声下限；实际每项化验用 LabResponse.model_sigma_log（蒸馏范围宽度/4）
    source=Source("llm_distilled", _CHOL, "从胆管炎叶里抽出 M_AC_BILIARY_OBSTRUCTION → 胆汁淤积损伤 → 三项化验这一支；去掉感染部分"),
)

# ---------------------------------------------------------------- 故事 3：急性病毒性肝炎（自限）
VIRAL = Story(
    story_id="viral",
    name_cn="急性病毒性肝炎（自限型）",
    driver="self_limited",
    responses={
        "alt": LabResponse(
            lab="alt",
            peak_mult=_p("alt_peak_mult", 7.5, 150.0, "llm_distilled", f"{_HAV}#axes.serum_alt.peak_value_range", "300-12000 U/L ÷ ULN 40，下限略放宽"),
            rise_days=_p("alt_rise_days", 3.0, 7.0, "llm_distilled", f"{_HAV}#axes.serum_alt.peak_day_range"),
            lag_days=_p("alt_lag_days", 0.0, 0.0, "assumed", log_mid=False),
            decay_scale=_p("alt_decay_scale", 1.0, 1.0, "assumed"),
        ),
        "alp": LabResponse(
            lab="alp",
            peak_mult=_p("alp_peak_mult", 0.9, 4.0, "llm_distilled", f"{_HAV}#axes.serum_alkaline_phosphatase.peak_value_range", "100-800 ÷ 120"),
            rise_days=_p("alp_rise_days", 5.0, 10.0, "assumed"),
            lag_days=_p("alp_lag_days", 2.0, 6.0, "llm_distilled", f"{_HAV}#mechanism_edges.M_HAV_CANALICULAR_CHOLESTASIS_AND_BILE_DUCTULAR_REACTION->serum_alkaline_phosphatase.lag_days_range", "1-21 天，取前段"),
            decay_scale=_p("alp_decay_scale", 3.0, 3.0, "assumed"),
        ),
        "bili": LabResponse(
            lab="bili",
            peak_mult=_p("bili_peak_mult", 1.5, 25.0, "llm_distilled", f"{_HAV}#axes.serum_bilirubin_total.peak_value_range", "1.5-35 mg/dL ÷ 1.2，上限收紧"),
            rise_days=_p("bili_rise_days", 3.0, 7.0, "assumed"),
            lag_days=_p("bili_lag_days", 3.0, 8.0, "llm_distilled", f"{_HAV}#mechanism_edges.M_HAV_ADAPTIVE_IMMUNE_HEPATOCELLULAR_INJURY->serum_bilirubin_total.lag_days_range", "1-14 天"),
            decay_scale=_p("bili_decay_scale", 2.0, 2.0, "assumed", note="胆红素回落比 ALT 慢；淤胆型可更慢"),
        ),
    },
    free_params=(
        FreeParam(
            "onset_day",
            "肝损伤从哪天开始（相对就诊日）",
            (-21.0, -14.0, -10.0, -7.0, -5.0, -3.0, -1.0),
            Source("assumed", note="就诊前三周内"),
        ),
        FreeParam(
            "recovery_half_life_days",
            "高峰过后 ALT 每过多少天减半",
            (2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 30.0),
            Source("llm_distilled", f"{_HAV}#axes.serum_alt.decline_half_life_days", "3-30 天；下探到 2 覆盖快恢复"),
        ),
        SEVERITY,
    ),
    population={
        "plateau_days": _p("plateau_days", 3.0, 10.0, "llm_distilled", f"{_HAV}#axes.serum_alt.plateau_duration_days", "0-21 天，取中段"),
    },
    relieving_actions=(),
    check_likelihoods={ULTRASOUND: _p("p_ultrasound_positive", 0.03, 0.08, "assumed")},
    model_sigma_log=0.20,  # 模型噪声下限；实际每项化验用 LabResponse.model_sigma_log（蒸馏范围宽度/4）
    source=Source("llm_distilled", _HAV, "从甲肝叶抽出 免疫性肝细胞损伤 → ALT/胆红素，淤胆反应 → ALP 这两支"),
)

ALL_STORIES: dict[str, Story] = {s.story_id: s for s in (DILI_ACUTE, DILI_SLOW, OBSTRUCTION, VIRAL)}
# 小样最初的名单：只有药物性肝损伤和胆道梗阻（没有病毒性肝炎）——用来测"真故事不在名单上时会不会乱加冕"
NO_VIRAL: dict[str, Story] = {s.story_id: s for s in (DILI_ACUTE, DILI_SLOW, OBSTRUCTION)}
DILI_IDS = ("dili_acute", "dili_slow")


def stories_by_ids(ids: tuple[str, ...] | list[str]) -> dict[str, Story]:
    out = {}
    for i in ids:
        if i not in ALL_STORIES:
            raise KeyError(f"unknown story {i!r}; known: {tuple(ALL_STORIES)}")
        out[i] = ALL_STORIES[i]
    return out
