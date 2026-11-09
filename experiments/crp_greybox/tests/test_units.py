"""CRP 灰箱实验 考题 U1–U10（冻结版，第 1 轮，2026-11-09）。

考题就是给单个盒子或整条链出的文献题。写手 AI 可以看全部考题。硬题必须 100% 通过；软题只报偏差，永不 fail。
本文件与 conftest.py 写完即冻结，sha256 在 FROZEN_MANIFEST.json；冻结后不改，要改另开一轮。
期望值全部来自 experiments/crp_greybox/FACTS.md 里有出处的条目；每个用例的 docstring 写期望值与出处。
凭记忆的数字不进本文件。把文献里的话变成可算的检查时，用到的"操作定义"（比如"开始升"算哪一刻）
在各用例 docstring 里写明，它们是本轮的约定，不是文献数。

怎么跑：
    设环境变量 CRP_GREYBOX_BOXES=<一套盒子的目录：liver.json + 五个 disease_<key>.json>
    python -m pytest experiments/crp_greybox/tests/test_units.py -v -rA
    不设时只有 U1 和 U2 的骨架部分能跑，其余标 skip 并写明原因。
    设 CRP_GREYBOX_SOFT_REPORT=<文件> 时，软题的偏差逐行写成 JSON 进那个文件（arm_a/loop.py 用）。

等级：用例名里带 _hard 的是硬题（marker hard），带 _soft 的是软题（marker soft）。
"""
import json
import math
import os
import warnings

import numpy as np
import pytest

from greybox import bathtub, constraints, forward
from greybox.boxes import load_box_set

# ------------------------------------------------------------------ 冻结的期望值（出处见各用例与 FACTS.md）

U1_HALF_LIFE_H = 19.0
U1_TOLERANCE = 0.10
U2_HEALTHY_MAX_MG_L = 5.0
U3_RISE_START_H = 6.0
U3_DOUBLING_H = (5.0, 8.0)
U3_PEAK_H = (36.0, 50.0)
U4_VIRAL_MILD_PEAK_MG_L = (10.0, 40.0)
U4_BACTERIAL_PEAK_MG_L = (40.0, 200.0)
U4_SEVERE_BACTERIAL_ABOVE_MG_L = 200.0
U6_SLE_MAX_MG_L = 10.0
U7_SLE_INFECTION_MIN_PEAK_MG_L = 40.0
U8_MAX_RESIDUAL_FRACTION = 0.10
U8_SOFT_ABS_MAX_MG_L = 30.0
U9_LEVEL = "soft"

MODERATE = 0.5
SEVERE = 1.0
HORIZON_H = 240.0
BACTERIAL = ("bacterial_pneumonia", "acute_pyelonephritis")

# ------------------------------------------------------------------ 公用


def _boxes():
    d = os.environ.get("CRP_GREYBOX_BOXES")
    if not d:
        pytest.skip("CRP_GREYBOX_BOXES not set: no box set to examine yet (boxes are written after the tests are frozen)")
    return load_box_set(d)


@pytest.fixture(scope="module")
def boxes():
    return _boxes()


