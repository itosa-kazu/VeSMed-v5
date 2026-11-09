# B 臂（梯度拟合）练习报告

## 1. λ 与理由（拟合前写定）

- λ = SOFT_PENALTY_WEIGHT = 0.038462
- 一条软题记录的对数偏差按一个练习病例的分量算：主指标是 26 例的平均（每例权重 1/26），软题偏差同为对数单位，所以 λ = 1/26 ≈ 0.0385。只用了练习集的例数。

## 2. 起点、种子、预算

- 起点 6 个：0 = A1 v000；1–5 = 随机，种子 [20261110, 20261111, 20261112, 20261113, 20261114]（抽法与每条理由见 arm_b/fit.py 顶部）。
- 每起点 maxiter 2，硬截止 2026-11-10T01:15:00+09:00；L-BFGS-B，梯度 = z 固定处前向差分（步长 1e-06）。
- 拟合开始 2026-11-10 00:01:00 JST，全部起点结束 2026-11-10 00:11:41 JST，报告写于 2026-11-10 00:12:50 JST。
- 解释器 C:\Users\wangw\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe；PYTHONPATH C:\Users\wangw\.yakuai\vesmed_crp_staging\pylib。

## 3. 每个起点

| 起点 | 来历 | 目标 起→终 | 练习主指标 | 软偏差和 | 迭代 | 目标调用 | 重启 | 秒 | 停因 | 硬考题 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | A1 v000 | 1.3599 → 1.2544 | 1.2513 （0.999–1.544） | 0.082 | 2 | 7 | 0 | 494 | maxiter 2 reached | PASS |
| 1 | random seed 20261110 | 2.1136 → 1.9187 | 1.5015 （1.178–1.842） | 10.847 | 2 | 8 | 0 | 538 | maxiter 2 reached | PASS |
| 2 | random seed 20261111 | 2.0739 → 1.9338 | 1.5143 （1.252–1.779） | 10.909 | 2 | 10 | 0 | 637 | maxiter 2 reached | PASS |
| 3 | random seed 20261112 | 2.2269 → 2.0113 | 1.6427 （1.264–2.065） | 9.583 | 2 | 4 | 0 | 301 | maxiter 2 reached | PASS |
| 4 | random seed 20261113 | 2.3054 → 2.2512 | 1.8518 （1.344–2.480） | 10.386 | 2 | 6 | 0 | 433 | maxiter 2 reached | PASS |
| 5 | random seed 20261114 | 1.9352 → 1.5859 | 1.3316 （1.037–1.696） | 6.612 | 2 | 6 | 0 | 427 | maxiter 2 reached | PASS |

- 目标函数调用合计 41 次（每次 = 一次完整目标 + 一次 z 固定的有限差分梯度），各起点拟合时长合计 0.79 小时（并行，墙钟见第 2 节）。

## 4. 终版取哪个、为什么

- 终版 = 起点 0（A1 v000）：硬考题全过的起点里练习主指标最低（1.2513）。六个盒子文件复制到 weights/final/。

## 5. 硬考题与网格扫描

- 起点 0：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0351；pytest 退出码 0。
- 起点 1：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0383；pytest 退出码 0。
- 起点 2：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0003；pytest 退出码 0。
- 起点 3：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0000；pytest 退出码 0。
- 起点 4：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0835；pytest 退出码 0。
- 起点 5：网格扫描 通过，阻断 = 1 时推的响应最多剩 0.0534；pytest 退出码 0。

终版的 pytest 输出末尾：

```
 call -----------------------------
SOFT {"test": "U6[sle_active_no_infection@0.5].max_mg_l", "expected": "< 10.0", "observed": 9.313967440722662, "within_expectation": true, "source": "StatPearls Physiology, Acute Phase Reactants"}
_________ test_U7_soft_sle_with_bacterial_infection_crp_clearly_high __________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U7[sle_with_bacterial_infection@0.5].peak_mg_l", "expected": ">= 40.0", "observed": 59.09697181066549, "within_expectation": true, "source": "StatPearls Physiology, Acute Phase Reactants"}
__________ test_U8_soft_tocilizumab_moderate_push_absolute_below_30 ___________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U8c[bacterial_pneumonia@0.5,block=1].peak_mg_l", "expected": "< 30.0", "observed": 4.1663206619649396, "within_expectation": true, "source": "Nagai 2019 PMID 30132358; Berman 2021 PMID 33804790"}
________________ test_U9_soft_lower_liver_capacity_lowers_crp _________________
---------------------------- Captured stdout call -----------------------------
SOFT {"test": "U9[bacterial_pneumonia@0.5].peak_ratio_liver_1/3_vs_1", "expected": "< 1", "observed": 0.43954938814118716, "within_expectation": true, "source": "FACTS.md U9"}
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
14 passed, 15 warnings in 1.06s
```

