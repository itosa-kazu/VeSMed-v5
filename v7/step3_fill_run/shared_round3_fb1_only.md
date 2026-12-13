# VeSMed V7 四张体检表报告（`shared_round3_fb1_only` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:21:02Z`
- 自动体检汇总：**`20/20` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=20.6/107.6/435.8 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=20.0h < crp=90.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=90.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=35.3/142.6/454.8 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=46.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=80.0h <= alt=144.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=144.0h < alp=180.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=46.1, d5 abx=1.2 vs no_tx=161.3 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=75.3 vs no_tx=55.5; Lactate d3 vp=4.78 vs no_tx=4.78 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=2.5 vs no_tx=161.3; PCT toci=4.76 vs no_tx=4.76; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.08 vs no_tx=4.63 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.18 vs 45yo=39.565 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.935 vs healthy=107.605; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.285 vs healthy=2.245 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.487, Lactate peak=6.19 vs healthy=4.389 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=5.68e-14 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.274 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.706 | 38.532 | 39.055 | 39.277 | 39.485 | 39.544 | 39.562 | 39.565 | 20.0 |
| `white_blood_cell_count` | 7.0 | 9.396 | 12.348 | 15.421 | 16.56 | 17.343 | 17.535 | 17.594 | 17.602 | 24.0 |
| `serum_crp` | 1.0 | 1.256 | 3.131 | 15.633 | 37.822 | 78.906 | 98.546 | 106.327 | 107.605 | 90.0 |
| `serum_procalcitonin` | 0.045 | 0.063 | 0.143 | 0.493 | 1.066 | 2.251 | 2.902 | 3.198 | 3.255 | 94.0 |
| `oxygen_saturation` | 97.5 | 97.164 | 95.342 | 92.973 | 91.938 | 91.122 | 90.907 | 90.841 | 90.832 | 34.0 |
| `pao2_fio2_ratio` | 450.0 | 443.359 | 403.351 | 346.141 | 321.107 | 301.437 | 296.241 | 294.639 | 294.406 | 36.0 |
| `respiratory_rate` | 16.0 | 16.318 | 19.25 | 26.098 | 28.461 | 30.376 | 30.949 | 31.132 | 31.159 | 38.0 |
| `systolic_blood_pressure` | 120.0 | 111.481 | 100.279 | 93.187 | 89.538 | 86.212 | 85.281 | 84.99 | 84.947 | 22.0 |
| `heart_rate` | 75.0 | 81.357 | 101.605 | 113.97 | 119.397 | 124.542 | 126.0 | 126.456 | 126.523 | 24.0 |
| `serum_lactate` | 1.25 | 1.354 | 2.165 | 3.46 | 3.905 | 4.253 | 4.353 | 4.385 | 4.389 | 34.0 |
| `serum_creatinine` | 0.9 | 0.901 | 0.924 | 1.242 | 1.631 | 2.049 | 2.186 | 2.236 | 2.245 | 70.0 |
| `serum_ast` | 20.0 | 20.003 | 20.103 | 21.609 | 24.471 | 29.878 | 32.554 | 33.635 | 33.814 | 92.0 |
| `serum_alt` | 19.799 | 19.799 | 19.829 | 20.475 | 22.06 | 26.251 | 29.668 | 32.385 | 33.593 | 126.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.487 | 80.748 | 81.601 | 82.466 | 83.452 | 84.278 | 162.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.82 | 20.964 | 21.425 | 21.875 | 22.357 | 22.72 | 154.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.604 | 0.616 | 0.643 | 0.661 | 0.672 | 0.676 | 112.0 |
| `platelet_count` | 250.0 | 249.807 | 246.596 | 220.764 | 187.145 | 137.87 | 111.903 | 96.434 | 91.477 | 86.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.914 | 139.804 | 139.65 | 139.584 | 139.556 | 139.551 | 80.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.037 | 37.347 | 37.92 | 38.288 | 38.663 | 38.735 | 38.753 | 38.755 | 46.0 |
| `white_blood_cell_count` | 7.0 | 8.746 | 11.443 | 14.992 | 16.457 | 17.434 | 17.675 | 17.75 | 17.761 | 30.0 |
| `serum_crp` | 1.0 | 1.217 | 2.837 | 15.122 | 39.565 | 95.976 | 127.849 | 140.774 | 142.555 | 100.0 |
| `serum_procalcitonin` | 0.045 | 0.06 | 0.135 | 0.541 | 1.406 | 3.784 | 5.409 | 6.237 | 6.406 | 110.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.009 | 16.138 | 17.4 | 20.167 | 23.789 | 24.76 | 25.014 | 25.043 | 76.0 |
| `systolic_blood_pressure` | 120.0 | 118.101 | 106.504 | 93.084 | 87.143 | 82.112 | 81.067 | 80.767 | 80.73 | 32.0 |
| `heart_rate` | 75.0 | 75.224 | 82.808 | 104.033 | 112.057 | 118.795 | 120.329 | 120.762 | 120.811 | 40.0 |
| `serum_lactate` | 1.25 | 1.255 | 1.487 | 2.856 | 3.71 | 4.24 | 4.35 | 4.381 | 4.385 | 48.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.975 | 1.247 | 1.76 | 1.966 | 2.029 | 2.038 | 90.0 |
| `serum_ast` | 20.0 | 28.652 | 51.134 | 125.968 | 229.804 | 412.774 | 479.837 | 499.315 | 501.836 | 80.0 |
| `serum_alt` | 19.799 | 22.108 | 29.04 | 52.639 | 92.029 | 214.213 | 343.44 | 470.047 | 534.679 | 144.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 83.386 | 98.313 | 118.172 | 166.617 | 220.416 | 299.066 | 385.481 | 180.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 22.283 | 30.366 | 42.436 | 77.256 | 122.255 | 194.028 | 273.184 | 194.0 |
| `serum_bilirubin_total` | 0.6 | 0.628 | 0.782 | 1.325 | 2.039 | 3.568 | 4.656 | 5.385 | 5.627 | 106.0 |
| `platelet_count` | 250.0 | 249.847 | 247.844 | 228.43 | 196.925 | 142.926 | 112.882 | 94.977 | 89.357 | 94.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.9/39.946 | 125.288/161.259 | 18.793/19.023 | 3.553/4.759 | 55.525/54.767 | 4.78/4.895 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.315/37.036 | 2.499/1.181 | 8.056/7.151 | 0.167/0.056 | 80.652/84.581 | 1.764/1.304 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.857/39.945 | 118.05/157.007 | 18.793/19.023 | 3.553/4.759 | 57.061/54.799 | 4.445/4.883 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.9/39.946 | 125.288/161.259 | 18.793/19.023 | 3.553/4.759 | 75.325/74.567 | 4.78/4.895 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.023/38.077 | 4.216/2.535 | 18.793/19.023 | 3.553/4.759 | 58.224/57.558 | 4.486/4.569 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.565 | 107.605 | 7.0/17.602 | 0.9/2.245 | 0.6/0.676 | 4.25 | 250.0 | 4.389 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.18 | 111.989 | 7.0/17.602 | 1.05/2.624 | 0.6/0.691 | 4.0 | 250.0 | 4.613 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.762 | 9.935 | 7.0/17.602 | 0.952/2.407 | 1.736/1.971 | 2.973 | 114.0 | 4.471 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.606 | 109.64 | 7.0/17.602 | 2.367/5.285 | 0.6/0.683 | 4.138 | 250.0 | 4.494 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.151 | 138.634 | 1.33/1.487 | 0.93/2.855 | 0.6/0.817 | 4.2 | 250.0 | 6.19 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0001, 'probe_hepatobiliary': 0.0001}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.274 | 0.0008 | False | PASS |
