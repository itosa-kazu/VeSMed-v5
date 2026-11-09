# B 臂（梯度拟合）练习报告

本节在拟合开始前写定（2026-11-10 00:0x JST，与 arm_b/fit.py 的 SOFT_PENALTY_WEIGHT 同一个 commit），之后不改；第 2 节起由 arm_b/run_fit.py 在整晚拟合结束时写。

## 1. λ 与理由（拟合前写定）

- λ = SOFT_PENALTY_WEIGHT = 1/26 ≈ 0.038462。
- 理由：一条软题记录的偏差按"一个练习病例"的分量算。主指标是 26 个练习病例的 |ln 预测 − ln 实测|（先例内平均、再例间平均），每例权重 1/26；软题偏差也量成对数单位，所以每条软题记录也给 1/26。只用到练习集的例数，保留集与任何别的东西都没参与，定了以后不动。
- 软题偏差怎么量（定义全部来自冻结考题 tests/test_units.py 自己交给 soft_report 的记录）：每条记录的期望区间读它的 expected（[lo, hi]、"> x"、">= x"、"< x"；U3 开始升是 6 ± 3 小时，±3 取自 test_units.py:156 的判断式）；在区间里偏差 = 0，在区间外 = |ln(观测 / 最近的端点)|；观测不存在或 ≤ 0（如曲线从未升到 0 点值的 2 倍）记 ln 10。每次都核对按区间判的"在不在范围内"与考题自己记的 within_expectation 一致，不一致报错。共 15 条软题记录（U3 × 6、U4 × 5、U6、U7、U8c、U9）。
- 一个量级感：A1 v000 的 15 条软题偏差之和 0.077（只有 U3 急性腎盂腎炎 / acute pyelonephritis 达峰 54 小时、超出 36–50 小时这一条在外），折成目标 0.003，主指标 1.357。

## 2. 起点、种子、预算

- 起点 6 个：0 = A1 v000；1–5 = 随机，种子 [20261110, 20261111, 20261112, 20261113, 20261114]（抽法与每条理由见 arm_b/fit.py 顶部）。
- 每起点 maxiter 200，硬截止 2026-11-10T06:30:00+09:00；L-BFGS-B，梯度 = z 固定处前向差分（步长 1e-06）。
- 拟合开始 2026-11-10 00:14:07 JST，全部起点结束 2026-11-10 05:28:56 JST（报告写出的时刻记在 fit_log.txt，不进报告：同一份拟合产物查评两次，报告逐字节相同）。
- 解释器 C:\Users\wangw\Desktop\YakuAI\.venv\Scripts\python.exe；PYTHONPATH C:\Users\wangw\.yakuai\vesmed_crp_staging\pylib。

## 3. 每个起点

