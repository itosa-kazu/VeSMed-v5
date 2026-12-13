# VeSMed V7 四张体检表报告（`f3_diseases` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T10:29:18Z`
- 自动体检汇总：**`29/30` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] bacterial_pneumonia:crp_textbook_rise_window`: CRP mod t50%=64.0h, d1=7.799, d2=55.874, d14=160.741 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=52.5/115.0/337.6 mg/L |
| table1 | `acute_cholangitis:crp_textbook_rise_window` | PASS | CRP mod t50%=42.0h, d1=22.16, d2=67.764, d14=114.976 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=18.0h < crp=42.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=22.0h < crp=42.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=62.0h <= alt=94.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=94.0h < alp=134.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=83.5/160.7/424.5 mg/L |
| table1 | `bacterial_pneumonia:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=64.0h, d1=7.799, d2=55.874, d14=160.741 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=28.0h < crp=64.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=34.0h < crp=64.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=91.4/165.4/525.2 mg/L |
| table1 | `legionella_pneumonia:crp_textbook_rise_window` | PASS | CRP mod t50%=46.0h, d1=32.219, d2=87.664, d14=165.399 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=18.0h < crp=46.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=22.0h < crp=46.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=78.0h <= alt=112.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=132.5, d5 abx=2.3 vs no_tx=174.2 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.2 vs no_tx=56.4; Lactate d3 vp=4.66 vs no_tx=4.66 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=6.3 vs no_tx=174.2; PCT toci=4.76 vs no_tx=4.76; z0 toci=1.434 vs 1.434 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.16 vs no_tx=4.48 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.337 vs 45yo=39.147 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=51.963 vs healthy=114.976; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=3.787 vs healthy=1.548 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.254, Lactate peak=5.763 vs healthy=2.916 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:acute_cholangitis` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:bacterial_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:legionella_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.288 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.09, CRP=162.6, Na=124.4 vs atypical: z0=0.00, CRP=2.0, Na=138.7 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=4.76, CRP=77.6 vs abx+ERCP: z1=0.00, Bil=0.90, CRP=1.9 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `acute_cholangitis`（急性胆管炎 / Acute cholangitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.605 | 38.579 | 39.064 | 39.13 | 39.146 | 39.147 | 39.147 | 39.147 | 18.0 |
| `white_blood_cell_count` | 7.0 | 9.312 | 12.764 | 15.873 | 16.704 | 16.942 | 16.951 | 16.951 | 16.951 | 22.0 |
| `serum_crp` | 1.0 | 1.441 | 22.16 | 67.764 | 93.284 | 110.999 | 114.281 | 114.927 | 114.976 | 42.0 |
| `serum_procalcitonin` | 0.045 | 0.058 | 0.253 | 0.947 | 1.557 | 2.133 | 2.287 | 2.332 | 2.338 | 58.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.487 | 97.477 | 97.476 | 97.476 | 97.476 | 97.476 | 48.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 449.728 | 449.468 | 449.438 | 449.438 | 449.438 | 449.438 | 50.0 |
| `respiratory_rate` | 16.0 | 16.093 | 17.355 | 20.037 | 22.415 | 23.807 | 23.925 | 23.931 | 23.931 | 48.0 |
| `systolic_blood_pressure` | 120.0 | 118.49 | 109.623 | 99.779 | 96.734 | 95.658 | 95.611 | 95.61 | 95.61 | 28.0 |
| `heart_rate` | 75.0 | 78.223 | 96.122 | 112.929 | 117.286 | 118.775 | 118.846 | 118.848 | 118.848 | 26.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.28 | 2.295 | 2.739 | 2.907 | 2.916 | 2.916 | 2.916 | 42.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 0.988 | 1.211 | 1.47 | 1.535 | 1.548 | 1.548 | 74.0 |
| `serum_ast` | 20.0 | 24.149 | 51.226 | 186.702 | 324.701 | 465.697 | 499.178 | 505.221 | 505.566 | 62.0 |
| `serum_alt` | 19.799 | 20.723 | 29.738 | 92.096 | 181.822 | 331.765 | 416.748 | 471.53 | 493.463 | 94.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 81.997 | 108.847 | 153.9 | 240.494 | 308.049 | 379.966 | 439.223 | 134.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.663 | 41.278 | 73.063 | 130.79 | 172.864 | 214.036 | 244.181 | 122.0 |
| `serum_bilirubin_total` | 0.6 | 0.603 | 0.76 | 1.815 | 3.071 | 4.707 | 5.414 | 5.767 | 5.866 | 76.0 |
| `platelet_count` | 250.0 | 250.0 | 249.762 | 238.41 | 219.29 | 188.581 | 174.03 | 166.654 | 164.578 | 88.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.256 | 38.045 | 38.919 | 39.172 | 39.327 | 39.382 | 39.428 | 39.468 | 28.0 |
| `white_blood_cell_count` | 7.0 | 8.201 | 10.907 | 14.587 | 16.152 | 17.098 | 17.426 | 17.705 | 17.952 | 34.0 |
| `serum_crp` | 1.0 | 1.061 | 7.799 | 55.874 | 93.032 | 130.72 | 144.812 | 153.902 | 160.741 | 64.0 |
| `serum_procalcitonin` | 0.045 | 0.048 | 0.104 | 0.503 | 0.961 | 1.534 | 1.809 | 2.022 | 2.192 | 84.0 |
| `oxygen_saturation` | 97.5 | 97.497 | 97.357 | 95.098 | 93.499 | 91.615 | 91.031 | 90.708 | 90.467 | 64.0 |
| `pao2_fio2_ratio` | 450.0 | 449.934 | 447.053 | 396.583 | 358.464 | 313.516 | 299.312 | 291.625 | 285.975 | 66.0 |
| `respiratory_rate` | 16.0 | 16.026 | 16.802 | 20.915 | 24.634 | 28.644 | 29.952 | 30.774 | 31.389 | 66.0 |
| `systolic_blood_pressure` | 120.0 | 119.694 | 114.086 | 105.164 | 100.935 | 98.266 | 97.179 | 96.244 | 95.4 | 40.0 |
| `heart_rate` | 75.0 | 75.569 | 87.751 | 106.454 | 114.414 | 119.32 | 121.354 | 123.249 | 124.864 | 38.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.811 | 2.381 | 2.731 | 2.903 | 3.033 | 3.141 | 62.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.928 | 1.109 | 1.399 | 1.521 | 1.595 | 1.64 | 96.0 |
| `serum_ast` | 20.0 | 20.0 | 20.0 | 20.147 | 22.925 | 32.215 | 37.653 | 41.798 | 44.782 | 122.0 |
| `serum_alt` | 19.799 | 19.799 | 19.799 | 19.838 | 20.998 | 27.158 | 32.758 | 38.456 | 42.773 | 156.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.424 | 80.487 | 81.321 | 82.314 | 83.618 | 84.914 | 188.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.785 | 20.82 | 21.282 | 21.812 | 22.47 | 23.077 | 180.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.6 | 0.607 | 0.649 | 0.682 | 0.709 | 0.727 | 140.0 |
| `platelet_count` | 250.0 | 250.0 | 249.916 | 241.345 | 221.974 | 184.734 | 162.084 | 145.154 | 135.357 | 110.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.977 | 139.807 | 138.991 | 138.344 | 137.959 | 137.769 | 128.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.81 | 38.915 | 39.56 | 39.748 | 39.844 | 39.859 | 39.861 | 39.861 | 18.0 |
| `white_blood_cell_count` | 7.0 | 8.87 | 11.369 | 13.663 | 14.485 | 14.939 | 15.016 | 15.036 | 15.042 | 22.0 |
| `serum_crp` | 1.0 | 2.384 | 32.219 | 87.664 | 122.755 | 154.256 | 162.632 | 165.006 | 165.399 | 46.0 |
| `serum_procalcitonin` | 0.045 | 0.054 | 0.129 | 0.351 | 0.554 | 0.802 | 0.893 | 0.927 | 0.934 | 64.0 |
| `oxygen_saturation` | 97.5 | 97.456 | 95.569 | 91.911 | 90.214 | 89.029 | 88.803 | 88.759 | 88.755 | 38.0 |
| `pao2_fio2_ratio` | 450.0 | 449.152 | 409.579 | 323.662 | 281.908 | 257.582 | 253.724 | 252.971 | 252.912 | 40.0 |
| `respiratory_rate` | 16.0 | 16.207 | 19.496 | 26.362 | 30.839 | 34.016 | 34.674 | 34.805 | 34.815 | 46.0 |
| `systolic_blood_pressure` | 120.0 | 115.632 | 106.484 | 99.988 | 97.859 | 96.583 | 96.371 | 96.325 | 96.316 | 22.0 |
| `heart_rate` | 75.0 | 81.808 | 104.189 | 121.946 | 127.499 | 132.028 | 132.839 | 132.995 | 133.004 | 24.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.552 | 2.614 | 3.019 | 3.367 | 3.435 | 3.448 | 3.45 | 40.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.903 | 1.108 | 1.39 | 1.728 | 1.842 | 1.876 | 1.88 | 74.0 |
| `serum_ast` | 20.0 | 21.189 | 29.866 | 71.774 | 136.513 | 227.795 | 262.458 | 273.094 | 274.282 | 78.0 |
| `serum_alt` | 19.799 | 20.011 | 23.126 | 41.741 | 78.673 | 157.091 | 211.295 | 250.107 | 266.322 | 112.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.486 | 81.529 | 83.392 | 87.751 | 91.626 | 95.92 | 99.493 | 148.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.82 | 21.423 | 22.518 | 25.061 | 27.229 | 29.459 | 31.112 | 140.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.615 | 0.692 | 0.804 | 0.996 | 1.104 | 1.166 | 1.184 | 92.0 |
| `platelet_count` | 250.0 | 250.0 | 249.506 | 233.45 | 210.838 | 174.156 | 154.482 | 143.427 | 140.103 | 92.0 |
| `serum_sodium` | 140.0 | 139.998 | 138.797 | 134.604 | 130.703 | 126.083 | 124.421 | 123.821 | 123.726 | 66.0 |

## 表 2：治疗对照表（探针：`acute_cholangitis`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.509/39.515 | 164.059/174.187 | 19.091/19.103 | 4.382/4.759 | 56.425/56.309 | 4.659/4.712 | 1.434 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.068/37.002 | 6.725/2.296 | 7.603/7.02 | 0.313/0.117 | 82.823/84.951 | 1.397/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.464/39.51 | 154.857/169.808 | 19.091/19.103 | 4.382/4.759 | 58.703/56.394 | 3.68/4.668 | 1.434 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.509/39.515 | 164.059/174.187 | 19.091/19.103 | 4.382/4.759 | 74.245/74.129 | 4.659/4.712 | 1.434 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.519/37.511 | 27.505/6.279 | 19.091/19.103 | 4.382/4.759 | 60.337/60.403 | 3.763/3.722 | 1.434 |

## 表 3：宿主压力表（探针：`acute_cholangitis`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.147 | 114.976 | 7.0/16.951 | 0.9/1.548 | 0.6/5.866 | 4.25 | 250.0 | 2.916 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.337 | 130.801 | 7.0/17.688 | 1.05/1.949 | 0.6/6.464 | 4.0 | 250.0 | 3.335 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.899 | 51.963 | 5.98/17.701 | 0.952/1.995 | 1.736/21.909 | 2.973 | 114.0 | 3.964 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.6 | 123.751 | 7.0/17.43 | 2.367/3.787 | 0.6/6.226 | 4.138 | 250.0 | 3.137 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.822 | 159.941 | 1.33/2.254 | 0.93/2.368 | 0.6/6.834 | 4.2 | 250.0 | 5.763 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.051 | 0.0235 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.217 | 0.0004 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.288 | 0.0192 | False | PASS |
