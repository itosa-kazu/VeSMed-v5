# VeSMed V7 四张体检表报告（`diseases_round1` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:33:37Z`
- 自动体检汇总：**`27/27` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `acute_cholangitis:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=50.3/160.6/362.6 mg/L |
| table1 | `acute_cholangitis:temp_before_crp` | PASS | t50% temp=34.0h < crp=100.0h |
| table1 | `acute_cholangitis:wbc_before_crp` | PASS | t50% wbc=36.0h < crp=100.0h |
| table1 | `acute_cholangitis:ast_before_alt` | PASS | t50% ast=82.0h <= alt=142.0h |
| table1 | `acute_cholangitis:alt_before_alp` | PASS | t50% alt=142.0h < alp=186.0h |
| table1 | `bacterial_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=9.0/52.9/151.5 mg/L |
| table1 | `bacterial_pneumonia:temp_before_crp` | PASS | t50% temp=30.0h < crp=104.0h |
| table1 | `bacterial_pneumonia:wbc_before_crp` | PASS | t50% wbc=32.0h < crp=104.0h |
| table1 | `legionella_pneumonia:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=38.6/102.9/434.8 mg/L |
| table1 | `legionella_pneumonia:temp_before_crp` | PASS | t50% temp=40.0h < crp=124.0h |
| table1 | `legionella_pneumonia:wbc_before_crp` | PASS | t50% wbc=56.0h < crp=124.0h |
| table1 | `legionella_pneumonia:ast_before_alt` | PASS | t50% ast=112.0h <= alt=156.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=77.0, d5 abx=1.1 vs no_tx=215.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=66.5 vs no_tx=46.7; Lactate d3 vp=5.41 vs no_tx=5.41 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=3.5 vs no_tx=215.5; PCT toci=22.73 vs no_tx=22.73; z0 toci=1.533 vs 1.533 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.93 vs no_tx=5.33 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.307 vs 45yo=39.796 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=11.172 vs healthy=160.593; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.971 vs healthy=2.474 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.455, Lactate peak=7.0 vs healthy=5.243 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=5.68e-14 |
| table4 | `cure_return_to_zero:acute_cholangitis` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:bacterial_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:legionella_pneumonia` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 3 pairs checked, all_ok=True, max_state=3.395 |
| table2_pharmacology | `legionella_betalactam_failure_vs_atypical_cure` | PASS | d5 beta-lactam: z0=1.04, CRP=78.9, Na=127.4 vs atypical: z0=0.00, CRP=1.1, Na=139.6 |
| table2_pharmacology | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | PASS | d5 abx_only: z1=1.15, Bil=4.67, CRP=47.9 vs abx+ERCP: z1=0.01, Bil=0.74, CRP=1.1 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `acute_cholangitis`（急性胆管炎 / Acute cholangitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.084 | 37.776 | 39.017 | 39.49 | 39.771 | 39.793 | 39.795 | 39.796 | 34.0 |
| `white_blood_cell_count` | 7.0 | 7.308 | 9.947 | 15.904 | 18.415 | 19.73 | 19.885 | 19.902 | 19.903 | 36.0 |
| `serum_crp` | 1.0 | 1.008 | 1.385 | 8.547 | 33.691 | 114.809 | 150.596 | 159.82 | 160.593 | 100.0 |
| `serum_procalcitonin` | 0.045 | 0.046 | 0.078 | 0.414 | 1.687 | 7.466 | 11.87 | 13.746 | 14.028 | 118.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.025 | 16.247 | 18.906 | 24.198 | 28.295 | 28.791 | 28.857 | 28.859 | 64.0 |
| `systolic_blood_pressure` | 120.0 | 119.499 | 111.314 | 90.643 | 78.717 | 73.25 | 72.735 | 72.68 | 72.679 | 40.0 |
| `heart_rate` | 75.0 | 75.393 | 82.894 | 112.744 | 126.84 | 130.172 | 130.484 | 130.549 | 130.551 | 38.0 |
| `serum_lactate` | 1.25 | 1.256 | 1.391 | 3.171 | 4.423 | 5.14 | 5.232 | 5.243 | 5.243 | 50.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.902 | 1.034 | 1.493 | 2.195 | 2.415 | 2.469 | 2.474 | 82.0 |
| `serum_ast` | 20.0 | 21.072 | 33.379 | 99.38 | 228.088 | 469.231 | 534.178 | 536.178 | 524.442 | 82.0 |
| `serum_alt` | 19.799 | 20.051 | 23.675 | 43.221 | 82.811 | 221.254 | 369.402 | 506.466 | 564.488 | 142.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 81.175 | 92.573 | 113.005 | 167.533 | 229.838 | 322.47 | 426.061 | 186.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 21.16 | 27.149 | 39.16 | 78.342 | 132.065 | 220.864 | 321.426 | 200.0 |
| `serum_bilirubin_total` | 0.6 | 0.602 | 0.666 | 1.128 | 1.915 | 3.878 | 5.303 | 6.195 | 6.446 | 112.0 |
| `platelet_count` | 250.0 | 249.991 | 249.576 | 235.608 | 199.191 | 129.302 | 91.129 | 70.533 | 64.612 | 100.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

