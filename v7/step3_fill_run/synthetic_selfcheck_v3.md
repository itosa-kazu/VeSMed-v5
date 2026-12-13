# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T06:00:54Z`
- 块包指纹 (`bundle_sha256`)：`42d5e32854446fc099f2d1fecc2b0b5195e3c26729be5c3397600d33b1017377`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`0/9`**（假加冕：`1/9`）
- 删去真病父组拒答：**`1/9`**（假加冕：`0/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`bacterial_pneumonia`, p_unk=0.000) | 208.9 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`bacterial_pneumonia`, p_unk=0.000) | 156.9 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`bacterial_pneumonia`, p_unk=0.000) | 165.6 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 167.7 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 157.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 192.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 196.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 183.8 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 191.6 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -67.45 | -221.19 | +151.03 | +135.98 / +2.03 | +13.83 / +1.89 | 0.00 | 0.00 | 1.0000 | +151.03 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `bacterial_pneumonia` | -129.61 | -221.19 | +88.32 | +101.73 / +3.85 | -3.67 / -10.33 | 13.74 | 15.02 | 0.9266 | +64.56 | 0.0000 | `split` |
| `acute_cholangitis` (mild) | loo_parent | `bacterial_pneumonia` | -129.61 | -221.19 | +88.32 | +101.73 / +3.85 | -3.67 / -10.33 | 13.74 | 15.02 | 0.9266 | +64.56 | 0.0000 | `split` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -67.60 | -337.58 | +267.04 | +236.77 / +0.82 | +30.62 / +1.78 | 0.00 | 0.00 | 1.0000 | +267.04 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `bacterial_pneumonia` | -167.94 | -337.58 | +166.25 | +185.22 / +2.25 | -1.70 / -16.14 | 21.90 | 21.65 | 0.0001 | +127.70 | 0.0000 | `split` |
| `acute_cholangitis` (moderate) | loo_parent | `bacterial_pneumonia` | -167.94 | -337.58 | +166.25 | +185.22 / +2.25 | -1.70 / -16.14 | 21.90 | 21.65 | 0.0001 | +127.70 | 0.0000 | `split` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -66.52 | -357.41 | +287.95 | +255.99 / +0.99 | +32.14 / +1.78 | 0.00 | 0.00 | 1.0000 | +287.95 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -194.35 | -357.41 | +160.24 | +181.54 / -0.66 | -1.68 / -16.14 | 24.79 | 21.88 | 0.0000 | +118.57 | 0.0000 | `split` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -194.35 | -357.41 | +160.24 | +181.54 / -0.66 | -1.68 / -16.14 | 24.79 | 21.88 | 0.0000 | +118.57 | 0.0000 | `split` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -67.73 | -130.31 | +59.97 | +47.43 / +3.88 | +9.04 / +2.22 | 0.00 | 0.00 | 1.0000 | +59.97 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -90.97 | -130.31 | +35.77 | +34.58 / +1.34 | +3.20 / +0.23 | 2.42 | 5.67 | 1.0000 | +32.68 | 0.0000 | `split` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -135.99 | -130.31 | -8.91 | +0.41 / +0.41 | -1.04 / -5.46 | 6.57 | 28.68 | 0.0000 | -39.16 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -67.58 | -187.66 | +117.39 | +98.97 / +1.31 | +17.85 / +1.95 | 0.00 | 0.00 | 1.0000 | +117.39 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -95.95 | -187.66 | +88.28 | +86.28 / +2.86 | +7.75 / -5.18 | 7.91 | 7.25 | 1.0000 | +78.12 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -133.69 | -187.66 | +50.68 | +66.50 / +0.11 | -0.73 / -11.91 | 19.14 | 14.92 | 0.5795 | +21.62 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -68.90 | -260.07 | +188.33 | +162.49 / +0.86 | +25.97 / +1.86 | 0.00 | 0.00 | 1.0000 | +188.33 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -107.54 | -260.07 | +149.45 | +143.37 / +1.90 | +11.83 / -4.56 | 7.91 | 14.10 | 0.9991 | +132.44 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -161.22 | -260.07 | +95.60 | +120.71 / -2.07 | -7.21 / -12.57 | 24.07 | 31.07 | 0.0007 | +45.45 | 0.0000 | `split` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -68.37 | -178.22 | +106.74 | +96.97 / +2.08 | +8.85 / +1.96 | 0.00 | 0.00 | 1.0000 | +106.74 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -90.44 | -178.22 | +84.58 | +81.38 / +4.38 | +4.20 / -2.17 | 3.88 | 2.45 | 1.0000 | +83.26 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -128.76 | -178.22 | +46.32 | +54.74 / -0.63 | -1.04 / -3.61 | 7.48 | 12.57 | 0.2367 | +31.28 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -68.91 | -245.82 | +173.53 | +149.15 / +1.23 | +24.64 / +1.89 | 0.00 | 0.00 | 1.0000 | +173.53 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -109.37 | -245.82 | +133.44 | +123.00 / +3.75 | +14.12 / -4.42 | 7.74 | 4.52 | 1.0000 | +126.18 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -160.68 | -245.82 | +82.33 | +98.72 / -1.86 | -0.73 / -11.00 | 25.68 | 10.61 | 0.9397 | +51.04 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -68.68 | -320.93 | +248.83 | +217.85 / +0.45 | +32.06 / +1.89 | 0.00 | 0.00 | 1.0000 | +248.83 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -135.83 | -320.93 | +182.29 | +172.52 / +1.43 | +16.91 / -5.76 | 13.02 | 4.52 | 0.9914 | +169.75 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -192.24 | -320.93 | +125.65 | +150.55 / -5.19 | -5.37 / -11.30 | 31.57 | 26.78 | 0.1402 | +72.30 | 0.0000 | `split` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `pao2_fio2_ratio`(-2.29, U=0.00, C=2.02), `oxygen_saturation`(-2.21, U=0.00, C=2.02), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+14.09, in=1), `glasgow_coma_scale`(+11.60, in=1), `prothrombin_time_inr`(+9.44, in=1), `blood_urea_nitrogen`(+7.69, in=1), `serum_creatinine`(+6.63, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `pao2_fio2_ratio`(-2.29, U=0.00, C=2.02), `oxygen_saturation`(-2.21, U=0.00, C=2.02), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+14.09, in=1), `glasgow_coma_scale`(+11.60, in=1), `prothrombin_time_inr`(+9.44, in=1), `blood_urea_nitrogen`(+7.69, in=1), `serum_creatinine`(+6.63, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`cough`(-2.50, U=0.00, C=3.00), `jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `crackles`(-2.30, U=0.00, C=2.77), `pao2_fio2_ratio`(-2.30, U=0.00, C=2.02)
  - Top-5 支持项：`prothrombin_time_seconds`(+30.99, in=1), `glasgow_coma_scale`(+27.88, in=1), `prothrombin_time_inr`(+20.58, in=1), `blood_urea_nitrogen`(+14.68, in=1), `serum_creatinine`(+14.31, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`cough`(-2.50, U=0.00, C=3.00), `jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `crackles`(-2.30, U=0.00, C=2.77), `pao2_fio2_ratio`(-2.30, U=0.00, C=2.02)
  - Top-5 支持项：`prothrombin_time_seconds`(+30.99, in=1), `glasgow_coma_scale`(+27.88, in=1), `prothrombin_time_inr`(+20.58, in=1), `blood_urea_nitrogen`(+14.68, in=1), `serum_creatinine`(+14.31, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`cough`(-2.50, U=0.00, C=3.00), `jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `crackles`(-2.30, U=0.00, C=2.77), `pao2_fio2_ratio`(-2.30, U=0.00, C=2.02)
  - Top-5 支持项：`prothrombin_time_seconds`(+39.29, in=1), `prothrombin_time_inr`(+26.01, in=1), `glasgow_coma_scale`(+20.20, in=1), `blood_urea_nitrogen`(+18.46, in=1), `serum_creatinine`(+16.91, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`cough`(-2.50, U=0.00, C=3.00), `jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `crackles`(-2.30, U=0.00, C=2.77), `pao2_fio2_ratio`(-2.30, U=0.00, C=2.02)
  - Top-5 支持项：`prothrombin_time_seconds`(+39.29, in=1), `prothrombin_time_inr`(+26.01, in=1), `glasgow_coma_scale`(+20.20, in=1), `blood_urea_nitrogen`(+18.46, in=1), `serum_creatinine`(+16.91, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`prothrombin_time_seconds`(-2.65, U=0.00, C=2.47), `prothrombin_time_inr`(-2.51, U=0.00, C=2.47), `pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `serum_ast`(-2.29, U=0.00, C=2.02), `purulent_sputum`(-2.08, U=2.42, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+5.97, in=1), `respiratory_rate`(+4.27, in=1), `body_temperature`(+3.17, in=1), `serum_crp`(+2.57, in=1), `heart_rate`(+2.30, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_sodium`(-2.40, U=0.00, C=2.42), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_creatine_kinase`(-1.58, U=0.00, C=1.57), `serum_ast`(-1.24, U=0.00, C=1.25), `diarrhea`(-0.53, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+4.17, in=1), `body_temperature`(+3.62, in=1), `glasgow_coma_scale`(+3.20, in=1), `heart_rate`(+3.16, in=1), `serum_crp`(+2.83, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.47, U=3.07, C=0.00), `pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `serum_ast`(-2.23, U=0.00, C=2.02), `decreased_breath_sounds`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+14.29, in=1), `blood_urea_nitrogen`(+5.99, in=1), `prothrombin_time_seconds`(+5.17, in=1), `respiratory_rate`(+4.80, in=1), `serum_creatinine`(+4.52, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_sodium`(-2.64, U=0.00, C=2.69), `pleuritic_chest_pain`(-2.47, U=3.07, C=0.00), `decreased_breath_sounds`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_creatine_kinase`(-1.97, U=0.00, C=1.97)
  - Top-5 支持项：`glasgow_coma_scale`(+15.49, in=1), `prothrombin_time_seconds`(+7.19, in=1), `blood_urea_nitrogen`(+6.06, in=1), `respiratory_rate`(+5.94, in=1), `prothrombin_time_inr`(+4.87, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`right_upper_quadrant_tenderness`(-2.79, U=0.00, C=3.00), `biliary_duct_dilation`(-2.79, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.79, U=0.00, C=3.00), `jaundice`(-2.75, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.47, U=3.07, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+23.44, in=1), `prothrombin_time_seconds`(+14.65, in=1), `blood_urea_nitrogen`(+11.34, in=1), `serum_creatinine`(+11.02, in=1), `prothrombin_time_inr`(+10.36, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_sodium`(-3.86, U=0.00, C=3.50), `serum_creatine_kinase`(-3.69, U=0.00, C=3.50), `pleuritic_chest_pain`(-2.47, U=3.07, C=0.00), `decreased_breath_sounds`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+25.88, in=1), `prothrombin_time_seconds`(+17.76, in=1), `prothrombin_time_inr`(+12.24, in=1), `blood_urea_nitrogen`(+11.12, in=1), `serum_creatinine`(+10.63, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.08, U=2.42, C=0.00), `serum_bilirubin_direct`(-1.91, U=0.00, C=1.75), `serum_gamma_glutamyl_transferase`(-1.66, U=0.00, C=1.74), `biliary_duct_dilation`(-1.60, U=0.00, C=1.78), `serum_bilirubin_total`(-1.58, U=0.00, C=1.65)
  - Top-5 支持项：`glasgow_coma_scale`(+15.81, in=1), `respiratory_rate`(+5.58, in=1), `blood_urea_nitrogen`(+4.15, in=1), `body_temperature`(+4.00, in=1), `heart_rate`(+3.49, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-1.53, U=0.00, C=1.70), `diarrhea`(-1.34, U=1.46, C=0.00), `decreased_breath_sounds`(-0.70, U=0.00, C=0.75), `pleuritic_chest_pain`(-0.58, U=0.00, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+17.78, in=1), `respiratory_rate`(+5.97, in=1), `prothrombin_time_seconds`(+5.89, in=1), `blood_urea_nitrogen`(+4.51, in=1), `body_temperature`(+3.83, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `ground_glass_opacity`(-2.08, U=2.42, C=0.00), `pulmonary_infiltrate`(-2.08, U=2.42, C=0.00), `serum_bilirubin_direct`(-1.75, U=0.00, C=1.75), `crackles`(-1.61, U=1.80, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+13.44, in=1), `glasgow_coma_scale`(+12.17, in=1), `prothrombin_time_inr`(+8.93, in=1), `blood_urea_nitrogen`(+7.60, in=1), `serum_creatinine`(+6.64, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-1.91, U=0.00, C=2.19), `diarrhea`(-1.34, U=1.46, C=0.00), `myalgia`(-1.34, U=1.46, C=0.00), `decreased_breath_sounds`(-1.19, U=0.00, C=1.29)
  - Top-5 支持项：`glasgow_coma_scale`(+22.09, in=1), `prothrombin_time_seconds`(+13.26, in=1), `prothrombin_time_inr`(+8.80, in=1), `blood_urea_nitrogen`(+7.18, in=1), `respiratory_rate`(+6.02, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`right_upper_quadrant_tenderness`(-2.79, U=0.00, C=3.00), `biliary_duct_dilation`(-2.79, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.79, U=0.00, C=3.00), `jaundice`(-2.75, U=0.00, C=3.00), `pulmonary_consolidation`(-2.47, U=3.07, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+28.48, in=1), `prothrombin_time_inr`(+18.92, in=1), `blood_urea_nitrogen`(+14.65, in=1), `glasgow_coma_scale`(+13.72, in=1), `serum_creatinine`(+12.81, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.08, U=2.42, C=0.00), `purulent_sputum`(-1.91, U=0.00, C=2.19), `serum_creatine_kinase`(-1.48, U=4.50, C=0.00), `abdominal_pain`(-1.34, U=1.46, C=0.00), `diarrhea`(-1.34, U=1.46, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+26.58, in=1), `glasgow_coma_scale`(+20.44, in=1), `prothrombin_time_inr`(+17.77, in=1), `blood_urea_nitrogen`(+14.15, in=1), `serum_creatinine`(+12.67, in=1)
