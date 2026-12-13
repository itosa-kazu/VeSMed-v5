# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T10:29:27Z`
- 块包指纹 (`bundle_sha256`)：`4285432479fa996403ef9a43aa8a075062b4c1ad4982392ad342a409e4aa0a35`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`3/9`**（假加冕：`2/9`）
- 删去真病父组拒答：**`8/9`**（假加冕：`0/9`）

## 1. 互认与删病拒答总表

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=0.108) | `expand_list` (`bacterial_pneumonia`, p_unk=0.108) | 380.8 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | `expand_list` (`legionella_pneumonia`, p_unk=1.000) | 279.1 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | `expand_list` (`bacterial_pneumonia`, p_unk=1.000) | 290.2 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`acute_cholangitis`, p_unk=0.043) | `split` (`acute_cholangitis`, p_unk=0.022) | 350.7 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 382.6 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 422.2 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=0.301) | 370.1 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 342.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 287.6 |

## 2. 逐例对数似然分账摘要（候选 MAP vs 零模型 `__unknown__`）

说明：`cont (in/out)` = 连续项故事内 / 故事外 ΔBF 合计；`bin (in/out)` = 二值项故事内 / 故事外 ΔBF 合计；`U` = 未解释异常残余 (nats)；`C` = 声称未兑现残余 (nats)；`eff_BF = raw_BF - max(0, U+C - allowance)`。全量逐项明细见同名 `.json` 文件的 `score_ledger.items`。

