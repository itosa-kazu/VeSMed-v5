# VeSMed V7 三病合成互认与删病拒答自检报告

- 生成时间 (UTC)：`2026-12-13T05:33:57Z`
- 块包指纹 (`bundle_sha256`)：`39d20414a89906e3cf2c1e6292962a8d05ef17056257e55ad0dee342b41f57b2`
- 完整名单叶层 Top-1：**`9/9`** | 父层 Top-1：**`9/9`** | 不误拒答：**`9/9`**
- 删去真病叶拒答：**`0/9`**（假加冕：`9/9`）
- 删去真病父组拒答：**`0/9`**（假加冕：`9/9`）

| 真病（日本語 / English / id） | 轻重 | 完整名单首选 (p / p_unk / verdict) | 删真叶 (verdict / top / p_unk) | 删父组 (verdict / top / p_unk) | 耗时 (ms) |
|---|---|---|---|---|---:|
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | mild (0.6) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | 745.9 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | moderate (1.0) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | 748.4 |
| 急性胆管炎 / Acute cholangitis (`acute_cholangitis`) | severe (1.8) | `acute_cholangitis` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | 834.0 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | mild (0.6) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 620.1 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | moderate (1.0) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 698.3 |
| 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`) | severe (1.8) | `bacterial_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`legionella_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 735.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | mild (0.6) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 695.3 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | moderate (1.0) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 728.4 |
| レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) | severe (1.8) | `legionella_pneumonia` (1.000 / 0.000 / `identified`) | `identified` (`bacterial_pneumonia`, p_unk=0.000) | `identified` (`acute_cholangitis`, p_unk=0.000) | 810.1 |
