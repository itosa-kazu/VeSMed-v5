# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T06:14:16Z`
- 块包指纹 (`bundle_sha256`)：`3a8dd3270e9285c6108ffc3e10372f9a2c37cb9133393884f7c77f4d68e03d33`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`2/9`**（假加冕：`2/9`）
- 删去真病父组拒答：**`8/9`**（假加冕：`0/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`legionella_pneumonia`, p_unk=0.000) | 182.7 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 214.2 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 223.2 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 203.2 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 188.7 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 192.5 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.731) | 201.6 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 184.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 247.1 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -81.43 | -151.28 | +67.25 | +52.08 / +4.81 | +9.42 / +2.45 | 0.00 | 0.00 | 1.0000 | +67.25 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `legionella_pneumonia` | -125.95 | -151.28 | +21.92 | +26.92 / +5.66 | +0.38 / -8.72 | 12.06 | 6.14 | 0.9968 | +8.72 | 0.0001 | `split` |
| `acute_cholangitis` (mild) | loo_parent | `legionella_pneumonia` | -125.95 | -151.28 | +21.92 | +26.92 / +5.66 | +0.38 / -8.72 | 12.06 | 6.14 | 0.9968 | +8.72 | 0.0001 | `split` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -97.46 | -188.61 | +88.59 | +58.58 / +3.70 | +25.49 / +2.28 | 0.00 | 0.00 | 1.0000 | +88.59 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `bacterial_pneumonia` | -169.62 | -188.61 | +15.90 | +39.20 / +0.44 | -4.44 / -17.31 | 23.83 | 19.69 | 0.8167 | -22.62 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `bacterial_pneumonia` | -169.62 | -188.61 | +15.90 | +39.20 / +0.44 | -4.44 / -17.31 | 23.83 | 19.69 | 0.8167 | -22.62 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -105.35 | -196.84 | +88.89 | +55.58 / +3.80 | +28.76 / +2.25 | 0.00 | 0.00 | 1.0000 | +88.89 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -180.88 | -196.84 | +13.15 | +35.22 / -0.47 | -2.58 / -17.31 | 24.90 | 19.89 | 0.6347 | -26.64 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -180.88 | -196.84 | +13.15 | +35.22 / -0.47 | -2.58 / -17.31 | 24.90 | 19.89 | 0.6347 | -26.64 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -77.39 | -125.69 | +45.74 | +31.93 / +4.26 | +9.04 / +2.22 | 0.00 | 0.00 | 1.0000 | +45.74 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `legionella_pneumonia` | -98.21 | -125.69 | +23.92 | +22.47 / +0.74 | +3.20 / +0.23 | 2.42 | 4.68 | 1.0000 | +21.82 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -129.12 | -125.69 | -6.74 | +2.18 / -0.30 | -0.69 / -5.48 | 6.57 | 20.21 | 0.0661 | -28.52 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -85.39 | -154.83 | +66.88 | +45.27 / +4.55 | +16.02 / +2.51 | 0.00 | 0.00 | 1.0000 | +66.88 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -110.46 | -154.83 | +41.07 | +37.96 / +3.77 | +6.65 / -5.11 | 8.54 | 4.77 | 1.0000 | +32.76 | 0.0000 | `split` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -140.14 | -154.83 | +11.55 | +27.23 / -0.18 | -1.01 / -12.45 | 22.28 | 12.43 | 0.9978 | -18.16 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -100.87 | -181.77 | +78.32 | +50.83 / +3.25 | +23.36 / +2.37 | 0.00 | 0.00 | 1.0000 | +78.32 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -132.70 | -181.77 | +45.84 | +39.99 / +2.59 | +10.14 / -4.75 | 8.54 | 13.06 | 1.0000 | +29.24 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -167.54 | -181.77 | +11.69 | +26.35 / +0.63 | -0.70 / -13.14 | 25.30 | 9.90 | 0.9829 | -18.52 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -82.89 | -145.97 | +60.26 | +48.06 / +3.57 | +7.81 / +2.55 | 0.00 | 0.00 | 1.0000 | +60.26 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -102.49 | -145.97 | +40.61 | +37.58 / +3.15 | +3.61 / -1.95 | 4.26 | 2.40 | 1.0000 | +38.95 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -129.07 | -145.97 | +13.80 | +24.41 / -3.72 | -1.01 / -3.87 | 10.66 | 10.53 | 0.9884 | -2.39 | 0.7312 | `expand_list` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -93.42 | -178.07 | +81.80 | +56.70 / +2.28 | +22.16 / +2.40 | 0.00 | 0.00 | 1.0000 | +81.80 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -126.07 | -178.07 | +49.78 | +43.47 / -0.42 | +12.44 / -4.59 | 11.04 | 4.43 | 1.0000 | +39.31 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -161.63 | -178.07 | +13.70 | +35.83 / -6.46 | -1.01 / -13.02 | 31.05 | 8.19 | 1.0000 | -20.54 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -110.11 | -203.19 | +89.90 | +59.58 / +1.02 | +28.97 / +2.40 | 0.00 | 0.00 | 1.0000 | +89.90 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -147.91 | -203.19 | +52.69 | +46.23 / -0.77 | +14.79 / -6.07 | 13.86 | 4.43 | 1.0000 | +39.41 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -191.67 | -203.19 | +9.10 | +38.41 / -8.53 | -6.32 / -13.14 | 31.67 | 24.12 | 1.0000 | -41.69 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `legionella_pneumonia`, `split`, p_unk=0.0001]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.55, U=0.00, C=1.57)
  - Top-5 支持项：`glasgow_coma_scale`(+2.35, in=1), `respiratory_rate`(+2.34, in=1), `heart_rate`(+2.07, in=1), `body_temperature`(+1.92, in=1), `prothrombin_time_inr`(+1.87, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0001]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `right_upper_quadrant_pain`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.55, U=0.00, C=1.57)
  - Top-5 支持项：`glasgow_coma_scale`(+2.35, in=1), `respiratory_rate`(+2.34, in=1), `heart_rate`(+2.07, in=1), `body_temperature`(+1.92, in=1), `prothrombin_time_inr`(+1.87, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.14, in=1), `serum_bicarbonate`(+2.61, in=1), `serum_lactate`(+2.48, in=1), `arterial_ph`(+2.44, in=1), `prothrombin_time_inr`(+2.37, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.14, in=1), `serum_bicarbonate`(+2.61, in=1), `serum_lactate`(+2.48, in=1), `arterial_ph`(+2.44, in=1), `prothrombin_time_inr`(+2.37, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.01, in=1), `respiratory_rate`(+2.77, in=1), `serum_bicarbonate`(+2.38, in=1), `arterial_ph`(+2.13, in=1), `d_dimer`(+2.02, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `cough`(-2.49, U=0.00, C=3.00), `crackles`(-2.29, U=0.00, C=2.74), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.01, in=1), `respiratory_rate`(+2.77, in=1), `serum_bicarbonate`(+2.38, in=1), `arterial_ph`(+2.13, in=1), `d_dimer`(+2.02, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.47, U=3.07, C=0.00), `serum_ast`(-2.10, U=0.00, C=2.02), `purulent_sputum`(-2.08, U=2.42, C=0.00), `prothrombin_time_seconds`(-1.93, U=0.00, C=2.43), `serum_bilirubin_direct`(-1.79, U=0.00, C=1.75)
  - Top-5 支持项：`glasgow_coma_scale`(+3.56, in=1), `respiratory_rate`(+2.80, in=1), `body_temperature`(+2.34, in=1), `chills_rigors`(+1.80, in=1), `heart_rate`(+1.80, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-2.08, U=2.42, C=0.00), `serum_sodium`(-1.93, U=0.00, C=1.95), `serum_creatine_kinase`(-1.34, U=0.00, C=1.33), `serum_ast`(-1.03, U=0.00, C=1.04), `diarrhea`(-0.53, U=0.00, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.60, in=1), `body_temperature`(+2.33, in=1), `heart_rate`(+2.08, in=1), `serum_crp`(+1.80, in=1), `fever_history`(+1.74, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+2.47, in=1), `prothrombin_time_inr`(+2.02, in=1), `serum_creatinine`(+1.87, in=1), `blood_urea_nitrogen`(+1.87, in=1), `serum_bicarbonate`(+1.86, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.66, U=0.00, C=1.70), `serum_creatine_kinase`(-1.19, U=0.00, C=1.19)
  - Top-5 支持项：`glasgow_coma_scale`(+3.10, in=1), `prothrombin_time_seconds`(+2.70, in=1), `respiratory_rate`(+2.63, in=1), `prothrombin_time_inr`(+2.51, in=1), `serum_lactate`(+2.03, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `pulmonary_infiltrate`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.60, in=1), `prothrombin_time_inr`(+2.58, in=1), `serum_bicarbonate`(+2.02, in=1), `arterial_ph`(+1.79, in=1), `serum_ldh`(+1.78, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_sodium`(-2.93, U=0.00, C=3.23), `serum_creatine_kinase`(-2.74, U=0.00, C=2.96), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `decreased_breath_sounds`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+2.92, in=1), `prothrombin_time_seconds`(+2.69, in=1), `prothrombin_time_inr`(+2.68, in=1), `respiratory_rate`(+2.53, in=1), `serum_bicarbonate`(+2.28, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.7312]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `biliary_duct_dilation`(-1.53, U=0.00, C=1.70), `diarrhea`(-1.48, U=1.64, C=0.00), `serum_bilirubin_direct`(-1.45, U=0.00, C=1.61), `pao2_fio2_ratio`(-1.38, U=2.24, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+2.47, in=1), `respiratory_rate`(+2.27, in=1), `heart_rate`(+1.98, in=1), `body_temperature`(+1.86, in=1), `blood_urea_nitrogen`(+1.70, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.51, U=0.00, C=1.67), `diarrhea`(-1.48, U=1.64, C=0.00), `decreased_breath_sounds`(-0.68, U=0.00, C=0.72), `pleuritic_chest_pain`(-0.55, U=0.00, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.24, in=1), `respiratory_rate`(+2.79, in=1), `prothrombin_time_seconds`(+2.60, in=1), `prothrombin_time_inr`(+2.36, in=1), `body_temperature`(+1.92, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `serum_sodium`(-2.47, U=4.27, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `pulmonary_infiltrate`(-2.21, U=2.62, C=0.00), `serum_creatine_kinase`(-2.16, U=3.06, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.82, in=1), `prothrombin_time_inr`(+2.81, in=1), `serum_lactate`(+2.42, in=1), `serum_bicarbonate`(+2.20, in=1), `arterial_ph`(+2.07, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `serum_creatine_kinase`(-2.16, U=3.06, C=0.00), `purulent_sputum`(-1.89, U=0.00, C=2.16), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+2.89, in=1), `prothrombin_time_seconds`(+2.68, in=1), `prothrombin_time_inr`(+2.66, in=1), `respiratory_rate`(+2.35, in=1), `pulmonary_consolidation`(+1.91, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.77, U=0.00, C=3.00), `jaundice`(-2.72, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.79, in=1), `prothrombin_time_inr`(+2.79, in=1), `serum_bicarbonate`(+2.42, in=1), `serum_lactate`(+2.12, in=1), `arterial_ph`(+2.07, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.40, U=3.88, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.89, U=0.00, C=2.16), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`serum_bicarbonate`(+2.47, in=1), `prothrombin_time_inr`(+2.43, in=1), `prothrombin_time_seconds`(+2.41, in=1), `glasgow_coma_scale`(+2.30, in=1), `serum_lactate`(+2.19, in=1)
