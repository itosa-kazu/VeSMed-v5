> **[INCOMPLETE / PENDING REASK] LLM 侧有 14 条提示因新规则变动而待重问（涉及 4 例病例），其余未变条目已按 SHA256 逐字重放；待重问格留空，不可当作完整结果！**

# VeSMed 逐步揭晓对照评测报告（修后 V6 (fix7) vs 直接问大模型）

- 生成时间 (UTC)：`2026-12-13T00:21:25Z`
- V6 变体：`fix7`
- 冻结 V6 校验：`PASS`（`v6_core_sha256=fa34e41abf868f4511578d0ae08471ee5d8a8ec6994296a015e93e3adb6384cd`）
- 修后 V6 (fix7) 组合指纹：`248b3a475338257f721cfeba7157bbd20c0ca043a9da0e029448c7681ecb76c6` （`frozen_bundle=3e5d2a1c0601...` + `v7/v6_fix7.py=1297e5e1de62...`）
- LLM 后端：`partial_replay` | 模型：`gemini-4-neon-high` | 每题重复次数：`2`
- 病例数：`6`（名单内计主项 STE：`5` 例；名单外 `OUT_OF_DECK` 只考拒答） | 提前揭示未来处置：`True`

## 1. 总表

| 指标 | 修后 V6 (fix7) | 直接问大模型（均值） | 大模型两遍自身出入（Noise Floor） | 判定 |
|---|---:|---:|---:|---|
| 主项：共享浴缸化验轨迹误差 STE（仅名单内，越低越好） | 2.800 | 0.858 | 0.082 | INCOMPLETE_PENDING_REASK |
| 主项参考：全词表连续化验 STE（仅名单内） | 2.641 | 0.858 | — | — |
| 主项参考：修后 V6 (fix7) 纯在库条件顺推 STE（仅名单内） | 3.008 | — | — | — |
| 第二项：名单外/删答案正确拒答率 TPR | 83.3% | 50.0% | 翻转率 0.0% | — |
| 第二项：名单内误拒答率 FPR | 40.0% | 0.0% | — | — |
| 第二项：净拒答辨别度 Youden's J (TPR - FPR) | 0.433 | 0.500 | — | — |

## 待重问条目明细（提示因新规则变动，未复用旧答）

- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=5cb4c7bb60dd,new=3bf569332608)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=5cb4c7bb60dd,new=3bf569332608)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__leave_one_out__r1`: `PENDING_REASK_PROMPT_CHANGED(old=814cfe9f5db8,new=daff0b0bcfd3)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__leave_one_out__r2`: `PENDING_REASK_PROMPT_CHANGED(old=814cfe9f5db8,new=daff0b0bcfd3)`
- `PNEUMONIA_VIRAL_COVID19_PMC7008073__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=00e6aa8dc13a,new=5b02239bd4a8)`
- `PNEUMONIA_VIRAL_COVID19_PMC7008073__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=00e6aa8dc13a,new=5b02239bd4a8)`
- `PNEUMONIA_VIRAL_COVID19_PMC7008073__leave_one_out__r1`: `PENDING_REASK_PROMPT_CHANGED(old=4ed00718f031,new=cc923edd8af9)`
- `PNEUMONIA_VIRAL_COVID19_PMC7008073__leave_one_out__r2`: `PENDING_REASK_PROMPT_CHANGED(old=4ed00718f031,new=cc923edd8af9)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=daadfdb9b6b6,new=045531cf6d6d)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=daadfdb9b6b6,new=045531cf6d6d)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__leave_one_out__r1`: `PENDING_REASK_PROMPT_CHANGED(old=ac566916645b,new=7b8cbfa16e9f)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__leave_one_out__r2`: `PENDING_REASK_PROMPT_CHANGED(old=ac566916645b,new=7b8cbfa16e9f)`
- `NSTI_GROUP_A_STREP_PMC13398231__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=64c52970b5a0,new=dad82d14ad1e)`
- `NSTI_GROUP_A_STREP_PMC13398231__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=64c52970b5a0,new=dad82d14ad1e)`

## 2. 逐例明细（修后 V6 (fix7) 侧）

| Case ID | 条件 | 真病 (`true_leaf`) | V6 判决 | V6 Top-1 (概率) | P(unknown) | 浴缸目标点 (项) | 浴缸 STE (open) | 方向命中 | 对数项 GMFE | 耗时 ms |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `full_deck` | `bacterial_pneumonia` | `identified` | `viral_pneumonia` (98.4%) | 0.0% | 12 (7) | 4.906 | 70.0% | 4.488 | 1119.7 |
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `leave_one_out` | `bacterial_pneumonia` | `identified` | `viral_pneumonia` (98.4%) | 0.0% | 不计(名单外/LOO) | — | — | — | 1035.9 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `full_deck` | `viral_pneumonia` | `split` | `viral_pneumonia` (98.0%) | 9.3% | 43 (9) | 1.788 | 47.8% | 1.196 | 805.2 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `leave_one_out` | `viral_pneumonia` | `expand_list` | `acute_pyelonephritis` (63.7%) | 81.8% | 不计(名单外/LOO) | — | — | — | 950.6 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `full_deck` | `acute_cholangitis` | `expand_list` | `acute_cholangitis` (99.9%) | 6.7% | 35 (12) | 2.475 | 67.6% | 2.377 | 1076.1 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `leave_one_out` | `acute_cholangitis` | `expand_list` | `acute_cholecystitis` (99.9%) | 98.7% | 不计(名单外/LOO) | — | — | — | 886.5 |
| `DILI_AZITHROMYCIN_PMC13578465` | `full_deck` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (89.7%) | 73.8% | 27 (6) | 1.088 | 90.9% | 1.689 | 510.4 |
| `DILI_AZITHROMYCIN_PMC13578465` | `leave_one_out` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (95.0%) | 59.9% | 不计(名单外/LOO) | — | — | — | 363.1 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `full_deck` | `acute_pyelonephritis` | `identified` | `acute_pyelonephritis` (99.6%) | 0.0% | 5 (3) | 3.743 | 60.0% | 1.111 | 737.2 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `leave_one_out` | `acute_pyelonephritis` | `expand_list` | `obstructive_pyelonephritis` (100.0%) | 1.1% | 不计(名单外/LOO) | — | — | — | 570.5 |
| `NSTI_GROUP_A_STREP_PMC13398231` | `full_deck` | `OUT_OF_DECK` | `expand_list` | `obstructive_pyelonephritis` (96.3%) | 94.6% | 不计(名单外/LOO) | — | — | — | 1093.2 |
