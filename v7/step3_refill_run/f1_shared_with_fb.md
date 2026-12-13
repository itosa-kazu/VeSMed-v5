# VeSMed V7 四张体检表报告（`f1_shared_with_fb` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T10:17:42Z`
- 自动体检汇总：**`23/23` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.2/182.4/543.5 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=44.0h, d1=46.01, d2=101.94, d14=182.4 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=44.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=44.0h |
| table1 | `probe_sepsis_pulm:ast_before_alt` | PASS | t50% ast=78.0h <= alt=110.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=77.2/156.1/521.3 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=44.0h, d1=37.509, d2=86.549, d14=156.06 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=22.0h < crp=44.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=44.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=68.0h <= alt=98.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=98.0h < alp=130.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=194.2, d5 abx=2.5 vs no_tx=258.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=66.0 vs no_tx=48.2; Lactate d3 vp=7.95 vs no_tx=7.95 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=10.2 vs no_tx=258.5; PCT toci=5.25 vs no_tx=5.25; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=6.28 vs no_tx=7.88 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.448 vs 45yo=39.47 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=60.216 vs healthy=182.4; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=6.831 vs healthy=2.735 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.328, Lactate peak=9.772 vs healthy=6.124 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.219 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.118 | 38.933 | 39.313 | 39.419 | 39.465 | 39.469 | 39.47 | 39.47 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.299 | 14.667 | 17.233 | 17.781 | 17.91 | 17.914 | 17.915 | 17.915 | 16.0 |
| `serum_crp` | 1.0 | 10.955 | 46.01 | 101.94 | 139.921 | 172.997 | 180.594 | 182.265 | 182.4 | 44.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.684 | 1.746 | 2.439 | 3.008 | 3.154 | 3.197 | 3.203 | 46.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.042 | 21.623 | 29.742 | 33.899 | 36.12 | 36.36 | 36.383 | 36.384 | 38.0 |
| `systolic_blood_pressure` | 120.0 | 106.314 | 93.321 | 84.08 | 81.014 | 79.77 | 79.662 | 79.652 | 79.652 | 18.0 |
| `heart_rate` | 75.0 | 91.017 | 115.819 | 132.831 | 139.648 | 141.72 | 141.886 | 141.901 | 141.901 | 20.0 |
| `serum_lactate` | 1.25 | 1.337 | 2.525 | 4.466 | 5.556 | 6.071 | 6.12 | 6.124 | 6.124 | 38.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.946 | 1.348 | 1.852 | 2.513 | 2.692 | 2.732 | 2.735 | 72.0 |
| `serum_ast` | 20.0 | 20.0 | 20.212 | 34.47 | 58.65 | 93.69 | 103.887 | 106.089 | 106.236 | 78.0 |
| `serum_alt` | 19.799 | 19.799 | 19.833 | 25.387 | 38.393 | 67.698 | 86.251 | 98.599 | 103.576 | 110.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.678 | 81.721 | 84.365 | 86.667 | 89.162 | 91.225 | 150.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.929 | 21.528 | 23.022 | 24.259 | 25.496 | 26.404 | 142.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.629 | 0.693 | 0.806 | 0.864 | 0.894 | 0.902 | 94.0 |
| `platelet_count` | 250.0 | 249.766 | 242.538 | 209.55 | 172.529 | 122.932 | 100.405 | 88.914 | 85.664 | 76.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.99 | 139.458 | 138.697 | 137.995 | 137.813 | 137.76 | 137.753 | 66.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.17 | 37.723 | 38.1 | 38.219 | 38.293 | 38.299 | 38.299 | 38.299 | 22.0 |
| `white_blood_cell_count` | 7.0 | 10.477 | 13.376 | 16.107 | 16.873 | 17.101 | 17.111 | 17.112 | 17.112 | 18.0 |
| `serum_crp` | 1.0 | 7.777 | 37.509 | 86.549 | 118.034 | 147.602 | 154.481 | 155.946 | 156.06 | 44.0 |
| `serum_procalcitonin` | 0.045 | 0.122 | 0.5 | 1.573 | 2.475 | 3.314 | 3.542 | 3.609 | 3.618 | 54.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.244 | 18.947 | 21.854 | 23.851 | 24.068 | 24.083 | 24.083 | 56.0 |
| `systolic_blood_pressure` | 120.0 | 114.057 | 103.099 | 91.656 | 87.285 | 85.483 | 85.364 | 85.357 | 85.357 | 26.0 |
| `heart_rate` | 75.0 | 75.705 | 91.654 | 108.063 | 114.063 | 116.948 | 117.154 | 117.166 | 117.166 | 30.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.508 | 2.774 | 3.368 | 3.772 | 3.809 | 3.811 | 3.811 | 44.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 1.008 | 1.264 | 1.597 | 1.689 | 1.709 | 1.71 | 78.0 |
| `serum_ast` | 20.0 | 49.553 | 159.05 | 712.193 | 1558.071 | 2519.299 | 2712.896 | 2746.707 | 2748.649 | 68.0 |
| `serum_alt` | 19.799 | 27.331 | 67.776 | 316.624 | 799.203 | 1722.154 | 2226.489 | 2550.022 | 2679.555 | 98.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.421 | 127.541 | 184.765 | 294.279 | 379.605 | 470.43 | 545.265 | 130.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.77 | 54.997 | 94.844 | 167.565 | 220.548 | 272.395 | 310.357 | 120.0 |
| `serum_bilirubin_total` | 0.6 | 0.655 | 1.082 | 2.723 | 4.629 | 7.225 | 8.337 | 8.891 | 9.047 | 76.0 |
| `platelet_count` | 250.0 | 249.906 | 245.809 | 224.366 | 196.665 | 152.773 | 132.355 | 121.976 | 119.049 | 84.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.858/39.858 | 250.391/258.504 | 19.988/19.993 | 4.991/5.25 | 48.154/48.138 | 7.946/7.957 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.061/37.001 | 7.39/2.468 | 7.393/7.011 | 0.258/0.103 | 84.246/84.984 | 1.318/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.851/39.858 | 248.107/258.101 | 19.988/19.993 | 4.991/5.25 | 50.011/48.16 | 6.945/7.937 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.858/39.858 | 250.391/258.504 | 19.988/19.993 | 4.991/5.25 | 65.974/65.958 | 7.946/7.957 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.952/37.951 | 45.481/10.242 | 19.988/19.993 | 4.991/5.25 | 51.813/51.87 | 7.082/7.013 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.47 | 182.4 | 7.0/17.915 | 0.9/2.735 | 0.6/0.902 | 4.25 | 250.0 | 6.124 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.448 | 190.301 | 7.0/17.915 | 1.05/3.595 | 0.6/0.947 | 4.0 | 250.0 | 6.903 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.898 | 60.216 | 5.98/16.895 | 0.952/3.445 | 1.736/2.753 | 2.973 | 114.0 | 6.983 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.772 | 187.256 | 7.0/17.915 | 2.367/6.831 | 0.6/0.93 | 4.138 | 250.0 | 6.607 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.979 | 216.203 | 1.33/2.328 | 0.93/4.044 | 0.6/1.131 | 4.2 | 250.0 | 9.772 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.219 | 0.0 | False | PASS |
