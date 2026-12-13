# VeSMed V7 四张体检表报告（`r3_shared_with_fb` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T10:59:06Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.2/165.9/543.5 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=40.0h, d1=46.01, d2=99.873, d14=165.926 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=40.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=40.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=77.2/143.9/521.3 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=42.0h, d1=37.509, d2=86.549, d14=143.901 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=22.0h < crp=42.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=42.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=62.0h <= alt=96.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=96.0h < alp=130.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=182.2, d5 abx=2.4 vs no_tx=252.5 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=70.1 vs no_tx=52.3; Lactate d3 vp=6.21 vs no_tx=6.21 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=9.6 vs no_tx=252.5; PCT toci=17.94 vs no_tx=17.94; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.47 vs no_tx=6.08 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.415 vs 45yo=39.416 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=55.473 vs healthy=165.926; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.777 vs healthy=2.247 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=2.328, Lactate peak=8.131 vs healthy=4.387 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.219 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.118 | 38.933 | 39.296 | 39.376 | 39.413 | 39.416 | 39.416 | 39.416 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.299 | 14.667 | 17.233 | 17.781 | 17.91 | 17.914 | 17.915 | 17.915 | 16.0 |
| `serum_crp` | 1.0 | 10.955 | 46.01 | 99.873 | 131.836 | 158.599 | 164.544 | 165.825 | 165.926 | 40.0 |
| `serum_procalcitonin` | 0.045 | 0.282 | 1.418 | 4.362 | 6.445 | 8.2 | 8.655 | 8.789 | 8.806 | 50.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.042 | 21.501 | 28.481 | 31.925 | 33.675 | 33.854 | 33.87 | 33.87 | 36.0 |
| `systolic_blood_pressure` | 120.0 | 107.547 | 95.786 | 88.34 | 86.082 | 85.18 | 85.109 | 85.103 | 85.103 | 16.0 |
| `heart_rate` | 75.0 | 90.789 | 114.256 | 129.084 | 134.077 | 136.45 | 136.655 | 136.672 | 136.672 | 20.0 |
| `serum_lactate` | 1.25 | 1.253 | 2.037 | 3.273 | 3.961 | 4.349 | 4.384 | 4.387 | 4.387 | 36.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.937 | 1.275 | 1.637 | 2.089 | 2.216 | 2.245 | 2.247 | 68.0 |
| `serum_ast` | 20.0 | 20.0 | 20.035 | 26.275 | 38.778 | 54.562 | 58.739 | 59.605 | 59.661 | 76.0 |
| `serum_alt` | 19.799 | 19.799 | 19.804 | 22.142 | 28.864 | 42.524 | 50.752 | 56.179 | 58.362 | 108.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.504 | 81.172 | 82.897 | 84.372 | 85.97 | 87.291 | 150.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.83 | 21.209 | 22.166 | 22.941 | 23.715 | 24.284 | 142.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.612 | 0.654 | 0.725 | 0.76 | 0.778 | 0.784 | 96.0 |
| `platelet_count` | 250.0 | 249.766 | 242.855 | 213.534 | 179.961 | 136.05 | 116.443 | 106.496 | 103.688 | 76.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.99 | 139.458 | 138.697 | 137.995 | 137.813 | 137.76 | 137.753 | 66.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.17 | 37.723 | 38.1 | 38.187 | 38.228 | 38.233 | 38.233 | 38.233 | 22.0 |
| `white_blood_cell_count` | 7.0 | 10.477 | 13.376 | 16.107 | 16.873 | 17.101 | 17.111 | 17.112 | 17.112 | 18.0 |
| `serum_crp` | 1.0 | 7.777 | 37.509 | 86.549 | 115.332 | 137.595 | 142.726 | 143.816 | 143.901 | 42.0 |
| `serum_procalcitonin` | 0.045 | 0.163 | 0.923 | 3.83 | 6.666 | 9.455 | 10.225 | 10.453 | 10.483 | 60.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.244 | 17.639 | 20.168 | 21.754 | 21.915 | 21.927 | 21.927 | 60.0 |
| `systolic_blood_pressure` | 120.0 | 115.372 | 105.358 | 95.223 | 91.618 | 90.318 | 90.229 | 90.224 | 90.224 | 26.0 |
| `heart_rate` | 75.0 | 75.574 | 90.231 | 105.291 | 110.36 | 112.307 | 112.465 | 112.474 | 112.474 | 28.0 |
| `serum_lactate` | 1.25 | 1.25 | 1.254 | 2.097 | 2.603 | 2.811 | 2.826 | 2.827 | 2.827 | 48.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 0.943 | 1.139 | 1.397 | 1.467 | 1.482 | 1.483 | 80.0 |
| `serum_ast` | 20.0 | 41.237 | 106.441 | 302.621 | 523.076 | 774.645 | 834.261 | 845.486 | 846.148 | 62.0 |
| `serum_alt` | 19.799 | 25.471 | 50.86 | 149.942 | 291.57 | 547.615 | 693.34 | 787.715 | 825.537 | 96.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.378 | 126.173 | 179.688 | 280.732 | 359.624 | 443.658 | 512.902 | 130.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.727 | 53.95 | 91.032 | 157.652 | 206.304 | 253.953 | 288.843 | 118.0 |
| `serum_bilirubin_total` | 0.6 | 0.655 | 1.069 | 2.541 | 4.112 | 6.203 | 7.114 | 7.571 | 7.699 | 74.0 |
| `platelet_count` | 250.0 | 249.906 | 245.809 | 226.863 | 204.072 | 168.066 | 150.666 | 141.729 | 139.205 | 84.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.842/39.847 | 241.19/252.474 | 19.988/19.993 | 16.93/17.937 | 52.286/52.217 | 6.209/6.257 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.055/37.001 | 6.785/2.354 | 7.393/7.011 | 0.463/0.158 | 84.358/84.986 | 1.27/1.25 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.796/39.839 | 227.389/244.824 | 19.988/19.993 | 16.93/17.937 | 54.529/52.349 | 5.085/6.16 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.842/39.847 | 241.19/252.474 | 19.988/19.993 | 16.93/17.937 | 70.106/70.037 | 6.209/6.257 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 37.92/37.912 | 42.587/9.583 | 19.988/19.993 | 16.93/17.937 | 55.471/55.588 | 5.412/5.327 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.416 | 165.926 | 7.0/17.915 | 0.9/2.247 | 0.6/0.784 | 4.25 | 250.0 | 4.387 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.415 | 170.948 | 7.0/17.915 | 1.05/2.942 | 0.6/0.807 | 4.0 | 250.0 | 4.934 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.854 | 55.473 | 5.98/16.895 | 0.952/2.812 | 1.736/2.347 | 2.973 | 114.0 | 5.017 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.732 | 169.057 | 7.0/17.915 | 2.367/5.777 | 0.6/0.798 | 4.138 | 250.0 | 4.73 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 38.979 | 216.203 | 1.33/2.328 | 0.93/3.563 | 0.6/0.963 | 4.2 | 250.0 | 8.131 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.219 | 0.0 | False | PASS |
