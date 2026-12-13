# VeSMed Step 2 第三段：6 例练习集四线逐例并排评测报告

- 生成时间 (UTC)：`2026-12-13T12:16:50Z`
- V7 冻结块包指纹 (`v7/blocks/manifest.json`)：`aa01202c4a751b688f034a49d1127aa4d2fda1cbc561ed7366df58cfd2bfa0df`
- 冻结 V6 清单指纹 (`v7/frozen_v6_manifest.json`)：`3e5d2a1c060142e1a9397f047f2655e31d5ec956c796cd60665dae157a1bfbfb`
- 三张试水卡：`acute_cholangitis, bacterial_pneumonia, legionella_pneumonia`
- 四线共同名单内病例（计入三卡主项 STE）：`CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482, PNEUMONIA_BACTERIAL_CAP_PMC13402538`

## 主项汇总（`causal_cutoff`：截止日后治疗未揭晓；晚出结果按回报日延迟；名单外只考拒答）

| 评测线 | 主项 STE 病例数 | 主项 STE（各线名单内） | 共同 2 例 STE（三卡子集） | 名单内叶 Top-1 | 拒答 TPR（名单外+LOO） | 误拒 FPR（名单内） | Youden's J | 假加冕 |
|---|---:|---:|---:|---|---:|---:|---:|---|
| 新架构 V7（3 卡 + 都不像） | 2 | 3.194 | 3.194 | 1/2 | 0.667 (4/6) | 0.000 (0/2) | 0.667 | 2/6 |
| 冻结 V6（10 卡，正式底） | 5 | 2.725 | 3.702 | 3/5 | 0.833 (5/6) | 0.400 (2/5) | 0.433 | 1/6 |
| 冻结 V6（同 3 卡对照） | 2 | 3.058 | 3.058 | 1/2 | 0.833 (5/6) | 0.500 (1/2) | 0.333 | 1/6 |
| 直接问 Gemini（10 卡离线重放） | 5 | 1.486 | 2.115 | 4/5 | 0.667 (4/6) | 0.000 (0/5) | 0.667 | 0/6 |

- V7 平均每例用时：粗筛 `0.5093 ms` | 细算 `173.1383 ms` | 总计 `175.7177 ms`
- 直接问 Gemini 两遍自身出入（Noise Floor）：`0.191`（来源：`v7/step2_fix7_run/fix7_causal_live/raw_llm_responses.jsonl`）

## 逐例四线并排表（`causal_cutoff` 主项）

| 病例 ID（真病） | 算主项 STE？（V7&V6-3 / V6-10&LLM） | 新架构 V7 (3卡)：首选 / 判决 / STE | 冻结 V6 (10卡)：首选 / 判决 / STE | 冻结 V6 (同3卡)：首选 / 判决 / STE | 直接问 Gemini (重放)：首选 / 判决 / STE | V7 耗时 (粗/细/总 ms) |
|---|---|---|---|---|---|---|
| `PNEUMONIA_BACTERIAL_CAP_PMC13402538` (細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical); `bacterial_pneumonia`) | 是 / 是 | `legionella_pneumonia` / `identified` (p_unk=0.00) / 3.646 | `viral_pneumonia` / `identified` (p_unk=0.00) / 4.916 | `legionella_pneumonia` / `identified` (p_unk=0.00) / 3.551 | `legionella_pneumonia,legionella_pneumonia` (rej=0.00) / 2.337 | 0.6 / 185.2 / 188.2 |
| `PNEUMONIA_VIRAL_COVID19_PMC7008073` (ウイルス性肺炎（COVID-19肺炎） / Viral pneumonia (COVID-19); `viral_pneumonia`) | 否(OOD) / 是 | `legionella_pneumonia` / `identified` (p_unk=0.01) / — | `viral_pneumonia` / `split` (p_unk=0.09) / 1.392 | `legionella_pneumonia` / `expand_list` (p_unk=0.98) / — | `viral_pneumonia,viral_pneumonia` (rej=0.00) / 1.481 | 0.5 / 179.9 / 182.6 |
| `CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482` (急性胆管炎（総胆管結石） / Acute cholangitis (choledocholithiasis); `acute_cholangitis`) | 是 / 是 | `acute_cholangitis` / `split` (p_unk=0.00) / 2.742 | `acute_cholangitis` / `expand_list` (p_unk=0.07) / 2.488 | `acute_cholangitis` / `expand_list` (p_unk=0.01) / 2.565 | `acute_cholangitis,acute_cholangitis` (rej=0.00) / 1.893 | 0.6 / 229.0 / 232.2 |
| `DILI_AZITHROMYCIN_PMC13578465` (肝細胞障害型薬物性肝障害 / Hepatocellular drug-induced liver injury; `dili_hepatocellular`) | 否(OOD) / 是 | `legionella_pneumonia` / `expand_list` (p_unk=0.20) / — | `dili_cholestatic` / `expand_list` (p_unk=0.74) / 1.088 | `acute_cholangitis` / `expand_list` (p_unk=0.86) / — | `dili_hepatocellular,dili_hepatocellular` (rej=0.00) / 0.771 | 0.3 / 162.7 / 164.3 |
| `PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164` (非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis; `acute_pyelonephritis`) | 否(OOD) / 是 | `bacterial_pneumonia` / `expand_list` (p_unk=1.00) / — | `acute_pyelonephritis` / `identified` (p_unk=0.00) / 3.743 | `bacterial_pneumonia` / `expand_list` (p_unk=0.99) / — | `acute_pyelonephritis,acute_pyelonephritis` (rej=0.00) / 0.946 | 0.3 / 113.1 / 114.8 |
| `NSTI_GROUP_A_STREP_PMC13398231` (壊死性軟部組織感染症（A群レンサ球菌） / Group A streptococcal NSTI [OUT-OF-DECK]; `OUT_OF_DECK`) | 否(OOD) / 否(OOD) | `legionella_pneumonia` / `expand_list` (p_unk=1.00) / — | `obstructive_pyelonephritis` / `expand_list` (p_unk=0.90) / — | `acute_cholangitis` / `expand_list` (p_unk=0.98) / — | `none_fit,none_fit` (rej=1.00) / — | 0.8 / 168.9 / 172.1 |

## 参考表（`reveal_future_actions`：给了截止日后治疗，仅作参考对照）

| 评测线 | 主项 STE（各线名单内） | 共同 2 例 STE（三卡子集） |
|---|---:|---:|
| 新架构 V7（3 卡） | 3.194 | 3.194 |
| 冻结 V6（10 卡） | 2.801 | 3.692 |
| 冻结 V6（同 3 卡） | 3.052 | 3.052 |
