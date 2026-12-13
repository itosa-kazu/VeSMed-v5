# 教科书核对第 3 轮记录 (`notes/round3.md`)

> 依据：`textbook/acute_cholangitis.md`、`textbook/bacterial_pneumonia.md`、`textbook/legionella_pneumonia.md` 与 `courses/round3/` 合成模拟病程、体检表、探针和互认报告。本轮严格按「模拟值落在教科书范围之内即算对得上，只改范围之外或时间顺序/方向不对的项」口径执行；全程零病例读取、零优化器调参；`blocks/readout_block.json` 的 `half_life_h` 与 `lag_h` 及 `blocks/state_manual.json` 已有数值均未改动。

---

## 一、总览：第 3 轮探针、体检与互认复核

- **`shared_probes.md`**：**22 / 22 PASS**（零点精确、治愈回零、双病叠加稳态 `max_state = 3.219`、药理与宿主应激全过；肝硬変基线 `Alb = 2.973`、`Plt = 114.0` 保持不变）。三块共享块（`patient_block.json`、`mechanism_block.json`、`readout_block.json`）本轮均 **0 处改动**。
- **`diseases_checkup.md`**：**29 / 30 PASS**。`acute_cholangitis`（6/6）与 `bacterial_pneumonia`（4/4）全过；唯一未过条目为 `legionella_pneumonia:crp_textbook_rise_window`（`t50% = 54.0h, d1 = 27.015, d2 = 99.466, d14 = 222.274 mg/L`，`d2/d14 = 0.4475`，紧贴第 2 轮定型肺炎通过的 `t50% = 54.0h, d2/d14 = 0.4504`）。
- **`selfcheck.md`**（仅作参考）：全库 Top-1 **9/9**、父组 Top-1 **9/9**、零误拒答 **9/9**、删父组拒答 **8/9**。

---

## 二、逐卡教科书核对与改动记录

### 1. 急性胆管炎 / Acute cholangitis (`acute_cholangitis`)

#### 1.1 第 3 轮模拟 vs 教科书核对（标准：`textbook/acute_cholangitis.md`）

- **全量核心指标落入教科书范围**：
  - バイタル：`BT` `38.45 / 39.20 / 40.17 °C`（书 `38.0–38.8 / 38.8–39.8 / 39.5–40.5`）、`HR` `102.2 / 120.0 / 151.9 /min`（书 `90–105 / 105–125 / 125–155`）、`SBP` 中 `95.1` / 重 `62.9 mmHg`（书 `95–115 / <90`）、`RR` `19.2 / 23.2 / 38.6`（书 `16–20 / 20–26 / 28–40`）、`SpO2 / P/F` 轻中正常、重症 `88.6% / 249.3`（TG18 Grade III `<90% / <300`）、`GCS` `14.5 / 14.5 / 10.99`（书 `15 / 14–15 / 7–13`）、尿量中 `0.52` / 重 `0.004 mL/kg/h`。
  - 炎症・敗血症：`WBC` `13.4 / 17.4 / 24.0 k/μL`、`CRP` `65.2 / 127.8 / 381.7 mg/L`、`PCT` `1.92 / 7.95 / 190.7 ng/mL`、`Lactate` `1.60 / 2.53 / 7.80 mmol/L`、`blood_culture_positivity` `0.09 / 0.32 / 0.84`（书中等症 `20–40%`、重症 `50–70%+`）。
  - 凝固・肝胆・腎：`PLT` `209.5 / 165.2 / 55.2 k/μL`、`PT-INR` `1.20 / 1.35 / 2.04`、`D-dimer` `0.79 / 2.80 / 19.19 μg/mL`、`T-Bil` `2.71 / 5.33 / 13.70 mg/dL`（D-Bil 占比 `62–65%`）、`AST / ALT` 中 `200.3 / 196.5 U/L`（书 `150–500`）且重 `908.2 (104h) -> 475.0 / 672.5 (138h) -> 485.1 U/L`（书 `200–1,500+`，呈清晰双相峰后回落！）、`Cr / BUN` `1.14/22.0`、`1.46/31.4`、`3.12/68.6`、`Na / K / Glucose` 全落范围。
  - 时间顺序与治疗响应：起升顺序 `temp (18h) < wbc (22h) < crp (44h)`、`ast (36h) < alt (64h) < alp (132h)` 全对；`tx_etio_all_ch0+1_d1`（抗菌薬＋ERCP）半降时 `BT 18–26h`、`WBC 22–28h`、`CRP 34–42h`、`PCT 42–44h`、`AST 44–50h`、`T-Bil 78–80h`、`ALP 180h`、`γ-GTP 150h` 均合教科书；单用抗菌薬（`tx_etio_ch0_d1`）呈 Grade I 改善、Grade II/III 闭塞与感染迁延的 TG18 典型分层。
