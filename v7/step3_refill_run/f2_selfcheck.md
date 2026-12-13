# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:24:44Z`
- 块包指纹 (`bundle_sha256`)：`c3f488d591f6666f17f5a60e8f14cfe55e99aa72ff8efa6cfb91d7337d0c1a79`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`1/9`）
- 删去真病父组拒答：**`9/9`**（假加冕：`0/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=0.857) | `expand_list` (`bacterial_pneumonia`, p_unk=0.857) | 182.4 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 166.5 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 150.1 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.003) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 145.1 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 144.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 202.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.301) | 142.6 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 146.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 160.8 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.71 | -129.44 | +50.16 | +34.25 / +5.27 | +10.21 / +2.15 | 0.00 | 0.00 | 1.0000 | +50.16 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `bacterial_pneumonia` | -115.44 | -129.44 | +11.47 | +12.63 / +8.21 | +0.65 / -8.33 | 13.39 | 5.57 | 1.0000 | -2.49 | 0.8574 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `bacterial_pneumonia` | -115.44 | -129.44 | +11.47 | +12.63 / +8.21 | +0.65 / -8.33 | 13.39 | 5.57 | 1.0000 | -2.49 | 0.8574 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -83.86 | -160.54 | +74.12 | +50.19 / +4.20 | +18.76 / +2.45 | 0.00 | 0.00 | 1.0000 | +74.12 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -152.04 | -160.54 | +5.67 | +18.28 / +4.99 | +1.77 / -17.62 | 22.64 | 8.93 | 0.8667 | -20.89 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -152.04 | -160.54 | +5.67 | +18.28 / +4.99 | +1.77 / -17.62 | 22.64 | 8.93 | 0.8667 | -20.89 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -121.64 | -221.85 | +97.31 | +64.12 / +2.30 | +29.61 / +3.08 | 0.00 | 0.00 | 1.0000 | +97.31 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -197.99 | -221.85 | +20.72 | +41.70 / -0.73 | -0.89 / -17.31 | 24.77 | 15.96 | 0.9991 | -15.01 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -197.99 | -221.85 | +20.72 | +41.70 / -0.73 | -0.89 / -17.31 | 24.77 | 15.96 | 0.9991 | -15.01 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -75.87 | -115.41 | +37.05 | +21.53 / +5.57 | +9.21 / +2.25 | 0.00 | 0.00 | 1.0000 | +37.05 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -99.64 | -115.41 | +12.24 | +10.25 / +0.54 | +2.48 / +1.51 | 2.42 | 9.63 | 0.9996 | +5.19 | 0.0028 | `split` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -109.24 | -115.41 | +3.61 | +7.84 / +1.00 | +0.92 / -4.58 | 6.57 | 11.43 | 0.9468 | -9.39 | 0.9997 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -84.77 | -157.13 | +69.81 | +47.29 / +3.79 | +17.61 / +2.58 | 0.00 | 0.00 | 1.0000 | +69.81 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -109.97 | -157.13 | +43.80 | +38.22 / +4.45 | +8.44 / -5.04 | 8.54 | 4.25 | 1.0000 | +36.01 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -149.46 | -157.13 | +4.88 | +16.36 / +4.12 | +0.57 / -14.48 | 29.75 | 7.51 | 0.9588 | -27.37 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -108.40 | -196.76 | +85.59 | +56.05 / +3.07 | +25.77 / +2.37 | 0.00 | 0.00 | 1.0000 | +85.59 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -144.84 | -196.76 | +49.03 | +43.31 / +0.75 | +12.03 / -5.27 | 8.54 | 17.74 | 0.9994 | +27.75 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -184.56 | -196.76 | +8.93 | +29.86 / +2.10 | -8.18 / -12.67 | 17.66 | 35.96 | 0.0000 | -39.69 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -80.80 | -143.02 | +59.27 | +47.83 / +4.11 | +6.58 / +2.64 | 0.00 | 0.00 | 1.0000 | +59.27 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -101.28 | -143.02 | +38.72 | +37.66 / +2.91 | +1.91 / -1.80 | 4.26 | 2.44 | 1.0000 | +37.02 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -124.87 | -143.02 | +15.59 | +22.67 / -1.07 | -1.12 / -3.39 | 15.45 | 5.69 | 1.0000 | -0.54 | 0.3011 | `expand_list` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -94.83 | -184.19 | +86.08 | +59.18 / +2.39 | +24.29 / +2.40 | 0.00 | 0.00 | 1.0000 | +86.08 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -134.08 | -184.19 | +47.56 | +42.39 / -0.02 | +11.52 / -4.87 | 12.23 | 2.39 | 1.0000 | +37.94 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -180.98 | -184.19 | +0.73 | +33.50 / -7.54 | -8.42 / -15.43 | 33.11 | 23.00 | 0.9992 | -50.38 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -120.88 | -220.02 | +95.83 | +64.68 / +1.06 | +29.91 / +2.40 | 0.00 | 0.00 | 1.0000 | +95.83 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -162.54 | -220.02 | +54.58 | +46.75 / -0.53 | +16.23 / -6.07 | 13.25 | 4.43 | 1.0000 | +41.90 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -200.84 | -220.02 | +16.12 | +40.54 / -4.33 | -6.15 / -11.97 | 24.48 | 28.37 | 0.9072 | -31.74 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.8574]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-1.26, U=0.00, C=1.28)
  - Top-5 支持项：`heart_rate`(+2.38, in=1), `body_temperature`(+2.29, in=1), `serum_crp`(+1.84, in=1), `fever_history`(+1.82, in=1), `prothrombin_time_seconds`(+1.67, in=0)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.8574]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-1.26, U=0.00, C=1.28)
  - Top-5 支持项：`heart_rate`(+2.38, in=1), `body_temperature`(+2.29, in=1), `serum_crp`(+1.84, in=1), `fever_history`(+1.82, in=1), `prothrombin_time_seconds`(+1.67, in=0)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.30, U=0.00, C=2.58), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `serum_lactate`(+2.03, in=1), `serum_bicarbonate`(+1.86, in=1), `heart_rate`(+1.81, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.30, U=0.00, C=2.58), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `serum_lactate`(+2.03, in=1), `serum_bicarbonate`(+1.86, in=1), `heart_rate`(+1.81, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74)
  - Top-5 支持项：`glasgow_coma_scale`(+3.90, in=1), `respiratory_rate`(+3.25, in=1), `serum_lactate`(+2.57, in=1), `serum_bicarbonate`(+2.12, in=1), `d_dimer`(+2.10, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74)
  - Top-5 支持项：`glasgow_coma_scale`(+3.90, in=1), `respiratory_rate`(+3.25, in=1), `serum_lactate`(+2.57, in=1), `serum_bicarbonate`(+2.12, in=1), `d_dimer`(+2.10, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.9997]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_ast`(-2.08, U=0.00, C=2.02), `serum_bilirubin_direct`(-1.69, U=0.00, C=1.75), `serum_bilirubin_total`(-1.43, U=0.00, C=1.49)
  - Top-5 支持项：`respiratory_rate`(+2.53, in=1), `body_temperature`(+2.36, in=1), `heart_rate`(+2.32, in=1), `fever_history`(+1.80, in=1), `serum_crp`(+1.78, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0028]**
  - Top-5 反对项：`glasgow_coma_scale`(-3.64, U=0.00, C=3.50), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-2.02, U=0.00, C=2.04), `serum_ast`(-1.54, U=0.00, C=1.60), `serum_creatine_kinase`(-1.43, U=0.00, C=1.42)
  - Top-5 支持项：`respiratory_rate`(+2.50, in=1), `body_temperature`(+2.28, in=1), `heart_rate`(+2.07, in=1), `fever_history`(+1.97, in=1), `serum_crp`(+1.80, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.60, U=4.50, C=0.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `pulmonary_infiltrate`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.57, in=1), `prothrombin_time_inr`(+2.29, in=1), `fever_history`(+1.61, in=1), `chills_rigors`(+1.58, in=1), `serum_bicarbonate`(+1.58, in=0)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.48, U=0.00, C=1.50), `serum_creatine_kinase`(-1.29, U=0.00, C=1.30)
  - Top-5 支持项：`glasgow_coma_scale`(+3.64, in=1), `respiratory_rate`(+3.05, in=1), `prothrombin_time_seconds`(+2.63, in=1), `prothrombin_time_inr`(+2.34, in=1), `serum_lactate`(+2.05, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.72, U=0.00, C=3.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.08, in=1), `respiratory_rate`(+2.89, in=1), `serum_lactate`(+2.43, in=1), `serum_bicarbonate`(+2.42, in=1), `arterial_ph`(+2.32, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `serum_sodium`(-3.15, U=0.00, C=3.50), `diarrhea`(-2.67, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `ground_glass_opacity`(-2.22, U=0.00, C=2.64)
  - Top-5 支持项：`respiratory_rate`(+3.07, in=1), `serum_lactate`(+3.03, in=1), `glasgow_coma_scale`(+2.78, in=1), `prothrombin_time_inr`(+2.70, in=1), `prothrombin_time_seconds`(+2.65, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.3011]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.60, U=4.50, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00), `pao2_fio2_ratio`(-1.38, U=2.24, C=0.00), `biliary_duct_dilation`(-1.29, U=0.00, C=1.41)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.52, in=1), `serum_lactate`(+2.09, in=1), `prothrombin_time_inr`(+2.05, in=1), `heart_rate`(+1.85, in=1), `body_temperature`(+1.63, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.51, U=0.00, C=1.67), `diarrhea`(-1.48, U=1.64, C=0.00), `decreased_breath_sounds`(-0.68, U=0.00, C=0.72), `serum_creatine_kinase`(-0.59, U=0.00, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.96, in=1), `respiratory_rate`(+2.73, in=1), `prothrombin_time_seconds`(+2.45, in=1), `prothrombin_time_inr`(+2.00, in=1), `body_temperature`(+1.92, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_pain`(-2.56, U=0.00, C=3.00), `serum_sodium`(-2.49, U=4.39, C=0.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.70, in=1), `prothrombin_time_seconds`(+2.68, in=1), `serum_lactate`(+2.53, in=1), `serum_bicarbonate`(+2.30, in=1), `arterial_ph`(+1.95, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.24, U=3.31, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.51, U=0.00, C=1.67), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.79, in=1), `serum_lactate`(+2.42, in=1), `serum_bicarbonate`(+2.27, in=1), `prothrombin_time_seconds`(+2.04, in=1), `prothrombin_time_inr`(+2.04, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.72, U=0.00, C=3.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.74, in=1), `prothrombin_time_seconds`(+2.73, in=1), `serum_bicarbonate`(+2.51, in=1), `arterial_ph`(+2.50, in=1), `serum_lactate`(+2.18, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.39, U=3.86, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.89, U=0.00, C=2.16), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`serum_lactate`(+2.82, in=1), `serum_bicarbonate`(+2.58, in=1), `arterial_ph`(+2.49, in=1), `glasgow_coma_scale`(+2.40, in=1), `respiratory_rate`(+2.17, in=1)
