# VeSMed V7 四张体检表报告（`shared_round5_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T06:00:46Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=81.8/179.0/562.8 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=38.0h, d1=50.306, d2=115.77, d14=178.992 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=38.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=38.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=91.5/215.5/562.8 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=46.0h, d1=44.647, d2=117.346, d14=215.531 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=22.0h < crp=46.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=46.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=52.0h <= alt=84.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=84.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=199.3, d5 abx=2.4 vs no_tx=263.4 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=78.3 vs no_tx=58.5; Lactate d3 vp=4.53 vs no_tx=4.53 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=10.5 vs no_tx=263.4; PCT toci=5.25 vs no_tx=5.25; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.99 vs no_tx=4.52 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.131 vs 45yo=39.449 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=10.267 vs healthy=178.992; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.044 vs healthy=2.155 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.432, Lactate peak=5.607 vs healthy=4.12 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.061 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.177 | 39.008 | 39.385 | 39.438 | 39.448 | 39.449 | 39.449 | 39.449 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.456 | 14.744 | 17.002 | 17.448 | 17.548 | 17.551 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 11.108 | 50.306 | 115.77 | 150.918 | 173.935 | 178.11 | 178.93 | 178.992 | 38.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.684 | 1.746 | 2.439 | 3.008 | 3.154 | 3.197 | 3.203 | 46.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.15 | 22.05 | 28.19 | 29.962 | 30.434 | 30.45 | 30.451 | 30.451 | 28.0 |
| `systolic_blood_pressure` | 120.0 | 106.253 | 94.392 | 89.469 | 88.731 | 88.584 | 88.579 | 88.579 | 88.579 | 14.0 |
| `heart_rate` | 75.0 | 89.494 | 110.529 | 120.782 | 122.286 | 122.582 | 122.592 | 122.592 | 122.592 | 18.0 |
| `serum_lactate` | 1.25 | 1.623 | 2.837 | 3.933 | 4.09 | 4.119 | 4.12 | 4.12 | 4.12 | 24.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.964 | 1.409 | 1.809 | 2.095 | 2.145 | 2.154 | 2.155 | 54.0 |
| `serum_ast` | 20.0 | 20.002 | 20.208 | 26.694 | 34.236 | 40.07 | 41.048 | 41.205 | 41.214 | 60.0 |
| `serum_alt` | 19.799 | 19.799 | 19.845 | 22.617 | 27.451 | 34.54 | 38.149 | 40.442 | 41.358 | 90.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.604 | 81.314 | 82.747 | 83.862 | 85.05 | 86.03 | 140.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.886 | 21.288 | 22.071 | 22.641 | 23.2 | 23.609 | 130.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.615 | 0.644 | 0.682 | 0.697 | 0.705 | 0.707 | 82.0 |
| `platelet_count` | 250.0 | 249.766 | 241.936 | 207.487 | 171.897 | 129.843 | 112.507 | 103.92 | 101.508 | 70.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.821 | 139.548 | 139.29 | 139.224 | 139.206 | 139.203 | 68.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.236 | 37.899 | 38.412 | 38.544 | 38.583 | 38.585 | 38.585 | 38.585 | 22.0 |
| `white_blood_cell_count` | 7.0 | 10.682 | 13.908 | 16.697 | 17.455 | 17.695 | 17.708 | 17.709 | 17.709 | 18.0 |
| `serum_crp` | 1.0 | 9.26 | 44.647 | 117.346 | 167.443 | 206.086 | 213.839 | 215.411 | 215.531 | 46.0 |
| `serum_procalcitonin` | 0.045 | 0.145 | 0.632 | 2.324 | 3.97 | 5.643 | 6.118 | 6.26 | 6.279 | 60.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.015 | 16.458 | 19.993 | 22.452 | 23.675 | 23.763 | 23.768 | 23.768 | 48.0 |
| `systolic_blood_pressure` | 120.0 | 112.751 | 99.363 | 89.947 | 87.542 | 86.805 | 86.765 | 86.763 | 86.763 | 20.0 |
| `heart_rate` | 75.0 | 75.825 | 93.396 | 109.852 | 113.446 | 114.564 | 114.625 | 114.628 | 114.628 | 26.0 |
| `serum_lactate` | 1.25 | 1.26 | 2.009 | 3.439 | 3.826 | 3.936 | 3.942 | 3.943 | 3.943 | 32.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.901 | 1.092 | 1.414 | 1.768 | 1.849 | 1.865 | 1.866 | 70.0 |
| `serum_ast` | 20.0 | 41.566 | 91.896 | 231.201 | 360.023 | 465.004 | 483.199 | 486.212 | 486.382 | 52.0 |
| `serum_alt` | 19.799 | 25.802 | 48.166 | 128.451 | 230.616 | 383.7 | 462.505 | 512.716 | 532.809 | 84.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.496 | 124.234 | 171.571 | 258.916 | 326.557 | 398.553 | 457.881 | 128.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.835 | 56.503 | 99.821 | 179.785 | 238.188 | 295.356 | 337.214 | 120.0 |
| `serum_bilirubin_total` | 0.6 | 0.65 | 1.029 | 2.171 | 3.279 | 4.649 | 5.222 | 5.507 | 5.587 | 68.0 |
| `platelet_count` | 250.0 | 249.815 | 243.728 | 216.006 | 181.89 | 137.07 | 117.6 | 107.854 | 105.112 | 76.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.818/39.818 | 256.784/263.37 | 19.039/19.043 | 4.991/5.25 | 58.491/58.487 | 4.529/4.53 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.058/37.001 | 6.706/2.362 | 7.397/7.012 | 0.258/0.103 | 84.331/84.984 | 1.43/1.254 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.818/39.818 | 256.784/263.37 | 19.039/19.043 | 4.991/5.25 | 59.334/58.487 | 4.271/4.529 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.818/39.818 | 256.784/263.37 | 19.039/19.043 | 4.991/5.25 | 78.291/78.287 | 4.529/4.53 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.954/37.953 | 48.179/10.533 | 19.039/19.043 | 4.991/5.25 | 60.83/60.831 | 4.256/4.25 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.449 | 178.992 | 7.0/17.551 | 0.9/2.155 | 0.6/0.707 | 4.25 | 250.0 | 4.12 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.131 | 178.992 | 7.0/17.551 | 1.05/2.499 | 0.6/0.718 | 4.0 | 250.0 | 4.286 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.685 | 10.267 | 7.0/17.551 | 0.952/2.302 | 1.736/2.059 | 2.973 | 114.0 | 4.18 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.536 | 178.992 | 7.0/17.551 | 2.367/5.044 | 0.6/0.713 | 4.138 | 250.0 | 4.198 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.027 | 209.602 | 1.33/1.432 | 0.93/2.663 | 0.6/0.801 | 4.2 | 250.0 | 5.607 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.061 | 0.0 | False | PASS |