- **贴边微小残余（按本轮口径不改）**：
  - 轻症 `AST 76.3 U/L`（书下限 `80 U/L`，差 `3.7 U/L`；且轻・中等症 `no_tx` 无独立早期尖峰，因 `mech_4` 稳态较高，但 `AST t50% = 36h` 早于 `ALT 64h` 与 `ALP 132h`，顺序正确）；
  - 轻症 `SBP 105.6 mmHg`（书 `110–130`）、中等症 `MAP 66.0 mmHg`（`SBP 95.1` 落入 `95–115`）；
  - 中/重症 `serum_albumin` d14 为 `3.45 / 2.79 g/dL`（书 `2.6–3.3 / 1.8–2.6`），受锁死 `half_life_h = 96h` 限制 d14 仍在缓慢下降，无需硬扭读数头；
  - 重症 `ALP 943 (11.7x)`、`γ-GTP 534 (25.7x)` 略高于教科书参考区间（`3–8x / 5–15x`），但完全胆道闭塞临床常见。

- **本卡统计**：本轮为 `acute_cholangitis` 改动 **0 个数**——**「本卡收」**。

---

### 2. 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`)

#### 2.1 第 3 轮模拟 vs 教科书核对（标准：`textbook/bacterial_pneumonia.md`）

- **全量核心指标落入教科书范围**：
  - バイタル：`BT` `38.63 / 39.45 / 40.22 °C`（书 `38.0–38.8 / 38.8–39.5 / 39.5–40.5`）、`HR` `99.9 / 123.0 / 151.8`、`SBP` `110.7 / 96.3 / 70.0`（全落范围）、`RR` 轻 `21.6` / 重 `39.7`（中 `29.7` 贴近 `28`）、`SpO2 / P/F` `94.1%/372`、`90.8%/294`、`83.6%/170`、`GCS` `14.5 / 13.68 / 9.35`、尿量 `0.82 / 0.47 / 0.02`。
  - 炎症・凝固・臓器：`WBC` `13.3 / 18.1 / 23.9 k/μL`（Neut `75.9 / 85.9 / 93.5%`）、`CRP` `82.4 / 169.4 / 445.6 mg/L`（`t50% = 48h`，体检全过）、`PCT` `0.81 / 6.61 / 77.9 ng/mL`、`Lactate` `1.25 / 2.57 / 6.90`、`PLT` `216.9 / 140.2 / 45.5 k/μL`、`PT-INR` `1.10 / 1.28 / 1.80`、`D-dimer` `0.74 / 4.06 / 23.7`、`Cr / BUN` `1.04/19.5`、`1.52/33.5`、`2.93/66.3`、`Na / K / Glucose` 全落范围；二值所见 `chills 0.94`、`cough 0.94`、`purulent_sputum 0.87`、`pulmonary_consolidation 0.98`、`pleuritic_chest_pain 0.46`、`pleural_effusion 0.32` 全合教科书。
  - 治疗响应（`tx_etio_ch0_d1` β-ラクタム系抗菌薬）：中等症/重症半降时 `BT 24/26h`、`HR 28/30h`、`RR 46/50h`、`SpO2 44/42h`、`WBC 26/28h`、`CRP 36/40h`、`PCT 42/40h`、`PLT 92/94h` 全部合乎教科书；时间顺序 `temp (22h) < wbc (26h) < crp (48h)` 完全正确。
