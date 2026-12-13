# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:59:16Z`
- 块包指纹 (`bundle_sha256`)：`1e4b187626607596f2d18434f3859221bd9517749042445135a0387a51387775`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`3/9`）
- 删去真病父组拒答：**`8/9`**（假加冕：`1/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=0.062) | `expand_list` (`legionella_pneumonia`, p_unk=0.062) | 312.1 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 293.9 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=0.999) | `expand_list` (`bacterial_pneumonia`, p_unk=0.999) | 313.5 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.989) | 319.5 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 300.9 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 309.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (0.980 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 290.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 307.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 306.0 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.84 | -121.22 | +41.82 | +24.18 / +5.70 | +11.35 / +2.14 | 0.00 | 0.00 | 1.0000 | +41.82 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `legionella_pneumonia` | -106.61 | -121.22 | +11.58 | +10.59 / +7.90 | +2.54 / -7.43 | 11.26 | 3.31 | 1.0000 | +2.01 | 0.0624 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `legionella_pneumonia` | -106.61 | -121.22 | +11.58 | +10.59 / +7.90 | +2.54 / -7.43 | 11.26 | 3.31 | 1.0000 | +2.01 | 0.0624 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -81.43 | -152.69 | +68.69 | +44.72 / +5.63 | +17.36 / +2.46 | 0.00 | 0.00 | 1.0000 | +68.69 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -142.48 | -152.69 | +7.16 | +12.13 / +8.18 | +3.83 / -15.02 | 19.85 | 3.92 | 0.9936 | -11.61 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -142.48 | -152.69 | +7.16 | +12.13 / +8.18 | +3.83 / -15.02 | 19.85 | 3.92 | 0.9936 | -11.61 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -115.51 | -214.13 | +95.56 | +63.12 / +2.41 | +29.74 / +2.25 | 0.00 | 0.00 | 1.0000 | +95.56 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -183.72 | -214.13 | +27.33 | +47.51 / -0.90 | -1.44 / -15.86 | 23.21 | 17.25 | 1.0000 | -8.13 | 0.9994 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -183.72 | -214.13 | +27.33 | +47.51 / -0.90 | -1.44 / -15.86 | 23.21 | 17.25 | 1.0000 | -8.13 | 0.9994 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -74.05 | -111.83 | +35.39 | +20.40 / +5.20 | +9.06 / +2.29 | 0.00 | 0.00 | 1.0000 | +35.39 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -86.58 | -111.83 | +22.49 | +17.86 / +2.31 | +3.89 / +0.37 | 2.42 | 1.97 | 1.0000 | +22.49 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -104.07 | -111.83 | +5.26 | +9.11 / +1.49 | +0.89 / -4.56 | 6.57 | 9.60 | 0.9891 | -5.91 | 0.9893 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -84.39 | -151.96 | +64.97 | +42.64 / +5.24 | +16.09 / +2.59 | 0.00 | 0.00 | 1.0000 | +64.97 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -109.31 | -151.96 | +39.44 | +29.08 / +6.71 | +8.15 / -2.30 | 5.25 | 7.51 | 1.0000 | +31.68 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -141.21 | -151.96 | +8.11 | +8.73 / +9.70 | +0.65 / -9.35 | 19.47 | 7.16 | 0.8335 | -13.52 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -110.56 | -202.17 | +88.69 | +59.11 / +3.55 | +25.60 / +2.25 | 0.00 | 0.00 | 1.0000 | +88.69 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -146.98 | -202.17 | +52.03 | +48.08 / +1.34 | +12.28 / -7.62 | 11.16 | 12.19 | 1.0000 | +33.67 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -175.40 | -202.17 | +24.15 | +40.77 / +2.21 | -3.81 / -13.50 | 17.66 | 28.65 | 0.1572 | -17.16 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -74.55 | -110.81 | +33.35 | +26.00 / +4.08 | +3.18 / +2.20 | 0.00 | 0.00 | 1.0000 | +33.35 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -78.82 | -110.81 | +29.45 | +20.66 / +6.65 | +2.25 / +1.63 | 0.00 | 0.71 | 1.0000 | +29.45 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -95.95 | -110.81 | +12.35 | +11.27 / +2.68 | -0.89 / +0.99 | 0.00 | 7.15 | 0.9953 | +10.20 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -82.85 | -149.76 | +63.61 | +44.55 / +4.79 | +13.89 / +2.63 | 0.00 | 0.00 | 1.0000 | +63.61 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -107.46 | -149.76 | +39.61 | +33.58 / +3.13 | +7.51 / -2.97 | 5.48 | 2.39 | 1.0000 | +36.73 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -140.36 | -149.76 | +6.45 | +14.07 / +1.19 | +0.65 / -7.58 | 21.40 | 5.68 | 0.9983 | -15.63 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -113.76 | -215.71 | +98.39 | +68.34 / +2.39 | +27.73 / +2.40 | 0.00 | 0.00 | 1.0000 | +98.39 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -150.88 | -215.71 | +61.82 | +55.89 / -0.15 | +14.54 / -6.54 | 13.03 | 4.85 | 1.0000 | +48.94 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -198.65 | -215.71 | +14.42 | +40.17 / -4.30 | -6.00 / -13.91 | 25.85 | 28.64 | 0.4749 | -35.07 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=0.0624]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.98, U=0.00, C=0.95)
  - Top-5 支持项：`body_temperature`(+2.29, in=1), `heart_rate`(+2.14, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.74, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=0.0624]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.98, U=0.00, C=0.95)
  - Top-5 支持项：`body_temperature`(+2.29, in=1), `heart_rate`(+2.14, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.74, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+1.98, in=1), `body_temperature`(+1.81, in=1), `fever_history`(+1.81, in=1), `serum_crp`(+1.36, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+1.98, in=1), `body_temperature`(+1.81, in=1), `fever_history`(+1.81, in=1), `serum_crp`(+1.36, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.9994]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `cough`(-2.64, U=0.00, C=3.00), `crackles`(-2.63, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.65, in=1), `serum_lactate`(+3.62, in=1), `respiratory_rate`(+2.89, in=1), `serum_bicarbonate`(+2.71, in=1), `arterial_ph`(+2.57, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.9994]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `cough`(-2.64, U=0.00, C=3.00), `crackles`(-2.63, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.65, in=1), `serum_lactate`(+3.62, in=1), `respiratory_rate`(+2.89, in=1), `serum_bicarbonate`(+2.71, in=1), `arterial_ph`(+2.57, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.9893]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_bilirubin_direct`(-1.77, U=0.00, C=1.75), `serum_ast`(-1.32, U=0.00, C=1.35), `serum_bilirubin_total`(-1.32, U=0.00, C=1.37)
  - Top-5 支持项：`body_temperature`(+2.37, in=1), `heart_rate`(+2.28, in=1), `respiratory_rate`(+2.01, in=1), `serum_crp`(+1.87, in=1), `fever_history`(+1.78, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.94, U=0.00, C=0.92), `serum_creatine_kinase`(-0.74, U=0.00, C=0.71), `ground_glass_opacity`(-0.37, U=0.00, C=0.00), `serum_ast`(-0.36, U=0.00, C=0.34)
  - Top-5 支持项：`respiratory_rate`(+2.35, in=1), `body_temperature`(+2.34, in=1), `heart_rate`(+2.31, in=1), `fever_history`(+1.90, in=1), `serum_crp`(+1.80, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `serum_bilirubin_direct`(-1.53, U=0.00, C=1.70)
  - Top-5 支持项：`prothrombin_time_seconds`(+1.68, in=1), `fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `body_temperature`(+1.51, in=1), `heart_rate`(+1.37, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `ground_glass_opacity`(-1.62, U=0.00, C=1.81), `serum_creatine_kinase`(-1.52, U=0.00, C=1.54), `serum_sodium`(-1.47, U=0.00, C=1.49)
  - Top-5 支持项：`respiratory_rate`(+3.25, in=1), `serum_lactate`(+2.06, in=1), `d_dimer`(+1.95, in=1), `body_temperature`(+1.90, in=1), `fever_history`(+1.86, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.59, in=1), `respiratory_rate`(+3.23, in=1), `serum_bicarbonate`(+2.81, in=1), `arterial_ph`(+2.76, in=1), `prothrombin_time_seconds`(+2.51, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `blood_culture_positivity`(-2.21, U=2.62, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.93, in=1), `respiratory_rate`(+3.35, in=1), `serum_lactate`(+2.84, in=1), `serum_bicarbonate`(+2.62, in=1), `arterial_ph`(+2.45, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`serum_bilirubin_direct`(-1.70, U=0.00, C=1.75), `biliary_duct_dilation`(-1.32, U=0.00, C=1.44), `serum_bilirubin_total`(-1.10, U=0.00, C=1.12), `serum_gamma_glutamyl_transferase`(-0.87, U=0.00, C=0.87), `jaundice`(-0.71, U=0.00, C=0.76)
  - Top-5 支持项：`body_temperature`(+2.33, in=1), `respiratory_rate`(+2.10, in=1), `heart_rate`(+2.05, in=1), `d_dimer`(+1.85, in=1), `fever_history`(+1.78, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-0.67, U=0.00, C=0.71), `decreased_breath_sounds`(-0.16, U=0.00, C=0.00), `pleuritic_chest_pain`(-0.06, U=0.00, C=0.00), `pulmonary_infiltrate`(-0.02, U=0.00, C=0.00), `serum_albumin`(-0.00, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.56, in=1), `body_temperature`(+2.44, in=1), `heart_rate`(+2.19, in=1), `d_dimer`(+1.85, in=1), `fever_history`(+1.84, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.58, U=4.50, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`heart_rate`(+1.82, in=1), `fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `prothrombin_time_seconds`(+1.55, in=1), `serum_ast`(+1.53, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.52, U=0.00, C=1.68), `myalgia`(-1.48, U=1.64, C=0.00), `serum_creatine_kinase`(-1.31, U=0.00, C=0.00), `headache`(-1.13, U=1.22, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.99, in=1), `glasgow_coma_scale`(+2.23, in=1), `body_temperature`(+1.95, in=1), `d_dimer`(+1.92, in=1), `fever_history`(+1.86, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.75, in=1), `respiratory_rate`(+3.32, in=1), `serum_bicarbonate`(+2.83, in=1), `arterial_ph`(+2.74, in=1), `heart_rate`(+2.13, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.40, U=3.90, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.92, U=0.00, C=2.20), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.71, in=1), `respiratory_rate`(+3.64, in=1), `serum_bicarbonate`(+2.81, in=1), `prothrombin_time_seconds`(+2.80, in=1), `arterial_ph`(+2.72, in=1)
