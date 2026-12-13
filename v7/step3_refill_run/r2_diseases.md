# VeSMed V7 四张体检表报告（`r2_diseases` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T10:52:06Z`
- 自动体检汇总：**`29/30` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] legionella_pneumonia:crp_textbook_rise_window`: CRP mod t50%=54.0h, d1=27.015, d2=99.466, d14=222.274 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=62.6/121.7/359.7 mg/L |
| table1 | `acute_cholangitis:crp_textbook_rise_window` | PASS | CRP mod t50%=44.0h, d1=22.771, d2=70.976, d14=121.746 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=18.0h < crp=44.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=22.0h < crp=44.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=36.0h <= alt=64.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=64.0h < alp=132.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=78.8/160.9/419.2 mg/L |
| table1 | `bacterial_pneumonia:crp_textbook_rise_window` | PASS | CRP mod t50%=48.0h, d1=21.456, d2=81.241, d14=160.932 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=22.0h < crp=48.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=26.0h < crp=48.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=104.5/222.3/407.4 mg/L |
| table1 | `legionella_pneumonia:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=54.0h, d1=27.015, d2=99.466, d14=222.274 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=24.0h < crp=54.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=26.0h < crp=54.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=68.0h <= alt=102.0h |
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
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.112 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.09, CRP=212.7, Na=129.9 vs atypical: z0=0.00, CRP=2.8, Na=138.8 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=4.42, CRP=80.6 vs abx+ERCP: z1=0.00, Bil=0.86, CRP=1.9 |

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
| `serum_ast` | 20.0 | 25.708 | 59.279 | 147.426 | 180.613 | 190.265 | 194.716 | 195.66 | 195.715 | 36.0 |
| `serum_alt` | 19.799 | 21.08 | 32.692 | 80.298 | 116.601 | 153.352 | 173.648 | 186.795 | 192.061 | 64.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 82.112 | 109.942 | 154.138 | 235.578 | 298.568 | 365.617 | 420.864 | 132.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.744 | 42.226 | 73.322 | 127.238 | 166.144 | 204.211 | 232.083 | 120.0 |
| `serum_bilirubin_total` | 0.6 | 0.605 | 0.786 | 1.881 | 3.016 | 4.314 | 4.862 | 5.135 | 5.212 | 70.0 |
| `platelet_count` | 250.0 | 249.996 | 249.447 | 237.001 | 218.865 | 189.421 | 175.243 | 168.046 | 166.02 | 88.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.415 | 38.399 | 39.178 | 39.323 | 39.377 | 39.394 | 39.411 | 39.426 | 22.0 |
| `white_blood_cell_count` | 7.0 | 8.754 | 12.178 | 16.124 | 17.228 | 17.644 | 17.753 | 17.853 | 17.945 | 26.0 |
| `serum_crp` | 1.0 | 1.257 | 21.456 | 81.241 | 118.884 | 147.272 | 154.653 | 158.36 | 160.932 | 48.0 |
| `serum_procalcitonin` | 0.045 | 0.054 | 0.318 | 1.964 | 3.51 | 5.076 | 5.661 | 6.027 | 6.286 | 66.0 |
| `oxygen_saturation` | 97.5 | 97.491 | 96.98 | 93.948 | 92.259 | 91.248 | 91.09 | 90.987 | 90.897 | 46.0 |
| `pao2_fio2_ratio` | 450.0 | 449.831 | 439.231 | 370.308 | 329.717 | 304.379 | 300.497 | 298.068 | 295.964 | 48.0 |
| `respiratory_rate` | 16.0 | 16.048 | 17.694 | 22.416 | 26.263 | 28.682 | 29.096 | 29.351 | 29.566 | 52.0 |
| `systolic_blood_pressure` | 120.0 | 119.303 | 110.408 | 100.262 | 98.209 | 97.44 | 97.133 | 96.847 | 96.58 | 28.0 |
| `heart_rate` | 75.0 | 76.312 | 93.082 | 114.643 | 119.392 | 121.005 | 121.52 | 122.015 | 122.569 | 30.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.879 | 2.29 | 2.43 | 2.481 | 2.521 | 2.557 | 50.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 0.959 | 1.166 | 1.403 | 1.469 | 1.497 | 1.512 | 78.0 |
| `serum_ast` | 20.0 | 20.0 | 20.0 | 20.135 | 22.2 | 26.292 | 27.822 | 28.706 | 29.355 | 96.0 |
| `serum_alt` | 19.799 | 19.799 | 19.799 | 19.833 | 20.732 | 23.82 | 25.918 | 27.627 | 28.737 | 130.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.424 | 80.48 | 80.98 | 81.483 | 82.079 | 82.638 | 174.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.785 | 20.816 | 21.091 | 21.354 | 21.643 | 21.892 | 166.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.6 | 0.606 | 0.629 | 0.643 | 0.653 | 0.658 | 120.0 |
| `platelet_count` | 250.0 | 250.0 | 249.345 | 232.521 | 209.217 | 173.523 | 156.211 | 145.857 | 141.28 | 88.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.944 | 139.602 | 138.632 | 138.227 | 138.052 | 137.979 | 100.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.363 | 38.383 | 39.222 | 39.412 | 39.519 | 39.546 | 39.562 | 39.574 | 24.0 |
| `white_blood_cell_count` | 7.0 | 8.21 | 10.697 | 13.443 | 14.357 | 14.854 | 14.973 | 15.039 | 15.089 | 26.0 |
| `serum_crp` | 1.0 | 1.337 | 27.015 | 99.466 | 150.493 | 197.992 | 212.71 | 219.07 | 222.274 | 54.0 |
| `serum_procalcitonin` | 0.045 | 0.049 | 0.12 | 0.452 | 0.796 | 1.229 | 1.41 | 1.504 | 1.549 | 74.0 |
| `oxygen_saturation` | 97.5 | 97.493 | 97.181 | 94.369 | 92.838 | 91.819 | 91.607 | 91.529 | 91.486 | 48.0 |
| `pao2_fio2_ratio` | 450.0 | 449.875 | 443.409 | 380.05 | 342.941 | 317.798 | 312.575 | 310.7 | 309.691 | 50.0 |
| `respiratory_rate` | 16.0 | 16.038 | 17.49 | 21.883 | 24.816 | 26.974 | 27.409 | 27.575 | 27.672 | 48.0 |
| `systolic_blood_pressure` | 120.0 | 119.382 | 112.359 | 106.303 | 104.73 | 103.841 | 103.613 | 103.481 | 103.379 | 26.0 |
| `heart_rate` | 75.0 | 75.989 | 89.79 | 102.219 | 103.775 | 104.347 | 104.543 | 104.702 | 104.842 | 26.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.25 | 1.358 | 1.61 | 1.767 | 1.804 | 1.823 | 1.836 | 64.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.926 | 1.046 | 1.212 | 1.263 | 1.281 | 1.288 | 82.0 |
| `serum_ast` | 20.0 | 20.434 | 25.194 | 40.745 | 56.852 | 77.231 | 84.077 | 86.843 | 88.101 | 68.0 |
| `serum_alt` | 19.799 | 19.876 | 21.516 | 29.28 | 39.642 | 59.341 | 71.863 | 81.063 | 85.616 | 102.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.448 | 81.116 | 82.114 | 84.291 | 86.152 | 88.218 | 89.975 | 144.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.798 | 21.179 | 21.744 | 22.949 | 23.928 | 24.935 | 25.704 | 134.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.607 | 0.654 | 0.705 | 0.786 | 0.827 | 0.852 | 0.861 | 86.0 |
| `platelet_count` | 250.0 | 250.0 | 249.758 | 237.88 | 220.533 | 193.549 | 179.792 | 171.871 | 168.968 | 90.0 |
| `serum_sodium` | 140.0 | 139.999 | 139.495 | 136.818 | 134.223 | 131.061 | 129.867 | 129.374 | 129.23 | 68.0 |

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
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.179 | 121.746 | 7.0/17.334 | 0.9/1.459 | 0.6/5.212 | 4.25 | 250.0 | 2.516 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.349 | 135.687 | 7.0/18.101 | 1.05/1.825 | 0.6/5.674 | 4.0 | 250.0 | 2.882 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.917 | 53.78 | 5.98/18.154 | 0.952/1.873 | 1.736/18.976 | 2.973 | 114.0 | 3.301 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.62 | 130.229 | 7.0/17.833 | 2.367/3.591 | 0.6/5.495 | 4.138 | 250.0 | 2.714 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.853 | 172.197 | 1.33/2.301 | 0.93/2.22 | 0.6/5.987 | 4.2 | 250.0 | 5.121 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.034 | 0.0069 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.099 | 0.0117 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.112 | 0.0162 | False | PASS |
