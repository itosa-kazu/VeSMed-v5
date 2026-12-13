# VeSMed V7 四张体检表报告（`f4_shared_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T10:34:11Z`
- 自动体检汇总：**`23/23` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.2/149.2/425.0 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=36.0h, d1=46.01, d2=99.775, d14=149.172 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=36.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=36.0h |
| table1 | `probe_sepsis_pulm:ast_before_alt` | PASS | t50% ast=64.0h <= alt=96.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=77.2/140.1/407.7 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=40.0h, d1=37.509, d2=86.549, d14=140.111 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=22.0h < crp=40.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=40.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=66.0h <= alt=98.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=98.0h < alp=130.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=157.6, d5 abx=2.2 vs no_tx=202.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=71.8 vs no_tx=54.0; Lactate d3 vp=5.90 vs no_tx=5.90 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=8.4 vs no_tx=202.5; PCT toci=5.25 vs no_tx=5.25; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.39 vs no_tx=5.89 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.372 vs 45yo=39.356 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=49.701 vs healthy=149.172; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.849 vs healthy=2.317 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.328, Lactate peak=7.537 vs healthy=4.707 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.003 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.118 | 38.933 | 39.295 | 39.346 | 39.356 | 39.356 | 39.356 | 39.356 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.299 | 14.667 | 17.233 | 17.781 | 17.91 | 17.914 | 17.915 | 17.915 | 16.0 |
| `serum_crp` | 1.0 | 10.955 | 46.01 | 99.775 | 127.445 | 145.279 | 148.493 | 149.124 | 149.172 | 36.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.684 | 1.746 | 2.439 | 3.008 | 3.154 | 3.197 | 3.203 | 46.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.042 | 21.623 | 29.708 | 33.174 | 34.135 | 34.169 | 34.17 | 34.17 | 34.0 |
| `systolic_blood_pressure` | 120.0 | 106.314 | 93.321 | 86.472 | 85.43 | 85.223 | 85.216 | 85.216 | 85.216 | 16.0 |
| `heart_rate` | 75.0 | 91.017 | 115.819 | 130.916 | 133.159 | 133.601 | 133.614 | 133.615 | 133.615 | 18.0 |
| `serum_lactate` | 1.25 | 1.337 | 2.525 | 4.192 | 4.62 | 4.704 | 4.707 | 4.707 | 4.707 | 30.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.946 | 1.347 | 1.791 | 2.218 | 2.301 | 2.316 | 2.317 | 62.0 |
| `serum_ast` | 20.0 | 20.0 | 20.212 | 34.254 | 53.532 | 70.616 | 73.655 | 74.151 | 74.179 | 64.0 |
| `serum_alt` | 19.799 | 19.799 | 19.833 | 25.337 | 36.474 | 54.646 | 64.164 | 70.229 | 72.656 | 96.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.678 | 81.683 | 83.84 | 85.549 | 87.371 | 88.876 | 142.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.929 | 21.505 | 22.705 | 23.597 | 24.472 | 25.113 | 132.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.629 | 0.688 | 0.77 | 0.804 | 0.822 | 0.827 | 84.0 |
| `platelet_count` | 250.0 | 249.766 | 242.538 | 209.596 | 174.023 | 131.619 | 114.092 | 105.409 | 102.97 | 72.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.99 | 139.458 | 138.697 | 137.995 | 137.813 | 137.76 | 137.753 | 66.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.17 | 37.723 | 38.1 | 38.187 | 38.21 | 38.211 | 38.211 | 38.211 | 22.0 |
| `white_blood_cell_count` | 7.0 | 10.477 | 13.376 | 16.107 | 16.873 | 17.101 | 17.111 | 17.112 | 17.112 | 18.0 |
| `serum_crp` | 1.0 | 7.777 | 37.509 | 86.549 | 115.332 | 135.491 | 139.298 | 140.054 | 140.111 | 40.0 |
| `serum_procalcitonin` | 0.045 | 0.122 | 0.5 | 1.573 | 2.475 | 3.314 | 3.542 | 3.609 | 3.618 | 54.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.244 | 18.945 | 21.598 | 22.835 | 22.909 | 22.912 | 22.913 | 52.0 |
| `systolic_blood_pressure` | 120.0 | 114.057 | 103.099 | 93.199 | 90.824 | 90.194 | 90.167 | 90.166 | 90.166 | 22.0 |
| `heart_rate` | 75.0 | 75.705 | 91.654 | 107.333 | 111.221 | 112.266 | 112.311 | 112.313 | 112.313 | 26.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.508 | 2.724 | 3.133 | 3.251 | 3.256 | 3.256 | 3.256 | 38.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 1.008 | 1.25 | 1.512 | 1.57 | 1.582 | 1.582 | 72.0 |
| `serum_ast` | 20.0 | 49.553 | 159.05 | 711.571 | 1514.734 | 2405.092 | 2586.242 | 2616.213 | 2617.884 | 66.0 |
| `serum_alt` | 19.799 | 27.331 | 67.776 | 316.528 | 783.45 | 1650.468 | 2126.894 | 2430.968 | 2552.623 | 98.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.421 | 127.541 | 184.713 | 293.616 | 378.49 | 468.81 | 543.226 | 130.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.77 | 54.997 | 94.804 | 167.071 | 219.741 | 271.262 | 308.985 | 120.0 |
| `serum_bilirubin_total` | 0.6 | 0.655 | 1.082 | 2.723 | 4.617 | 7.164 | 8.259 | 8.802 | 8.955 | 76.0 |
| `platelet_count` | 250.0 | 249.906 | 245.809 | 224.368 | 197.285 | 158.028 | 140.535 | 131.769 | 129.304 | 80.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 4.991/5.25 | 53.985/53.979 | 5.904/5.907 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.051/37.001 | 6.031/2.193 | 7.393/7.011 | 0.258/0.103 | 84.315/84.984 | 1.282/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 4.991/5.25 | 55.177/53.98 | 5.168/5.904 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 4.991/5.25 | 71.805/71.799 | 5.904/5.907 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.813/37.812 | 37.663/8.379 | 19.988/19.993 | 4.991/5.25 | 57.244/57.245 | 5.108/5.092 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.356 | 149.172 | 7.0/17.915 | 0.9/2.317 | 0.6/0.827 | 4.25 | 250.0 | 4.707 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.372 | 149.172 | 7.0/17.915 | 1.05/2.993 | 0.6/0.85 | 4.0 | 250.0 | 5.16 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.795 | 49.701 | 5.98/16.895 | 0.952/2.853 | 1.736/2.47 | 2.973 | 114.0 | 5.222 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.683 | 149.172 | 7.0/17.915 | 2.367/5.849 | 0.6/0.838 | 4.138 | 250.0 | 4.92 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.874 | 169.069 | 1.33/2.328 | 0.93/3.351 | 0.6/0.985 | 4.2 | 250.0 | 7.537 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.003 | 0.0 | False | PASS |