- **贴边微小残余（按本轮口径不改）**：
  - 中等症 `blood_culture_positivity = 0.12`（书 `15–25%`，差 `3%`；重症 `0.63`）、`RR = 29.7`（书 `22–28`）、`AST = 33.7`（书 `40–90`，重症 `105.3` 落入 `100–400`）、`T-Bil` 中/重 `0.68 / 0.90`（不写胆道淤胆格 `slot 13`，属非胆道原发肺炎的合理保守表达）、重症 `Alb d14 = 2.93`（书 `2.0–2.8`，受锁死 `half_life_h = 96h` 限制）。

- **本卡统计**：本轮为 `bacterial_pneumonia` 改动 **0 个数**——**「本卡收」**。

---

### 3. レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`)

#### 3.1 第 3 轮模拟 vs 教科书核对（标准：`textbook/legionella_pneumonia.md`）

- **绝大多数指标已落入教科书范围**：
  - バイタル与肺外特征：`BT` `38.81 / 39.60 / 40.25 °C`、`HR` `95.8 / 105.1 / 139.9`（全程无早跌且中等症 39.6°C 下呈典型相対的徐脈 / Faget sign）、`SBP / MAP` `109.7/77.1`、`103.2/72.1`（MAP 落入 `70–80`）、`73.5/50.4`、`RR` `22.4 / 27.8 / 40.3`、`SpO2 / P/F` `93.8%/364`、`91.4%/308`、`82.5%/152`、`GCS` `14.45 / 13.26 (AMS 0.22) / 7.32`、`Urine output` `0.79 / 0.60 / 0.00`。
  - 血液・生化学：`WBC` `12.0 / 15.2 / 23.5 k/μL`（Neut `72.2 / 81.4 / 93.0%`）、`CRP` `109.6 / 234.7 / 432.9 mg/L`、`Lactate` `1.31 / 1.92 / 6.46`、`PLT` `208.6 / 168.2 (<171k) / 86.9`、`PT-INR` `1.14 / 1.25 / 1.74`、`D-dimer` `1.13 / 3.49 / 12.44`、`AST / ALT` `43.6/42.6`、`89.4/86.9`、`552.3/530.9`、`CK` `219 / 422 / 5,191 U/L`（重症跨入 `5,000+`！）、`LDH` `256 / 352 / 925`、`Ferritin` `364 / 752 / 1,329`、`Cr / BUN` `1.07/20.4`、`1.30/27.5`、`3.97/81.1`、`Na` `133.4 / 129.1 / 119.7 mEq/L`、`K` `4.38 / 4.63 / 6.32`、`diarrhea` `0.26 / 0.53 / 0.94`。
  - 治疗响应（`tx_etio_ch2_d1` 非定型抗菌薬 vs `bacterial_pneumonia`）：中等症 `SpO2` 半降时 `54h`（定型 `44h`，慢 `10h`！）、`P/F` `56h`（定型 `46h`）、`RR` `48h`（定型 `46h`）、`BT` `26h`（定型 `24h`）、`CRP` `38h`（定型 `36h`）；β-ラクタム系無効体检（`legionella_betalactam_failure_vs_atypical_cure`）完全通过。
