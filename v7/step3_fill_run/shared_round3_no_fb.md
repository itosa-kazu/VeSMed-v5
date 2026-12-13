# VeSMed V7 四张体检表报告（`shared_round3_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T05:20:58Z`
- 自动体检汇总：**`20/20` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=20.6/86.7/319.6 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=20.0h < crp=82.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=82.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=30.7/104.6/333.6 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=40.0h < crp=88.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=88.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=80.0h <= alt=144.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=144.0h < alp=180.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=30.2, d5 abx=1.2 vs no_tx=120.1 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=78.8 vs no_tx=59.0; Lactate d3 vp=4.45 vs no_tx=4.45 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=2.0 vs no_tx=120.1; PCT toci=4.76 vs no_tx=4.76; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.81 vs no_tx=4.35 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.136 vs 45yo=39.461 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.577 vs healthy=86.736; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.058 vs healthy=2.159 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.487, Lactate peak=5.631 vs healthy=4.134 |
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
| `serum_crp` | 1.0 | 1.256 | 3.131 | 15.544 | 36.082 | 69.131 | 81.72 | 86.08 | 86.736 | 82.0 |
| `serum_procalcitonin` | 0.045 | 0.063 | 0.143 | 0.493 | 1.066 | 2.251 | 2.902 | 3.198 | 3.255 | 94.0 |
| `oxygen_saturation` | 97.5 | 97.164 | 95.342 | 92.973 | 91.938 | 91.122 | 90.907 | 90.841 | 90.832 | 34.0 |
| `pao2_fio2_ratio` | 450.0 | 443.359 | 403.351 | 346.141 | 321.107 | 301.437 | 296.241 | 294.639 | 294.406 | 36.0 |
| `respiratory_rate` | 16.0 | 16.318 | 19.25 | 26.098 | 28.387 | 29.958 | 30.377 | 30.507 | 30.526 | 36.0 |
| `systolic_blood_pressure` | 120.0 | 111.481 | 100.279 | 93.638 | 91.157 | 89.146 | 88.609 | 88.442 | 88.418 | 20.0 |
| `heart_rate` | 75.0 | 81.357 | 101.605 | 113.815 | 118.113 | 121.585 | 122.516 | 122.805 | 122.847 | 24.0 |
| `serum_lactate` | 1.25 | 1.354 | 2.165 | 3.447 | 3.812 | 4.052 | 4.112 | 4.131 | 4.134 | 32.0 |
| `serum_creatinine` | 0.9 | 0.901 | 0.924 | 1.242 | 1.623 | 2.005 | 2.116 | 2.153 | 2.159 | 66.0 |
| `serum_ast` | 20.0 | 20.003 | 20.103 | 21.608 | 24.278 | 28.25 | 29.827 | 30.4 | 30.489 | 82.0 |
| `serum_alt` | 19.799 | 19.799 | 19.829 | 20.475 | 21.977 | 25.336 | 27.738 | 29.529 | 30.302 | 116.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.487 | 80.738 | 81.467 | 82.148 | 82.906 | 83.538 | 156.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.82 | 20.959 | 21.351 | 21.702 | 22.066 | 22.339 | 148.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.604 | 0.615 | 0.637 | 0.65 | 0.658 | 0.66 | 104.0 |
| `platelet_count` | 250.0 | 249.807 | 246.596 | 220.771 | 187.581 | 140.977 | 118.081 | 105.143 | 101.123 | 82.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.914 | 139.804 | 139.65 | 139.584 | 139.556 | 139.551 | 80.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.037 | 37.347 | 37.92 | 38.215 | 38.445 | 38.506 | 38.525 | 38.527 | 40.0 |
| `white_blood_cell_count` | 7.0 | 8.746 | 11.443 | 14.992 | 16.457 | 17.434 | 17.675 | 17.75 | 17.761 | 30.0 |
| `serum_crp` | 1.0 | 1.217 | 2.837 | 15.076 | 38.11 | 79.133 | 96.972 | 103.534 | 104.558 | 88.0 |
| `serum_procalcitonin` | 0.045 | 0.06 | 0.135 | 0.541 | 1.406 | 3.784 | 5.409 | 6.237 | 6.406 | 110.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.009 | 16.138 | 17.398 | 19.796 | 22.214 | 22.871 | 23.075 | 23.105 | 70.0 |
| `systolic_blood_pressure` | 120.0 | 118.101 | 106.504 | 94.518 | 90.714 | 87.694 | 86.88 | 86.627 | 86.59 | 28.0 |
| `heart_rate` | 75.0 | 75.224 | 82.808 | 102.934 | 109.28 | 113.358 | 114.441 | 114.778 | 114.827 | 36.0 |
| `serum_lactate` | 1.25 | 1.255 | 1.487 | 2.763 | 3.456 | 3.829 | 3.919 | 3.947 | 3.951 | 46.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.974 | 1.215 | 1.602 | 1.753 | 1.81 | 1.82 | 88.0 |
| `serum_ast` | 20.0 | 28.652 | 51.134 | 125.937 | 228.014 | 400.833 | 468.41 | 487.618 | 490.062 | 80.0 |
| `serum_alt` | 19.799 | 22.108 | 29.04 | 52.636 | 91.743 | 210.095 | 335.944 | 458.934 | 521.602 | 144.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 83.386 | 98.313 | 118.166 | 166.465 | 220.11 | 298.511 | 384.614 | 180.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 22.283 | 30.366 | 42.431 | 77.111 | 121.918 | 193.343 | 272.059 | 194.0 |
| `serum_bilirubin_total` | 0.6 | 0.628 | 0.782 | 1.325 | 2.038 | 3.551 | 4.633 | 5.357 | 5.598 | 106.0 |
| `platelet_count` | 250.0 | 249.847 | 247.844 | 228.495 | 198.202 | 149.216 | 123.991 | 109.419 | 104.844 | 90.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.766/39.816 | 99.572/120.097 | 18.793/19.023 | 3.553/4.759 | 58.988/58.513 | 4.448/4.521 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.3/37.036 | 2.339/1.175 | 8.056/7.151 | 0.167/0.056 | 80.818/84.581 | 1.717/1.304 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.766/39.816 | 99.572/120.097 | 18.793/19.023 | 3.553/4.759 | 59.831/58.513 | 4.19/4.52 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.766/39.816 | 99.572/120.097 | 18.793/19.023 | 3.553/4.759 | 78.788/78.313 | 4.448/4.521 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.901/37.95 | 3.39/1.967 | 18.793/19.023 | 3.553/4.759 | 61.316/60.857 | 4.18/4.241 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.461 | 86.736 | 7.0/17.602 | 0.9/2.159 | 0.6/0.66 | 4.25 | 250.0 | 4.134 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.136 | 86.736 | 7.0/17.602 | 1.05/2.506 | 0.6/0.67 | 4.0 | 250.0 | 4.301 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.693 | 9.577 | 7.0/17.602 | 0.952/2.308 | 1.736/1.921 | 2.973 | 114.0 | 4.195 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.543 | 86.736 | 7.0/17.602 | 2.367/5.058 | 0.6/0.665 | 4.138 | 250.0 | 4.213 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.037 | 101.675 | 1.33/1.487 | 0.93/2.672 | 0.6/0.77 | 4.2 | 250.0 | 5.631 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0001, 'probe_hepatobiliary': 0.0001}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.058 | 0.0008 | False | PASS |