def soft_report(test_id, expected, observed, within, source):
    """软题：记偏差，不 fail。"""
    rec = {"test": test_id, "expected": expected, "observed": observed, "within_expectation": bool(within), "source": source}
    warnings.warn(f"SOFT {test_id}: {json.dumps(rec, ensure_ascii=False)}", stacklevel=2)
    print(f"SOFT {json.dumps(rec, ensure_ascii=False)}")
    path = os.environ.get("CRP_GREYBOX_SOFT_REPORT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _course(boxes, key, severity, **scenario):
    tr = forward.run(boxes, forward.Scenario(key, severity, **scenario), HORIZON_H)
    keep = tr.t_h >= 0
    return tr.t_h[keep], tr.crp_mg_l[keep]


def _peak(t, c):
    i = int(np.argmax(c))
    return float(t[i]), float(c[i])


# ------------------------------------------------------------------ U1


@pytest.mark.hard
def test_U1_hard_production_zero_halves_every_half_life():
    """U1（硬）产量突然归零 → CRP 每 19 小时减半（±10%）。

    期望：从任意浓度起、产量为 0 时，减半时间在 19 × (1 ± 0.10) 小时内，且每过一个半衰期都减半。
    出处：Vigushin DM, Pepys MB, Hawkins PN. J Clin Invest 1993;91(4):1351-7，PMID 8473487，DOI 10.1172/JCI116336
    （放射性碘标记 CRP：健康人 8 例半衰期 18.8 (SD 3.9) 小时，各病组与对照无差别 P = 0.382，"The 19-h half-life"）；
    Pepys MB, Hirschfield GM. J Clin Invest 2003;111:1805-12，PMID 12813013（"about 19 hours and is constant under all
    conditions of health and disease"）；StatPearls「Acute Inflammatory Response」NBK556083（19 小时）。
    StatPearls「Physiology, Acute Phase Reactants」NBK519570 写 24 小时，该句无引用，未找到一手出处。见 FACTS.md U1 条。
    操作定义：在浴缸代码上直接跑（这是整条链里唯一与盒子无关的部分）。
    """
    t = np.arange(0.0, 5 * U1_HALF_LIFE_H + 1, 0.25)
    c = bathtub.simulate(t, np.zeros_like(t), 200.0)
    for n in range(1, 5):
        target = 200.0 / 2**n
        t_half = float(np.interp(-target, -c, t))  # c 递减
        assert abs(t_half / n - U1_HALF_LIFE_H) <= U1_TOLERANCE * U1_HALF_LIFE_H


# ------------------------------------------------------------------ U2


@pytest.mark.hard
def test_U2_hard_healthy_steady_state_below_5_skeleton():
    """U2（硬，骨架部分）健康、无推无刹 → 稳态低于 5 mg/L。

    期望：固定的基础产量算出的健康稳态 < 5 mg/L。
    出处：StatPearls「Acute Inflammatory Response」NBK556083（"CRP is usually present in plasma below 5 mg/L"）。
    见 FACTS.md U2 条。
    """
    assert bathtub.BASAL_PRODUCTION_MG_L_PER_H / bathtub.K_PER_H < U2_HEALTHY_MAX_MG_L


@pytest.mark.hard
def test_U2_hard_healthy_steady_state_below_5_liver_box(boxes):
    """U2（硬，盒子部分）同上，用肝脏盒算：推 0、刹 0、不阻断、肝能力 1、z = 0 时的产量，稳态 < 5 mg/L。

    出处同上。
    """
    p = float(boxes.liver.production(0.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    assert p / bathtub.K_PER_H < U2_HEALTHY_MAX_MG_L


# ------------------------------------------------------------------ U3


@pytest.mark.soft
@pytest.mark.parametrize("key", BACTERIAL)
def test_U3_soft_moderate_bacterial_time_course(boxes, key):
    """U3（软）中等严重度（0.5）的急性细菌性刺激：约 6 小时开始升，上升期 5–8 小时翻倍，36–50 小时达峰。

    出处：StatPearls「Acute Renal Colic」NBK431091（"begins to increase 6 hours after the initial inflammatory event,
    doubling every 8 hours, and peaks by 36 to 50 hours"，引 Pepys 2003）；StatPearls「Acute Inflammatory Response」
    NBK556083（"doubling within 5 to 8 hours"）；StatPearls「Physiology, Acute Phase Reactants」NBK519570（4–6 小时开始升、
    36–50 小时达峰）；Pepys & Hirschfield 2003 PMID 12813013（约 6 小时超过 5 mg/L、约 48 小时达峰）。见 FACTS.md U3 条。
    操作定义（本轮约定）：
    - 开始升 = 起病后 CRP 第一次达到 0 点值的 2 倍；期望 6 小时，报差值，±3 小时内算符合。
    - 翻倍时间 = 从"达到 0 点值的 4 倍"到"达到峰值一半"这段的平均翻倍时间；期望落在 5–8 小时。
    - 达峰 = 0–240 小时内最高点的时刻；期望落在 36–50 小时。
    """
    t, c = _course(boxes, key, MODERATE)
    c0 = float(c[0])
    t_peak, c_peak = _peak(t, c)
    above2 = np.nonzero(c >= 2 * c0)[0]
    rise = float(t[above2[0]]) if len(above2) else None
    soft_report(f"U3[{key}].rise_start_h", U3_RISE_START_H, rise, rise is not None and abs(rise - U3_RISE_START_H) <= 3.0,
                "StatPearls Acute Renal Colic")
    i4 = np.nonzero(c >= 4 * c0)[0]
    ih = np.nonzero(c >= 0.5 * c_peak)[0]
    dbl = None
    if len(i4) and len(ih) and ih[0] > i4[0] and c[ih[0]] > c[i4[0]]:
        dbl = float((t[ih[0]] - t[i4[0]]) * math.log(2) / math.log(c[ih[0]] / c[i4[0]]))
    soft_report(f"U3[{key}].doubling_h", list(U3_DOUBLING_H), dbl, dbl is not None and U3_DOUBLING_H[0] <= dbl <= U3_DOUBLING_H[1],
                "StatPearls Acute Inflammatory Response; Acute Renal Colic")
    soft_report(f"U3[{key}].peak_h", list(U3_PEAK_H), t_peak, U3_PEAK_H[0] <= t_peak <= U3_PEAK_H[1], "StatPearls Acute Renal Colic")


# ------------------------------------------------------------------ U4


@pytest.mark.soft
def test_U4_soft_peak_ranges(boxes):
    """U4（软）峰值区间：病毒或轻度炎症 10–40 mg/L；细菌 40–200 mg/L；> 200 mg/L 见于重症细菌感染。

    出处：StatPearls「Acute Inflammatory Response」NBK556083（"mild inflammation and viral infections ... 10 to 40 mg/L
    ... bacterial infection result in 40 to 200 mg/L ... exceeding 200 mg/L are typically observed in severe bacterial
    infections and burns"）。见 FACTS.md U4 条。
    操作定义（本轮约定）：
    - influenza_covid19 严重度 0.5 的 0–240 小时峰值落在 10–40；
    - 两个细菌病严重度 0.5 的峰值落在 40–200；
    - 两个细菌病严重度 1.0 的峰值 > 200。
    """
    _, c = _course(boxes, "influenza_covid19", MODERATE)
    pk = float(c.max())
    soft_report("U4[influenza_covid19@0.5].peak_mg_l", list(U4_VIRAL_MILD_PEAK_MG_L), pk,
                U4_VIRAL_MILD_PEAK_MG_L[0] <= pk <= U4_VIRAL_MILD_PEAK_MG_L[1], "StatPearls Acute Inflammatory Response")
    for key in BACTERIAL:
        _, c = _course(boxes, key, MODERATE)
        pk = float(c.max())
        soft_report(f"U4[{key}@0.5].peak_mg_l", list(U4_BACTERIAL_PEAK_MG_L), pk,
                    U4_BACTERIAL_PEAK_MG_L[0] <= pk <= U4_BACTERIAL_PEAK_MG_L[1], "StatPearls Acute Inflammatory Response")
        _, c = _course(boxes, key, SEVERE)
        pk = float(c.max())
        soft_report(f"U4[{key}@1.0].peak_mg_l", f"> {U4_SEVERE_BACTERIAL_ABOVE_MG_L}", pk,
                    pk > U4_SEVERE_BACTERIAL_ABOVE_MG_L, "StatPearls Acute Inflammatory Response")


# ------------------------------------------------------------------ U5


@pytest.mark.hard
def test_U5_hard_brake_lowers_production(boxes):
    """U5（硬，只管方向）同样的推＋高刹 → 产量低于单纯推。

    期望：推为 0.5、1.0、1.5 时，刹 = 1 的产量严格低于刹 = 0 的产量（不阻断、肝能力 1、z = 0）。
    出处：Enocsson H, et al. Arthritis Rheum 2009;60(12):3755-60，PMID 19950271，DOI 10.1002/art.25042（IFN-α 抑制
    CRP 启动子活性与分泌，混合 IFN-α 1,000 IU/ml 抑制 56%，原代人肝细胞上证实；体外）。见 FACTS.md U5 条。
    """
    for push in (0.5, 1.0, 1.5):
        free = float(boxes.liver.production(push, 0.0, 0.0, 1.0, 0.0, 0.0))
        braked = float(boxes.liver.production(push, 1.0, 0.0, 1.0, 0.0, 0.0))
        assert braked < free, f"push {push}: braked {braked} !< free {free}"


# ------------------------------------------------------------------ U6、U7


@pytest.mark.soft
def test_U6_soft_active_sle_crp_mostly_normal(boxes):
    """U6（软）SLE 活動期 / active SLE、无漿膜炎 / serositis、无感染 → CRP 多在正常范围。

    出处：StatPearls「Physiology, Acute Phase Reactants」NBK519570（"In patients with systemic lupus erythematosus (SLE),
    CRP is often within normal limits"；同章 "The normal range for CRP is between 2 and 10 mg/L"）。见 FACTS.md U6 条。
    操作定义（本轮约定）：sle_active_no_infection 严重度 0.5、0–240 小时内 CRP 最高值 < 10 mg/L
    （10 = 同一章正常范围的上沿，也是 U4 出处里"病毒或轻度炎症"区间的下沿）。
    """
    _, c = _course(boxes, "sle_active_no_infection", MODERATE)
    mx = float(c.max())
    soft_report("U6[sle_active_no_infection@0.5].max_mg_l", f"< {U6_SLE_MAX_MG_L}", mx, mx < U6_SLE_MAX_MG_L,
                "StatPearls Physiology, Acute Phase Reactants")


@pytest.mark.soft
def test_U7_soft_sle_with_bacterial_infection_crp_clearly_high(boxes):
    """U7（软）SLE＋細菌感染 / SLE with bacterial infection → CRP 明显升高。

    出处：StatPearls「Physiology, Acute Phase Reactants」NBK519570（"In SLE patients with elevated high-sensitivity CRP
    (hsCRP), an infection should be ruled out because elevated hsCRP is a predictor of active infection with high
    specificity"）。见 FACTS.md U7 条。
    操作定义（本轮约定）：sle_with_bacterial_infection 严重度 0.5、0–240 小时峰值 ≥ 40 mg/L
    （40 = U4 同一出处里细菌区间的下沿）。
    """
    _, c = _course(boxes, "sle_with_bacterial_infection", MODERATE)
    pk = float(c.max())
    soft_report("U7[sle_with_bacterial_infection@0.5].peak_mg_l", f">= {U7_SLE_INFECTION_MIN_PEAK_MG_L}", pk,
                pk >= U7_SLE_INFECTION_MIN_PEAK_MG_L, "StatPearls Physiology, Acute Phase Reactants")


# ------------------------------------------------------------------ U8


def _u8_rises(boxes, severity):
    _, c_open = _course(boxes, "bacterial_pneumonia", severity)
    _, c_block = _course(boxes, "bacterial_pneumonia", severity, block_constant=1.0)
    healthy = float(boxes.liver.production(0.0, 0.0, 0.0, 1.0, 0.0, 0.0)) / bathtub.K_PER_H
    return float(c_open.max()), float(c_block.max()), healthy


@pytest.mark.hard
def test_U8_hard_tocilizumab_moderate_push_below_10_percent(boxes):
    """U8a（硬）中等的推＋トシリズマブ / tocilizumab 持续给药（阻断 = 1）→ CRP 升高量压到不阻断时的 10% 以下。

    期望：細菌性肺炎 / bacterial pneumonia 严重度 0.5、整个病程阻断 = 1 时，0–240 小时内 CRP 比健康稳态多出来的
    最高量 ≤ 不阻断时那个量的 0.10 倍（U8_MAX_RESIDUAL_FRACTION）。
    出处：Nagai Y, et al. Mod Rheumatol 2019;29:782-7（PMID 30132358；市中肺炎 / community-acquired pneumonia 诊断时
    CRP 中位数 トシリズマブ 组 0.09 mg/dL vs TNF 阻害薬 组 6.76 mg/dL）；Hirao M, et al. Ann Rheum Dis 2009;68:654-7
    （PMID 18519424；关节手术后 22 例中 18 例 CRP 不升，其余 4 例升 0.1–1.0 mg/dL，对照组术后第 1 天 5.5 mg/dL）；
    アクテムラ 添付文書（点滴静注用 2026年9月改訂 第8版 警告 1.1、8.4：急性期反応（発熱、CRP増加等）は抑制される）。
    阈值取舍见 FACTS.md U8 条。
    """
    open_peak, block_peak, healthy = _u8_rises(boxes, MODERATE)
    rise_open, rise_block = open_peak - healthy, block_peak - healthy
    assert rise_open > 0, "no CRP rise without blockade: cannot test suppression"
    assert rise_block <= U8_MAX_RESIDUAL_FRACTION * rise_open, f"blocked rise {rise_block:.2f} > {U8_MAX_RESIDUAL_FRACTION} × {rise_open:.2f}"


@pytest.mark.hard
def test_U8_hard_tocilizumab_strong_push_direction_only(boxes):
    """U8b（硬，只管方向）强推（严重度 1.0）＋阻断 = 1 → CRP 峰值严格低于不阻断时。

    强推下不要求 10%：Berman M, et al. Life (Basel) 2021;11:258（PMID 33804790）有一例 トシリズマブ 治疗中的重症肺炎
    CRP 一天内 8 → 127 mg/L；Hirao 2009 讨论里也写重症感染的 IL-6 量常规剂量挡不住。见 FACTS.md U8 条。
    """
    open_peak, block_peak, _ = _u8_rises(boxes, SEVERE)
    assert block_peak < open_peak


@pytest.mark.soft
def test_U8_soft_tocilizumab_moderate_push_absolute_below_30(boxes):
    """U8c（软）中等的推（严重度 0.5）＋阻断 = 1 → CRP 峰值 < 30 mg/L。

    出处：Nagai 2019（トシリズマブ 组诊断时 CRP 范围上限 2.5 mg/dL = 25 mg/L）；Berman 2021（9 次严重感染入院 CRP
    0.03–16 mg/L）。见 FACTS.md U8 条。
    """
    _, block_peak, _ = _u8_rises(boxes, MODERATE)
    soft_report("U8c[bacterial_pneumonia@0.5,block=1].peak_mg_l", f"< {U8_SOFT_ABS_MAX_MG_L}", block_peak,
                block_peak < U8_SOFT_ABS_MAX_MG_L, "Nagai 2019 PMID 30132358; Berman 2021 PMID 33804790")


# ------------------------------------------------------------------ U9


@pytest.mark.soft
def test_U9_soft_lower_liver_capacity_lowers_crp(boxes):
    """U9（软，方向待观察）肝能力下降 → 同样的推下 CRP 更低。

    期望：細菌性肺炎 / bacterial pneumonia 严重度 0.5，肝能力 1/3（肝硬変非代償 / decompensated cirrhosis 对应的值）
    的峰值低于肝能力 1 的峰值；报两者之比。
    出处与定级理由：FACTS.md U9 条（劇症肝不全 / fulminant hepatic failure：Silvestre 2010 PMID 20381293，CRP 明显低、
    有时测不出；肝硬変 / cirrhosis：Park 2005 PMID 15808312 E. coli 菌血症 CRP 中位数 6.2 vs 14.6 mg/dL，
    但 Bota 2005 PMID 16310518、Janum 2011 PMID 21905978 无显著差别、无 Child-Pugh 梯度 → 定为软题）。注意"对肝能力单调不减"本身是 CEO 规格里的硬约束，由 U10 的网格扫描查；
    本题查的是"严格更低、低多少"。
    """
    _, c_full = _course(boxes, "bacterial_pneumonia", MODERATE)
    _, c_weak = _course(boxes, "bacterial_pneumonia", MODERATE, liver_capacity=1.0 / 3.0)
    ratio = float(c_weak.max()) / float(c_full.max())
    soft_report("U9[bacterial_pneumonia@0.5].peak_ratio_liver_1/3_vs_1", "< 1", ratio, ratio < 1.0, "FACTS.md U9")


# ------------------------------------------------------------------ U10


@pytest.mark.hard
def test_U10_hard_grid_scan_every_box(boxes):
    """U10（硬）每个盒子对每个输入做网格扫描，不违背硬约束。

    期望：greybox/constraints.py 的 check_box_set 不抛错——肝脏盒产量有限且 ≥ 0、对推单调不减、对刹单调不增、
    对肝能力单调不减、阻断 = 1 时推的响应 ≤ 不阻断时的 0.10 倍；五个疾病盒的推与刹都在 0 到 1、起病前为 0。
    出处：CEO 任务书「结构规格 · 硬约束」。
    """
    assert set(boxes.diseases) == {"bacterial_pneumonia", "acute_pyelonephritis", "influenza_covid19",
                                   "sle_active_no_infection", "adult_onset_still"}
    constraints.check_box_set(boxes)
    assert constraints.U8_MAX_RESIDUAL_FRACTION == U8_MAX_RESIDUAL_FRACTION