### `bacterial_pneumonia`（細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.161 | 37.902 | 38.785 | 39.018 | 39.165 | 39.221 | 39.261 | 39.288 | 30.0 |
| `white_blood_cell_count` | 7.0 | 7.56 | 10.268 | 14.245 | 15.557 | 16.117 | 16.314 | 16.484 | 16.62 | 32.0 |
| `serum_crp` | 1.0 | 1.008 | 1.269 | 4.133 | 11.976 | 34.043 | 44.95 | 50.289 | 52.909 | 104.0 |
| `serum_procalcitonin` | 0.045 | 0.046 | 0.07 | 0.251 | 0.569 | 1.14 | 1.421 | 1.583 | 1.673 | 94.0 |
| `oxygen_saturation` | 97.5 | 97.494 | 97.385 | 96.246 | 94.569 | 92.583 | 91.899 | 91.543 | 91.329 | 76.0 |
| `pao2_fio2_ratio` | 450.0 | 449.884 | 447.62 | 422.127 | 382.983 | 335.893 | 319.546 | 311.087 | 306.048 | 76.0 |
| `respiratory_rate` | 16.0 | 16.042 | 16.437 | 19.947 | 24.16 | 26.994 | 27.761 | 28.179 | 28.428 | 60.0 |
| `systolic_blood_pressure` | 120.0 | 119.823 | 117.349 | 107.318 | 103.365 | 100.64 | 99.642 | 98.897 | 98.32 | 44.0 |
| `heart_rate` | 75.0 | 75.468 | 80.897 | 99.623 | 106.36 | 109.745 | 111.078 | 112.119 | 112.839 | 40.0 |
| `serum_lactate` | 1.25 | 1.253 | 1.299 | 1.843 | 2.331 | 2.711 | 2.911 | 3.04 | 3.128 | 64.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 0.942 | 1.097 | 1.372 | 1.502 | 1.583 | 1.627 | 98.0 |
| `serum_ast` | 20.0 | 20.0 | 20.006 | 20.23 | 20.938 | 22.255 | 22.996 | 23.527 | 23.845 | 106.0 |
| `serum_alt` | 19.799 | 19.799 | 19.8 | 19.887 | 20.247 | 21.267 | 22.145 | 22.994 | 23.555 | 142.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.43 | 80.481 | 80.706 | 80.963 | 81.301 | 81.629 | 182.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.788 | 20.816 | 20.938 | 21.071 | 21.237 | 21.385 | 174.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.601 | 0.603 | 0.611 | 0.616 | 0.621 | 0.624 | 132.0 |
| `platelet_count` | 250.0 | 250.0 | 249.927 | 245.398 | 230.453 | 199.111 | 179.432 | 164.765 | 156.953 | 114.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 139.985 | 139.933 | 139.786 | 139.685 | 139.623 | 139.596 | 116.0 |