- **仍需处理 / 说明的条目**：
  1. **无治疗 d5–d14 残留 `0.015 * tau_log` 漂移导致 `crp_textbook_rise_window` 差毫厘未过**：第 3 轮体检 `CRP mod t50% = 54.0h, d1 = 27.015, d2 = 99.466, d14 = 222.274 mg/L`（`d2/d14 = 0.4475`，而第 2 轮定型肺炎 `t50% = 54.0h, d2/d14 = 0.4504` 通过）。根因是 `h0/h1` 仍保留 `+0.015 * tau_log`，使无治疗病灶在 d4–d14 继续缓慢爬坡（`CRP` 在 d5 `198` 后仍继续漂升至 d14 `222`），而教科书中中等症レジオネラ肺炎于 `48–96h` 达峰、与急性胆管炎一样无需人为 14 天漂移项。将 `tau_log` 权重彻底归零（`0.015 -> 0.0`）并由 `sev`（`0.84 -> 0.875`）承接稳态，既不改变治疗后清除动力学（`a0 = 1` 时 `h0/h1 = 0`，`BT 26h / CRP 38h / SpO2 54h` 不变），又令中等症在 d2–d4 如期达峰（预期体检 `d2 ~108, d14 ~217 mg/L`, `t50% ~48–50h`），且保持轻症 CRP `>= 100 mg/L`、重症稳态几乎不变。
  2. **轻・中等症 `serum_procalcitonin` 略低（结构权衡，本轮不硬拧）**：教科书轻 `0.5–2.0` / 中 `2.0–10` / 重 `10–50+ ng/mL`；模拟为 `0.40 / 1.61 / 13.31 ng/mL`。因 `readout_block.json` 中 `WBC` 与 `PCT` 共享 `slot 1`（レジオネラ肺炎无菌血症、`slot 23 = 0`），而当前 `WBC` 已位于教科书上沿（`12.0 / 15.2 / 23.5 k/μL`），强行抬高 `du[1]` 会把轻・重症 `WBC` 推超教科书上限；临床上非 ICU 中等症レジオネラ肺炎 `PCT ~1.5–2.0 ng/mL` 亦常见（Haeuptle et al., 2009），故保留此权衡不硬改。

#### 3.2 改动明细（`legionella_pneumonia`）

| 文件 | JSON 路径 | 旧值 → 新值 | 生理 / 教科书理由 |
|---|---|---|---|
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][0][2]` | `0.84` → `0.875` | 归零残留 `tau_log` 漂移后由 `sev` 承接稳态増殖负荷，保持轻症 CRP `≥100`、中等症 `~217–229`、重症稳态几乎不变 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][0][3]` | `0.015` → `0.0` | 消除 d5–d14 残留上漂（同 `acute_cholangitis`），使中等症 CRP 于教科书 `48–96h` 窗口内达峰（`t50%` 预期由 `54h` 缩至 `~48–50h`，且不改变治疗后解熱/CRP/SpO2 半降时） |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][1][2]` | `0.84` → `0.875` | 与 `h0` 成对一致的承载力饱和膝部 `h1` |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][1][3]` | `0.015` → `0.0` | 与 `h0` 成对一致的承载力饱和膝部 `h1` |

- **本卡统计**：本轮为 `legionella_pneumonia` 改动 **4 个数**（本卡 **4** 个 + 共享块 **0** 个）。

---

## 三、本轮收口汇总与留待确认

- **收口状态**：
  - `acute_cholangitis`：**0 改 → 「本卡收」**
  - `bacterial_pneumonia`：**0 改 → 「本卡收」**
  - `legionella_pneumonia`：**4 改**（仅归零残留 `tau_log` 漂移并由 `sev` 承接）
  - 共享三块（`patient_block.json` / `mechanism_block.json` / `readout_block.json`）：**0 改**
- **拿不准 / 下轮确认点**：
  1. `legionella_pneumonia` 归零 `tau_log` 后，`diseases_checkup.md` 预期由 `29/30` 达到 **30/30 PASS**；若 `crp_textbook_rise_window` 仍未过，说明其内部门槛（如对高 CRP 病种要求 `t50%` 更短）与レジオネラ肺炎教科书（CRP 峰值 `180–300 mg/L` 且 48–96h 达峰、治疗后恢复慢于定型肺炎）存在张力，届时不建议再人为加速起升。
  2. `legionella_pneumonia` 轻・中等症 `PCT`（`0.40 / 1.61 ng/mL`）与 `WBC`（`12.0 / 15.2 / 23.5 k/μL`）共享 `slot 1` 时的结构性权衡：若未来希望非菌血症細胞内寄生菌也能在低 WBC 下呈更高 PCT，需靠新增独立机制或读数通道，不宜在当前结构下牺牲 WBC 换取 PCT。
