# VeSMed V7 四张体检表报告（`shared_round4_fb1_and_fb2` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:47:06Z`
- 自动体检汇总：**`21/22` 通过**（未通过：`1` 条）

## 未通过条目
- `[table1] probe_hepatobiliary:crp_textbook_rise_window`: CRP mod t50%=60.0h, d1=17.64, d2=53.005, d14=140.555 mg/L

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=27.7/110.9/437.1 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=50.0h, d1=20.726, d2=53.571, d14=110.872 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=50.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=50.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=42.2/140.6/455.8 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | **FAIL** | CRP mod t50%=60.0h, d1=17.64, d2=53.005, d14=140.555 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=26.0h < crp=60.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=60.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=54.0h <= alt=88.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=88.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=121.0, d5 abx=2.2 vs no_tx=171.1 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.2 vs no_tx=54.4; Lactate d3 vp=5.24 vs no_tx=5.24 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=7.1 vs no_tx=171.1; PCT toci=5.23 vs no_tx=5.23; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.64 vs no_tx=5.21 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.184 vs 45yo=39.573 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.988 vs healthy=110.872; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.472 vs healthy=2.303 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.437, Lactate peak=6.493 vs healthy=4.633 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.277 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.133 | 38.952 | 39.371 | 39.503 | 39.566 | 39.572 | 39.573 | 39.573 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.425 | 14.651 | 16.889 | 17.391 | 17.541 | 17.55 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 3.284 | 20.726 | 53.571 | 78.76 | 103.168 | 109.325 | 110.753 | 110.872 | 50.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.665 | 1.675 | 2.368 | 2.98 | 3.146 | 3.196 | 3.202 | 48.0 |
| `oxygen_saturation` | 97.5 | 96.361 | 93.274 | 91.08 | 90.657 | 90.53 | 90.522 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.497 | 358.569 | 302.097 | 290.719 | 287.402 | 287.178 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.106 | 21.9 | 28.013 | 30.199 | 31.404 | 31.551 | 31.568 | 31.568 | 30.0 |
| `systolic_blood_pressure` | 120.0 | 106.874 | 94.966 | 88.199 | 85.827 | 84.738 | 84.627 | 84.616 | 84.616 | 16.0 |
| `heart_rate` | 75.0 | 89.1 | 109.564 | 121.415 | 126.315 | 128.73 | 128.882 | 128.897 | 128.897 | 20.0 |
| `serum_lactate` | 1.25 | 1.611 | 2.782 | 3.991 | 4.4 | 4.607 | 4.63 | 4.633 | 4.633 | 26.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.963 | 1.396 | 1.816 | 2.192 | 2.282 | 2.301 | 2.303 | 60.0 |
| `serum_ast` | 20.0 | 20.002 | 20.196 | 26.483 | 35.599 | 46.495 | 49.498 | 50.165 | 50.211 | 72.0 |
| `serum_alt` | 19.799 | 19.799 | 19.843 | 22.504 | 27.943 | 38.333 | 44.619 | 48.803 | 50.491 | 104.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.592 | 81.322 | 83.066 | 84.561 | 86.187 | 87.531 | 148.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.88 | 21.293 | 22.258 | 23.042 | 23.829 | 24.407 | 140.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.614 | 0.646 | 0.697 | 0.723 | 0.736 | 0.74 | 92.0 |
| `platelet_count` | 250.0 | 249.767 | 242.323 | 208.835 | 172.01 | 122.596 | 99.894 | 88.223 | 84.913 | 76.0 |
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
| `no_tx` (無治療 / No treatment) | 39.946/39.947 | 163.801/171.074 | 19.03/19.042 | 4.936/5.235 | 54.439/54.407 | 5.244/5.251 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.108/37.005 | 6.286/2.181 | 7.504/7.026 | 0.273/0.107 | 83.9/84.947 | 1.535/1.261 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.943/39.947 | 161.438/170.64 | 19.03/19.042 | 4.936/5.235 | 55.723/54.42 | 4.894/5.245 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.946/39.947 | 163.801/171.074 | 19.03/19.042 | 4.936/5.235 | 74.239/74.207 | 5.244/5.251 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.102/38.102 | 28.86/7.065 | 19.03/19.042 | 4.936/5.235 | 57.005/57.023 | 4.952/4.932 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.573 | 110.872 | 7.0/17.551 | 0.9/2.303 | 0.6/0.74 | 4.25 | 250.0 | 4.633 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.184 | 116.428 | 7.0/17.551 | 1.05/2.708 | 0.6/0.757 | 4.0 | 250.0 | 4.907 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.768 | 9.988 | 7.0/17.551 | 0.952/2.477 | 1.736/2.159 | 2.973 | 114.0 | 4.735 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.613 | 114.342 | 7.0/17.551 | 2.367/5.472 | 0.6/0.75 | 4.138 | 250.0 | 4.806 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.141 | 136.691 | 1.33/1.437 | 0.93/2.903 | 0.6/0.861 | 4.2 | 250.0 | 6.493 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.277 | 0.0 | False | PASS |
