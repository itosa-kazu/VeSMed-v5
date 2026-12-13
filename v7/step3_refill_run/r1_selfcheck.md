# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:44:40Z`
- 块包指纹 (`bundle_sha256`)：`c8ac564f280e1cf491f6f77ed162a214939475c8e51c102ab619d97ff4b4d0a6`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`3/9`）
- 删去真病父组拒答：**`8/9`**（假加冕：`1/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=0.341) | `expand_list` (`legionella_pneumonia`, p_unk=0.341) | 169.1 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 160.3 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 204.2 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.902) | 161.9 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 173.0 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 186.8 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (0.984 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 174.4 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 179.6 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 185.1 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.78 | -119.93 | +40.60 | +22.18 / +6.50 | +11.35 / +2.14 | 0.00 | 0.00 | 1.0000 | +40.60 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `legionella_pneumonia` | -106.92 | -119.93 | +9.93 | +9.60 / +7.53 | +2.77 / -7.87 | 11.24 | 3.78 | 1.0000 | -0.09 | 0.3411 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `legionella_pneumonia` | -106.92 | -119.93 | +9.93 | +9.60 / +7.53 | +2.77 / -7.87 | 11.24 | 3.78 | 1.0000 | -0.09 | 0.3411 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -81.02 | -152.17 | +68.58 | +44.63 / +5.62 | +17.36 / +2.46 | 0.00 | 0.00 | 1.0000 | +68.58 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -140.95 | -152.17 | +8.04 | +12.37 / +9.14 | +3.73 / -15.10 | 19.75 | 4.07 | 0.9949 | -10.78 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -140.95 | -152.17 | +8.04 | +12.37 / +9.14 | +3.73 / -15.10 | 19.75 | 4.07 | 0.9949 | -10.78 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -116.00 | -214.81 | +95.75 | +63.34 / +2.38 | +29.74 / +2.25 | 0.00 | 0.00 | 1.0000 | +95.75 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -188.05 | -214.81 | +23.58 | +44.25 / -0.82 | -1.53 / -16.23 | 23.76 | 17.20 | 1.0000 | -12.38 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -188.05 | -214.81 | +23.58 | +44.25 / -0.82 | -1.53 / -16.23 | 23.76 | 17.20 | 1.0000 | -12.38 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -74.09 | -112.20 | +35.72 | +20.79 / +5.16 | +9.04 / +2.30 | 0.00 | 0.00 | 1.0000 | +35.72 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -87.11 | -112.20 | +22.37 | +17.85 / +2.10 | +2.78 / +1.52 | 2.42 | 2.18 | 1.0000 | +22.37 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -103.54 | -112.20 | +6.16 | +10.60 / +0.89 | +0.89 / -4.56 | 6.57 | 8.20 | 0.9921 | -3.61 | 0.9025 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -83.43 | -147.41 | +61.41 | +37.38 / +7.29 | +15.83 / +2.69 | 0.00 | 0.00 | 1.0000 | +61.41 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -108.54 | -147.41 | +36.05 | +23.44 / +8.76 | +8.15 / -2.28 | 5.25 | 8.98 | 1.0000 | +26.81 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -135.89 | -147.41 | +8.69 | +8.47 / +10.95 | +0.65 / -9.35 | 19.41 | 6.74 | 0.8567 | -12.46 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -108.18 | -198.65 | +87.52 | +57.38 / +4.31 | +25.29 / +2.40 | 0.00 | 0.00 | 1.0000 | +87.52 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -143.77 | -198.65 | +51.76 | +47.76 / +1.23 | +12.48 / -7.67 | 11.16 | 12.12 | 1.0000 | +33.49 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -175.44 | -198.65 | +20.22 | +39.56 / +2.18 | -6.23 / -13.40 | 17.66 | 32.08 | 0.0928 | -24.51 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -74.62 | -111.99 | +34.47 | +27.11 / +4.04 | +3.12 / +2.21 | 0.00 | 0.00 | 1.0000 | +34.47 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -79.07 | -111.99 | +30.37 | +21.44 / +6.70 | +2.24 / +1.66 | 0.00 | 0.71 | 1.0000 | +30.37 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -96.59 | -111.99 | +12.93 | +11.73 / +2.78 | -0.89 / +0.89 | 0.00 | 7.00 | 0.9831 | +10.93 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -83.13 | -148.79 | +62.42 | +41.02 / +6.28 | +14.68 / +2.64 | 0.00 | 0.00 | 1.0000 | +62.42 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -107.60 | -148.79 | +38.57 | +29.87 / +4.53 | +8.62 / -2.86 | 5.48 | 2.33 | 1.0000 | +35.76 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -140.02 | -148.79 | +5.85 | +12.25 / +3.44 | +0.65 / -8.60 | 21.36 | 5.52 | 0.9939 | -16.02 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -107.97 | -205.98 | +94.45 | +67.75 / +2.11 | +24.66 / +2.40 | 0.00 | 0.00 | 1.0000 | +94.45 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -140.09 | -205.98 | +62.86 | +54.17 / +0.73 | +14.54 / -4.66 | 11.08 | 4.15 | 1.0000 | +52.62 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -190.99 | -205.98 | +11.80 | +38.67 / -4.37 | -7.61 / -12.80 | 24.71 | 28.97 | 0.3554 | -36.88 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=0.3411]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-1.05, U=0.00, C=1.03)
  - Top-5 支持项：`heart_rate`(+2.18, in=1), `body_temperature`(+2.11, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.70, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=0.3411]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `serum_sodium`(-1.05, U=0.00, C=1.03)
  - Top-5 支持项：`heart_rate`(+2.18, in=1), `body_temperature`(+2.11, in=1), `serum_crp`(+1.85, in=1), `fever_history`(+1.70, in=1), `d_dimer`(+1.61, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+2.03, in=1), `fever_history`(+1.79, in=1), `body_temperature`(+1.67, in=1), `prothrombin_time_seconds`(+1.40, in=0)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.73, in=1), `d_dimer`(+2.03, in=1), `fever_history`(+1.79, in=1), `body_temperature`(+1.67, in=1), `prothrombin_time_seconds`(+1.40, in=0)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `cough`(-2.60, U=0.00, C=3.00), `crackles`(-2.59, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.92, in=1), `serum_lactate`(+3.16, in=1), `respiratory_rate`(+2.88, in=1), `serum_bicarbonate`(+2.48, in=1), `arterial_ph`(+2.16, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `cough`(-2.60, U=0.00, C=3.00), `crackles`(-2.59, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.92, in=1), `serum_lactate`(+3.16, in=1), `respiratory_rate`(+2.88, in=1), `serum_bicarbonate`(+2.48, in=1), `arterial_ph`(+2.16, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.9025]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_bilirubin_direct`(-1.75, U=0.00, C=1.75), `biliary_duct_dilation`(-1.32, U=0.00, C=1.44), `serum_bilirubin_total`(-1.23, U=0.00, C=1.27)
  - Top-5 支持项：`body_temperature`(+2.38, in=1), `heart_rate`(+2.29, in=1), `respiratory_rate`(+2.04, in=1), `serum_crp`(+1.90, in=1), `fever_history`(+1.78, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-1.01, U=0.00, C=0.99), `serum_creatine_kinase`(-0.82, U=0.00, C=0.79), `serum_ast`(-0.43, U=0.00, C=0.41), `ground_glass_opacity`(-0.34, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.40, in=1), `heart_rate`(+2.35, in=1), `body_temperature`(+2.31, in=1), `fever_history`(+1.87, in=1), `serum_crp`(+1.86, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `serum_bilirubin_direct`(-1.51, U=0.00, C=1.67)
  - Top-5 支持项：`fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `body_temperature`(+1.55, in=1), `heart_rate`(+1.53, in=1), `d_dimer`(+1.44, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `glasgow_coma_scale`(-1.93, U=0.00, C=2.01), `ground_glass_opacity`(-1.55, U=0.00, C=1.71), `serum_creatine_kinase`(-1.41, U=0.00, C=1.42)
  - Top-5 支持项：`respiratory_rate`(+3.19, in=1), `serum_lactate`(+2.13, in=0), `d_dimer`(+2.12, in=1), `body_temperature`(+1.92, in=1), `fever_history`(+1.85, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.68, in=1), `respiratory_rate`(+3.28, in=1), `serum_bicarbonate`(+2.82, in=1), `arterial_ph`(+2.75, in=1), `serum_ldh`(+2.02, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `serum_sodium`(-2.26, U=0.00, C=2.45), `blood_culture_positivity`(-2.21, U=2.62, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.50, in=1), `serum_lactate`(+3.18, in=1), `glasgow_coma_scale`(+3.04, in=1), `serum_bicarbonate`(+2.70, in=1), `arterial_ph`(+2.62, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`serum_bilirubin_direct`(-1.66, U=0.00, C=1.75), `biliary_duct_dilation`(-1.32, U=0.00, C=1.44), `serum_bilirubin_total`(-1.00, U=0.00, C=1.01), `serum_gamma_glutamyl_transferase`(-0.82, U=0.00, C=0.82), `jaundice`(-0.71, U=0.00, C=0.76)
  - Top-5 支持项：`body_temperature`(+2.33, in=1), `heart_rate`(+2.13, in=1), `respiratory_rate`(+2.11, in=1), `d_dimer`(+1.93, in=1), `fever_history`(+1.78, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-0.67, U=0.00, C=0.71), `decreased_breath_sounds`(-0.16, U=0.00, C=0.00), `pleuritic_chest_pain`(-0.06, U=0.00, C=0.00), `serum_albumin`(-0.00, U=0.00, C=0.00), `pleural_effusion`(+0.04, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.64, in=1), `body_temperature`(+2.59, in=1), `heart_rate`(+2.27, in=1), `d_dimer`(+1.92, in=1), `fever_history`(+1.84, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.32, U=3.55, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`heart_rate`(+1.93, in=1), `fever_history`(+1.63, in=1), `chills_rigors`(+1.60, in=1), `body_temperature`(+1.53, in=1), `serum_ast`(+1.47, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.49, U=0.00, C=1.64), `myalgia`(-1.48, U=1.64, C=0.00), `headache`(-1.13, U=1.22, C=0.00), `serum_creatine_kinase`(-1.04, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.86, in=1), `d_dimer`(+2.09, in=1), `body_temperature`(+2.00, in=1), `fever_history`(+1.86, in=1), `pulmonary_consolidation`(+1.83, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+3.35, in=1), `serum_lactate`(+3.06, in=1), `serum_bicarbonate`(+2.85, in=1), `arterial_ph`(+2.78, in=1), `heart_rate`(+2.13, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.41, U=3.96, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.91, U=0.00, C=2.18), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.58, in=1), `respiratory_rate`(+3.54, in=1), `serum_bicarbonate`(+2.81, in=1), `arterial_ph`(+2.72, in=1), `prothrombin_time_seconds`(+2.72, in=1)
