# VeSMed V7 四张体检表报告（`shared_round6_fb1_and_fb2` | `enable_feedback=True`）

- 生成时间 (UTC)：`2026-12-13T06:14:09Z`
- 自动体检汇总：**`22/22` 通过**（未通过：`0` 条）

## 体检断言全表
| 表 | 核查项 | 结果 | 实测值 |
|---|---|---|---|
| table1 | `probe_sepsis_pulm:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=81.8/231.8/562.8 mg/L |
| table1 | `probe_sepsis_pulm:crp_textbook_rise_window` | PASS | CRP mod t50%=48.0h, d1=50.306, d2=120.383, d14=231.814 mg/L |
| table1 | `probe_sepsis_pulm:temp_before_crp` | PASS | t50% temp=14.0h < crp=48.0h |
| table1 | `probe_sepsis_pulm:wbc_before_crp` | PASS | t50% wbc=16.0h < crp=48.0h |
| table1 | `probe_hepatobiliary:crp_severity_monotonic` | PASS | CRP peaks mild/mod/sev=80.1/209.5/562.8 mg/L |
| table1 | `probe_hepatobiliary:crp_textbook_rise_window` | PASS | CRP mod t50%=52.0h, d1=39.341, d2=98.075, d14=209.536 mg/L |
| table1 | `probe_hepatobiliary:temp_before_crp` | PASS | t50% temp=24.0h < crp=52.0h |
| table1 | `probe_hepatobiliary:wbc_before_crp` | PASS | t50% wbc=18.0h < crp=52.0h |
| table1 | `probe_hepatobiliary:ast_before_alt` | PASS | t50% ast=54.0h <= alt=88.0h |
| table1 | `probe_hepatobiliary:alt_before_alp` | PASS | t50% alt=88.0h < alp=128.0h |
| table2 | `abx_reduces_crp_d5_with_inertial_lag` | PASS | CRP d1.5=258.9, d5 abx=2.7 vs no_tx=358.4 mg/L |
| table2 | `vasopressor_raises_map_without_clearing_lactate` | PASS | MAP d3 vp=74.2 vs no_tx=54.4; Lactate d3 vp=5.25 vs no_tx=5.25 |
| table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | PASS | CRP d5 toci=13.6 vs no_tx=358.4; PCT toci=5.25 vs no_tx=5.25; z0 toci=1.38 vs 1.38 |
| table2 | `iv_fluids_improves_lactate` | PASS | Lactate d2 fluids=4.67 vs no_tx=5.23 mmol/L |
| table3 | `elderly_fever_blunting` | PASS | Temp peak 85yo=38.184 vs 45yo=39.573 degC |
| table3 | `cirrhosis_crp_blunting_and_baseline` | PASS | CRP peak cirrh=9.992 vs healthy=231.814; base Alb=2.973, Plt=114.0 |
| table3 | `ckd_elevated_baseline_and_aki` | PASS | Cr base CKD=2.367, peak CKD=5.472 vs healthy=2.303 |
| table3 | `neutropenia_low_wbc_worse_lactate` | PASS | WBC peak neutropenia=1.432, Lactate peak=6.493 vs healthy=4.633 |
| table4 | `healthy_zero_point_exact` | PASS | max_state=0.00e+00, max_readout_drift=1.42e-13 |
| table4 | `cure_return_to_zero:probe_sepsis_pulm` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `cure_return_to_zero:probe_hepatobiliary` | PASS | max state slot at Day 16 after Day-1 cure = 0.0000 (< 0.05) |
| table4 | `dual_disease_superposition_stability` | PASS | 1 pairs checked, all_ok=True, max_state=3.225 |

## 表 1：轻 / 中 / 重 × 0–14 天关键轨迹（摘要：中等度 `sev=1.0`）
### `probe_sepsis_pulm`（探針：細菌性敗血症＋肺胞炎 / Probe: Bacterial sepsis + alveolitis / Probe: Bacterial sepsis + alveolitis）
| 词表项 | d0 | d0.5 | d1 | d2 | d3 | d5 | d7 | d10 | d14 | t50% (h) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `body_temperature` | 37.0 | 38.177 | 39.008 | 39.411 | 39.524 | 39.569 | 39.573 | 39.573 | 39.573 | 14.0 |
| `white_blood_cell_count` | 7.0 | 11.456 | 14.744 | 17.002 | 17.448 | 17.548 | 17.551 | 17.551 | 17.551 | 16.0 |
| `serum_crp` | 1.0 | 11.108 | 50.306 | 120.383 | 172.435 | 218.751 | 229.332 | 231.631 | 231.814 | 48.0 |
| `serum_procalcitonin` | 0.045 | 0.184 | 0.684 | 1.746 | 2.439 | 3.008 | 3.154 | 3.197 | 3.203 | 46.0 |
| `oxygen_saturation` | 97.5 | 96.357 | 93.218 | 90.96 | 90.594 | 90.523 | 90.521 | 90.521 | 90.521 | 22.0 |
| `pao2_fio2_ratio` | 450.0 | 427.419 | 357.42 | 299.32 | 289.185 | 287.224 | 287.163 | 287.161 | 287.161 | 22.0 |
| `respiratory_rate` | 16.0 | 17.15 | 22.05 | 28.223 | 30.387 | 31.454 | 31.559 | 31.568 | 31.568 | 30.0 |
| `systolic_blood_pressure` | 120.0 | 106.253 | 94.379 | 87.589 | 85.483 | 84.684 | 84.621 | 84.616 | 84.616 | 16.0 |
| `heart_rate` | 75.0 | 89.494 | 110.529 | 122.402 | 126.952 | 128.795 | 128.889 | 128.897 | 128.897 | 18.0 |
| `serum_lactate` | 1.25 | 1.623 | 2.837 | 4.051 | 4.445 | 4.617 | 4.632 | 4.633 | 4.633 | 26.0 |
| `serum_creatinine` | 0.9 | 0.9 | 0.964 | 1.41 | 1.834 | 2.202 | 2.285 | 2.302 | 2.303 | 58.0 |
| `serum_ast` | 20.0 | 20.002 | 20.208 | 26.849 | 36.265 | 46.958 | 49.636 | 50.177 | 50.212 | 70.0 |
| `serum_alt` | 19.799 | 19.799 | 19.845 | 22.659 | 28.301 | 38.772 | 44.893 | 48.904 | 50.516 | 102.0 |
| `serum_alkaline_phosphatase` | 80.424 | 80.424 | 80.424 | 80.604 | 81.356 | 83.123 | 84.613 | 86.222 | 87.552 | 148.0 |
| `serum_gamma_glutamyl_transferase` | 20.785 | 20.785 | 20.785 | 20.886 | 21.312 | 22.29 | 23.07 | 23.846 | 24.416 | 138.0 |
| `serum_bilirubin_total` | 0.6 | 0.6 | 0.6 | 0.615 | 0.647 | 0.699 | 0.723 | 0.736 | 0.74 | 90.0 |
| `platelet_count` | 250.0 | 249.766 | 241.936 | 207.423 | 170.228 | 121.168 | 99.184 | 88.031 | 84.883 | 76.0 |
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
| `no_tx` (無治療 / No treatment) | 39.947/39.947 | 346.039/358.401 | 19.039/19.043 | 4.991/5.25 | 54.415/54.405 | 5.248/5.251 | 1.38 |
| `effective_etio` (有効抗菌薬・原因解除 (Day 1) / Effective antimicrobial or source control) | 37.07/37.001 | 8.48/2.717 | 7.397/7.012 | 0.258/0.103 | 84.256/84.984 | 1.485/1.254 | 0.0 |
| `iv_fluids` (輸液蘇生 (Day 1) / IV fluid resuscitation) | 39.945/39.947 | 341.988/357.683 | 19.039/19.043 | 4.991/5.25 | 55.683/54.418 | 4.903/5.245 | 1.38 |
| `vasopressor` (昇圧薬 (Day 1) / Vasopressor (norepinephrine)) | 39.947/39.947 | 346.039/358.401 | 19.039/19.043 | 4.991/5.25 | 74.215/74.205 | 5.248/5.251 | 1.38 |
| `tocilizumab` (トシリズマブ (Day 1) / Tocilizumab (anti-IL-6R)) | 38.103/38.102 | 61.533/13.629 | 19.039/19.043 | 4.991/5.25 | 56.984/57.02 | 4.957/4.933 | 1.38 |

## 表 3：宿主压力表（探针：`probe_sepsis_pulm`，基础值 / 峰值）
| 宿主画像 | Temp 峰 | CRP 峰 | WBC 基/峰 | Cr 基/峰 | Bil 基/峰 | Alb 基 | Plt 基 | Lac 峰 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `healthy_45` (標準45歳健康成人 / Healthy 45yo adult) | 39.573 | 231.814 | 7.0/17.551 | 0.9/2.303 | 0.6/0.74 | 4.25 | 250.0 | 4.633 |
| `elderly_85` (85歳高齢 / Elderly 85yo) | 38.184 | 243.431 | 7.0/17.551 | 1.05/2.708 | 0.6/0.757 | 4.0 | 250.0 | 4.907 |
| `cirrhosis` (非代償性肝硬変 / Decompensated cirrhosis) | 38.768 | 9.992 | 7.0/17.551 | 0.952/2.477 | 1.736/2.159 | 2.973 | 114.0 | 4.735 |
| `ckd_g4` (慢性腎臓病 (CKD G4) / Chronic kidney disease G4) | 38.613 | 239.069 | 7.0/17.551 | 2.367/5.472 | 0.6/0.75 | 4.138 | 250.0 | 4.806 |
| `neutropenia` (顆粒球減少 / Severe neutropenia) | 39.141 | 285.796 | 1.33/1.432 | 0.93/2.903 | 0.6/0.861 | 4.2 | 250.0 | 6.493 |

## 表 4：稳定性与边界扫描
- 健康零点最大状态偏差：`0.00e+00` | 最大读数偏差：`0.00e+00`
- 病愈归零（Day 1 清除后第 16 天最大状态格）：`{'probe_sepsis_pulm': 0.0, 'probe_hepatobiliary': 0.0}`

| 双病叠加对 | 有限无 NaN | 最大状态格 | 末 48h 振幅 | 锁死上限 | 通过 |
|---|---|---:|---:|---|---|
| `probe_sepsis_pulm + probe_hepatobiliary` | True | 3.225 | 0.0 | False | PASS |