| 起点 | 来历 | 目标 起→终 | 练习主指标 | 软偏差和 | 迭代 | 目标调用 | 重启 | 秒 | 停因 | 硬考题 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | A1 v000 | 1.3599 → 1.1817 | 1.1740 （0.884–1.486） | 0.200 | 18 | 184 | 3 | 13554 | stalled: 2 restarts in a row without an accepted step (ABNORMAL: ) | PASS |
| 1 | random seed 20261110 | 2.1136 → 1.4218 | 1.2374 （0.977–1.517） | 4.793 | 28 | 318 | 5 | 18885 | converged: CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH | FAIL（grid scan: C:\Users\wangw\.yakuai\worktrees\vesmed-arm-b\experiments\crp_greybox\arm_b\weights\start_1\liver.json: with block = 1 the push response keeps 0.100 of the unblocked response (limit 0.1) near {'push': 0.05, 'brake': 1.0, 'liver': 0.6000000000000001, 'z1': -2.0, 'z2': 3.0}; pytest exit 1: tests\test_units.py::test_U10_hard_grid_scan_every_box） |
| 2 | random seed 20261111 | — | — | — | — | — | — | — | worker wrote no fit record; fit_worker_2.log last line: greybox.errors.BoxFormatError: disease_acute_pyelonephritis.json.severity_peak_gain must be > 0 | FAIL |
| 3 | random seed 20261112 | 2.2269 → 1.8085 | 1.5030 （1.209–1.852） | 7.942 | 8 | 166 | 3 | 12646 | stalled: 2 restarts in a row without an accepted step (ABNORMAL: ) | FAIL（grid scan: C:\Users\wangw\.yakuai\worktrees\vesmed-arm-b\experiments\crp_greybox\arm_b\weights\start_3\liver.json: with block = 1 the push response keeps 0.100 of the unblocked response (limit 0.1) near {'push': 0.1, 'brake': 0.8, 'liver': 0.2, 'z1': -3.0, 'z2': 3.0}; pytest exit 1: tests\test_units.py::test_U10_hard_grid_scan_every_box） |
| 4 | random seed 20261113 | 2.3054 → 1.2758 | 1.0537 （0.846–1.270） | 5.774 | 32 | 269 | 4 | 17228 | stalled: 2 restarts in a row without an accepted step (ABNORMAL: ) | FAIL（pytest exit 1: tests\test_units.py::test_U2_hard_healthy_steady_state_below_5_liver_box） |
| 5 | random seed 20261114 | 1.9352 → 1.5351 | 1.2778 （0.967–1.652） | 6.689 | 9 | 224 | 4 | 15419 | stalled: 2 restarts in a row without an accepted step (ABNORMAL: ) | PASS |

- 目标函数调用合计 1161 次（每次 = 一次完整目标 + 一次 z 固定的有限差分梯度），各起点拟合时长合计 21.59 小时（并行，墙钟见第 2 节）。

## 4. 终版取哪个、为什么

- 终版 = 起点 0（A1 v000）：硬考题全过的起点里练习主指标最低（1.1740）。六个盒子文件复制到 weights/final/。

## 5. 硬考题与网格扫描

- 起点 0：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0408；pytest 退出码 0。
- 起点 1：网格扫描 违反：C:\Users\wangw\.yakuai\worktrees\vesmed-arm-b\experiments\crp_greybox\arm_b\weights\start_1\liver.json: with block = 1 the push response keeps 0.100 of the unblocked response (limit 0.1) near {'push': 0.05, 'brake': 1.0, 'liver': 0.6000000000000001, 'z1': -2.0, 'z2': 3.0}；pytest 退出码 1；挂了 tests\test_units.py::test_U10_hard_grid_scan_every_box。
- 起点 3：网格扫描 违反：C:\Users\wangw\.yakuai\worktrees\vesmed-arm-b\experiments\crp_greybox\arm_b\weights\start_3\liver.json: with block = 1 the push response keeps 0.100 of the unblocked response (limit 0.1) near {'push': 0.1, 'brake': 0.8, 'liver': 0.2, 'z1': -3.0, 'z2': 3.0}；pytest 退出码 1；挂了 tests\test_units.py::test_U10_hard_grid_scan_every_box。
- 起点 4：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.1000；pytest 退出码 1；挂了 tests\test_units.py::test_U2_hard_healthy_steady_state_below_5_liver_box。
- 起点 5：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0803；pytest 退出码 0。

终版的 pytest 输出末尾：

