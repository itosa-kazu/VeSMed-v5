# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:52:11Z`
- 块包指纹 (`bundle_sha256`)：`d103bb6f79a6a8e28ccf8e4b960c5335e63d71e5667dccd92696434a0014fe08`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`3/9`）
- 删去真病父组拒答：**`8/9`**（假加冕：`1/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=0.058) | `expand_list` (`legionella_pneumonia`, p_unk=0.058) | 198.0 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 192.6 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=0.999) | `expand_list` (`bacterial_pneumonia`, p_unk=0.999) | 233.5 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.989) | 203.9 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 214.9 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 184.5 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (0.979 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 188.1 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 209.8 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 213.5 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.84 | -121.22 | +41.82 | +24.18 / +5.70 | +11.35 / +2.14 | 0.00 | 0.00 | 1.0000 | +41.82 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `legionella_pneumonia` | -106.62 | -121.22 | +11.61 | +10.60 / +7.88 | +2.80 / -7.68 | 11.26 | 3.26 | 1.0000 | +2.09 | 0.0581 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `legionella_pneumonia` | -106.62 | -121.22 | +11.61 | +10.60 / +7.88 | +2.80 / -7.68 | 11.26 | 3.26 | 1.0000 | +2.09 | 0.0581 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -81.43 | -152.69 | +68.69 | +44.72 / +5.63 | +17.36 / +2.46 | 0.00 | 0.00 | 1.0000 | +68.69 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -142.66 | -152.69 | +7.18 | +12.08 / +7.99 | +3.80 / -14.92 | 19.86 | 3.87 | 0.9931 | -11.55 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -142.66 | -152.69 | +7.18 | +12.08 / +7.99 | +3.80 / -14.92 | 19.86 | 3.87 | 0.9931 | -11.55 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -115.51 | -214.13 | +95.56 | +63.12 / +2.41 | +29.74 / +2.25 | 0.00 | 0.00 | 1.0000 | +95.56 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -183.72 | -214.13 | +27.33 | +47.51 / -0.90 | -1.44 / -15.86 | 23.21 | 17.25 | 1.0000 | -8.13 | 0.9994 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -183.72 | -214.13 | +27.33 | +47.51 / -0.90 | -1.44 / -15.86 | 23.21 | 17.25 | 1.0000 | -8.13 | 0.9994 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -74.05 | -111.83 | +35.39 | +20.40 / +5.20 | +9.06 / +2.29 | 0.00 | 0.00 | 1.0000 | +35.39 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -86.62 | -111.83 | +22.49 | +17.89 / +2.33 | +3.84 / +0.33 | 2.42 | 1.94 | 1.0000 | +22.49 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -104.07 | -111.83 | +5.26 | +9.11 / +1.49 | +0.89 / -4.56 | 6.57 | 9.60 | 0.9891 | -5.91 | 0.9893 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -84.39 | -151.96 | +64.97 | +42.64 / +5.24 | +16.09 / +2.59 | 0.00 | 0.00 | 1.0000 | +64.97 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -109.19 | -151.96 | +39.56 | +28.27 / +7.82 | +7.96 / -2.29 | 5.25 | 6.86 | 1.0000 | +32.45 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -141.21 | -151.96 | +8.11 | +8.73 / +9.70 | +0.65 / -9.35 | 19.47 | 7.16 | 0.8335 | -13.52 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -110.56 | -202.17 | +88.69 | +59.11 / +3.55 | +25.60 / +2.25 | 0.00 | 0.00 | 1.0000 | +88.69 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -147.17 | -202.17 | +51.86 | +47.65 / +1.31 | +12.56 / -7.62 | 11.16 | 12.67 | 1.0000 | +33.03 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -175.40 | -202.17 | +24.15 | +40.77 / +2.21 | -3.81 / -13.50 | 17.66 | 28.65 | 0.1572 | -17.16 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -74.55 | -110.63 | +33.18 | +25.97 / +4.00 | +3.15 / +2.21 | 0.00 | 0.00 | 1.0000 | +33.18 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -78.75 | -110.63 | +29.35 | +20.67 / +6.58 | +2.25 / +1.63 | 0.00 | 0.71 | 1.0000 | +29.35 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -95.87 | -110.63 | +12.25 | +11.21 / +2.70 | -0.89 / +0.99 | 0.00 | 7.16 | 0.9944 | +10.10 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -82.70 | -148.66 | +62.65 | +42.97 / +5.60 | +13.70 / +2.64 | 0.00 | 0.00 | 1.0000 | +62.65 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -106.94 | -148.66 | +39.07 | +32.85 / +3.28 | +7.51 / -2.97 | 5.48 | 2.39 | 1.0000 | +36.19 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -139.02 | -148.66 | +6.69 | +14.15 / +1.36 | +0.65 / -7.58 | 21.03 | 5.72 | 0.9985 | -15.05 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -111.55 | -211.93 | +96.82 | +68.34 / +2.30 | +26.25 / +2.40 | 0.00 | 0.00 | 1.0000 | +96.82 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -146.52 | -211.93 | +62.51 | +56.10 / -0.15 | +14.54 / -6.18 | 12.67 | 4.85 | 1.0000 | +49.99 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -194.50 | -211.93 | +14.56 | +39.44 / -4.31 | -6.00 / -12.80 | 24.66 | 28.57 | 0.4057 | -33.67 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=0.0581]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.96, U=0.00, C=0.94)
  - Top-5 支持项：`body_temperature`(+2.26, in=1), `heart_rate`(+2.14, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.72, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=0.0581]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.96, U=0.00, C=0.94)
  - Top-5 支持项：`body_temperature`(+2.26, in=1), `heart_rate`(+2.14, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.72, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+1.98, in=1), `fever_history`(+1.80, in=1), `body_temperature`(+1.78, in=1), `serum_crp`(+1.36, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+1.98, in=1), `fever_history`(+1.80, in=1), `body_temperature`(+1.78, in=1), `serum_crp`(+1.36, in=1)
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
  - Top-5 反对项：`purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-0.93, U=0.00, C=0.90), `serum_creatine_kinase`(-0.73, U=0.00, C=0.70), `serum_ast`(-0.36, U=0.00, C=0.34), `ground_glass_opacity`(-0.34, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.35, in=1), `body_temperature`(+2.33, in=1), `heart_rate`(+2.32, in=1), `fever_history`(+1.89, in=1), `serum_crp`(+1.81, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `serum_bilirubin_direct`(-1.53, U=0.00, C=1.70)
  - Top-5 支持项：`prothrombin_time_seconds`(+1.68, in=1), `fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `body_temperature`(+1.51, in=1), `heart_rate`(+1.37, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `ground_glass_opacity`(-1.59, U=0.00, C=1.77), `serum_creatine_kinase`(-1.46, U=0.00, C=1.47), `serum_sodium`(-1.38, U=0.00, C=1.39)
  - Top-5 支持项：`respiratory_rate`(+3.21, in=1), `serum_lactate`(+1.98, in=1), `d_dimer`(+1.95, in=1), `body_temperature`(+1.90, in=1), `fever_history`(+1.86, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.59, in=1), `respiratory_rate`(+3.23, in=1), `serum_bicarbonate`(+2.81, in=1), `arterial_ph`(+2.76, in=1), `prothrombin_time_seconds`(+2.51, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `serum_sodium`(-2.42, U=0.00, C=2.66), `ground_glass_opacity`(-2.24, U=0.00, C=2.66), `blood_culture_positivity`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.41, in=1), `glasgow_coma_scale`(+3.22, in=1), `serum_lactate`(+3.11, in=1), `serum_bicarbonate`(+2.70, in=1), `arterial_ph`(+2.58, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`serum_bilirubin_direct`(-1.70, U=0.00, C=1.75), `biliary_duct_dilation`(-1.32, U=0.00, C=1.44), `serum_bilirubin_total`(-1.10, U=0.00, C=1.12), `serum_gamma_glutamyl_transferase`(-0.87, U=0.00, C=0.87), `jaundice`(-0.71, U=0.00, C=0.76)
  - Top-5 支持项：`body_temperature`(+2.34, in=1), `respiratory_rate`(+2.10, in=1), `heart_rate`(+2.05, in=1), `d_dimer`(+1.86, in=1), `fever_history`(+1.78, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-0.67, U=0.00, C=0.71), `decreased_breath_sounds`(-0.16, U=0.00, C=0.00), `pleuritic_chest_pain`(-0.06, U=0.00, C=0.00), `pulmonary_infiltrate`(-0.02, U=0.00, C=0.00), `serum_albumin`(-0.00, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.56, in=1), `body_temperature`(+2.47, in=1), `heart_rate`(+2.19, in=1), `d_dimer`(+1.85, in=1), `fever_history`(+1.84, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.47, U=4.29, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`heart_rate`(+1.84, in=1), `fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `serum_ast`(+1.52, in=1), `prothrombin_time_seconds`(+1.49, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.52, U=0.00, C=1.68), `myalgia`(-1.48, U=1.64, C=0.00), `serum_creatine_kinase`(-1.21, U=0.00, C=0.00), `headache`(-1.13, U=1.22, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.95, in=1), `glasgow_coma_scale`(+2.59, in=1), `d_dimer`(+1.96, in=1), `body_temperature`(+1.95, in=1), `fever_history`(+1.86, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.57, in=1), `respiratory_rate`(+3.35, in=1), `serum_bicarbonate`(+2.86, in=1), `arterial_ph`(+2.78, in=1), `heart_rate`(+2.11, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.40, U=3.91, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.92, U=0.00, C=2.20), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.66, in=1), `serum_lactate`(+3.54, in=1), `serum_bicarbonate`(+2.82, in=1), `arterial_ph`(+2.73, in=1), `glasgow_coma_scale`(+2.73, in=1)
