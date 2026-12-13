# VeSMed V7 四张体检表报告（`diseases_round3` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T06:00:49Z`
- 自动体检汇总：**`29/30` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] acute_cholangitis:crp_textbook_rise_window`: CRP mod t50%=62.0h, d1=22.841, d2=110.746, d14=347.193 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=118.0/347.2/562.8 mg/L |
| table1 | `acute_cholangitis:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=62.0h, d1=22.841, d2=110.746, d14=347.193 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=22.0h < crp=62.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=62.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=58.0h <= alt=86.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=86.0h < alp=134.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=82.5/170.2/539.5 mg/L |
| table1 | `bacterial_pneumonia:crp_textbook_rise_window` | PASS | CRP mod t50%=48.0h, d1=31.241, d2=87.079, d14=170.25 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=18.0h < crp=48.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=20.0h < crp=48.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=97.0/205.1/562.8 mg/L |
| table1 | `legionella_pneumonia:crp_textbook_rise_window` | PASS | CRP mod t50%=50.0h, d1=34.029, d2=99.911, d14=205.083 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=18.0h < crp=50.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=50.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=64.0h <= alt=96.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=364.4, d5 abx=4.0 vs no_tx=497.4 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=66.3 vs no_tx=46.5; Lactate d3 vp=5.43 vs no_tx=5.43 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=17.4 vs no_tx=497.4; PCT toci=24.61 vs no_tx=24.61; z0 toci=1.498 vs 1.498 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=5.09 vs no_tx=5.41 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.305 vs 45yo=39.792 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.31 vs healthy=347.193; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.955 vs healthy=2.466 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.431, Lactate peak=6.989 vs healthy=5.224 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:acute_cholangitis` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:bacterial_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:legionella_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.383 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.09, CRP=201.0, Na=125.8 vs atypical: z0=0.00, CRP=2.1, Na=138.9 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=5.20, CRP=117.5 vs abx+ERCP: z1=0.00, Bil=1.03, CRP=3.3 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `acute_cholangitis`（急性胆管炎 / Acute cholangitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.561 | 38.643 | 39.445 | 39.73 | 39.79 | 39.792 | 39.792 | 39.792 | 22.0 |
| `white_blood_cell_count` | 7.0 | 9.295 | 13.577 | 17.963 | 19.28 | 19.701 | 19.723 | 19.724 | 19.724 | 24.0 |
| `serum_crp` | 1.0 | 1.275 | 22.841 | 110.746 | 222.92 | 322.865 | 342.858 | 346.886 | 347.193 | 62.0 |
| `serum_procalcitonin` | 0.045 | 0.061 | 0.43 | 3.063 | 6.857 | 11.32 | 12.63 | 13.022 | 13.075 | 70.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.081 | 17.672 | 22.469 | 26.667 | 28.656 | 28.807 | 28.816 | 28.816 | 48.0 |
| `systolic_blood_pressure` | 120.0 | 115.58 | 100.544 | 81.264 | 74.433 | 72.948 | 72.886 | 72.883 | 72.883 | 28.0 |
| `heart_rate` | 75.0 | 78.321 | 99.599 | 124.115 | 129.486 | 130.361 | 130.446 | 130.452 | 130.452 | 26.0 |
| `serum_lactate` | 1.25 | 1.271 | 2.048 | 4.022 | 4.921 | 5.203 | 5.223 | 5.224 | 5.224 | 38.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.907 | 1.218 | 1.732 | 2.306 | 2.439 | 2.465 | 2.466 | 70.0 |
| `serum_ast` | 20.0 | 25.368 | 62.916 | 217.698 | 389.198 | 527.126 | 542.318 | 533.079 | 520.663 | 58.0 |
| `serum_alt` | 19.799 | 20.993 | 34.651 | 114.158 | 238.066 | 427.103 | 518.943 | 568.205 | 577.181 | 86.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 82.147 | 114.106 | 167.882 | 275.045 | 358.729 | 447.262 | 519.478 | 134.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.767 | 47.856 | 99.04 | 203.842 | 281.23 | 356.16 | 409.926 | 128.0 |
| `serum_bilirubin_total` | 0.6 | 0.604 | 0.785 | 1.95 | 3.361 | 5.226 | 6.003 | 6.364 | 6.438 | 76.0 |
| `platelet_count` | 250.0 | 249.983 | 247.678 | 220.169 | 178.391 | 113.767 | 84.002 | 68.943 | 64.7 | 86.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.732 | 38.744 | 39.236 | 39.325 | 39.389 | 39.424 | 39.458 | 39.486 | 18.0 |
| `white_blood_cell_count` | 7.0 | 9.687 | 13.083 | 15.68 | 16.224 | 16.504 | 16.642 | 16.775 | 16.892 | 20.0 |
| `serum_crp` | 1.0 | 2.356 | 31.241 | 87.079 | 119.189 | 146.236 | 156.427 | 164.131 | 170.25 | 48.0 |
| `serum_procalcitonin` | 0.045 | 0.063 | 0.269 | 0.778 | 1.107 | 1.429 | 1.569 | 1.675 | 1.757 | 56.0 |
| `oxygen_saturation` | 97.5 | 97.49 | 96.788 | 93.49 | 92.065 | 91.342 | 91.155 | 90.994 | 90.85 | 42.0 |
| `pao2_fio2_ratio` | 450.0 | 449.801 | 435.26 | 359.943 | 324.693 | 306.551 | 302.039 | 298.258 | 294.876 | 44.0 |
| `respiratory_rate` | 16.0 | 16.159 | 18.712 | 24.371 | 27.055 | 28.218 | 28.548 | 28.81 | 29.033 | 40.0 |
| `systolic_blood_pressure` | 120.0 | 116.597 | 107.019 | 100.176 | 98.604 | 97.462 | 96.933 | 96.519 | 96.142 | 24.0 |
| `heart_rate` | 75.0 | 78.984 | 97.511 | 110.089 | 112.142 | 113.758 | 114.63 | 115.437 | 116.145 | 24.0 |
| `serum_lactate` | 1.25 | 1.258 | 1.796 | 2.791 | 3.052 | 3.267 | 3.352 | 3.429 | 3.497 | 36.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.902 | 1.101 | 1.365 | 1.636 | 1.723 | 1.771 | 1.802 | 72.0 |
| `serum_ast` | 20.0 | 20.0 | 20.016 | 21.309 | 24.388 | 28.129 | 29.63 | 30.645 | 31.412 | 86.0 |
| `serum_alt` | 19.799 | 19.799 | 19.802 | 20.297 | 22.063 | 25.513 | 27.81 | 29.771 | 31.088 | 120.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.445 | 80.686 | 81.427 | 82.108 | 82.918 | 83.678 | 164.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.796 | 20.931 | 21.334 | 21.687 | 22.078 | 22.416 | 156.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.602 | 0.614 | 0.637 | 0.649 | 0.659 | 0.664 | 110.0 |
| `platelet_count` | 250.0 | 250.0 | 248.932 | 229.432 | 204.971 | 170.139 | 152.267 | 140.38 | 134.128 | 88.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.972 | 139.838 | 139.536 | 139.407 | 139.336 | 139.294 | 100.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.847 | 38.978 | 39.64 | 39.832 | 39.932 | 39.94 | 39.941 | 39.94 | 18.0 |
| `white_blood_cell_count` | 7.0 | 8.939 | 11.531 | 13.92 | 14.777 | 15.255 | 15.334 | 15.354 | 15.36 | 24.0 |
| `serum_crp` | 1.0 | 2.384 | 34.029 | 99.911 | 145.299 | 188.911 | 201.0 | 204.49 | 205.083 | 50.0 |
| `serum_procalcitonin` | 0.045 | 0.054 | 0.129 | 0.352 | 0.557 | 0.809 | 0.901 | 0.935 | 0.943 | 66.0 |
| `oxygen_saturation` | 97.5 | 97.456 | 95.567 | 91.883 | 90.169 | 89.253 | 89.116 | 89.089 | 89.088 | 38.0 |
| `pao2_fio2_ratio` | 450.0 | 449.152 | 409.541 | 323.057 | 280.869 | 257.825 | 254.407 | 253.757 | 253.709 | 40.0 |
| `respiratory_rate` | 16.0 | 16.237 | 19.802 | 26.492 | 29.192 | 31.026 | 31.379 | 31.445 | 31.45 | 38.0 |
| `systolic_blood_pressure` | 120.0 | 115.59 | 106.287 | 99.577 | 97.384 | 96.407 | 96.266 | 96.237 | 96.23 | 22.0 |
| `heart_rate` | 75.0 | 80.693 | 101.601 | 114.473 | 118.359 | 121.406 | 121.876 | 121.959 | 121.968 | 24.0 |
| `serum_lactate` | 1.25 | 1.269 | 1.936 | 2.975 | 3.396 | 3.691 | 3.733 | 3.741 | 3.742 | 34.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.905 | 1.163 | 1.483 | 1.854 | 1.972 | 2.002 | 2.005 | 70.0 |
| `serum_ast` | 20.0 | 20.948 | 27.865 | 55.036 | 88.202 | 120.637 | 129.287 | 131.52 | 131.739 | 64.0 |
| `serum_alt` | 19.799 | 19.974 | 22.552 | 35.912 | 57.601 | 94.465 | 115.915 | 130.371 | 136.278 | 96.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.486 | 81.56 | 83.343 | 87.322 | 90.778 | 94.579 | 97.737 | 144.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.82 | 21.441 | 22.486 | 24.782 | 26.688 | 28.63 | 30.066 | 136.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.611 | 0.669 | 0.741 | 0.857 | 0.919 | 0.953 | 0.963 | 88.0 |
| `platelet_count` | 250.0 | 250.0 | 249.368 | 231.148 | 206.737 | 168.243 | 147.995 | 136.755 | 133.403 | 90.0 |
| `serum_sodium` | 140.0 | 139.998 | 138.804 | 134.777 | 131.192 | 127.109 | 125.783 | 125.332 | 125.264 | 62.0 |

## 表 2：治疗对照表（探针：`acute_cholangitis`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.994/39.994 | 471.786/497.408 | 21.24/21.253 | 22.296/24.613 | 46.47/46.452 | 5.433/5.44 | 1.498 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.221/37.006 | 15.492/4.034 | 8.132/7.057 | 5.006/0.277 | 77.8/84.825 | 2.759/1.286 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.994/39.994 | 471.786/497.408 | 21.24/21.253 | 22.296/24.613 | 47.314/46.452 | 5.307/5.434 | 1.498 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.994/39.994 | 471.786/497.408 | 21.24/21.253 | 22.296/24.613 | 66.27/66.252 | 5.433/5.44 | 1.498 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.237/38.236 | 76.475/17.356 | 21.24/21.253 | 22.296/24.613 | 48.713/48.699 | 5.336/5.334 | 1.498 |

## 表 3：宿主压力表（探针：`acute_cholangitis`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.792 | 347.193 | 7.0/19.724 | 0.9/2.466 | 0.6/6.438 | 4.25 | 250.0 | 5.224 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.305 | 402.604 | 7.0/20.366 | 1.05/2.96 | 0.6/6.786 | 4.0 | 250.0 | 5.609 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 39.022 | 9.31 | 7.0/21.156 | 0.952/2.765 | 1.736/21.561 | 2.973 | 114.0 | 5.528 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.777 | 382.282 | 7.0/20.142 | 2.367/5.955 | 0.6/6.662 | 4.138 | 250.0 | 5.467 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.36 | 520.941 | 1.33/1.431 | 0.93/2.976 | 0.6/6.68 | 4.2 | 250.0 | 6.989 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.053 | 0.0142 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.383 | 0.0126 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.36 | 0.0147 | False | PASS |
