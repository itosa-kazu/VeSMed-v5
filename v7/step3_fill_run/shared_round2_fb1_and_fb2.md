# VeSMed V7 四张体检表报告（`shared_round2_fb1_and_fb2` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:18:13Z`
- 自动体检汇总：**`18/20` 通过**（未通过：`2` 条）

## 未通过条目
- `[table2] abx_reduces_crp_d5_with_inertial_lag`: CRP d1.5=2.9, d5 abx=1.1 vs no_tx=562.8 mg/L
- `[table3] neutropenia_low_wbc_worse_lactate`: WBC peak neutropenia=4.243, Lactate peak=6.659 vs healthy=4.812

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=18.3/542.6/562.8 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=24.0h < crp=100.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=37.2/562.8/562.8 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=56.0h < crp=90.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=36.0h < crp=90.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=100.0h <= alt=176.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=176.0h < alp=198.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | **FAIL** | CRP d1.5=2.9, d5 abx=1.1 vs no_tx=562.8 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=75.0 vs no_tx=55.2; Lactate d3 vp=4.92 vs no_tx=4.92 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=17.2 vs no_tx=562.8; PCT toci=23.21 vs no_tx=23.21; z0 toci=1.48 vs 1.48 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=3.29 vs no_tx=4.20 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.54 vs 45yo=39.866 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=76.048 vs healthy=542.645; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.585 vs healthy=2.372 |
| table3 | `neutropenia_low_wbc_worse_lactate` | **FAIL** | WBC peak neutropenia=4.243, Lactate peak=6.659 vs healthy=4.812 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.274 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.585 | 38.524 | 39.258 | 39.531 | 39.772 | 39.841 | 39.863 | 39.866 | 24.0 |
| `white_blood_cell_count` | 7.0 | 8.824 | 11.66 | 14.994 | 16.598 | 17.619 | 17.848 | 17.917 | 17.928 | 30.0 |
| `serum_crp` | 1.0 | 1.223 | 3.166 | 22.455 | 98.144 | 432.268 | 538.555 | 542.135 | 542.645 | 100.0 |
| `serum_procalcitonin` | 0.045 | 0.064 | 0.169 | 0.885 | 2.593 | 7.65 | 11.193 | 12.994 | 13.359 | 112.0 |
| `oxygen_saturation` | 97.5 | 97.306 | 96.068 | 93.955 | 92.861 | 91.95 | 91.706 | 91.631 | 91.62 | 40.0 |
| `pao2_fio2_ratio` | 450.0 | 446.162 | 419.039 | 368.681 | 342.491 | 320.724 | 314.869 | 313.058 | 312.794 | 42.0 |
| `respiratory_rate` | 16.0 | 16.183 | 18.271 | 25.831 | 29.031 | 31.324 | 32.045 | 32.286 | 32.322 | 42.0 |
| `systolic_blood_pressure` | 120.0 | 112.934 | 100.61 | 91.678 | 87.944 | 84.315 | 83.247 | 82.905 | 82.855 | 24.0 |
| `heart_rate` | 75.0 | 79.079 | 99.302 | 115.733 | 122.011 | 128.661 | 130.683 | 131.025 | 131.071 | 28.0 |
| `serum_lactate` | 1.25 | 1.31 | 1.931 | 3.308 | 4.06 | 4.608 | 4.757 | 4.805 | 4.812 | 42.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.914 | 1.183 | 1.582 | 2.105 | 2.291 | 2.36 | 2.372 | 76.0 |
| `serum_ast` | 20.0 | 20.002 | 20.075 | 21.163 | 23.418 | 29.067 | 32.619 | 34.239 | 34.522 | 104.0 |
| `serum_alt` | 19.799 | 19.799 | 19.82 | 20.288 | 21.529 | 25.614 | 29.471 | 32.698 | 34.145 | 136.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.47 | 80.673 | 81.484 | 82.404 | 83.475 | 84.367 | 168.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.811 | 20.927 | 21.378 | 21.874 | 22.42 | 22.829 | 162.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.604 | 0.614 | 0.643 | 0.666 | 0.682 | 0.687 | 122.0 |
| `platelet_count` | 250.0 | 249.889 | 247.823 | 224.591 | 190.071 | 132.812 | 101.682 | 82.874 | 76.773 | 92.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.997 | 139.951 | 139.888 | 139.799 | 139.761 | 139.745 | 139.742 | 80.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.022 | 37.235 | 37.751 | 38.169 | 38.621 | 38.741 | 38.773 | 38.776 | 56.0 |
| `white_blood_cell_count` | 7.0 | 8.22 | 10.678 | 14.468 | 16.459 | 17.74 | 18.026 | 18.113 | 18.125 | 36.0 |
| `serum_crp` | 1.0 | 1.18 | 2.826 | 22.777 | 120.762 | 560.384 | 562.82 | 562.82 | 562.82 | 90.0 |
| `serum_procalcitonin` | 0.045 | 0.061 | 0.161 | 1.065 | 4.212 | 18.633 | 32.421 | 40.603 | 42.39 | 128.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.005 | 16.079 | 16.844 | 18.987 | 22.72 | 23.82 | 24.111 | 24.145 | 84.0 |
| `systolic_blood_pressure` | 120.0 | 118.881 | 108.627 | 91.638 | 85.618 | 80.588 | 79.543 | 79.243 | 79.206 | 36.0 |
| `heart_rate` | 75.0 | 75.129 | 80.119 | 101.989 | 113.483 | 120.805 | 122.339 | 122.772 | 122.821 | 46.0 |
| `serum_lactate` | 1.25 | 1.253 | 1.393 | 2.618 | 3.677 | 4.368 | 4.492 | 4.526 | 4.53 | 54.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.947 | 1.17 | 1.686 | 1.91 | 1.989 | 2.001 | 96.0 |
| `serum_ast` | 20.0 | 31.375 | 75.114 | 336.408 | 981.45 | 2901.204 | 3863.551 | 4174.65 | 4216.609 | 100.0 |
| `serum_alt` | 19.799 | 22.717 | 33.54 | 84.901 | 212.383 | 885.353 | 1988.764 | 3417.121 | 4270.627 | 176.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 83.779 | 101.907 | 129.709 | 206.524 | 303.315 | 462.049 | 656.066 | 198.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 22.545 | 33.087 | 52.377 | 122.957 | 239.13 | 468.681 | 772.239 | 220.0 |
| `serum_bilirubin_total` | 0.6 | 0.633 | 0.839 | 1.803 | 3.581 | 9.122 | 14.418 | 18.575 | 20.068 | 130.0 |
| `platelet_count` | 250.0 | 249.912 | 248.704 | 232.694 | 200.827 | 140.791 | 107.615 | 88.355 | 82.401 | 98.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 40.121/40.291 | 384.073/562.82 | 19.112/20.076 | 6.153/23.213 | 55.202/52.089 | 4.92/5.512 | 1.48 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.072/37.012 | 1.274/1.06 | 7.262/7.047 | 0.062/0.048 | 84.071/84.883 | 1.357/1.266 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 40.073/40.291 | 336.834/562.82 | 19.112/20.076 | 6.153/23.213 | 56.8/52.114 | 4.527/5.496 | 1.48 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 40.121/40.291 | 384.073/562.82 | 19.112/20.076 | 6.153/23.213 | 75.002/71.889 | 4.92/5.512 | 1.48 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.158/38.472 | 7.561/17.209 | 19.112/20.076 | 6.153/23.213 | 57.911/54.633 | 4.61/5.195 | 1.48 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.866 | 542.645 | 7.0/17.928 | 0.9/2.372 | 0.6/0.687 | 4.25 | 250.0 | 4.812 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.54 | 549.531 | 7.0/17.928 | 1.05/2.791 | 0.6/0.71 | 4.0 | 250.0 | 5.087 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 39.107 | 76.048 | 7.0/17.928 | 0.952/2.558 | 1.736/2.012 | 2.973 | 114.0 | 4.916 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.959 | 547.334 | 7.0/17.928 | 2.367/5.585 | 0.6/0.701 | 4.138 | 250.0 | 4.986 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.469 | 562.82 | 1.33/4.243 | 0.93/2.977 | 0.6/0.902 | 4.2 | 250.0 | 6.659 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0001, 'probe_hepatobiliary': 0.0001}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.274 | 0.001 | False | PASS |
