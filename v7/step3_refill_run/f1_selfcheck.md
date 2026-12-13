# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:17:48Z`
- 块包指纹 (`bundle_sha256`)：`f94f99b3038b07f3b9a3b80e7063dc4e911855722412bdab0d1231ebacb9c41b`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`1/9`）
- 删去真病父组拒答：**`9/9`**（假加冕：`0/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 184.4 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 164.3 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 165.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.003) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 184.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 180.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 161.7 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 177.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 204.7 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 158.6 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -81.00 | -151.23 | +67.61 | +50.48 / +4.72 | +11.47 / +2.48 | 0.00 | 0.00 | 1.0000 | +67.61 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `legionella_pneumonia` | -136.92 | -151.23 | +11.21 | +18.41 / +5.31 | +0.85 / -11.35 | 14.78 | 9.89 | 0.7330 | -8.46 | 0.9996 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `legionella_pneumonia` | -136.92 | -151.23 | +11.21 | +18.41 / +5.31 | +0.85 / -11.35 | 14.78 | 9.89 | 0.7330 | -8.46 | 0.9996 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -104.01 | -199.43 | +92.76 | +62.05 / +3.72 | +26.19 / +2.35 | 0.00 | 0.00 | 1.0000 | +92.76 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `bacterial_pneumonia` | -190.02 | -199.43 | +6.17 | +32.47 / -0.36 | -6.49 / -17.31 | 24.15 | 26.21 | 0.0160 | -39.19 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `bacterial_pneumonia` | -190.02 | -199.43 | +6.17 | +32.47 / -0.36 | -6.49 / -17.31 | 24.15 | 26.21 | 0.0160 | -39.19 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -117.90 | -213.40 | +92.87 | +59.25 / +3.85 | +29.06 / +2.25 | 0.00 | 0.00 | 1.0000 | +92.87 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -204.66 | -213.40 | +5.82 | +29.75 / -0.69 | -4.11 / -17.31 | 24.71 | 22.48 | 0.0332 | -36.37 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -204.66 | -213.40 | +5.82 | +29.75 / -0.69 | -4.11 / -17.31 | 24.71 | 22.48 | 0.0332 | -36.37 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -75.87 | -115.41 | +37.05 | +21.53 / +5.57 | +9.21 / +2.25 | 0.00 | 0.00 | 1.0000 | +37.05 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -99.64 | -115.41 | +12.24 | +10.25 / +0.54 | +2.48 / +1.51 | 2.42 | 9.63 | 0.9996 | +5.19 | 0.0028 | `split` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -131.83 | -115.41 | -19.67 | -9.37 / -0.31 | -2.35 / -5.38 | 6.57 | 29.40 | 0.0000 | -50.63 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -84.77 | -157.13 | +69.81 | +47.29 / +3.79 | +17.61 / +2.58 | 0.00 | 0.00 | 1.0000 | +69.81 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -109.97 | -157.13 | +43.80 | +38.22 / +4.45 | +8.44 / -5.04 | 8.54 | 4.25 | 1.0000 | +36.01 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -153.27 | -157.13 | +0.71 | +20.75 / -0.61 | -2.69 / -14.69 | 25.39 | 16.19 | 0.7293 | -35.86 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -108.40 | -196.76 | +85.59 | +56.05 / +3.07 | +25.77 / +2.37 | 0.00 | 0.00 | 1.0000 | +85.59 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -144.84 | -196.76 | +49.03 | +43.31 / +0.75 | +12.03 / -5.27 | 8.54 | 17.74 | 0.9994 | +27.75 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -194.01 | -196.76 | +0.23 | +20.00 / +0.42 | -2.93 / -15.84 | 28.55 | 14.47 | 0.3269 | -37.79 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -80.80 | -143.02 | +59.27 | +47.83 / +4.11 | +6.58 / +2.64 | 0.00 | 0.00 | 1.0000 | +59.27 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -101.28 | -143.02 | +38.72 | +37.66 / +2.91 | +1.91 / -1.80 | 4.26 | 2.44 | 1.0000 | +37.02 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -138.90 | -143.02 | +1.01 | +15.84 / -4.74 | -4.26 / -3.78 | 11.32 | 15.39 | 0.7025 | -20.70 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -94.83 | -184.19 | +86.08 | +59.18 / +2.39 | +24.29 / +2.40 | 0.00 | 0.00 | 1.0000 | +86.08 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -134.08 | -184.19 | +47.56 | +42.39 / -0.02 | +11.52 / -4.87 | 12.23 | 2.39 | 1.0000 | +37.94 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -175.63 | -184.19 | +5.81 | +34.38 / -8.44 | -2.69 / -15.79 | 37.04 | 10.61 | 1.0000 | -36.83 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -120.88 | -220.02 | +95.83 | +64.68 / +1.06 | +29.91 / +2.40 | 0.00 | 0.00 | 1.0000 | +95.83 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -162.54 | -220.02 | +54.58 | +46.75 / -0.53 | +16.23 / -6.07 | 13.25 | 4.43 | 1.0000 | +41.90 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -210.64 | -220.02 | +6.57 | +38.82 / -8.54 | -7.93 / -14.07 | 32.83 | 26.88 | 0.9978 | -48.14 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=0.9996]**
  - Top-5 反对项：`glasgow_coma_scale`(-3.07, U=0.00, C=3.50), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `heart_rate`(+2.10, in=1), `serum_ldh`(+1.78, in=1), `serum_bicarbonate`(+1.78, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=0.9996]**
  - Top-5 反对项：`glasgow_coma_scale`(-3.07, U=0.00, C=3.50), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `heart_rate`(+2.10, in=1), `serum_ldh`(+1.78, in=1), `serum_bicarbonate`(+1.78, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `glasgow_coma_scale`(-2.64, U=0.00, C=3.50), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00)
  - Top-5 支持项：`serum_lactate`(+3.30, in=1), `serum_bicarbonate`(+2.61, in=1), `arterial_ph`(+2.48, in=1), `d_dimer`(+2.23, in=1), `respiratory_rate`(+2.20, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `glasgow_coma_scale`(-2.64, U=0.00, C=3.50), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00)
  - Top-5 支持项：`serum_lactate`(+3.30, in=1), `serum_bicarbonate`(+2.61, in=1), `arterial_ph`(+2.48, in=1), `d_dimer`(+2.23, in=1), `respiratory_rate`(+2.20, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74)
  - Top-5 支持项：`respiratory_rate`(+3.55, in=1), `serum_bicarbonate`(+2.28, in=1), `d_dimer`(+2.03, in=1), `arterial_ph`(+2.02, in=1), `glasgow_coma_scale`(+2.01, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.78, U=0.00, C=3.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74)
  - Top-5 支持项：`respiratory_rate`(+3.55, in=1), `serum_bicarbonate`(+2.28, in=1), `d_dimer`(+2.03, in=1), `arterial_ph`(+2.02, in=1), `glasgow_coma_scale`(+2.01, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`serum_lactate`(-2.64, U=0.00, C=2.79), `prothrombin_time_inr`(-2.49, U=0.00, C=2.47), `pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `prothrombin_time_seconds`(-2.44, U=0.00, C=2.47), `serum_ast`(-2.12, U=0.00, C=2.02)
  - Top-5 支持项：`respiratory_rate`(+2.71, in=1), `body_temperature`(+2.36, in=1), `fever_history`(+1.79, in=1), `chills_rigors`(+1.76, in=1), `serum_crp`(+1.72, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0028]**
  - Top-5 反对项：`glasgow_coma_scale`(-3.64, U=0.00, C=3.50), `purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-2.02, U=0.00, C=2.04), `serum_ast`(-1.54, U=0.00, C=1.60), `serum_creatine_kinase`(-1.43, U=0.00, C=1.42)
  - Top-5 支持项：`respiratory_rate`(+2.50, in=1), `body_temperature`(+2.28, in=1), `heart_rate`(+2.07, in=1), `fever_history`(+1.97, in=1), `serum_crp`(+1.80, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `pulmonary_infiltrate`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.10, in=1), `serum_bicarbonate`(+2.01, in=1), `serum_lactate`(+1.99, in=1), `blood_urea_nitrogen`(+1.88, in=1), `heart_rate`(+1.79, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.48, U=0.00, C=1.50), `serum_creatine_kinase`(-1.29, U=0.00, C=1.30)
  - Top-5 支持项：`glasgow_coma_scale`(+3.64, in=1), `respiratory_rate`(+3.05, in=1), `prothrombin_time_seconds`(+2.63, in=1), `prothrombin_time_inr`(+2.34, in=1), `serum_lactate`(+2.05, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `altered_mental_status`(-2.54, U=3.21, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `pulmonary_infiltrate`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.47, in=1), `prothrombin_time_inr`(+2.38, in=1), `serum_bicarbonate`(+1.90, in=1), `serum_ldh`(+1.79, in=1), `chills_rigors`(+1.55, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `serum_sodium`(-3.15, U=0.00, C=3.50), `diarrhea`(-2.67, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `ground_glass_opacity`(-2.22, U=0.00, C=2.64)
  - Top-5 支持项：`respiratory_rate`(+3.07, in=1), `serum_lactate`(+3.03, in=1), `glasgow_coma_scale`(+2.78, in=1), `prothrombin_time_inr`(+2.70, in=1), `prothrombin_time_seconds`(+2.65, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `biliary_duct_dilation`(-2.09, U=0.00, C=2.45), `diarrhea`(-1.48, U=1.64, C=0.00), `serum_bilirubin_direct`(-1.47, U=0.00, C=1.64), `pao2_fio2_ratio`(-1.38, U=2.24, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.58, in=1), `heart_rate`(+2.05, in=1), `body_temperature`(+1.79, in=1), `serum_ldh`(+1.69, in=1), `fever_history`(+1.60, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.51, U=0.00, C=1.67), `diarrhea`(-1.48, U=1.64, C=0.00), `decreased_breath_sounds`(-0.68, U=0.00, C=0.72), `serum_creatine_kinase`(-0.59, U=0.00, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.96, in=1), `respiratory_rate`(+2.73, in=1), `prothrombin_time_seconds`(+2.45, in=1), `prothrombin_time_inr`(+2.00, in=1), `body_temperature`(+1.92, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `altered_mental_status`(-2.56, U=3.26, C=0.00), `serum_sodium`(-2.49, U=4.39, C=0.00), `serum_creatine_kinase`(-2.24, U=3.31, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.67, in=1), `prothrombin_time_seconds`(+2.65, in=1), `serum_lactate`(+2.59, in=1), `serum_bicarbonate`(+2.34, in=1), `arterial_ph`(+1.98, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.24, U=3.31, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.51, U=0.00, C=1.67), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.79, in=1), `serum_lactate`(+2.42, in=1), `serum_bicarbonate`(+2.27, in=1), `prothrombin_time_seconds`(+2.04, in=1), `prothrombin_time_inr`(+2.04, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.68, U=0.00, C=3.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.86, in=1), `prothrombin_time_seconds`(+2.85, in=1), `serum_lactate`(+2.73, in=1), `arterial_ph`(+2.62, in=1), `serum_bicarbonate`(+2.61, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.39, U=3.86, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.89, U=0.00, C=2.16), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`serum_lactate`(+2.82, in=1), `serum_bicarbonate`(+2.58, in=1), `arterial_ph`(+2.49, in=1), `glasgow_coma_scale`(+2.40, in=1), `respiratory_rate`(+2.17, in=1)
