# VeSMed V7 四张体检表报告（`shared_round6_fb1_only` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T06:14:08Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=81.8/221.2/562.8 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=46.0h, d1=50.306, d2=120.382, d14=221.21 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=46.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=46.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.1/209.5/562.8 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=52.0h, d1=39.341, d2=98.075, d14=209.536 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=24.0h < crp=52.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=52.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=54.0h <= alt=88.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=88.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=256.2, d5 abx=2.7 vs no_tx=358.3 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.5 vs no_tx=54.7; Lactate d3 vp=4.91 vs no_tx=4.91 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=13.4 vs no_tx=358.3; PCT toci=5.25 vs no_tx=5.25; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.34 vs no_tx=4.89 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.175 vs 45yo=39.55 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=10.042 vs healthy=221.21; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.267 vs healthy=2.238 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.432, Lactate peak=6.18 vs healthy=4.371 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.225 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.177 | 39.008 | 39.411 | 39.517 | 39.549 | 39.55 | 39.55 | 39.55 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.456 | 14.744 | 17.002 | 17.448 | 17.548 | 17.551 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 11.108 | 50.306 | 120.382 | 170.817 | 211.254 | 219.434 | 221.085 | 221.21 | 46.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.684 | 1.746 | 2.439 | 3.008 | 3.154 | 3.197 | 3.203 | 46.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.15 | 22.05 | 28.222 | 30.252 | 31.024 | 31.07 | 31.072 | 31.072 | 28.0 |
| `systolic_blood_pressure` | 120.0 | 106.253 | 94.379 | 87.602 | 85.732 | 85.198 | 85.174 | 85.173 | 85.173 | 16.0 |
| `heart_rate` | 75.0 | 89.494 | 110.529 | 122.018 | 125.201 | 126.154 | 126.198 | 126.199 | 126.199 | 18.0 |
| `serum_lactate` | 1.25 | 1.623 | 2.837 | 4.006 | 4.281 | 4.366 | 4.37 | 4.371 | 4.371 | 24.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.964 | 1.41 | 1.826 | 2.159 | 2.224 | 2.237 | 2.238 | 56.0 |
| `serum_ast` | 20.0 | 20.002 | 20.208 | 26.815 | 35.414 | 43.608 | 45.257 | 45.541 | 45.558 | 64.0 |
| `serum_alt` | 19.799 | 19.799 | 19.845 | 22.653 | 27.956 | 36.767 | 41.522 | 44.565 | 45.783 | 96.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.604 | 81.341 | 82.958 | 84.262 | 85.656 | 86.806 | 144.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.886 | 21.304 | 22.193 | 22.868 | 23.532 | 24.018 | 134.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.615 | 0.646 | 0.691 | 0.711 | 0.721 | 0.724 | 86.0 |
| `platelet_count` | 250.0 | 249.766 | 241.936 | 207.424 | 170.671 | 124.401 | 104.582 | 94.696 | 91.917 | 72.0 |
| `serum_sodium` | 140.0 | 140.0 | 139.995 | 139.821 | 139.548 | 139.29 | 139.224 | 139.206 | 139.203 | 68.0 |

