# VeSMed V7 四张体检表报告（`shared_round4_no_fb` | `enable_feedback=False`）

- 生成时间 (UTC)：`2026-12-13T05:47:00Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=27.7/85.6/320.5 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=42.0h, d1=20.726, d2=51.952, d14=85.609 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=42.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=42.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=37.9/103.1/334.3 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=48.0h, d1=17.64, d2=52.169, d14=103.084 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=24.0h < crp=48.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=48.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=54.0h <= alt=86.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=86.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=93.4, d5 abx=1.9 vs no_tx=125.7 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=78.3 vs no_tx=58.5; Lactate d3 vp=4.53 vs no_tx=4.53 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=5.5 vs no_tx=125.7; PCT toci=5.23 vs no_tx=5.23; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.98 vs no_tx=4.51 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.131 vs 45yo=39.449 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.557 vs healthy=85.609; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.044 vs healthy=2.155 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.437, Lactate peak=5.607 vs healthy=4.12 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.061 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.133 | 38.952 | 39.351 | 39.424 | 39.447 | 39.449 | 39.449 | 39.449 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.425 | 14.651 | 16.889 | 17.391 | 17.541 | 17.55 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 3.284 | 20.726 | 51.952 | 69.798 | 82.541 | 85.055 | 85.569 | 85.609 | 42.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.665 | 1.675 | 2.368 | 2.98 | 3.146 | 3.196 | 3.202 | 48.0 |
| `oxygen_saturation` | 97.5 | 96.361 | 93.274 | 91.08 | 90.657 | 90.53 | 90.522 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.497 | 358.569 | 302.097 | 290.719 | 287.402 | 287.178 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.106 | 21.9 | 27.988 | 29.817 | 30.411 | 30.448 | 30.451 | 30.451 | 28.0 |
| `systolic_blood_pressure` | 120.0 | 106.874 | 94.966 | 89.889 | 88.909 | 88.602 | 88.581 | 88.579 | 88.579 | 14.0 |
| `heart_rate` | 75.0 | 89.1 | 109.564 | 120.051 | 121.963 | 122.549 | 122.589 | 122.592 | 122.592 | 18.0 |
| `serum_lactate` | 1.25 | 1.611 | 2.782 | 3.889 | 4.067 | 4.116 | 4.12 | 4.12 | 4.12 | 24.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.963 | 1.395 | 1.793 | 2.089 | 2.144 | 2.154 | 2.155 | 56.0 |
| `serum_ast` | 20.0 | 20.002 | 20.196 | 26.356 | 33.769 | 39.87 | 41.005 | 41.203 | 41.214 | 62.0 |
| `serum_alt` | 19.799 | 19.799 | 19.843 | 22.47 | 27.181 | 34.308 | 38.026 | 40.398 | 41.348 | 92.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.592 | 81.284 | 82.709 | 83.832 | 85.03 | 86.018 | 142.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.88 | 21.27 | 22.049 | 22.625 | 23.19 | 23.605 | 132.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.614 | 0.643 | 0.681 | 0.697 | 0.705 | 0.707 | 84.0 |
| `platelet_count` | 250.0 | 249.767 | 242.323 | 208.88 | 173.462 | 130.833 | 112.945 | 104.033 | 101.526 | 72.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.828 | 139.563 | 139.297 | 139.226 | 139.206 | 139.203 | 70.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.188 | 37.843 | 38.373 | 38.525 | 38.581 | 38.585 | 38.585 | 38.585 | 24.0 |
| `white_blood_cell_count` | 7.0 | 10.657 | 13.812 | 16.584 | 17.388 | 17.684 | 17.707 | 17.709 | 17.709 | 18.0 |
| `serum_crp` | 1.0 | 2.746 | 17.64 | 52.169 | 76.976 | 97.569 | 102.055 | 103.009 | 103.084 | 48.0 |
| `serum_procalcitonin` | 0.045 | 0.145 | 0.616 | 2.217 | 3.824 | 5.567 | 6.094 | 6.257 | 6.279 | 62.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.388 | 19.842 | 22.321 | 23.637 | 23.758 | 23.768 | 23.768 | 50.0 |
| `systolic_blood_pressure` | 120.0 | 113.325 | 100.048 | 90.413 | 87.807 | 86.844 | 86.769 | 86.763 | 86.763 | 22.0 |
| `heart_rate` | 75.0 | 75.605 | 92.387 | 109.236 | 113.081 | 114.507 | 114.619 | 114.628 | 114.628 | 26.0 |
| `serum_lactate` | 1.25 | 1.258 | 1.967 | 3.386 | 3.799 | 3.931 | 3.942 | 3.943 | 3.943 | 34.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 1.084 | 1.4 | 1.759 | 1.846 | 1.865 | 1.866 | 72.0 |
| `serum_ast` | 20.0 | 41.389 | 90.482 | 224.15 | 351.054 | 462.146 | 482.619 | 486.173 | 486.381 | 54.0 |
| `serum_alt` | 19.799 | 25.756 | 47.674 | 124.861 | 224.339 | 379.124 | 460.088 | 511.868 | 532.603 | 86.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.445 | 123.438 | 169.866 | 256.922 | 324.959 | 397.493 | 457.272 | 128.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.79 | 55.633 | 97.84 | 177.505 | 236.466 | 294.324 | 336.699 | 122.0 |
| `serum_bilirubin_total` | 0.6 | 0.65 | 1.024 | 2.138 | 3.226 | 4.614 | 5.207 | 5.503 | 5.586 | 70.0 |
| `platelet_count` | 250.0 | 249.815 | 244.137 | 217.294 | 183.514 | 138.167 | 118.111 | 107.988 | 105.133 | 78.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.816/39.818 | 121.728/125.742 | 19.03/19.042 | 4.936/5.235 | 58.507/58.488 | 4.526/4.53 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.092/37.005 | 5.107/1.936 | 7.504/7.026 | 0.273/0.107 | 83.994/84.948 | 1.475/1.26 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.816/39.818 | 121.728/125.742 | 19.03/19.042 | 4.936/5.235 | 59.35/58.488 | 4.268/4.529 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.816/39.818 | 121.728/125.742 | 19.03/19.042 | 4.936/5.235 | 78.307/78.288 | 4.526/4.53 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.953/37.953 | 22.786/5.467 | 19.03/19.042 | 4.936/5.235 | 60.844/60.832 | 4.254/4.25 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.449 | 85.609 | 7.0/17.551 | 0.9/2.155 | 0.6/0.707 | 4.25 | 250.0 | 4.12 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.131 | 85.609 | 7.0/17.551 | 1.05/2.499 | 0.6/0.718 | 4.0 | 250.0 | 4.286 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.685 | 9.557 | 7.0/17.551 | 0.952/2.302 | 1.736/2.058 | 2.973 | 114.0 | 4.18 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.536 | 85.609 | 7.0/17.551 | 2.367/5.044 | 0.6/0.713 | 4.138 | 250.0 | 4.198 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.027 | 100.249 | 1.33/1.437 | 0.93/2.663 | 0.6/0.801 | 4.2 | 250.0 | 5.607 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.061 | 0.0 | False | PASS |