```
t call -----------------------------
SOFT {"test": "U6[sle_active_no_infection@0.5].max_mg_l", "expected": "< 10.0", "observed": 9.304246310223004, "within_expectation": true, "source": "StatPearls Physiology, Acute Phase Reactants"}
_________ test_U7_soft_sle_with_bacterial_infection_crp_clearly_high __________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U7[sle_with_bacterial_infection@0.5].peak_mg_l", "expected": ">= 40.0", "observed": 58.929195387006686, "within_expectation": true, "source": "StatPearls Physiology, Acute Phase Reactants"}
__________ test_U8_soft_tocilizumab_moderate_push_absolute_below_30 ___________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U8c[bacterial_pneumonia@0.5,block=1].peak_mg_l", "expected": "< 30.0", "observed": 4.663288691044173, "within_expectation": true, "source": "Nagai 2019 PMID 30132358; Berman 2021 PMID 33804790"}
________________ test_U9_soft_lower_liver_capacity_lowers_crp _________________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U9[bacterial_pneumonia@0.5].peak_ratio_liver_1/3_vs_1", "expected": "< 1", "observed": 0.4395690928121565, "within_expectation": true, "source": "FACTS.md U9"}
=========================== short test summary info ===========================
PASSED tests\test_units.py::test_U1_hard_production_zero_halves_every_half_life
PASSED tests\test_units.py::test_U2_hard_healthy_steady_state_below_5_skeleton
PASSED tests\test_units.py::test_U2_hard_healthy_steady_state_below_5_liver_box
PASSED tests\test_units.py::test_U3_soft_moderate_bacterial_time_course[bacterial_pneumonia]
PASSED tests\test_units.py::test_U3_soft_moderate_bacterial_time_course[acute_pyelonephritis]
PASSED tests\test_units.py::test_U4_soft_peak_ranges
PASSED tests\test_units.py::test_U5_hard_brake_lowers_production
PASSED tests\test_units.py::test_U6_soft_active_sle_crp_mostly_normal
PASSED tests\test_units.py::test_U7_soft_sle_with_bacterial_infection_crp_clearly_high
PASSED tests\test_units.py::test_U8_hard_tocilizumab_moderate_push_below_10_percent
PASSED tests\test_units.py::test_U8_hard_tocilizumab_strong_push_direction_only
PASSED tests\test_units.py::test_U8_soft_tocilizumab_moderate_push_absolute_below_30
PASSED tests\test_units.py::test_U9_soft_lower_liver_capacity_lowers_crp
PASSED tests\test_units.py::test_U10_hard_grid_scan_every_box
14 passed, 15 warnings in 1.16s
```

## 6. 软题偏差（终版；偏差 = 对数单位，区间内 = 0，见 fit.soft_deviation）

| 题 | 期望 | 观测 | 在范围内 | 偏差 |
| --- | --- | --- | --- | --- |
| U3[bacterial_pneumonia].rise_start_h | 6.0 | 5.500 | True | 0.000 |
| U3[bacterial_pneumonia].doubling_h | [5.0, 8.0] | 5.250 | True | 0.000 |
| U3[bacterial_pneumonia].peak_h | [36.0, 50.0] | 48.000 | True | 0.000 |
| U3[acute_pyelonephritis].rise_start_h | 6.0 | 6.250 | True | 0.000 |
| U3[acute_pyelonephritis].doubling_h | [5.0, 8.0] | 5.441 | True | 0.000 |
| U3[acute_pyelonephritis].peak_h | [36.0, 50.0] | 54.500 | False | 0.086 |
| U4[influenza_covid19@0.5].peak_mg_l | [10.0, 40.0] | 44.836 | False | 0.114 |
| U4[bacterial_pneumonia@0.5].peak_mg_l | [40.0, 200.0] | 90.874 | True | 0.000 |
| U4[bacterial_pneumonia@1.0].peak_mg_l | > 200.0 | 211.280 | True | 0.000 |
| U4[acute_pyelonephritis@0.5].peak_mg_l | [40.0, 200.0] | 94.474 | True | 0.000 |
| U4[acute_pyelonephritis@1.0].peak_mg_l | > 200.0 | 225.542 | True | 0.000 |
| U6[sle_active_no_infection@0.5].max_mg_l | < 10.0 | 9.304 | True | 0.000 |
| U7[sle_with_bacterial_infection@0.5].peak_mg_l | >= 40.0 | 58.929 | True | 0.000 |
| U8c[bacterial_pneumonia@0.5,block=1].peak_mg_l | < 30.0 | 4.663 | True | 0.000 |
| U9[bacterial_pneumonia@0.5].peak_ratio_liver_1/3_vs_1 | < 1 | 0.440 | True | 0.000 |

