# VeSMed V7 四张体检表报告（`diseases_round2` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:47:12Z`
- 自动体检汇总：**`27/30` 通过**（未通过：`3` 条）

## 未通过条目
- `[table1] acute_cholangitis:crp_textbook_rise_window`: CRP mod t50%=70.0h, d1=3.775, d2=36.369, d14=154.572 mg/L
- `[table1] bacterial_pneumonia:crp_textbook_rise_window`: CRP mod t50%=60.0h, d1=5.037, d2=32.627, d14=85.215 mg/L
- `[table1] legionella_pneumonia:crp_textbook_rise_window`: CRP mod t50%=62.0h, d1=4.922, d2=33.249, d14=94.521 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=53.9/154.6/355.9 mg/L |
| table1 | `acute_cholangitis:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=70.0h, d1=3.775, d2=36.369, d14=154.572 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=26.0h < crp=70.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=28.0h < crp=70.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=62.0h <= alt=92.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=92.0h < alp=138.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=30.8/85.2/273.3 mg/L |
| table1 | `bacterial_pneumonia:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=60.0h, d1=5.037, d2=32.627, d14=85.215 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=24.0h < crp=60.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=26.0h < crp=60.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=41.6/94.5/409.2 mg/L |
| table1 | `legionella_pneumonia:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=62.0h, d1=4.922, d2=33.249, d14=94.521 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=24.0h < crp=62.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=62.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=72.0h <= alt=106.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=150.0, d5 abx=3.1 vs no_tx=217.3 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=66.6 vs no_tx=46.8; Lactate d3 vp=5.42 vs no_tx=5.42 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=7.9 vs no_tx=217.3; PCT toci=24.40 vs no_tx=24.40; z0 toci=1.498 vs 1.498 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=5.02 vs no_tx=5.37 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.292 vs 45yo=39.758 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=11.06 vs healthy=154.572; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.939 vs healthy=2.456 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.445, Lactate peak=6.981 vs healthy=5.193 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:acute_cholangitis` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:bacterial_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:legionella_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.369 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.09, CRP=90.7, Na=126.0 vs atypical: z0=0.00, CRP=1.8, Na=138.8 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=5.15, CRP=54.8 vs abx+ERCP: z1=0.00, Bil=1.07, CRP=2.5 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `acute_cholangitis`（急性胆管炎 / Acute cholangitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.372 | 38.315 | 39.267 | 39.628 | 39.752 | 39.758 | 39.758 | 39.758 | 26.0 |
| `white_blood_cell_count` | 7.0 | 8.595 | 12.407 | 17.314 | 19.019 | 19.677 | 19.721 | 19.724 | 19.724 | 28.0 |
| `serum_crp` | 1.0 | 1.028 | 3.775 | 36.369 | 84.12 | 139.554 | 151.816 | 154.374 | 154.572 | 70.0 |
| `serum_procalcitonin` | 0.045 | 0.052 | 0.276 | 2.233 | 5.763 | 10.833 | 12.493 | 13.004 | 13.073 | 78.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.04 | 16.952 | 21.478 | 25.877 | 28.446 | 28.688 | 28.708 | 28.708 | 54.0 |
| `systolic_blood_pressure` | 120.0 | 117.48 | 105.367 | 85.352 | 76.052 | 73.389 | 73.244 | 73.236 | 73.236 | 34.0 |
| `heart_rate` | 75.0 | 76.401 | 93.211 | 119.189 | 128.53 | 130.112 | 130.199 | 130.214 | 130.214 | 32.0 |
| `serum_lactate` | 1.25 | 1.26 | 1.808 | 3.684 | 4.728 | 5.155 | 5.191 | 5.193 | 5.193 | 42.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.903 | 1.152 | 1.633 | 2.258 | 2.419 | 2.453 | 2.456 | 76.0 |
| `serum_ast` | 20.0 | 23.573 | 51.628 | 179.157 | 349.75 | 515.405 | 539.442 | 532.064 | 519.784 | 62.0 |
| `serum_alt` | 19.799 | 20.585 | 30.252 | 94.123 | 208.39 | 406.774 | 507.967 | 563.7 | 575.307 | 92.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 81.654 | 108.089 | 157.707 | 264.822 | 350.769 | 441.969 | 516.39 | 138.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.462 | 42.147 | 88.026 | 192.721 | 273.07 | 351.241 | 407.392 | 132.0 |
| `serum_bilirubin_total` | 0.6 | 0.602 | 0.728 | 1.732 | 3.079 | 5.063 | 5.933 | 6.345 | 6.433 | 82.0 |
| `platelet_count` | 250.0 | 249.99 | 248.927 | 226.603 | 187.635 | 120.796 | 88.225 | 71.487 | 66.756 | 92.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.423 | 38.382 | 39.127 | 39.284 | 39.373 | 39.413 | 39.448 | 39.477 | 24.0 |
| `white_blood_cell_count` | 7.0 | 8.687 | 11.822 | 15.129 | 15.955 | 16.308 | 16.452 | 16.586 | 16.702 | 26.0 |
| `serum_crp` | 1.0 | 1.062 | 5.037 | 32.627 | 52.918 | 71.104 | 77.604 | 81.997 | 85.215 | 60.0 |
| `serum_procalcitonin` | 0.045 | 0.051 | 0.149 | 0.628 | 0.987 | 1.342 | 1.49 | 1.597 | 1.676 | 64.0 |
| `oxygen_saturation` | 97.5 | 97.494 | 97.186 | 94.186 | 92.544 | 91.448 | 91.186 | 91.009 | 90.86 | 50.0 |
| `pao2_fio2_ratio` | 450.0 | 449.894 | 443.533 | 376.031 | 336.251 | 309.157 | 302.795 | 298.602 | 295.101 | 50.0 |
| `respiratory_rate` | 16.0 | 16.052 | 17.597 | 22.987 | 26.437 | 28.08 | 28.518 | 28.807 | 29.037 | 46.0 |
| `systolic_blood_pressure` | 120.0 | 119.243 | 111.099 | 101.558 | 98.882 | 97.307 | 96.783 | 96.348 | 95.962 | 30.0 |
| `heart_rate` | 75.0 | 76.024 | 90.386 | 107.994 | 111.499 | 113.607 | 114.636 | 115.496 | 116.219 | 30.0 |
| `serum_lactate` | 1.25 | 1.252 | 1.493 | 2.591 | 2.989 | 3.259 | 3.364 | 3.447 | 3.516 | 42.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 1.039 | 1.3 | 1.611 | 1.719 | 1.775 | 1.807 | 78.0 |
| `serum_ast` | 20.0 | 20.0 | 20.006 | 20.699 | 23.499 | 27.782 | 29.645 | 30.806 | 31.609 | 94.0 |
| `serum_alt` | 19.799 | 19.799 | 19.8 | 20.047 | 21.517 | 25.096 | 27.653 | 29.831 | 31.254 | 128.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.432 | 80.6 | 81.325 | 82.038 | 82.89 | 83.687 | 170.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.789 | 20.883 | 21.28 | 21.652 | 22.068 | 22.425 | 162.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.601 | 0.611 | 0.634 | 0.648 | 0.659 | 0.665 | 118.0 |
| `platelet_count` | 250.0 | 250.0 | 249.79 | 234.909 | 211.166 | 173.297 | 152.979 | 139.453 | 132.606 | 94.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.983 | 139.885 | 139.584 | 139.427 | 139.342 | 139.297 | 110.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.473 | 38.531 | 39.418 | 39.695 | 39.868 | 39.909 | 39.921 | 39.923 | 24.0 |
| `white_blood_cell_count` | 7.0 | 8.032 | 10.37 | 13.128 | 14.249 | 14.963 | 15.138 | 15.19 | 15.197 | 30.0 |
| `serum_crp` | 1.0 | 1.054 | 4.922 | 33.249 | 56.639 | 81.872 | 90.737 | 93.996 | 94.521 | 62.0 |
| `serum_procalcitonin` | 0.045 | 0.047 | 0.087 | 0.254 | 0.441 | 0.704 | 0.823 | 0.877 | 0.888 | 76.0 |
| `oxygen_saturation` | 97.5 | 97.479 | 96.321 | 92.746 | 90.852 | 89.463 | 89.186 | 89.103 | 89.092 | 44.0 |
| `pao2_fio2_ratio` | 450.0 | 449.603 | 425.448 | 343.101 | 297.105 | 262.887 | 256.111 | 254.086 | 253.807 | 46.0 |
| `respiratory_rate` | 16.0 | 16.067 | 18.44 | 25.042 | 28.203 | 30.509 | 31.161 | 31.361 | 31.389 | 44.0 |
| `systolic_blood_pressure` | 120.0 | 118.413 | 110.474 | 101.967 | 98.897 | 96.906 | 96.539 | 96.43 | 96.415 | 30.0 |
| `heart_rate` | 75.0 | 76.644 | 92.945 | 110.898 | 115.733 | 120.08 | 121.246 | 121.596 | 121.644 | 30.0 |
| `serum_lactate` | 1.25 | 1.257 | 1.623 | 2.701 | 3.17 | 3.612 | 3.697 | 3.722 | 3.726 | 42.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.902 | 1.091 | 1.388 | 1.781 | 1.935 | 1.991 | 1.999 | 78.0 |
| `serum_ast` | 20.0 | 20.393 | 25.183 | 46.259 | 75.73 | 114.541 | 126.559 | 130.695 | 131.323 | 72.0 |
| `serum_alt` | 19.799 | 19.868 | 21.538 | 31.662 | 49.765 | 87.421 | 111.065 | 128.081 | 135.365 | 106.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.451 | 81.309 | 82.868 | 86.635 | 90.104 | 94.063 | 97.401 | 152.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.8 | 21.293 | 22.2 | 24.372 | 26.299 | 28.353 | 29.903 | 144.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.607 | 0.654 | 0.72 | 0.836 | 0.904 | 0.947 | 0.961 | 96.0 |
| `platelet_count` | 250.0 | 250.0 | 249.864 | 236.941 | 214.819 | 176.078 | 153.548 | 139.715 | 135.229 | 98.0 |
| `serum_sodium` | 140.0 | 139.999 | 139.295 | 135.548 | 132.043 | 127.642 | 126.016 | 125.387 | 125.273 | 68.0 |

