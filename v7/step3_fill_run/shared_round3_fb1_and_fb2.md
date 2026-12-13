# VeSMed V7 四张体检表报告（`shared_round3_fb1_and_fb2` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T05:21:08Z`
- 自动体检汇总：**`20/20` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=20.6/112.8/435.8 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=20.0h < crp=92.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=24.0h < crp=92.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=35.3/142.6/454.8 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=46.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=30.0h < crp=100.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=80.0h <= alt=144.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=144.0h < alp=180.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=48.4, d5 abx=1.2 vs no_tx=162.2 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=75.0 vs no_tx=55.2; Lactate d3 vp=5.10 vs no_tx=5.10 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=2.7 vs no_tx=162.2; PCT toci=4.76 vs no_tx=4.76; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.32 vs no_tx=4.89 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.189 vs 45yo=39.588 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=10.017 vs healthy=112.842; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.492 vs healthy=2.311 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.487, Lactate peak=6.503 vs healthy=4.656 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=5.68e-14 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0001 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.274 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.706 | 38.532 | 39.055 | 39.278 | 39.499 | 39.564 | 39.585 | 39.588 | 20.0 |
| `white_blood_cell_count` | 7.0 | 9.396 | 12.348 | 15.421 | 16.56 | 17.343 | 17.535 | 17.594 | 17.602 | 24.0 |
| `serum_crp` | 1.0 | 1.256 | 3.131 | 15.633 | 37.9 | 80.455 | 102.181 | 111.283 | 112.842 | 92.0 |
| `serum_procalcitonin` | 0.045 | 0.063 | 0.143 | 0.493 | 1.066 | 2.251 | 2.902 | 3.198 | 3.255 | 94.0 |
| `oxygen_saturation` | 97.5 | 97.164 | 95.342 | 92.973 | 91.938 | 91.122 | 90.907 | 90.841 | 90.832 | 34.0 |
| `pao2_fio2_ratio` | 450.0 | 443.359 | 403.351 | 346.141 | 321.107 | 301.437 | 296.241 | 294.639 | 294.406 | 36.0 |
| `respiratory_rate` | 16.0 | 16.318 | 19.25 | 26.098 | 28.487 | 30.666 | 31.387 | 31.628 | 31.663 | 38.0 |
| `systolic_blood_pressure` | 120.0 | 111.481 | 100.279 | 93.187 | 89.468 | 85.839 | 84.771 | 84.43 | 84.38 | 22.0 |
| `heart_rate` | 75.0 | 81.357 | 101.605 | 113.97 | 120.001 | 126.651 | 128.673 | 129.015 | 129.061 | 26.0 |
| `serum_lactate` | 1.25 | 1.354 | 2.165 | 3.461 | 3.979 | 4.452 | 4.601 | 4.649 | 4.656 | 36.0 |
| `serum_creatinine` | 0.9 | 0.901 | 0.924 | 1.242 | 1.634 | 2.076 | 2.236 | 2.3 | 2.311 | 72.0 |
| `serum_ast` | 20.0 | 20.003 | 20.103 | 21.609 | 24.616 | 31.609 | 35.782 | 37.664 | 37.994 | 102.0 |
| `serum_alt` | 19.799 | 19.799 | 19.829 | 20.475 | 22.121 | 27.186 | 31.86 | 35.862 | 37.711 | 136.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.487 | 80.754 | 81.731 | 82.798 | 84.05 | 85.107 | 168.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.82 | 20.968 | 21.497 | 22.057 | 22.678 | 23.151 | 160.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.604 | 0.616 | 0.648 | 0.672 | 0.688 | 0.694 | 118.0 |
| `platelet_count` | 250.0 | 249.807 | 246.596 | 220.764 | 186.992 | 136.111 | 107.778 | 90.214 | 84.426 | 88.0 |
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
| `no_tx` (無治療 / No treatment) | 39.913/39.946 | 128.449/162.184 | 18.793/19.023 | 3.553/4.759 | 55.159/54.453 | 5.099/5.238 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.322/37.036 | 2.545/1.183 | 8.056/7.151 | 0.167/0.056 | 80.576/84.581 | 1.793/1.304 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.878/39.946 | 122.033/160.064 | 18.793/19.023 | 3.553/4.759 | 56.667/54.48 | 4.713/5.226 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.913/39.946 | 128.449/162.184 | 18.793/19.023 | 3.553/4.759 | 74.959/74.253 | 5.099/5.238 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.046/38.1 | 4.367/2.656 | 18.793/19.023 | 3.553/4.759 | 57.778/57.086 | 4.794/4.908 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.588 | 112.842 | 7.0/17.602 | 0.9/2.311 | 0.6/0.694 | 4.25 | 250.0 | 4.656 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.189 | 118.248 | 7.0/17.602 | 1.05/2.718 | 0.6/0.714 | 4.0 | 250.0 | 4.931 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.777 | 10.017 | 7.0/17.602 | 0.952/2.486 | 1.736/2.029 | 2.973 | 114.0 | 4.76 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.622 | 116.397 | 7.0/17.602 | 2.367/5.492 | 0.6/0.706 | 4.138 | 250.0 | 4.831 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.151 | 138.634 | 1.33/1.487 | 0.93/2.905 | 0.6/0.843 | 4.2 | 250.0 | 6.503 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0001, 'probe_hepatobiliary': 0.0001}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.274 | 0.001 | False | PASS |
