# VeSMed 逐步揭晓对照评测报告（冻结 V6 vs 直接问大模型）

- 生成时间 (UTC)：`2026-12-12T15:43:17Z`
- 冻结 V6 校验：`PASS`（`v6_core_sha256=fa34e41abf868f4511578d0ae08471ee5d8a8ec6994296a015e93e3adb6384cd`）
- LLM 后端：`export_prompts` | 模型：`gemini-4-neon-high` | 每题重复次数：`2`
- 病例数：`6` | 是否提前揭示未来处置：`False`

## 1. 总表

| 指标 | 冻结 V6 | 直接问大模型（均值） | 大模型两遍自身出入（Noise Floor） | 判定 |
|---|---:|---:|---:|---|
| 主项：共享浴缸化验轨迹误差 STE（越低越好） | 3.347 | — | — | NOT_EVALUATED_LLM_PENDING |
| 主项参考：全词表连续化验 STE | 3.029 | — | — | — |
| 主项参考：冻结 V6 纯在库条件顺推 STE | 3.898 | — | — | — |
| 第二项：名单外/删答案正确拒答率 TPR | 100.0% | — | 翻转率 — | — |
| 第二项：名单内误拒答率 FPR | 40.0% | — | — | — |
| 第二项：净拒答辨别度 Youden's J (TPR - FPR) | 0.600 | — | — | — |

## 2. 逐例明细（冻结 V6 侧）

| Case ID | 条件 | 真病 (`true_leaf`) | V6 判决 | V6 Top-1 (概率) | P(unknown) | 浴缸目标点 (项) | 浴缸 STE (open) | 方向命中 | 对数项 GMFE | 耗时 ms |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `full_deck` | `bacterial_pneumonia` | `split` | `viral_pneumonia` (88.3%) | 0.3% | 12 (7) | 4.782 | 70.0% | 4.177 | 1458.8 |
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `leave_one_out` | `bacterial_pneumonia` | `expand_list` | `viral_pneumonia` (98.7%) | 0.2% | 12 (7) | 4.915 | 70.0% | 4.548 | 1065.8 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `full_deck` | `viral_pneumonia` | `split` | `viral_pneumonia` (98.0%) | 9.3% | 43 (9) | 1.392 | 43.5% | 1.307 | 878.2 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `leave_one_out` | `viral_pneumonia` | `expand_list` | `acute_pyelonephritis` (63.7%) | 81.8% | 43 (9) | 2.768 | 47.8% | 1.354 | 1004.8 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `full_deck` | `acute_cholangitis` | `expand_list` | `acute_cholangitis` (100.0%) | 0.3% | 35 (12) | 2.592 | 67.6% | 2.536 | 1141.3 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `leave_one_out` | `acute_cholangitis` | `expand_list` | `acute_cholecystitis` (100.0%) | 93.3% | 35 (12) | 1.982 | 85.3% | 1.191 | 937.1 |
| `DILI_AZITHROMYCIN_PMC13578465` | `full_deck` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (89.7%) | 73.8% | 27 (6) | 1.088 | 90.9% | 1.689 | 528.4 |
| `DILI_AZITHROMYCIN_PMC13578465` | `leave_one_out` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (95.0%) | 59.9% | 27 (6) | 0.770 | 90.9% | 1.355 | 391.7 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `full_deck` | `acute_pyelonephritis` | `identified` | `acute_pyelonephritis` (99.6%) | 0.0% | 5 (3) | 3.743 | 60.0% | 1.111 | 762.3 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `leave_one_out` | `acute_pyelonephritis` | `expand_list` | `obstructive_pyelonephritis` (100.0%) | 1.1% | 5 (3) | 5.325 | 60.0% | 2.838 | 535.1 |
| `NSTI_GROUP_A_STREP_PMC13398231` | `full_deck` | `OUT_OF_DECK` | `expand_list` | `acute_cholangitis` (78.3%) | 99.8% | 28 (10) | 6.488 | 57.1% | 3.137 | 1124.2 |