## 6. 软题偏差（终版；偏差 = 对数单位，区间内 = 0，见 fit.soft_deviation）

| 题 | 期望 | 观测 | 在范围内 | 偏差 |
| --- | --- | --- | --- | --- |
| U3[bacterial_pneumonia].rise_start_h | 6.0 | 5.500 | True | 0.000 |
| U3[bacterial_pneumonia].doubling_h | [5.0, 8.0] | 5.226 | True | 0.000 |
| U3[bacterial_pneumonia].peak_h | [36.0, 50.0] | 48.000 | True | 0.000 |
| U3[acute_pyelonephritis].rise_start_h | 6.0 | 6.250 | True | 0.000 |
| U3[acute_pyelonephritis].doubling_h | [5.0, 8.0] | 5.413 | True | 0.000 |
| U3[acute_pyelonephritis].peak_h | [36.0, 50.0] | 54.250 | False | 0.082 |
| U4[influenza_covid19@0.5].peak_mg_l | [10.0, 40.0] | 37.766 | True | 0.000 |
| U4[bacterial_pneumonia@0.5].peak_mg_l | [40.0, 200.0] | 91.162 | True | 0.000 |
| U4[bacterial_pneumonia@1.0].peak_mg_l | > 200.0 | 211.954 | True | 0.000 |
| U4[acute_pyelonephritis@0.5].peak_mg_l | [40.0, 200.0] | 94.469 | True | 0.000 |
| U4[acute_pyelonephritis@1.0].peak_mg_l | > 200.0 | 224.501 | True | 0.000 |
| U6[sle_active_no_infection@0.5].max_mg_l | < 10.0 | 9.314 | True | 0.000 |
| U7[sle_with_bacterial_infection@0.5].peak_mg_l | >= 40.0 | 59.097 | True | 0.000 |
| U8c[bacterial_pneumonia@0.5,block=1].peak_mg_l | < 30.0 | 4.166 | True | 0.000 |
| U9[bacterial_pneumonia@0.5].peak_ratio_liver_1/3_vs_1 | < 1 | 0.440 | True | 0.000 |

## 7. 保留集预测（模板；保留集只由工头在三臂同时评时跑一次，本脚本不碰）

- A1 v000 练习主指标 1.3569（1.062–1.676）。
- B 终版练习主指标 1.2513（0.999–1.544）；与 v000 的成对差（B − v000）-0.1056，95% 区间 -0.3050 到 +0.0858。
- 实现者拟合前写死的保留集预测见 HANDBACK（C:\Users\wangw\.yakuai\briefs\vesmed_crp_greybox_arm_b_20261109_HANDBACK.md），此处不改。

## 8. 按诊断分（终版，练习集）

| 诊断 | 例数 | 平均误差 | v000 |
| --- | --- | --- | --- |
| 急性腎盂腎炎 / acute pyelonephritis | 4 | 0.592 | 1.180 |
| 成人Still病 / adult-onset Still's disease | 8 | 1.712 | 1.723 |
| 細菌性肺炎 / bacterial pneumonia | 7 | 1.065 | 1.067 |
| インフルエンザ・COVID-19 / influenza, COVID-19 | 7 | 1.287 | 1.330 |

