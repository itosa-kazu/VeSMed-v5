# VeSMed V7 四张体检表报告（`r1_diseases` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T10:44:35Z`
- 自动体检汇总：**`29/30` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] legionella_pneumonia:crp_textbook_rise_window`: CRP mod t50%=62.0h, d1=22.847, d2=89.335, d14=237.408 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=62.6/121.7/359.7 mg/L |
| table1 | `acute_cholangitis:crp_textbook_rise_window` | PASS | CRP mod t50%=44.0h, d1=22.771, d2=70.976, d14=121.746 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=18.0h < crp=44.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=22.0h < crp=44.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=48.0h <= alt=86.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=86.0h < alp=132.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=84.3/166.5/403.3 mg/L |
| table1 | `bacterial_pneumonia:crp_textbook_rise_window` | PASS | CRP mod t50%=54.0h, d1=19.46, d2=74.981, d14=166.46 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=24.0h < crp=54.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=28.0h < crp=54.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=132.4/237.4/401.7 mg/L |
| table1 | `legionella_pneumonia:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=62.0h, d1=22.847, d2=89.335, d14=237.408 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=26.0h < crp=62.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=34.0h < crp=62.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=96.0h <= alt=132.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=137.9, d5 abx=2.3 vs no_tx=179.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.8 vs no_tx=57.0; Lactate d3 vp=3.79 vs no_tx=3.79 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=6.5 vs no_tx=179.5; PCT toci=21.17 vs no_tx=21.17; z0 toci=1.434 vs 1.434 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=2.68 vs no_tx=3.64 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.349 vs 45yo=39.179 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=53.78 vs healthy=121.746; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=3.591 vs healthy=1.459 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.301, Lactate peak=5.121 vs healthy=2.516 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:acute_cholangitis` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:bacterial_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:legionella_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.099 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.13, CRP=219.4, Na=129.8 vs atypical: z0=0.00, CRP=2.6, Na=139.0 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=4.09, CRP=80.6 vs abx+ERCP: z1=0.00, Bil=0.84, CRP=1.9 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `acute_cholangitis`（急性胆管炎 / Acute cholangitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.605 | 38.586 | 39.092 | 39.162 | 39.179 | 39.179 | 39.179 | 39.179 | 18.0 |
| `white_blood_cell_count` | 7.0 | 9.329 | 12.907 | 16.203 | 17.08 | 17.325 | 17.334 | 17.334 | 17.334 | 22.0 |
| `serum_crp` | 1.0 | 1.441 | 22.771 | 70.976 | 98.423 | 117.473 | 120.999 | 121.693 | 121.746 | 44.0 |
| `serum_procalcitonin` | 0.045 | 0.064 | 0.47 | 2.475 | 4.617 | 6.767 | 7.351 | 7.523 | 7.546 | 62.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.481 | 97.464 | 97.463 | 97.463 | 97.463 | 97.463 | 48.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 449.592 | 449.176 | 449.129 | 449.129 | 449.129 | 449.129 | 50.0 |
| `respiratory_rate` | 16.0 | 16.093 | 17.366 | 19.477 | 21.579 | 22.992 | 23.116 | 23.122 | 23.122 | 50.0 |
| `systolic_blood_pressure` | 120.0 | 118.71 | 109.967 | 99.805 | 96.587 | 95.398 | 95.352 | 95.351 | 95.351 | 28.0 |
| `heart_rate` | 75.0 | 78.201 | 95.902 | 113.269 | 117.754 | 119.44 | 119.51 | 119.512 | 119.512 | 26.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.839 | 2.316 | 2.506 | 2.515 | 2.516 | 2.516 | 50.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 0.951 | 1.141 | 1.382 | 1.445 | 1.458 | 1.459 | 78.0 |
| `serum_ast` | 20.0 | 23.27 | 38.928 | 83.947 | 110.884 | 138.271 | 146.285 | 147.795 | 147.882 | 48.0 |
| `serum_alt` | 19.799 | 20.552 | 26.192 | 49.614 | 72.182 | 106.283 | 126.428 | 139.489 | 144.721 | 86.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 81.997 | 108.11 | 150.361 | 229.911 | 291.802 | 357.684 | 411.97 | 132.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.662 | 40.69 | 70.417 | 123.152 | 161.458 | 198.938 | 226.38 | 122.0 |
| `serum_bilirubin_total` | 0.6 | 0.603 | 0.757 | 1.721 | 2.757 | 4.04 | 4.592 | 4.866 | 4.944 | 74.0 |
| `platelet_count` | 250.0 | 249.996 | 249.447 | 237.001 | 218.865 | 189.421 | 175.243 | 168.046 | 166.02 | 88.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.395 | 38.343 | 39.117 | 39.28 | 39.369 | 39.41 | 39.45 | 39.488 | 24.0 |
| `white_blood_cell_count` | 7.0 | 8.679 | 11.884 | 15.645 | 16.829 | 17.449 | 17.7 | 17.948 | 18.178 | 28.0 |
| `serum_crp` | 1.0 | 1.227 | 19.46 | 74.981 | 110.982 | 141.583 | 152.292 | 160.013 | 166.46 | 54.0 |
| `serum_procalcitonin` | 0.045 | 0.053 | 0.233 | 1.448 | 2.655 | 4.107 | 4.847 | 5.498 | 6.081 | 84.0 |
| `oxygen_saturation` | 97.5 | 97.492 | 97.024 | 94.061 | 92.417 | 91.223 | 90.917 | 90.666 | 90.442 | 50.0 |
| `pao2_fio2_ratio` | 450.0 | 449.84 | 440.155 | 372.855 | 333.422 | 303.925 | 296.561 | 290.633 | 285.375 | 52.0 |
| `respiratory_rate` | 16.0 | 16.045 | 17.579 | 22.028 | 25.443 | 28.136 | 28.853 | 29.468 | 30.004 | 56.0 |
| `systolic_blood_pressure` | 120.0 | 119.484 | 112.143 | 103.181 | 100.803 | 99.376 | 98.631 | 97.866 | 97.15 | 32.0 |
| `heart_rate` | 75.0 | 76.156 | 91.695 | 111.415 | 116.56 | 119.234 | 120.458 | 121.759 | 123.15 | 32.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.588 | 2.029 | 2.233 | 2.341 | 2.44 | 2.528 | 62.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.936 | 1.107 | 1.334 | 1.412 | 1.461 | 1.498 | 88.0 |
| `serum_ast` | 20.0 | 20.0 | 20.0 | 20.045 | 21.018 | 23.895 | 25.567 | 27.203 | 28.708 | 132.0 |
| `serum_alt` | 19.799 | 19.799 | 19.799 | 19.81 | 20.212 | 22.219 | 24.019 | 26.06 | 27.898 | 164.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.424 | 80.446 | 80.757 | 81.152 | 81.731 | 82.378 | 200.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.785 | 20.797 | 20.968 | 21.176 | 21.465 | 21.768 | 192.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.6 | 0.603 | 0.618 | 0.631 | 0.643 | 0.654 | 152.0 |
| `platelet_count` | 250.0 | 250.0 | 249.67 | 235.89 | 215.931 | 183.335 | 165.674 | 152.865 | 145.115 | 96.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.948 | 139.632 | 138.664 | 138.185 | 137.912 | 137.751 | 108.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.315 | 38.256 | 39.125 | 39.353 | 39.524 | 39.599 | 39.64 | 39.678 | 26.0 |
| `white_blood_cell_count` | 7.0 | 7.986 | 10.215 | 12.802 | 13.798 | 14.518 | 14.846 | 15.31 | 15.737 | 34.0 |
| `serum_crp` | 1.0 | 1.243 | 22.847 | 89.335 | 139.451 | 194.5 | 219.438 | 231.223 | 237.408 | 62.0 |
| `serum_procalcitonin` | 0.045 | 0.047 | 0.1 | 0.341 | 0.612 | 1.024 | 1.275 | 1.568 | 1.784 | 106.0 |
| `oxygen_saturation` | 97.5 | 97.486 | 96.806 | 93.936 | 92.696 | 91.811 | 91.489 | 90.971 | 90.475 | 48.0 |
| `pao2_fio2_ratio` | 450.0 | 449.731 | 435.552 | 369.764 | 339.288 | 317.611 | 309.95 | 297.871 | 286.237 | 50.0 |
| `respiratory_rate` | 16.0 | 16.034 | 17.587 | 22.054 | 24.682 | 26.908 | 27.65 | 28.67 | 29.806 | 56.0 |
| `systolic_blood_pressure` | 120.0 | 119.522 | 113.094 | 107.101 | 105.226 | 103.806 | 102.925 | 101.271 | 99.717 | 34.0 |
| `heart_rate` | 75.0 | 75.771 | 88.423 | 100.576 | 102.83 | 104.365 | 105.272 | 107.163 | 109.267 | 30.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.306 | 1.536 | 1.762 | 1.866 | 2.067 | 2.283 | 122.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.92 | 1.023 | 1.197 | 1.269 | 1.363 | 1.467 | 116.0 |
| `serum_ast` | 20.0 | 20.338 | 24.332 | 38.457 | 53.447 | 75.43 | 86.123 | 97.068 | 110.687 | 96.0 |
| `serum_alt` | 19.799 | 19.859 | 21.212 | 28.224 | 37.721 | 57.345 | 71.942 | 87.084 | 102.642 | 132.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.443 | 81.048 | 81.99 | 84.113 | 86.044 | 88.39 | 90.786 | 158.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.795 | 21.139 | 21.672 | 22.848 | 23.873 | 25.05 | 26.187 | 150.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.606 | 0.649 | 0.697 | 0.779 | 0.827 | 0.868 | 0.902 | 102.0 |
| `platelet_count` | 250.0 | 250.0 | 249.806 | 239.258 | 222.823 | 195.805 | 180.178 | 168.71 | 160.687 | 102.0 |
| `serum_sodium` | 140.0 | 139.999 | 139.589 | 136.982 | 134.395 | 131.158 | 129.78 | 128.88 | 128.21 | 76.0 |

## 表 2：治疗对照表（探针：`acute_cholangitis`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.526/39.531 | 169.547/179.452 | 19.485/19.498 | 19.205/21.172 | 57.002/56.91 | 3.794/3.837 | 1.434 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.068/37.002 | 6.816/2.322 | 7.634/7.021 | 0.673/0.207 | 83.019/84.955 | 1.294/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.482/39.527 | 160.114/175.109 | 19.485/19.498 | 19.205/21.172 | 59.152/56.975 | 3.113/3.801 | 1.434 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.526/39.531 | 169.547/179.452 | 19.485/19.498 | 19.205/21.172 | 74.822/74.73 | 3.794/3.837 | 1.434 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.549/37.542 | 28.699/6.545 | 19.485/19.498 | 19.205/21.172 | 60.17/60.206 | 3.234/3.218 | 1.434 |

## 表 3：宿主压力表（探针：`acute_cholangitis`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.179 | 121.746 | 7.0/17.334 | 0.9/1.459 | 0.6/4.944 | 4.25 | 250.0 | 2.516 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.349 | 135.687 | 7.0/18.101 | 1.05/1.825 | 0.6/5.379 | 4.0 | 250.0 | 2.882 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.917 | 53.78 | 5.98/18.154 | 0.952/1.873 | 1.736/17.966 | 2.973 | 114.0 | 3.301 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.62 | 130.229 | 7.0/17.833 | 2.367/3.591 | 0.6/5.21 | 4.138 | 250.0 | 2.714 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.853 | 172.197 | 1.33/2.301 | 0.93/2.22 | 0.6/5.678 | 4.2 | 250.0 | 5.121 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.031 | 0.0174 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.098 | 0.0523 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.099 | 0.0519 | False | PASS |