| 真病 × 轻重 | 场景 | 首选候选 | 候选 MAP LL | `__unknown__` LL | raw_BF | cont (in / out) | bin (in / out) | U | C | gof_p | eff_BF | p_unk | verdict |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `acute_cholangitis` (mild) | full | `acute_cholangitis` | -76.71 | -129.44 | +50.16 | +34.25 / +5.27 | +10.21 / +2.15 | 0.00 | 0.00 | 1.0000 | +50.16 | 0.0000 | `identified` |
| `acute_cholangitis` (mild) | loo_leaf | `bacterial_pneumonia` | -114.40 | -129.44 | +12.52 | +12.99 / +7.27 | +1.94 / -8.00 | 13.90 | 2.21 | 1.0000 | +1.41 | 0.1084 | `expand_list` |
| `acute_cholangitis` (mild) | loo_parent | `bacterial_pneumonia` | -114.40 | -129.44 | +12.52 | +12.99 / +7.27 | +1.94 / -8.00 | 13.90 | 2.21 | 1.0000 | +1.41 | 0.1084 | `expand_list` |
| `acute_cholangitis` (moderate) | full | `acute_cholangitis` | -83.86 | -160.54 | +74.12 | +50.19 / +4.20 | +18.76 / +2.45 | 0.00 | 0.00 | 1.0000 | +74.12 | 0.0000 | `identified` |
| `acute_cholangitis` (moderate) | loo_leaf | `legionella_pneumonia` | -152.04 | -160.54 | +5.67 | +18.28 / +4.99 | +1.77 / -17.62 | 22.64 | 8.93 | 0.8667 | -20.89 | 1.0000 | `expand_list` |
| `acute_cholangitis` (moderate) | loo_parent | `legionella_pneumonia` | -152.04 | -160.54 | +5.67 | +18.28 / +4.99 | +1.77 / -17.62 | 22.64 | 8.93 | 0.8667 | -20.89 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | full | `acute_cholangitis` | -121.64 | -221.85 | +97.31 | +64.12 / +2.30 | +29.61 / +3.08 | 0.00 | 0.00 | 1.0000 | +97.31 | 0.0000 | `identified` |
| `acute_cholangitis` (severe) | loo_leaf | `bacterial_pneumonia` | -195.60 | -221.85 | +23.37 | +41.03 / -0.76 | +1.03 / -16.15 | 23.70 | 18.94 | 0.8119 | -14.27 | 1.0000 | `expand_list` |
| `acute_cholangitis` (severe) | loo_parent | `bacterial_pneumonia` | -195.60 | -221.85 | +23.37 | +41.03 / -0.76 | +1.03 / -16.15 | 23.70 | 18.94 | 0.8119 | -14.27 | 1.0000 | `expand_list` |
| `bacterial_pneumonia` (mild) | full | `bacterial_pneumonia` | -73.14 | -105.34 | +29.65 | +27.04 / -0.96 | +3.97 / +1.38 | 0.00 | 0.00 | 1.0000 | +29.65 | 0.0000 | `identified` |
| `bacterial_pneumonia` (mild) | loo_leaf | `acute_cholangitis` | -95.62 | -105.34 | +7.58 | +8.40 / -1.86 | +2.15 / +0.27 | 0.00 | 10.16 | 0.3530 | +2.41 | 0.0427 | `split` |
| `bacterial_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -95.62 | -105.34 | +7.58 | +8.40 / -1.86 | +2.15 / +0.27 | 0.00 | 10.16 | 0.3530 | +2.41 | 0.0219 | `split` |
| `bacterial_pneumonia` (moderate) | full | `bacterial_pneumonia` | -81.36 | -150.42 | +66.50 | +48.99 / +4.90 | +11.42 / +2.73 | 0.00 | 0.00 | 1.0000 | +66.50 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_leaf | `legionella_pneumonia` | -102.67 | -150.42 | +44.91 | +36.75 / +4.81 | +5.15 / +0.02 | 2.62 | 3.43 | 1.0000 | +43.85 | 0.0000 | `identified` |
| `bacterial_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -133.76 | -150.42 | +14.17 | +17.51 / +3.85 | +0.57 / -6.28 | 19.62 | 8.79 | 0.9238 | -9.23 | 0.9996 | `expand_list` |
| `bacterial_pneumonia` (severe) | full | `bacterial_pneumonia` | -114.62 | -209.34 | +91.81 | +63.64 / +3.03 | +24.64 / +2.32 | 0.00 | 0.00 | 1.0000 | +91.81 | 0.0000 | `identified` |
| `bacterial_pneumonia` (severe) | loo_leaf | `legionella_pneumonia` | -160.08 | -209.34 | +46.60 | +44.83 / +0.71 | +10.11 / -7.48 | 11.16 | 17.19 | 0.9431 | +23.25 | 0.0000 | `split` |
| `bacterial_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -189.72 | -209.34 | +17.00 | +36.60 / +2.09 | -6.67 / -13.50 | 17.66 | 33.04 | 0.0000 | -28.70 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (mild) | full | `legionella_pneumonia` | -80.80 | -143.02 | +59.27 | +47.83 / +4.11 | +6.58 / +2.64 | 0.00 | 0.00 | 1.0000 | +59.27 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_leaf | `bacterial_pneumonia` | -103.32 | -143.02 | +36.76 | +33.84 / +4.39 | +1.38 / -0.98 | 4.26 | 1.70 | 1.0000 | +35.80 | 0.0000 | `identified` |
| `legionella_pneumonia` (mild) | loo_parent | `acute_cholangitis` | -124.87 | -143.02 | +15.59 | +22.67 / -1.07 | -1.12 / -3.39 | 15.45 | 5.69 | 1.0000 | -0.54 | 0.3011 | `expand_list` |
| `legionella_pneumonia` (moderate) | full | `legionella_pneumonia` | -94.83 | -184.19 | +86.08 | +59.18 / +2.39 | +24.29 / +2.40 | 0.00 | 0.00 | 1.0000 | +86.08 | 0.0000 | `identified` |
| `legionella_pneumonia` (moderate) | loo_leaf | `bacterial_pneumonia` | -139.81 | -184.19 | +41.61 | +35.49 / -0.73 | +12.19 / -3.67 | 11.19 | 2.72 | 1.0000 | +32.71 | 0.0000 | `split` |
| `legionella_pneumonia` (moderate) | loo_parent | `acute_cholangitis` | -180.98 | -184.19 | +0.73 | +33.50 / -7.54 | -8.42 / -15.43 | 33.11 | 23.00 | 0.9992 | -50.38 | 1.0000 | `expand_list` |
| `legionella_pneumonia` (severe) | full | `legionella_pneumonia` | -120.88 | -220.02 | +95.83 | +64.68 / +1.06 | +29.91 / +2.40 | 0.00 | 0.00 | 1.0000 | +95.83 | 0.0000 | `identified` |
| `legionella_pneumonia` (severe) | loo_leaf | `bacterial_pneumonia` | -166.07 | -220.02 | +51.60 | +42.30 / -0.04 | +16.75 / -6.15 | 12.90 | 4.32 | 1.0000 | +39.38 | 0.0000 | `split` |
| `legionella_pneumonia` (severe) | loo_parent | `acute_cholangitis` | -200.84 | -220.02 | +16.12 | +40.54 / -4.33 | -6.15 / -11.97 | 24.48 | 28.37 | 0.9072 | -31.74 | 1.0000 | `expand_list` |

## 3. 删父组与删真叶关键驱动项（Top-5 扣分 / Top-5 加分）

- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.1084]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-0.92, U=0.00, C=0.92)
  - Top-5 支持项：`heart_rate`(+2.31, in=1), `body_temperature`(+2.02, in=1), `serum_crp`(+1.69, in=1), `fever_history`(+1.67, in=1), `respiratory_rate`(+1.62, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, mild) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=0.1084]**
  - Top-5 反对项：`jaundice`(-2.47, U=3.07, C=0.00), `right_upper_quadrant_tenderness`(-2.47, U=3.07, C=0.00), `biliary_duct_dilation`(-2.08, U=2.42, C=0.00), `right_upper_quadrant_pain`(-2.08, U=2.42, C=0.00), `pao2_fio2_ratio`(-0.92, U=0.00, C=0.92)
  - Top-5 支持项：`heart_rate`(+2.31, in=1), `body_temperature`(+2.02, in=1), `serum_crp`(+1.69, in=1), `fever_history`(+1.67, in=1), `respiratory_rate`(+1.62, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删父组 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.30, U=0.00, C=2.58), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `serum_lactate`(+2.03, in=1), `serum_bicarbonate`(+1.86, in=1), `heart_rate`(+1.81, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, moderate) [删真叶 -> `legionella_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`gram_negative_bacteremia`(-2.58, U=3.29, C=0.00), `jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `glasgow_coma_scale`(-2.30, U=0.00, C=2.58), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.84, in=1), `serum_lactate`(+2.03, in=1), `serum_bicarbonate`(+1.86, in=1), `heart_rate`(+1.81, in=1), `fever_history`(+1.78, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删父组 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.52, U=0.00, C=3.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.56, in=1), `glasgow_coma_scale`(+3.19, in=1), `respiratory_rate`(+2.86, in=1), `serum_bicarbonate`(+2.69, in=1), `arterial_ph`(+2.57, in=1)
- **急性胆管炎 / Acute cholangitis (`acute_cholangitis`, severe) [删真叶 -> `bacterial_pneumonia`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_tenderness`(-2.58, U=3.29, C=0.00), `pulmonary_consolidation`(-2.52, U=0.00, C=3.00), `biliary_duct_dilation`(-2.21, U=2.62, C=0.00), `dark_urine`(-2.21, U=2.62, C=0.00)
  - Top-5 支持项：`serum_lactate`(+3.56, in=1), `glasgow_coma_scale`(+3.19, in=1), `respiratory_rate`(+2.86, in=1), `serum_bicarbonate`(+2.69, in=1), `arterial_ph`(+2.57, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `split`, p_unk=0.0219]**
  - Top-5 反对项：`serum_ast`(-2.32, U=0.00, C=2.02), `serum_bilirubin_direct`(-1.98, U=0.00, C=1.75), `serum_bilirubin_total`(-1.79, U=0.00, C=1.75), `serum_alt`(-1.40, U=0.00, C=1.42), `serum_lactate`(-1.27, U=0.00, C=1.25)
  - Top-5 支持项：`body_temperature`(+3.54, in=1), `respiratory_rate`(+3.14, in=1), `heart_rate`(+2.74, in=1), `serum_crp`(+2.59, in=1), `chills_rigors`(+2.02, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, mild) [删真叶 -> `acute_cholangitis`, `split`, p_unk=0.0427]**
  - Top-5 反对项：`serum_ast`(-2.32, U=0.00, C=2.02), `serum_bilirubin_direct`(-1.98, U=0.00, C=1.75), `serum_bilirubin_total`(-1.79, U=0.00, C=1.75), `serum_alt`(-1.40, U=0.00, C=1.42), `serum_lactate`(-1.27, U=0.00, C=1.25)
  - Top-5 支持项：`body_temperature`(+3.54, in=1), `respiratory_rate`(+3.14, in=1), `heart_rate`(+2.74, in=1), `serum_crp`(+2.59, in=1), `chills_rigors`(+2.02, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.9996]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.64, U=4.50, C=0.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `purulent_sputum`(-2.21, U=2.62, C=0.00), `crackles`(-1.76, U=1.99, C=0.00), `pao2_fio2_ratio`(-1.43, U=2.52, C=0.00)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.38, in=1), `serum_lactate`(+2.16, in=1), `prothrombin_time_inr`(+1.87, in=1), `heart_rate`(+1.72, in=1), `body_temperature`(+1.64, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, moderate) [删真叶 -> `legionella_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`purulent_sputum`(-2.21, U=2.62, C=0.00), `serum_sodium`(-1.62, U=0.00, C=1.65), `serum_creatine_kinase`(-1.12, U=0.00, C=1.12), `diarrhea`(-0.58, U=0.00, C=0.00), `serum_ast`(-0.54, U=0.00, C=0.54)
  - Top-5 支持项：`glasgow_coma_scale`(+3.34, in=1), `respiratory_rate`(+3.21, in=1), `serum_lactate`(+2.54, in=1), `prothrombin_time_seconds`(+2.37, in=1), `heart_rate`(+2.22, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.72, U=0.00, C=3.00)
  - Top-5 支持项：`serum_lactate`(+3.76, in=1), `respiratory_rate`(+3.48, in=1), `serum_bicarbonate`(+2.81, in=1), `arterial_ph`(+2.77, in=1), `d_dimer`(+2.24, in=1)
- **細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`, severe) [删真叶 -> `legionella_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-3.21, U=0.00, C=3.50), `serum_sodium`(-3.17, U=0.00, C=3.50), `diarrhea`(-2.67, U=0.00, C=3.00), `pleuritic_chest_pain`(-2.58, U=3.29, C=0.00), `ground_glass_opacity`(-2.22, U=0.00, C=2.64)
  - Top-5 支持项：`respiratory_rate`(+3.19, in=1), `prothrombin_time_inr`(+3.06, in=1), `prothrombin_time_seconds`(+3.05, in=1), `glasgow_coma_scale`(+2.70, in=1), `serum_lactate`(+2.65, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=0.3011]**
  - Top-5 反对项：`glasgow_coma_scale`(-2.60, U=4.50, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00), `pao2_fio2_ratio`(-1.38, U=2.24, C=0.00), `biliary_duct_dilation`(-1.29, U=0.00, C=1.41)
  - Top-5 支持项：`prothrombin_time_seconds`(+2.52, in=1), `serum_lactate`(+2.09, in=1), `prothrombin_time_inr`(+2.05, in=1), `heart_rate`(+1.85, in=1), `body_temperature`(+1.63, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, mild) [删真叶 -> `bacterial_pneumonia`, `identified`, p_unk=0.0000]**
  - Top-5 反对项：`ground_glass_opacity`(-2.21, U=2.62, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00), `purulent_sputum`(-1.29, U=0.00, C=1.41), `serum_creatine_kinase`(-0.59, U=0.00, C=0.00), `decreased_breath_sounds`(-0.40, U=0.00, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+3.50, in=1), `respiratory_rate`(+2.60, in=1), `prothrombin_time_seconds`(+2.46, in=1), `prothrombin_time_inr`(+2.03, in=1), `body_temperature`(+1.91, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `pulmonary_consolidation`(-2.58, U=3.29, C=0.00), `right_upper_quadrant_pain`(-2.56, U=0.00, C=3.00), `serum_sodium`(-2.49, U=4.39, C=0.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.70, in=1), `prothrombin_time_seconds`(+2.68, in=1), `serum_lactate`(+2.53, in=1), `serum_bicarbonate`(+2.30, in=1), `arterial_ph`(+1.95, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, moderate) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.24, U=3.31, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.59, U=0.00, C=1.77), `diarrhea`(-1.48, U=1.64, C=0.00), `myalgia`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`respiratory_rate`(+2.25, in=1), `serum_lactate`(+2.18, in=1), `pulmonary_consolidation`(+1.91, in=1), `heart_rate`(+1.89, in=1), `fever_history`(+1.86, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删父组 -> `acute_cholangitis`, `expand_list`, p_unk=1.0000]**
  - Top-5 反对项：`jaundice`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_tenderness`(-2.78, U=0.00, C=3.00), `biliary_duct_dilation`(-2.78, U=0.00, C=3.00), `right_upper_quadrant_pain`(-2.78, U=0.00, C=3.00), `gram_negative_bacteremia`(-2.72, U=0.00, C=3.00)
  - Top-5 支持项：`prothrombin_time_inr`(+2.74, in=1), `prothrombin_time_seconds`(+2.73, in=1), `serum_bicarbonate`(+2.51, in=1), `arterial_ph`(+2.50, in=1), `serum_lactate`(+2.18, in=1)
- **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`, severe) [删真叶 -> `bacterial_pneumonia`, `split`, p_unk=0.0000]**
  - Top-5 反对项：`serum_creatine_kinase`(-2.39, U=3.86, C=0.00), `ground_glass_opacity`(-2.21, U=2.62, C=0.00), `purulent_sputum`(-1.94, U=0.00, C=2.22), `abdominal_pain`(-1.48, U=1.64, C=0.00), `diarrhea`(-1.48, U=1.64, C=0.00)
  - Top-5 支持项：`glasgow_coma_scale`(+2.70, in=1), `prothrombin_time_seconds`(+2.00, in=1), `respiratory_rate`(+2.00, in=1), `prothrombin_time_inr`(+1.97, in=1), `pulmonary_consolidation`(+1.95, in=1)
