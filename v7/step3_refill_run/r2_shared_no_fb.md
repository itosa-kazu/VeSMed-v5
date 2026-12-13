# VeSMed V7 四张体检表报告（`r2_shared_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T10:52:03Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.2/149.2/425.0 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=36.0h, d1=46.01, d2=99.775, d14=149.172 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=36.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=36.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=77.2/140.1/407.7 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=40.0h, d1=37.509, d2=86.549, d14=140.111 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=22.0h < crp=40.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=40.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=60.0h <= alt=92.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=92.0h < alp=130.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=157.6, d5 abx=2.2 vs no_tx=202.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.6 vs no_tx=56.8; Lactate d3 vp=4.57 vs no_tx=4.57 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=8.4 vs no_tx=202.5; PCT toci=17.94 vs no_tx=17.94; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.26 vs no_tx=4.56 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.372 vs 45yo=39.356 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=49.701 vs healthy=149.172; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.144 vs healthy=1.982 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.328, Lactate peak=5.951 vs healthy=3.479 |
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
| `serum_procalcitonin` | 0.045 | 0.282 | 1.418 | 4.362 | 6.445 | 8.2 | 8.655 | 8.789 | 8.806 | 50.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.042 | 21.501 | 28.478 | 31.566 | 32.444 | 32.475 | 32.476 | 32.476 | 34.0 |
| `systolic_blood_pressure` | 120.0 | 107.547 | 95.786 | 89.563 | 88.618 | 88.43 | 88.424 | 88.424 | 88.424 | 16.0 |
| `heart_rate` | 75.0 | 90.789 | 114.256 | 128.406 | 130.512 | 130.927 | 130.94 | 130.941 | 130.941 | 18.0 |
| `serum_lactate` | 1.25 | 1.253 | 2.037 | 3.206 | 3.433 | 3.477 | 3.479 | 3.479 | 3.479 | 30.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.937 | 1.275 | 1.619 | 1.911 | 1.97 | 1.981 | 1.982 | 60.0 |
| `serum_ast` | 20.0 | 20.0 | 20.035 | 26.217 | 36.826 | 45.86 | 47.426 | 47.681 | 47.695 | 66.0 |
| `serum_alt` | 19.799 | 19.799 | 19.804 | 22.129 | 28.126 | 37.599 | 42.48 | 45.58 | 46.819 | 96.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.504 | 81.148 | 82.582 | 83.707 | 84.906 | 85.895 | 144.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.83 | 21.195 | 21.982 | 22.561 | 23.128 | 23.544 | 134.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.612 | 0.651 | 0.705 | 0.728 | 0.739 | 0.742 | 86.0 |
| `platelet_count` | 250.0 | 249.766 | 242.855 | 213.539 | 180.591 | 141.035 | 124.696 | 116.603 | 114.329 | 72.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.99 | 139.458 | 138.697 | 137.995 | 137.813 | 137.76 | 137.753 | 66.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.17 | 37.723 | 38.1 | 38.187 | 38.21 | 38.211 | 38.211 | 38.211 | 22.0 |
| `white_blood_cell_count` | 7.0 | 10.477 | 13.376 | 16.107 | 16.873 | 17.101 | 17.111 | 17.112 | 17.112 | 18.0 |
| `serum_crp` | 1.0 | 7.777 | 37.509 | 86.549 | 115.332 | 135.491 | 139.298 | 140.054 | 140.111 | 40.0 |
| `serum_procalcitonin` | 0.045 | 0.163 | 0.923 | 3.83 | 6.666 | 9.455 | 10.225 | 10.453 | 10.483 | 60.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.244 | 17.639 | 20.033 | 21.174 | 21.243 | 21.246 | 21.246 | 58.0 |
| `systolic_blood_pressure` | 120.0 | 115.372 | 105.358 | 96.059 | 93.855 | 93.271 | 93.245 | 93.244 | 93.244 | 24.0 |
| `heart_rate` | 75.0 | 75.574 | 90.231 | 104.978 | 108.715 | 109.702 | 109.745 | 109.747 | 109.747 | 28.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.254 | 2.075 | 2.455 | 2.565 | 2.569 | 2.57 | 2.57 | 44.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.943 | 1.13 | 1.346 | 1.394 | 1.404 | 1.405 | 76.0 |
| `serum_ast` | 20.0 | 41.237 | 106.441 | 302.601 | 516.338 | 731.618 | 775.392 | 782.93 | 783.357 | 60.0 |
| `serum_alt` | 19.799 | 25.471 | 50.86 | 149.941 | 289.252 | 524.037 | 651.122 | 732.489 | 765.056 | 92.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.378 | 126.173 | 179.671 | 280.172 | 358.31 | 441.479 | 510.007 | 130.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.727 | 53.95 | 91.02 | 157.235 | 205.35 | 252.427 | 286.898 | 118.0 |
| `serum_bilirubin_total` | 0.6 | 0.655 | 1.069 | 2.541 | 4.108 | 6.149 | 7.021 | 7.454 | 7.576 | 72.0 |
| `platelet_count` | 250.0 | 249.906 | 245.809 | 226.863 | 204.341 | 171.07 | 156.106 | 148.597 | 146.485 | 80.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 16.93/17.937 | 56.756/56.751 | 4.575/4.578 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.051/37.001 | 6.031/2.193 | 7.393/7.011 | 0.463/0.158 | 84.384/84.986 | 1.26/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 16.93/17.937 | 57.949/56.752 | 3.844/4.575 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.719/39.719 | 197.866/202.505 | 19.988/19.993 | 16.93/17.937 | 74.576/74.571 | 4.575/4.578 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.813/37.812 | 37.663/8.379 | 19.988/19.993 | 16.93/17.937 | 59.423/59.424 | 3.899/3.886 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.356 | 149.172 | 7.0/17.915 | 0.9/1.982 | 0.6/0.742 | 4.25 | 250.0 | 3.479 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.372 | 149.172 | 7.0/17.915 | 1.05/2.559 | 0.6/0.758 | 4.0 | 250.0 | 3.809 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.795 | 49.701 | 5.98/16.895 | 0.952/2.432 | 1.736/2.201 | 2.973 | 114.0 | 3.872 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.683 | 149.172 | 7.0/17.915 | 2.367/5.144 | 0.6/0.749 | 4.138 | 250.0 | 3.627 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.874 | 169.069 | 1.33/2.328 | 0.93/2.892 | 0.6/0.854 | 4.2 | 250.0 | 5.951 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.003 | 0.0 | False | PASS |