## 表 2：治疗对照表（探针：`acute_cholangitis`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.978/39.979 | 201.959/217.348 | 21.224/21.252 | 21.479/24.397 | 46.786/46.739 | 5.416/5.428 | 1.498 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.369/37.011 | 27.621/3.116 | 8.444/7.088 | 5.55/0.302 | 75.383/84.695 | 3.09/1.308 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.978/39.979 | 201.959/217.348 | 21.224/21.252 | 21.479/24.397 | 47.629/46.74 | 5.284/5.423 | 1.498 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.978/39.979 | 201.959/217.348 | 21.224/21.252 | 21.479/24.397 | 66.586/66.539 | 5.416/5.428 | 1.498 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.194/38.195 | 30.455/7.898 | 21.224/21.252 | 21.479/24.397 | 49.053/49.01 | 5.319/5.321 | 1.498 |

## 表 3：宿主压力表（探针：`acute_cholangitis`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.758 | 154.572 | 7.0/19.724 | 0.9/2.456 | 0.6/6.433 | 4.25 | 250.0 | 5.193 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.292 | 178.289 | 7.0/20.366 | 1.05/2.952 | 0.6/6.782 | 4.0 | 250.0 | 5.596 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 39.014 | 11.06 | 7.0/21.156 | 0.952/2.759 | 1.736/21.549 | 2.973 | 114.0 | 5.517 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.757 | 169.606 | 7.0/20.142 | 2.367/5.939 | 0.6/6.658 | 4.138 | 250.0 | 5.456 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.351 | 231.525 | 1.33/1.445 | 0.93/2.974 | 0.6/6.677 | 4.2 | 250.0 | 6.981 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.039 | 0.0146 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.369 | 0.0126 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.34 | 0.0153 | False | PASS |
