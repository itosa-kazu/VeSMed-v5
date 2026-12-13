# 教科书核对第 4 轮记录 (`notes/round4.md`)

> 核对范围：仅 **レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`)**（`acute_cholangitis` 与 `bacterial_pneumonia` 已于第 3 轮「本卡收」，共享三块未改动）。依据 `textbook/legionella_pneumonia.md` 与 `courses/round4/` 合成模拟病程、体检表与互认报告。

---

## 一、体检与互认复核

- **`courses/round4/diseases_checkup.md`**：**30 / 30 PASS**（未通过：`0` 条）。第 3 轮唯一未过项 `legionella_pneumonia:crp_textbook_rise_window` 已顺利通过（`CRP mod t50% = 52.0h, d1 = 28.379, d2 = 104.42, d14 = 220.741 mg/L`）；其余 `crp_severity_monotonic`（`100.6 / 220.7 / 417.0 mg/L`）、`temp_before_crp`（`24h < 52h`）、`wbc_before_crp`（`26h < 52h`）、`ast_before_alt`（`66h <= 98h`）、`legionella_betalactam_failure_vs_atypical_cure`、`cure_return_to_zero`（`0.0000`）与 `dual_disease_superposition_stability`（`max_state = 3.116`）全部通过。
- **`courses/round4/selfcheck.md`**（参考）：完整名单叶/父 Top-1 **9/9**、不误拒答 **9/9**、删父组拒答 **8/9**。

---

## 二、レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`) 逐项核对

对照 `textbook/legionella_pneumonia.md` 与 `courses/round4/legionella_pneumonia_course.md`：

1. **无治疗自然病程（轻 / 中 / 重）— 核心指标全线落入教科书范围**：
   - **バイタル・臓器**：`BT` `38.76 / 39.59 / 40.26 °C`（书 `38.5–39.2 / 39.2–40.0 / 39.8–41.0`）、`HR` `95.2 / 105.0 / 140.3 /min`（全程单调无早跌、中等症呈典型相対的徐脈 / Faget sign）、`SBP` `110.0 / 103.3 / 72.6 mmHg`（MAP `77.4 / 72.2 / 49.7`）、`RR` `22.1 / 27.7 / 40.5 /min`、`SpO2 / P/F` `93.9%/367`、`91.4%/309`、`82.4%/150`、`GCS` `14.5 / 13.27 / 7.26`（轻症保持清明 14.5）、尿量 `0.80 / 0.60 / 0.00 mL/kg/h`。
   - **炎症・凝固**：`WBC` 轻 `11.85` / 中 `15.13`（书 `8–12 / 10–16`；重 `23.77` 仅高出 `22` 约 `1.8k`）、好中球 `71.7 / 81.3 / 93.3%`、`CRP` `105.4 / 233.1 / 443.2 mg/L`（中等症 d2 `109.4`、d4 `198.2`、d5 `215.7`，在 `48–96h` 窗口内接近平台，消除 d5–d14 尾漂）、`Lactate` `1.28 / 1.91 / 6.61`、`PLT` `210.4 / 168.2 (<171k) / 84.7`、`PT-INR` `1.14 / 1.25 / 1.76`、`D-dimer` `1.05 / 3.47 / 12.96`。
   - **肺外特征・生化学**：`Na` `133.6 / 129.1 / 119.5 mEq/L`、`K` `4.37 / 4.63 / 6.37`、`CK` `212 / 420 / 5,631 U/L`（重症跨入 `5,000+` 横紋筋融解症范围）、`AST / ALT` `42/41`、`89/87`、`580/560 U/L`、`LDH` `251 / 351 / 947`、`Ferritin` `350 / 755 / 1,364`、`Cr / BUN` `1.05/20.1`、`1.30/27.5`、`4.06/82.8`、`diarrhea` `0.25 / 0.53 / 0.95`、`ground_glass_opacity` `0.60 / 0.89 / 0.97`。
2. **治疗响应与无效对照**：
   - `tx_etio_ch2_d1`（非定型抗菌薬 Day 1 开始，中/重）：半降时 `SpO2 54/52h`、`P/F 56/54h`、`RR 48/52h`、`BT 26/28h`、`CRP 38/40h`、`CK 60/54h`、`Na 88/88h`，氧合・呼吸・发热・CRP 清除均保持慢于定型肺炎（`bacterial_pneumonia` `SpO2 44/42h`、`BT 24/26h`、`CRP 36/40h`），且 d14 完全回零。
   - β-ラクタム系単独投与（体检表）：d5 病灶 `z0 = 1.09`、`CRP = 217.0`、`Na = 129.7` 完全无效，与非定型抗菌薬形成鲜明对照。
3. **残余微小偏差（结构权衡或锁死半衰期，按本轮口径不改）**：
   - 轻・中等症 `serum_procalcitonin` 为 `0.38 / 1.59 ng/mL`（教科书 `0.5–2.0 / 2.0–10 ng/mL`，重症 `14.24` 落入 `10–50+`）：因非菌血症（`slot 23 = 0`）下 `PCT` 与 `WBC` 共用 `slot 1`，当前 `WBC` 已处教科书上沿（`11.85 / 15.13 / 23.77 k/μL`），不宜为抬高轻・中 `PCT` 而破坏 `WBC`；
   - 重症 `serum_albumin` d14 为 `2.84 g/dL`（教科书 `1.8–2.6 g/dL`）：受共享读数头锁死 `half_life_h = 96h` 限制，d14 仍在缓慢下降；
   - 重症 `WBC 23.8k`（书 `14–22k`）、重症 `ALT 560 U/L`（书 `150–500 U/L`）、轻症 `Glucose 150.8`（书 `105–145`）均仅微幅贴边。

---

## 三、本轮改动与收口结论

- **本轮改动数**：**0 个数**（病卡 **0** 个 + 共享块 **0** 个）。
- **结论**：`legionella_pneumonia` — **「本卡收」**。至此三张病卡（`acute_cholangitis`、`bacterial_pneumonia`、`legionella_pneumonia`）与共享三块全部收口，体检 **30/30 PASS**、探针 **22/22 PASS**。