## 7. 保留集预测（模板；保留集只由工头在三臂同时评时跑一次，本脚本不碰）

- A1 v000 练习主指标 1.3569（1.062–1.676）。
- B 终版练习主指标 1.1740（0.884–1.486）；与 v000 的成对差（B − v000）-0.1829，95% 区间 -0.4287 到 +0.0431。
- 实现者拟合开始前写死的保留集预测（C:\Users\wangw\.yakuai\briefs\vesmed_crp_greybox_arm_b_20261109_HANDBACK.md 第 7 条原文，此处不改）：

  > 我的保留集预测（现在写死，之后不改）：B 终版保留集主指标 1.30（80% 区间 1.00–1.65）；终版大概率是 v000 起点。B 相对 A1：B − A1 = +0.05，成对区间跨 0（分不出，即 A≈B）；B 相对 C：B − C = −0.15，区间大概率也跨 0。

## 8. 按诊断分（终版，练习集）

| 诊断 | 例数 | 平均误差 | v000 |
| --- | --- | --- | --- |
| 急性腎盂腎炎 / acute pyelonephritis | 4 | 0.567 | 1.180 |
| 成人Still病 / adult-onset Still's disease | 8 | 1.618 | 1.723 |
| 細菌性肺炎 / bacterial pneumonia | 7 | 0.933 | 1.067 |
| インフルエンザ・COVID-19 / influenza, COVID-19 | 7 | 1.254 | 1.330 |

| case_id | 诊断 | z1 | z2 | 误差 |
| --- | --- | --- | --- | --- |
| CRP_ACUTE_PYELONEPHRITIS_PMC10602843 | acute_pyelonephritis | 1.50 | 0.00 | 0.664 |
| CRP_ACUTE_PYELONEPHRITIS_PMC12580336 | acute_pyelonephritis | 1.40 | 0.00 | 0.182 |
| CRP_ACUTE_PYELONEPHRITIS_PMC12584081 | acute_pyelonephritis | 0.00 | 0.00 | 0.398 |
| CRP_ACUTE_PYELONEPHRITIS_PMC9807351 | acute_pyelonephritis | 0.20 | 0.00 | 1.024 |
| CRP_ADULT_ONSET_STILL_PMC13271067 | adult_onset_still | -1.40 | -0.10 | 1.989 |
| CRP_ADULT_ONSET_STILL_PMC13627597 | adult_onset_still | 0.00 | 3.00 | 1.795 |
| CRP_ADULT_ONSET_STILL_PMC13632789 | adult_onset_still | 1.00 | 0.00 | 0.799 |
| CRP_ADULT_ONSET_STILL_PMC3957001 | adult_onset_still | 0.90 | 0.00 | 2.403 |
| CRP_ADULT_ONSET_STILL_PMC4307634 | adult_onset_still | -1.20 | -0.10 | 1.082 |
| CRP_ADULT_ONSET_STILL_PMC5027298 | adult_onset_still | 0.70 | 0.00 | 1.133 |
| CRP_ADULT_ONSET_STILL_PMC5919867 | adult_onset_still | 2.20 | 0.00 | 0.935 |
| CRP_ADULT_ONSET_STILL_PMC9312864 | adult_onset_still | 0.50 | 0.00 | 2.806 |
| CRP_BACTERIAL_PNEUMONIA_PMC10224678 | bacterial_pneumonia | 3.00 | 3.00 | 0.853 |
| CRP_BACTERIAL_PNEUMONIA_PMC11537182 | bacterial_pneumonia | 0.70 | 0.00 | 0.468 |
| CRP_BACTERIAL_PNEUMONIA_PMC11668538 | bacterial_pneumonia | 2.90 | 0.00 | 2.451 |
| CRP_BACTERIAL_PNEUMONIA_PMC11799771 | bacterial_pneumonia | 2.00 | 0.00 | 1.240 |
| CRP_BACTERIAL_PNEUMONIA_PMC11948154 | bacterial_pneumonia | 2.30 | 0.00 | 0.238 |
| CRP_BACTERIAL_PNEUMONIA_PMC13227250 | bacterial_pneumonia | 1.70 | 0.30 | 0.956 |
| CRP_BACTERIAL_PNEUMONIA_PMC5216147 | bacterial_pneumonia | 1.50 | 0.00 | 0.328 |
| CRP_INFLUENZA_COVID19_PMC4700760 | influenza_covid19 | -0.50 | 0.00 | 2.992 |
| CRP_INFLUENZA_COVID19_PMC7279948 | influenza_covid19 | 3.00 | 0.10 | 0.640 |
| CRP_INFLUENZA_COVID19_PMC7308141 | influenza_covid19 | -3.00 | -0.90 | 0.612 |
| CRP_INFLUENZA_COVID19_PMC7362677 | influenza_covid19 | 1.50 | 0.00 | 1.034 |
| CRP_INFLUENZA_COVID19_PMC7559384 | influenza_covid19 | 1.20 | 0.00 | 1.186 |
| CRP_INFLUENZA_COVID19_PMC7675634 | influenza_covid19 | 0.80 | 0.10 | 0.679 |
| CRP_INFLUENZA_COVID19_PMC7725631 | influenza_covid19 | 1.40 | 0.00 | 1.638 |

