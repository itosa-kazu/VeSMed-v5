> **[INCOMPLETE / PENDING REASK] LLM 侧有 10 条提示因新规则变动而待重问（涉及 3 例病例），其余未变条目已按 SHA256 逐字重放；待重问格留空，不可当作完整结果！**

# VeSMed 逐步揭晓对照评测报告（修后 V6 (fix7) vs 直接问大模型）

- 生成时间 (UTC)：`2026-12-13T00:21:05Z`
- V6 变体：`fix7`
- 冻结 V6 校验：`PASS`（`v6_core_sha256=fa34e41abf868f4511578d0ae08471ee5d8a8ec6994296a015e93e3adb6384cd`）
- 修后 V6 (fix7) 组合指纹：`248b3a475338257f721cfeba7157bbd20c0ca043a9da0e029448c7681ecb76c6` （`frozen_bundle=3e5d2a1c0601...` + `v7/v6_fix7.py=1297e5e1de62...`）
- LLM 后端：`partial_replay` | 模型：`gemini-4-neon-high` | 每题重复次数：`2`
- 病例数：`6`（名单内计主项 STE：`5` 例；名单外 `OUT_OF_DECK` 只考拒答） | 提前揭示未来处置：`False`

## 1. 总表

| 指标 | 修后 V6 (fix7) | 直接问大模型（均值） | 大模型两遍自身出入（Noise Floor） | 判定 |
|---|---:|---:|---:|---|
| 主项：共享浴缸化验轨迹误差 STE（仅名单内，越低越好） | 2.724 | 1.066 | 0.166 | INCOMPLETE_PENDING_REASK |
| 主项参考：全词表连续化验 STE（仅名单内） | 2.572 | 1.034 | — | — |
| 主项参考：修后 V6 (fix7) 纯在库条件顺推 STE（仅名单内） | 2.927 | — | — | — |
| 第二项：名单外/删答案正确拒答率 TPR | 83.3% | 66.7% | 翻转率 0.0% | — |
| 第二项：名单内误拒答率 FPR | 40.0% | 0.0% | — | — |
| 第二项：净拒答辨别度 Youden's J (TPR - FPR) | 0.433 | 0.667 | — | — |

## 待重问条目明细（提示因新规则变动，未复用旧答）

- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=5cb4c7bb60dd,new=f010e40b4594)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=5cb4c7bb60dd,new=f010e40b4594)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__leave_one_out__r1`: `PENDING_REASK_PROMPT_CHANGED(old=814cfe9f5db8,new=91d77f0ccf89)`
- `PNEUMONIA_BACTERIAL_CAP_PMC13402538__leave_one_out__r2`: `PENDING_REASK_PROMPT_CHANGED(old=814cfe9f5db8,new=91d77f0ccf89)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=daadfdb9b6b6,new=2ce93981e801)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=daadfdb9b6b6,new=2ce93981e801)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__leave_one_out__r1`: `PENDING_REASK_PROMPT_CHANGED(old=ac566916645b,new=22da156cd349)`
- `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482__leave_one_out__r2`: `PENDING_REASK_PROMPT_CHANGED(old=ac566916645b,new=22da156cd349)`
- `NSTI_GROUP_A_STREP_PMC13398231__full_deck__r1`: `PENDING_REASK_PROMPT_CHANGED(old=64c52970b5a0,new=2efe09677da3)`
- `NSTI_GROUP_A_STREP_PMC13398231__full_deck__r2`: `PENDING_REASK_PROMPT_CHANGED(old=64c52970b5a0,new=2efe09677da3)`

## 2. 逐例明细（修后 V6 (fix7) 侧）

| Case ID | 条件 | 真病 (`true_leaf`) | V6 判决 | V6 Top-1 (概率) | P(unknown) | 浴缸目标点 (项) | 浴缸 STE (open) | 方向命中 | 对数项 GMFE | 耗时 ms |
|---|---|---|---|---|---:|---|---:|---:|---:|---:|
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `full_deck` | `bacterial_pneumonia` | `identified` | `viral_pneumonia` (98.4%) | 0.0% | 12 (7) | 4.906 | 70.0% | 4.488 | 1071.8 |
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` | `leave_one_out` | `bacterial_pneumonia` | `identified` | `viral_pneumonia` (98.4%) | 0.0% | 不计(名单外/LOO) | — | — | — | 964.3 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `full_deck` | `viral_pneumonia` | `split` | `viral_pneumonia` (98.0%) | 9.3% | 43 (9) | 1.392 | 43.5% | 1.307 | 814.2 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` | `leave_one_out` | `viral_pneumonia` | `expand_list` | `acute_pyelonephritis` (63.7%) | 81.8% | 不计(名单外/LOO) | — | — | — | 966.2 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `full_deck` | `acute_cholangitis` | `expand_list` | `acute_cholangitis` (99.9%) | 6.7% | 35 (12) | 2.494 | 67.6% | 2.377 | 1192.2 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` | `leave_one_out` | `acute_cholangitis` | `expand_list` | `acute_cholecystitis` (99.9%) | 98.7% | 不计(名单外/LOO) | — | — | — | 952.3 |
| `DILI_AZITHROMYCIN_PMC13578465` | `full_deck` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (89.7%) | 73.8% | 27 (6) | 1.088 | 90.9% | 1.689 | 528.8 |
| `DILI_AZITHROMYCIN_PMC13578465` | `leave_one_out` | `dili_hepatocellular` | `expand_list` | `dili_cholestatic` (95.0%) | 59.9% | 不计(名单外/LOO) | — | — | — | 385.6 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `full_deck` | `acute_pyelonephritis` | `identified` | `acute_pyelonephritis` (99.6%) | 0.0% | 5 (3) | 3.743 | 60.0% | 1.111 | 853.1 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` | `leave_one_out` | `acute_pyelonephritis` | `expand_list` | `obstructive_pyelonephritis` (100.0%) | 1.1% | 不计(名单外/LOO) | — | — | — | 640.9 |
| `NSTI_GROUP_A_STREP_PMC13398231` | `full_deck` | `OUT_OF_DECK` | `expand_list` | `obstructive_pyelonephritis` (96.3%) | 94.6% | 不计(名单外/LOO) | — | — | — | 1270.7 |
