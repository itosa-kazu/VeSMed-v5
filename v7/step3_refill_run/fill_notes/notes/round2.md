# 教科书核对第 2 轮记录 (`notes/round2.md`)

> 依据：`textbook/acute_cholangitis.md`、`textbook/bacterial_pneumonia.md`、`textbook/legionella_pneumonia.md` 与 `courses/round2/` 合成模拟病程、体检表、探针和互认报告。全程零病例读取、零优化器调参；`blocks/readout_block.json` 的 `half_life_h` 与 `lag_h` 及 `blocks/state_manual.json` 已有数值均未改动。

---

## 一、总览：第 2 轮探针、体检与互认复核

- **`shared_probes.md`**：**22 / 22 PASS**（精确零点、治愈回零、双病稳态 `max_state = 3.219`、药理与宿主应激全部通过）。`blocks/patient_block.json` 与 `blocks/mechanism_block.json` 本轮均 **0 处改动**。
- **`diseases_checkup.md`**：**29 / 30 PASS**（较第 1 轮 25/30 大幅收口）。唯一未过条目为 `legionella_pneumonia:crp_textbook_rise_window`（中等症 `CRP t50% = 62.0h`，略超 `60h` 上限）。根因并非早期起升慢（d1 `22.8 mg/L` 甚至高于定型肺炎的 `19.5 mg/L`），而是 `legionella_pneumonia.json` 的 `h0/h1` 含有 `+0.08 * tau_log` 漂移项，令病灶在 d5–d14 持续上爬（CRP d5 `194.5` → d14 `250.9 mg/L`），把 50% 到达时刻人为拖晚至 `62h`（详见下节）。
- **`selfcheck.md`**（仅作参考，未做非生理分离）：全库 Top-1 **9/9**、父组 Top-1 **9/9**、零误拒答 **9/9**、留一法（LOO）父组拒答 **8/9**（较第 1 轮 6/9 明显提升）。

---

## 二、逐卡教科书核对与改动记录

### 1. 急性胆管炎 / Acute cholangitis (`acute_cholangitis`)

#### 1.1 第 2 轮模拟 vs 教科书核对

第 1 轮改动后，本卡绝大多数指标已与 `textbook/acute_cholangitis.md` 及 TG18 吻合：
- **已吻合项**：`PT-INR`（轻 `1.19` / 中 `1.34` / 重 `2.10`）、`D-dimer`（`0.79 / 2.80 / 19.19`）、`D-Bil / T-Bil`（`1.55/2.54`、`3.33/5.05`、`9.22/15.54`，直胆占比 59–66%）、`SpO2 / P/F`（轻中正常、重症 `88.6% / 249.3`）、`Lactate`（`1.60 / 2.53 / 7.80`）、`GCS`（`14.5 / 14.5 / 10.99`）、`blood_culture_positivity`（`0.09 / 0.32 / 0.84`）、重症 `AST / ALT`（`1,212 (112h) / 919 (154h)`），以及 ERCP + 抗菌薬（`tx_etio_all_ch0+1_d1`）后各指标半降时（`BT 18–26h`、`WBC 22–28h`、`CRP 34–42h`、`PCT 42–44h`、`T-Bil 78–80h`、`ALP 180h`、`γ-GTP 150h`）和单用抗菌薬 / 单用 ERCP 的分级反应均与教科书一致。`diseases_checkup.md` 6/6 全过。
- **仍对不上的条目**：
  1. **AST / ALT（`serum_ast` / `serum_alt`）轻・中等症早期结石嵌顿一过性スパイク偏低且缺少早峰**：教科书（`textbook/acute_cholangitis.md`）要求轻症峰值 `80–250 U/L`、中等症峰值 `150–500 U/L`（于 `12–48h` 出现一过性胆管内压骤升スパイク，随后回落至中等度持续高值 `100–300 U/L`）；第 2 轮无治疗模拟轻症单调慢升至 `56.8 / 55.7 U/L (336h)`、中等症单调慢升至 `150.9 / 147.7 U/L (336h)`。根因：按手册 `tau_log = log1p(t/24)`，原 `h6 = relu(0.70*z1 - 0.65*tau_log)` 在轻症 `t=24h`（`z1=0.66, tau_log=0.693`）即近乎归零（`0.009`），中等症亦过弱（`0.315`），被 `mech_4` 慢升的淤胆稳态淹没。
  2. **重症 アルブミン / Albumin（`serum_albumin`）d14 偏高**：教科书重症 `1.8–2.6 g/dL`、中等症 `2.6–3.3 g/dL`；模拟为轻 `3.81` / 中 `3.47` / 重 `2.92 g/dL`（三张卡重症普遍在 `2.92–3.06 g/dL`，属共享 `serum_albumin` 拐点后过度回拉 `w1 = 0.35` 所致）。
  3. **次要偏差（暂观察不硬拧）**：中等症无治疗 `MAP = 66.0 mmHg`（`SBP = 95.1 mmHg`，教科书 `SBP 95–115 / MAP 70–80`），略偏低约 `4 mmHg`，但对应 `blood_culture_positivity = 0.32` 与 `Lactate = 2.53` 恰好居中，暂不破坏；重症无治疗 `PCT = 190.7 ng/mL`（教科书 `15–100+ ng/mL`，グラム陰性桿菌性敗血症性ショック / AOSC 临床可见 `100–200 ng/mL`，可接受）。