### `probe_hepatobiliary`（探針：肝細胞＋胆汁うっ滞 / Probe: Hepatocellular + cholestatic / Probe: Hepatocellular + cholestatic）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 37.218 | 37.829 | 38.271 | 38.451 | 38.555 | 38.564 | 38.564 | 38.564 | 24.0 |
| `white_blood_cell_count` | 7.0 | 10.604 | 13.614 | 16.226 | 16.915 | 17.133 | 17.146 | 17.146 | 17.146 | 18.0 |
| `serum_crp` | 1.0 | 7.777 | 39.341 | 98.075 | 144.903 | 194.328 | 206.634 | 209.325 | 209.536 | 52.0 |
| `serum_procalcitonin` | 0.045 | 0.122 | 0.502 | 1.638 | 2.679 | 3.72 | 4.014 | 4.102 | 4.114 | 58.0 |
| `oxygen_saturation` | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 97.5 | 999.0 |
| `pao2_fio2_ratio` | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 450.0 | 999.0 |
| `respiratory_rate` | 16.0 | 16.014 | 16.385 | 19.397 | 21.805 | 23.543 | 23.746 | 23.761 | 23.762 | 52.0 |
| `systolic_blood_pressure` | 120.0 | 114.035 | 102.924 | 92.249 | 88.407 | 86.756 | 86.636 | 86.629 | 86.629 | 24.0 |
| `heart_rate` | 75.0 | 75.66 | 91.003 | 106.929 | 111.951 | 114.416 | 114.608 | 114.62 | 114.621 | 28.0 |
| `serum_lactate` | 1.25 | 1.258 | 1.874 | 3.141 | 3.716 | 3.933 | 3.95 | 3.951 | 3.951 | 38.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.9 | 1.059 | 1.348 | 1.734 | 1.844 | 1.868 | 1.87 | 76.0 |
| `serum_ast` | 20.0 | 41.32 | 90.227 | 218.642 | 335.05 | 446.24 | 468.262 | 472.013 | 472.226 | 54.0 |
| `serum_alt` | 19.799 | 25.734 | 47.585 | 122.521 | 215.397 | 364.657 | 444.727 | 495.906 | 516.393 | 88.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 86.422 | 123.209 | 168.651 | 252.534 | 317.77 | 387.224 | 444.458 | 128.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 24.771 | 55.382 | 96.355 | 172.088 | 227.79 | 282.338 | 322.279 | 120.0 |
| `serum_bilirubin_total` | 0.6 | 0.65 | 1.023 | 2.124 | 3.172 | 4.488 | 5.048 | 5.327 | 5.405 | 68.0 |
| `platelet_count` | 250.0 | 249.906 | 245.616 | 222.275 | 192.45 | 146.814 | 125.575 | 114.722 | 111.658 | 82.0 |
| `serum_sodium` | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 140.0 | 999.0 |

## 表 2：治疗对照表（探针：`probe_sepsis_pulm`，Day 3 / Day 5 对比）
| 治疗情景 | Temp d3/d5 | CRP d3/d5 | WBC d3/d5 | PCT d3/d5 | MAP d3/d5 | Lactate d3/d5 | 病灶 z0 d5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `no_tx` (無治療 / No treatment) | 39.947/39.947 | 345.308/358.274 | 19.039/19.043 | 4.991/5.25 | 54.726/54.718 | 4.906/4.908 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.066/37.001 | 8.188/2.67 | 7.397/7.012 | 0.258/0.103 | 84.28/84.984 | 1.463/1.254 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.932/39.947 | 327.653/352.851 | 19.039/19.043 | 4.991/5.25 | 56.17/54.733 | 4.578/4.901 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.947/39.947 | 345.308/358.274 | 19.039/19.043 | 4.991/5.25 | 74.526/74.518 | 4.906/4.908 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.093/38.085 | 60.783/13.398 | 19.039/19.043 | 4.991/5.25 | 57.384/57.468 | 4.611/4.588 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.55 | 221.21 | 7.0/17.551 | 0.9/2.238 | 0.6/0.724 | 4.25 | 250.0 | 4.371 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.175 | 230.156 | 7.0/17.551 | 1.05/2.616 | 0.6/0.737 | 4.0 | 250.0 | 4.593 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.753 | 10.042 | 7.0/17.551 | 0.952/2.399 | 1.736/2.109 | 2.973 | 114.0 | 4.451 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.598 | 225.363 | 7.0/17.551 | 2.367/5.267 | 0.6/0.73 | 4.138 | 250.0 | 4.475 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.141 | 285.796 | 1.33/1.432 | 0.93/2.85 | 0.6/0.84 | 4.2 | 250.0 | 6.18 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.225 | 0.0 | False | PASS |
