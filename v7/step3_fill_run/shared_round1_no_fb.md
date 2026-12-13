# VeSMed V7 四张体检表报告（`shared_round1_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T05:20:49Z`
- 自动体检汇总：**`19/20` 通过**（未通过：`1` 条）

## 未通过条目
- `[table3] neutropenia_low_wbc_worse_lactate`: WBC peak neutropenia=3.902, Lactate peak=5.641 vs healthy=4.134

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=33.3/318.9/562.8 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=20.0h < crp=100.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=52.8/475.5/562.8 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=40.0h < crp=110.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=110.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=98.0h <= alt=170.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=170.0h < alp=180.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=76.7, d5 abx=1.2 vs no_tx=562.8 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.8 vs no_tx=59.0; Lactate d3 vp=4.45 vs no_tx=4.45 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=9.0 vs no_tx=562.8; PCT toci=4.76 vs no_tx=4.76; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.81 vs no_tx=4.35 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.615 vs 45yo=39.461 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=37.264 vs healthy=318.855; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.167, peak CKD=4.878 vs healthy=2.159 |
| table3 | `neutropenia_low_wbc_worse_lactate` | **FAIL** | WBC peak neutropenia=3.902, Lactate peak=5.641 vs healthy=4.134 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=5.68e-14 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.058 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.706 | 38.532 | 39.054 | 39.249 | 39.405 | 39.447 | 39.46 | 39.461 | 20.0 |
| `white_blood_cell_count` | 7.0 | 9.396 | 12.348 | 15.421 | 16.56 | 17.343 | 17.535 | 17.594 | 17.602 | 24.0 |
| `serum_crp` | 1.0 | 1.303 | 3.753 | 25.374 | 78.684 | 212.601 | 284.633 | 314.026 | 318.855 | 100.0 |
| `serum_procalcitonin` | 0.045 | 0.063 | 0.143 | 0.493 | 1.066 | 2.251 | 2.902 | 3.198 | 3.255 | 94.0 |
| `oxygen_saturation` | 97.5 | 97.164 | 95.342 | 92.973 | 91.938 | 91.122 | 90.907 | 90.841 | 90.832 | 34.0 |
| `pao2_fio2_ratio` | 450.0 | 443.359 | 403.351 | 346.141 | 321.107 | 301.437 | 296.241 | 294.639 | 294.406 | 36.0 |
| `respiratory_rate` | 16.0 | 16.318 | 19.25 | 26.098 | 28.387 | 29.958 | 30.377 | 30.507 | 30.526 | 36.0 |
| `systolic_blood_pressure` | 120.0 | 111.481 | 100.279 | 93.638 | 91.157 | 89.146 | 88.609 | 88.442 | 88.418 | 20.0 |
| `heart_rate` | 75.0 | 81.357 | 101.605 | 113.815 | 118.113 | 121.585 | 122.516 | 122.805 | 122.847 | 24.0 |
| `serum_lactate` | 1.25 | 1.354 | 2.165 | 3.447 | 3.812 | 4.052 | 4.112 | 4.131 | 4.134 | 32.0 |
| `serum_creatinine` | 0.9 | 0.901 | 0.924 | 1.242 | 1.623 | 2.005 | 2.116 | 2.153 | 2.159 | 66.0 |
| `serum_ast` | 20.0 | 20.003 | 20.13 | 22.042 | 25.518 | 30.874 | 33.055 | 33.855 | 33.981 | 84.0 |
| `serum_alt` | 19.799 | 19.799 | 19.836 | 20.647 | 22.558 | 26.948 | 30.177 | 32.633 | 33.704 | 118.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.487 | 80.738 | 81.467 | 82.148 | 82.906 | 83.538 | 156.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.82 | 20.959 | 21.351 | 21.702 | 22.066 | 22.339 | 148.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.606 | 0.621 | 0.652 | 0.67 | 0.681 | 0.684 | 104.0 |
| `platelet_count` | 250.0 | 249.807 | 246.596 | 220.771 | 187.581 | 140.977 | 118.081 | 105.143 | 101.123 | 82.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.914 | 139.804 | 139.65 | 139.584 | 139.556 | 139.551 | 80.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.037 | 37.347 | 37.92 | 38.215 | 38.445 | 38.506 | 38.525 | 38.527 | 40.0 |
| `white_blood_cell_count` | 7.0 | 8.746 | 11.443 | 14.992 | 16.457 | 17.434 | 17.675 | 17.75 | 17.761 | 30.0 |
| `serum_crp` | 1.0 | 1.255 | 3.347 | 24.747 | 89.027 | 284.952 | 410.652 | 466.028 | 475.456 | 110.0 |
| `serum_procalcitonin` | 0.045 | 0.06 | 0.135 | 0.541 | 1.406 | 3.784 | 5.409 | 6.237 | 6.406 | 110.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.009 | 16.138 | 17.398 | 19.796 | 22.214 | 22.871 | 23.075 | 23.105 | 70.0 |
| `systolic_blood_pressure` | 120.0 | 118.101 | 106.504 | 94.518 | 90.714 | 87.694 | 86.88 | 86.627 | 86.59 | 28.0 |
| `heart_rate` | 75.0 | 75.224 | 82.808 | 102.934 | 109.28 | 113.358 | 114.441 | 114.778 | 114.827 | 36.0 |
| `serum_lactate` | 1.25 | 1.255 | 1.487 | 2.763 | 3.456 | 3.829 | 3.919 | 3.947 | 3.951 | 46.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.974 | 1.215 | 1.602 | 1.753 | 1.81 | 1.82 | 88.0 |
| `serum_ast` | 20.0 | 32.34 | 70.28 | 266.53 | 684.194 | 1739.311 | 2267.104 | 2431.42 | 2453.138 | 98.0 |
| `serum_alt` | 19.799 | 22.928 | 32.896 | 76.334 | 174.318 | 618.552 | 1281.769 | 2086.359 | 2549.704 | 170.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 83.386 | 98.313 | 118.166 | 166.465 | 220.11 | 298.511 | 384.614 | 180.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 22.283 | 30.366 | 42.431 | 77.111 | 121.918 | 193.343 | 272.059 | 194.0 |
| `serum_bilirubin_total` | 0.6 | 0.635 | 0.839 | 1.667 | 3.025 | 6.713 | 9.924 | 12.314 | 13.15 | 124.0 |
| `platelet_count` | 250.0 | 249.847 | 247.844 | 228.495 | 198.202 | 149.216 | 123.991 | 109.419 | 104.844 | 90.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.766/39.816 | 459.89/562.82 | 18.793/19.023 | 3.553/4.759 | 58.988/58.513 | 4.448/4.521 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.3/37.036 | 2.798/1.21 | 8.056/7.151 | 0.167/0.056 | 80.818/84.581 | 1.717/1.304 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.766/39.816 | 459.89/562.82 | 18.793/19.023 | 3.553/4.759 | 59.831/58.513 | 4.19/4.52 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.766/39.816 | 459.89/562.82 | 18.793/19.023 | 3.553/4.759 | 74.828/74.353 | 4.448/4.521 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.901/37.95 | 14.046/8.976 | 18.793/19.023 | 3.553/4.759 | 61.316/60.857 | 4.18/4.241 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.461 | 318.855 | 7.0/17.602 | 0.9/2.159 | 0.6/0.684 | 4.25 | 250.0 | 4.134 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.615 | 318.855 | 7.0/17.602 | 1.05/2.521 | 0.6/0.701 | 4.0 | 250.0 | 4.324 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.984 | 37.264 | 7.0/17.602 | 0.952/2.315 | 1.736/1.998 | 2.973 | 114.0 | 4.207 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.888 | 318.855 | 7.0/17.602 | 2.167/4.878 | 0.6/0.692 | 4.138 | 250.0 | 4.227 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.23 | 447.86 | 1.33/3.902 | 0.93/2.677 | 0.6/0.847 | 4.2 | 250.0 | 5.641 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0001, 'probe_hepatobiliary': 0.0001}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.058 | 0.0008 | False | PASS |
