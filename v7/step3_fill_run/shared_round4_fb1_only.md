# VeSMed V7 四张体检表报告（`shared_round4_fb1_only` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:47:03Z`
- 自动体检汇总：**`21/22` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] probe_hepatobiliary:crp_textbook_rise_window`: CRP mod t50%=60.0h, d1=17.64, d2=53.005, d14=140.555 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=27.7/105.8/437.1 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=48.0h, d1=20.726, d2=53.571, d14=105.801 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=48.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=48.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=42.2/140.6/455.8 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=60.0h, d1=17.64, d2=53.005, d14=140.555 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=26.0h < crp=60.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=60.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=54.0h <= alt=88.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=88.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=119.2, d5 abx=2.1 vs no_tx=171.0 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.5 vs no_tx=54.7; Lactate d3 vp=4.90 vs no_tx=4.90 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=6.9 vs no_tx=171.0; PCT toci=5.23 vs no_tx=5.23; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.32 vs no_tx=4.88 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.175 vs 45yo=39.55 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.908 vs healthy=105.801; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.267 vs healthy=2.238 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.437, Lactate peak=6.18 vs healthy=4.371 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.277 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.133 | 38.952 | 39.371 | 39.496 | 39.546 | 39.55 | 39.55 | 39.55 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.425 | 14.651 | 16.889 | 17.391 | 17.541 | 17.55 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 3.284 | 20.726 | 53.571 | 78.131 | 99.785 | 104.668 | 105.718 | 105.801 | 48.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.665 | 1.675 | 2.368 | 2.98 | 3.146 | 3.196 | 3.202 | 48.0 |
| `oxygen_saturation` | 97.5 | 96.361 | 93.274 | 91.08 | 90.657 | 90.53 | 90.522 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.497 | 358.569 | 302.097 | 290.719 | 287.402 | 287.178 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.106 | 21.9 | 28.012 | 30.078 | 30.986 | 31.066 | 31.072 | 31.072 | 30.0 |
| `systolic_blood_pressure` | 120.0 | 106.874 | 94.966 | 88.209 | 86.052 | 85.24 | 85.178 | 85.174 | 85.173 | 16.0 |
| `heart_rate` | 75.0 | 89.1 | 109.564 | 121.115 | 124.688 | 126.083 | 126.191 | 126.199 | 126.199 | 18.0 |
| `serum_lactate` | 1.25 | 1.611 | 2.782 | 3.953 | 4.246 | 4.361 | 4.37 | 4.371 | 4.371 | 26.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.963 | 1.396 | 1.809 | 2.15 | 2.222 | 2.237 | 2.238 | 58.0 |
| `serum_ast` | 20.0 | 20.002 | 20.196 | 26.458 | 34.827 | 43.272 | 45.174 | 45.535 | 45.557 | 66.0 |
| `serum_alt` | 19.799 | 19.799 | 19.843 | 22.5 | 27.632 | 36.422 | 41.325 | 44.495 | 45.766 | 98.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.592 | 81.308 | 82.908 | 84.22 | 85.628 | 86.79 | 146.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.88 | 21.285 | 22.165 | 22.846 | 23.518 | 24.011 | 136.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.614 | 0.645 | 0.69 | 0.71 | 0.721 | 0.724 | 88.0 |
| `platelet_count` | 250.0 | 249.767 | 242.323 | 208.835 | 172.4 | 125.67 | 105.178 | 94.852 | 91.942 | 74.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.828 | 139.563 | 139.297 | 139.226 | 139.206 | 139.203 | 70.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.188 | 37.843 | 38.388 | 38.657 | 38.772 | 38.78 | 38.78 | 38.78 | 26.0 |
| `white_blood_cell_count` | 7.0 | 10.657 | 13.812 | 16.584 | 17.388 | 17.684 | 17.707 | 17.709 | 17.709 | 18.0 |
| `serum_crp` | 1.0 | 2.746 | 17.64 | 53.005 | 87.689 | 127.865 | 138.181 | 140.385 | 140.555 | 60.0 |
| `serum_procalcitonin` | 0.045 | 0.145 | 0.616 | 2.217 | 3.824 | 5.567 | 6.094 | 6.257 | 6.279 | 62.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.011 | 16.388 | 19.882 | 22.926 | 25.121 | 25.332 | 25.347 | 25.347 | 54.0 |
| `systolic_blood_pressure` | 120.0 | 113.325 | 99.994 | 87.52 | 82.622 | 81.025 | 80.909 | 80.903 | 80.903 | 24.0 |
| `heart_rate` | 75.0 | 75.605 | 92.387 | 110.915 | 117.627 | 120.4 | 120.602 | 120.612 | 120.612 | 30.0 |
| `serum_lactate` | 1.25 | 1.258 | 1.967 | 3.525 | 4.119 | 4.354 | 4.371 | 4.372 | 4.372 | 36.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 1.086 | 1.44 | 1.912 | 2.026 | 2.049 | 2.051 | 76.0 |
| `serum_ast` | 20.0 | 41.389 | 90.482 | 224.668 | 356.304 | 472.005 | 493.975 | 497.841 | 498.067 | 54.0 |
| `serum_alt` | 19.799 | 25.756 | 47.674 | 125.014 | 227.011 | 386.537 | 470.602 | 524.444 | 546.006 | 88.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.445 | 123.438 | 169.938 | 257.288 | 325.594 | 398.423 | 458.445 | 128.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.79 | 55.634 | 97.942 | 178.024 | 237.35 | 295.577 | 338.222 | 122.0 |
| `serum_bilirubin_total` | 0.6 | 0.65 | 1.024 | 2.138 | 3.232 | 4.632 | 5.231 | 5.531 | 5.615 | 70.0 |
| `platelet_count` | 250.0 | 249.815 | 244.137 | 217.228 | 181.947 | 129.929 | 105.546 | 93.116 | 89.61 | 82.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.946/39.947 | 163.278/170.983 | 19.03/19.042 | 4.936/5.235 | 54.75/54.72 | 4.901/4.908 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.103/37.005 | 6.101/2.149 | 7.504/7.026 | 0.273/0.107 | 83.93/84.948 | 1.512/1.261 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.929/39.947 | 154.607/168.182 | 19.03/19.042 | 4.936/5.235 | 56.207/54.736 | 4.572/4.901 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.946/39.947 | 163.278/170.983 | 19.03/19.042 | 4.936/5.235 | 74.55/74.52 | 4.901/4.908 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.092/38.084 | 28.414/6.916 | 19.03/19.042 | 4.936/5.235 | 57.404/57.47 | 4.608/4.588 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.55 | 105.801 | 7.0/17.551 | 0.9/2.238 | 0.6/0.724 | 4.25 | 250.0 | 4.371 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.175 | 110.079 | 7.0/17.551 | 1.05/2.616 | 0.6/0.737 | 4.0 | 250.0 | 4.593 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.753 | 9.908 | 7.0/17.551 | 0.952/2.399 | 1.736/2.109 | 2.973 | 114.0 | 4.451 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.598 | 107.787 | 7.0/17.551 | 2.367/5.267 | 0.6/0.73 | 4.138 | 250.0 | 4.475 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.141 | 136.691 | 1.33/1.437 | 0.93/2.85 | 0.6/0.84 | 4.2 | 250.0 | 6.18 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.277 | 0.0 | False | PASS |