## 9. 最差 5 例（终版）：预测与实测并排

### CRP_INFLUENZA_COVID19_PMC4700760（influenza_covid19，误差 2.992）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 96 | 77.3 | 57.5 |
| 144 | 45.47 | 62.6 |
| 288 | 208.21 | 8.0 |
| 384 | 126.15 | 2.1 |
| 528 | 9.49 | 1.9 |

### CRP_ADULT_ONSET_STILL_PMC9312864（adult_onset_still，误差 2.806）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 720 | 75.6 | 61.8 |
| 744 | 55.5 | 61.8 |
| 768 | 22 | 61.8 |
| 864 | 5.5 | 61.8 |
| 960 | 1.1 | 61.8 |
| 1080 | 1 | 61.8 |
| 1248 | 2 | 61.8 |
| 1320 | 13.2 | 61.8 |
| 1440 | 1.3 | 27.7 |

### CRP_BACTERIAL_PNEUMONIA_PMC11668538（bacterial_pneumonia，误差 2.451）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 120 | 357.5 | 362.5 |
| 168 | 252.2 | 174.5 |
| 312 | 7.9 | 11.3 |
| 456 | 1.3 | 8.7 |
| 696 | 0.2 | 8.7 |
| 2064 | 0.2 | 8.7 |

### CRP_ADULT_ONSET_STILL_PMC3957001（adult_onset_still，误差 2.403）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 336 | 118 | 105.8 |
| 432 | 111 | 102.8 |
| 600 | 18 | 102.7 |
| 672 | 14.7 | 102.7 |
| 768 | 31 | 102.7 |
| 792 | 35.4 | 102.7 |
| 936 | 6.1 | 102.7 |
| 1032 | 4.6 | 102.7 |
| 1128 | 7.5 | 102.7 |
| 1272 | 2 | 102.7 |
| 1656 | 4.2 | 102.7 |

### CRP_ADULT_ONSET_STILL_PMC13271067（adult_onset_still，误差 1.989）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 552 | 58.5 | 19.2 |
| 600 | 5.2 | 19.2 |
| 624 | 5.5 | 19.2 |
| 648 | 1.1 | 19.2 |
| 672 | 11.8 | 19.2 |
| 768 | 8 | 19.2 |
| 888 | 6 | 19.2 |
| 1032 | 0.5 | 19.2 |
| 1824 | 0.5 | 19.2 |