### `legionella_pneumonia`（レジオネラ肺炎 / Legionella pneumonia）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.096 | 37.692 | 38.809 | 39.267 | 39.697 | 39.856 | 39.935 | 39.945 | 40.0 |
| `white_blood_cell_count` | 7.0 | 7.084 | 7.559 | 9.104 | 10.33 | 11.43 | 11.787 | 11.973 | 12.035 | 56.0 |
| `serum_crp` | 1.0 | 1.003 | 1.125 | 3.048 | 11.563 | 49.706 | 78.875 | 96.966 | 102.893 | 124.0 |
| `serum_procalcitonin` | 0.045 | 0.045 | 0.048 | 0.068 | 0.104 | 0.184 | 0.236 | 0.268 | 0.279 | 106.0 |
| `oxygen_saturation` | 97.5 | 97.49 | 97.33 | 95.843 | 93.64 | 90.953 | 89.946 | 89.584 | 89.473 | 74.0 |
| `pao2_fio2_ratio` | 450.0 | 449.816 | 446.475 | 413.069 | 361.858 | 298.203 | 274.133 | 265.37 | 262.722 | 76.0 |
| `respiratory_rate` | 16.0 | 16.03 | 16.383 | 20.267 | 25.171 | 28.796 | 30.221 | 30.954 | 31.163 | 64.0 |
| `systolic_blood_pressure` | 120.0 | 119.828 | 118.16 | 110.34 | 104.637 | 99.156 | 97.11 | 96.405 | 96.201 | 58.0 |
| `heart_rate` | 75.0 | 75.346 | 79.314 | 97.67 | 108.186 | 116.003 | 119.51 | 121.302 | 121.724 | 50.0 |
| `serum_lactate` | 1.25 | 1.253 | 1.294 | 1.694 | 2.276 | 3.111 | 3.497 | 3.64 | 3.679 | 82.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 0.94 | 1.1 | 1.507 | 1.76 | 1.909 | 1.956 | 110.0 |
| `serum_ast` | 20.0 | 20.08 | 20.698 | 26.638 | 40.992 | 80.354 | 108.041 | 120.724 | 124.338 | 112.0 |
| `serum_alt` | 19.799 | 19.818 | 20.041 | 22.606 | 29.314 | 52.016 | 78.992 | 107.637 | 124.204 | 156.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.433 | 80.725 | 81.641 | 84.5 | 87.604 | 91.631 | 95.404 | 174.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.79 | 20.953 | 21.461 | 23.044 | 24.75 | 26.907 | 28.8 | 170.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.601 | 0.618 | 0.66 | 0.76 | 0.84 | 0.906 | 0.936 | 126.0 |
| `platelet_count` | 250.0 | 250.0 | 249.969 | 248.037 | 238.377 | 203.964 | 174.345 | 150.346 | 139.645 | 134.0 |
| `serum_sodium` | 140.0 | 139.999 | 139.754 | 137.6 | 134.592 | 129.872 | 127.403 | 126.101 | 125.749 | 88.0 |

## 表 2：治疗对照表（探针：`acute_cholangitis`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.987/39.993 | 166.474/215.53 | 21.3/21.415 | 14.154/22.725 | 46.686/46.499 | 5.41/5.438 | 1.533 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.314/37.008 | 3.75/1.147 | 8.069/7.057 | 0.622/0.056 | 73.36/84.799 | 3.121/1.284 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.987/39.993 | 166.474/215.53 | 21.3/21.415 | 14.154/22.725 | 47.53/46.499 | 5.274/5.432 | 1.533 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.987/39.993 | 166.474/215.53 | 21.3/21.415 | 14.154/22.725 | 66.486/66.299 | 5.41/5.438 | 1.533 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.22/38.233 | 5.698/3.536 | 21.3/21.415 | 14.154/22.725 | 48.932/48.748 | 5.314/5.332 | 1.533 |

## 表 3：宿主压力表（探针：`acute_cholangitis`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.796 | 160.593 | 7.0/19.903 | 0.9/2.474 | 0.6/6.446 | 4.25 | 250.0 | 5.243 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.307 | 187.437 | 7.0/20.6 | 1.05/2.968 | 0.6/6.806 | 4.0 | 250.0 | 5.621 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 39.027 | 11.172 | 7.0/21.464 | 0.952/2.774 | 1.736/21.714 | 2.973 | 114.0 | 5.54 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.782 | 177.554 | 7.0/20.356 | 2.367/5.971 | 0.6/6.677 | 4.138 | 250.0 | 5.477 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.362 | 243.046 | 1.33/1.455 | 0.93/2.978 | 0.6/6.692 | 4.2 | 250.0 | 7.0 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'acute_cholangitis': 0.0, 'bacterial_pneumonia': 0.0, 'legionella_pneumonia': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `acute_cholangitis + bacterial_pneumonia` | True | 3.021 | 0.0158 | False | PASS |
| `acute_cholangitis + legionella_pneumonia` | True | 3.395 | 0.0119 | False | PASS |
| `bacterial_pneumonia + legionella_pneumonia` | True | 3.328 | 0.0213 | False | PASS |