| case_id | 诊断 | z1 | z2 | 误差 |
| --- | --- | --- | --- | --- |
| CRP_ACUTE_PYELONEPHRITIS_PMC10602843 | acute_pyelonephritis | 1.70 | 0.00 | 0.804 |
| CRP_ACUTE_PYELONEPHRITIS_PMC12580336 | acute_pyelonephritis | 1.40 | 0.00 | 0.247 |
| CRP_ACUTE_PYELONEPHRITIS_PMC12584081 | acute_pyelonephritis | 0.10 | 0.00 | 0.425 |
| CRP_ACUTE_PYELONEPHRITIS_PMC9807351 | acute_pyelonephritis | 0.30 | 0.00 | 0.895 |
| CRP_ADULT_ONSET_STILL_PMC13271067 | adult_onset_still | -2.60 | -0.10 | 2.049 |
| CRP_ADULT_ONSET_STILL_PMC13627597 | adult_onset_still | 0.00 | 3.00 | 1.809 |
| CRP_ADULT_ONSET_STILL_PMC13632789 | adult_onset_still | 1.00 | 0.00 | 1.192 |
| CRP_ADULT_ONSET_STILL_PMC3957001 | adult_onset_still | -0.20 | 0.00 | 2.505 |
| CRP_ADULT_ONSET_STILL_PMC4307634 | adult_onset_still | -2.40 | -0.10 | 1.084 |
| CRP_ADULT_ONSET_STILL_PMC5027298 | adult_onset_still | -0.40 | 0.00 | 1.227 |
| CRP_ADULT_ONSET_STILL_PMC5919867 | adult_onset_still | 1.00 | 0.00 | 0.925 |
| CRP_ADULT_ONSET_STILL_PMC9312864 | adult_onset_still | -0.60 | 0.00 | 2.908 |
| CRP_BACTERIAL_PNEUMONIA_PMC10224678 | bacterial_pneumonia | 3.00 | 3.00 | 0.869 |
| CRP_BACTERIAL_PNEUMONIA_PMC11537182 | bacterial_pneumonia | 0.70 | 0.00 | 1.243 |
| CRP_BACTERIAL_PNEUMONIA_PMC11668538 | bacterial_pneumonia | 2.80 | 0.00 | 2.409 |
| CRP_BACTERIAL_PNEUMONIA_PMC11799771 | bacterial_pneumonia | 2.00 | 0.00 | 0.842 |
| CRP_BACTERIAL_PNEUMONIA_PMC11948154 | bacterial_pneumonia | 2.30 | 0.00 | 0.855 |
| CRP_BACTERIAL_PNEUMONIA_PMC13227250 | bacterial_pneumonia | 1.20 | 0.10 | 0.914 |
| CRP_BACTERIAL_PNEUMONIA_PMC5216147 | bacterial_pneumonia | 1.60 | 0.00 | 0.320 |
| CRP_INFLUENZA_COVID19_PMC4700760 | influenza_covid19 | -0.40 | 0.00 | 2.246 |
| CRP_INFLUENZA_COVID19_PMC7279948 | influenza_covid19 | 3.00 | 0.10 | 1.758 |
| CRP_INFLUENZA_COVID19_PMC7308141 | influenza_covid19 | -3.00 | -0.90 | 0.328 |
| CRP_INFLUENZA_COVID19_PMC7362677 | influenza_covid19 | 2.30 | 0.00 | 1.616 |
| CRP_INFLUENZA_COVID19_PMC7559384 | influenza_covid19 | 1.60 | 0.00 | 1.184 |
| CRP_INFLUENZA_COVID19_PMC7675634 | influenza_covid19 | 0.90 | 0.10 | 0.697 |
| CRP_INFLUENZA_COVID19_PMC7725631 | influenza_covid19 | 2.20 | 0.00 | 1.183 |

## 9. 最差 5 例（终版）：预测与实测并排

### CRP_ADULT_ONSET_STILL_PMC9312864（adult_onset_still，误差 2.908）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 720 | 75.6 | 68.6 |
| 744 | 55.5 | 68.6 |
| 768 | 22 | 68.6 |
| 864 | 5.5 | 68.6 |
| 960 | 1.1 | 68.6 |
| 1080 | 1 | 68.6 |
| 1248 | 2 | 68.6 |
| 1320 | 13.2 | 68.6 |
| 1440 | 1.3 | 30.4 |

### CRP_ADULT_ONSET_STILL_PMC3957001（adult_onset_still，误差 2.505）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 336 | 118 | 114.0 |
| 432 | 111 | 113.7 |
| 600 | 18 | 113.7 |
| 672 | 14.7 | 113.7 |
| 768 | 31 | 113.7 |
| 792 | 35.4 | 113.7 |
| 936 | 6.1 | 113.7 |
| 1032 | 4.6 | 113.7 |
| 1128 | 7.5 | 113.7 |
| 1272 | 2 | 113.7 |
| 1656 | 4.2 | 113.7 |

### CRP_BACTERIAL_PNEUMONIA_PMC11668538（bacterial_pneumonia，误差 2.409）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 120 | 357.5 | 317.9 |
| 168 | 252.2 | 220.0 |
| 312 | 7.9 | 14.8 |
| 456 | 1.3 | 7.6 |
| 696 | 0.2 | 7.5 |
| 2064 | 0.2 | 7.5 |

### CRP_INFLUENZA_COVID19_PMC4700760（influenza_covid19，误差 2.246）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 96 | 77.3 | 62.3 |
| 144 | 45.47 | 62.6 |
| 288 | 208.21 | 8.6 |
| 384 | 126.15 | 5.9 |
| 528 | 9.49 | 5.8 |

### CRP_ADULT_ONSET_STILL_PMC13271067（adult_onset_still，误差 2.049）

| 小时 | 实测 mg/L | 预测 mg/L |
| --- | --- | --- |
| 552 | 58.5 | 20.4 |
| 600 | 5.2 | 20.4 |
| 624 | 5.5 | 20.4 |
| 648 | 1.1 | 20.4 |
| 672 | 11.8 | 20.4 |
| 768 | 8 | 20.4 |
| 888 | 6 | 20.4 |
| 1032 | 0.5 | 20.4 |
| 1824 | 0.5 | 20.4 |

