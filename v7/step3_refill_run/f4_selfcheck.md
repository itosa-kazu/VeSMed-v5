# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:34:18Z`
- 块包指纹 (`bundle_sha256`)：`59f369144edb2a8c1dba42bfc92755cff6d34ceaa1b7034062118d3a07d6c988`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`4/9`）
- 删去真病父组拒答：**`6/9`**（假加冕：`1/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=0.100) | `expand_list` (`bacterial_pneumonia`, p_unk=0.100) | 190.6 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 220.3 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 194.7 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.022) | 156.2 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 157.8 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 217.1 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 182.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 170.2 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 214.1 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.71 | -129.44 | +50.16 | +34.25 / +5.27 | +10.21 / +2.15 | 0.00 | 0.00 | 1.0000 | +50.16 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `bacterial_pneumonia` | -114.40 | -129.44 | +12.52 | +12.99 / +7.27 | +1.94 / -8.00 | 13.90 | 2.21 | 1.0000 | +1.41 | 0.0995 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `bacterial_pneumonia` | -114.40 | -129.44 | +12.52 | +12.99 / +7.27 | +1.94 / -8.00 | 13.90 | 2.21 | 1.0000 | +1.41 | 0.0995 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -83.86 | -160.54 | +74.12 | +50.19 / +4.20 | +18.76 / +2.45 | 0.00 | 0.00 | 1.0000 | +74.12 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -152.59 | -160.54 | +5.10 | +17.65 / +5.02 | +1.28 / -17.09 | 22.70 | 6.66 | 0.8853 | -19.26 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -152.59 | -160.54 | +5.10 | +17.65 / +5.02 | +1.28 / -17.09 | 22.70 | 6.66 | 0.8853 | -19.26 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -121.64 | -221.85 | +97.31 | +64.12 / +2.30 | +29.61 / +3.08 | 0.00 | 0.00 | 1.0000 | +97.31 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -195.60 | -221.85 | +23.37 | +41.03 / -0.76 | +1.03 / -16.15 | 23.70 | 18.94 | 0.8119 | -14.27 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -195.60 | -221.85 | +23.37 | +41.03 / -0.76 | +1.03 / -16.15 | 23.70 | 18.94 | 0.8119 | -14.27 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -73.14 | -105.34 | +29.65 | +27.04 / -0.96 | +3.97 / +1.38 | 0.00 | 0.00 | 1.0000 | +29.65 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -83.87 | -105.34 | +18.09 | +19.24 / -1.41 | +1.55 / +1.32 | 0.00 | 4.28 | 1.0000 | +18.09 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -95.62 | -105.34 | +7.58 | +8.40 / -1.86 | +2.15 / +0.27 | 0.00 | 10.16 | 0.3530 | +2.41 | 0.0219 | `split` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -81.36 | -150.42 | +66.50 | +48.99 / +4.90 | +11.42 / +2.73 | 0.00 | 0.00 | 1.0000 | +66.50 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -102.57 | -150.42 | +44.72 | +40.51 / +2.08 | +3.61 / +0.64 | 2.62 | 4.26 | 1.0000 | +42.83 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -133.76 | -150.42 | +14.17 | +17.51 / +3.85 | +0.57 / -6.28 | 19.62 | 8.79 | 0.9238 | -9.23 | 0.9996 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -114.62 | -209.34 | +91.81 | +63.64 / +3.03 | +24.64 / +2.32 | 0.00 | 0.00 | 1.0000 | +91.81 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -153.93 | -209.34 | +51.83 | +49.19 / +1.26 | +10.35 / -6.48 | 11.16 | 10.64 | 0.9999 | +35.02 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -189.72 | -209.34 | +17.00 | +36.60 / +2.09 | -6.67 / -13.50 | 17.66 | 33.04 | 0.0000 | -28.70 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -77.47 | -118.35 | +37.76 | +36.15 / -0.32 | +3.01 / +1.29 | 0.00 | 0.00 | 1.0000 | +37.76 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -86.62 | -118.35 | +29.05 | +24.65 / +3.02 | +2.33 / +0.98 | 0.00 | 0.00 | 1.0000 | +29.05 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -102.72 | -118.35 | +13.15 | +13.44 / +0.15 | +1.00 / +0.28 | 0.00 | 5.78 | 0.8269 | +12.37 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -81.31 | -150.88 | +66.33 | +56.66 / +2.11 | +7.00 / +2.75 | 0.00 | 0.00 | 1.0000 | +66.33 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -104.47 | -150.88 | +43.65 | +41.34 / +5.46 | +1.38 / -2.82 | 5.48 | 1.41 | 1.0000 | +41.75 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -128.55 | -150.88 | +19.96 | +19.72 / +4.59 | +0.35 / -3.37 | 13.89 | 3.70 | 0.9609 | +7.37 | 0.0002 | `split` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -104.33 | -206.01 | +98.11 | +75.31 / +1.81 | +21.06 / +2.40 | 0.00 | 0.00 | 1.0000 | +98.11 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -139.97 | -206.01 | +63.35 | +58.82 / -0.81 | +11.74 / -4.81 | 11.54 | 3.13 | 1.0000 | +53.68 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -193.06 | -206.01 | +9.66 | +37.37 / -3.64 | -8.97 / -12.92 | 25.16 | 27.94 | 0.0000 | -38.43 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.0995]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-0.92, U=0.00, C=0.92)
  - Top-5 支持项：`heart_rate`(+2.31, in=1), `body_temperature`(+2.02, in=1), `serum_crp`(+1.69, in=1), `fever_history`(+1.67, in=1), `respiratory_rate`(+1.62, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.0995]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-0.92, U=0.00, C=0.92)
  - Top-5 支持项：`heart_rate`(+2.31, in=1), `body_temperature`(+2.02, in=1), `serum_crp`(+1.69, in=1), `fever_history`(+1.67, in=1), `respiratory_rate`(+1.62, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.42, in=1), `body_temperature`(+1.83, in=1), `fever_history`(+1.83, in=1), `serum_lactate`(+1.72, in=1), `d_dimer`(+1.69, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.42, in=1), `body_temperature`(+1.83, in=1), `fever_history`(+1.83, in=1), `serum_lactate`(+1.72, in=1), `d_dimer`(+1.69, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.52, U=0.00, C=3.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.56, in=1), `glasgow_coma_scale`(+3.19, in=1), `respiratory_rate`(+2.86, in=1), `serum_bicarbonate`(+2.69, in=1), `arterial_ph`(+2.57, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.52, U=0.00, C=3.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.56, in=1), `glasgow_coma_scale`(+3.19, in=1), `respiratory_rate`(+2.86, in=1), `serum_bicarbonate`(+2.69, in=1), `arterial_ph`(+2.57, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0219]**
  - Top-5 反对项：`serum_ast`(-2.32, U=0.00, C=2.02), `serum_bilirubin_direct`(-1.98, U=0.00, C=1.75), `serum_bilirubin_total`(-1.79, U=0.00, C=1.75), `serum_alt`(-1.40, U=0.00, C=1.42), `serum_lactate`(-1.27, U=0.00, C=1.25)
  - Top-5 支持项：`body_temperature`(+3.54, in=1), `respiratory_rate`(+3.14, in=1), `heart_rate`(+2.74, in=1), `serum_crp`(+2.59, in=1), `chills_rigors`(+2.02, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`glasgow_coma_scale`(-1.46, U=0.00, C=1.44), `serum_sodium`(-1.13, U=0.00, C=1.10), `serum_creatine_kinase`(-0.97, U=0.00, C=0.94), `serum_ast`(-0.81, U=0.00, C=0.80), `serum_alt`(-0.40, U=0.00, C=0.00)
  - Top-5 支持项：`body_temperature`(+3.53, in=1), `respiratory_rate`(+3.51, in=1), `heart_rate`(+2.87, in=1), `serum_crp`(+2.85, in=1), `pao2_fio2_ratio`(+1.81, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.9996]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.64, U=4.50, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `pao2_fio2_ratio`(-1.43, U=2.52, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.38, in=1), `serum_lactate`(+2.16, in=1), `prothrombin_time_inr`(+1.87, in=1), `heart_rate`(+1.72, in=1), `body_temperature`(+1.64, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-2.21, U=2.62, C=0.00), `serum_creatine_kinase`(-1.26, U=0.00, C=1.26), `serum_sodium`(-1.21, U=0.00, C=1.22), `ground_glass_opacity`(-0.92, U=0.00, C=0.98), `serum_ast`(-0.66, U=0.00, C=0.67)
  - Top-5 支持项：`respiratory_rate`(+3.54, in=1), `serum_lactate`(+3.27, in=1), `prothrombin_time_seconds`(+2.38, in=1), `glasgow_coma_scale`(+2.23, in=1), `d_dimer`(+2.08, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.72, U=0.00, C=3.00)
  - Top-5 支持项：`serum_lactate`(+3.76, in=1), `respiratory_rate`(+3.48, in=1), `serum_bicarbonate`(+2.81, in=1), `arterial_ph`(+2.77, in=1), `d_dimer`(+2.24, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.19, U=0.00, C=3.50), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `blood_culture_positivity`(-2.21, U=2.62, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+4.04, in=1), `respiratory_rate`(+3.56, in=1), `serum_lactate`(+2.60, in=1), `prothrombin_time_seconds`(+2.20, in=1), `serum_ldh`(+2.18, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`serum_bilirubin_direct`(-1.94, U=0.00, C=1.75), `serum_bilirubin_total`(-1.55, U=0.00, C=1.61), `serum_gamma_glutamyl_transferase`(-0.94, U=0.00, C=0.94), `biliary_duct_dilation`(-0.68, U=0.00, C=0.72), `serum_alkaline_phosphatase`(-0.54, U=0.00, C=0.00)
  - Top-5 支持项：`body_temperature`(+4.20, in=1), `respiratory_rate`(+3.44, in=1), `serum_crp`(+2.91, in=1), `fever_history`(+1.85, in=1), `serum_glucose`(+1.74, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-0.52, U=0.00, C=0.00), `pulmonary_consolidation`(-0.39, U=0.00, C=0.00), `serum_albumin`(-0.30, U=0.00, C=0.00), `platelet_count`(-0.21, U=0.00, C=0.00), `serum_potassium`(-0.15, U=0.00, C=0.00)
  - Top-5 支持项：`body_temperature`(+4.09, in=1), `respiratory_rate`(+3.92, in=1), `serum_crp`(+3.08, in=1), `fever_history`(+2.09, in=1), `pao2_fio2_ratio`(+2.00, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0002]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.64, U=4.50, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00), `serum_bilirubin_direct`(-1.46, U=0.00, C=1.63), `pao2_fio2_ratio`(-1.39, U=2.27, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.01, in=1), `heart_rate`(+2.69, in=1), `prothrombin_time_seconds`(+2.05, in=1), `body_temperature`(+1.93, in=1), `prothrombin_time_inr`(+1.77, in=0)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00), `purulent_sputum`(-1.29, U=0.00, C=1.41), `headache`(-1.13, U=1.22, C=0.00), `serum_creatine_kinase`(-0.42, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.52, in=1), `serum_lactate`(+3.14, in=1), `glasgow_coma_scale`(+3.00, in=1), `prothrombin_time_seconds`(+2.52, in=1), `body_temperature`(+2.29, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.49, in=1), `serum_lactate`(+3.01, in=1), `arterial_ph`(+2.79, in=1), `heart_rate`(+2.76, in=1), `serum_bicarbonate`(+2.73, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.49, U=4.41, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.84, U=0.00, C=2.08), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.64, in=1), `respiratory_rate`(+3.51, in=1), `serum_lactate`(+3.29, in=1), `arterial_ph`(+2.66, in=1), `serum_bicarbonate`(+2.60, in=1)
