# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T05:47:32Z`
- 块包指纹 (`bundle_sha256`)：`53f39744b4047fb91528ce0f06b0ab4f6b83e680dc4d1435e8245206b6895a6c`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`0/9`**（假加冕：`1/9`）
- 删去真病父组拒答：**`1/9`**（假加冕：`0/9`）

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`bacterial_pneumonia`, p_unk=0.000) | 963.9 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`bacterial_pneumonia`, p_unk=0.000) | 707.7 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`legionella_pneumonia`, p_unk=0.000) | 796.7 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `expand_list` (`acute_cholangitis`, p_unk=1.000) | 678.4 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 687.6 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`legionella_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 776.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 827.7 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 779.0 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `split` (`bacterial_pneumonia`, p_unk=0.000) | `split` (`acute_cholangitis`, p_unk=0.000) | 759.5 |