#### 1.2 改动明细（`acute_cholangitis`）

| 文件 | JSON 路径 | 旧值 → 新值 | 生理 / 教科书理由 |
|---|---|---|---|
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[0][6][1]` | `0.7` → `0.95` | 增强 `h6` 对胆道闭塞 `z1` 的响应，使轻・中等症在 12–48h 结石嵌顿期形成早期 AST/ALT 一过性スパイク |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[0][6][3]` | `-0.65` → `-0.82` | 配合 `tau_log = log1p(t/24)` 使一过性胆管高压肝细胞逸脱スパイク于 48–72h 消退，回落至持续淤胆平台 |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][7][3]` | `0.06` → `0.26` | 提高机械性胆道闭塞 `z1` 对 `du[12]`（肝細胞障害）的基线驱动，使轻症 AST 达 `~80–90 U/L`、中等症回落平台达 `~210 U/L`（教科书 `100–300`） |
| `blocks/diseases/acute_cholangitis.json` | `core_net.weights[1][7][8]` | `0.0` → `-0.5` | 通过重症饱和门 `h8 = relu(z0+z1-2.2)`（轻・中严格为 0）抑制重症 `du[12]` 过冲，将重症 AST 峰值稳定在教科书 `~1,450–1,550 U/L`（d14 仍保持正驱动 `>0`） |
| `blocks/readout_block.json`（共享） | `heads.serum_albumin.net.weights[1][0][1]` | `0.35` → `0.1` | 降低 `x > 1.05` 拐点后的过度饱和回拉，保持健康/轻症/肝硬変基线不变，将三病重症 d14 アルブミン由 `2.92–3.06` 下移至教科书 `2.65–2.80 g/dL` |

- **本卡统计**：本轮为 `acute_cholangitis` 共改动 **5 个数**（本卡 **4** 个 + 共享读数块 `serum_albumin` **1** 个）。

---

### 2. 細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical) (`bacterial_pneumonia`)

#### 2.1 第 2 轮模拟 vs 教科书核对

第 2 轮本卡几乎全部生理指标均与 `textbook/bacterial_pneumonia.md` 精确吻合，且 `diseases_checkup.md` 4/4 全过：
- **已吻合项**：`BT`（`38.77 / 39.51 / 40.21°C`）、`HR`（`101.3 / 123.6 / 151.1`）、`SBP / MAP`（`110.7/77.9`、`96.9/67.3`、`72.0/49.3`）、`SpO2 / P/F`（`93.8%/364`、`90.4%/284`、`83.5%/169`）、`GCS`（`14.5 / 13.62 / 9.57`）、`WBC`（`13.8 / 18.3 / 23.7k`）、`CRP`（`88.2 / 175.3 / 428.5`）、`PCT`（`0.89 / 6.39 / 63.2`）、`Lactate`（`1.25 / 2.54 / 6.58`）、`PLT`（`217 / 144 / 53k`）、`PT-INR`（`1.10 / 1.27 / 1.74`）、`D-dimer`（`0.79 / 4.00 / 20.95`）、`Cr / BUN`（`1.04/19.6`、`1.50/33.1`、`2.81/64.1`）、`AST / ALT`（`20/20`、`33/32`、`98/94`）、β-ラクタム系抗菌薬（`tx_etio_ch0_d1`）后半降时（`BT 24–26h`、`WBC 26h`、`CRP 36–40h`、`PCT 40–42h`、`SpO2 42–44h`）。
- **细微偏差**：
  1. **中等症 `blood_culture_positivity` 偏低**：教科书住院中等症定型肺炎血培阳性率约 `15–25%`（重症 `30–50%`）；模拟中等症仅 `0.09`（重症 `0.58`），系 `u5` 菌血症溢出阈值 `-0.72` 略偏高。
  2. **无治疗 d5–d14 缓慢上漂**：`u0/u1` 含 `0.05 * tau_log` 使中等症 CRP 由 d3 `120` → d5 `149` → d14 `175.3 mg/L`（`t50% = 54.0h`，虽已过 `<=60h` 体检，但略慢于教科书 48–72h 达峰；同时中等症 `RR` 漂升至 `30.1 /min`，略高于教科书 `22–28`）。
  3. **重症 `serum_albumin` d14 = `3.06 g/dL`**（教科书 `2.0–2.8 g/dL`），由上述共享 `serum_albumin` 改动一并改善。

#### 2.2 改动明细（`bacterial_pneumonia`）

| 文件 | JSON 路径 | 旧值 → 新值 | 生理 / 教科书理由 |
|---|---|---|---|
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[0][0][2]` | `0.82` → `0.86` | 削减 `tau_log` 漂移后由 `sev` 承接稳态菌量，使轻・中・重症于 d2–d3 达相同教科书峰值 |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[0][0][3]` | `0.05` → `0.02` | 减弱无治疗 d5–d14 人为上漂，使中等症 CRP 达峰更符合教科书 48–72h 窗口（`t50%` 约由 `54h` 收紧至 `~46h`），且中等症 `RR` 回落近 `28 /min` |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[0][1][2]` | `0.82` → `0.86` | 与 `u0` 保持成对一致的承载力饱和膝部 `u1` |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.weights[0][1][3]` | `0.05` → `0.02` | 与 `u0` 保持成对一致的承载力饱和膝部 `u1`（重症稳态 `z0` 与第 2 轮几乎完全一致） |
| `blocks/diseases/bacterial_pneumonia.json` | `core_net.biases[0][5]` | `-0.72` → `-0.62` | 微降肺泡-毛细血管菌血症溢出阈值，使中等症 `blood_culture_positivity` 由 `0.09` 升至教科书 `~0.15–0.17`（轻症仍 `<0.02`） |
| `blocks/readout_block.json`（共享） | `heads.serum_albumin.net.weights[1][0][1]` | `0.35` → `0.1` | 同上（共享项），改善重症 d14 アルブミン（`3.06` → `~2.80 g/dL`） |

- **本卡统计**：本轮为 `bacterial_pneumonia` 共改动 **6 个数**（本卡 **5** 个 + 共享读数块 `serum_albumin` **1** 个）。

---

### 3. レジオネラ肺炎 / Legionella pneumonia (`legionella_pneumonia`)

#### 3.1 第 2 轮模拟 vs 教科书核对

第 1 轮改动后，本卡诸多核心特征已彻底修正：
- **已吻合项**：`heart_rate` 相対的徐脈 / Faget sign 全程无早跌且高热下脉率受抑（轻 `99.0`、中 `109.6 @ BT 39.7°C`、重 `139.7`）、`GCS`（`14.08 / 12.86 / 7.36`）、`CRP` 峰值（`139 / 251 / 427`）、`Na`（`132.1 / 128.1 / 120.0`）、`CK`（`268 / 539 / 4,905`）、`AST / ALT`（`54/52`、`113/104`、`534/503`）、`PCT`（`0.55 / 1.85 / 11.04`）、`Cr / BUN`（`1.14/22.5`、`1.47/31.8`、`3.89/79.7`）、`PT-INR`（`1.17 / 1.28 / 1.72`）、`D-dimer`（`1.82 / 3.96 / 12.07`）、`MAP / SBP`（`75.5/107.6`、`69.3/99.5`、`50.6/73.9`）。
- **仍对不上的条目**：
  1. **中等症无治疗 d5–d14 明显后漂，导致 `crp_textbook_rise_window` 体检未过**：模拟中等症 `CRP t50% = 62.0h`（体检上限 `60h`，d1 `22.8` → d2 `89.3` → d3 `139.5` → d5 `194.5` → d14 `250.9 mg/L`），且 `AST t50% = 96h`、`CK t50% = 88h`、`Cr t50% = 116h`、`Lactate t50% = 122h` 均偏晚。根因：`h0/h1` 中 `+0.08 * tau_log`（三卡最大）令中等症 `z0` 平衡值由 d1 `0.994` 缓慢爬升至 d14 `1.196`（+20%），轻症甚至爬升 +49%（导致轻症 d14 `BT 39.04`、`GCS 14.08`、`diarrhea 0.44` 略偏高，中等症 `diarrhea = 0.67` 略高于教科书 `25–50%`）。教科书（`textbook/legionella_pneumonia.md`）中等症主要炎症与肺外所见于 `48–96h` 达峰，而非拖至 d14 持续线性爬坡。
  2. **非定型抗菌薬（`tx_etio_ch2_d1`）开始后 `SpO2` 恢复反而略快于定型肺炎**：模拟中等症 `tx_etio_ch2_d1` 后 `SpO2` 半降时为 `42h`（定型肺炎为 `44h`），`BT` `26h`（定型 `24h`）、`CRP` `38h`（定型 `36h`）；而教科书（`textbook/legionella_pneumonia.md`）明确指出レジオネラ肺炎の解熱・酸素化・肺浸潤改善は定型肺炎より緩徐（`BT 36–72h`、`CRP 48–72h`、`SpO2 48–96h`）。根因：肺胞浸潤ユニット `h4` 权重 `[0.45*z0, 0.55*z1]` 过度依赖快速清除的 `z0`（对比定型肺炎 `du[8]` 仅 23% 依赖 `z0`、77% 依赖 `z1`）。
  3. **重症 `serum_albumin` d14 = `3.01 g/dL`**（教科书 `1.8–2.6 g/dL`），由共享 `serum_albumin` 改动一并改善。

#### 3.2 改动明细（`legionella_pneumonia`）

| 文件 | JSON 路径 | 旧值 → 新值 | 生理 / 教科书理由 |
|---|---|---|---|
| `blocks/diseases/legionella_pneumonia.json` | `tau_z_h[1]` | `20.0` → `22.0` | 略延长肺胞・肺外炎症负荷 `z1` 的消退时间常数（保持 `tau_z_h[0] = 6.0h` 不变），体现レジオネラ肺炎治療後の浸潤影・低酸素遷延（定型肺炎 `16.0h` より明確に緩徐） |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][0][2]` | `0.74` → `0.84` | 削减 `tau_log` 漂移后由 `sev` 承接早期増殖負荷，使重症 d14 稳态 `z0`（`1.796` vs 旧 `1.793`）完全不变、中等症于 48–96h 如期达峰 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][0][3]` | `0.08` → `0.015` | 消除 d5–d14 人为上漂，令中等症 `CRP t50%` 由 `62.0h` 缩短至 `~47–50h`（符合教科书 48–96h 达峰且通过体检），并令轻・中等症 `BT / WBC / GCS / diarrhea` 回归教科书中心区 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][1][2]` | `0.74` → `0.84` | 与 `h0` 保持成对一致的承载力饱和膝部 `h1` |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][1][3]` | `0.08` → `0.015` | 与 `h0` 保持成对一致的承载力饱和膝部 `h1` |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][4][0]` | `0.45` → `0.2` | 降低肺胞浸潤 `h4` 对早期 `z0` 的直接耦合，符合レジオネラ肺炎「初期は全身症状主体、肺浸潤はやや遅れて進展」 |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[0][4][1]` | `0.55` → `0.8` | 提高肺胞浸潤 `h4` 对 `z1` 的权重（稳态总和不变，`SpO2 / P/F` 峰值不变），使抗菌薬開始後 `SpO2` 半降时由 `42h` 延至 `~50–54h`（明确慢于定型肺炎 `44h`） |
| `blocks/diseases/legionella_pneumonia.json` | `core_net.weights[1][3][3]` | `0.86` → `0.9` | 补偿中等症 `z0` 消除 d14 漂移后的轻微回落，保持中等症 `PCT` 在 `~1.9–2.1 ng/mL`（教科书 `2.0–10`）、重症 `PCT > 11` 与 `WBC ~15 / 21k` |
| `blocks/readout_block.json`（共享） | `heads.serum_albumin.net.weights[1][0][1]` | `0.35` → `0.1` | 同上（共享项），改善重症 d14 アルブミン（`3.01` → `~2.75 g/dL`） |

- **本卡统计**：本轮为 `legionella_pneumonia` 共改动 **9 个数**（本卡 **8** 个 + 共享读数块 `serum_albumin` **1** 个）。

---

## 三、体检 / 探针 / 互认结论与留待第 3 轮核验

1. **改动总计**：全仓本轮共改动 **18 个数**（共享读数块 `readout_block.json` **1** 个；`acute_cholangitis.json` **4** 个；`bacterial_pneumonia.json` **5** 个；`legionella_pneumonia.json` **8** 个；`mechanism_block.json` 与 `patient_block.json` 各 **0** 个）。三张卡均已逼近收敛，本轮尚无「本卡收」，预计第 3 轮可检验是否全员收口。
2. **预期体检变化**：`legionella_pneumonia:crp_textbook_rise_window` 预期由 `62.0h (FAIL)` 改善至 `~47–50h (PASS)`，体检有望达 **30 / 30 PASS**；`shared_probes.md` 维持 **22 / 22 PASS**（`serum_albumin` 拐点 `-1.05` 位于肝硬変基线 `x=1.06` 处，肝硬変基线仅变 `-0.003 g/dL`）。
3. **第 3 轮重点核验 / 拿不准之处**：
   - `acute_cholangitis` 轻・中等症 `AST / ALT` 在 `h6 = relu(0.95*z1 - 0.82*tau_log)` 与 `h8 -> du[12] = -0.5` 下，早期 24–48h 峰值是否已清楚呈现且重症峰值不超过 `~1,550 U/L`；
   - `legionella_pneumonia` 消除 `tau_log` 漂移后，`tx_etio_ch2_d1` 中等症 `BT / CRP / SpO2` 半降时是否明显慢于 `bacterial_pneumonia`，以及 `CRP t50%` 是否稳定落入 `<= 60h`；
   - `acute_cholangitis` 中等症无治疗 `MAP = 66.0 mmHg` 与重症 `PCT = 190.7 ng/mL`：生理上可接受，暂不强改，第 3 轮视模拟复核再定。
